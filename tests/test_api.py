"""API с авторизацией: роли, лента с проверкой AI при открытии, источники, сборщик, жалобы по служебному ключу."""

import io
import sqlite3
import sys
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reklama.crawler import Crawler, html_text  # noqa: E402
from reklama.llm import LLMResult, LLMViolation  # noqa: E402
from reklama.monitor import Monitor  # noqa: E402
from reklama.pipeline import Analyzer  # noqa: E402
from reklama.store import Store  # noqa: E402
from reklama.telegram_web import parse_page, parse_views  # noqa: E402

KEY = {"X-Service-Key": "test-key"}
POSTS = [
    {"id": "p1", "channel": "ch_a", "text": "Mostbet: sport stavka qiling! Bonus 200%. Yozing @bet_admin_uz"},
    {"id": "p2", "channel": "ch_b", "text": "1xBet — ставки на футбол, бонус новичкам. Пиши @bet_admin_uz"},
    {"id": "p3", "channel": "ch_a", "text": "Сегодня в Ташкенте солнечно, до +12 градусов."},
]


@pytest.fixture
def app_env(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("REKLAMA_DB", str(tmp_path / "api.db"))
    monkeypatch.setenv("REKLAMA_USE_LLM", "0")
    monkeypatch.setenv("REKLAMA_SERVICE_KEY", "test-key")
    monkeypatch.setenv("REKLAMA_CRAWLER", "0")
    monkeypatch.setenv("REKLAMA_ADMIN_PASSWORD", "admin-pass-1")
    from apps.api import app, state

    with TestClient(app) as boss:
        assert boss.post("/auth/login", json={"username": "admin", "password": "admin-pass-1"}).status_code == 200
        state["store"].create_user("ivan", "Иван Инспектор", "inspector", "inspector-pass-1")
        worker = TestClient(app)
        assert worker.post("/auth/login", json={"username": "ivan", "password": "inspector-pass-1"}).status_code == 200
        anon = TestClient(app)
        yield boss, worker, anon, state


def test_auth_required_and_roles(app_env):
    boss, worker, anon, _ = app_env
    assert anon.get("/feed").status_code == 401
    assert anon.post("/auth/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    assert worker.get("/auth/me").json()["role"] == "inspector"
    assert worker.get("/users").status_code == 403                      # пользователи — только начальник
    assert worker.post("/sources", json={"kind": "telegram", "target": "uyjoylar"}).status_code == 403
    assert worker.post("/analyze", json={"text": "x"}).status_code == 403  # ручной анализ — начальник/служба
    assert boss.get("/users").status_code == 200
    assert boss.post("/auth/logout").status_code == 200 and boss.get("/feed").status_code == 401


def test_chief_manages_users(app_env):
    boss, _, anon, _ = app_env
    boss.post("/auth/login", json={"username": "admin", "password": "admin-pass-1"})
    u = boss.post("/users", json={"username": "olga", "full_name": "Ольга", "role": "inspector", "password": "olga-pass-12"}).json()
    assert u["role"] == "inspector"
    assert boss.post("/users", json={"username": "olga", "full_name": "x", "password": "olga-pass-12"}).status_code == 400
    boss.patch(f"/users/{u['id']}", json={"active": False})
    assert anon.post("/auth/login", json={"username": "olga", "password": "olga-pass-12"}).status_code == 401
    me = boss.get("/auth/me").json()
    assert boss.patch(f"/users/{me['id']}", json={"active": False}).status_code == 400  # себя не отключить


def test_login_rate_limit(app_env):
    _, _, anon, _ = app_env
    for _ in range(5):
        anon.post("/auth/login", json={"username": "ivan", "password": "nope"})
    assert anon.post("/auth/login", json={"username": "ivan", "password": "inspector-pass-1"}).status_code == 429


def test_feed_open_runs_ai_and_creates_case(app_env):
    boss, worker, _, state = app_env
    assert boss.post("/posts", json=POSTS).json() == {"added": 3}
    found = worker.get("/feed?tab=found").json()
    ids = [i["post_id"] for i in found["items"]]
    assert "p1" in ids and "p3" not in ids                           # погода — не похоже на рекламу
    assert found["items"][0]["prelim_categories"]                     # предварительная оценка без LLM
    full = state["analyzer"]
    full.llm = MagicMock(model="claude-opus-5-5")
    full.llm.analyze.return_value = LLMResult(violations=[LLMViolation("gambling", "stavka", "ставки", [46], 0.9)],
                                              is_ad=True, model="claude-opus-5-5")
    try:
        cid = worker.post("/feed/p1/open").json()["case_id"]
        assert worker.post("/feed/p1/open").json()["case_id"] == cid and full.llm.analyze.call_count == 1  # AI один раз
    finally:
        full.llm = None
    card = worker.get(f"/cases/{cid}").json()
    assert card["analysis"]["status"] == "violation" and card["analysis_meta"]["stage"] == "full"
    assert any(a["action"] == "ai_review" and a["actor"] == "Иван Инспектор" for a in card["audit"])
    assert worker.get("/feed?tab=checked").json()["total"] == 1
    r = worker.post(f"/cases/{cid}/decision", json={"action": "confirm"}).json()
    assert r["state"] == "confirmed" and r["decided_by"] == "Иван Инспектор"
    assert worker.request("DELETE", f"/cases/{cid}", json={"reason": "spam"}).status_code == 403  # удаляет только начальник
    assert boss.request("DELETE", f"/cases/{cid}", json={"reason": "test"}).json() == {"deleted": cid}


def test_open_clean_post_still_creates_case(app_env):
    boss, worker, _, _ = app_env
    boss.post("/posts", json=POSTS)
    cid = worker.post("/feed/p3/open").json()["case_id"]
    assert worker.get(f"/cases/{cid}").json()["case"]["ai_status"] == "clean"


def test_ai_daily_limit(app_env, monkeypatch):
    boss, worker, _, state = app_env
    import apps.api as api
    boss.post("/posts", json=POSTS)
    monkeypatch.setattr(api, "AI_DAILY_LIMIT", 0)
    state["analyzer"].llm = MagicMock(model="m")
    try:
        assert worker.post("/feed/p1/open").status_code == 429
    finally:
        state["analyzer"].llm = None


def test_complaints_need_service_key_and_media(app_env):
    _, worker, anon, _ = app_env
    from PIL import Image
    assert anon.post("/complaints", json={"text": "Казино бонус"}).status_code == 401
    buf = io.BytesIO()
    Image.new("RGB", (30, 30), (200, 30, 30)).save(buf, format="PNG")
    r = anon.post("/complaints/image", headers=KEY, files={"file": ("a.png", buf.getvalue(), "image/png")},
                  data={"text": "Mostbet bonus 200%", "channel": "bet_uz", "url": "https://t.me/bet_uz/5"}).json()
    cid = r["case_id"]
    card = worker.get(f"/cases/{cid}").json()
    assert card["post"]["channel"] == "bet_uz" and card["post"]["media_kind"] == "image"
    assert worker.get(f"/cases/{cid}/media").headers["content-type"].startswith("image/")
    assert anon.get(f"/cases/{cid}/media").status_code == 401
    db = worker.get("/health").json()["db"]
    with sqlite3.connect(db) as c:
        c.execute("UPDATE posts SET photo_path='/etc/hosts' WHERE id=(SELECT post_id FROM cases WHERE id=?)", (cid,))
    assert worker.get(f"/cases/{cid}/media").status_code == 404
    assert worker.get("/feed?tab=complaints").json()["total"] == 1
    big = [{"text": "x", "use_llm": True}] * 51
    assert anon.post("/analyze/batch", headers=KEY, json=big).status_code == 413


def test_sources_crud_by_chief(app_env):
    boss, worker, _, _ = app_env
    s = boss.post("/sources", json={"kind": "telegram", "target": "https://t.me/s/uyjoylar", "interval_min": 15}).json()
    assert s["target"] == "uyjoylar"
    assert boss.post("/sources", json={"kind": "telegram", "target": "@uyjoylar"}).status_code == 400   # дубль
    assert boss.post("/sources", json={"kind": "web", "target": "bank.uz/aksiya"}).status_code == 400  # без схемы
    assert worker.get("/sources").json()[0]["target"] == "uyjoylar"
    assert boss.patch(f"/sources/{s['id']}", json={"active": False}).json()["active"] == 0


# ---------- сборщик ----------
TG_HTML = """<html><head><meta property="og:title" content="UyJoylar.uz"></head><body>
<div class="tgme_widget_message text_not_supported_wrap js-widget_message" data-post="uyjoylar/101">
 <a class="tgme_widget_message_photo_wrap" style="width:400px;background-image:url('https://cdn4.telesco.pe/p101.jpg')"></a>
 <div class="tgme_widget_message_text js-message_text">Kvartira 62 000 $ dan<br/>Chilonzor, +998 90 111 22 33</div>
 <span class="tgme_widget_message_views">50.3K</span><time datetime="2026-12-01T10:00:00+00:00"></time></div>
<div class="tgme_widget_message js-widget_message" data-post="uyjoylar/102">
 <video src="https://cdn4.telesco.pe/v102.mp4"></video>
 <div class="tgme_widget_message_text">Yangi uylar, narxi 800 mln so'm</div><time datetime="2026-12-02T10:00:00+00:00"></time></div>
</body></html>"""


def test_parse_telegram_page():
    title, posts = parse_page(TG_HTML)
    assert title == "UyJoylar.uz" and [p["id"] for p in posts] == [101, 102]
    assert posts[0]["photo"] == "https://cdn4.telesco.pe/p101.jpg" and posts[0]["views"] == 50300
    assert "\n" in posts[0]["text"] and posts[1]["video"] == "https://cdn4.telesco.pe/v102.mp4"
    assert parse_views("1.2M") == 1_200_000 and parse_views("abc") is None


def test_crawler_telegram_web_rss(tmp_path):
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "t.me":
            return httpx.Response(200, text=TG_HTML if "before" not in str(req.url) else "<html></html>")
        if req.url.path.endswith(".jpg"):
            return httpx.Response(200, content=b"\xff\xd8jpeg", headers={"content-type": "image/jpeg"})
        if req.url.path == "/rss":
            return httpx.Response(200, content=b"""<rss><channel><item><title>Kredit 0% foizsiz!</title>
                <link>https://bank.example/a1</link><description>Faqat bugun, shoshiling</description></item></channel></rss>""")
        return httpx.Response(200, text="<html><title>Aksiyalar</title><body><nav>menu</nav><p>Kredit 0% foizsiz, "
                                         "boshlang'ich to'lovsiz! Narxi 5 000 000 so'm</p></body></html>")
    store = Store(tmp_path / "c.db")
    cr = Crawler(store, Analyzer(ml_path=None, use_llm=False), media_dir=tmp_path / "media",
                 client=httpx.Client(transport=httpx.MockTransport(handler)))
    tg = store.add_source("telegram", "uyjoylar", None, 30, "t")
    web = store.add_source("web", "https://bank.example/aksiya", None, 30, "t")
    rss = store.add_source("rss", "https://bank.example/rss", None, 30, "t")
    assert cr.run_source(tg) == (2, "ok: +2")
    assert cr.run_source(store.get_source(tg["id"]))[0] == 0               # повторно — без дублей
    p = store.get_post("tg-uyjoylar-101")
    assert p["views"] == 50300 and Path(p["photo_path"]).exists() and p["ad_score"] >= 2
    assert store.get_post("tg-uyjoylar-102")["media_url"].endswith(".mp4")
    assert store.get_source(tg["id"])["title"] == "UyJoylar.uz"
    assert cr.run_source(web)[0] == 1 and cr.run_source(store.get_source(web["id"]))[0] == 0  # страница не менялась
    assert cr.run_source(rss)[0] == 1
    feed = store.feed("found")
    assert feed["total"] >= 3 and any("foreign_currency_price" in i["prelim_categories"] for i in feed["items"])
    assert store.due_sources() == []                                       # все только что обойдены


def test_html_text_skips_nav_and_scripts():
    title, text = html_text("<title>T</title><nav>menu</nav><script>x=1</script><p>Hello</p><p>World</p>")
    assert title == "T" and "menu" not in text and "x=1" not in text and "Hello" in text


def test_hidden_links_become_contacts_and_own_footer_is_ignored(tmp_path):
    html = """<div class="tgme_widget_message" data-post="spotuz/7"><div class="tgme_widget_message_text">
      Партнёрский материал. <a href="https://t.me/super_bonus_bot">Регистрация</a> ·
      <a href="https://t.me/spotuz">Telegram</a> <a href="https://instagram.com/spot.uz">Instagram</a>
      <a href="https://youtube.com/@SpotUz">YouTube</a></div><time datetime="2026-12-01T10:00:00+00:00"></time></div>"""
    _, posts = parse_page(html)
    assert "https://t.me/super_bonus_bot" in posts[0]["links"]
    s = Store(tmp_path / "e.db")
    s.add_posts([{"id": "x", "channel": "spotuz", "text": posts[0]["text"], "links": posts[0]["links"]}])
    with sqlite3.connect(s.path) as c:
        ents = {tuple(r) for r in c.execute("SELECT kind, value FROM entities")}
    assert ents == {("telegram", "super_bonus_bot")}


def test_video_downloaded_on_open_with_fresh_link(tmp_path, monkeypatch):
    """Видео Telegram-поста скачивается, когда инспектор открыл пост; протухшая ссылка CDN обновляется со страницы."""
    from reklama import media

    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        if req.url.host == "t.me":
            return httpx.Response(200, text=TG_HTML)
        if req.url.path == "/v102.mp4":
            return httpx.Response(200, content=b"\x00\x00mp4", headers={"content-type": "video/mp4"})
        return httpx.Response(403)                                          # старая ссылка протухла
    monkeypatch.setattr(media, "extract_video", lambda data, **kw: media.VideoContent(
        frames=[], transcript="Mostbet: stavka qiling, bonus 200%", duration=10.0))
    store = Store(tmp_path / "v.db")
    an = Analyzer(ml_path=None, use_llm=False)
    cr = Crawler(store, an, media_dir=tmp_path / "media", client=httpx.Client(transport=httpx.MockTransport(handler)))
    store.add_posts([{"id": "tg-uyjoylar-102", "channel": "uyjoylar", "source": "telegram", "text": "Yangi video",
                      "media_url": "https://cdn4.telesco.pe/old.mp4"}])
    cid = Monitor(store, an, an, video_fetcher=cr.fetch_video).review("tg-uyjoylar-102", "test", daily_limit=10)
    assert any("before=103" in u for u in seen)                            # свежая ссылка взята со страницы канала
    card = store.get_case(cid)
    assert card["post"]["has_video"] and Path(card["post"]["video_path"]).read_bytes() == b"\x00\x00mp4"
    assert "[Речь в видео]" in card["analysis"]["text"] and card["analysis"]["status"] != "clean"


def test_crawler_prefetches_videos_of_ad_like_posts(tmp_path):
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/ok.mp4":
            return httpx.Response(200, content=b"mp4", headers={"content-type": "video/mp4"})
        if req.url.host == "t.me":
            return httpx.Response(200, text="<html></html>")
        return httpx.Response(404)
    store = Store(tmp_path / "pf.db")
    cr = Crawler(store, Analyzer(ml_path=None, use_llm=False), media_dir=tmp_path / "media",
                 client=httpx.Client(transport=httpx.MockTransport(handler)))
    store.add_posts([{"id": "tg-a-1", "channel": "a", "text": "ad", "ad_score": 4, "media_url": "https://cdn4.telesco.pe/ok.mp4"},
                     {"id": "tg-a-2", "channel": "a", "text": "ad", "ad_score": 3, "media_url": "https://cdn4.telesco.pe/gone.mp4"},
                     {"id": "tg-a-3", "channel": "a", "text": "news", "ad_score": 0, "media_url": "https://cdn4.telesco.pe/ok.mp4"}])
    assert cr.prefetch_videos(limit=5) == 1
    assert store.get_post("tg-a-1")["video_path"] and store.get_post("tg-a-3")["video_path"] is None  # не реклама — не качаем
    assert cr.prefetch_videos(limit=5) == 0 and "tg-a-2" in cr._video_failed                            # битое не повторяем


def test_video_download_failure_does_not_block_review(tmp_path):
    store = Store(tmp_path / "v2.db")
    an = Analyzer(ml_path=None, use_llm=False)
    cr = Crawler(store, an, media_dir=tmp_path / "media",
                 client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404))))
    store.add_posts([{"id": "tg-ch-5", "channel": "ch", "source": "telegram", "text": "Narxi 100 $",
                      "media_url": "https://cdn4.telesco.pe/gone.mp4"}])
    cid = Monitor(store, an, an, video_fetcher=cr.fetch_video).review("tg-ch-5", "test", daily_limit=10)
    post = store.get_case(cid)["post"]
    assert post["media_kind"] is None and not post["has_video"]            # видео нет, текст всё равно разобран


