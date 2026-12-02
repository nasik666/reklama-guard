"""Отбор реальных узбекских Telegram-постов из UzCrawl на ручную разметку.

Источник: https://huggingface.co/datasets/tahrirchi/uz-crawl (Mamasaidov & Shopulatov, 2023), лицензия Apache-2.0,
часть telegram_blogs: 368 017 постов из 128 каналов, 2016–2023, ~75% на узбекской кириллице.

    curl -L -o data/external/uzcrawl/telegram_blogs.parquet \\
      https://huggingface.co/datasets/tahrirchi/uz-crawl/resolve/main/data/telegram_blogs-00000-of-00001.parquet
    python scripts/prepare_uzcrawl.py --n-candidates 250 --n-random 50
    streamlit run apps/labeler.py -- --input data/external/uzcrawl/label_batch.jsonl --output data/labeled/uzcrawl.jsonl

Кандидаты в рекламу отбираются по признакам (цены, телефоны, чужие каналы, рекламная лексика, срабатывания
правил), не больше --per-channel с одного канала. Случайные посты нужны, чтобы оценить долю рекламы
и получить реальные «не реклама». Подсказки модели в разметчике не должны подменять решение по закону.
"""

from __future__ import annotations

import argparse
import random
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reklama.data import save_jsonl  # noqa: E402
from reklama.entities import extract_entities  # noqa: E402
from reklama.normalize import normalize  # noqa: E402
from reklama.rules import apply_rules  # noqa: E402

PRICE = re.compile(r"\d[\d\s.,]*\s?(?:so['ʻ‘’]?m|сўм|сум|sum\b|ming\b|минг\b|\$|usd\b|у\.е)", re.I)
AD_WORDS = re.compile(
    r"#?reklama|#?реклама|chegirma|чегирма|aksiya|акция|buyurtma|буюртма|promo\s?kod|промокод|skidka|скидк|"
    r"yetkazib\s+berish|етказиб\s+бериш|sotuv|сотув|bonus|бонус|ro['ʻ‘’]yxatdan\s+o['ʻ‘’]t|рўйхатдан\s+ўт|"
    r"kursga\s+yozil|курсга\s+ёзил|obuna\s+bo['ʻ‘’]ling|обуна\s+бўлинг|narxi|нархи", re.I)


def signals(text: str, channel: str) -> tuple[int, list[str]]:
    sig = []
    if PRICE.search(text):
        sig.append("price")
    ents = extract_entities(text, own_channel=channel)
    if any(e.kind == "phone" for e in ents):
        sig.append("phone")
    if any(e.kind in ("telegram", "instagram", "domain") for e in ents):
        sig.append("foreign_contact")
    words = {m.group(0).lower() for m in AD_WORDS.finditer(text)}
    if words:
        sig.append("ad_words:" + ",".join(sorted(words))[:60])
    if any(h.category != "language_requirement" for h in apply_rules(normalize(text))):
        sig.append("rules")
    score = len(sig) + (2 if any(w.strip("#") in ("reklama", "реклама") for w in words) else 0)
    return score, sig


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--parquet", default="data/external/uzcrawl/telegram_blogs.parquet")
    ap.add_argument("--out", default="data/external/uzcrawl/label_batch.jsonl")
    ap.add_argument("--n-candidates", type=int, default=250)
    ap.add_argument("--n-random", type=int, default=50)
    ap.add_argument("--per-channel", type=int, default=12)
    ap.add_argument("--min-len", type=int, default=40)
    ap.add_argument("--max-len", type=int, default=2500)
    a = ap.parse_args()

    df = pd.read_parquet(a.parquet)
    df = df[df.text.str.len().between(a.min_len, a.max_len)].copy()
    df["channel"] = df.source.str.extract(r"t\.me/(?:s/)?([A-Za-z0-9_]+)")[0].fillna("")
    # дешёвый предфильтр регулярками, полные признаки — только для прошедших
    pre = df[df.text.str.contains(PRICE) | df.text.str.contains(AD_WORDS)]
    scored = []
    for r in pre.itertuples():
        score, sig = signals(r.text, r.channel)
        if score >= 2:
            scored.append((score, r, sig))
    print(f"постов {len(df)}, предфильтр {len(pre)}, с ≥2 признаками {len(scored)} "
          f"({len(scored) / len(df):.1%} — грубая верхняя оценка доли рекламы)")

    rnd = random.Random(42)
    rnd.shuffle(scored)
    scored.sort(key=lambda x: -x[0])
    per_ch: dict[str, int] = {}
    picked, picked_ids = [], set()
    for score, r, sig in scored:
        if per_ch.get(r.channel, 0) >= a.per_channel:
            continue
        per_ch[r.channel] = per_ch.get(r.channel, 0) + 1
        picked.append(_row(r, "candidate", score, sig))
        picked_ids.add(r.source)
        if len(picked) >= a.n_candidates:
            break
    rest = df[~df.source.isin(picked_ids)].sample(a.n_random, random_state=42)
    picked += [_row(r, "random", 0, []) for r in rest.itertuples()]
    rnd.shuffle(picked)  # разметчик не должен видеть, где кандидаты, а где случайные
    save_jsonl(picked, a.out)
    print(f"{len(picked)} постов на разметку ({a.n_candidates} кандидатов + {a.n_random} случайных) "
          f"из {len(per_ch)} каналов -> {a.out}")


def _row(r, kind: str, score: int, sig: list[str]) -> dict:
    pid = r.source.rstrip("/").split("/")[-1]
    return {"id": f"uzc-{r.channel}-{pid}", "text": r.text, "source": "telegram", "channel": r.channel,
            "url": r.source, "date": str(r.timestamp), "sample": kind, "score": score, "signals": sig}


if __name__ == "__main__":
    main()
