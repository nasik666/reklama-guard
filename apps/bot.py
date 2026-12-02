"""Telegram-бот: перешлите рекламный пост (текст или фото с подписью) — получите разбор.

    export TELEGRAM_BOT_TOKEN=...  REKLAMA_API_URL=http://localhost:8000
    python apps/bot.py
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.types import Message

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from apps.format import telegram_html  # noqa: E402

API = os.getenv("REKLAMA_API_URL", "http://localhost:8000")
dp = Dispatcher()
http = httpx.AsyncClient(base_url=API, timeout=120)


@dp.message(CommandStart())
async def start(m: Message):
    await m.answer(
        "Salom! Men reklamani «Reklama to'g'risida»gi qonunga (O'RQ-776) muvofiqligini tekshiraman.\n"
        "Привет! Перешлите мне рекламный пост, текст или скриншот — я найду признаки недобросовестной рекламы "
        "и укажу статьи Закона «О рекламе» (ЗРУ-776)."
    )


@dp.message(F.photo)
async def on_photo(m: Message, bot: Bot):
    wait = await m.answer("⏳ Tahlil qilinmoqda / анализирую...")
    file = await bot.get_file(m.photo[-1].file_id)
    buf = await bot.download_file(file.file_path)
    r = await http.post("/analyze/image", files={"file": ("ad.jpg", buf.read(), "image/jpeg")},
                        data={"text": m.caption or "", "source": "telegram"})
    await wait.edit_text(telegram_html(r.json()) if r.is_success else f"Ошибка API: {r.status_code}")


@dp.message(F.text)
async def on_text(m: Message):
    wait = await m.answer("⏳ Tahlil qilinmoqda / анализирую...")
    r = await http.post("/analyze", json={"text": m.text, "source": "telegram"})
    await wait.edit_text(telegram_html(r.json()) if r.is_success else f"Ошибка API: {r.status_code}")


async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(os.environ["TELEGRAM_BOT_TOKEN"], default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