def test_dashboard_funnel_and_ai_cost(app_env):
    """Воронка: собрано -> похоже на рекламу -> разобрано AI -> решение; стоимость разбора по сохранённым токенам."""
    from reklama.costs import cost_usd

    boss, worker, _, state = app_env
    boss.post("/posts", json=POSTS)
    full = state["analyzer"]
    full.llm = MagicMock(model="claude-opus-5-5")
    full.llm.analyze.return_value = LLMResult(
        violations=[LLMViolation("gambling", "stavka", "ставки", [46], 0.9)], is_ad=True, model="claude-opus-5-5",
        usage={"input": 2000, "output": 1000, "cache_read": 18000, "cache_write": 0})
    try:
        cid = worker.post("/feed/p1/open").json()["case_id"]
    finally:
        full.llm = None
    worker.post(f"/cases/{cid}/decision", json={"action": "confirm"})
    st = worker.get("/stats").json()
    f = st["funnel"]
    assert f["collected"] == 3 and f["ad_like"] == 2 and f["untouched"] == 1      # погода не похожа на рекламу
    assert f["reviewed"] == 1 and f["decided"] == 1 and f["confirmed"] == 1 and f["waiting"] == 0
    assert st["ai_cost"]["measured"] == 1 and st["ai_cost"]["avg_usd"] == round(cost_usd("claude-opus-5-5", {
        "input": 2000, "output": 1000, "cache_read": 18000}), 4)
    assert abs(cost_usd("claude-opus-5-5", {"input": 1_000_000}) - 4.0) < 1e-9 and cost_usd("unknown", {"input": 1}) is None
    assert sum(st["status_breakdown"].values()) == st["posts"] == 3 and st["status_breakdown"]["not_ad"] == 1  # погода
    assert st["demo"]["posts"] == 0
    ch = {r["channel"]: r for r in st["by_channel"]}
    assert ch["ch_a"]["ad_like"] == 1 and ch["ch_a"]["decided"] == 1 and ch["ch_b"]["waiting"] == 0


