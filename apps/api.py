"""REST API.  uvicorn apps.api:app --port 8000   ->  http://localhost:8000/docs

Доступ:
  - сайт: вход по логину и паролю, сессия в httpOnly-cookie; роли chief (начальник, все права) и inspector
    (работа с лентой и кейсами, без удаления, пользователей, источников);
  - бот и служебные скрипты: заголовок X-Service-Key = REKLAMA_SERVICE_KEY (жалобы граждан, ручной анализ);
  - без входа: только /health и /auth/login.
Первый начальник: python scripts/create_user.py --username admin --role chief  (или REKLAMA_ADMIN_PASSWORD при
пустой базе).
"""

from __future__ import annotations

import hmac
import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reklama import instagram, tv  # noqa: E402
from reklama.crawler import DEMO_SOURCES, Crawler, start_background  # noqa: E402
from reklama.monitor import BudgetExceeded, Monitor, build_analyzers  # noqa: E402
from reklama.pipeline import Analyzer  # noqa: E402
from reklama.schema import AdInput, AnalysisResult  # noqa: E402
from reklama.store import CASE_STATES, SESSION_DAYS, Store  # noqa: E402
from reklama.taxonomy import CATEGORIES, DEFAULT_FINE_BRV, FINE_BRV  # noqa: E402

log = logging.getLogger("reklama.api")
ROOT = Path(__file__).resolve().parent.parent
# файлы-доказательства отдаются только из этих папок (путь берётся из базы, но проверяем всё равно)
MEDIA_DIRS = [ROOT / "data" / "complaints", ROOT / "data" / "tg_photos"]
COOKIE = "rg_session"
state: dict = {}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
VIDEO_TYPES = {"video/mp4", "video/quicktime", "video/webm", "video/x-matroska", "video/mpeg"}
MAX_VIDEO_BYTES = 50 * 1024 * 1024
MAX_BATCH = 500
MAX_BATCH_LLM = 50
AI_DAILY_LIMIT = int(os.getenv("REKLAMA_AI_DAILY_LIMIT", "150"))  # разборов AI-юриста в день на всю систему
_login_fail: dict[str, list[float]] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    _login_fail.clear()
    triage, full = build_analyzers()
    store = Store()
    if store.count_users() == 0 and os.getenv("REKLAMA_ADMIN_PASSWORD"):
        store.create_user("admin", "Начальник", "chief", os.environ["REKLAMA_ADMIN_PASSWORD"])
    if store.count_users() == 0:
        log.warning("В базе нет пользователей — войти нельзя. Задайте REKLAMA_ADMIN_PASSWORD в .env или выполните "
                    "python scripts/create_user.py --username admin --full-name Начальник --role chief")
    if os.getenv("REKLAMA_SERVICE_KEY", "") in ("", "change-me"):
        log.warning("REKLAMA_SERVICE_KEY не задан или стандартный — бот и скрипты не смогут (или смогут слишком легко) "
                    "обращаться к API. Сгенерируйте: python -c \"import secrets;print(secrets.token_urlsafe(32))\"")
    prelim = Analyzer(ml_path=None, use_llm=False, ml=full.ml)
    crawler = Crawler(store, prelim)
    state.update(analyzer=full, triage=triage, store=store, monitor=Monitor(store, triage, full, video_fetcher=crawler.fetch_video),
                 crawler=crawler)
    stop = start_background(crawler) if os.getenv("REKLAMA_CRAWLER", "1") not in ("0", "false", "no") else None
    yield
    if stop is not None:
        stop.set()


app = FastAPI(title="Reklama Guard — мониторинг рекламы для Комитета", version="0.3.0", lifespan=lifespan)


def _store() -> Store:
    return state["store"]


# ---------- доступ ----------
def current_user(request: Request) -> dict:
    user = _store().session_user(request.cookies.get(COOKIE))
    if user is None:
        raise HTTPException(401, "not authenticated")
    return user


