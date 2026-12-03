"""Телевидение: проверка эфира по ст. 27 ЗРУ-776.

Ст. 27 даёт измеримые правила, AI для них не нужен:
  - реклама не больше 20% времени вещания в течение часа и не больше 15% в сутки;
  - громкость рекламы не выше прерываемой передачи;
  - нельзя прерывать рекламой передачи короче 10 минут.
Содержание роликов (лечебные обещания, ставки, валюта…) проверяет тот же конвейер, что и посты: каждый рекламный
ролик с расшифровкой речи попадает в ленту как пост с источником «tv».

Откуда берётся эфир — адаптер. Сейчас — демо-генератор (reklama/demo.py). Для реального эфира:
  1) эфирные справки телеканала (as-run log: время, длительность, тип блока) — точнее всего, импорт таблицы;
  2) запись потока (ffmpeg) + разметка рекламных блоков + measure_loudness() для громкости + Whisper для речи.
measure_loudness() — настоящее измерение по EBU R128 через ffmpeg, работает на любой записи уже сейчас.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOUR_LIMIT = 0.20          # ст. 27: не больше 20% вещания в течение часа
DAY_LIMIT = 0.15           # ... и не больше 15% в сутки
LOUDNESS_TOLERANCE = 1.0   # LU: погрешность измерения; громче передачи больше чем на 1 LU — нарушение
MIN_PROGRAM_MIN = 10       # передачи короче 10 минут прерывать рекламой нельзя
TZ_OFFSET = timedelta(hours=5)  # Ташкент, UTC+5 (без перехода на летнее время)


def local_day(dt: datetime | None = None) -> str:
    return ((dt or datetime.now(timezone.utc)) + TZ_OFFSET).date().isoformat()


def _dt(x: str | datetime) -> datetime:
    return x if isinstance(x, datetime) else datetime.fromisoformat(x)


def report(segments: list[dict], day: str) -> dict:
    """Отчёт за сутки: доля рекламы по часам и за день, рекламные блоки с громкостью, нарушения ст. 27.
    segments — передачи и ролики эфира (kind program|ad, start, end, lufs, title, post_id) в порядке времени."""
    segs = sorted(({**s, "start": _dt(s["start"]), "end": _dt(s["end"])} for s in segments), key=lambda s: s["start"])
    ad_by_hour: dict[int, float] = defaultdict(float)
    air_by_hour: dict[int, float] = defaultdict(float)
    for s in segs:  # секунды рекламы и эфира по часам местного времени (сегмент может пересекать границу часа)
        t = s["start"]
        while t < s["end"]:
            local = t + TZ_OFFSET
            hour_end = (local.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)) - TZ_OFFSET
            chunk = (min(s["end"], hour_end) - t).total_seconds()
            air_by_hour[local.hour] += chunk
            if s["kind"] == "ad":
                ad_by_hour[local.hour] += chunk
            t = min(s["end"], hour_end)
    hours = [{"hour": h, "ad_seconds": round(ad_by_hour[h]), "air_seconds": round(air_by_hour[h]),
              "share": round(ad_by_hour[h] / air_by_hour[h], 4) if air_by_hour[h] else 0.0} for h in range(24)]
    air_total = sum(air_by_hour.values())
    ad_total = sum(ad_by_hour.values())
    violations = []
    for h in hours:
        if h["air_seconds"] >= 1800 and h["share"] > HOUR_LIMIT:  # неполные часы (начало записи) не судим
            violations.append({"kind": "hour_share", "article": 27, "hour": h["hour"], "value": h["share"],
                               "limit": HOUR_LIMIT})
    day_share = round(ad_total / air_total, 4) if air_total else 0.0
    if air_total >= 20 * 3600 and day_share > DAY_LIMIT:
        violations.append({"kind": "day_share", "article": 27, "value": day_share, "limit": DAY_LIMIT})

    # рекламные блоки: подряд идущие ролики; громкость сравниваем с прерванной передачей
    breaks, prev_prog, cur = [], None, None
    for i, s in enumerate(segs):
        if s["kind"] == "program":
            if cur:
                cur["next_program"] = s["title"]
                breaks.append(cur)
                cur = None
            prev_prog = s
            continue
        if cur is None:
            cur = {"start": s["start"], "end": s["end"], "spots": [], "program": prev_prog["title"] if prev_prog else None,
                   "program_lufs": prev_prog["lufs"] if prev_prog else None,
                   "program_minutes": round((prev_prog["end"] - prev_prog["start"]).total_seconds() / 60, 1) if prev_prog else None}
        cur["end"] = s["end"]
        cur["spots"].append({"start": s["start"].isoformat(), "seconds": round((s["end"] - s["start"]).total_seconds()),
                             "lufs": s["lufs"], "title": s.get("title"), "post_id": s.get("post_id")})
    if cur:
        breaks.append(cur)
    out_breaks = []
    for b in breaks:
        loudest = max((sp["lufs"] for sp in b["spots"] if sp["lufs"] is not None), default=None)
        delta = round(loudest - b["program_lufs"], 1) if loudest is not None and b["program_lufs"] is not None else None
        loud = delta is not None and delta > LOUDNESS_TOLERANCE
        # прервана короткая передача: до и после блока — одна и та же передача короче 10 минут
        short = (b["program_minutes"] is not None and b["program_minutes"] < MIN_PROGRAM_MIN
                 and b.get("next_program") == b["program"])
        item = {"start": b["start"].isoformat(), "end": b["end"].isoformat(),
                "seconds": round((b["end"] - b["start"]).total_seconds()), "spots": b["spots"], "program": b["program"],
                "program_lufs": b["program_lufs"], "ad_lufs": loudest, "delta_lu": delta, "too_loud": loud,
                "short_program": short}
        out_breaks.append(item)
        if loud:
            violations.append({"kind": "loudness", "article": 27, "start": item["start"], "value": delta,
                               "limit": LOUDNESS_TOLERANCE})
        if short:
            violations.append({"kind": "short_program", "article": 27, "start": item["start"],
                               "value": b["program_minutes"], "limit": MIN_PROGRAM_MIN})
    return {"day": day, "hours": hours, "ad_seconds": round(ad_total), "air_seconds": round(air_total),
            "day_share": day_share, "breaks": out_breaks, "violations": violations,
            "limits": {"hour": HOUR_LIMIT, "day": DAY_LIMIT, "loudness_lu": LOUDNESS_TOLERANCE, "min_program_min": MIN_PROGRAM_MIN}}


_I_RE = re.compile(r"I:\s+(-?\d+(?:\.\d+)?)\s+LUFS")


def measure_loudness(path: str | Path, start: float | None = None, duration: float | None = None) -> float | None:
    """Интегральная громкость фрагмента записи по EBU R128 (LUFS) через ffmpeg. None — нет звука или ffmpeg."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not installed")
    args = ["ffmpeg", "-nostats", "-hide_banner"]
    if start is not None:
        args += ["-ss", f"{start:.2f}"]
    if duration is not None:
        args += ["-t", f"{duration:.2f}"]
    args += ["-i", str(path), "-filter_complex", "ebur128", "-f", "null", "-"]
    out = subprocess.run(args, capture_output=True, timeout=300)  # без shell: аргументы не интерпретируются
    found = _I_RE.findall(out.stderr.decode(errors="replace"))
    return float(found[-1]) if found else None  # последнее «I:» — итог за весь фрагмент