AD = ("Kvartira sotiladi! Chilonzor tumani, 3 xonali, 85 kv.m, yevroremont, mebel bilan. Narxi 65 000 $ dan. "
      "Ipoteka mumkin. Tel: +998 90 123 45 67, yozing @uy_sotuv_admin")


def test_dedup_fingerprint_handles_footers_scripts_and_short_texts():
    from reklama.dedup import fingerprint, similarity
    a = fingerprint(AD)
    b = fingerprint("🔥🔥 " + AD + "\n\n👉 Obuna bo'ling: @uyjoylar https://t.me/uyjoylar")
    assert similarity(a, b) >= 0.8                                            # подпись канала и эмодзи не мешают
    cyr = fingerprint("Квартира сотилади! Чилонзор тумани, 3 хонали, 85 кв.м, евроремонт, мебел билан. Нархи 65 000 $ дан. "
                      "Ипотека мумкин. Тел: +998 90 123 45 67, ёзинг. Тошкент шаҳри")
    assert similarity(a, cyr) >= 0.8                                         # узбекская кириллица -> латиница: та же реклама
    assert fingerprint("Реклама") == frozenset() and similarity(a, fingerprint("Ob-havo: Toshkentda +12, quyoshli. "
                                                                               "Ertaga yomg'ir kutilmoqda, shamol kuchayadi.")) == 0


