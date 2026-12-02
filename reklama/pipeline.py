"""Оркестратор: OCR -> нормализация -> правила -> ML -> LLM -> слияние оценок -> объяснимый результат."""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path

from .ml import MLClassifier
from .normalize import normalize
from .rules import apply_rules, rule_scores
from .schema import AnalysisResult, Evidence, Violation
from .taxonomy import BY_ID, CATEGORY_IDS, OWN_PAGE_ALWAYS_APPLIES, OWN_PAGE_NOT_APPLICABLE, REVIEW_ONLY

log = logging.getLogger("reklama")

# Категории, которые не влияют на общий статус (только информируют инспектора)
WEAK_CATEGORIES = {"language_requirement"}

DEFAULT_ML_PATH = Path(__file__).resolve().parent.parent / "models" / "ml.joblib"


@dataclass
class FusionConfig:
    violation_threshold: float = 0.5
    review_threshold: float = 0.3
    ml_min: float = 0.6         # ниже — вклад ML игнорируется. Высокий порог, пока ML обучен на десятках
                                # примеров (CV micro-F1 ≈ 0.2); снизить после обучения на реальной разметке
    prior_weight_with_llm: float = 0.6  # насколько правила+ML влияют, если LLM уже отработала
    llm_unsure: float = 0.4     # уверенность LLM «low» (см. llm.CONFIDENCE) — максимум «на проверку»


def noisy_or(*ps: float) -> float:
    acc = 1.0
    for p in ps:
        acc *= 1 - max(0.0, min(1.0, p))
    return 1 - acc


def _status(score: float, cfg: FusionConfig) -> str:
    if score >= cfg.violation_threshold:
        return "violation"
    if score >= cfg.review_threshold:
        return "review"
    return "clean"


def _find(quote: str, text: str) -> tuple[int, int] | None:
    i = text.lower().find(quote.lower().strip())
    return (i, i + len(quote.strip())) if quote.strip() and i >= 0 else None


