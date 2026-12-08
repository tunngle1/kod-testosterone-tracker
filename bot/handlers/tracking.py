import html

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards import (
    cancel_keyboard,
    factors_keyboard,
    fresh_labs_keyboard,
    lab_biochemistry_keyboard,
    lab_markers_keyboard,
    lab_update_keyboard,
    scale_keyboard,
    skip_keyboard,
    yes_no_keyboard,
)
from bot.utils.admin import menu_for, telegram_id_from
from bot.states import CheckinStates, LabStates
from constants import (
    CORE_METRICS_LABELS,
    DESTRUCTION_FACTOR_LABELS,
    LAB_BIOCHEMISTRY_MARKERS,
    LAB_MARKER_LABELS,
    TRACKING_DAYS,
    TRAINING_DAYS,
    format_lab_panel_list,
    get_lab_panel_markers,
    resolve_lab_panel,
)
from models import LabResult
from services.cohort import format_cohort_label, infer_lab_batch
from services.tracker import TrackerService

router = Router()

CHECKIN_FLOW = [
    ("sleep", CheckinStates.sleep, "Оцени <b>сон</b> за неделю (1–10):"),
    ("energy", CheckinStates.energy, "Оцени <b>энергию</b> (1–10):"),
    ("libido", CheckinStates.libido, "Оцени <b>либидо</b> (1–10):"),
    ("morning_erection", CheckinStates.morning_erection, "Оцени <b>утреннюю эрекцию</b> (1–10):"),
    ("recovery", CheckinStates.recovery, "Оцени <b>восстановление</b> (1–10):"),
    ("stress", CheckinStates.stress, "Оцени <b>стресс</b> (1–10, где 10 — максимальный):"),
    ("training", CheckinStates.training, "Оцени <b>тренировки</b> (1–10):"),
    ("nutrition", CheckinStates.nutrition, "Оцени <b>питание</b> (1–10):"),
    ("alcohol", CheckinStates.alcohol, "Был <b>алкоголь</b> на этой неделе?"),
    ("weight", CheckinStates.weight, "Текущий <b>вес</b> (кг) или «Пропустить»:"),
    ("waist", CheckinStates.waist, "Текущая <b>талия</b> (см) или «Пропустить»:"),
    ("overall_wellbeing", CheckinStates.overall_wellbeing, "Общее <b>самочувствие</b> (1–10):"),
    ("improved", CheckinStates.improved, "Что стало <b>лучше</b>? (коротко)"),
    ("worsened", CheckinStates.worsened, "Что стало <b>хуже</b>? (коротко)"),
    ("main_question", CheckinStates.main_question, "Главный <b>вопрос</b> сейчас? (или «Пропустить»)"),
]


async def _start_checkin(message: Message, state: FSMContext, session: AsyncSession) -> None:
    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(message.from_user.id)
    if not user or not user.point_a_created:
        await message.answer("Сначала нужно создать точку А. Нажми /start")
        return

    week = tracker.get_week_number(user)
    existing = await tracker.get_checkin_for_week(user, week)
    if existing:
        checkin_data = tracker.checkin_to_dict(existing)
        factors = list(existing.factors or [])
        intro = (
            f"Check-in за <b>неделю {week}</b> уже есть — можно <b>отредактировать</b>.\n"
            "Ответы подставлены, пройди по шагам и измени что нужно.\n\n"
        )
    else:
        checkin_data = {}
        factors = []
        intro = ""

    await state.update_data(checkin=checkin_data, factors=factors, editing=bool(existing))
    await message.answer(
        intro + CHECKIN_FLOW[0][2],
        reply_markup=scale_keyboard(),
    )
    await state.set_state(CHECKIN_FLOW[0][1])


@router.message(Command("checkin"))
@router.message(F.text == "✅ Недельный check-in")
async def cmd_checkin(message: Message, state: FSMContext, session: AsyncSession) -> None:
    await _start_checkin(message, state, session)