def test_copies_marked_in_feed_and_post_view_without_ai(app_env):
    boss, worker, _, state = app_env
    boss.post("/posts", json=[
        {"id": "a1", "channel": "ch_a", "text": AD},
        {"id": "b1", "channel": "ch_b", "text": "🔥 " + AD + "\nObuna bo'ling @ch_b"},             # копия в другом канале
        {"id": "c1", "channel": "ch_c", "text": "Uy sotiladi, Yunusobod, 2 xona. Narxi 40 000 $. Yozing @uy_sotuv_admin"},
    ])
    assert state["store"].get_post("b1")["dup_of"] == "a1"
    cid = worker.post("/feed/a1/open").json()["case_id"]
    items = {i["post_id"]: i for i in worker.get("/feed?tab=found").json()["items"]}
    assert items["b1"]["dup_case"]["id"] == cid and items["b1"]["copies"] == 1
    assert items["c1"]["dup_case"] is None and items["c1"]["contact_case"]["id"] == cid   # другой текст, тот же контакт
    full = state["analyzer"]
    full.llm = MagicMock(model="claude-opus-5-5")
    try:
        v = worker.get("/posts/b1").json()                                    # просмотр без AI
        assert full.llm.analyze.call_count == 0
    finally:
        full.llm = None
    assert v["case"] is None and v["dup_case"]["id"] == cid and v["prelim"]["status"] in ("violation", "review")
    assert [x["post_id"] for x in v["copy_posts"]] == ["a1"] and v["copy_posts"][0]["case_id"] == cid
    assert worker.get("/posts/b1/media").status_code == 404 and worker.get("/posts/nope").status_code == 404
    assert any(x["post_id"] == "b1" for x in worker.get(f"/cases/{cid}").json()["same_text"])


