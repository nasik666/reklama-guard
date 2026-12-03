"""Демо-данные для источников, к которым у прототипа нет доступа: Instagram без токена Meta, OLX, телеэфир.

Это КАРКАС: генераторы выдают данные в том же формате, что и настоящие коннекторы, поэтому вся система (лента,
предварительная оценка, AI-разбор, кейсы, связи, отчёт по ТВ) работает уже сейчас. Когда появится доступ, генератор
заменяется коннектором, остальной код не меняется.

Тексты рекламы берутся из нашей синтетики (data/synthetic.jsonl, 666 объявлений с разметкой нарушений). Все id
демо-постов начинаются с «demo-», на сайте они помечены «демо». Генерация детерминирована: один и тот же канал за
один и тот же день даёт один и тот же эфир.
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

SYNTH = Path(__file__).resolve().parent.parent / "data" / "synthetic.jsonl"
DEMO_PREFIX = "demo-"


def is_demo(post_id: str | None) -> bool:
    return bool(post_id) and str(post_id).startswith(DEMO_PREFIX)


@lru_cache(maxsize=1)
def _pool() -> list[dict]:
    if not SYNTH.exists():
        return [{"text": "Скидки до 50% на всю технику! Только сегодня. Звоните: +998 90 123 45 67", "labels": ["misleading_claims"]}]
    rows = [json.loads(x) for x in SYNTH.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in rows if 40 <= len(r.get("text", "")) <= 600]


def _rng(*key: object) -> random.Random:
    return random.Random(int(hashlib.sha256("|".join(map(str, key)).encode()).hexdigest()[:12], 16))


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


# ---------- Instagram ----------
def instagram_posts(account: str, run_no: int, n: int = 3) -> list[dict]:
    """Посты бизнес-аккаунта или блогера. На первом обходе — больше, дальше по 1–2 новых."""
    rng = _rng("ig", account, run_no)
    pool = _pool()
    out = []
    for k in range(n):
        ad = rng.choice(pool)
        text = ad["text"]
        if rng.random() < 0.5:  # блогеры часто не ставят пометку «реклама» (ст. 18)
            text += "\n\n" + rng.choice(["#reklama", "#ad #hamkorlik", "#sotuvda #tashkent", "#скидки #ташкент"])
        ts = _now() - timedelta(hours=rng.randint(1, 48))
        out.append({"id": f"{DEMO_PREFIX}ig-{account}-{run_no}-{k}", "text": text, "source": "instagram", "channel": account,
                    "url": None, "date": ts.isoformat(), "views": rng.randint(800, 90_000)})
    return out


# ---------- OLX ----------
_OLX = [
    ("iPhone 16 Pro 256GB, ideal holatda", "Telefonlar", (650, 1100)),
    ("iPhone 15 128GB, korobka, dokumentlar bor", "Telefonlar", (500, 750)),
    ("iPhone 14 Pro Max, батарея 89%", "Telefonlar", (450, 700)),
    ("iPhone 13 mini, yangi kabi", "Telefonlar", (300, 450)),
    ("2-xonali kvartira, Yunusobod, 4/9 qavat", "Kvartiralar", (45_000, 70_000)),
    ("Квартира 1 комната, Сергели, новостройка", "Kvartiralar", (28_000, 40_000)),
    ("4-xonali kvartira, Mirzo Ulug'bek, remont", "Kvartiralar", (90_000, 140_000)),
    ("Samsung Galaxy S25 Ultra, garantiya bilan", "Telefonlar", (700, 1200)),
    ("Chevrolet Cobalt 2023, probeg 15 000 km", "Avtomobillar", (11_000, 14_000)),
    ("Квартира 3 комнаты, Чиланзар, евроремонт", "Kvartiralar", (55_000, 90_000)),
    ("Ноутбук Lenovo ThinkPad, i7, 16GB", "Kompyuterlar", (450, 900)),
    ("Kir yuvish mashinasi LG 7 kg, yangi", "Maishiy texnika", (250, 450)),
    ("Диван угловой, доставка бесплатно", "Mebel", (180, 600)),
]


def olx_listings(query: str, run_no: int, n: int = 4) -> list[dict]:
    """Объявления OLX по запросу. Частные объявления физлиц по ст. 2 п. 5 рекламой не являются — продавец указан в
    тексте, AI-юрист это учитывает; у магазинов («бизнес») цена в валюте — нарушение ст. 16."""
    rng = _rng("olx", query, run_no)
    words = query.lower().split()
    fit = [x for x in _OLX if any(w in f"{x[0]} {x[1]}".lower() for w in words)] or _OLX  # объявления по запросу
    out = []
    for k in range(n):
        title, cat, (lo, hi) = rng.choice(fit)
        business = rng.random() < 0.55
        usd = rng.random() < 0.6
        amount = rng.randint(lo, hi)
        price = f"{amount} у.е." if usd and rng.random() < 0.5 else f"{amount} $" if usd else f"{amount * 12_700:,} so'm".replace(",", " ")
        seller = "Бизнес (магазин)" if business else "Частное лицо"
        extra = rng.choice(["Eng arzon narx faqat bizda!", "Kafolat 12 oy. Yetkazib berish bepul.", "Срочно, торг уместен.",
                            "Лучшая цена в Ташкенте! Звоните: +998 90 765 43 21", "Rassrochka 0% — barcha shartlar do'konda."])
        text = f"{title}\nЦена: {price}\nПродавец: {seller}\nКатегория: {cat}\n{extra}"
        ts = _now() - timedelta(hours=rng.randint(1, 72))
        out.append({"id": f"{DEMO_PREFIX}olx-{_slug(query)}-{run_no}-{k}", "text": text, "source": "olx",
                    "channel": f"olx:{query}", "url": None, "date": ts.isoformat(), "views": rng.randint(30, 4_000)})
    return out


def _slug(s: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in s.lower())[:40]


# ---------- ТВ ----------
def tv_day(channel: str, day: str) -> list[dict]:
    """Сутки эфира: передачи и рекламные блоки (время, длительность, громкость). Синтетика повторяет типичные
    нарушения ст. 27: час, где реклама > 20%, и ролики громче передачи. Громкость — интегральная по EBU R128 (LUFS)."""
    rng = _rng("tv", channel, day)
    start = datetime.fromisoformat(day).replace(tzinfo=timezone.utc) - timedelta(hours=5)  # 00:00 по Ташкенту
    pool = _pool()
    segs, t = [], start
    end = start + timedelta(days=1)
    heavy_hours = set(rng.sample(range(18, 23), 2))  # вечерний прайм: 2 часа с перебором рекламы
    # канал за сутки крутит 10–14 разных роликов, каждый повторяется много раз: ролик — один пост в ленте
    creatives = rng.sample(pool, min(len(pool), rng.randint(10, 14)))
    while t < end:
        hour_local = (t + timedelta(hours=5)).hour
        prog_min = rng.randint(14, 30) if 7 <= hour_local <= 23 else rng.randint(40, 70)
        prog_lufs = round(rng.uniform(-24.0, -22.5), 1)
        p_end = min(t + timedelta(minutes=prog_min), end)
        segs.append({"kind": "program", "start": t, "end": p_end, "title": rng.choice(
            ["Yangiliklar", "Ток-шоу", "Сериал", "Sport", "Документальный фильм", "Kino"]), "lufs": prog_lufs})
        t = p_end
        if t >= end or not (6 <= hour_local <= 24):
            continue
        n_spots = rng.randint(4, 7) if hour_local in heavy_hours else rng.randint(2, 4)
        for _ in range(n_spots):
            dur = rng.choice([15, 20, 30, 30, 45, 60]) * (3 if hour_local in heavy_hours else 1)
            loud = rng.random() < 0.18  # ролик громче передачи
            ci = rng.randrange(len(creatives))
            ad = creatives[ci]
            s_end = min(t + timedelta(seconds=dur), end)
            segs.append({"kind": "ad", "start": t, "end": s_end, "title": ad["text"][:80], "creative": ci,
                         "lufs": round(prog_lufs + (rng.uniform(3.0, 6.5) if loud else rng.uniform(-1.5, 0.5)), 1),
                         "transcript": ad["text"]})
            t = s_end
            if t >= end:
                break
    return segs
