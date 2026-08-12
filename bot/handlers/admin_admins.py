"""Управление админами — только для главного админа из .env."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.enums import MessageOriginType
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards import admin_manage_menu, admin_menu, remove_admin_inline
from bot.states import AdminStates
from bot.utils.admin import is_super_admin, telegram_id_from
from services.admin_store import (
    add_bot_admin,
    format_admins_report,
    list_db_admins,
    remove_bot_admin,
)

router = Router()


def _extract_forward_user_id(message: Message) -> int | None:
    if message.forward_from and not message.forward_from.is_bot:
        return message.forward_from.id

    origin = message.forward_origin
    if origin and origin.type == MessageOriginType.USER and origin.sender_user:
        if not origin.sender_user.is_bot:
            return origin.sender_user.id
    return None


async def _back_to_panel(message: Message, state: FSMContext) -> None:
    tg_id = telegram_id_from(message)
    await state.set_state(AdminStates.in_panel)
    await message.answer(
        "Вернулся в админ-панель.",
        reply_markup=admin_menu(tg_id),
    )


async def _back_to_manage(message: Message, state: FSMContext) -> None:
    await state.set_state(AdminStates.managing_admins)
    await message.answer(
        "Управление админами:",
        reply_markup=admin_manage_menu(),
    )


@router.message(AdminStates.in_panel, F.text == "🛡️ Админы")
async def admin_manage_open(message: Message, state: FSMContext, session: AsyncSession) -> None:
    tg_id = telegram_id_from(message)
    if not is_super_admin(tg_id):
        return

    await state.set_state(AdminStates.managing_admins)
    report = await format_admins_report(session)
    await message.answer(report, reply_markup=admin_manage_menu())


@router.message(AdminStates.managing_admins, F.text == "◀️ Назад")
async def admin_manage_back(message: Message, state: FSMContext) -> None:
    if not is_super_admin(telegram_id_from(message)):
        return
    await _back_to_panel(message, state)


@router.message(AdminStates.managing_admins, F.text == "➕ Добавить админа")
async def admin_add_start(message: Message, state: FSMContext) -> None:
    tg_id = telegram_id_from(message)
    if not is_super_admin(tg_id):
        return

    await state.set_state(AdminStates.adding_admin)
    await message.answer(
        "Чтобы добавить админа:\n\n"
        "1️⃣ <b>Перешли</b> любое сообщение от этого человека\n"
        "или\n"
        "2️⃣ Отправь его <b>Telegram ID</b> числом\n\n"
        "Человек должен хотя бы раз написать боту /start.\n"
        "Отмена: ◀️ Назад",
        reply_markup=admin_manage_menu(),
    )


@router.message(AdminStates.adding_admin, F.text == "◀️ Назад")
async def admin_add_cancel(message: Message, state: FSMContext) -> None:
    if not is_super_admin(telegram_id_from(message)):
        return
    await _back_to_manage(message, state)


@router.message(AdminStates.adding_admin)
async def admin_add_process(message: Message, state: FSMContext, session: AsyncSession) -> None:
    tg_id = telegram_id_from(message)
    if not is_super_admin(tg_id):
        return

    new_id: int | None = _extract_forward_user_id(message)
    if new_id is None:
        text = (message.text or "").strip()
        if text.isdigit():
            new_id = int(text)

    if new_id is None:
        await message.answer(
            "Не удалось определить ID.\n"
            "Перешли сообщение от человека или отправь числовой Telegram ID.",
            reply_markup=admin_manage_menu(),
        )
        return

    ok, result_text = await add_bot_admin(session, new_id, added_by=tg_id)
    await state.set_state(AdminStates.managing_admins)
    await message.answer(result_text, reply_markup=admin_manage_menu())
    if ok:
        report = await format_admins_report(session)
        await message.answer(report, reply_markup=admin_manage_menu())


@router.message(AdminStates.managing_admins, F.text == "➖ Удалить админа")
async def admin_remove_start(message: Message, state: FSMContext, session: AsyncSession) -> None:
    tg_id = telegram_id_from(message)
    if not is_super_admin(tg_id):
        return

    db_admins = await list_db_admins(session)
    if not db_admins:
        await message.answer(
            "Нет админов, добавленных через бота.",
            reply_markup=admin_manage_menu(),
        )
        return

    await state.set_state(AdminStates.removing_admin)
    ids = [a.telegram_id for a in db_admins]
    await message.answer(
        "Выбери, кого удалить:",
        reply_markup=remove_admin_inline(ids),
    )


@router.callback_query(F.data == "admin_remove_cancel")
async def admin_remove_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_super_admin(telegram_id_from(callback)):
        await callback.answer()
        return

    await state.set_state(AdminStates.in_panel)
    tg_id = callback.from_user.id
    await callback.message.edit_text("Отменено.")
    await callback.message.answer(
        "Вернулся в админ-панель.",
        reply_markup=admin_menu(tg_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_remove:"))
async def admin_remove_confirm(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    if not is_super_admin(telegram_id_from(callback)):
        await callback.answer()
        return

    tg_id = int(callback.data.split(":", 1)[1])
    ok, result_text = await remove_bot_admin(session, tg_id)
    await state.set_state(AdminStates.managing_admins)
    await callback.message.edit_text(result_text)
    report = await format_admins_report(session)
    await callback.message.answer(report, reply_markup=admin_manage_menu())
    await callback.answer("Готово" if ok else "Ошибка")
