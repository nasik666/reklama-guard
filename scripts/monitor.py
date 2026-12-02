"""Ночной мониторинг: загрузить собранные посты в базу и прогнать две ступени анализа.

    python scripts/monitor.py --input data/raw_telegram.jsonl --limit 500
    python scripts/monitor.py --limit 200 --full-limit 50        # ограничить дорогие полные разборы (Opus)
    python scripts/monitor.py --input data/raw_telegram.jsonl --no-llm   # только правила + ML, бесплатно

Повторный запуск обрабатывает только новые посты. База: REKLAMA_DB или data/reklama.db.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reklama.monitor import Monitor, build_analyzers  # noqa: E402
from reklama.store import Store  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", nargs="*", default=[], help="JSONL с постами (collect_telegram.py)")
    ap.add_argument("--limit", type=int, default=200, help="сколько новых постов обработать")
    ap.add_argument("--full-limit", type=int, default=None, help="максимум полных разборов (Opus)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--db", default=None)
    a = ap.parse_args()
    logging.basicConfig(level=logging.WARNING)

    store = Store(a.db)
    for p in a.input:
        rows = [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines() if line.strip()]
        print(f"{p}: +{store.add_posts(rows)} новых постов из {len(rows)}")

    triage, full = build_analyzers(use_llm=False if a.no_llm else None)
    print(f"отбор: {getattr(triage.llm, 'model', 'правила+ML')}, полный разбор: {getattr(full.llm, 'model', 'правила+ML')}")
    t0 = time.time()
    rep = Monitor(store, triage, full, workers=a.workers).run(limit=a.limit, full_limit=a.full_limit)
    print(f"обработано {rep.triaged}, не реклама {rep.not_ads}, полных разборов {rep.full}, "
          f"кейсов {rep.cases}, ошибок {len(rep.errors)} за {time.time() - t0:.0f} с")
    s = store.stats()
    print(f"в базе: {s['posts']} постов из {s['channels']} каналов, кейсов {s['cases']} {s['by_state']}")


if __name__ == "__main__":
    main()