class Analyzer:
    def __init__(
        self,
        ml_path: str | Path | None = DEFAULT_ML_PATH,
        use_llm: bool | None = None,
        fusion: FusionConfig | None = None,
        layers: tuple[str, ...] = ("rules", "ml", "llm"),
        llm_model: str | None = None,
        llm_effort: str | None = None,
        ml: MLClassifier | None = None,
    ):
        self.fusion = fusion or FusionConfig()
        self.layers = layers
        self.ml: MLClassifier | None = ml if "ml" in layers else None
        if self.ml is not None:
            pass  # общий экземпляр ML (не грузим модель второй раз)
        elif "ml" in layers and ml_path and Path(ml_path).exists():
            self.ml = MLClassifier.load(ml_path)
        elif "ml" in layers and ml_path:  # ml_path=None — анализатор намеренно без своей модели
            log.warning("ML model not found at %s — run scripts/train.py; ML layer disabled", ml_path)

        if use_llm is None:
            use_llm = os.getenv("REKLAMA_USE_LLM", "1") not in ("0", "false", "no")
        self.llm = None
        if use_llm and "llm" in layers:
            try:
                from .llm import LLMAnalyzer

                kw = {k: v for k, v in (("model", llm_model), ("effort", llm_effort)) if v}
                self.llm = LLMAnalyzer(**kw)
            except Exception as e:  # нет ключа/SDK — работаем офлайн
                log.warning("LLM layer disabled: %s", e)

    def analyze(
        self,
        text: str = "",
        image: bytes | None = None,
        image_media_type: str = "image/jpeg",
        source: str | None = None,
        use_llm: bool | None = None,
        channel: str | None = None,
        video: bytes | None = None,
    ) -> AnalysisResult:
        t0 = time.time()
        errors: dict[str, str] = {}
        layers_used: list[str] = []
        llm_on = self.llm is not None and (use_llm if use_llm is not None else True)
        image_analyzed = False
        frames: list[tuple[bytes, str]] = []
        if video is not None:  # видео: речь -> текст (локальный Whisper), кадры -> картинки для LLM
            from .media import extract_video

            try:
                vc = extract_video(video)
                frames = [(f, "image/jpeg") for f in vc.frames]
                if vc.transcript:
                    text = f"{text}\n[Речь в видео]: {vc.transcript}".strip()
                errors.update({f"video_{k}": v for k, v in vc.errors.items()})
            except Exception as e:
                errors["video"] = f"{type(e).__name__}: {e}"

        # OCR для изображений: текст нужен правилам и ML
        ocr_usage: dict[str, int] = {}
        if image and llm_on:
            try:
                ocr = self.llm.transcribe_image(image, image_media_type, usage_out=ocr_usage)
                text = f"{text}\n{ocr}".strip() if ocr else text
                image_analyzed = image_analyzed or bool(ocr)
            except Exception as e:
                errors["ocr"] = str(e)

        nt = normalize(text)

        # --- слой 1: правила
        hits = apply_rules(nt) if "rules" in self.layers else []
        r_scores = rule_scores(hits)
        if "rules" in self.layers:
            layers_used.append("rules")

        # --- слой 2: ML
        m_scores: dict[str, float] = {}
        if self.ml is not None and nt.text:
            m_scores = self.ml.scores(nt.text)
            layers_used.append("ml")

        # --- слой 3: LLM
        l_scores: dict[str, float] = {}
        llm_viols = []
        summary = None
        is_ad = None
        own_page = None
        sensitive = None
        llm_model = None
        llm_usage: dict = {}
        if llm_on and (nt.original or image or frames):
            hints = sorted({f"{h.category}: «{h.quote}» ({h.note})" if h.quote else f"{h.category}: {h.note}" for h in hits})
            hints += [f"{c}: ML p={p:.2f}" for c, p in m_scores.items() if p >= 0.5]
            try:
                res = self.llm.analyze(nt.original, image=image, image_media_type=image_media_type, hints=hints,
                                       source=source, channel=channel, **({"images": frames} if frames else {}))
                summary = res.summary
                is_ad = res.is_ad
                own_page = getattr(res, "own_seller_page", None)
                sensitive = getattr(res, "sensitive", None)
                llm_model = getattr(res, "model", "") or None
                llm_usage = dict(getattr(res, "usage", None) or {})
                for k, v in ocr_usage.items():  # OCR — отдельный вызов той же модели, входит в стоимость разбора
                    llm_usage[k] = llm_usage.get(k, 0) + v
                for v in res.violations:
                    if _find(v.quote, nt.original) is None and _find(v.quote, nt.text) is None and not image and not frames:
                        v.confidence *= 0.7  # цитата не найдена дословно — снижаем доверие
                    llm_viols.append(v)
                    l_scores[v.category] = max(l_scores.get(v.category, 0.0), v.confidence)
                layers_used.append("llm")
                image_analyzed = True
            except Exception as e:
                errors["llm"] = f"{type(e).__name__}: {e}"
                log.warning("LLM failed: %s", e)

        # --- слияние
        cfg = self.fusion
        violations: list[Violation] = []
        for cat in CATEGORY_IDS:
            r = r_scores.get(cat, 0.0)
            m = m_scores.get(cat, 0.0)
            m_eff = m if m >= cfg.ml_min else 0.0
            prior = noisy_or(r, m_eff)
            if "llm" in layers_used:
                score = noisy_or(l_scores.get(cat, 0.0), cfg.prior_weight_with_llm * prior)
                if cat not in l_scores or l_scores[cat] <= cfg.llm_unsure:
                    # LLM разобрала контекст и нарушения не нашла (или сама сомневается, confidence «low»):
                    # её вердикт главный, правила и ML могут поднять кейс максимум до «на проверку»
                    score = min(score, cfg.violation_threshold - 0.01)
            else:
                score = prior
            if own_page:  # ст. 2 п. 9: собственный канал/страница продавца
                if cat in OWN_PAGE_NOT_APPLICABLE:
                    continue  # акции и утверждения об ассортименте на своей странице — не реклама
                if cat not in OWN_PAGE_ALWAYS_APPLIES:
                    score = min(score, cfg.violation_threshold - 0.01)  # рискованные темы — решает инспектор
            if cat in WEAK_CATEGORIES or cat in REVIEW_ONLY:  # слабые или непроверяемые по тексту — «на проверку»
                score = min(score, cfg.violation_threshold - 0.01)
            status = _status(score, cfg)
            if status == "clean":
                continue

            ev: list[Evidence] = []
            for h in hits:
                if h.category == cat:
                    ev.append(Evidence(source="rules", quote=h.quote, start=h.start if h.quote else None,
                                       end=h.end if h.quote else None, in_text=h.in_text, note=h.note))
            if m_eff and self.ml is not None:
                words = self.ml.explain(nt.text, cat)
                if words:
                    ev.append(Evidence(source="ml", quote=", ".join(words), in_text="normalized", note=f"p={m:.2f}"))
            explanation = None
            articles = set(BY_ID[cat].articles)
            for v in llm_viols:
                if v.category == cat:
                    span = _find(v.quote, nt.original)
                    ev.append(Evidence(source="llm", quote=v.quote, start=span[0] if span else None,
                                       end=span[1] if span else None, note=v.explanation))
                    explanation = explanation or v.explanation
                    articles |= set(v.articles)
            if explanation is None:
                notes = [h.note for h in hits if h.category == cat and h.note]
                explanation = "; ".join(dict.fromkeys(notes)) or None

            violations.append(Violation(
                category=cat, name_ru=BY_ID[cat].name_ru, articles=sorted(articles), status=status,
                confidence=round(score, 3),
                layer_scores={k: round(v, 3) for k, v in (("rules", r), ("ml", m), ("llm", l_scores.get(cat, 0.0))) if v},
                evidence=ev, explanation=explanation,
            ))

        violations.sort(key=lambda v: v.confidence, reverse=True)
        risk = max((v.confidence for v in violations if v.category not in WEAK_CATEGORIES), default=0.0)
        status = _status(risk, cfg)
        if image and not image_analyzed:
            # без OCR/LLM картинку никто не прочитал — «чисто» здесь было бы ложным выводом
            errors["image"] = "изображение не проанализировано (LLM выключен или недоступен) — нужна ручная проверка"
            if status == "clean":
                status = "review"
        if video is not None and "llm" not in layers_used:
            errors["video_frames"] = "кадры видео без LLM не проанализированы, проверена только речь"
            if status == "clean":
                status = "review"
        return AnalysisResult(
            text=nt.original, normalized_text=nt.text, lang=nt.lang, status=status,
            risk_score=round(risk, 3), violations=violations, summary=summary, layers_used=layers_used,
            errors=errors, latency_ms=int((time.time() - t0) * 1000), is_ad=is_ad, own_seller_page=own_page,
            sensitive_content=sensitive,
            llm_model=llm_model, llm_usage=llm_usage,
        )
