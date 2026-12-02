"""Мониторинг в две ступени.

1. Отбор (triage): правила + ML + дешёвая модель (Haiku) для каждого нового поста.
2. Полный разбор (full): сильная модель (Opus) только для постов, где отбор нашёл нарушение или «на проверку»
   и признал материал рекламой. По результату полного разбора заводится кейс в очереди инспектора.

Без LLM обе ступени сводятся к правилам + ML, кейсы заводятся по их результату.
Запись в SQLite идёт из основного потока, параллельны только вызовы анализа.
"""

from __future__ import annotations

import logging
import mimetypes
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .llm import TRIAGE_EFFORT, TRIAGE_MODEL
from .pipeline import DEFAULT_ML_PATH, WEAK_CATEGORIES, Analyzer
from .schema import AnalysisResult
from .store import Store, media_kind, text_hash

log = logging.getLogger("reklama.monitor")


class BudgetExceeded(Exception):
    """Дневной лимит разборов AI-юриста исчерпан."""
COMPLAINTS_DIR = Path(__file__).resolve().parent.parent / "data" / "complaints"


def needs_full(r: AnalysisResult) -> bool:
    return (r.status in ("violation", "review") and r.is_ad is not False
            and any(v.category not in WEAK_CATEGORIES for v in r.violations))


def build_analyzers(use_llm: bool | None = None, ml_path=DEFAULT_ML_PATH) -> tuple[Analyzer, Analyzer]:
    """(triage, full) с общей ML-моделью. Без ключа/LLM оба анализатора работают на правилах + ML."""
    full = Analyzer(ml_path=ml_path, use_llm=use_llm)
    triage = Analyzer(ml_path=None, use_llm=use_llm if full.llm is not None else False, ml=full.ml,
                      llm_model=TRIAGE_MODEL, llm_effort=TRIAGE_EFFORT)
    return triage, full


def _image(post: dict) -> tuple[bytes | None, str]:
    p = post.get("photo_path")
    if p and Path(p).exists():
        return Path(p).read_bytes(), mimetypes.guess_type(p)[0] or "image/jpeg"
    return None, "image/jpeg"


@dataclass
class RunReport:
    triaged: int = 0
    full: int = 0
    cases: int = 0
    not_ads: int = 0
    errors: list[str] = field(default_factory=list)


