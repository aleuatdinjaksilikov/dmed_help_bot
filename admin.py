"""Admin panel inside the bot: /admin → statistics and broadcast. Only for ADMIN_IDS."""
import asyncio
import logging
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from db import DB, TZ

log = logging.getLogger(__name__)
SEND_DELAY = 0.05  # ~20 messages/sec, below Telegram's 30/sec limit


class Broadcast(StatesGroup):
    waiting_message = State()
    confirm = State()


def kb(*rows: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows
    ])


MENU = kb([("📊 Статистика", "adm:stats")], [("📢 Рассылка", "adm:bc")])


def stats_text(s: dict) -> str:
    avg = f"{int(s['avg_pct'])}%" if s["avg_pct"] is not None else "—"
    now = datetime.now(TZ).strftime("%d.%m.%Y %H:%M")
    return (
        f"📊 <b>Статистика</b> <i>({now})</i>\n\n"
        f"👥 Пользователи: <b>{s['users']}</b>\n"
        f"   • новых сегодня: {s['users_today']}\n"
        f"   • новых за 7 дней: {s['users_week']}\n"
        f"   • активных за 7 дней: {s['active_week']}\n"
        f"   • заблокировали бота: {s['blocked']}\n\n"
        f"📝 Тестов завершено: <b>{s['tests']}</b>\n"
        f"   • сегодня: {s['tests_today']}\n"
        f"   • за 7 дней: {s['tests_week']}\n"
        f"🎯 Средний результат: <b>{avg}</b>"
    )


def create_router(db: DB, admin_ids: set[int]) -> Router:
    router = Router(name="admin")
    router.message.filter(F.from_user.id.in_(admin_ids))
    router.callback_query.filter(F.from_user.id.in_(admin_ids))
    tasks: set[asyncio.Task] = set()

    @router.message(Command("admin"))
    async def admin_menu(message: Message, state: FSMContext) -> None:
        await state.clear()
        await message.answer("🛠 <b>Админ-панель</b>", reply_markup=MENU)

    @router.callback_query(F.data == "adm:menu")
    async def back(call: CallbackQuery, state: FSMContext) -> None:
        await state.clear()
        await call.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=MENU)
        await call.answer()

    @router.callback_query(F.data == "adm:stats")
    async def stats(call: CallbackQuery) -> None:
        try:
            await call.message.edit_text(
                stats_text(db.stats()),
                reply_markup=kb([("🔄 Обновить", "adm:stats")], [("⬅️ Назад", "adm:menu")]),
            )
        except TelegramBadRequest:  # "message is not modified" when nothing changed
            pass
        await call.answer()

    # ---- broadcast ----
    @router.callback_query(F.data == "adm:bc")
    async def bc_start(call: CallbackQuery, state: FSMContext) -> None:
        await state.set_state(Broadcast.waiting_message)
        await call.message.edit_text(
            f"📢 Отправьте сообщение для рассылки (текст, фото, видео, файл).\n"
            f"Получателей: <b>{len(db.active_user_ids())}</b>",
            reply_markup=kb([("✖️ Отмена", "adm:menu")]),
        )
        await call.answer()

    @router.message(Broadcast.waiting_message)
    async def bc_preview(message: Message, state: FSMContext) -> None:
        await state.update_data(chat_id=message.chat.id, message_id=message.message_id)
        await state.set_state(Broadcast.confirm)
        await message.answer("👆 Так увидят пользователи. Отправить всем?",
                             reply_markup=kb([("✅ Отправить", "adm:bc_go"), ("✖️ Отмена", "adm:menu")]))

    @router.callback_query(Broadcast.confirm, F.data == "adm:bc_go")
    async def bc_go(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
        data = await state.get_data()
        await state.clear()
        ids = db.active_user_ids()
        await call.message.edit_text(f"⏳ Рассылка запущена: {len(ids)} получателей…")
        await call.answer()
        task = asyncio.create_task(
            run_broadcast(bot, db, ids, data["chat_id"], data["message_id"], call.from_user.id))
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    return router


async def run_broadcast(bot: Bot, db: DB, ids: list[int], from_chat: int, msg_id: int, report_to: int) -> None:
    ok = failed = blocked = 0
    for uid in ids:
        for _ in range(2):  # one retry after flood-wait
            try:
                await bot.copy_message(uid, from_chat, msg_id)
                ok += 1
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
                continue
            except (TelegramForbiddenError, TelegramBadRequest):
                db.set_blocked(uid)
                blocked += 1
            except Exception:  # network etc.: count and move on
                log.exception("broadcast to %s failed", uid)
                failed += 1
            break
        await asyncio.sleep(SEND_DELAY)
    await bot.send_message(
        report_to,
        f"✅ Рассылка завершена\n\nДоставлено: <b>{ok}</b>\n"
        f"Заблокировали бота / недоступны: {blocked}\nОшибки: {failed}",
    )
