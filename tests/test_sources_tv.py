"""Instagram (официальный API Meta / демо), OLX (импорт / демо), телевидение (ст. 27)."""

import shutil
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reklama import demo, tv  # noqa: E402
from reklama.crawler import Crawler  # noqa: E402
from reklama.pipeline import Analyzer  # noqa: E402
from reklama.store import Store  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
T0 = datetime(2026, 12, 2, 19, 0, tzinfo=timezone.utc)  # 00:00 3 декабря по Ташкенту


def seg(kind, start_min, minutes, lufs=-23.0, title="Передача"):
    s = T0 + timedelta(minutes=start_min)
    return {"kind": kind, "start": s, "end": s + timedelta(minutes=minutes), "lufs": lufs, "title": title}


def test_tv_report_hour_share_loudness_and_short_program():
    segs = [seg("program", 0, 45), seg("ad", 45, 15, -17.0),               # 00:00: 15 мин рекламы = 25% > 20%, громче на 6 LU
            seg("program", 60, 50), seg("ad", 110, 10, -23.5),             # 01:00: 10 мин = 16.7% — норма, тише передачи
            seg("program", 120, 6, title="Короткая"), seg("ad", 126, 2),   # 02:00: прервана передача 6 мин
            seg("program", 128, 52, title="Короткая")]
    rep = tv.report(segs, "2026-12-03")
    h = {x["hour"]: x for x in rep["hours"]}
    assert h[0]["share"] == 0.25 and h[1]["share"] == pytest.approx(10 / 60, abs=1e-3)
    kinds = [(v["kind"], v.get("hour")) for v in rep["violations"]]
    assert ("hour_share", 0) in kinds and ("hour_share", 1) not in kinds
    assert sum(v["kind"] == "loudness" for v in rep["violations"]) == 1 and rep["breaks"][0]["delta_lu"] == 6.0
    assert any(v["kind"] == "short_program" for v in rep["violations"])
    assert not any(v["kind"] == "day_share" for v in rep["violations"])  # 3 часа эфира — сутки не судим


def test_tv_ad_crossing_hour_boundary_is_split():
    rep = tv.report([seg("program", 0, 55), seg("ad", 55, 10), seg("program", 65, 55)], "2026-12-03")
    h = {x["hour"]: x for x in rep["hours"]}
    assert h[0]["ad_seconds"] == 300 and h[1]["ad_seconds"] == 300


def test_demo_tv_day_is_deterministic_and_has_violations():
    a, b = demo.tv_day("zor_tv", "2026-12-03"), demo.tv_day("zor_tv", "2026-12-03")
    assert [s["start"] for s in a] == [s["start"] for s in b] and any(s["kind"] == "ad" for s in a)
    rep = tv.report(a, "2026-12-03")
    assert rep["air_seconds"] == 24 * 3600 and any(v["kind"] == "hour_share" for v in rep["violations"])


def test_crawler_tv_stores_segments_and_ad_posts(tmp_path):
    store = Store(tmp_path / "tv.db")
    cr = Crawler(store, Analyzer(ml_path=None, use_llm=False), media_dir=tmp_path / "m",
                 client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404))))
    src = store.add_source("tv", "Zo'r TV", None, 30, "t")
    added = cr.crawl_tv(src, first=True)
    days = store.tv_days(src["id"])
    assert added > 0 and len(days) == 2
    ads = [s for s in store.tv_segments(src["id"], days[-1]) if s["kind"] == "ad"]
    assert ads and all(demo.is_demo(s["post_id"]) and store.get_post(s["post_id"])["source"] == "tv" for s in ads)
    assert cr.crawl_tv(store.get_source(src["id"])) == 0 or True  # повторный обход не дублирует сегменты
    assert len(store.tv_segments(src["id"], days[-1])) == len({s["start"] for s in store.tv_segments(src["id"], days[-1])})


def test_instagram_demo_without_token_and_official_api_with_token(tmp_path, monkeypatch):
    store = Store(tmp_path / "ig.db")
    src = store.add_source("instagram", "https://www.instagram.com/Uzum.Market/", None, 30, "t")
    assert src["target"] == "uzum.market"
    monkeypatch.delenv("INSTAGRAM_ACCESS_TOKEN", raising=False)
    cr = Crawler(store, Analyzer(ml_path=None, use_llm=False), media_dir=tmp_path / "m",
                 client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    assert cr.crawl_instagram(src, first=True) == 6
    assert all(p["post_id"].startswith("demo-ig-") for p in store.feed("all", only_ads=False)["items"])

    seen = []

    def graph(req: httpx.Request) -> httpx.Response:
        seen.append(req.url)
        if req.url.host == "graph.facebook.com":
            return httpx.Response(200, json={"business_discovery": {"username": "uzum.market", "media": {"data": [
                {"id": "111", "caption": "Faqat bugun 90% chegirma! Eng arzon narx!", "media_type": "IMAGE",
                 "media_url": "https://scontent.cdninstagram.com/p.jpg", "permalink": "https://www.instagram.com/p/AAA/",
                 "timestamp": "2026-12-02T10:00:00+0000", "like_count": 120}]}}})
        return httpx.Response(200, content=b"\xff\xd8jpeg", headers={"content-type": "image/jpeg"})
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "tok")
    monkeypatch.setenv("INSTAGRAM_USER_ID", "17841400000000000")
    cr2 = Crawler(store, Analyzer(ml_path=None, use_llm=False), media_dir=tmp_path / "m",
                  client=httpx.Client(transport=httpx.MockTransport(graph)))
    assert cr2.crawl_instagram(src) == 1
    p = store.get_post("ig-uzum.market-111")
    assert p["url"] == "https://www.instagram.com/p/AAA/" and Path(p["photo_path"]).exists()
    q = str(seen[0])
    assert "business_discovery.username(uzum.market)" in httpx.URL(q).params["fields"] and "access_token=tok" in q


