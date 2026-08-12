from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards import admin_menu, admin_panel_inline, fresh_labs_keyboard, questionnaire_not_found, sync_failed
from bot.states import AdminStates, LabStates, RegistrationStates
from config import settings
from bot.utils.admin import is_admin, is_super_admin, menu_for
from services.sync import SyncResult, SyncService
from services.tracker import TrackerService
from services.cohort import format_cohort_label

router = Router()

ADMIN_START_TEXT = (
    "Привет! Ты вошёл как **админ**.\n\n"
    "Email участника тебе **не нужен** — управляй ботом через "
    "**⚙️ Админ-панель** или /admin.\n\n"
    "Если захочешь пройти трекинг как участник — команда /join."
)


async def _open_admin_start(message: Message, state: FSMContext) -> None:
    await state.set_state(AdminStates.in_panel)
    await message.answer(ADMIN_START_TEXT, reply_markup=menu_for(message.from_user.id if message.from_user else None))
    await message.answer(
        "<b>⚙️ Админ-панель</b>\n\n"
        "• Импорт анкет (CSV/XLSX)\n"
        "• Экспорт Excel\n"
        "• Список участников\n"
        "• Превью сообщений",
        reply_markup=admin_menu(message.from_user.id if message.from_user else None),
    )
    await message.answer("Быстрые действия:", reply_markup=admin_panel_inline())


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    tracker = TrackerService(session)
    user = await tracker.get_or_create_user(message.from_user.id)
    tg_id = message.from_user.id if message.from_user else None

    if user.point_a_created:
        progress = tracker.format_progress(user)
        cohort = format_cohort_label(user.cohort_week_start)
        await message.answer(
            f"С возвращением!\n"
            f"{progress}\n"
            f"{cohort} | Неделя: {tracker.get_week_number(user)}.",
            reply_markup=menu_for(tg_id),
        )
        return

    if is_admin(tg_id):
        await _open_admin_start(message, state)
        return

    await message.answer(
        "Привет! Я трекер «Код тестостерона».\n\n"
        "Я подтягиваю стартовую анкету и даты из GetCourse.\n"
        "Программа: **21 день обучения** + **90 дней трекинга**.\n"
        "Все, кто заполнил анкету на одной неделе, идут по одному календарю "
        "(день считается от понедельника этой недели).\n\n"
        "Укажи email, который использовал при регистрации в GetCourse:",
    )
    await state.set_state(RegistrationStates.waiting_email)


@router.message(Command("join"))
async def cmd_join_participant(message: Message, state: FSMContext, session: AsyncSession) -> None:
    """Опциональная регистрация участника для админа."""
    tg_id = message.from_user.id if message.from_user else None
    if not is_admin(tg_id):
        return

    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(message.from_user.id)
    if user and user.point_a_created:
        await message.answer("Точка А уже создана.", reply_markup=menu_for(tg_id))
        return

    await state.set_state(RegistrationStates.waiting_email)
    await message.answer(
        "Регистрация как участник.\n"
        "Укажи email, который использовал при регистрации в GetCourse:",
    )


@router.message(RegistrationStates.waiting_email)
async def process_email(message: Message, state: FSMContext, session: AsyncSession) -> None:
    email = (message.text or "").strip().lower()
    if "@" not in email:
        await message.answer("Введи корректный email:")
        return

    tracker = TrackerService(session)
    user = await tracker.get_or_create_user(message.from_user.id)
    user.email = email
    await session.commit()

    from services.webhook_store import WebhookStore

    store = WebhookStore(session)
    cached = await store.get_by_email(email)
    if cached and cached.is_complete:
        loading = await message.answer("Нашёл анкету в базе, создаю точку А…")
    else:
        loading = await message.answer("Подтягиваю данные из GetCourse, подожди 10–30 секунд…")

    try:
        sync = SyncService(session)
        result, text = await sync.sync_user(user, email)
    except Exception:
        try:
            await loading.delete()
        except Exception:
            pass
        await message.answer(
            "Произошла ошибка при загрузке данных. Попробуй ещё раз через минуту.",
            reply_markup=sync_failed(),
        )
        await state.clear()
        return

    try:
        await loading.delete()
    except Exception:
        pass

    if result == SyncResult.SUCCESS:
        await message.answer(text, parse_mode="Markdown", reply_markup=menu_for(message.from_user.id))
        await message.answer(
            "Есть ли у тебя свежие анализы за последние 1–3 месяца?\n"
            "Выбери тип панели: базовые или расширенные.",
            reply_markup=fresh_labs_keyboard(),
        )
        await state.set_state(LabStates.fresh_labs_question)
    else:
        await state.clear()
        if result == SyncResult.NO_QUESTIONNAIRE:
            await message.answer(text, reply_markup=questionnaire_not_found())
        else:
            await message.answer(text, reply_markup=sync_failed())


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    text = (
        "Я фиксирую состояние, анализы и динамику за 90 дней.\n\n"
        "Программа: 21 день обучения + 90 дней трекинга.\n"
        "Все в одной группе идут по одному календарю (старт — понедельник недели анкеты).\n\n"
        "Команды:\n"
        "/start — начало / подключение\n"
        "/checkin — недельный check-in\n"
        "/labs — анализы\n"
        "/report — отчёт\n\n"
        "Я не ставлю диагноз и не назначаю лечение — "
        "только помогаю видеть динамику."
    )
    if is_admin(message.from_user.id if message.from_user else None):
        text += (
            "\n\n<b>Админ</b>\n"
            "/admin — панель управления\n"
            "/import — импорт анкет | /export — Excel\n"
            "/join — регистрация как участник (необязательно)"
        )
    if is_super_admin(message.from_user.id if message.from_user else None):
        text += "\n🛡️ Админ-панель → «Админы» — добавить/удалить админов"
    await message.answer(text)