def chief(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "chief":
        raise HTTPException(403, "chief only")
    return user


def _service_ok(request: Request) -> bool:
    key = os.getenv("REKLAMA_SERVICE_KEY", "")
    got = request.headers.get("x-service-key", "")
    return bool(key) and hmac.compare_digest(key, got)


def service(request: Request) -> dict:
    if not _service_ok(request):
        raise HTTPException(401, "service key required")
    return {"username": "service", "full_name": "Telegram-бот", "role": "service"}


def service_or_chief(request: Request) -> dict:
    if _service_ok(request):
        return {"username": "service", "full_name": "service", "role": "service"}
    return chief(current_user(request))


def user_or_service(request: Request) -> dict:
    if _service_ok(request):
        return {"username": "service", "full_name": "service", "role": "service"}
    return current_user(request)


def _actor(user: dict) -> str:
    return user["full_name"] or user["username"]


# ---------- сервис ----------
@app.get("/health")
def health():
    an, tr = state["analyzer"], state["triage"]
    return {"ok": True, "ml": an.ml is not None, "llm": an.llm is not None, "llm_model": getattr(an.llm, "model", None),
            "triage_model": getattr(tr.llm, "model", None), "db": str(_store().path),
            # Instagram: официальный API Meta подключён или демо-данные; OLX и ТВ пока только демо / импорт
            "instagram_api": instagram.configured(), "demo_sources": DEMO_SOURCES}


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)


@app.post("/auth/login")
def login(d: LoginIn, response: Response):
    key = d.username.strip().lower()
    recent = [t for t in _login_fail.get(key, []) if time.time() - t < 300]
    if len(recent) >= 5:  # 5 неудачных попыток за 5 минут — пауза
        raise HTTPException(429, "too many attempts, try later")
    user = _store().authenticate(d.username, d.password)
    if user is None:
        _login_fail[key] = recent + [time.time()]
        raise HTTPException(401, "wrong username or password")
    _login_fail.pop(key, None)
    token = _store().create_session(user["id"])
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", max_age=SESSION_DAYS * 86400, path="/")
    _store().log(_actor(user), "login", None)
    return user


