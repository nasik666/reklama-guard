"""Хранилище SQLite: посты, анализы, кейсы инспектора, связи рекламодателей, черновики предупреждений, журнал.

Один файл на ноутбуке (REKLAMA_DB, по умолчанию data/reklama.db). Каждый вызов открывает своё соединение,
поэтому методы можно вызывать из потоков FastAPI. Журнал аудита только дополняется: UPDATE/DELETE
запрещены триггерами.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .costs import cost_usd
from .dedup import DupIndex, fingerprint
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
    ai_status TEXT NOT NULL,                    -- violation | review | clean (открыт инспектором, нарушений нет)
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
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('chief', 'inspector')),
    password_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,               -- храним хэш токена, не сам токен
    user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL, expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS translations (      -- перевод вывода AI-юриста на язык интерфейса (кэш)
    analysis_id INTEGER NOT NULL, lang TEXT NOT NULL,
    result_json TEXT NOT NULL, model TEXT, created_at TEXT NOT NULL,
    PRIMARY KEY (analysis_id, lang)
);

CREATE TABLE IF NOT EXISTS tv_segments (       -- эфир телеканала: передачи и рекламные ролики
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER NOT NULL,
    day TEXT NOT NULL,                         -- местная дата (Ташкент)
    kind TEXT NOT NULL CHECK (kind IN ('program', 'ad')),
    start TEXT NOT NULL, end TEXT NOT NULL,
    title TEXT, lufs REAL, post_id TEXT,
    UNIQUE (source_id, start)
);
CREATE INDEX IF NOT EXISTS ix_tv_day ON tv_segments(source_id, day);

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK (kind IN ('telegram', 'web', 'rss', 'instagram', 'olx', 'tv', 'youtube')),
    target TEXT NOT NULL,                      -- username канала или URL
    title TEXT,
    interval_min INTEGER NOT NULL DEFAULT 30,
    active INTEGER NOT NULL DEFAULT 1,
    last_run_at TEXT, last_status TEXT, items_total INTEGER NOT NULL DEFAULT 0,
    created_by TEXT, created_at TEXT NOT NULL,
    UNIQUE (kind, target)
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


SOURCE_KINDS = ("telegram", "web", "rss", "instagram", "olx", "tv", "youtube")

# «Похоже на рекламу»: рекламные сигналы (adsignals) или предварительная оценка нашла признаки. p — алиас posts
AD_LIKE = ("p.ad_score>=2 OR EXISTS (SELECT 1 FROM analyses a WHERE a.post_id=p.id AND a.stage IN ('prelim','triage')"
           " AND a.status IN ('violation','review'))")


def media_kind(photo_path: str | None) -> str | None:
    """Тип приложенного файла по расширению: image | video | None."""
    if not photo_path:
        return None
    return "video" if Path(photo_path).suffix.lower() in VIDEO_EXT else "image"


def priority(risk: float, categories: list[str], views: int | None = 0, complaints: int = 0) -> float:
    """Порядок очереди: уверенность × тяжесть (штраф по ст. 47) + охват + жалобы граждан."""
    fine = max((FINE_BRV.get(c, DEFAULT_FINE_BRV) for c in categories), default=DEFAULT_FINE_BRV)
    return round(risk * fine + 3 * math.log10(1 + (views or 0)) + 10 * complaints, 2)



# ---------- пароли ----------
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_hex, h_hex = stored.split("$")
    except ValueError:
        return False
    if algo != "scrypt":
        return False
    h = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(h.hex(), h_hex)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


SESSION_DAYS = 7
USER_FIELDS = "id, username, full_name, role, active, created_at"


class AccountsMixin:
    """Пользователи, сессии и источники. Подмешивается к Store."""

    # ---------- пользователи ----------
    def create_user(self, username: str, full_name: str, role: str, password: str, actor: str = "system") -> dict:
        if role not in ("chief", "inspector"):
            raise ValueError("role must be chief or inspector")
        if len(password) < 8:
            raise ValueError("password must be at least 8 characters")
        with self._conn() as c:
            try:
                cur = c.execute("INSERT INTO users(username, full_name, role, password_hash, created_at) VALUES (?,?,?,?,?)",
                                (username.strip().lower(), full_name.strip(), role, hash_password(password), _now()))
            except sqlite3.IntegrityError:
                raise ValueError("username already exists")
            self._log(c, actor, "user_created", None, username=username.strip().lower(), role=role)
            return dict(c.execute(f"SELECT {USER_FIELDS} FROM users WHERE id=?", (cur.lastrowid,)).fetchone())

    def list_users(self) -> list[dict]:
        with self._conn() as c:
            return [dict(r) for r in c.execute(f"SELECT {USER_FIELDS} FROM users ORDER BY role, username")]

    def count_users(self) -> int:
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    def update_user(self, user_id: int, actor: str, active: bool | None = None, role: str | None = None,
                    password: str | None = None, full_name: str | None = None) -> dict:
        with self._conn() as c:
            if c.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone() is None:
                raise KeyError(user_id)
            changes = {}
            if active is not None:
                c.execute("UPDATE users SET active=? WHERE id=?", (int(active), user_id)); changes["active"] = active
                if not active:
                    c.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
            if role is not None:
                if role not in ("chief", "inspector"):
                    raise ValueError("bad role")
                c.execute("UPDATE users SET role=? WHERE id=?", (role, user_id)); changes["role"] = role
            if full_name:
                c.execute("UPDATE users SET full_name=? WHERE id=?", (full_name.strip(), user_id)); changes["full_name"] = True
            if password is not None:
                if len(password) < 8:
                    raise ValueError("password must be at least 8 characters")
                c.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(password), user_id))
                c.execute("DELETE FROM sessions WHERE user_id=?", (user_id,)); changes["password_reset"] = True
            self._log(c, actor, "user_updated", None, user_id=user_id, **changes)
            return dict(c.execute(f"SELECT {USER_FIELDS} FROM users WHERE id=?", (user_id,)).fetchone())

    def authenticate(self, username: str, password: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM users WHERE username=? AND active=1", (username.strip().lower(),)).fetchone()
        if row is None or not verify_password(password, row["password_hash"]):
            return None
        return {k: row[k] for k in ("id", "username", "full_name", "role", "active", "created_at")}

    def create_session(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        exp = (datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute("INSERT INTO sessions(token_hash, user_id, created_at, expires_at) VALUES (?,?,?,?)",
                      (_token_hash(token), user_id, _now(), exp))
        return token

    def session_user(self, token: str | None) -> dict | None:
        if not token:
            return None
        with self._conn() as c:
            row = c.execute("SELECT u.id, u.username, u.full_name, u.role, u.active, u.created_at, s.expires_at"
                            " FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?",
                            (_token_hash(token),)).fetchone()
        if row is None or not row["active"] or row["expires_at"] < _now():
            return None
        return {k: row[k] for k in ("id", "username", "full_name", "role")}

    def delete_session(self, token: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM sessions WHERE token_hash=?", (_token_hash(token),))

    # ---------- источники ----------
    def add_source(self, kind: str, target: str, title: str | None, interval_min: int, actor: str) -> dict:
        if kind not in SOURCE_KINDS:
            raise ValueError(f"kind must be one of {', '.join(SOURCE_KINDS)}")
        target = target.strip()
        if kind == "telegram":
            target = re.sub(r"^(https?://)?(t\.me/)(s/)?", "", target).lstrip("@").split("/")[0]
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,31}", target):
                raise ValueError("bad telegram channel username")
        elif kind == "instagram":  # username бизнес-аккаунта или блогера
            target = re.sub(r"^(https?://)?(www\.)?instagram\.com/", "", target).lstrip("@").split("/")[0].lower()
            if not re.fullmatch(r"[a-z0-9._]{1,30}", target):
                raise ValueError("bad instagram username")
        elif kind == "youtube":  # @handle, ссылка на канал или id канала (UC…)
            m = re.search(r"(UC[\w-]{22})", target) or re.search(r"@([\w.-]{3,100})", target)
            if not m:
                raise ValueError("youtube: @handle, channel link or channel id (UC…)")
            target = m.group(1) if m.group(1).startswith("UC") and len(m.group(1)) == 24 else "@" + m.group(1).lstrip("@")
        elif kind in ("olx", "tv"):  # olx — поисковый запрос или раздел; tv — название телеканала
            if not 2 <= len(target) <= 120:
                raise ValueError("target must be 2–120 characters")
        elif not re.match(r"^https?://", target):
            raise ValueError("url must start with http(s)://")
        with self._conn() as c:
            try:
                cur = c.execute("INSERT INTO sources(kind, target, title, interval_min, created_by, created_at)"
                                " VALUES (?,?,?,?,?,?)", (kind, target, title, max(5, interval_min), actor, _now()))
            except sqlite3.IntegrityError:
                raise ValueError("source already exists")
            self._log(c, actor, "source_added", None, kind=kind, target=target)
            return dict(c.execute("SELECT * FROM sources WHERE id=?", (cur.lastrowid,)).fetchone())

    # ---------- выгрузка для Комитета ----------
    def export_cases(self, states: tuple[str, ...] | None = ("confirmed",), category: str | None = None,
                     violation_only: bool = False) -> list[dict]:
        """Реестр кейсов для выгрузки: решение, источник, категории, статьи, штраф ст. 47, доказательства, контакты.
        category — только кейсы с этой категорией (по решению инспектора, иначе по AI). Демо-посты не выгружаются."""
        where, args = ["p.id NOT LIKE 'demo-%'"], []
        if states:
            where.append(f"c.state IN ({','.join('?' * len(states))})"); args += list(states)
        if violation_only:
            where.append("(c.state='confirmed' OR c.ai_status='violation')")
        with self._conn() as c:
            rows = c.execute(
                "SELECT c.*, p.source, p.channel, p.url, p.date, p.text, p.dup_of, a.result_json FROM cases c"
                " JOIN posts p ON p.id=c.post_id LEFT JOIN analyses a ON a.id=c.analysis_id"
                f" WHERE {' AND '.join(where)} ORDER BY c.id", args).fetchall()
            out = []
            for r in rows:
                cats = json.loads(r["final_categories"]) if r["final_categories"] else json.loads(r["categories"] or "[]")
                if category and category not in cats:
                    continue
                an = json.loads(r["result_json"]) if r["result_json"] else {}
                quotes = []
                for v in an.get("violations", []):
                    if v.get("status") != "clean" and v.get("category") in cats:
                        quotes += [e["quote"] for e in v.get("evidence", []) if e.get("quote") and e.get("source") != "ml"]
                ents = c.execute("SELECT kind, value FROM entities WHERE post_id=?", (r["post_id"],)).fetchall()
                root = r["dup_of"] or r["post_id"]
                copies = c.execute("SELECT COUNT(*) FROM posts WHERE (id=? OR dup_of=?) AND id<>?",
                                   (root, root, r["post_id"])).fetchone()[0]
                out.append({
                    "case_id": r["id"], "state": r["state"], "decided_by": r["decided_by"], "decided_at": r["decided_at"],
                    "source": r["source"], "channel": r["channel"], "url": r["url"], "date": r["date"],
                    "categories": cats, "articles": sorted({a for x in cats if x in BY_ID for a in BY_ID[x].articles}),
                    "fine_brv": max((FINE_BRV.get(x, DEFAULT_FINE_BRV) for x in cats), default=None) if cats else None,
                    "ai_status": r["ai_status"], "risk": r["risk_score"], "summary": an.get("summary") or "",
                    "quotes": list(dict.fromkeys(quotes))[:5], "note": r["decision_note"] or "",
                    "contacts": [("+" if k == "phone" else "@" if k == "telegram" else "") + v for k, v in ents],
                    "copies": copies, "text": r["text"][:500]})
        return out

    # ---------- перевод вывода AI ----------
    def get_translation(self, analysis_id: int, lang: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT result_json FROM translations WHERE analysis_id=? AND lang=?", (analysis_id, lang)).fetchone()
        return json.loads(r[0]) if r else None

    def save_translation(self, analysis_id: int, lang: str, result: dict) -> None:
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO translations(analysis_id, lang, result_json, model, created_at) VALUES (?,?,?,?,?)",
                      (analysis_id, lang, json.dumps(result, ensure_ascii=False), result.get("model"), _now()))

    # ---------- телеэфир ----------
    def add_tv_segments(self, source_id: int, segs: list[dict]) -> int:
        """Сохранить сегменты эфира (повторные по времени начала пропускаются). Возвращает число новых."""
        n = 0
        with self._conn() as c:
            for s in segs:
                start = s["start"].isoformat() if hasattr(s["start"], "isoformat") else s["start"]
                end = s["end"].isoformat() if hasattr(s["end"], "isoformat") else s["end"]
                cur = c.execute("INSERT OR IGNORE INTO tv_segments(source_id, day, kind, start, end, title, lufs, post_id)"
                                " VALUES (?,?,?,?,?,?,?,?)", (source_id, s["day"], s["kind"], start, end, s.get("title"),
                                                             s.get("lufs"), s.get("post_id")))
                n += cur.rowcount
        return n

    def tv_segments(self, source_id: int, day: str) -> list[dict]:
        with self._conn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM tv_segments WHERE source_id=? AND day=? ORDER BY start",
                                               (source_id, day))]

    def tv_days(self, source_id: int) -> list[str]:
        with self._conn() as c:
            return [r[0] for r in c.execute("SELECT DISTINCT day FROM tv_segments WHERE source_id=? ORDER BY day DESC",
                                            (source_id,))]

    def list_sources(self) -> list[dict]:
        with self._conn() as c:
            return [dict(r) for r in c.execute(
                "SELECT s.*, (SELECT COUNT(*) FROM posts p WHERE p.source_id=s.id) AS posts,"
                " (SELECT COUNT(*) FROM posts p WHERE p.source_id=s.id AND p.ad_score>=2) AS ad_like"
                " FROM sources s ORDER BY s.active DESC, s.id")]

    def get_source(self, source_id: int) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
        return dict(r) if r else None

    def update_source(self, source_id: int, actor: str, active: bool | None = None, interval_min: int | None = None,
                      title: str | None = None) -> dict:
        with self._conn() as c:
            if c.execute("SELECT 1 FROM sources WHERE id=?", (source_id,)).fetchone() is None:
                raise KeyError(source_id)
            if active is not None:
                c.execute("UPDATE sources SET active=? WHERE id=?", (int(active), source_id))
            if interval_min is not None:
                c.execute("UPDATE sources SET interval_min=? WHERE id=?", (max(5, interval_min), source_id))
            if title is not None:
                c.execute("UPDATE sources SET title=? WHERE id=?", (title, source_id))
            self._log(c, actor, "source_updated", None, source_id=source_id, active=active, interval_min=interval_min)
            return dict(c.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone())

    def delete_source(self, source_id: int, actor: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE posts SET source_id=NULL WHERE source_id=?", (source_id,))
            c.execute("DELETE FROM sources WHERE id=?", (source_id,))
            self._log(c, actor, "source_deleted", None, source_id=source_id)

    def due_sources(self) -> list[dict]:
        now = datetime.now(timezone.utc)
        out = []
        for s in self.list_sources():
            if not s["active"]:
                continue
            last = datetime.fromisoformat(s["last_run_at"]) if s["last_run_at"] else None
            if last is None or now - last >= timedelta(minutes=s["interval_min"]):
                out.append(s)
        return out

    def mark_source_run(self, source_id: int, status: str, added: int) -> None:
        with self._conn() as c:
            c.execute("UPDATE sources SET last_run_at=?, last_status=?, items_total=items_total+? WHERE id=?",
                      (_now(), status[:200], added, source_id))

    # ---------- AI-бюджет ----------
    def ai_reviews_today(self) -> int:
        today = datetime.now(timezone.utc).date().isoformat()
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM analyses WHERE stage='full' AND llm_model IS NOT NULL"
                             " AND substr(created_at,1,10)=?", (today,)).fetchone()[0]


class Store(AccountsMixin):
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path or os.getenv("REKLAMA_DB") or DEFAULT_DB)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
            # миграция старых баз: новые колонки постов
            cols = {r[1] for r in c.execute("PRAGMA table_info(posts)")}
            for col, ddl in (("source_id", "INTEGER"), ("ad_score", "INTEGER NOT NULL DEFAULT 0"), ("media_url", "TEXT"),
                             ("links", "TEXT"), ("video_path", "TEXT"), ("dup_of", "TEXT")):
                if col not in cols:
                    c.execute(f"ALTER TABLE posts ADD COLUMN {col} {ddl}")
            c.execute("CREATE INDEX IF NOT EXISTS ix_posts_dup ON posts(dup_of)")
            src_sql = (c.execute("SELECT sql FROM sqlite_master WHERE name='sources'").fetchone() or [""])[0]
            if "'youtube'" not in src_sql:  # база старше новых типов источников: CHECK в SQLite не изменить
                cols = "id, kind, target, title, interval_min, active, last_run_at, last_status, items_total, created_by, created_at"
                c.execute("ALTER TABLE sources RENAME TO sources_old")
                c.executescript(SCHEMA)  # создаёт sources с новым CHECK
                c.execute(f"INSERT INTO sources({cols}) SELECT {cols} FROM sources_old")
                c.execute("DROP TABLE sources_old")
        self._dup: DupIndex | None = None  # отпечатки текстов для поиска копий, строится при первом добавлении
        self._dup_lock = threading.Lock()
        if "dup_of" not in cols:  # база старше поиска копий — разметить уже собранные посты один раз
            self.recompute_duplicates()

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
        """Добавить посты (id, text, channel, url, date, views, photo, ...). Уже существующие id пропускаются. Возвращает число новых.
        Новый пост, похожий на уже собранный, получает dup_of — id первого поста этой рекламы."""
        added = 0
        new: list[tuple[str, str]] = []
        with self._conn() as c:
            for r in rows:
                text = r.get("text") or ""
                if not text.strip() and not r.get("photo"):
                    continue
                cur = c.execute(
                    "INSERT OR IGNORE INTO posts(id, source, channel, url, text, date, views, has_photo, photo_path,"
                    " text_hash, collected_at, source_id, ad_score, media_url, links) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (str(r["id"]), r.get("source"), r.get("channel"), r.get("url"), text, r.get("date"),
                     r.get("views"), int(bool(r.get("has_photo") or r.get("photo"))), r.get("photo"),
                     text_hash(text), _now(), r.get("source_id"), int(r.get("ad_score") or 0), r.get("media_url"),
                     json.dumps(r["links"]) if r.get("links") else None))
                if cur.rowcount:
                    added += 1
                    new.append((str(r["id"]), text))
                    # контакты ищем и в тексте, и в ссылках, спрятанных под словами
                    ent_text = text + ("\n" + "\n".join(r["links"]) if r.get("links") else "")
                    for e in extract_entities(ent_text, own_channel=r.get("channel")):
                        c.execute("INSERT OR IGNORE INTO entities(post_id, kind, value, raw) VALUES (?,?,?,?)",
                                  (str(r["id"]), e.kind, e.value, e.raw))
            if new:
                self._link_duplicates(c, new)
        return added

    # ---------- копии одной рекламы ----------
    def _dup_index(self, c) -> DupIndex:
        if self._dup is None:
            idx = DupIndex()
            for pid, text in c.execute("SELECT id, text FROM posts ORDER BY COALESCE(date, collected_at), collected_at"):
                idx.add(pid, fingerprint(text))
            self._dup = idx
        return self._dup

    def _link_duplicates(self, c, new: list[tuple[str, str]]) -> None:
        with self._dup_lock:
            idx = self._dup_index(c)
            for pid, text in new:
                fp = idx.fp.get(pid) or fingerprint(text)
                m = idx.best_match(pid, fp)
                if m:
                    root = (c.execute("SELECT dup_of FROM posts WHERE id=?", (m[0],)).fetchone() or [None])[0] or m[0]
                    if root != pid:
                        c.execute("UPDATE posts SET dup_of=? WHERE id=?", (root, pid))
                idx.add(pid, fp)

    def recompute_duplicates(self) -> int:
        """Разметить копии заново по всем постам (в порядке публикации: первый пост рекламы — оригинал)."""
        with self._dup_lock, self._conn() as c:
            c.execute("UPDATE posts SET dup_of=NULL")
            idx, root, n = DupIndex(), {}, 0
            for pid, text in c.execute("SELECT id, text FROM posts ORDER BY COALESCE(date, collected_at), collected_at")\
                    .fetchall():
                fp = fingerprint(text)
                m = idx.best_match(pid, fp)
                if m:
                    root[pid] = root.get(m[0], m[0])
                    c.execute("UPDATE posts SET dup_of=? WHERE id=?", (root[pid], pid))
                    n += 1
                idx.add(pid, fp)
            self._dup = idx
        return n

    def copies(self, post_ids: list[str]) -> dict[str, dict]:
        """Для каждого поста: сколько копий этой рекламы собрано, в скольких каналах, и разобранный кейс среди
        копий (лучший: подтверждённый > отклонённый > экспертиза > новый). Плюс кейс с тем же контактом."""
        if not post_ids:
            return {}
        q = ",".join("?" * len(post_ids))
        order = {"confirmed": 0, "rejected": 1, "expert": 2, "new": 3}
        with self._conn() as c:
            roots = {r[0]: r[1] or r[0] for r in c.execute(f"SELECT id, dup_of FROM posts WHERE id IN ({q})", post_ids)}
            rq = ",".join("?" * len(set(roots.values())))
            group_rows = c.execute(
                f"SELECT COALESCE(p.dup_of, p.id) AS g, p.id, p.channel, c.id AS case_id, c.state, c.ai_status"
                f" FROM posts p LEFT JOIN cases c ON c.post_id=p.id WHERE p.id IN ({rq}) OR p.dup_of IN ({rq})",
                [*set(roots.values()), *set(roots.values())]).fetchall()
            # контакт из кейса в ДРУГОМ канале: свой телефон админа или сайт канала стоит в каждом его посте и ничего
            # не говорит, а один контакт в рекламе разных каналов — скорее всего, один рекламодатель
            contact_rows = c.execute(
                f"SELECT e.post_id, c.id AS case_id, c.state, c.ai_status, e.kind, e.value FROM entities e"
                f" JOIN posts p1 ON p1.id=e.post_id"
                f" JOIN entities e2 ON e2.kind=e.kind AND e2.value=e.value AND e2.post_id<>e.post_id"
                f" JOIN posts p2 ON p2.id=e2.post_id JOIN cases c ON c.post_id=e2.post_id"
                f" WHERE e.post_id IN ({q}) AND COALESCE(p2.channel,'')<>COALESCE(p1.channel,'') ORDER BY c.id DESC",
                post_ids).fetchall()
        groups: dict[str, list] = {}
        for r in group_rows:
            groups.setdefault(r["g"], []).append(r)
        contact: dict[str, dict] = {}
        for r in contact_rows:
            contact.setdefault(r["post_id"], {"id": r["case_id"], "state": r["state"], "ai_status": r["ai_status"],
                                              "kind": r["kind"], "value": r["value"]})
        out = {}
        for pid in post_ids:
            others = [r for r in groups.get(roots.get(pid, pid), []) if r["id"] != pid]
            cases = sorted((r for r in others if r["case_id"]), key=lambda r: (order.get(r["state"], 9), -r["case_id"]))
            dup_case = {"id": cases[0]["case_id"], "state": cases[0]["state"], "ai_status": cases[0]["ai_status"]} \
                if cases else None
            out[pid] = {"copies": len(others), "copy_channels": len({r["channel"] for r in others if r["channel"]}),
                        "dup_case": dup_case, "contact_case": None if dup_case else contact.get(pid)}
        return out

    def get_post(self, post_id: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM posts WHERE id=?", (post_id,)).fetchone()
        return dict(row) if row else None

    def set_post_video(self, post_id: str, path: str) -> None:
        """Видео поста, скачанное позже (заранее для похожих на рекламу или при открытии инспектором)."""
        with self._conn() as c:
            c.execute("UPDATE posts SET video_path=?, has_photo=1 WHERE id=?", (path, post_id))

    def posts_without_video(self, min_ad_score: int = 2, limit: int = 5, skip: set[str] | frozenset = frozenset()) -> list[dict]:
        """Посты с видео, которое ещё не скачано: сначала самые «рекламные» и свежие."""
        with self._conn() as c:
            rows = c.execute("SELECT * FROM posts WHERE media_url IS NOT NULL AND video_path IS NULL AND ad_score>=?"
                             " ORDER BY ad_score DESC, collected_at DESC LIMIT ?", (min_ad_score, limit + len(skip))).fetchall()
        return [dict(r) for r in rows if r["id"] not in skip][:limit]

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
                    complaint: bool = False, force: bool = False, actor: str = "system") -> int | None:
        """Создать или обновить кейс. Кейс заводится, только если есть нарушение/«на проверку» и это реклама.
        Решение инспектора (state) при повторном анализе не сбрасывается."""
        cats = case_categories(result)
        with self._conn() as c:
            existing = c.execute("SELECT * FROM cases WHERE post_id=?", (post_id,)).fetchone()
            if existing is None and (result.status == "clean" or result.is_ad is False or not cats) and not (complaint or force):
                return None
            views = (c.execute("SELECT views FROM posts WHERE id=?", (post_id,)).fetchone() or [0])[0]
            complaints = (existing["complaints"] if existing else 0) + int(complaint)
            prio = priority(result.risk_score, cats, views, complaints)
            ai_status = result.status if (result.status != "clean" or force) else "review"
            top = cats[0] if cats else None
            if existing is None:
                cur = c.execute(
                    "INSERT INTO cases(post_id, analysis_id, ai_status, risk_score, priority, categories, top_category,"
                    " origin, complaints, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (post_id, analysis_id, ai_status, result.risk_score, prio, json.dumps(cats), top, origin,
                     complaints, _now(), _now()))
                case_id = cur.lastrowid
                self._log(c, actor, "case_created", case_id, origin=origin, ai_status=ai_status,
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

    FEED_TABS = ("found", "checked", "complaints", "expert", "confirmed", "rejected", "all")

    def feed(self, tab: str = "found", source_id: int | None = None, q: str | None = None, only_ads: bool = True,
             limit: int = 50, offset: int = 0, status: str | None = None) -> dict:
        """Лента: найденные посты с предварительной оценкой + состояние кейса, если инспектор уже открывал.
        status — violation | review | clean: у кейса — вывод AI-юриста, у поста без кейса — предварительная оценка."""
        where, args = [], []
        if tab == "found":
            where.append("c.id IS NULL")
            if only_ads:
                where.append("(p.ad_score >= 2 OR pa.status IN ('violation','review'))")
        elif tab == "checked":
            where.append("c.state='new' AND c.origin<>'complaint'")
        elif tab == "complaints":
            where.append("c.origin='complaint' AND c.state='new'")
        elif tab in ("expert", "confirmed", "rejected"):
            where.append("c.state=?"); args.append(tab)
        if source_id:
            where.append("p.source_id=?"); args.append(source_id)
        if q:
            where.append("p.text LIKE ?"); args.append(f"%{q}%")
        st = "COALESCE(c.ai_status, pa.status, 'clean')"  # статус, который видит инспектор в карточке ленты
        w_tab = ("WHERE " + " AND ".join(where)) if where else ""
        tab_args = list(args)
        if status:
            where.append(f"{st}=?"); args.append(status)
        w = ("WHERE " + " AND ".join(where)) if where else ""
        order = ("COALESCE(pa.risk_score,0) DESC, p.ad_score DESC, p.collected_at DESC" if tab == "found"
                 else "c.priority DESC, c.id DESC")
        base = ("FROM posts p LEFT JOIN cases c ON c.post_id=p.id LEFT JOIN sources s ON s.id=p.source_id"
                " LEFT JOIN analyses ca ON ca.id=c.analysis_id"
                " LEFT JOIN analyses pa ON pa.id=(SELECT id FROM analyses WHERE post_id=p.id AND stage IN ('prelim','triage')"
                " ORDER BY id DESC LIMIT 1)")
        with self._conn() as c:
            total = c.execute(f"SELECT COUNT(*) {base} {w}", args).fetchone()[0]
            by_status = {r[0]: r[1] for r in c.execute(f"SELECT {st}, COUNT(*) {base} {w_tab} GROUP BY 1", tab_args)}
            rows = c.execute(
                f"SELECT p.id AS post_id, p.source, p.channel, p.url, p.date, p.views, p.ad_score, p.photo_path,"
                f" p.media_url, p.collected_at, substr(p.text,1,280) AS snippet, s.kind AS source_kind, s.title AS source_title,"
                f" pa.status AS prelim_status, pa.risk_score AS prelim_risk, pa.result_json AS prelim_json,"
                f" c.id AS case_id, c.state, c.ai_status, c.risk_score, c.categories, c.origin, c.complaints,"
                f" ca.llm_model AS ai_model, json_extract(ca.result_json, '$.sensitive_content') AS sensitive"
                f" {base} {w} ORDER BY {order} LIMIT ? OFFSET ?", [*args, limit, offset]).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            pj = json.loads(d.pop("prelim_json")) if d.get("prelim_json") else {}
            d["prelim_categories"] = [v["category"] for v in pj.get("violations", [])
                                      if v["status"] != "clean" and v["category"] not in WEAK_CATEGORIES]
            d["categories"] = json.loads(d["categories"]) if d.get("categories") else []
            d["has_photo"] = media_kind(d.get("photo_path")) == "image"
            d["media_kind"] = media_kind(d.pop("photo_path")) or ("video" if d.get("media_url") else None)
            # миниатюру показываем без размытия, только если AI-юрист видел медиа и не пометил его чувствительным
            d["media_safe"] = bool(d.pop("ai_model", None)) and not d.pop("sensitive", None)
            d.pop("sensitive", None)
            items.append(d)
        cp = self.copies([d["post_id"] for d in items])
        for d in items:
            d.update(cp.get(d["post_id"], {}))
            if d.get("case_id") and d.get("dup_case") and d["dup_case"]["id"] == d["case_id"]:
                d["dup_case"] = None
        return {"total": total, "items": items,
                "status_counts": {k: by_status.get(k, 0) for k in ("violation", "review", "clean")}}

    def feed_counts(self) -> dict:
        with self._conn() as c:
            one = lambda sql: c.execute(sql).fetchone()[0]  # noqa: E731
            return {
                "found": one(f"SELECT COUNT(*) FROM posts p LEFT JOIN cases c ON c.post_id=p.id WHERE c.id IS NULL"
                             f" AND ({AD_LIKE})"),
                "checked": one("SELECT COUNT(*) FROM cases WHERE state='new' AND origin<>'complaint'"),
                "complaints": one("SELECT COUNT(*) FROM cases WHERE state='new' AND origin='complaint'"),
                "expert": one("SELECT COUNT(*) FROM cases WHERE state='expert'"),
                "confirmed": one("SELECT COUNT(*) FROM cases WHERE state='confirmed'"),
                "rejected": one("SELECT COUNT(*) FROM cases WHERE state='rejected'"),
                "all": one("SELECT COUNT(*) FROM posts"),
            }

    def post_view(self, post_id: str) -> dict | None:
        """Пост из ленты без AI: текст, медиа, бесплатная предварительная оценка, копии и контакты."""
        post = self.get_post(post_id)
        if post is None:
            return None
        root = post.get("dup_of") or post["id"]
        with self._conn() as c:
            pa = c.execute("SELECT result_json FROM analyses WHERE post_id=? AND stage IN ('prelim','triage')"
                           " ORDER BY id DESC LIMIT 1", (post_id,)).fetchone()
            case = c.execute("SELECT id, state, ai_status FROM cases WHERE post_id=?", (post_id,)).fetchone()
            group = [dict(x) for x in c.execute(
                "SELECT p.id AS post_id, p.channel, p.url, p.date, c.id AS case_id, c.state FROM posts p"
                " LEFT JOIN cases c ON c.post_id=p.id WHERE (p.id=? OR p.dup_of=? OR p.text_hash=?) AND p.id<>?"
                " ORDER BY COALESCE(p.date, p.collected_at) LIMIT 50",
                (root, root, post["text_hash"], post_id)).fetchall()]
            ents = [dict(x) for x in c.execute(  # где ещё встречается контакт — только в других каналах
                "SELECT e.kind, e.value, e.raw, (SELECT COUNT(DISTINCT e2.post_id) FROM entities e2 JOIN posts p2"
                " ON p2.id=e2.post_id WHERE e2.kind=e.kind AND e2.value=e.value AND e2.post_id<>e.post_id"
                " AND COALESCE(p2.channel,'')<>COALESCE(?,'')) AS elsewhere FROM entities e WHERE e.post_id=?",
                (post.get("channel"), post_id)).fetchall()]
        post["media_kind"] = media_kind(post.get("photo_path"))
        post["has_video"] = bool(post.get("video_path") or post.get("media_url")) and post["media_kind"] != "video"
        post["links"] = json.loads(post["links"]) if post.get("links") else []
        for k in ("photo_path", "video_path", "text_hash"):
            post.pop(k, None)
        return {"post": post, "prelim": json.loads(pa[0]) if pa else None, "case": dict(case) if case else None,
                "copy_posts": group, "entities": ents, **self.copies([post_id])[post_id]}

    def case_for_post(self, post_id: str) -> int | None:
        with self._conn() as c:
            r = c.execute("SELECT id FROM cases WHERE post_id=?", (post_id,)).fetchone()
        return r[0] if r else None

    def has_full_analysis(self, post_id: str) -> bool:
        with self._conn() as c:
            return c.execute("SELECT 1 FROM analyses WHERE post_id=? AND stage='full'", (post_id,)).fetchone() is not None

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
            root = post.get("dup_of") or post["id"]
            same_text = [dict(x) for x in c.execute(  # копии этой рекламы: тот же текст или почти тот же
                "SELECT p.id AS post_id, p.channel, p.url, p.date, c.id AS case_id FROM posts p"
                " LEFT JOIN cases c ON c.post_id=p.id WHERE (p.text_hash=? OR p.id=? OR p.dup_of=?) AND p.id<>?"
                " ORDER BY COALESCE(p.date, p.collected_at) LIMIT 50",
                (post["text_hash"], root, root, post["id"])).fetchall()]
            warnings = [dict(x) for x in c.execute("SELECT * FROM warnings WHERE case_id=? ORDER BY id DESC",
                                                    (case_id,)).fetchall()]
            audit = [dict(x) | {"details": json.loads(x["details"]) if x["details"] else None} for x in c.execute(
                "SELECT * FROM audit_log WHERE case_id=? ORDER BY id", (case_id,)).fetchall()]
        post["media_kind"] = media_kind(post.get("photo_path"))
        post["has_video"] = bool(post.get("video_path")) and post["media_kind"] != "video"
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
            photo, video = c.execute("SELECT photo_path, video_path FROM posts WHERE id=?", (post_id,)).fetchone() \
                or (None, None)
            c.execute("DELETE FROM warnings WHERE case_id=?", (case_id,))
            c.execute("DELETE FROM cases WHERE id=?", (case_id,))
            c.execute("DELETE FROM analyses WHERE post_id=?", (post_id,))
            c.execute("DELETE FROM entities WHERE post_id=?", (post_id,))
            c.execute("DELETE FROM posts WHERE id=?", (post_id,))
            self._log(c, actor, "case_deleted", case_id, reason=reason, post_id=post_id, had_media=bool(photo or video))
        for f in (photo, video):
            if f:
                Path(f).unlink(missing_ok=True)

    def add_warning(self, case_id: int, lang: str, text: str, model: str | None, actor: str | None) -> int:
        with self._conn() as c:
            cur = c.execute("INSERT INTO warnings(case_id, lang, text, model, created_by, created_at)"
                            " VALUES (?,?,?,?,?,?)", (case_id, lang, text, model, actor, _now()))
            self._log(c, actor, "warning_drafted", case_id, lang=lang, model=model)
            return cur.lastrowid

    # ---------- аналитика ----------
    def stats(self) -> dict:
        """Аналитика по реальным данным: демо-посты (id «demo-…», синтетика Instagram/OLX/ТВ) в цифры не входят,
        их количество отдаётся отдельно в «demo»."""
        real = "p.id NOT LIKE 'demo-%'"
        with self._conn() as c:
            one = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
            cj = f"FROM cases c JOIN posts p ON p.id=c.post_id WHERE {real}"
            by_state = {r[0]: r[1] for r in c.execute(f"SELECT c.state, COUNT(*) {cj} GROUP BY c.state")}
            by_ai = {r[0]: r[1] for r in c.execute(f"SELECT c.ai_status, COUNT(*) {cj} GROUP BY c.ai_status")}
            by_cat = {r[0]: r[1] for r in c.execute(
                f"SELECT j.value, COUNT(*) FROM cases c JOIN posts p ON p.id=c.post_id, json_each(c.categories) j"
                f" WHERE {real} AND c.state<>'rejected' GROUP BY j.value ORDER BY 2 DESC")}
            is_ad = f"CASE WHEN c.id IS NOT NULL OR {AD_LIKE} THEN 1 ELSE 0 END"
            # по каналам: сколько собрано, похоже на рекламу, разобрано AI, ждёт решения, решено
            by_channel = [dict(r) for r in c.execute(
                f"SELECT p.channel, MAX(p.source_id) AS source_id, COUNT(*) AS posts, SUM({is_ad}) AS ad_like,"
                " COUNT(c.id) AS reviewed, COALESCE(SUM(c.state='new'), 0) AS waiting,"
                " COALESCE(SUM(c.state IN ('confirmed','rejected','expert')), 0) AS decided,"
                " COALESCE(SUM(c.state='confirmed'), 0) AS confirmed"
                f" FROM posts p LEFT JOIN cases c ON c.post_id=p.id WHERE {real}"
                " GROUP BY p.channel ORDER BY ad_like DESC, reviewed DESC, posts DESC LIMIT 30")]
            by_day = [dict(r) for r in c.execute(
                f"SELECT substr(COALESCE(p.date, p.collected_at), 1, 10) AS day, COUNT(*) AS posts, SUM({is_ad}) AS ads,"
                f" COUNT(c.id) AS cases FROM posts p LEFT JOIN cases c ON c.post_id=p.id WHERE {real}"
                " GROUP BY day ORDER BY day")]
            untouched = one(f"SELECT COUNT(*) FROM posts p LEFT JOIN cases c ON c.post_id=p.id"
                            f" WHERE c.id IS NULL AND ({AD_LIKE}) AND {real}")
            costs = [cost_usd(m, json.loads(u)) for m, u in c.execute(
                "SELECT llm_model, json_extract(result_json, '$.llm_usage') FROM analyses"
                " WHERE stage='full' AND json_extract(result_json, '$.llm_usage') IS NOT NULL")]
            posts = one(f"SELECT COUNT(*) FROM posts p WHERE {real}")
            demo = {r[0]: r[1] for r in c.execute("SELECT source, COUNT(*) FROM posts WHERE id LIKE 'demo-%' GROUP BY source")}
            # состояние проверок по всем постам: статус кейса или предварительной оценки; «не реклама» — без признаков
            breakdown = {r[0]: r[1] for r in c.execute(
                f"SELECT CASE WHEN c.id IS NULL AND NOT ({AD_LIKE}) THEN 'not_ad'"
                " ELSE COALESCE(c.ai_status, pa.status, 'clean') END AS k, COUNT(*) FROM posts p"
                " LEFT JOIN cases c ON c.post_id=p.id"
                " LEFT JOIN analyses pa ON pa.id=(SELECT id FROM analyses WHERE post_id=p.id AND stage IN ('prelim','triage')"
                f" ORDER BY id DESC LIMIT 1) WHERE {real} GROUP BY k")}
        costs = [x for x in costs if x]  # стоимость — по всем разборам: деньги тратятся и на демо
        cases = sum(by_state.values())
        confirmed, rejected, expert = (by_state.get(k, 0) for k in ("confirmed", "rejected", "expert"))
        decided = confirmed + rejected
        return {
            "posts": posts,
            "channels": len({r["channel"] for r in by_channel if r["channel"]}),
            "cases": cases,
            # воронка: собрано -> похоже на рекламу -> разобрано AI -> решение инспектора
            "funnel": {"collected": posts, "ad_like": untouched + cases, "untouched": untouched, "reviewed": cases,
                       "waiting": by_state.get("new", 0), "decided": decided + expert,
                       "confirmed": confirmed, "rejected": rejected, "expert": expert},
            "ai_cost": {"measured": len(costs), "avg_usd": round(sum(costs) / len(costs), 4) if costs else None,
                        "total_usd": round(sum(costs), 2)},
            "status_breakdown": {k: breakdown.get(k, 0) for k in ("violation", "review", "clean", "not_ad")},
            "by_state": by_state, "by_ai_status": by_ai, "by_category": by_cat,
            "by_channel": by_channel, "by_day": by_day,
            # доля подтверждённых среди решённых — живая precision системы глазами инспектора
            "inspector_precision": round(confirmed / decided, 3) if decided else None,
            "decided": decided,
            "demo": {"posts": sum(demo.values()), "by_source": demo},
        }

    def top_links(self, min_channels: int = 2, limit: int = 30) -> list[dict]:
        """«Связи нарушителей»: контакт (телефон, @бот, сайт) из рекламы в нескольких каналах — скорее всего, один
        рекламодатель. Считаем по всем постам, похожим на рекламу, и по кейсам; кейсы показываем отдельно."""
        with self._conn() as c:
            rows = c.execute(
                "SELECT e.kind, e.value, COUNT(DISTINCT p.channel) AS channels, COUNT(DISTINCT p.id) AS posts,"
                " COUNT(DISTINCT c.id) AS cases, group_concat(DISTINCT p.channel) AS channel_list"
                " FROM entities e JOIN posts p ON p.id=e.post_id"
                " LEFT JOIN cases c ON c.post_id=p.id AND c.state<>'rejected'"
                " WHERE p.ad_score >= 2 OR c.id IS NOT NULL"
                " GROUP BY e.kind, e.value HAVING channels >= ?"
                " ORDER BY channels DESC, cases DESC, posts DESC LIMIT ?", (min_channels, limit)).fetchall()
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



def recompute_entities(store: "Store") -> int:
    """Пересчитать контакты всех постов (после изменения правил извлечения). Ссылки берутся из колонки links."""
    n = 0
    with store._conn() as c:
        rows = c.execute("SELECT id, text, channel, links FROM posts").fetchall()
        c.execute("DELETE FROM entities")
        for r in rows:
            links = json.loads(r["links"]) if r["links"] else []
            for e in extract_entities(r["text"] + ("\n" + "\n".join(links) if links else ""), own_channel=r["channel"]):
                c.execute("INSERT OR IGNORE INTO entities(post_id, kind, value, raw) VALUES (?,?,?,?)", (r["id"], e.kind, e.value, e.raw))
                n += 1
    return n
