"""Загрузить стартовый список источников мониторинга из data/sources.json (уже существующие пропускаются).

    python scripts/seed_sources.py                 # в базу REKLAMA_DB или data/reklama.db
    python scripts/seed_sources.py --export        # сохранить текущие источники базы в data/sources.json

Список: 30 публичных Telegram-каналов — недвижимость (в том числе каналы, названные Комитетом 25.11.2025),
маркетплейсы и магазины, банк, блогеры, новости, спорт, вакансии, авто.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from reklama.store import Store  # noqa: E402

FILE = ROOT / "data" / "sources.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=None)
    ap.add_argument("--file", default=str(FILE))
    ap.add_argument("--export", action="store_true")
    a = ap.parse_args()
    store = Store(a.db)
    if a.export:
        rows = [{k: s[k] for k in ("kind", "target", "title", "interval_min")} for s in store.list_sources()]
        Path(a.file).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(rows)} источников -> {a.file}")
        return
    existing = {(s["kind"], s["target"]) for s in store.list_sources()}
    added = 0
    for s in json.loads(Path(a.file).read_text(encoding="utf-8")):
        if (s["kind"], s["target"]) not in existing:
            store.add_source(s["kind"], s["target"], s.get("title"), s.get("interval_min", 30), actor="seed")
            added += 1
    print(f"добавлено {added}, всего источников {len(store.list_sources())}")


if __name__ == "__main__":
    main()