@app.post("/auth/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE)
    if token:
        _store().delete_session(token)
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/auth/me")
def me(user: dict = Depends(current_user)):
    return user | {"ai_used_today": _store().ai_reviews_today(), "ai_daily_limit": AI_DAILY_LIMIT}


# ---------- пользователи (начальник) ----------
class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    full_name: str = Field(min_length=1, max_length=100)
    role: Literal["chief", "inspector"] = "inspector"
    password: str = Field(min_length=8, max_length=200)


class UserPatch(BaseModel):
    active: bool | None = None
    role: Literal["chief", "inspector"] | None = None
    password: str | None = Field(None, min_length=8, max_length=200)
    full_name: str | None = Field(None, max_length=100)


@app.get("/users")
def users(user: dict = Depends(chief)):
    return _store().list_users()


@app.post("/users")
def create_user(d: UserIn, user: dict = Depends(chief)):
    try:
        return _store().create_user(d.username, d.full_name, d.role, d.password, actor=_actor(user))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.patch("/users/{user_id}")
def update_user(user_id: int, d: UserPatch, user: dict = Depends(chief)):
    if user_id == user["id"] and (d.active is False or d.role == "inspector"):
        raise HTTPException(400, "you cannot deactivate or demote yourself")
    try:
        return _store().update_user(user_id, _actor(user), d.active, d.role, d.password, d.full_name)
    except KeyError:
        raise HTTPException(404, "user not found")
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------- источники (просмотр — все, изменение — начальник) ----------
class SourceIn(BaseModel):
    kind: Literal["telegram", "web", "rss", "instagram", "olx", "tv", "youtube"]
    target: str = Field(min_length=3, max_length=500)
    title: str | None = Field(None, max_length=120)
    interval_min: int = Field(30, ge=5, le=1440)


class SourcePatch(BaseModel):
    active: bool | None = None
    interval_min: int | None = Field(None, ge=5, le=1440)
    title: str | None = Field(None, max_length=120)


@app.get("/sources")
def sources(user: dict = Depends(current_user)):
    return _store().list_sources()


@app.post("/sources")
def add_source(d: SourceIn, user: dict = Depends(chief)):
    try:
        return _store().add_source(d.kind, d.target, d.title, d.interval_min, _actor(user))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.patch("/sources/{source_id}")
def update_source(source_id: int, d: SourcePatch, user: dict = Depends(chief)):
    try:
        return _store().update_source(source_id, _actor(user), d.active, d.interval_min, d.title)
    except KeyError:
        raise HTTPException(404, "source not found")


@app.delete("/sources/{source_id}")
def delete_source(source_id: int, user: dict = Depends(chief)):
    _store().delete_source(source_id, _actor(user))
    return {"deleted": source_id}


class OlxItem(BaseModel):
    id: str | None = Field(None, max_length=80)
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(None, max_length=6000)
    price: str | float | None = None
    currency: str | None = Field(None, max_length=10)
    seller_type: str | None = Field(None, max_length=20)  # private | business
    url: str | None = Field(None, max_length=500)
    date: str | None = Field(None, max_length=40)


@app.post("/sources/{source_id}/import")
def import_items(source_id: int, items: list[OlxItem], user: dict = Depends(chief)):
    """Импорт объявлений OLX (выгрузка партнёрского API или собранные вручную) — до 1000 за раз."""
    src = _store().get_source(source_id)
    if src is None or src["kind"] != "olx":
        raise HTTPException(404, "olx source not found")
    if len(items) > 1000:
        raise HTTPException(413, "max 1000 items per import")
    added = state["crawler"].import_olx(src, [i.model_dump() for i in items])
    _store().mark_source_run(source_id, f"ok: +{added} (import)", added)
    return {"added": added}


@app.get("/tv/report")
def tv_report(source_id: int, day: str | None = None, user: dict = Depends(current_user)):
    """Отчёт по эфиру телеканала за сутки (ст. 27): доля рекламы по часам и за день, громкость, нарушения."""
    src = _store().get_source(source_id)
    if src is None or src["kind"] != "tv":
        raise HTTPException(404, "tv source not found")
    days = _store().tv_days(source_id)
    if not day:  # по умолчанию — последние полные сутки эфира (сегодняшние ещё идут), иначе самый свежий день
        full = [d for d in days if tv.report(_store().tv_segments(source_id, d), d)["air_seconds"] >= 20 * 3600]
        day = full[0] if full else (days[0] if days else tv.local_day())
    rep = tv.report(_store().tv_segments(source_id, day), day)
    return rep | {"source": {"id": src["id"], "title": src.get("title") or src["target"]}, "days": days,
                  "demo": DEMO_SOURCES}


@app.post("/sources/{source_id}/run")
def run_source(source_id: int, user: dict = Depends(chief)):
    """Обойти источник сейчас, не дожидаясь расписания."""
    src = _store().get_source(source_id)
    if src is None:
        raise HTTPException(404, "source not found")
    added, status = state["crawler"].run_source(src)
    return {"added": added, "status": status}


# ---------- лента ----------
@app.get("/feed")
def feed(tab: Literal["found", "checked", "complaints", "expert", "confirmed", "rejected", "all"] = "found",
         source_id: int | None = None, q: str | None = None, only_ads: bool = True,
         status: Literal["violation", "review", "clean"] | None = None,
         limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), user: dict = Depends(current_user)):
    """Найденная реклама. found — ещё без AI (по предварительной оценке), остальные вкладки — кейсы.
    status — фильтр по статусу; status_counts — сколько постов каждого статуса во вкладке (без фильтра статуса)."""
    return _store().feed(tab, source_id, q, only_ads, limit, offset, status) | {"counts": _store().feed_counts()}


