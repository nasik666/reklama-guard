"""REST API.  uvicorn apps.api:app --reload --port 8000   ->  http://localhost:8000/docs

Без авторизации: рассчитано на демо на одном ноутбуке (localhost). Перед пилотом нужны вход инспекторов,
роли и лимиты — см. docs/ROADMAP.md.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reklama.monitor import Monitor, build_analyzers  # noqa: E402
from reklama.schema import AdInput, AnalysisResult  # noqa: E402
from reklama.store import CASE_STATES, Store  # noqa: E402
from reklama.taxonomy import CATEGORIES, DEFAULT_FINE_BRV, FINE_BRV  # noqa: E402

log = logging.getLogger("reklama.api")
ROOT = Path(__file__).resolve().parent.parent
# файлы-доказательства отдаются только из этих папок (путь берётся из базы, но проверяем всё равно)
MEDIA_DIRS = [ROOT / "data" / "complaints", ROOT / "data" / "tg_photos"]
state: dict = {}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
VIDEO_TYPES = {"video/mp4", "video/quicktime", "video/webm", "video/x-matroska", "video/mpeg"}
MAX_VIDEO_BYTES = 50 * 1024 * 1024
MAX_BATCH = 500
MAX_BATCH_LLM = 50  # защита бюджета: пакет с LLM не больше 50 объявлений за запрос


@asynccontextmanager
async def lifespan(app: FastAPI):
    triage, full = build_analyzers()
    store = Store()
    state.update(analyzer=full, triage=triage, store=store, monitor=Monitor(store, triage, full),
                 run={"running": False, "last": None, "started_at": None}, run_lock=threading.Lock())
    yield


app = FastAPI(title="Reklama Guard — AI-17: выявление недобросовестной рекламы", version="0.2.0", lifespan=lifespan)


def _store() -> Store:
    return state["store"]


# ---------- сервис ----------
@app.get("/health")
def health():
    an, tr = state["analyzer"], state["triage"]
    return {"ok": True, "ml": an.ml is not None,
            "llm": an.llm is not None, "llm_model": getattr(an.llm, "model", None),
            "triage_model": getattr(tr.llm, "model", None), "db": str(_store().path)}


@app.get("/categories")
def categories():
    return [c.__dict__ | {"fine_brv": FINE_BRV.get(c.id, DEFAULT_FINE_BRV)} for c in CATEGORIES]


# ---------- самопроверка (результат не сохраняется и инспекторам не виден) ----------
@app.post("/analyze", response_model=AnalysisResult)
def analyze(ad: AdInput):
    if not ad.text.strip():
        raise HTTPException(400, "text is empty")
    return state["analyzer"].analyze(ad.text, source=ad.source, use_llm=ad.use_llm)


async def _read_image(file: UploadFile) -> bytes:
    if file.content_type not in IMAGE_TYPES:
        raise HTTPException(415, f"unsupported type {file.content_type}")
    data = await file.read()
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "image too large (max 5 MB)")
    return data


@app.post("/analyze/image", response_model=AnalysisResult)
async def analyze_image(file: UploadFile = File(...), text: str = Form(""), source: str | None = Form(None),
                        use_llm: bool | None = Form(None)):
    data = await _read_image(file)
    return state["analyzer"].analyze(text, image=data, image_media_type=file.content_type, source=source,
                                     use_llm=use_llm)


async def _read_video(file: UploadFile) -> bytes:
    if file.content_type not in VIDEO_TYPES:
        raise HTTPException(415, f"unsupported type {file.content_type}")
    data = await file.read()
    if len(data) > MAX_VIDEO_BYTES:
        raise HTTPException(413, "video too large (max 50 MB)")
    return data


@app.post("/analyze/video", response_model=AnalysisResult)
async def analyze_video(file: UploadFile = File(...), text: str = Form(""), source: str | None = Form(None),
                        use_llm: bool | None = Form(None)):
    """Видео: кадры смотрит AI-юрист, речь распознаёт локальный Whisper. Ничего не сохраняется."""
    data = await _read_video(file)
    return state["analyzer"].analyze(text, video=data, source=source, use_llm=use_llm)


@app.post("/analyze/batch", response_model=list[AnalysisResult])
def analyze_batch(ads: list[AdInput], use_llm: bool = False):
    """Пакетная проверка без сохранения. По умолчанию без LLM; с LLM — не больше 50 объявлений."""
    if len(ads) > MAX_BATCH:
        raise HTTPException(413, f"max {MAX_BATCH} items per batch")
    llm_flags = [use_llm if a.use_llm is None else a.use_llm for a in ads]
    if sum(llm_flags) > MAX_BATCH_LLM:
        raise HTTPException(413, f"max {MAX_BATCH_LLM} items with LLM per batch")
    an = state["analyzer"]
    return [an.analyze(a.text, source=a.source, use_llm=f) for a, f in zip(ads, llm_flags)]


# ---------- мониторинг ----------
class PostIn(BaseModel):
    id: str
    text: str = ""
    source: str | None = "telegram"
    channel: str | None = None
    url: str | None = None
    date: str | None = None
    views: int | None = None
    photo: str | None = None


@app.post("/posts")
def ingest_posts(posts: list[PostIn]):
    """Загрузить собранные посты (формат collect_telegram.py). Повторные id пропускаются."""
    return {"added": _store().add_posts([p.model_dump() for p in posts])}


def _monitor_job(limit: int, full_limit: int | None) -> None:
    run = state["run"]
    try:
        rep = state["monitor"].run(limit=limit, full_limit=full_limit)
        run["last"] = rep.__dict__ | {"finished_at": time.time()}
    except Exception as e:
        log.exception("monitor run failed")
        run["last"] = {"error": f"{type(e).__name__}: {e}", "finished_at": time.time()}
    finally:
        run["running"] = False


@app.post("/monitor/run")
def monitor_run(limit: int = Query(100, ge=1, le=2000), full_limit: int | None = Query(None, ge=0, le=500)):
    """Запустить обработку новых постов в фоне. Статус — GET /monitor/status."""
    with state["run_lock"]:
        if state["run"]["running"]:
            raise HTTPException(409, "monitor run already in progress")
        state["run"].update(running=True, started_at=time.time())
    threading.Thread(target=_monitor_job, args=(limit, full_limit), daemon=True).start()
    return {"started": True, "pending": len(_store().pending_posts("triage", limit))}


@app.get("/monitor/status")
def monitor_status():
    return state["run"] | {"pending": len(_store().pending_posts("triage", 10_000))}


# ---------- кабинет инспектора ----------
@app.get("/cases")
def list_cases(state_: str | None = Query("new", alias="state"), category: str | None = None,
               channel: str | None = None, ai_status: Literal["violation", "review"] | None = None,
               origin: Literal["monitoring", "complaint"] | None = None, q: str | None = None,
               limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    """Очередь кейсов по приоритету. state=all — все состояния."""
    if state_ not in (*CASE_STATES, "all", None):
        raise HTTPException(400, f"state must be one of {CASE_STATES} or all")
    return _store().list_cases(state=None if state_ == "all" else state_, category=category, channel=channel,
                               ai_status=ai_status, origin=origin, q=q, limit=limit, offset=offset)


@app.get("/cases/{case_id}")
def get_case(case_id: int):
    card = _store().get_case(case_id)
    if card is None:
        raise HTTPException(404, "case not found")
    return card


@app.get("/cases/{case_id}/media")
def case_media(case_id: int):
    """Приложенная картинка или видео кейса (жалоба из бота, фото из мониторинга)."""
    card = _store().get_case(case_id)
    path = (card or {}).get("post", {}).get("photo_path")
    if not path:
        raise HTTPException(404, "no media")
    p = Path(path).resolve()
    if not any(p.is_relative_to(d.resolve()) for d in MEDIA_DIRS) or not p.is_file():
        raise HTTPException(404, "no media")
    return FileResponse(p)


class DecisionIn(BaseModel):
    action: Literal["confirm", "reject", "expert", "reopen"]
    inspector: str = Field(min_length=1, max_length=100)
    note: str | None = Field(None, max_length=2000)
    categories: list[str] | None = None  # инспектор может уточнить категории при подтверждении


@app.post("/cases/{case_id}/decision")
def decide(case_id: int, d: DecisionIn):
    try:
        return _store().decide(case_id, d.action, d.inspector, d.note, d.categories)
    except KeyError:
        raise HTTPException(404, "case not found")
    except ValueError as e:
        raise HTTPException(400, str(e))


class DeleteIn(BaseModel):
    inspector: str = Field(min_length=1, max_length=100)
    reason: Literal["spam", "inappropriate", "duplicate", "test", "other"] = "other"


@app.delete("/cases/{case_id}")
def delete_case(case_id: int, d: DeleteIn):
    """Удалить кейс (спам, троллинг, недопустимый контент). В журнале остаётся запись без содержимого."""
    try:
        _store().delete_case(case_id, d.inspector, d.reason)
    except KeyError:
        raise HTTPException(404, "case not found")
    return {"deleted": case_id}


class WarningIn(BaseModel):
    lang: Literal["uz", "ru"] = "uz"
    inspector: str = Field(min_length=1, max_length=100)


@app.post("/cases/{case_id}/warning")
def draft_warning(case_id: int, w: WarningIn):
    """Черновик предупреждения (LLM). Доступен для подтверждённых кейсов."""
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
    wid = store.add_warning(case_id, w.lang, text, model, w.inspector)
    return {"id": wid, "lang": w.lang, "text": text, "model": model}


# ---------- аналитика и связи ----------
@app.get("/stats")
def stats():
    return _store().stats()


@app.get("/links")
def links(min_channels: int = Query(2, ge=1), limit: int = Query(30, ge=1, le=200)):
    """Контакты (телефон, @бот, сайт), которые встречаются в рекламе с кейсами в нескольких каналах."""
    return _store().top_links(min_channels=min_channels, limit=limit)


@app.get("/links/{kind}/{value}")
def link_detail(kind: Literal["phone", "telegram", "instagram", "domain"], value: str):
    return _store().link_detail(kind, value)


# ---------- жалобы граждан ----------
class ComplaintIn(BaseModel):
    text: str = Field("", max_length=10_000)
    url: str | None = Field(None, max_length=500)
    channel: str | None = Field(None, max_length=100)  # если гражданин переслал пост из канала
    source: str = "complaint"


def _complaint_out(r: dict) -> dict:
    res = r.get("result")
    return {"case_id": r.get("case_id"), "merged": r.get("merged"),
            "status": res.status if res else None,
            "categories": [v.category for v in res.violations] if res else None}


@app.post("/complaints")
def complaint(c: ComplaintIn):
    if not c.text.strip() and not c.url:
        raise HTTPException(400, "text or url required")
    return _complaint_out(state["monitor"].complaint(c.text or c.url or "", url=c.url, source=c.source,
                                                     channel=c.channel))


@app.post("/complaints/video")
async def complaint_video(file: UploadFile = File(...), text: str = Form(""), url: str | None = Form(None),
                          channel: str | None = Form(None), source: str = Form("complaint")):
    data = await _read_video(file)
    return _complaint_out(state["monitor"].complaint(text, url=url, video=data, source=source, channel=channel))


@app.post("/complaints/image")
async def complaint_image(file: UploadFile = File(...), text: str = Form(""), url: str | None = Form(None),
                          channel: str | None = Form(None), source: str = Form("complaint")):
    data = await _read_image(file)
    return _complaint_out(state["monitor"].complaint(text, url=url, image=data, image_media_type=file.content_type,
                                                     source=source, channel=channel))
