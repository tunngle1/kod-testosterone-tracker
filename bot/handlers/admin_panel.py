"""Админ-панель с кнопками."""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards import admin_menu, admin_panel_inline, main_menu
from bot.states import AdminStates
from bot.utils.admin import is_admin
from services.admin_tools import build_users_report
from services.export import build_export_workbook

router = Router()

ROOT = Path(__file__).resolve().parent.parent.parent

ADMIN_PANEL_TEXT = (
    "<b>⚙️ Админ-панель</b>\n\n"
    "Быстрые действия:\n"
    "• <b>Импорт</b> — загрузка CSV/XLSX анкет GetCourse\n"
    "• <b>Экспорт</b> — Excel для тренера\n"
    "• <b>Участники</b> — список и прогресс\n"
    "• <b>Превью</b> — все шаблоны сообщений бота\n"
    "• <b>Админы</b> — добавить/удалить админов (только главный)\n\n"
    "Команды: /admin /import /export"
)


def _admin_id(message_or_callback) -> int | None:
    user = message_or_callback.from_user
    return user.id if user else None


async def _open_panel(message: Message, state: FSMContext) -> None:
    tg_id = _admin_id(message)
    await state.set_state(AdminStates.in_panel)
    await message.answer(ADMIN_PANEL_TEXT, reply_markup=admin_menu(tg_id))
    await message.answer("Или выбери действие:", reply_markup=admin_panel_inline())


async def _do_export(message: Message, session: AsyncSession) -> None:
    progress = await message.answer("Формирую Excel…")
    try:
        data = await build_export_workbook(session)
        filename = f"tracker_export_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
        await progress.delete()
        await message.answer_document(
            BufferedInputFile(data, filename=filename),
            caption="Экспорт: лист «Сводка» + «Участники» с группировкой (+) по каждому.",
        )
    except Exception:
        await progress.edit_text("Не удалось сформировать экспорт.")


async def _do_preview(message: Message, chat_id: int) -> None:
    progress = await message.answer("Отправляю превью всех сообщений… Это займёт 1–2 минуты.")
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        str(ROOT / "scripts" / "preview_all_messages.py"),
        "--chat-id",
        str(chat_id),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode == 0:
        await progress.edit_text("✅ Превью отправлено.")
    else:
        err = stderr.decode("utf-8", errors="replace")[-500:]
        await progress.edit_text(f"Ошибка превью.\n<code>{err}</code>")


@router.message(Command("admin"))
@router.message(F.text == "⚙️ Админ-панель")
async def cmd_admin_panel(message: Message, state: FSMContext) -> None:
    if not is_admin(_admin_id(message)):
        return
    await state.clear()
    await _open_panel(message, state)


async def _exit_panel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Обычное меню трекера.", reply_markup=main_menu(show_admin=True))


@router.message(AdminStates.in_panel, F.text == "◀️ Назад")
@router.message(F.text == "🔙 К трекеру")
async def admin_back_to_tracker(message: Message, state: FSMContext) -> None:
    if not is_admin(_admin_id(message)):
        return
    await _exit_panel(message, state)


@router.callback_query(F.data == "admin_back")
async def admin_back_inline(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(_admin_id(callback)):
        await callback.answer()
        return
    await _exit_panel(callback.message, state)
    await callback.answer()


@router.message(AdminStates.in_panel, F.text == "📥 Импорт анкет")
@router.message(Command("import"))
async def admin_import_hint(message: Message, state: FSMContext) -> None:
    if not is_admin(_admin_id(message)):
        return
    await state.set_state(AdminStates.in_panel)
    await message.answer(
        "Пришли файл экспорта анкет из GetCourse — <b>CSV или XLSX</b>.\n\n"
        "Повторяющиеся email обновятся, новые добавятся.",
        reply_markup=admin_menu(_admin_id(message)),
    )


@router.message(AdminStates.in_panel, F.text == "📤 Экспорт Excel")
async def admin_export_button(message: Message, session: AsyncSession, state: FSMContext) -> None:
    if not is_admin(_admin_id(message)):
        return
    await state.set_state(AdminStates.in_panel)
    await _do_export(message, session)


@router.message(AdminStates.in_panel, F.text == "👥 Участники")
async def admin_users_button(message: Message, session: AsyncSession, state: FSMContext) -> None:
    if not is_admin(_admin_id(message)):
        return
    await state.set_state(AdminStates.in_panel)
    report = await build_users_report(session)
    await message.answer(report, reply_markup=admin_menu(_admin_id(message)))


@router.message(AdminStates.in_panel, F.text == "📨 Превью сообщений")
async def admin_preview_button(message: Message, state: FSMContext) -> None:
    if not is_admin(_admin_id(message)):
        return
    await state.set_state(AdminStates.in_panel)
    chat_id = message.from_user.id if message.from_user else 0
    await _do_preview(message, chat_id)


@router.callback_query(F.data.startswith("admin_action:"))
async def admin_inline_actions(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    if not is_admin(_admin_id(callback)):
        await callback.answer()
        return

    action = callback.data.split(":", 1)[1]
    await state.set_state(AdminStates.in_panel)

    if action == "import":
        await callback.message.answer(
            "Пришли CSV или XLSX экспорт анкет GetCourse.",
            reply_markup=admin_menu(_admin_id(callback)),
        )
    elif action == "export":
        await _do_export(callback.message, session)
    elif action == "users":
        report = await build_users_report(session)
        await callback.message.answer(report, reply_markup=admin_menu(_admin_id(callback)))
    elif action == "preview":
        chat_id = callback.from_user.id
        await _do_preview(callback.message, chat_id)
    await callback.answer()