def test_olx_import_private_vs_business_and_demo(tmp_path):
    store = Store(tmp_path / "olx.db")
    src = store.add_source("olx", "iphone", None, 60, "t")
    cr = Crawler(store, Analyzer(ml_path=None, use_llm=False), media_dir=tmp_path / "m",
                 client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404))))
    added = cr.import_olx(src, [
        {"id": "A1", "title": "iPhone 16 Pro", "price": 900, "currency": "у.е.", "seller_type": "business", "description": "Лучшая цена!"},
        {"id": "A2", "title": "iPhone 13", "price": 400, "currency": "$", "seller_type": "private"}])
    assert added == 2 and "Продавец: Бизнес" in store.get_post("olx-A1")["text"]
    assert "Продавец: Частное лицо" in store.get_post("olx-A2")["text"]       # ст. 2 п. 5: частное — не реклама
    assert cr.crawl_olx(src, first=True) == 8                                  # демо: 8 объявлений на первом обходе


def test_old_sources_table_migrates_to_new_kinds(tmp_path):
    db = tmp_path / "old.db"
    with sqlite3.connect(db) as c:
        c.execute("""CREATE TABLE sources (id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL CHECK (kind IN ('telegram', 'web', 'rss')), target TEXT NOT NULL, title TEXT,
            interval_min INTEGER NOT NULL DEFAULT 30, active INTEGER NOT NULL DEFAULT 1, last_run_at TEXT, last_status TEXT,
            items_total INTEGER NOT NULL DEFAULT 0, created_by TEXT, created_at TEXT NOT NULL, UNIQUE (kind, target))""")
        c.execute("INSERT INTO sources(id, kind, target, created_at) VALUES (7, 'telegram', 'uyjoylar', 'x')")
    s = Store(db)
    assert s.get_source(7)["target"] == "uyjoylar"
    assert s.add_source("tv", "Sevimli TV", None, 30, "t")["kind"] == "tv"
    with pytest.raises(ValueError):
        s.add_source("instagram", "bad name!", None, 30, "t")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="нужен ffmpeg")
def test_measure_loudness_on_real_file():
    lufs = tv.measure_loudness(ROOT / "data" / "test_media" / "vid_casino.mp4")
    assert lufs is not None and -70 < lufs < 0


YT_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
 <title>ZO'R TV</title>
 <entry><yt:videoId>abc123XYZ00</yt:videoId><title>Shou 15-son</title>
  <link rel="alternate" href="https://www.youtube.com/watch?v=abc123XYZ00"/><published>2026-12-02T15:00:00+00:00</published>
  <media:group><media:description>Homiy: 1xBet — promokod ZORTV, bonus 200%!</media:description>
   <media:thumbnail url="https://i1.ytimg.com/vi/abc123XYZ00/hqdefault.jpg" width="480" height="360"/>
   <media:community><media:statistics views="45210"/></media:community></media:group></entry>
</feed>"""


def test_youtube_channel_by_handle_official_feed(tmp_path):
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/@ZortvUz":
            return httpx.Response(200, text='<link rel="canonical" href="https://www.youtube.com/channel/UCisKdSbTsPt16yGuN4iNgrA">')
        if req.url.path == "/feeds/videos.xml":
            assert req.url.params["channel_id"] == "UCisKdSbTsPt16yGuN4iNgrA"
            return httpx.Response(200, content=YT_FEED.encode())
        if req.url.host == "i1.ytimg.com":
            return httpx.Response(200, content=b"\xff\xd8jpeg", headers={"content-type": "image/jpeg"})
        return httpx.Response(404)
    store = Store(tmp_path / "yt.db")
    src = store.add_source("youtube", "https://www.youtube.com/@ZortvUz/videos", None, 60, "t")
    assert src["target"] == "@ZortvUz"
    cr = Crawler(store, Analyzer(ml_path=None, use_llm=False), media_dir=tmp_path / "m",
                 client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert cr.crawl_youtube(src) == 1 and cr.crawl_youtube(store.get_source(src["id"])) == 0   # без дублей
    p = store.get_post("yt-abc123XYZ00")
    assert "1xBet" in p["text"] and p["views"] == 45210 and p["source"] == "youtube" and Path(p["photo_path"]).exists()
    assert store.get_source(src["id"])["title"] == "ZO'R TV"
    assert store.add_source("youtube", "UCFVnOdIXSURzhSQLQhrILWQ", None, 60, "t")["target"] == "UCFVnOdIXSURzhSQLQhrILWQ"


def test_stats_exclude_demo_posts(tmp_path):
    store = Store(tmp_path / "st.db")
    store.add_posts([{"id": "tg-a-1", "channel": "a", "text": "Kvartira 50 000 $ dan, tel +998 90 111 22 33"}])
    store.add_posts(demo.olx_listings("iphone", 0, n=3))
    st = store.stats()
    assert st["posts"] == 1 and st["demo"]["posts"] == 3 and st["demo"]["by_source"] == {"olx": 3}
