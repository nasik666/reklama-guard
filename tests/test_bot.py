"""Логика бота без Telegram: API подменён httpx.MockTransport, сообщения — простые объекты."""

import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from aiogram.types import Chat, MessageOriginChannel

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import apps.bot as bot  # noqa: E402

CATS = [{"id": "gambling", "name_ru": "Азартные игры и ставки", "name_uz": "Qimor va stavkalar"}]


def make_api(complaint_reply: dict, seen: list):
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/categories":
            return httpx.Response(200, json=CATS)
        if req.url.path == "/complaints":
            seen.append(json.loads(req.content))
            return httpx.Response(200, json=complaint_reply)
        if req.url.path == "/analyze":
            return httpx.Response(200, json={"status": "clean", "risk_score": 0, "lang": "ru", "layers_used": ["rules"],
                                             "violations": [], "summary": None, "errors": {}})
        return httpx.Response(404)
    return httpx.AsyncClient(base_url="http://api", transport=httpx.MockTransport(handler))


def msg(text="Mostbet bonus 200%", lang="ru", forward=None, uid=1):
    wait = SimpleNamespace(edit_text=AsyncMock())
    return SimpleNamespace(text=text, caption=None, photo=None, video=None, video_note=None, animation=None,
                           forward_origin=forward,
                           from_user=SimpleNamespace(id=uid, language_code=lang),
                           answer=AsyncMock(return_value=wait), _wait=wait)


@pytest.fixture(autouse=True)
def reset(monkeypatch):
    bot._categories.clear()
    bot.usage.clear()
    yield


def test_complaint_accepted_with_forwarded_channel(monkeypatch):
    seen = []
    monkeypatch.setattr(bot, "http", make_api({"case_id": 7, "merged": False, "categories": ["gambling"]}, seen))
    fwd = MessageOriginChannel(type="channel", date=datetime.now(), message_id=42,
                               chat=Chat(id=-100, type="channel", username="bet_channel_uz"))
    m = msg(forward=fwd)
    asyncio.run(bot.process(m, None, "complaint"))
    reply = m._wait.edit_text.call_args.args[0]
    assert "№7" in reply and "Азартные игры и ставки" in reply
    assert seen[0]["channel"] == "bet_channel_uz" and seen[0]["url"] == "https://t.me/bet_channel_uz/42"


def test_complaint_merged_and_no_signs_uzbek(monkeypatch):
    monkeypatch.setattr(bot, "http", make_api({"case_id": 3, "merged": True, "categories": None}, []))
    m = msg(lang="uz")
    asyncio.run(bot.process(m, None, "complaint"))
    assert "№3" in m._wait.edit_text.call_args.args[0] and "allaqachon" in m._wait.edit_text.call_args.args[0]
    monkeypatch.setattr(bot, "http", make_api({"case_id": 4, "merged": False, "status": "clean", "categories": []}, []))
    m = msg()
    asyncio.run(bot.process(m, None, "complaint"))
    assert m._wait.edit_text.call_args.args[0] == bot.T["ru"]["accepted_no_signs"].format(id=4)


def test_daily_limit(monkeypatch):
    monkeypatch.setattr(bot, "http", make_api({"case_id": None, "merged": False, "categories": []}, []))
    monkeypatch.setattr(bot, "DAILY_LIMIT", 2)
    for _ in range(2):
        asyncio.run(bot.process(msg(uid=9), None, "check"))
    m = msg(uid=9)
    asyncio.run(bot.process(m, None, "check"))
    assert "лимит" in m.answer.call_args.args[0]


def test_api_down_message(monkeypatch):
    def boom(req):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(bot, "http", httpx.AsyncClient(base_url="http://api", transport=httpx.MockTransport(boom)))
    m = msg()
    asyncio.run(bot.process(m, None, "complaint"))
    assert m._wait.edit_text.call_args.args[0] == bot.T["ru"]["api_down"]


def test_check_result_offers_escalation_and_escalate_files_complaint(monkeypatch):
    seen = []
    monkeypatch.setattr(bot, "http", make_api({"case_id": 9, "merged": False, "status": "violation",
                                               "categories": ["gambling"]}, seen))
    m = msg(uid=42)
    asyncio.run(bot.process(m, None, "check"))
    kwargs = m._wait.edit_text.call_args.kwargs
    assert "reply_markup" in kwargs and bot.T["ru"]["check_footer"] in m._wait.edit_text.call_args.args[0]
    cb = SimpleNamespace(from_user=SimpleNamespace(id=42, language_code="ru"), answer=AsyncMock(), message=None)
    asyncio.run(bot.escalate(cb, None))
    assert seen and seen[0]["text"] == m.text           # та же реклама ушла жалобой
    assert "№9" in m._wait.edit_text.call_args.args[0]
