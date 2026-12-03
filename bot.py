"""DMED test bot: picks a question count, opens the Mini App test, then sends the wrong answers."""
import asyncio
import json
import logging
import os
from html import escape
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    WebAppInfo,
)
from dotenv import load_dotenv

from admin import create_router
from db import DB

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

BOT_TOKEN = os.environ["BOT_TOKEN"]
WEBAPP_URL = os.environ["WEBAPP_URL"].rstrip("/")  # e.g. https://user.github.io/dmed_help_bot/webapp
QUESTIONS = json.loads((ROOT / "webapp" / "questions.json").read_text(encoding="utf-8"))
TOTAL = len(QUESTIONS)
ADMIN_IDS = {int(x) for x in os.environ.get("ADMIN_IDS", "").replace(" ", "").split(",") if x}
db = DB(ROOT / "bot.db")
COUNTS = [c for c in (10, 20, 30, 50) if c < TOTAL] + [TOTAL]
MSG_LIMIT = 4000  # Telegram hard limit is 4096

dp = Dispatcher()


@dp.update.outer_middleware()
async def track_users(handler, event, data):
    """Remember everyone who writes to the bot (for statistics and broadcasts)."""
    user = data.get("event_from_user")
    if user and not user.is_bot:
        try:
            db.touch_user(user.id, user.username, user.full_name)
        except Exception:
            logging.exception("touch_user failed")
    return await handler(event, data)


def count_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=f"Hammasi ({c})" if c == TOTAL else f"{c} ta",
            callback_data=f"cnt:{c}",
        )
        for c in COUNTS
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def start_keyboard(n: int) -> ReplyKeyboardMarkup:
    # A reply-keyboard web_app button is required for Telegram.WebApp.sendData() to work.
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=f"▶️ Testni boshlash ({n} ta savol)",
                                  web_app=WebAppInfo(url=f"{WEBAPP_URL}/index.html?n={n}"))]],
        resize_keyboard=True,
    )


async def ask_count(message: Message) -> None:
    await message.answer("Savollar sonini tanlang:", reply_markup=count_keyboard())


@dp.message(CommandStart())
@dp.message(Command("test"))
async def on_start(message: Message) -> None:
    await message.answer(
        "<b>Kompyuter savodxonligi va DMED — test</b>\n\n"
        f"Jami {TOTAL} ta savol. Har safar savollar va javob variantlari aralashtiriladi. "
        "Test tugagach, natija va xato javoblar ro'yxati shu chatga yuboriladi.",
        reply_markup=ReplyKeyboardRemove(),
    )
    await ask_count(message)


@dp.callback_query(F.data.startswith("cnt:"))
async def on_count(call: CallbackQuery) -> None:
    n = int(call.data.split(":", 1)[1])
    if n not in COUNTS:
        await call.answer()
        return
    await call.message.edit_text(f"Tanlandi: <b>{n} ta savol</b>")
    await call.message.answer(
        "Testni boshlash uchun pastdagi tugmani bosing 👇",
        reply_markup=start_keyboard(n),
    )
    await call.answer()


def chunks(parts: list[str], limit: int = MSG_LIMIT):
    buf = ""
    for p in parts:
        if buf and len(buf) + len(p) + 2 > limit:
            yield buf
            buf = ""
        buf = f"{buf}\n\n{p}" if buf else p
    if buf:
        yield buf


@dp.message(F.web_app_data)
async def on_result(message: Message) -> None:
    try:
        data = json.loads(message.web_app_data.data)
        n, correct, answered = int(data["n"]), int(data["c"]), int(data["a"])
        wrong = [(int(q), int(a)) for q, a in data["w"]]
        if not (0 < n <= TOTAL) or not all(0 <= q < TOTAL and 1 <= a <= 3 for q, a in wrong):
            raise ValueError("out of range")
    except (ValueError, KeyError, TypeError):
        await message.answer("Natijani o'qib bo'lmadi. Testni qaytadan boshlang: /start")
        return

    db.add_result(message.from_user.id, n, correct, answered)
    pct = round(correct / n * 100)
    await message.answer(
        f"🏁 <b>Natija: {correct} / {n}</b> ({pct}%)\n"
        f"Javob berilgan: {answered} ta • Xato: {len(wrong)} ta",
        reply_markup=ReplyKeyboardRemove(),
    )

    if wrong:
        parts = ["<b>❌ Xato javoblar:</b>"]
        for i, (q, a) in enumerate(wrong, 1):
            item = QUESTIONS[q]
            parts.append(
                f"<b>{i}. {escape(item['q'])}</b>\n"
                f"✗ Sizning javobingiz: {escape(item['a'][a])}\n"
                f"✓ To'g'ri javob: {escape(item['a'][0])}"
            )
        for text in chunks(parts):
            await message.answer(text)
    else:
        await message.answer("🎉 Xato javob yo'q! Barakalla!")

    await ask_count(message)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    if ADMIN_IDS:
        dp.include_router(create_router(db, ADMIN_IDS))
        logging.info("Admin panel enabled for %s", sorted(ADMIN_IDS))
    else:
        logging.warning("ADMIN_IDS is empty - /admin is disabled")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
