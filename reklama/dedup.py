"""Поиск копий одной и той же рекламы: один текст, размещённый в разных каналах или повторно.

Копии редко совпадают байт в байт: каналы добавляют подпись, эмодзи, свои ссылки, меняют телефон. Поэтому сравниваем
не хеш, а «отпечаток» — множество троек слов нормализованного текста (узбекская кириллица -> латиница, без ссылок,
@упоминаний, эмодзи и пунктуации). Похожесть — доля общих троек от меньшего текста: подпись канала, добавленная к
тексту, не мешает узнать копию.

Ограничение: сравнение попарное (через индекс по тройкам). Для тысяч постов это доли секунды; для миллионов нужен
MinHash/LSH.
"""

from __future__ import annotations

import re
from collections import Counter

from .normalize import normalize

SHINGLE = 3
MIN_SHINGLES = 6          # короче — слишком мало текста, чтобы уверенно говорить о копии
THRESHOLD = 0.8           # доля общих троек от меньшего текста
MIN_SIZE_RATIO = 0.4      # короткое объявление внутри длинного дайджеста — не копия

_URL = re.compile(r"https?://\S+|www\.\S+|t\.me/\S+", re.I)
_MENTION = re.compile(r"@\w+")
_NON_WORD = re.compile(r"[^\w']+", re.UNICODE)


def fingerprint(text: str) -> frozenset[str]:
    t = normalize(text or "").text.lower()
    t = _MENTION.sub(" ", _URL.sub(" ", t))
    words = [w for w in _NON_WORD.sub(" ", t).replace("_", " ").split() if len(w) > 1 or w.isdigit()]
    sh = frozenset(" ".join(words[i:i + SHINGLE]) for i in range(len(words) - SHINGLE + 1))
    return sh if len(sh) >= MIN_SHINGLES else frozenset()


def similarity(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    small, big = sorted((len(a), len(b)))
    if small / big < MIN_SIZE_RATIO:
        return 0.0
    return len(a & b) / small


class DupIndex:
    """Отпечатки постов + обратный индекс «тройка -> посты» для быстрого поиска кандидатов."""

    def __init__(self) -> None:
        self.fp: dict[str, frozenset[str]] = {}
        self.inv: dict[str, set[str]] = {}

    def add(self, post_id: str, fp: frozenset[str]) -> None:
        if not fp:
            return
        self.fp[post_id] = fp
        for s in fp:
            self.inv.setdefault(s, set()).add(post_id)

    def best_match(self, post_id: str, fp: frozenset[str]) -> tuple[str, float] | None:
        """Самый похожий уже известный пост (кроме самого себя), если похожесть >= THRESHOLD."""
        if not fp:
            return None
        hits = Counter(pid for s in fp for pid in self.inv.get(s, ()) if pid != post_id)
        need = THRESHOLD * MIN_SHINGLES
        best = None
        for pid, n in hits.most_common(20):
            if n < need:
                break
            sim = similarity(fp, self.fp[pid])
            if sim >= THRESHOLD and (best is None or sim > best[1]):
                best = (pid, sim)
        return best
