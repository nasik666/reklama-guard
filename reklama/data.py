from __future__ import annotations

import json
from pathlib import Path

from .taxonomy import BY_ID


def load_jsonl(*paths: str | Path) -> list[dict]:
    """Формат строки: {"id", "text", "labels": [category_id, ...], "lang"?, "source"?}. labels=[] — чистая реклама."""
    rows: list[dict] = []
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                unknown = [l for l in row.get("labels", []) if l not in BY_ID]
                if unknown:
                    raise ValueError(f"{p}:{n}: unknown labels {unknown}")
                rows.append(row)
    return rows


def save_jsonl(rows: list[dict], path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
