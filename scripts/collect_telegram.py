"""Сбор постов из ПУБЛИЧНЫХ Telegram-каналов для ручной разметки (тестовая выборка).

Нужны api_id / api_hash с https://my.telegram.org (Telethon, вход под своим аккаунтом).

    export TG_API_ID=... TG_API_HASH=...
    python scripts/collect_telegram.py --channels some_shop_uz another_channel --limit 300 --out data/raw_telegram.jsonl
    python scripts/collect_telegram.py --channels-file data/channels.txt --limit 200 --photos data/tg_photos

Дальше: streamlit run apps/labeler.py -- --input data/raw_telegram.jsonl --output data/test.jsonl
Собирайте только публичные каналы; персональные данные из постов в репозиторий не коммитьте.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def main() -> None:
    from telethon.sync import TelegramClient

    ap = argparse.ArgumentParser()
    ap.add_argument("--channels", nargs="*", default=[])
    ap.add_argument("--channels-file")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--min-len", type=int, default=30)
    ap.add_argument("--photos", help="папка для скачивания фото из постов")
    ap.add_argument("--out", default="data/raw_telegram.jsonl")
    a = ap.parse_args()

    channels = list(a.channels)
    if a.channels_file:
        channels += [l.strip().lstrip("@") for l in Path(a.channels_file).read_text().splitlines() if l.strip()]
    if a.photos:
        Path(a.photos).mkdir(parents=True, exist_ok=True)

    n = 0
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with TelegramClient("tg_session", int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"]) as client, \
            open(a.out, "a", encoding="utf-8") as f:
        for ch in channels:
            for msg in client.iter_messages(ch, limit=a.limit):
                text = msg.message or ""
                if len(text) < a.min_len and not msg.photo:
                    continue
                row = {"id": f"tg-{ch}-{msg.id}", "text": text, "source": "telegram", "channel": ch,
                       "url": f"https://t.me/{ch}/{msg.id}", "date": msg.date.isoformat() if msg.date else None,
                       "views": msg.views, "has_photo": bool(msg.photo)}
                if a.photos and msg.photo:
                    row["photo"] = client.download_media(msg, file=str(Path(a.photos) / f"{ch}_{msg.id}.jpg"))
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                n += 1
            print(f"{ch}: done")
    print(f"{n} постов -> {a.out}")


if __name__ == "__main__":
    main()