def test_media_only_from_telegram_cdn_over_https(tmp_path):
    """Ссылки на медиа приходят из HTML канала: сервер не должен ходить по чужим адресам (SSRF)."""
    from reklama.crawler import media_url_allowed
    assert media_url_allowed("https://cdn4.telesco.pe/file/x.mp4")
    for bad in ("http://cdn4.telesco.pe/x.mp4", "https://169.254.169.254/latest", "https://localhost:8000/users",
                "https://telesco.pe.evil.com/x", "file:///etc/passwd", "", None):
        assert not media_url_allowed(bad), bad
    seen = []
    cr = Crawler(Store(tmp_path / "s.db"), Analyzer(ml_path=None, use_llm=False), media_dir=tmp_path / "m",
                 client=httpx.Client(transport=httpx.MockTransport(lambda r: seen.append(str(r.url)) or httpx.Response(200))))
    assert cr._download_video("https://10.0.0.1/admin") is None and cr._download_photo("http://evil.example/a.jpg", "x") is None
    assert seen == []                                                       # запрос даже не отправлен


def test_concurrent_open_runs_ai_once(tmp_path):
    """Два инспектора одновременно нажали «Проверить AI» на одном посте: один разбор, один кейс, без ошибки."""
    import threading
    import time as _t
    store = Store(tmp_path / "c.db")
    store.add_posts([{"id": "p1", "channel": "ch", "text": POSTS[0]["text"]}])
    an = Analyzer(ml_path=None, use_llm=False)
    calls = []
    real = an.analyze

    def slow(*a, **k):
        calls.append(1)
        _t.sleep(0.3)
        return real(*a, **k)
    an.analyze = slow
    mon = Monitor(store, an, an)
    out, errs = [], []

    def go():
        try:
            out.append(mon.review("p1", "x", daily_limit=10))
        except Exception as e:  # noqa: BLE001
            errs.append(e)
    ts = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert errs == [] and len(set(out)) == 1 and len(calls) == 1


