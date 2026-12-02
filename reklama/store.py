"""Хранилище SQLite: посты, анализы, кейсы инспектора, связи рекламодателей, черновики предупреждений, журнал.

Один файл на ноутбуке (REKLAMA_DB, по умолчанию data/reklama.db). Каждый вызов открывает своё соединение,
поэтому методы можно вызывать из потоков FastAPI. Журнал аудита только дополняется: UPDATE/DELETE
запрещены триггерами.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .entities import extract_entities
from .law import law_version
from .pipeline import WEAK_CATEGORIES
from .schema import AnalysisResult
from .taxonomy import BY_ID, DEFAULT_FINE_BRV, FINE_BRV

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "reklama.db"
CASE_STATES = ("new", "confirmed", "rejected", "expert")

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id TEXT PRIMARY KEY,
    source TEXT, channel TEXT, url TEXT,
    text TEXT NOT NULL,
    date TEXT, views INTEGER,
    has_photo INTEGER NOT NULL DEFAULT 0, photo_path TEXT,
    text_hash TEXT NOT NULL,
    collected_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_posts_hash ON posts(text_hash);
CREATE INDEX IF NOT EXISTS ix_posts_channel ON posts(channel);

CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id TEXT NOT NULL REFERENCES posts(id),
    stage TEXT NOT NULL,              -- triage | full
    status TEXT NOT NULL, risk_score REAL NOT NULL, is_ad INTEGER,
    llm_model TEXT, law_version TEXT,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_analyses_post ON analyses(post_id, stage);

CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id TEXT NOT NULL UNIQUE REFERENCES posts(id),
    analysis_id INTEGER REFERENCES analyses(id),
    state TEXT NOT NULL DEFAULT 'new',          -- new | confirmed | rejected | expert
    ai_status TEXT NOT NULL,                    -- violation | review
    risk_score REAL NOT NULL,
    priority REAL NOT NULL,
    categories TEXT NOT NULL,                   -- JSON: категории по мнению системы
    final_categories TEXT,                      -- JSON: категории после решения инспектора (разметка для дообучения)
    top_category TEXT,
    origin TEXT NOT NULL DEFAULT 'monitoring',  -- monitoring | complaint
    complaints INTEGER NOT NULL DEFAULT 0,
    decided_by TEXT, decision_note TEXT, decided_at TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_cases_queue ON cases(state, priority DESC);

CREATE TABLE IF NOT EXISTS entities (
    post_id TEXT NOT NULL REFERENCES posts(id),
    kind TEXT NOT NULL, value TEXT NOT NULL, raw TEXT,
    PRIMARY KEY (post_id, kind, value)
);
CREATE INDEX IF NOT EXISTS ix_entities_value ON entities(kind, value);

CREATE TABLE IF NOT EXISTS warnings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id),
    lang TEXT NOT NULL, text TEXT NOT NULL, model TEXT,
    created_by TEXT, created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL, actor TEXT, action TEXT NOT NULL,
    case_id INTEGER, details TEXT
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def text_hash(text: str) -> str:
    """Хэш текста без учёта регистра и пробелов: одинаковая реклама в разных каналах даёт один хэш."""
    return hashlib.sha256(re.sub(r"\s+", " ", (text or "").lower()).strip().encode()).hexdigest()[:16]


def case_categories(result: AnalysisResult) -> list[str]:
    return [v.category for v in result.violations if v.category not in WEAK_CATEGORIES and v.status != "clean"]


VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".mpeg"}


def media_kind(photo_path: str | None) -> str | None:
    """Тип приложенного файла по расширению: image | video | None."""
    if not photo_path:
        return None
    return "video" if Path(photo_path).suffix.lower() in VIDEO_EXT else "image"


def priority(risk: float, categories: list[str], views: int | None = 0, complaints: int = 0) -> float:
    """Порядок очереди: уверенность × тяжесть (штраф по ст. 47) + охват + жалобы граждан."""
    fine = max((FINE_BRV.get(c, DEFAULT_FINE_BRV) for c in categories), default=DEFAULT_FINE_BRV)
    return round(risk * fine + 3 * math.log10(1 + (views or 0)) + 10 * complaints, 2)


class Store:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path or os.getenv("REKLAMA_DB") or DEFAULT_DB)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ---------- журнал ----------
    @staticmethod
    def _log(c: sqlite3.Connection, actor: str | None, action: str, case_id: int | None = None, **details) -> None:
        c.execute("INSERT INTO audit_log(ts, actor, action, case_id, details) VALUES (?,?,?,?,?)",
                  (_now(), actor, action, case_id, json.dumps(details, ensure_ascii=False) if details else None))

    def log(self, actor: str | None, action: str, case_id: int | None = None, **details) -> None:
        with self._conn() as c:
            self._log(c, actor, action, case_id, **details)

    # ---------- посты ----------
    def add_posts(self, rows: list[dict]) -> int:
        """Добавить посты (формат collect_telegram.py). Уже существующие id пропускаются. Возвращает число новых."""
        added = 0
        with self._conn() as c:
            for r in rows:
                text = r.get("text") or ""
                if not text.strip() and not r.get("photo"):
                    continue
                cur = c.execute(
                    "INSERT OR IGNORE INTO posts(id, source, channel, url, text, date, views, has_photo, photo_path,"
                    " text_hash, collected_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (str(r["id"]), r.get("source"), r.get("channel"), r.get("url"), text, r.get("date"),
                     r.get("views"), int(bool(r.get("has_photo") or r.get("photo"))), r.get("photo"),
                     text_hash(text), _now()))
                if cur.rowcount:
                    added += 1
                    for e in extract_entities(text, own_channel=r.get("channel")):
                        c.execute("INSERT OR IGNORE INTO entities(post_id, kind, value, raw) VALUES (?,?,?,?)",
                                  (str(r["id"]), e.kind, e.value, e.raw))
        return added

    def get_post(self, post_id: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM posts WHERE id=?", (post_id,)).fetchone()
        return dict(row) if row else None

    def pending_posts(self, stage: str = "triage", limit: int = 100) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM posts p WHERE NOT EXISTS (SELECT 1 FROM analyses a WHERE a.post_id=p.id AND a.stage=?)"
                " ORDER BY p.collected_at, p.id LIMIT ?", (stage, limit)).fetchall()
        return [dict(r) for r in rows]

    def pending_full(self, limit: int = 100) -> list[dict]:
        """Посты, где отбор нашёл признаки и признал рекламой, а полного разбора ещё нет
        (в том числе отложенные из-за лимита --full-limit в прошлых запусках)."""
        with self._conn() as c:
            rows = c.execute(
                "SELECT p.* FROM posts p WHERE EXISTS (SELECT 1 FROM analyses a WHERE a.post_id=p.id"
                " AND a.stage='triage' AND a.status IN ('violation','review') AND (a.is_ad IS NULL OR a.is_ad=1))"
                " AND NOT EXISTS (SELECT 1 FROM analyses a WHERE a.post_id=p.id AND a.stage='full')"
                " ORDER BY (SELECT MAX(risk_score) FROM analyses a WHERE a.post_id=p.id) DESC LIMIT ?",
                (limit,)).fetchall()
        return [dict(r) for r in rows]

    def find_by_hash(self, h: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT p.*, c.id AS case_id FROM posts p LEFT JOIN cases c ON c.post_id=p.id"
                            " WHERE p.text_hash=? ORDER BY c.id IS NULL, p.collected_at LIMIT 1", (h,)).fetchone()
        return dict(row) if row else None

    # ---------- анализы и кейсы ----------
    def save_analysis(self, post_id: str, stage: str, result: AnalysisResult) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO analyses(post_id, stage, status, risk_score, is_ad, llm_model, law_version, result_json,"
                " created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (post_id, stage, result.status, result.risk_score,
                 None if result.is_ad is None else int(result.is_ad), result.llm_model, law_version(),
                 result.model_dump_json(), _now()))
            return cur.lastrowid

    def upsert_case(self, post_id: str, analysis_id: int, result: AnalysisResult, origin: str = "monitoring",
                    complaint: bool = False) -> int | None:
        """Создать или обновить кейс. Кейс заводится, только если есть нарушение/«на проверку» и это реклама.
        Решение инспектора (state) при повторном анализе не сбрасывается."""
        cats = case_categories(result)
        with self._conn() as c:
            existing = c.execute("SELECT * FROM cases WHERE post_id=?", (post_id,)).fetchone()
            if existing is None and (result.status == "clean" or result.is_ad is False or not cats) and not complaint:
                return None
            views = (c.execute("SELECT views FROM posts WHERE id=?", (post_id,)).fetchone() or [0])[0]
            complaints = (existing["complaints"] if existing else 0) + int(complaint)
            prio = priority(result.risk_score, cats, views, complaints)
            ai_status = result.status if result.status != "clean" else "review"
            top = cats[0] if cats else None
            if existing is None:
                cur = c.execute(
                    "INSERT INTO cases(post_id, analysis_id, ai_status, risk_score, priority, categories, top_category,"
                    " origin, complaints, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (post_id, analysis_id, ai_status, result.risk_score, prio, json.dumps(cats), top, origin,
                     complaints, _now(), _now()))
                case_id = cur.lastrowid
                self._log(c, "system", "case_created", case_id, origin=origin, ai_status=ai_status,
                          categories=cats, model=result.llm_model, law_version=law_version())
            else:
                case_id = existing["id"]
                c.execute("UPDATE cases SET analysis_id=?, ai_status=?, risk_score=?, priority=?, categories=?,"
                          " top_category=?, complaints=?, updated_at=? WHERE id=?",
                          (analysis_id, ai_status, result.risk_score, prio, json.dumps(cats), top, complaints,
                           _now(), case_id))
                self._log(c, "system", "complaint_added" if complaint else "case_reanalyzed", case_id,
                          ai_status=ai_status, categories=cats, model=result.llm_model)
            return case_id

    def add_complaint(self, case_id: int, url: str | None = None) -> None:
        with self._conn() as c:
            c.execute("UPDATE cases SET complaints=complaints+1, priority=priority+10, updated_at=? WHERE id=?",
                      (_now(), case_id))
            self._log(c, "citizen", "complaint_added", case_id, url=url)

    def list_cases(self, state: str | None = "new", category: str | None = None, channel: str | None = None,
                   ai_status: str | None = None, origin: str | None = None, q: str | None = None,
                   limit: int = 50, offset: int = 0) -> dict:
        where, args = [], []
        if state:
            where.append("c.state=?"); args.append(state)
        if category:
            where.append("EXISTS (SELECT 1 FROM json_each(c.categories) WHERE value=?)"); args.append(category)
        if channel:
            where.append("p.channel=?"); args.append(channel)
        if ai_status:
            where.append("c.ai_status=?"); args.append(ai_status)
        if origin:
            where.append("c.origin=?"); args.append(origin)
        if q:
            where.append("p.text LIKE ?"); args.append(f"%{q}%")
        w = ("WHERE " + " AND ".join(where)) if where else ""
        with self._conn() as c:
            total = c.execute(f"SELECT COUNT(*) FROM cases c JOIN posts p ON p.id=c.post_id {w}", args).fetchone()[0]
            rows = c.execute(
                f"SELECT c.*, p.channel, p.url, p.date, p.views, p.source, p.photo_path, substr(p.text, 1, 280) AS snippet"
                f" FROM cases c JOIN posts p ON p.id=c.post_id {w}"
                f" ORDER BY c.priority DESC, c.id DESC LIMIT ? OFFSET ?", [*args, limit, offset]).fetchall()
        return {"total": total, "items": [self._case_row(r) for r in rows]}

    @staticmethod
    def _case_row(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["categories"] = json.loads(d["categories"] or "[]")
        d["final_categories"] = json.loads(d["final_categories"]) if d.get("final_categories") else None
        d["category_names"] = {k: BY_ID[k].name_ru for k in d["categories"] if k in BY_ID}
        if "photo_path" in d:
            d["media_kind"] = media_kind(d.pop("photo_path"))
        return d

    def get_case(self, case_id: int) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
            if row is None:
                return None
            case = self._case_row(row)
            post = dict(c.execute("SELECT * FROM posts WHERE id=?", (case["post_id"],)).fetchone())
            a = c.execute("SELECT * FROM analyses WHERE id=?", (case["analysis_id"],)).fetchone()
            analyses = [dict(x) | {"result_json": None} for x in c.execute(
                "SELECT id, stage, status, risk_score, is_ad, llm_model, law_version, created_at FROM analyses"
                " WHERE post_id=? ORDER BY id", (case["post_id"],)).fetchall()]
            ents = [dict(x) for x in c.execute("SELECT kind, value, raw FROM entities WHERE post_id=?",
                                                (case["post_id"],)).fetchall()]
            for e in ents:  # где ещё встречается этот контакт
                e["related"] = [dict(x) for x in c.execute(
                    "SELECT p.id AS post_id, p.channel, p.url, p.date, c.id AS case_id, c.state, c.top_category"
                    " FROM entities e JOIN posts p ON p.id=e.post_id LEFT JOIN cases c ON c.post_id=p.id"
                    " WHERE e.kind=? AND e.value=? AND e.post_id<>? ORDER BY p.date DESC LIMIT 50",
                    (e["kind"], e["value"], case["post_id"])).fetchall()]
            same_text = [dict(x) for x in c.execute(
                "SELECT p.id AS post_id, p.channel, p.url, p.date, c.id AS case_id FROM posts p"
                " LEFT JOIN cases c ON c.post_id=p.id WHERE p.text_hash=? AND p.id<>? LIMIT 50",
                (post["text_hash"], post["id"])).fetchall()]
            warnings = [dict(x) for x in c.execute("SELECT * FROM warnings WHERE case_id=? ORDER BY id DESC",
                                                    (case_id,)).fetchall()]
            audit = [dict(x) | {"details": json.loads(x["details"]) if x["details"] else None} for x in c.execute(
                "SELECT * FROM audit_log WHERE case_id=? ORDER BY id", (case_id,)).fetchall()]
        post["media_kind"] = media_kind(post.get("photo_path"))
        return {"case": case, "post": post, "analysis": json.loads(a["result_json"]) if a else None,
                "analysis_meta": {k: a[k] for k in ("stage", "llm_model", "law_version", "created_at")} if a else None,
                "analyses": analyses, "entities": ents, "same_text": same_text, "warnings": warnings, "audit": audit}

    def decide(self, case_id: int, action: str, actor: str, note: str | None = None,
               categories: list[str] | None = None) -> dict:
        state = {"confirm": "confirmed", "reject": "rejected", "expert": "expert", "reopen": "new"}[action]
        if categories is not None:
            unknown = [x for x in categories if x not in BY_ID]
            if unknown:
                raise ValueError(f"unknown categories {unknown}")
        with self._conn() as c:
            row = c.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
            if row is None:
                raise KeyError(case_id)
            final = categories if categories is not None else (
                json.loads(row["categories"]) if state == "confirmed" else [] if state == "rejected" else None)
            c.execute("UPDATE cases SET state=?, decided_by=?, decision_note=?, decided_at=?, final_categories=?,"
                      " updated_at=? WHERE id=?",
                      (state, actor, note, _now(), None if final is None else json.dumps(final), _now(), case_id))
            self._log(c, actor, f"decision_{action}", case_id, note=note, final_categories=final,
                      previous_state=row["state"])
        return self.get_case(case_id)["case"]

    def delete_case(self, case_id: int, actor: str, reason: str) -> None:
        """Удалить кейс вместе с постом, анализами, контактами, черновиками и файлом (спам, троллинг, недопустимый
        контент). Журнал аудита не трогается и получает запись об удалении — без содержимого поста."""
        with self._conn() as c:
            row = c.execute("SELECT post_id FROM cases WHERE id=?", (case_id,)).fetchone()
            if row is None:
                raise KeyError(case_id)
            post_id = row["post_id"]
            photo = (c.execute("SELECT photo_path FROM posts WHERE id=?", (post_id,)).fetchone() or [None])[0]
            c.execute("DELETE FROM warnings WHERE case_id=?", (case_id,))
            c.execute("DELETE FROM cases WHERE id=?", (case_id,))
            c.execute("DELETE FROM analyses WHERE post_id=?", (post_id,))
            c.execute("DELETE FROM entities WHERE post_id=?", (post_id,))
            c.execute("DELETE FROM posts WHERE id=?", (post_id,))
            self._log(c, actor, "case_deleted", case_id, reason=reason, post_id=post_id, had_media=bool(photo))
        if photo:
            Path(photo).unlink(missing_ok=True)

    def add_warning(self, case_id: int, lang: str, text: str, model: str | None, actor: str | None) -> int:
        with self._conn() as c:
            cur = c.execute("INSERT INTO warnings(case_id, lang, text, model, created_by, created_at)"
                            " VALUES (?,?,?,?,?,?)", (case_id, lang, text, model, actor, _now()))
            self._log(c, actor, "warning_drafted", case_id, lang=lang, model=model)
            return cur.lastrowid

    # ---------- аналитика ----------
    def stats(self) -> dict:
        with self._conn() as c:
            one = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
            by_state = {r[0]: r[1] for r in c.execute("SELECT state, COUNT(*) FROM cases GROUP BY state")}
            by_ai = {r[0]: r[1] for r in c.execute("SELECT ai_status, COUNT(*) FROM cases GROUP BY ai_status")}
            by_cat = {r[0]: r[1] for r in c.execute(
                "SELECT j.value, COUNT(*) FROM cases c, json_each(c.categories) j WHERE c.state<>'rejected'"
                " GROUP BY j.value ORDER BY 2 DESC")}
            by_channel = [dict(r) for r in c.execute(
                "SELECT p.channel, COUNT(DISTINCT p.id) AS posts, COUNT(c.id) AS cases,"
                " SUM(c.state='confirmed') AS confirmed FROM posts p LEFT JOIN cases c ON c.post_id=p.id"
                " AND c.state<>'rejected' GROUP BY p.channel ORDER BY cases DESC, posts DESC LIMIT 20")]
            by_day = [dict(r) for r in c.execute(
                "SELECT substr(COALESCE(p.date, p.collected_at), 1, 10) AS day, COUNT(DISTINCT p.id) AS posts,"
                " COUNT(c.id) AS cases FROM posts p LEFT JOIN cases c ON c.post_id=p.id AND c.state<>'rejected'"
                " GROUP BY day ORDER BY day")]
            decided = one("SELECT COUNT(*) FROM cases WHERE state IN ('confirmed','rejected')")
            confirmed = by_state.get("confirmed", 0)
            return {
                "posts": one("SELECT COUNT(*) FROM posts"),
                "channels": one("SELECT COUNT(DISTINCT channel) FROM posts"),
                "analyzed": one("SELECT COUNT(DISTINCT post_id) FROM analyses"),
                "not_ads": one("SELECT COUNT(DISTINCT post_id) FROM analyses WHERE is_ad=0"),
                "cases": sum(by_state.values()),
                "by_state": by_state, "by_ai_status": by_ai, "by_category": by_cat,
                "by_channel": by_channel, "by_day": by_day,
                # доля подтверждённых среди решённых — живая precision системы глазами инспектора
                "inspector_precision": round(confirmed / decided, 3) if decided else None,
                "decided": decided,
            }

    def top_links(self, min_channels: int = 2, limit: int = 30) -> list[dict]:
        """Контакты, которые встречаются в рекламе с кейсами в нескольких каналах — «связи нарушителей»."""
        with self._conn() as c:
            rows = c.execute(
                "SELECT e.kind, e.value, COUNT(DISTINCT p.channel) AS channels, COUNT(DISTINCT p.id) AS posts,"
                " COUNT(DISTINCT c.id) AS cases, group_concat(DISTINCT p.channel) AS channel_list"
                " FROM entities e JOIN posts p ON p.id=e.post_id"
                " LEFT JOIN cases c ON c.post_id=p.id AND c.state<>'rejected'"
                " GROUP BY e.kind, e.value HAVING cases > 0 AND channels >= ?"
                " ORDER BY channels DESC, cases DESC LIMIT ?", (min_channels, limit)).fetchall()
        return [dict(r) | {"channel_list": sorted((r["channel_list"] or "").split(","))} for r in rows]

    def link_detail(self, kind: str, value: str) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT p.id AS post_id, p.channel, p.url, p.date, p.views, substr(p.text,1,200) AS snippet,"
                " c.id AS case_id, c.state, c.ai_status, c.top_category FROM entities e"
                " JOIN posts p ON p.id=e.post_id LEFT JOIN cases c ON c.post_id=p.id"
                " WHERE e.kind=? AND e.value=? ORDER BY p.date DESC", (kind, value)).fetchall()
        return [dict(r) for r in rows]

    def export_labels(self) -> list[dict]:
        """Решения инспектора как разметка для дообучения ML (формат data/*.jsonl)."""
        with self._conn() as c:
            rows = c.execute("SELECT p.id, p.text, p.source, c.final_categories FROM cases c JOIN posts p"
                             " ON p.id=c.post_id WHERE c.final_categories IS NOT NULL").fetchall()
        return [{"id": r["id"], "text": r["text"], "labels": json.loads(r["final_categories"]),
                 "source": r["source"], "origin": "inspector"} for r in rows]
