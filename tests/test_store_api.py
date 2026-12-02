"""Хранилище, связи, двухступенчатый мониторинг и API (офлайн, LLM замокана)."""

import sqlite3
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reklama.entities import extract_entities  # noqa: E402
from reklama.llm import LLMResult, LLMViolation  # noqa: E402
from reklama.monitor import Monitor  # noqa: E402
from reklama.pipeline import Analyzer  # noqa: E402
from reklama.store import Store, priority  # noqa: E402

POSTS = [
    {"id": "p1", "channel": "ch_a", "text": "Mostbet: sport stavka qiling! Bonus 200%. Yozing @bet_admin_uz", "views": 5000},
    {"id": "p2", "channel": "ch_b", "text": "1xBet — ставки на футбол, бонус новичкам. Пиши @bet_admin_uz", "views": 800},
    {"id": "p3", "channel": "ch_a", "text": "Свежий хлеб каждое утро в нашей пекарне на Чиланзаре. Ждём вас!"},
    {"id": "p4", "channel": "ch_c", "text": "Bu choy qandli diabetdan butunlay xalos qiladi! +998 90 123 45 67"},
]


# ---------- связи ----------
def test_entities_phone_username_domain():
    ents = {(e.kind, e.value) for e in extract_entities(
        "Звоните +998 90 123-45-67, (93) 555 12 34; @Pul_Bot_uz; https://www.mostbet-uz.com/ref; mail a@gmail.com",
        own_channel="mychan")}
    assert ents == {("phone", "998901234567"), ("phone", "998935551234"), ("telegram", "pul_bot_uz"),
                    ("domain", "mostbet-uz.com")}


def test_entities_ignore_prices_and_own_channel():
    assert extract_entities("Цена 1 500 000 сум, 3 000 000 so'm. Канал @mychan", own_channel="mychan") == []


# ---------- хранилище ----------
@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.db")
    s.add_posts(POSTS)
    return s


def test_add_posts_dedup(store):
    assert store.add_posts(POSTS) == 0
    assert store.stats()["posts"] == 4


def test_priority_severity_order():
    # одинаковая уверенность: азартные игры (100 БРВ) выше лечебных обещаний (30 БРВ)
    assert priority(0.8, ["gambling"]) > priority(0.8, ["misleading_claims"]) > priority(0.8, ["medical_claims"])
    assert priority(0.8, ["medical_claims"], complaints=1) > priority(0.8, ["medical_claims"])


def test_offline_monitor_creates_cases_and_links(store):
    an = Analyzer(ml_path=None, use_llm=False)
    rep = Monitor(store, an, an).run(limit=10)
    assert rep.triaged == 4 and rep.cases == 3          # хлеб — без кейса
    q = store.list_cases()
    assert q["total"] == 3 and q["items"][0]["top_category"] == "gambling"
    links = store.top_links()
    assert any(l["value"] == "bet_admin_uz" and l["channels"] == 2 for l in links)
    assert store.pending_posts() == []                     # повторный прогон ничего не делает
    assert Monitor(store, an, an).run(limit=10).triaged == 0


def test_decision_audit_and_labels(store):
    an = Analyzer(ml_path=None, use_llm=False)
    Monitor(store, an, an).run(limit=10)
    cid = store.list_cases()["items"][0]["id"]
    case = store.decide(cid, "confirm", "inspector_1", "подтверждаю")
    assert case["state"] == "confirmed" and case["final_categories"]
    card = store.get_case(cid)
    assert [a["action"] for a in card["audit"]] == ["case_created", "decision_confirm"]
    assert card["entities"] and card["entities"][0]["related"]   # тот же @бот в другом канале
    assert store.export_labels()[0]["labels"] == case["final_categories"]
    with pytest.raises(ValueError):
        store.decide(cid, "confirm", "x", categories=["no_such_category"])


def test_audit_log_is_append_only(store):
    store.log("tester", "something")
    with sqlite3.connect(store.path) as c, pytest.raises(sqlite3.IntegrityError):
        c.execute("UPDATE audit_log SET actor='hacker'")
    with sqlite3.connect(store.path) as c, pytest.raises(sqlite3.IntegrityError):
        c.execute("DELETE FROM audit_log")


