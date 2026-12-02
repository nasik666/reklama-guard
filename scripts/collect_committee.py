"""Сбор публикаций Комитета по конкуренции из публичного Telegram-канала через веб-версию t.me/s/ (без входа).

Цель — «золотой» набор: нарушения рекламы, подтверждённые самим регулятором (каналы, виды нарушений, статьи).

    python scripts/collect_committee.py --channel RaqobatGovUz --pages 60 --out data/external/committee/raqobat_posts.jsonl

Листает ленту назад (?before=<id>) с паузой между запросами. Сохраняет все посты; поле is_ad_related
отмечает посты о рекламе. HTML разбирается как данные (stdlib html.parser), ничего из страницы не исполняется.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from html.parser import HTMLParser
from pathlib import Path

import httpx

AD_RE = re.compile(r"reklam|реклам|рекла́м", re.I)


class _Parser(HTMLParser):
    """Достаёт из t.me/s/ посты: id, дату и текст."""

    def __init__(self):
        super().__init__()
        self.posts: list[dict] = []
        self._cur: dict | None = None
        self._in_text = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "") or ""
        if tag == "div" and "tgme_widget_message " in cls + " " and a.get("data-post"):
            self._cur = {"post": a["data-post"], "text": "", "date": None}
            self.posts.append(self._cur)
        elif self._cur is not None and tag == "div" and "tgme_widget_message_text" in cls:
            self._in_text = 1
        elif self._in_text and tag == "div":
            self._in_text += 1
        elif self._in_text and tag == "br":
            self._cur["text"] += "\n"
        elif self._cur is not None and tag == "time" and a.get("datetime"):
            self._cur["date"] = a["datetime"]

    def handle_endtag(self, tag):
        if self._in_text and tag == "div":
            self._in_text -= 1

    def handle_data(self, data):
        if self._in_text and self._cur is not None:
            self._cur["text"] += data


def fetch(client: httpx.Client, channel: str, before: int | None) -> list[dict]:
    url = f"https://t.me/s/{channel}" + (f"?before={before}" if before else "")
    r = client.get(url)
    r.raise_for_status()
    p = _Parser()
    p.feed(r.text)
    return p.posts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="RaqobatGovUz")
    ap.add_argument("--pages", type=int, default=60, help="сколько страниц ленты (≈20 постов на страницу)")
    ap.add_argument("--delay", type=float, default=1.0)
    ap.add_argument("--out", default="data/external/committee/raqobat_posts.jsonl")
    a = ap.parse_args()

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    seen: dict[str, dict] = {}
    before = None
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=30, follow_redirects=True) as client:
        for page in range(a.pages):
            try:
                posts = fetch(client, a.channel, before)
            except httpx.HTTPError as e:
                print(f"стр. {page}: {type(e).__name__}, останавливаюсь", file=sys.stderr)
                break
            if not posts:
                break
            for p in posts:
                pid = int(p["post"].split("/")[-1])
                text = re.sub(r"[ \t]+", " ", p["text"]).strip()
                seen[p["post"]] = {"id": f"tg-{a.channel}-{pid}", "post_id": pid, "url": f"https://t.me/{p['post']}",
                                   "date": p["date"], "text": text, "is_ad_related": bool(AD_RE.search(text))}
            ids = [int(p["post"].split("/")[-1]) for p in posts]
            new_before = min(ids)
            if before is not None and new_before >= before:
                break
            before = new_before
            print(f"стр. {page + 1}: {len(posts)} постов, до id {before}, всего {len(seen)}", file=sys.stderr)
            time.sleep(a.delay)
    rows = sorted(seen.values(), key=lambda r: r["post_id"], reverse=True)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    ad = sum(r["is_ad_related"] for r in rows)
    print(f"{len(rows)} постов ({rows[-1]['date'][:10] if rows else '-'} — {rows[0]['date'][:10] if rows else '-'}), "
          f"о рекламе: {ad} -> {out}")


if __name__ == "__main__":
    main()
