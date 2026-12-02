"""Заранее прогнать AI-юриста по выбранным постам ленты, чтобы на демо кейсы были готовы (без ожидания).

Каждый пост — один разбор LLM (Opus, ~$0.02–0.15; видео дороже). Видео Telegram скачивается при разборе.
    set -a; . ./.env; set +a
    python scripts/prepare_demo.py tg-daryo-139765 tg-uzbekistan24-149175
    python scripts/prepare_demo.py --force tg-uzbekistan24-149179     # перепроверить уже разобранный
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reklama.costs import cost_usd  # noqa: E402
from reklama.crawler import Crawler  # noqa: E402
from reklama.monitor import Monitor, build_analyzers  # noqa: E402
from reklama.pipeline import Analyzer  # noqa: E402
from reklama.store import Store  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("posts", nargs="+", help="id постов из ленты (tg-<канал>-<номер>)")
    ap.add_argument("--force", action="store_true", help="перепроверить, даже если AI уже разбирал")
    ap.add_argument("--actor", default="Подготовка демо")
    a = ap.parse_args()
    store = Store()
    triage, full = build_analyzers()
    if full.llm is None:
        sys.exit("LLM недоступна (нет ANTHROPIC_API_KEY?)")
    crawler = Crawler(store, Analyzer(ml_path=None, use_llm=False, ml=full.ml))
    mon = Monitor(store, triage, full, video_fetcher=crawler.fetch_video)
    total = 0.0
    for pid in a.posts:
        t0 = time.time()
        try:
            cid = mon.review(pid, a.actor, daily_limit=10_000, force=a.force)
        except KeyError:
            print(f"{pid}: нет такого поста")
            continue
        card = store.get_case(cid)
        an = card["analysis"] or {}
        cost = cost_usd(an.get("llm_model"), an.get("llm_usage")) or 0.0
        total += cost
        cats = [v["category"] for v in an.get("violations", []) if v["status"] != "clean"]
        media = "видео" if card["post"].get("has_video") or card["post"]["media_kind"] == "video" else \
            ("фото" if card["post"]["media_kind"] else "текст")
        print(f"{pid}: кейс №{cid} · {media} · {an.get('status')} {json.dumps(cats)} · ${cost:.3f} · {time.time() - t0:.0f} с")
        print(f"    {(an.get('summary') or '')[:300]}")
    print(f"\nИтого: ${total:.2f}")


if __name__ == "__main__":
    main()