def _mock_llm(model, violations, is_ad=True):
    m = MagicMock()
    m.model = model
    m.analyze.return_value = LLMResult(violations=violations, summary="", is_ad=is_ad, model=model)
    return m


def test_two_stage_full_analysis_decides_case(store):
    triage = Analyzer(ml_path=None, use_llm=False)
    full = Analyzer(ml_path=None, use_llm=False)
    triage.llm = _mock_llm("claude-haiku-5-5", [LLMViolation("gambling", "sport stavka", "ставки", [46], 0.9)])
    full.llm = _mock_llm("claude-opus-5-5", [LLMViolation("gambling", "sport stavka", "ставки", [46], 0.9)])
    rep = Monitor(store, triage, full).run(limit=1)   # только p1
    assert rep.triaged == 1 and rep.full == 1 and rep.cases == 1
    card = store.get_case(store.list_cases()["items"][0]["id"])
    assert card["analysis_meta"]["stage"] == "full" and card["analysis_meta"]["llm_model"] == "claude-opus-5-5"
    assert card["analysis_meta"]["law_version"] != "none"


def test_not_an_ad_gets_no_case(store):
    triage = Analyzer(ml_path=None, use_llm=False)
    full = Analyzer(ml_path=None, use_llm=False)
    triage.llm = _mock_llm("claude-haiku-5-5", [], is_ad=False)
    full.llm = _mock_llm("claude-opus-5-5", [])
    rep = Monitor(store, triage, full).run(limit=10)
    assert rep.not_ads == 4 and rep.full == 0 and rep.cases == 0
    full.llm.analyze.assert_not_called()


def test_complaint_creates_case_and_merges_duplicates(store):
    an = Analyzer(ml_path=None, use_llm=False)
    mon = Monitor(store, an, an)
    r1 = mon.complaint("Казино Вулкан: бонус 200% на первый депозит!", url="https://t.me/x/1")
    assert r1["case_id"] and not r1["merged"]
    r2 = mon.complaint("казино вулкан:   бонус 200% на первый депозит!")
    assert r2["merged"] and r2["case_id"] == r1["case_id"]
    case = store.get_case(r1["case_id"])["case"]
    assert case["complaints"] == 2 and case["origin"] == "complaint"


def test_full_limit_backlog_is_not_lost(store):
    triage = Analyzer(ml_path=None, use_llm=False)
    full = Analyzer(ml_path=None, use_llm=False)
    v = [LLMViolation("gambling", "stavka", "ставки", [46], 0.9)]
    triage.llm, full.llm = _mock_llm("claude-haiku-5-5", v), _mock_llm("claude-opus-5-5", v)
    mon = Monitor(store, triage, full)
    r1 = mon.run(limit=10, full_limit=1)
    assert r1.triaged == 4 and r1.full == 1
    r2 = mon.run(limit=10, full_limit=10)          # новых постов нет, но отложенные разбираются
    assert r2.triaged == 0 and r2.full == 3
    assert store.pending_full() == []


def test_llm_low_confidence_caps_at_review():
    an = Analyzer(ml_path=None, use_llm=False)
    an.llm = _mock_llm("claude-opus-5-5", [LLMViolation("misleading_claims", "Лучший подарок", "сомнительно", [5], 0.4)])
    res = an.analyze("Лучший подарок на Новый год — сертификат в наш спа-салон!")
    assert res.status == "review"


# ---------- ст. 2: сфера действия закона ----------
def test_law_context_includes_article_2():
    from reklama.law import format_articles
    from reklama.taxonomy import LLM_CONTEXT_ARTICLES
    assert 2 in LLM_CONTEXT_ARTICLES
    ctx = format_articles(LLM_CONTEXT_ARTICLES)
    assert "объявления физических или юридических лиц, не связанных с осуществлением предпринимательской" in ctx
    assert "на страницах в социальных сетях" in ctx


def _own_page(violations, text):
    an = Analyzer(ml_path=None, use_llm=False)
    an.llm = MagicMock()
    an.llm.analyze.return_value = LLMResult(violations=violations, is_ad=True, own_seller_page=True, model="opus")
    return an, an.analyze(text, source="telegram", channel="moda_shop_uz")