@app.get("/posts/{post_id}")
def view_post(post_id: str, user: dict = Depends(current_user)):
    """Посмотреть пост из ленты без AI-разбора: текст, фото/видео, предварительная оценка, копии рекламы."""
    v = _store().post_view(post_id)
    if v is None:
        raise HTTPException(404, "post not found")
    return v


@app.get("/posts/{post_id}/media")
def post_media(post_id: str, kind: Literal["main", "video"] = "main", user: dict = Depends(current_user)):
    """Фото поста или его видео. Видео Telegram скачивается при первом просмотре (AI при этом не вызывается)."""
    post = _store().get_post(post_id)
    if post is None:
        raise HTTPException(404, "post not found")
    path = post.get("photo_path") if kind == "main" else post.get("video_path")
    if kind == "video" and not path and post.get("media_url"):
        path = state["crawler"].fetch_video(post)
        if path:
            _store().set_post_video(post_id, path)
    return _media_file(path)


def _media_file(path: str | None) -> FileResponse:
    if not path:
        raise HTTPException(404, "no media")
    p = Path(path).resolve()
    if not any(p.is_relative_to(d.resolve()) for d in MEDIA_DIRS) or not p.is_file():
        raise HTTPException(404, "no media")
    return FileResponse(p)


@app.post("/feed/{post_id}/open")
def open_post(post_id: str, user: dict = Depends(current_user)):
    """Инспектор открыл пост: AI-юрист проверяет его сейчас (один раз), возвращается id кейса."""
    try:
        case_id = state["monitor"].review(post_id, _actor(user), AI_DAILY_LIMIT)
    except KeyError:
        raise HTTPException(404, "post not found")
    except BudgetExceeded:
        raise HTTPException(429, f"AI daily limit reached ({AI_DAILY_LIMIT})")
    return {"case_id": case_id}


@app.get("/categories")
def categories(user: dict = Depends(user_or_service)):
    return [c.__dict__ | {"fine_brv": FINE_BRV.get(c.id, DEFAULT_FINE_BRV)} for c in CATEGORIES]


# ---------- кейсы ----------
@app.get("/cases")
def list_cases(state_: str | None = Query("new", alias="state"), category: str | None = None,
               channel: str | None = None, ai_status: Literal["violation", "review", "clean"] | None = None,
               origin: Literal["monitoring", "complaint"] | None = None, q: str | None = None,
               limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), user: dict = Depends(current_user)):
    if state_ not in (*CASE_STATES, "all", None):
        raise HTTPException(400, f"state must be one of {CASE_STATES} or all")
    return _store().list_cases(state=None if state_ == "all" else state_, category=category, channel=channel,
                               ai_status=ai_status, origin=origin, q=q, limit=limit, offset=offset)


@app.get("/cases/{case_id}")
def get_case(case_id: int, user: dict = Depends(user_or_service)):
    card = _store().get_case(case_id)
    if card is None:
        raise HTTPException(404, "case not found")
    return card


@app.get("/cases/{case_id}/media")
def case_media(case_id: int, kind: Literal["main", "video"] = "main", user: dict = Depends(current_user)):
    card = _store().get_case(case_id)
    return _media_file((card or {}).get("post", {}).get("photo_path" if kind == "main" else "video_path"))


class DecisionIn(BaseModel):
    action: Literal["confirm", "reject", "expert", "reopen"]
    note: str | None = Field(None, max_length=2000)
    categories: list[str] | None = None


@app.post("/cases/{case_id}/decision")
def decide(case_id: int, d: DecisionIn, user: dict = Depends(current_user)):
    try:
        return _store().decide(case_id, d.action, _actor(user), d.note, d.categories)
    except KeyError:
        raise HTTPException(404, "case not found")
    except ValueError as e:
        raise HTTPException(400, str(e))


