"""Telegram-бот Reklama Guard: жалоба гражданина или самопроверка рекламы.

    TELEGRAM_BOT_TOKEN=...  REKLAMA_API_URL=http://localhost:8000  python apps/bot.py
    python apps/bot.py --check     # проверить связь: бот -> API и бот -> Telegram, без запуска
В самом боте: /status — отвечает, видит ли бот сервер проверки.

Режимы:
  /complaint — жалоба: текст, фото или пересланный пост уходит в /complaints, кейс появляется у инспектора.
               Из пересланного поста берутся канал и ссылка на оригинал.
  /check     — самопроверка: разбор приходит в ответ, ничего не сохраняется.

BOT_DAILY_LIMIT — запросов в день на пользователя (по умолчанию 10): каждая жалоба — это разбор LLM.
TELEGRAM_PROXY  — прокси для Bot API (http://..., для socks нужен пакет aiohttp-socks), если Telegram в сети заблокирован.
Состояние (режим, лимиты) хранится в памяти процесса и сбрасывается при перезапуске.
"""

from __future__ import annotations

import asyncio
import html
import logging
import os
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, MessageOriginChannel

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from apps.format import telegram_html  # noqa: E402

log = logging.getLogger("reklama.bot")
API = os.getenv("REKLAMA_API_URL", "http://localhost:8000")
DAILY_LIMIT = int(os.getenv("BOT_DAILY_LIMIT", "10"))

dp = Dispatcher()
http = httpx.AsyncClient(base_url=API, timeout=180)
modes: dict[int, str] = {}                 # user_id -> complaint | check
pending: dict[int, Message] = {}           # сообщение, присланное до выбора режима
usage: dict[tuple[int, date], int] = defaultdict(int)
_categories: dict[str, dict] = {}

T = {
    "ru": {
        "start": "Здравствуйте! Я помогаю бороться с недобросовестной рекламой по Закону «О рекламе» (ЗРУ-776).\n\n"
                 "Перешлите мне рекламный пост, текст или фото рекламы и выберите, что сделать:",
        "btn_complaint": "📣 Пожаловаться на рекламу",
        "btn_check": "🔍 Проверить свою рекламу",
        "ask_mode": "Что сделать с этим сообщением?",
        "mode_complaint": "Режим жалобы. Перешлите пост из канала, отправьте текст или фото рекламы.",
        "mode_check": "Режим самопроверки. Отправьте текст или макет — результат не сохраняется и инспекторам не передаётся.",
        "wait": "⏳ Анализирую, обычно до 30 секунд…",
        "accepted": "✅ Жалоба принята, кейс №{id} передан инспектору Комитета.\nНайденные признаки: {cats}.\n\n"
                    "Решение о нарушении принимает инспектор.",
        "merged": "✅ На эту рекламу уже есть кейс №{id}. Ваша жалоба добавлена к нему и подняла его в очереди инспектора.",
        "no_signs": "Система не нашла в этом материале признаков нарушения закона о рекламе, поэтому жалоба не передана "
                    "инспектору. Если вы уверены в нарушении, опишите его словами в одном сообщении вместе с рекламой.",
        "limit": "Сегодня лимит запросов исчерпан ({n}). Попробуйте завтра.",
        "api_down": "⚠️ Сервис проверки временно недоступен. Попробуйте позже.",
        "api_error": "⚠️ Не удалось обработать запрос (код {code}).",
        "empty": "Пришлите текст, фото или пересланный пост с рекламой.",
    },
    "uz": {
        "start": "Assalomu alaykum! Men «Reklama to'g'risida»gi qonun (O'RQ-776) asosida insofsiz reklamaga qarshi "
                 "kurashishga yordam beraman.\n\nMenga reklama postini, matnini yoki rasmini yuboring va nima qilishni tanlang:",
        "btn_complaint": "📣 Reklama ustidan shikoyat",
        "btn_check": "🔍 O'z reklamamni tekshirish",
        "ask_mode": "Bu xabar bilan nima qilay?",
        "mode_complaint": "Shikoyat rejimi. Kanaldan postni yo'naltiring, reklama matni yoki rasmini yuboring.",
        "mode_check": "O'zini tekshirish rejimi. Matn yoki maketni yuboring — natija saqlanmaydi va inspektorlarga berilmaydi.",
        "wait": "⏳ Tahlil qilinmoqda, odatda 30 soniyagacha…",
        "accepted": "✅ Shikoyat qabul qilindi, №{id} ish Qo'mita inspektoriga yuborildi.\nAniqlangan belgilar: {cats}.\n\n"
                    "Qoidabuzarlik haqida qarorni inspektor qabul qiladi.",
        "merged": "✅ Bu reklama bo'yicha №{id} ish allaqachon mavjud. Shikoyatingiz unga qo'shildi va uni inspektor "
                  "navbatida yuqoriga ko'tardi.",
        "no_signs": "Tizim bu materialda reklama to'g'risidagi qonun buzilishi belgilarini topmadi, shuning uchun shikoyat "
                    "inspektorga yuborilmadi. Agar qoidabuzarlikka ishonchingiz komil bo'lsa, uni reklama bilan birga "
                    "bitta xabarda so'z bilan tasvirlab bering.",
        "limit": "Bugungi so'rovlar limiti tugadi ({n}). Ertaga urinib ko'ring.",
        "api_down": "⚠️ Tekshirish xizmati vaqtincha ishlamayapti. Keyinroq urinib ko'ring.",
        "api_error": "⚠️ So'rovni bajarib bo'lmadi (kod {code}).",
        "empty": "Reklama matni, rasmi yoki yo'naltirilgan postni yuboring.",
    },
}


