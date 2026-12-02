from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Layer = Literal["rules", "ml", "llm"]
Status = Literal["violation", "review", "clean"]


class Evidence(BaseModel):
    source: Layer
    quote: str
    start: int | None = None  # смещения в той строке, где найдено (см. `in_text`)
    end: int | None = None
    in_text: Literal["original", "normalized"] = "original"
    note: str | None = None


class Violation(BaseModel):
    category: str
    name_ru: str
    articles: list[int]
    status: Status
    confidence: float
    layer_scores: dict[str, float]
    evidence: list[Evidence] = Field(default_factory=list)
    explanation: str | None = None


class AnalysisResult(BaseModel):
    text: str
    normalized_text: str
    lang: str
    status: Status
    risk_score: float
    violations: list[Violation]
    summary: str | None = None
    layers_used: list[Layer]
    errors: dict[str, str] = Field(default_factory=dict)
    latency_ms: int = 0
    is_ad: bool | None = None       # мнение LLM: реклама ли это вообще (None — LLM не запускалась)
    sensitive_content: bool | None = None  # нагота, насилие, шок — медиа скрывается в интерфейсе до клика
    own_seller_page: bool | None = None  # ст. 2 п. 9: собственная страница продавца — серая зона, максимум «на проверку»
    llm_model: str | None = None
    llm_usage: dict[str, int] = Field(default_factory=dict)  # токены разбора: input/output/cache_read/cache_write


class AdInput(BaseModel):
    text: str = ""
    source: str | None = None  # telegram / instagram / olx / uzum / web ...
    url: str | None = None
    use_llm: bool | None = None  # None -> по умолчанию анализатора