class DeleteIn(BaseModel):
    reason: Literal["spam", "inappropriate", "duplicate", "test", "other"] = "other"


@app.delete("/cases/{case_id}")
def delete_case(case_id: int, d: DeleteIn, user: dict = Depends(chief)):
    try:
        _store().delete_case(case_id, _actor(user), d.reason)
    except KeyError:
        raise HTTPException(404, "case not found")
    return {"deleted": case_id}


class WarningIn(BaseModel):
    lang: Literal["uz", "ru"] = "uz"


@app.get("/cases/{case_id}/translation")
def case_translation(case_id: int, lang: Literal["uz", "ru"] = "uz", user: dict = Depends(current_user)):
    """Вывод и пояснения AI-юриста на языке интерфейса (перевод Haiku, кэшируется на разбор и язык)."""
    store = _store()
    card = store.get_case(case_id)
    if card is None:
        raise HTTPException(404, "case not found")
    an, aid = card["analysis"], card["case"]["analysis_id"]
    if not an or not aid:
        raise HTTPException(404, "no analysis")
    cached = store.get_translation(aid, lang)
    if cached:
        return cached | {"cached": True}
    if state["analyzer"].llm is None:
        raise HTTPException(503, "LLM is not configured")
    from reklama.llm import translate_analysis

    expl = {v["category"]: v["explanation"] for v in an.get("violations", []) if v.get("explanation") and v["status"] != "clean"}
    try:
        res = translate_analysis(state["analyzer"].llm.client, an.get("summary") or "", expl, lang)
    except Exception as e:
        raise HTTPException(502, f"LLM error: {type(e).__name__}")
    store.save_translation(aid, lang, res)
    return res | {"cached": False}


@app.post("/cases/{case_id}/warning")
def draft_warning(case_id: int, w: WarningIn, user: dict = Depends(current_user)):
    store = _store()
    card = store.get_case(case_id)
    if card is None:
        raise HTTPException(404, "case not found")
    if card["case"]["state"] != "confirmed":
        raise HTTPException(409, "warning can be drafted only for a confirmed case")
    if state["analyzer"].llm is None:
        raise HTTPException(503, "LLM is not configured")
    from reklama.warning import draft_warning as _draft

    try:
        text, model = _draft(card, w.lang, client=state["analyzer"].llm.client)
    except Exception as e:
        raise HTTPException(502, f"LLM error: {type(e).__name__}")
    wid = store.add_warning(case_id, w.lang, text, model, _actor(user))
    return {"id": wid, "lang": w.lang, "text": text, "model": model}


# ---------- выгрузка для Комитета (CSV для Excel: «;», UTF-8 с BOM) ----------
STATE_RU = {"new": "новый", "confirmed": "подтверждён", "rejected": "отклонён", "expert": "на экспертизе"}
AI_RU = {"violation": "признаки нарушения", "review": "на проверку", "clean": "нарушений не выявлено"}


def _csv(name: str, header: list[str], rows: list[list]) -> StreamingResponse:
    import csv
    import io

    buf = io.StringIO()
    buf.write("\ufeff")  # BOM: Excel открывает UTF-8 с кириллицей и узбекскими буквами без «кракозябр»
    w = csv.writer(buf, delimiter=";")
    w.writerow(header)
    w.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/export/cases.csv")