def lang_of(user) -> str:
    return "ru" if (getattr(user, "language_code", "") or "").startswith("ru") else "uz"


def mode_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=T[lang]["btn_complaint"], callback_data="mode:complaint")],
        [InlineKeyboardButton(text=T[lang]["btn_check"], callback_data="mode:check")],
    ])


async def category_names(ids: list[str], lang: str) -> str:
    if not _categories:
        try:
            r = await http.get("/categories")
            _categories.update({c["id"]: c for c in r.json()})
        except httpx.HTTPError:
            pass
    key = "name_ru" if lang == "ru" else "name_uz"
    names = [_categories.get(i, {}).get(key, i) for i in ids if i != "language_requirement"]
    return html.escape(", ".join(names) or "—")


def forwarded_from(m: Message) -> tuple[str | None, str | None]:
    """(канал, ссылка на оригинал), если пост переслан из публичного канала."""
    fo = m.forward_origin
    if isinstance(fo, MessageOriginChannel) and fo.chat.username:
        return fo.chat.username, f"https://t.me/{fo.chat.username}/{fo.message_id}"
    return None, None


async def _photo_bytes(m: Message, bot: Bot) -> bytes:
    file = await bot.get_file(m.photo[-1].file_id)
    buf = await bot.download_file(file.file_path)
    return buf.read()


async def do_complaint(m: Message, bot: Bot, lang: str) -> str:
    text = m.text or m.caption or ""
    channel, url = forwarded_from(m)
    data = {"text": text, "url": url, "channel": channel, "source": "telegram_bot"}
    if m.photo:
        r = await http.post("/complaints/image", files={"file": ("ad.jpg", await _photo_bytes(m, bot), "image/jpeg")},
                            data={k: v for k, v in data.items() if v})
    else:
        r = await http.post("/complaints", json=data)
    if not r.is_success:
        return T[lang]["api_error"].format(code=r.status_code)
    d = r.json()
    if d.get("merged"):
        return T[lang]["merged"].format(id=d["case_id"])
    if d.get("case_id"):
        return T[lang]["accepted"].format(id=d["case_id"], cats=await category_names(d.get("categories") or [], lang))
    return T[lang]["no_signs"]


async def do_check(m: Message, bot: Bot, lang: str) -> str:
    if m.photo:
        r = await http.post("/analyze/image", files={"file": ("ad.jpg", await _photo_bytes(m, bot), "image/jpeg")},
                            data={"text": m.caption or "", "source": "telegram_bot"})
    else:
        r = await http.post("/analyze", json={"text": m.text, "source": "telegram_bot"})
    return telegram_html(r.json()) if r.is_success else T[lang]["api_error"].format(code=r.status_code)


async def process(m: Message, bot: Bot, mode: str) -> None:
    lang = lang_of(m.from_user)
    if not (m.text or m.caption or m.photo):
        await m.answer(T[lang]["empty"])
        return
    key = (m.from_user.id, date.today())
    if usage[key] >= DAILY_LIMIT:
        await m.answer(T[lang]["limit"].format(n=DAILY_LIMIT))
        return
    usage[key] += 1
    wait = await m.answer(T[lang]["wait"])
    try:
        reply = await (do_complaint(m, bot, lang) if mode == "complaint" else do_check(m, bot, lang))
    except httpx.HTTPError as e:
        log.warning("API error: %s", e)
        reply = T[lang]["api_down"]
    await wait.edit_text(reply)


