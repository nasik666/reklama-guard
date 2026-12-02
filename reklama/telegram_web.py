"""Публичная веб-версия Telegram-канала (t.me/s/<канал>): посты без аккаунта и без Telegram API.

Даёт последние ~20 постов на страницу; листать назад — параметр ?before=<id>. HTML разбирается как данные
(stdlib html.parser), из страницы ничего не исполняется. Работает только для публичных каналов с включённым
предпросмотром.
"""

from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser

import httpx

_BG_URL = re.compile(r"background-image:url\('([^']+)'\)")


def parse_views(s: str) -> int | None:
    s = (s or "").strip().upper().replace(",", ".")
    m = re.fullmatch(r"([\d.]+)\s*([KM]?)", s)
    if not m:
        return None
    return int(float(m.group(1)) * {"": 1, "K": 1_000, "M": 1_000_000}[m.group(2)])


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.posts: list[dict] = []
        self.title: str | None = None
        self._cur: dict | None = None
        self._in_text = 0
        self._in_views = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "") or ""
        if tag == "meta" and a.get("property") == "og:title":
            self.title = unescape(a.get("content") or "")
        if tag == "div" and "tgme_widget_message " in cls + " " and a.get("data-post"):
            self._cur = {"post": a["data-post"], "text": "", "date": None, "photo": None, "video": None, "views": None,
                         "links": []}
            self.posts.append(self._cur)
        if self._cur is None:
            return
        if tag == "div" and "tgme_widget_message_text" in cls:
            self._in_text = 1
        elif self._in_text and tag == "div":
            self._in_text += 1
        elif self._in_text and tag == "br":
            self._cur["text"] += "\n"
        elif self._in_text and tag == "a" and a.get("href", "").startswith("http"):
            self._cur["links"].append(a["href"])  # ссылка под словом («Подробнее», «Регистрация») — часто это рекламодатель
        elif tag == "time" and a.get("datetime"):
            self._cur["date"] = a["datetime"]
        elif tag == "a" and "tgme_widget_message_photo_wrap" in cls and not self._cur["photo"]:
            m = _BG_URL.search(a.get("style", ""))
            if m:
                self._cur["photo"] = m.group(1)
        elif tag == "video" and a.get("src") and not self._cur["video"]:
            self._cur["video"] = a["src"]
        elif tag == "span" and "tgme_widget_message_views" in cls:
            self._in_views = True

    def handle_endtag(self, tag):
        if self._in_text and tag == "div":
            self._in_text -= 1
        if tag == "span":
            self._in_views = False

    def handle_data(self, data):
        if self._cur is None:
            return
        if self._in_text:
            self._cur["text"] += data
        elif self._in_views:
            self._cur["views"] = parse_views(data)


def parse_page(html: str) -> tuple[str | None, list[dict]]:
    p = _Parser()
    p.feed(html)
    for post in p.posts:
        post["text"] = re.sub(r"[ \t]+", " ", post["text"]).strip()
        post["id"] = int(post["post"].split("/")[-1])
    return p.title, p.posts


def fetch_channel(client: httpx.Client, channel: str, before: int | None = None) -> tuple[str | None, list[dict]]:
    r = client.get(f"https://t.me/s/{channel}" + (f"?before={before}" if before else ""))
    r.raise_for_status()
    return parse_page(r.text)