def test_feed_status_filter_counts_and_pages(app_env):
    boss, worker, _, _ = app_env
    boss.post("/posts", json=POSTS)
    full = worker.get("/feed?tab=all&only_ads=false").json()
    sc = full["status_counts"]
    assert sum(sc.values()) == full["total"] == 3 and sc["violation"] >= 2 and sc["clean"] >= 1   # погода — clean
    v = worker.get("/feed?tab=all&only_ads=false&status=violation").json()
    assert v["total"] == sc["violation"] and all(i["prelim_status"] == "violation" for i in v["items"])
    assert v["status_counts"] == sc                                         # счётчики — без фильтра статуса
    p1 = worker.get("/feed?tab=all&only_ads=false&limit=2&offset=0").json()["items"]
    p2 = worker.get("/feed?tab=all&only_ads=false&limit=2&offset=2").json()["items"]
    assert len(p1) == 2 and len(p2) == 1 and not {i["post_id"] for i in p1} & {i["post_id"] for i in p2}
    assert worker.get("/feed?status=bogus").status_code == 422


def test_case_translation_cached_per_analysis(app_env):
    import json as _json
    from types import SimpleNamespace
    boss, worker, _, state = app_env
    boss.post("/posts", json=POSTS)
    full = state["analyzer"]
    full.llm = MagicMock(model="claude-opus-5-5")
    full.llm.analyze.return_value = LLMResult(violations=[LLMViolation("gambling", "stavka", "Реклама ставок запрещена", [46], 0.9)],
                                              summary="Реклама букмекера, ст. 46.", is_ad=True, model="claude-opus-5-5")
    full.llm.client.beta.messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(type="text", text=_json.dumps({"summary": "Bukmeker reklamasi, 46-modda.",
                                                                 "items": [{"key": "gambling", "text": "Stavkalar reklamasi taqiqlangan"}]}))],
        model="claude-haiku-5-5", usage=SimpleNamespace(input_tokens=100, output_tokens=40))
    try:
        cid = worker.post("/feed/p1/open").json()["case_id"]
        t1 = worker.get(f"/cases/{cid}/translation?lang=uz").json()
        t2 = worker.get(f"/cases/{cid}/translation?lang=uz").json()
    finally:
        full.llm = None
    assert t1["summary"] == "Bukmeker reklamasi, 46-modda." and t1["explanations"]["gambling"].startswith("Stavkalar")
    assert t1["cached"] is False and t2["cached"] is True
    assert full.llm is None and worker.get(f"/cases/{cid}/translation?lang=ru").status_code == 503   # без LLM и без кэша


def test_export_cases_and_blocking_csv(app_env):
    boss, worker, anon, state = app_env
    boss.post("/posts", json=POSTS)
    full = state["analyzer"]
    full.llm = MagicMock(model="claude-opus-5-5")
    full.llm.analyze.return_value = LLMResult(violations=[LLMViolation("gambling", "stavka", "ставки", [46], 0.9)],
                                              summary="Реклама букмекера", is_ad=True, model="claude-opus-5-5")
    try:
        cid = worker.post("/feed/p1/open").json()["case_id"]
    finally:
        full.llm = None
    worker.post(f"/cases/{cid}/decision", json={"action": "confirm", "note": "ставки", "categories": ["gambling"]})
    r = worker.get("/export/cases.csv?state=confirmed")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and "attachment" in r.headers["content-disposition"]
    body = r.content.decode("utf-8")
    assert body.startswith("﻿") and body.count("\n") == 2 and "подтверждён" in body and ";46;" in body and "100" in body
    b = worker.get("/export/blocking.csv").content.decode("utf-8")
    assert "ст. 46" in b and "bet_admin_uz" in b
    assert anon.get("/export/cases.csv").status_code == 401