@router.message(F.text == "❌ Отмена")
async def cancel_flow(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Отменено.", reply_markup=menu_for(message.from_user.id if message.from_user else None))


async def _ask_next(message: Message, state: FSMContext, step: int) -> None:
    if step >= len(CHECKIN_FLOW):
        data = await state.get_data()
        selected = data.get("factors", [])
        await message.answer(
            "Отметь факторы, которые были на этой неделе:",
            reply_markup=factors_keyboard(selected),
        )
        await state.set_state(CheckinStates.factors)
        return
    _, st, text = CHECKIN_FLOW[step]
    if CHECKIN_FLOW[step][0] in ("alcohol",):
        await message.answer(text, reply_markup=yes_no_keyboard())
    elif CHECKIN_FLOW[step][0] in ("weight", "waist", "main_question"):
        await message.answer(text, reply_markup=skip_keyboard())
    elif CHECKIN_FLOW[step][0] in ("improved", "worsened"):
        await message.answer(text, reply_markup=skip_keyboard())
    else:
        await message.answer(text, reply_markup=scale_keyboard())
    await state.set_state(st)


def _current_step(state_name) -> int:
    for i, (_, st, _) in enumerate(CHECKIN_FLOW):
        if st == state_name:
            return i
    return len(CHECKIN_FLOW)


async def _save_field(message: Message, state: FSMContext, field: str, value, step: int) -> None:
    data = await state.get_data()
    checkin = data.get("checkin", {})
    checkin[field] = value
    await state.update_data(checkin=checkin)
    await _ask_next(message, state, step + 1)


@router.message(CheckinStates.sleep)
async def checkin_sleep(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.isdigit() or not 1 <= int(message.text) <= 10:
        await message.answer("Выбери число от 1 до 10:", reply_markup=scale_keyboard())
        return
    await _save_field(message, state, "sleep", int(message.text), 0)


@router.message(CheckinStates.energy)
async def checkin_energy(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.isdigit() or not 1 <= int(message.text) <= 10:
        await message.answer("Выбери число от 1 до 10:", reply_markup=scale_keyboard())
        return
    await _save_field(message, state, "energy", int(message.text), 1)


@router.message(CheckinStates.libido)
async def checkin_libido(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.isdigit() or not 1 <= int(message.text) <= 10:
        await message.answer("Выбери число от 1 до 10:", reply_markup=scale_keyboard())
        return
    await _save_field(message, state, "libido", int(message.text), 2)


@router.message(CheckinStates.morning_erection)
async def checkin_erection(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.isdigit() or not 1 <= int(message.text) <= 10:
        await message.answer("Выбери число от 1 до 10:", reply_markup=scale_keyboard())
        return
    await _save_field(message, state, "morning_erection", int(message.text), 3)


@router.message(CheckinStates.recovery)
async def checkin_recovery(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.isdigit() or not 1 <= int(message.text) <= 10:
        await message.answer("Выбери число от 1 до 10:", reply_markup=scale_keyboard())
        return
    await _save_field(message, state, "recovery", int(message.text), 4)


@router.message(CheckinStates.stress)
async def checkin_stress(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.isdigit() or not 1 <= int(message.text) <= 10:
        await message.answer("Выбери число от 1 до 10:", reply_markup=scale_keyboard())
        return
    await _save_field(message, state, "stress", int(message.text), 5)


@router.message(CheckinStates.training)
async def checkin_training(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.isdigit() or not 1 <= int(message.text) <= 10:
        await message.answer("Выбери число от 1 до 10:", reply_markup=scale_keyboard())
        return
    await _save_field(message, state, "training", int(message.text), 6)


@router.message(CheckinStates.nutrition)
async def checkin_nutrition(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.isdigit() or not 1 <= int(message.text) <= 10:
        await message.answer("Выбери число от 1 до 10:", reply_markup=scale_keyboard())
        return
    await _save_field(message, state, "nutrition", int(message.text), 7)


@router.message(CheckinStates.alcohol)
async def checkin_alcohol(message: Message, state: FSMContext) -> None:
    if message.text not in ("Да", "Нет"):
        await message.answer("Выбери Да или Нет:", reply_markup=yes_no_keyboard())
        return
    await _save_field(message, state, "alcohol", message.text == "Да", 8)


@router.message(CheckinStates.weight)
async def checkin_weight(message: Message, state: FSMContext) -> None:
    if message.text == "Пропустить":
        await _save_field(message, state, "weight", None, 9)
        return
    try:
        val = float(message.text.replace(",", "."))
        await _save_field(message, state, "weight", val, 9)
    except (TypeError, ValueError, AttributeError):
        await message.answer("Введи число или «Пропустить»:", reply_markup=skip_keyboard())


@router.message(CheckinStates.waist)
async def checkin_waist(message: Message, state: FSMContext) -> None:
    if message.text == "Пропустить":
        await _save_field(message, state, "waist", None, 10)
        return
    try:
        val = float(message.text.replace(",", "."))
        await _save_field(message, state, "waist", val, 10)
    except (TypeError, ValueError, AttributeError):
        await message.answer("Введи число или «Пропустить»:", reply_markup=skip_keyboard())


@router.message(CheckinStates.overall_wellbeing)
async def checkin_wellbeing(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.isdigit() or not 1 <= int(message.text) <= 10:
        await message.answer("Выбери число от 1 до 10:", reply_markup=scale_keyboard())
        return
    await _save_field(message, state, "overall_wellbeing", int(message.text), 11)


@router.message(CheckinStates.improved)
async def checkin_improved(message: Message, state: FSMContext) -> None:
    val = None if message.text == "Пропустить" else message.text
    await _save_field(message, state, "improved", val, 12)


@router.message(CheckinStates.worsened)
async def checkin_worsened(message: Message, state: FSMContext) -> None:
    val = None if message.text == "Пропустить" else message.text
    await _save_field(message, state, "worsened", val, 13)


@router.message(CheckinStates.main_question)
async def checkin_question(message: Message, state: FSMContext) -> None:
    val = None if message.text == "Пропустить" else message.text
    await _save_field(message, state, "main_question", val, 14)


@router.callback_query(F.data.startswith("factor:"))
async def toggle_factor(callback: CallbackQuery, state: FSMContext) -> None:
    if await state.get_state() != CheckinStates.factors.state:
        await callback.answer("Check-in уже завершён или отменён.")
        return
    factor = callback.data.split(":", 1)[1]
    data = await state.get_data()
    factors = data.get("factors", [])
    if factor in factors:
        factors.remove(factor)
    else:
        factors.append(factor)
    await state.update_data(factors=factors)
    await callback.message.edit_reply_markup(reply_markup=factors_keyboard(factors))
    await callback.answer()


@router.callback_query(F.data == "factors_done")
async def factors_done(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    if await state.get_state() != CheckinStates.factors.state:
        await callback.answer("Этот check-in уже сохранён или отменён.")
        return
    data = await state.get_data()
    checkin = data.get("checkin", {})
    checkin["factors"] = data.get("factors", [])

    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(callback.from_user.id)
    if not user:
        await callback.answer("Ошибка")
        return

    saved, created = await tracker.save_checkin(user, checkin)
    await state.clear()

    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass

    if created:
        text = f"Check-in за неделю {saved.week_number} сохранён ✅"
    else:
        text = f"Check-in за неделю {saved.week_number} обновлён ✅"
    if saved.drops_detected:
        text += "\n\n" + tracker.format_drop_alert(saved.drops_detected)

    await callback.message.answer(text, reply_markup=menu_for(callback.from_user.id))
    await callback.answer()


# --- Анализы ---

@router.message(Command("labs"))
@router.message(F.text == "🧪 Анализы")
async def cmd_labs(message: Message, state: FSMContext, session: AsyncSession) -> None:
    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(message.from_user.id)
    if not user or not user.point_a_created:
        await message.answer("Сначала создай точку А через /start")
        return

    has_fresh = user.profile.has_fresh_labs if user.profile else None
    if resolve_lab_panel(has_fresh) is None:
        await state.update_data(lab_batch="start")
        await message.answer(
            "Есть ли у тебя свежие анализы за последние 1–3 месяца?\n"
            "Выбери тип панели: базовые или расширенные.",
            reply_markup=fresh_labs_keyboard(),
        )
        await state.set_state(LabStates.fresh_labs_question)
        return

    status = await tracker.get_lab_status(user)
    panel_markers = get_lab_panel_markers(has_fresh)
    await state.set_state(LabStates.choosing_marker)
    await message.answer(
        tracker.format_lab_status(status, panel_markers=panel_markers),
        reply_markup=lab_markers_keyboard(panel_markers, show_back=True),
    )


@router.callback_query(F.data.startswith("lab_marker:"))
async def select_lab_marker(callback: CallbackQuery, state: FSMContext) -> None:
    marker = callback.data.split(":", 1)[1]
    await state.update_data(lab_marker=marker)
    label = LAB_MARKER_LABELS.get(marker, marker)
    await callback.message.answer(
        f"Введи значение для <b>{html.escape(label)}</b>:",
        reply_markup=cancel_keyboard(),
    )
    await state.set_state(LabStates.entering_value)
    await callback.answer()


@router.callback_query(F.data.startswith("lab_group:"))
async def open_lab_group(callback: CallbackQuery, state: FSMContext) -> None:
    group = callback.data.split(":", 1)[1]
    if group == "biochemistry":
        await callback.message.answer(
            "Биохимия крови — выбери показатель:",
            reply_markup=lab_biochemistry_keyboard(show_back=True),
        )
        await state.set_state(LabStates.choosing_marker)
    await callback.answer()


@router.callback_query(F.data == "lab_group_back")
async def lab_group_back(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(callback.from_user.id)
    panel_markers = None
    if user and user.profile:
        panel_markers = get_lab_panel_markers(user.profile.has_fresh_labs)
    await callback.message.answer(
        "Выбери показатель:",
        reply_markup=lab_markers_keyboard(panel_markers, show_back=bool(panel_markers)),
    )
    await state.set_state(LabStates.choosing_marker)
    await callback.answer()


@router.message(LabStates.entering_value)
async def lab_value(message: Message, state: FSMContext) -> None:
    await state.update_data(lab_value=message.text)
    await message.answer("Дата сдачи (ДД.ММ.ГГГГ) или «Пропустить»:", reply_markup=skip_keyboard())
    await state.set_state(LabStates.entering_date)


@router.message(LabStates.entering_date)
async def lab_date(message: Message, state: FSMContext, session: AsyncSession) -> None:
    from datetime import datetime

    test_date = None
    if message.text != "Пропустить":
        try:
            test_date = datetime.strptime(message.text.strip(), "%d.%m.%Y")
        except ValueError:
            await message.answer("Формат: ДД.ММ.ГГГГ или «Пропустить»:", reply_markup=skip_keyboard())
            return

    data = await state.get_data()
    marker = data.get("lab_marker")
    if not marker:
        await state.clear()
        await message.answer(
            "Сессия ввода анализа сбросилась. Открой /labs и выбери показатель заново.",
            reply_markup=menu_for(message.from_user.id if message.from_user else None),
        )
        return

    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(message.from_user.id)
    if not user:
        return

    lab_flow = data.get("lab_flow")
    lab_batch = data.get("lab_batch") or infer_lab_batch(user)

    lab = LabResult(
        user_id=user.id,
        marker=marker,
        value=data.get("lab_value"),
        test_date=test_date,
        source="manual",
        lab_batch=lab_batch,
    )
    user.labs_uploaded = True
    session.add(lab)
    await session.commit()

    label = LAB_MARKER_LABELS.get(marker, marker)
    panel_markers = None
    if user.profile:
        panel_markers = get_lab_panel_markers(user.profile.has_fresh_labs)
    show_back = bool(panel_markers)
    await state.set_state(LabStates.choosing_marker)
    await state.update_data(lab_flow=lab_flow, lab_batch=lab_batch)

    if marker in LAB_BIOCHEMISTRY_MARKERS:
        next_keyboard = lab_biochemistry_keyboard(show_back=show_back)
    else:
        next_keyboard = lab_markers_keyboard(panel_markers, show_back=show_back)

    await message.answer(f"{label} сохранён ✅", reply_markup=menu_for(message.from_user.id if message.from_user else None))
    await message.answer("Добавить ещё?", reply_markup=next_keyboard)


@router.callback_query(F.data == "lab_done")
async def lab_done(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.answer("Готово.", reply_markup=menu_for(callback.from_user.id))
    await callback.answer()


@router.callback_query(F.data.startswith("labs_"))
async def fresh_labs_answer(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
) -> None:
    action = callback.data
    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(callback.from_user.id)
    data = await state.get_data()
    lab_flow = data.get("lab_flow")

    if action == "labs_back_panel":
        if lab_flow == "update":
            await callback.message.answer(
                "Ты обновлял анализы после старта?",
                reply_markup=lab_update_keyboard(),
            )
            await state.set_state(LabStates.lab_update_question)
        else:
            await state.clear()
            await callback.message.answer(
                "Ок.",
                reply_markup=menu_for(callback.from_user.id),
            )
        await callback.answer()
        return

    if action == "labs_update_back":
        await state.clear()
        await callback.message.answer(
            "Ок.",
            reply_markup=menu_for(callback.from_user.id),
        )
        await callback.answer()
        return

    if action == "labs_back_choice":
        if lab_flow == "update":
            await callback.message.answer(
                "Какую панель анализов загружаем?\n"
                "Выбери тип:",
                reply_markup=fresh_labs_keyboard(),
            )
            await state.set_state(LabStates.fresh_labs_question)
        elif user and user.profile:
            user.profile.has_fresh_labs = None
            await session.commit()
            await callback.message.answer(
                "Есть ли у тебя свежие анализы за последние 1–3 месяца?\n"
                "Выбери тип панели:",
                reply_markup=fresh_labs_keyboard(),
            )
            await state.set_state(LabStates.fresh_labs_question)
        await callback.answer()
        return

    if action == "labs_basic":
        if user and user.profile:
            user.profile.has_fresh_labs = "базовые"
            await session.commit()
        panel_text = format_lab_panel_list("базовые")
        intro = (
            "Зафиксировал: <b>сдавал базовые анализы</b>.\n\n"
            if lab_flow != "update"
            else "Обновляем <b>базовые анализы</b>.\n\n"
        )
        await callback.message.answer(
            f"{intro}"
            f"{panel_text}\n\n"
            "Выбери показатель и введи значение.\n"
            "Я не интерпретирую анализы как врач.",
            reply_markup=lab_markers_keyboard(get_lab_panel_markers("базовые"), show_back=True),
        )
        await state.set_state(LabStates.choosing_marker)
        await state.update_data(lab_batch="start" if lab_flow != "update" else data.get("lab_batch"))
    elif action == "labs_extended":
        if user and user.profile:
            user.profile.has_fresh_labs = "расширенные"
            await session.commit()
        panel_text = format_lab_panel_list("расширенные")
        intro = (
            "Зафиксировал: <b>сдавал расширенные анализы</b>.\n\n"
            if lab_flow != "update"
            else "Обновляем <b>расширенные анализы</b>.\n\n"
        )
        await callback.message.answer(
            f"{intro}"
            f"{panel_text}\n\n"
            "Выбери показатель и введи значение.\n"
            "Я не интерпретирую анализы как врач.",
            reply_markup=lab_markers_keyboard(get_lab_panel_markers("расширенные"), show_back=True),
        )
        await state.set_state(LabStates.choosing_marker)
        await state.update_data(lab_batch="start" if lab_flow != "update" else data.get("lab_batch"))
    elif action == "labs_no":
        if user and user.profile and lab_flow != "update":
            user.profile.has_fresh_labs = "нет"
            await session.commit()
        await callback.message.answer(
            "Ок. Когда сдашь анализы — загружай результаты через «🧪 Анализы» "
            "или после урока по списку анализов.",
            reply_markup=menu_for(callback.from_user.id),
        )
        await state.clear()
    elif action == "labs_update_yes":
        batch = infer_lab_batch(user) if user else "tracking_30"
        if batch == "start":
            batch = "tracking_30"
        await state.update_data(lab_flow="update", lab_batch=batch)
        await callback.message.answer(
            "Какую панель анализов загружаем?\n"
            "Выбери тип:",
            reply_markup=fresh_labs_keyboard(),
        )
        await state.set_state(LabStates.fresh_labs_question)
    elif action in ("labs_update_no", "labs_update_later"):
        await callback.message.answer("Понял. Напомню позже.", reply_markup=menu_for(callback.from_user.id))
        await state.clear()
    await callback.answer()


# --- Отчёт и динамика ---

@router.message(Command("report"))
@router.message(F.text == "📋 Отчёт")
async def cmd_report(message: Message, session: AsyncSession) -> None:
    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(message.from_user.id)
    if not user or not user.point_a_created:
        await message.answer("Сначала создай точку А через /start")
        return
    report = await tracker.build_90_day_report(user)
    await message.answer(report)


@router.message(F.text == "📊 Моя динамика")
async def cmd_dynamics(message: Message, session: AsyncSession) -> None:
    tracker = TrackerService(session)
    user = await tracker.get_user_by_telegram(message.from_user.id)
    if not user or not user.profile:
        await message.answer("Точка А ещё не создана.")
        return
    week = tracker.get_week_number(user)
    profile = user.profile
    progress = tracker.format_progress(user)

    lines = [
        f"<b>{progress}</b> | Неделя {week}",
        format_cohort_label(user.cohort_week_start),
    ]
    if tracker.is_in_training_period(user):
        lines.append(
            f"\nСейчас <b>обучение</b> ({TRAINING_DAYS} дней). "
            f"90-дневный трекинг начнётся с {TRAINING_DAYS + 1}-го дня программы."
        )
    else:
        lines.append(f"\nЭтап <b>трекинга</b> — {TRACKING_DAYS} дней.")

    latest = None
    if user.checkins:
        latest = max(user.checkins, key=lambda c: (c.week_number, c.created_at or c.id))

    lines.append("")
    if latest:
        lines.append(f"<i>Точка А → check-in нед. {latest.week_number}</i>")
        for key, label in CORE_METRICS_LABELS.items():
            start = (profile.state_matrix or {}).get(key)
            end = getattr(latest, key, None)
            if start is not None or end is not None:
                if end is not None and start is not None and end != start:
                    diff = end - start
                    sign = "+" if diff > 0 else ""
                    lines.append(f"{label}: {start} → {end} ({sign}{diff})")
                elif end is not None:
                    lines.append(f"{label}: {start or '—'} → {end}")
                else:
                    lines.append(f"{label}: {start}/10 (старт)")
    else:
        lines.append("<i>Check-in ещё не было — показатели точки А:</i>")
        for key, label in CORE_METRICS_LABELS.items():
            val = (profile.state_matrix or {}).get(key)
            if val is not None:
                lines.append(f"{label}: {val}/10")

    await message.answer("\n".join(lines))
