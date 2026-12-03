"""Сборщик 24/7: обходит источники по расписанию и складывает найденные посты в ленту.

Каждый новый пост сразу получает бесплатную предварительную оценку: «похоже на рекламу» (adsignals) и
правила + ML (stage=prelim). AI-юрист (LLM) не вызывается — он запускается, когда инспектор открывает пост.

Источники:
  telegram — публичный канал через t.me/s/ (без аккаунта); первое фото поста скачивается как доказательство
  web      — страница сайта (акции банка, раздел рекламы СМИ): новый пост, когда меняется текст страницы
  rss      — RSS/Atom-лента
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

import httpx

from . import demo, instagram
from .adsignals import ad_signals
from .pipeline import Analyzer
from .store import Store
from .telegram_web import fetch_channel

log = logging.getLogger("reklama.crawler")
MEDIA_DIR = Path(__file__).resolve().parent.parent / "data" / "tg_photos"
MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_VIDEO_BYTES = 50 * 1024 * 1024  # как и в media.extract_video
# медиа качаем только с CDN Telegram: ссылки берутся из HTML канала, и чужая ссылка не должна заставить сервер
# сходить во внутреннюю сеть (SSRF). Только https, без переходов по редиректам
MEDIA_HOSTS = ("telesco.pe", "cdn-telegram.org", "telegram-cdn.org", "telegram.org",
               "cdninstagram.com", "fbcdn.net",  # + CDN Instagram для официального API Meta
               "ytimg.com")  # обложки видео YouTube
DEMO_SOURCES = os.getenv("REKLAMA_DEMO_SOURCES", "1") not in ("0", "false", "no")  # демо там, где нет доступа
PREFETCH_VIDEOS = os.getenv("REKLAMA_PREFETCH_VIDEO", "1") not in ("0", "false", "no")
PREFETCH_MIN_SCORE = 2   # «похоже на рекламу»
PREFETCH_PER_CYCLE = 3   # видео за один цикл сборщика (~раз в минуту)
UA = {"User-Agent": "Mozilla/5.0 (compatible; ReklamaGuard/0.3; regulator ad monitoring prototype)"}


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "footer", "header", "svg"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        if tag == "title":
            self._in_title = True
        if tag in ("p", "div", "li", "h1", "h2", "h3", "br", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_text(html: str) -> tuple[str, str]:
    p = _TextExtractor()
    p.feed(html)
    text = re.sub(r"[ \t\r\f\v]+", " ", "".join(p.parts))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return p.title.strip(), text


def media_url_allowed(url: str | None, hosts: tuple[str, ...] = MEDIA_HOSTS) -> bool:
    try:
        u = httpx.URL(url or "")
    except Exception:
        return False
    return u.scheme == "https" and any(u.host == h or u.host.endswith("." + h) for h in hosts)


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:16]


class Crawler:
    def __init__(self, store: Store, prelim: Analyzer, media_dir: Path = MEDIA_DIR, client: httpx.Client | None = None,
                 media_hosts: tuple[str, ...] = MEDIA_HOSTS):
        self.store, self.prelim, self.media_dir, self.media_hosts = store, prelim, media_dir, media_hosts
        self.client = client or httpx.Client(headers=UA, timeout=20, follow_redirects=True)
        self.lock = threading.Lock()
        self._video_failed: set[str] = set()

    # ---------- общий путь: новый пост -> лента ----------
    def _ingest(self, src: dict, rows: list[dict]) -> int:
        fresh = []
        for r in rows:
            if self.store.get_post(r["id"]) is not None:
                continue
            score, _ = ad_signals(r["text"], r.get("channel"))
            r.update(source_id=src["id"], ad_score=score)
            fresh.append(r)
        if not fresh:
            return 0
        self.store.add_posts(fresh)
        for r in fresh:  # предварительная оценка — бесплатно, без LLM
            res = self.prelim.analyze(r["text"], source=r.get("source"), channel=r.get("channel"), use_llm=False)
            self.store.save_analysis(r["id"], "prelim", res)
        return len(fresh)

    def _download_photo(self, url: str, name: str) -> str | None:
        if not media_url_allowed(url, self.media_hosts):
            return None
        try:
            r = self.client.get(url, follow_redirects=False)
            if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image/") \
                    or len(r.content) > MAX_PHOTO_BYTES:
                return None
            self.media_dir.mkdir(parents=True, exist_ok=True)
            path = self.media_dir / f"{name}.jpg"
            path.write_bytes(r.content)
            return str(path)
        except httpx.HTTPError:
            return None

    def fetch_video(self, post: dict) -> str | None:
        """Видео Telegram-поста скачивается только когда инспектор открыл пост (не на каждом обходе: это сотни МБ).
        Ссылка CDN временная: если она протухла, берём свежую со страницы канала. Возвращает путь к файлу."""
        url, pid = post.get("media_url"), post.get("id", "")
        m = re.fullmatch(r"tg-(.+)-(\d+)", pid)
        if not url or not m:
            return None
        ch, msg = m.group(1), int(m.group(2))
        data = self._download_video(url)
        if data is None:
            try:
                _, posts = fetch_channel(self.client, ch, before=msg + 1)
                fresh = next((p["video"] for p in posts if p["id"] == msg and p["video"]), None)
            except httpx.HTTPError:
                fresh = None
            data = self._download_video(fresh) if fresh else None
        if data is None:
            return None
        self.media_dir.mkdir(parents=True, exist_ok=True)
        path = self.media_dir / f"{ch}_{msg}.mp4"
        path.write_bytes(data)
        return str(path)

    def _download_video(self, url: str) -> bytes | None:
        if not media_url_allowed(url, self.media_hosts):
            return None
        try:
            with self.client.stream("GET", url, follow_redirects=False) as r:
                if r.status_code != 200 or not r.headers.get("content-type", "").startswith("video/"):
                    return None
                if int(r.headers.get("content-length") or 0) > MAX_VIDEO_BYTES:
                    return None
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf += chunk
                    if len(buf) > MAX_VIDEO_BYTES:
                        return None
                return bytes(buf)
        except httpx.HTTPError:
            return None

    # ---------- источники ----------
    def crawl_telegram(self, src: dict, pages: int = 1) -> int:
        ch = src["target"]
        rows, before = [], None
        for _ in range(pages):
            title, posts = fetch_channel(self.client, ch, before)
            if title and not src.get("title"):
                self.store.update_source(src["id"], "crawler", title=title)
            if not posts:
                break
            for p in posts:
                pid = f"tg-{ch}-{p['id']}"
                if not p["text"] and not p["photo"] and not p["video"]:
                    continue
                if self.store.get_post(pid) is not None:
                    continue
                photo = self._download_photo(p["photo"], f"{ch}_{p['id']}") if p["photo"] else None
                rows.append({"id": pid, "text": p["text"] or "[медиа без подписи]", "source": "telegram", "channel": ch,
                             "url": f"https://t.me/{p['post']}", "date": p["date"], "views": p["views"],
                             "photo": photo, "media_url": p["video"], "has_photo": bool(p["photo"] or p["video"]),
                             "links": p["links"]})
            before = min(p["id"] for p in posts)
        return self._ingest(src, rows)

    def crawl_web(self, src: dict) -> int:
        r = self.client.get(src["target"])
        r.raise_for_status()
        title, text = html_text(r.text)
        if title and not src.get("title"):
            self.store.update_source(src["id"], "crawler", title=title[:120])
        text = text[:6000]
        if len(text) < 40:
            return 0
        row = {"id": f"web-{src['id']}-{_sha(text)}", "text": text, "source": "web", "channel": None,
               "url": src["target"], "date": None}
        return self._ingest(src, [row])

    def crawl_rss(self, src: dict) -> int:
        """RSS 2.0 / Atom, в том числе с пространством имён (например, xmlns="http://backend.userland.com/rss2"):
        теги сравниваем по локальному имени."""
        r = self.client.get(src["target"])
        r.raise_for_status()
        root = ET.fromstring(r.content)  # данные ленты, не код; внешние сущности ElementTree не загружает
        local = lambda el: el.tag.rsplit("}", 1)[-1]  # noqa: E731
        items = [el for el in root.iter() if local(el) in ("item", "entry")]
        rows = []
        for it in items[:50]:
            kids = {}
            for ch in it:
                kids.setdefault(local(ch), ch)
            get = lambda *names: next((kids[n].text for n in names if n in kids and kids[n].text), "")  # noqa: E731
            link = get("link") or (kids["link"].get("href", "") if "link" in kids else "")
            body = html_text(get("description", "summary", "content"))[1]
            text = f"{get('title')}\n{body}".strip()
            if len(text) < 20:
                continue
            rows.append({"id": f"rss-{src['id']}-{_sha(link or text)}", "text": text[:6000], "source": "web", "channel": None,
                         "url": link or src["target"], "date": get("pubDate", "updated", "published") or None})
        return self._ingest(src, rows)

    # ---------- YouTube: официальная публичная лента канала (Atom), без ключа и без входа ----------
    def youtube_channel_id(self, target: str) -> str:
        if target.startswith("UC") and len(target) == 24:
            return target
        r = self.client.get(f"https://www.youtube.com/{target}")  # страница канала: берём из неё только id
        r.raise_for_status()
        m = re.search(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"', r.text) \
            or re.search(r'"externalId":"(UC[\w-]{22})"', r.text)
        if not m:
            raise RuntimeError(f"youtube channel id not found for {target}")
        return m.group(1)

    def crawl_youtube(self, src: dict) -> int:
        """Последние видео канала (до 15): название + описание (там промокоды, ссылки, «реклама»), обложка, просмотры.
        Сами видео не скачиваются (правила YouTube) — содержание проверяется по тексту и обложке."""
        cid = self.youtube_channel_id(src["target"])
        r = self.client.get("https://www.youtube.com/feeds/videos.xml", params={"channel_id": cid})
        r.raise_for_status()
        ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
              "m": "http://search.yahoo.com/mrss/"}
        root = ET.fromstring(r.content)  # данные ленты, не код
        channel = (root.findtext("a:title", default="", namespaces=ns) or src["target"]).strip()
        if channel and not src.get("title"):
            self.store.update_source(src["id"], "crawler", title=channel[:120])
        rows = []
        for e in root.findall("a:entry", ns):
            vid = e.findtext("yt:videoId", default="", namespaces=ns)
            if not vid or self.store.get_post(f"yt-{vid}") is not None:
                continue
            title = e.findtext("a:title", default="", namespaces=ns).strip()
            desc = (e.findtext("m:group/m:description", default="", namespaces=ns) or "").strip()
            thumb = e.find("m:group/m:thumbnail", ns)
            stats = e.find("m:group/m:community/m:statistics", ns)
            link = e.find("a:link", ns)
            text = f"{title}\n{desc}".strip()[:6000]
            photo = self._download_photo(thumb.get("url"), f"yt_{vid}") if thumb is not None and thumb.get("url") else None
            rows.append({"id": f"yt-{vid}", "text": text or "[видео без описания]", "source": "youtube", "channel": channel,
                         "url": link.get("href") if link is not None else f"https://www.youtube.com/watch?v={vid}",
                         "date": e.findtext("a:published", default=None, namespaces=ns),
                         "views": int(stats.get("views")) if stats is not None and (stats.get("views") or "").isdigit() else None,
                         "photo": photo, "has_photo": bool(photo)})
        return self._ingest(src, rows)

    # ---------- Instagram, OLX, ТВ: настоящий коннектор, если есть доступ, иначе демо-данные ----------
    def crawl_instagram(self, src: dict, first: bool = False) -> int:
        if instagram.configured():  # официальный API Meta (Business Discovery)
            rows = instagram.fetch_business_media(self.client, src["target"], limit=25 if first else 10)
            rows = [r for r in rows if self.store.get_post(r["id"]) is None]
            for r in rows:
                url = r.pop("photo_url", None)
                if url:
                    r["photo"] = self._download_photo(url, f"ig_{src['target']}_{r['id'].rsplit('-', 1)[-1]}")
                    r["has_photo"] = True
            return self._ingest(src, rows)
        if not DEMO_SOURCES:
            raise RuntimeError("нужен доступ к API Meta: INSTAGRAM_ACCESS_TOKEN и INSTAGRAM_USER_ID")
        # синтетику нельзя приписывать реальному аккаунту: в демо-режиме имя всегда с префиксом demo_
        name = src["target"] if src["target"].startswith("demo") else f"demo_{src['target']}"
        return self._ingest(src, demo.instagram_posts(name, int(src.get("items_total") or 0), n=6 if first else 1))

    def import_olx(self, src: dict, items: list[dict]) -> int:
        """Объявления OLX из файла (выгрузка партнёрского API или собранные вручную): title, description, price,
        currency, seller_type (private|business), url, date, id."""
        rows = []
        for it in items:
            seller = "Бизнес (магазин)" if str(it.get("seller_type", "")).lower() in ("business", "бизнес", "biznes") else "Частное лицо"
            price = f"{it.get('price', '')} {it.get('currency', '')}".strip()
            text = f"{it.get('title', '').strip()}\nЦена: {price or '—'}\nПродавец: {seller}\n{(it.get('description') or '').strip()}"
            rows.append({"id": f"olx-{it['id']}" if it.get("id") else f"olx-{_sha(text)}", "text": text.strip(),
                         "source": "olx", "channel": f"olx:{src['target']}", "url": it.get("url"), "date": it.get("date")})
        return self._ingest(src, rows)

    def crawl_olx(self, src: dict, first: bool = False) -> int:
        if not DEMO_SOURCES:  # живого коннектора к OLX нет: только импорт выгрузки (import_olx)
            return 0
        return self._ingest(src, demo.olx_listings(src["target"], int(src.get("items_total") or 0), n=8 if first else 2))

    def crawl_tv(self, src: dict, first: bool = False) -> int:
        """Эфир телеканала до текущего момента: сегменты — в tv_segments, рекламные ролики — в ленту как посты
        (расшифровка речи проходит ту же проверку). При первом обходе — ещё и вчерашние сутки целиком."""
        if not DEMO_SOURCES:  # реальный адаптер эфира (поток или эфирные справки) пока не подключён
            return 0
        from .tv import local_day
        now = datetime.now(timezone.utc)
        days = [local_day(now - timedelta(days=1)), local_day(now)] if first else [local_day(now)]
        known = {s["start"] for d in days for s in self.store.tv_segments(src["id"], d)}
        channel = src.get("title") or src["target"]
        if not channel.lower().startswith("demo"):  # синтетический эфир нельзя приписывать реальному телеканалу
            channel = f"Demo · {channel}"
        added = 0
        for day in days:
            segs = [s for s in demo.tv_day(src["target"], day) if s["start"] <= now and s["start"].isoformat() not in known]
            rows, seen = [], set()
            for s in segs:
                s["day"] = day
                if s["kind"] == "ad":  # ролик (креатив) — один пост; каждый выход в эфир ссылается на него
                    s["post_id"] = f"{demo.DEMO_PREFIX}tv-{src['id']}-{day}-{s['creative']}"
                    if s["post_id"] not in seen:
                        seen.add(s["post_id"])
                        rows.append({"id": s["post_id"], "text": s["transcript"], "source": "tv", "channel": channel,
                                     "url": None, "date": s["start"].isoformat()})
            added += self._ingest(src, rows)
            self.store.add_tv_segments(src["id"], segs)
        return added

    def run_source(self, src: dict) -> tuple[int, str]:
        first = not src.get("last_run_at")
        try:
            with self.lock:
                if src["kind"] == "telegram":
                    added = self.crawl_telegram(src, pages=3 if first else 1)
                elif src["kind"] == "web":
                    added = self.crawl_web(src)
                elif src["kind"] == "instagram":
                    added = self.crawl_instagram(src, first)
                elif src["kind"] == "olx":
                    added = self.crawl_olx(src, first)
                elif src["kind"] == "tv":
                    added = self.crawl_tv(src, first)
                elif src["kind"] == "youtube":
                    added = self.crawl_youtube(src)
                else:
                    added = self.crawl_rss(src)
            status = f"ok: +{added}"
        except Exception as e:  # один сломанный источник не должен останавливать остальные
            added, status = 0, f"error: {type(e).__name__}: {str(e)[:120]}"
            log.warning("source %s failed: %s", src["target"], e)
        self.store.mark_source_run(src["id"], status, added)
        return added, status

    def run_due(self) -> list[tuple[int, int, str]]:
        out = []
        for src in self.store.due_sources():
            added, status = self.run_source(src)
            out.append((src["id"], added, status))
            time.sleep(1)  # вежливая пауза между источниками
        if PREFETCH_VIDEOS:
            self.prefetch_videos(PREFETCH_PER_CYCLE)
        return out

    def prefetch_videos(self, limit: int = 2) -> int:
        """Заранее скачать видео похожих на рекламу постов, чтобы разбор при открытии не ждал загрузку.
        По несколько штук за цикл; не скачавшиеся больше не пробуем до перезапуска."""
        done = 0
        for post in self.store.posts_without_video(PREFETCH_MIN_SCORE, limit, skip=self._video_failed):
            path = self.fetch_video(post)
            if path:
                self.store.set_post_video(post["id"], path)
                done += 1
            else:
                self._video_failed.add(post["id"])
        return done


def start_background(crawler: Crawler, every_sec: int = 60) -> threading.Event:
    """Фоновый поток: раз в минуту обходит источники, у которых подошло время. Возвращает событие остановки."""
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                crawler.run_due()
            except Exception:
                log.exception("crawler loop failed")
            stop.wait(every_sec)

    threading.Thread(target=loop, name="crawler", daemon=True).start()
    return stop