@dp.message(CommandStart())
async def start(m: Message):
    await m.answer(T[lang_of(m.from_user)]["start"], reply_markup=mode_kb(lang_of(m.from_user)))


@dp.message(Command("status"))
async def cmd_status(m: Message):
    try:
        h = (await http.get("/health", timeout=10)).json()
        await m.answer(f"✅ API {html.escape(API)}: ok · LLM: {h.get('llm_model') or 'выкл'} · "
                       f"отбор: {h.get('triage_model') or 'выкл'} · ML: {'да' if h.get('ml') else 'нет'}")
    except httpx.HTTPError as e:
        await m.answer(f"❌ API {html.escape(API)} недоступен: {html.escape(type(e).__name__)}")


@dp.message(Command("complaint"))
async def cmd_complaint(m: Message):
    modes[m.from_user.id] = "complaint"
    await m.answer(T[lang_of(m.from_user)]["mode_complaint"])


@dp.message(Command("check"))
async def cmd_check(m: Message):
    modes[m.from_user.id] = "check"
    await m.answer(T[lang_of(m.from_user)]["mode_check"])


@dp.callback_query(F.data.startswith("mode:"))
async def choose_mode(cb: CallbackQuery, bot: Bot):
    mode = cb.data.split(":", 1)[1]
    modes[cb.from_user.id] = mode
    lang = lang_of(cb.from_user)
    await cb.answer()
    msg = pending.pop(cb.from_user.id, None)
    if msg is not None:
        await process(msg, bot, mode)
    elif cb.message:
        await cb.message.answer(T[lang]["mode_complaint" if mode == "complaint" else "mode_check"])


@dp.message(F.photo | F.text | F.caption)
async def on_content(m: Message, bot: Bot):
    mode = modes.get(m.from_user.id)
    if mode is None:  # режим ещё не выбран: придержать сообщение и спросить
        pending[m.from_user.id] = m
        await m.answer(T[lang_of(m.from_user)]["ask_mode"], reply_markup=mode_kb(lang_of(m.from_user)))
        return
    await process(m, bot, mode)


def make_bot() -> Bot:
    proxy = os.getenv("TELEGRAM_PROXY") or None
    return Bot(os.environ["TELEGRAM_BOT_TOKEN"], session=AiohttpSession(proxy=proxy) if proxy else None,
               default=DefaultBotProperties(parse_mode=ParseMode.HTML))


async def check() -> int:
    """Диагностика связи без запуска бота. Возвращает код выхода: 0 — всё в порядке."""
    ok = True
    try:
        h = (await http.get("/health", timeout=10)).json()
        print(f"[OK]   API {API}: llm={h.get('llm_model')} triage={h.get('triage_model')} ml={h.get('ml')}")
    except httpx.HTTPError as e:
        ok = False
        print(f"[FAIL] API {API}: {type(e).__name__} — запущен ли uvicorn apps.api:app --port 8000?")
    if not os.getenv("TELEGRAM_BOT_TOKEN"):
        print("[FAIL] TELEGRAM_BOT_TOKEN не задан (.env)")
        return 1
    bot = make_bot()
    try:
        me = await asyncio.wait_for(bot.get_me(), timeout=15)
        cmds = await bot.get_my_commands()
        print(f"[OK]   Telegram: @{me.username}, команды: {', '.join('/' + c.command for c in cmds) or '—'}"
              f"{' (через TELEGRAM_PROXY)' if os.getenv('TELEGRAM_PROXY') else ''}")
    except Exception as e:
        ok = False
        print(f"[FAIL] Telegram Bot API недоступен: {type(e).__name__}. Если сеть блокирует api.telegram.org — "
              f"включите VPN, смените сеть или задайте TELEGRAM_PROXY")
    finally:
        await bot.session.close()
    return 0 if ok else 1


async def main():
    logging.basicConfig(level=logging.INFO)
    bot = make_bot()
    while True:  # сеть может блокировать Telegram с перебоями: ждём связь, а не падаем
        try:
            me = await asyncio.wait_for(bot.get_me(), timeout=20)
            break
        except Exception as e:
            log.warning("Telegram Bot API недоступен (%s), повтор через 10 с", type(e).__name__)
            await asyncio.sleep(10)
    log.info("bot @%s started, API %s", me.username, API)
    await dp.start_polling(bot)


if __name__ == "__main__":
    sys.exit(asyncio.run(check())) if "--check" in sys.argv else asyncio.run(main())