def export_cases(state: Literal["confirmed", "expert", "new", "rejected", "all"] = "confirmed",
                 user: dict = Depends(current_user)):
    """Реестр кейсов: решение, источник, категории, статьи, штраф ст. 47, цитаты, контакты — для отчёта Комитета."""
    rows = _store().export_cases(None if state == "all" else (state,))
    cat_name = {c.id: c.name_ru for c in CATEGORIES}
    _store().log(_actor(user), "export_cases", None, state=state, rows=len(rows))
    return _csv(f"reklama_guard_cases_{state}.csv",
                ["Кейс №", "Состояние", "Решение принял", "Дата решения", "Источник", "Канал", "Ссылка", "Дата публикации",
                 "Категории", "Статьи ЗРУ-776", "Штраф, БРВ (ст. 47)", "Вывод AI", "Риск", "Цитаты-доказательства",
                 "Вывод AI-юриста", "Комментарий инспектора", "Контакты рекламодателя", "Копий рекламы"],
                [[r["case_id"], STATE_RU.get(r["state"], r["state"]), r["decided_by"] or "", r["decided_at"] or "",
                  r["source"] or "", r["channel"] or "", r["url"] or "", r["date"] or "",
                  ", ".join(cat_name.get(x, x) for x in r["categories"]), ", ".join(map(str, r["articles"])),
                  r["fine_brv"] or "", AI_RU.get(r["ai_status"], r["ai_status"]), f"{round((r['risk'] or 0) * 100)}%",
                  " | ".join(r["quotes"]), r["summary"], r["note"], ", ".join(r["contacts"]), r["copies"]] for r in rows])


@app.get("/export/blocking.csv")
def export_blocking(user: dict = Depends(current_user)):
    """«Пакет на блокировку»: реклама азартных игр и ставок (ст. 46) — ресурсы, контакты, доказательства."""
    rows = _store().export_cases(("confirmed", "expert", "new"), category="gambling", violation_only=True)
    _store().log(_actor(user), "export_blocking", None, rows=len(rows))
    return _csv("reklama_guard_blocking_art46.csv",
                ["Кейс №", "Состояние", "Канал / ресурс", "Ссылка на материал", "Дата", "Контакты (боты, сайты, телефоны)",
                 "Цитаты-доказательства", "Основание", "Вывод AI-юриста"],
                [[r["case_id"], STATE_RU.get(r["state"], r["state"]), r["channel"] or r["source"] or "", r["url"] or "",
                  r["date"] or "", ", ".join(r["contacts"]), " | ".join(r["quotes"]),
                  "ст. 46 ЗРУ-776: реклама азартных и основанных на риске игр запрещена", r["summary"]] for r in rows])


# ---------- аналитика и связи ----------
@app.get("/stats")
def stats(user: dict = Depends(current_user)):
    s = _store()
    # реальные источники: демо (Instagram без токена, OLX и ТВ в демо-режиме) в счёт не идут
    real_src = [x for x in s.list_sources() if not (DEMO_SOURCES and (x["kind"] in ("olx", "tv")
                or (x["kind"] == "instagram" and not instagram.configured())))]
    return s.stats() | {"sources": len(real_src), "feed": s.feed_counts(),
                        "ai_used_today": s.ai_reviews_today(), "ai_daily_limit": AI_DAILY_LIMIT}


@app.get("/links")
def links(min_channels: int = Query(2, ge=1), limit: int = Query(30, ge=1, le=200), user: dict = Depends(current_user)):
    return _store().top_links(min_channels=min_channels, limit=limit)


@app.get("/links/{kind}/{value}")
def link_detail(kind: Literal["phone", "telegram", "instagram", "domain"], value: str, user: dict = Depends(current_user)):
    return _store().link_detail(kind, value)


# ---------- жалобы граждан (только бот, по служебному ключу) ----------
class ComplaintIn(BaseModel):
    text: str = Field("", max_length=10_000)
    url: str | None = Field(None, max_length=500)
    channel: str | None = Field(None, max_length=100)
    source: str = "complaint"


def _complaint_out(r: dict) -> dict:
    res = r.get("result")
    return {"case_id": r.get("case_id"), "merged": r.get("merged"), "status": res.status if res else None,
            "categories": [v.category for v in res.violations] if res else None}


async def _read_image(file: UploadFile) -> bytes:
    if file.content_type not in IMAGE_TYPES:
        raise HTTPException(415, f"unsupported type {file.content_type}")
    data = await file.read()
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "image too large (max 5 MB)")
    return data