class Monitor:
    def __init__(self, store: Store, triage: Analyzer, full: Analyzer, workers: int = 4,
                 video_fetcher: Callable[[dict], str | None] | None = None):
        self.store, self.triage, self.full, self.workers = store, triage, full, workers
        self.video_fetcher = video_fetcher  # Crawler.fetch_video: видео поста скачивается при открытии
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def run(self, limit: int = 100, full_limit: int | None = None) -> RunReport:
        """Обработать до `limit` новых постов. full_limit ограничивает число дорогих полных разборов."""
        rep = RunReport()
        posts = self.store.pending_posts("triage", limit)
        two_stage = self.full.llm is not None and self.full is not self.triage
        with ThreadPoolExecutor(self.workers) as ex:
            triaged = list(zip(posts, ex.map(lambda p: self._safe(self.triage, p), posts)))
        for post, res in triaged:
            if res is None:
                rep.errors.append(post["id"])
                continue
            rep.triaged += 1
            rep.not_ads += res.is_ad is False
            aid = self.store.save_analysis(post["id"], "triage", res)
            if needs_full(res) and not two_stage:  # без второй ступени кейс заводится по отбору
                rep.cases += self.store.upsert_case(post["id"], aid, res) is not None
        # очередь полного разбора берётся из базы: отложенные лимитом посты дообработаются в следующий раз
        to_full = self.store.pending_full(full_limit if full_limit is not None else 10_000) if two_stage else []
        with ThreadPoolExecutor(self.workers) as ex:
            fulls = list(zip(to_full, ex.map(lambda p: self._safe(self.full, p), to_full)))
        for post, res in fulls:
            if res is None:
                rep.errors.append(post["id"])
                continue
            rep.full += 1
            aid = self.store.save_analysis(post["id"], "full", res)
            rep.cases += self.store.upsert_case(post["id"], aid, res) is not None
        return rep

    def review(self, post_id: str, actor: str, daily_limit: int, force: bool = False) -> int:
        """Инспектор нажал «Проверить AI-юристом»: AI-юрист проверяет пост сейчас (если ещё не проверял), появляется
        кейс. force — перепроверить уже разобранный пост (решение инспектора сохраняется). Дневной лимит разборов
        защищает бюджет LLM. Возвращает id кейса."""
        with self._post_lock(post_id):  # двойной клик / два инспектора: второй ждёт и получает тот же кейс
            return self._review(post_id, actor, daily_limit, force)

    def _post_lock(self, post_id: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(post_id, threading.Lock())

    def _review(self, post_id: str, actor: str, daily_limit: int, force: bool) -> int:
        post = self.store.get_post(post_id)
        if post is None:
            raise KeyError(post_id)
        case_id = self.store.case_for_post(post_id)
        if case_id is not None and self.store.has_full_analysis(post_id) and not force:
            return case_id
        if self.full.llm is not None and self.store.ai_reviews_today() >= daily_limit:
            raise BudgetExceeded(daily_limit)
        video = self._post_video(post)
        res = self._run_static(self.full, post, video)
        aid = self.store.save_analysis(post_id, "full", res)
        case_id = self.store.upsert_case(post_id, aid, res, origin="monitoring", force=True, actor=actor)
        self.store.log(actor, "ai_review", case_id, model=res.llm_model)
        return case_id

    @staticmethod
    def _safe(analyzer: Analyzer, post: dict) -> AnalysisResult | None:
        try:
            return Monitor._run_static(analyzer, post)
        except Exception as e:  # один битый пост не должен останавливать весь прогон
            log.warning("analysis failed for %s: %s", post.get("id"), e)
            return None

    def _post_video(self, post: dict) -> bytes | None:
        """Видео поста: уже скачанное (заранее, сборщиком) или скачать сейчас. Ошибка скачивания не мешает
        разобрать текст и фото."""
        for p in (post.get("video_path"), post.get("photo_path") if media_kind(post.get("photo_path")) == "video" else None):
            if p and Path(p).is_file():
                return Path(p).read_bytes()
        if not post.get("media_url") or self.video_fetcher is None:
            return None
        try:
            path = self.video_fetcher(post)
        except Exception as e:
            log.warning("video download failed for %s: %s", post.get("id"), e)
            return None
        if not path:
            return None
        self.store.set_post_video(post["id"], path)
        return Path(path).read_bytes()

    @staticmethod
    def _run_static(analyzer: Analyzer, post: dict, video: bytes | None = None) -> AnalysisResult:
        img, mt = _image(post)
        if media_kind(post.get("photo_path")) == "video":
            img = None  # путь указывает на видео — оно идёт отдельно, не как картинка
        return analyzer.analyze(post["text"], image=img, image_media_type=mt, source=post.get("source"),
                                channel=post.get("channel"), **({"video": video} if video is not None else {}))

    def complaint(self, text: str, url: str | None = None, image: bytes | None = None,
                  image_media_type: str = "image/jpeg", source: str = "complaint",
                  channel: str | None = None, video: bytes | None = None) -> dict:
        """Жалоба гражданина: сразу полный разбор. Повторная жалоба на тот же текст склеивается с кейсом."""
        h = text_hash(text) if text.strip() else None
        existing = self.store.find_by_hash(h) if h else None
        if existing and existing.get("case_id"):  # склейка: повторный анализ не нужен, кейс поднимается в очереди
            self.store.add_complaint(existing["case_id"], url=url)
            return {"case_id": existing["case_id"], "merged": True, "result": None}
        post_id = f"cmp-{uuid.uuid4().hex[:12]}"
        res = self.full.analyze(text, image=image, image_media_type=image_media_type, source=source, channel=channel,
                                **({"video": video} if video is not None else {}))
        photo = None
        if image or video is not None:  # оригинал как доказательство: пост могут удалить, а файл останется
            ext = ".mp4" if video is not None else (mimetypes.guess_extension(image_media_type) or ".jpg")
            photo = COMPLAINTS_DIR / f"{post_id}{ext}"
            photo.parent.mkdir(parents=True, exist_ok=True)
            photo.write_bytes(video if video is not None else image)
        self.store.add_posts([{"id": post_id, "text": res.text or text or "[медиа без текста]", "url": url,
                               "source": source, "channel": channel, "photo": str(photo) if photo else None}])
        aid = self.store.save_analysis(post_id, "full", res)
        # жалоба гражданина всегда уходит инспектору: без признаков — «на проверку» с низким приоритетом
        case_id = self.store.upsert_case(post_id, aid, res, origin="complaint", complaint=True)
        return {"case_id": case_id, "merged": False, "post_id": post_id, "result": res}
