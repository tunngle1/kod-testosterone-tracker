from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.utils.admin import menu_for
from bot.states import LessonStates
from constants import WEAK_SPOT_LABELS
from services.tracker import TrackerService

router = Router()


@router.callback_query(F.data == "refresh_data")
async def refresh_data_callback(callback: CallbackQuery, session: AsyncSession) -> None:
    from services.sync import SyncResult, SyncService

    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(callback.from_user.id)
    if not user:
        await callback.answer("Ошибка")
        return

    sync = SyncService(session)
    result, text = await sync.refresh_user(user)
    if result == SyncResult.SUCCESS:
        await callback.message.answer(text, parse_mode="Markdown", reply_markup=menu_for(callback.from_user.id))
    else:
        from bot.keyboards import sync_failed

        await callback.message.answer(text, reply_markup=sync_failed())
    await callback.answer()


async def trigger_lesson_2(user_id: int, bot, session: AsyncSession) -> None:
    """Вызывается после прохождения урока 2."""
    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(user_id)
    if not user or user.current_lesson >= 2:
        return
    user.current_lesson = 2
    await session.commit()
    await bot.send_message(
        user_id,
        "После урока 2 — блок «слабое место в системе».\n"
        "Где, по твоему мнению, может быть просадка?",
        reply_markup=weak_spot_keyboard(),
    )


@router.callback_query(F.data.startswith("weak_spot:"))
async def select_weak_spot(callback: CallbackQuery, session: AsyncSession) -> None:
    spot = callback.data.split(":", 1)[1]
    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(callback.from_user.id)
    if not user:
        await callback.answer("Ошибка")
        return
    user.weak_spot = spot
    await session.commit()
    label = WEAK_SPOT_LABELS.get(spot, spot)
    await callback.message.answer(
        f"Зафиксировал: **{label}**.\n"
        "Если видишь просадку — напиши в чат, что изменилось.",
        parse_mode="Markdown",
        reply_markup=menu_for(callback.from_user.id),
    )
    await callback.answer()


async def trigger_lesson_3(user_id: int, bot, session: AsyncSession) -> None:
    """Вызывается после прохождения урока 3."""
    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(user_id)
    if not user or user.current_lesson >= 3:
        return
    user.current_lesson = 3
    await session.commit()
    await bot.send_message(
        user_id,
        "После урока 3 — блок «анализы как цепочка».\n\n"
        "Цепочка:\n"
        "состояние → симптомы → общий тестостерон → ГСПГ → "
        "свободный тестостерон → ЛГ/ФСГ → пролактин → эстрадиол → "
        "щитовидка → вес/глюкоза → гипотеза\n\n"
        "Какой вопрос нужно задать в чат? Напиши одним сообщением:",
    )


@router.message(LessonStates.chat_question)
async def save_chat_question(message: Message, session: AsyncSession, state) -> None:
    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(message.from_user.id)
    if user:
        user.chat_question = message.text
        await session.commit()
    await state.clear()
    await message.answer("Вопрос сохранён. Задай его в чат курса.", reply_markup=menu_for(message.from_user.id if message.from_user else None))
