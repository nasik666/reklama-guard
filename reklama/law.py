from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

LAW_PATH = Path(__file__).resolve().parent.parent / "law" / "zru776_ru.json"


@lru_cache(maxsize=1)
def load_articles(path: str | None = None) -> dict[int, dict]:
    p = Path(path) if path else LAW_PATH
    if not p.exists():
        return {}
    return {a["article"]: a for a in json.loads(p.read_text(encoding="utf-8"))}


def format_articles(numbers: tuple[int, ...] | list[int]) -> str:
    arts = load_articles()
    parts = [f"Статья {n}. {arts[n]['title']}\n{arts[n]['text']}" for n in numbers if n in arts]
    return "\n\n".join(parts)