async def _read_video(file: UploadFile) -> bytes:
    if file.content_type not in VIDEO_TYPES:
        raise HTTPException(415, f"unsupported type {file.content_type}")
    data = await file.read()
    if len(data) > MAX_VIDEO_BYTES:
        raise HTTPException(413, "video too large (max 50 MB)")
    return data


@app.post("/complaints")
def complaint(c: ComplaintIn, user: dict = Depends(service)):
    if not c.text.strip() and not c.url:
        raise HTTPException(400, "text or url required")
    return _complaint_out(state["monitor"].complaint(c.text or c.url or "", url=c.url, source=c.source, channel=c.channel))


@app.post("/complaints/image")
async def complaint_image(file: UploadFile = File(...), text: str = Form(""), url: str | None = Form(None),
                          channel: str | None = Form(None), source: str = Form("complaint"), user: dict = Depends(service)):
    data = await _read_image(file)
    return _complaint_out(state["monitor"].complaint(text, url=url, image=data, image_media_type=file.content_type,
                                                     source=source, channel=channel))


@app.post("/complaints/video")
async def complaint_video(file: UploadFile = File(...), text: str = Form(""), url: str | None = Form(None),
                          channel: str | None = Form(None), source: str = Form("complaint"), user: dict = Depends(service)):
    data = await _read_video(file)
    return _complaint_out(state["monitor"].complaint(text, url=url, video=data, source=source, channel=channel))


# ---------- служебное: ручной анализ и импорт (бот, скрипты, начальник) ----------
@app.post("/analyze", response_model=AnalysisResult)
def analyze(ad: AdInput, user: dict = Depends(service_or_chief)):
    if not ad.text.strip():
        raise HTTPException(400, "text is empty")
    return state["analyzer"].analyze(ad.text, source=ad.source, use_llm=ad.use_llm)


@app.post("/analyze/image", response_model=AnalysisResult)
async def analyze_image(file: UploadFile = File(...), text: str = Form(""), source: str | None = Form(None),
                        use_llm: bool | None = Form(None), user: dict = Depends(service_or_chief)):
    data = await _read_image(file)
    return state["analyzer"].analyze(text, image=data, image_media_type=file.content_type, source=source, use_llm=use_llm)


@app.post("/analyze/video", response_model=AnalysisResult)
async def analyze_video(file: UploadFile = File(...), text: str = Form(""), source: str | None = Form(None),
                        use_llm: bool | None = Form(None), user: dict = Depends(service_or_chief)):
    data = await _read_video(file)
    return state["analyzer"].analyze(text, video=data, source=source, use_llm=use_llm)


@app.post("/analyze/batch", response_model=list[AnalysisResult])
def analyze_batch(ads: list[AdInput], use_llm: bool = False, user: dict = Depends(service_or_chief)):
    if len(ads) > MAX_BATCH:
        raise HTTPException(413, f"max {MAX_BATCH} items per batch")
    llm_flags = [use_llm if a.use_llm is None else a.use_llm for a in ads]
    if sum(llm_flags) > MAX_BATCH_LLM:
        raise HTTPException(413, f"max {MAX_BATCH_LLM} items with LLM per batch")
    an = state["analyzer"]
    return [an.analyze(a.text, source=a.source, use_llm=f) for a, f in zip(ads, llm_flags)]


class PostIn(BaseModel):
    id: str
    text: str = ""
    source: str | None = "telegram"
    channel: str | None = None
    url: str | None = None
    date: str | None = None
    views: int | None = None


@app.post("/posts")
def ingest_posts(posts: list[PostIn], user: dict = Depends(service_or_chief)):
    """Импорт собранных постов (JSON: id, text, channel, url, date, views, photo). Повторные id пропускаются."""
    # как у сборщика: оценка «похоже на рекламу» и предварительный анализ без LLM
    return {"added": state["crawler"]._ingest({"id": None}, [p.model_dump() for p in posts])}