def test_own_seller_page_promotion_is_not_a_violation_and_channel_reaches_llm():
    an, res = _own_page([LLMViolation("misleading_claims", "eng arzon", "превосходная степень", [16], 0.9)],
                        "Eng arzon narxlar faqat bizda! Faqat bugun -70% chegirma!")
    assert res.own_seller_page is True and res.status == "clean"
    assert all(v.category != "misleading_claims" for v in res.violations)
    assert an.llm.analyze.call_args.kwargs["channel"] == "moda_shop_uz"


def test_own_seller_page_foreign_currency_still_violation_risky_topics_review():
    _, res = _own_page([LLMViolation("foreign_currency_price", "45 000 $", "цена в валюте", [16], 0.9)],
                       "Kvartiralar 45 000 $ dan, Chilonzor")
    assert res.status == "violation"
    _, res = _own_page([LLMViolation("medical_claims", "batamom xalos", "излечение", [45], 0.9)],
                       "Bu malham bo'g'im og'rig'idan batamom xalos qiladi")
    assert res.status == "review"


def test_private_classified_not_ad_gets_no_case(store):
    triage = Analyzer(ml_path=None, use_llm=False)
    full = Analyzer(ml_path=None, use_llm=False)
    triage.llm = _mock_llm("claude-haiku-5-5", [], is_ad=False)   # ст. 2 п. 5 — частное объявление
    full.llm = _mock_llm("claude-opus-5-5", [])
    store.add_posts([{"id": "olx1", "channel": None, "text": "Продаю свой Cobalt 2019, 9 500 $, торг. Звоните."}])
    Monitor(store, triage, full).run(limit=10)
    assert all(c["post_id"] != "olx1" for c in store.list_cases(state=None)["items"])


def test_complaint_without_signs_still_reaches_inspector(store):
    an = Analyzer(ml_path=None, use_llm=False)
    r = Monitor(store, an, an).complaint("Свежий хлеб каждое утро, ждём вас!")
    case = store.get_case(r["case_id"])["case"]
    assert case["ai_status"] == "review" and case["origin"] == "complaint" and case["complaints"] == 1


def test_delete_case_removes_post_media_and_logs(store, tmp_path):
    an = Analyzer(ml_path=None, use_llm=False)
    r = Monitor(store, an, an).complaint("Казино Вулкан, бонус 200%")
    cid, pid = r["case_id"], r["post_id"]
    media = tmp_path / "x.jpg"
    media.write_bytes(b"\xff\xd8test")
    with sqlite3.connect(store.path) as c:
        c.execute("UPDATE posts SET photo_path=? WHERE id=?", (str(media), pid))
    store.delete_case(cid, "inspector_1", "inappropriate")
    assert store.get_case(cid) is None and store.get_post(pid) is None and not media.exists()
    with sqlite3.connect(store.path) as c:
        actions = [a for (a,) in c.execute("SELECT action FROM audit_log WHERE case_id=?", (cid,))]
    assert actions[-1] == "case_deleted"
    with pytest.raises(KeyError):
        store.delete_case(cid, "x", "other")


def test_sensitive_flag_passes_through():
    an = Analyzer(ml_path=None, use_llm=False)
    an.llm = MagicMock()
    an.llm.analyze.return_value = LLMResult(violations=[], is_ad=False, sensitive=True, model="m")
    assert an.analyze("скриншот").sensitive_content is True


def test_own_channel_site_is_not_advertiser_contact():
    ents = {(e.kind, e.value) for e in extract_entities("Подробнее: UyJoylar.uz и jk-turkiston.uz", own_channel="uyjoylar")}
    assert ents == {("domain", "jk-turkiston.uz")}


def test_links_found_before_any_case_is_opened(tmp_path):
    s = Store(tmp_path / "l.db")
    s.add_posts([{"id": "a", "channel": "ch1", "text": "Kvartira 500 mln so'm, tel +998 90 111 22 33", "ad_score": 3},
                 {"id": "b", "channel": "ch2", "text": "Uy sotiladi, narxi 700 mln, +998 90 111 22 33", "ad_score": 3},
                 {"id": "c", "channel": "ch3", "text": "Новости: +998 90 111 22 33", "ad_score": 0}])
    links = s.top_links()
    assert links[0]["value"] == "998901112233" and links[0]["channels"] == 2 and links[0]["cases"] == 0
