"""REST API.  uvicorn apps.api:app --reload --port 8000   ->  http://localhost:8000/docs"""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reklama.pipeline import Analyzer  # noqa: E402
from reklama.schema import AdInput, AnalysisResult  # noqa: E402
from reklama.taxonomy import CATEGORIES  # noqa: E402

state: dict = {}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["analyzer"] = Analyzer()
    yield


app = FastAPI(title="Reklama Guard — AI-17: выявление недобросовестной рекламы", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health():
    an: Analyzer = state["analyzer"]
    return {"ok": True, "ml": an.ml is not None, "llm": an.llm is not None}


@app.get("/categories")
def categories():
    return [c.__dict__ for c in CATEGORIES]


@app.post("/analyze", response_model=AnalysisResult)
def analyze(ad: AdInput):
    if not ad.text.strip():
        raise HTTPException(400, "text is empty")
    return state["analyzer"].analyze(ad.text, source=ad.source, use_llm=ad.use_llm)


@app.post("/analyze/image", response_model=AnalysisResult)
async def analyze_image(file: UploadFile = File(...), text: str = Form(""), source: str | None = Form(None),
                        use_llm: bool | None = Form(None)):
    if file.content_type not in IMAGE_TYPES:
        raise HTTPException(415, f"unsupported type {file.content_type}")
    data = await file.read()
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "image too large (max 5 MB)")
    return state["analyzer"].analyze(text, image=data, image_media_type=file.content_type, source=source, use_llm=use_llm)


@app.post("/analyze/batch", response_model=list[AnalysisResult])
def analyze_batch(ads: list[AdInput], use_llm: bool = False):
    """Пакетная проверка. По умолчанию без LLM (быстро и бесплатно) — LLM включайте точечно."""
    if len(ads) > 500:
        raise HTTPException(413, "max 500 items per batch")
    an: Analyzer = state["analyzer"]
    return [an.analyze(a.text, source=a.source, use_llm=use_llm if a.use_llm is None else a.use_llm) for a in ads]
