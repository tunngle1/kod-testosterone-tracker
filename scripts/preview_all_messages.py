"""Отправка всех шаблонов сообщений бота админу (для превью)."""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from bot.handlers.tracking import CHECKIN_FLOW
from bot.keyboards import (
    fresh_labs_keyboard,
    lab_markers_keyboard,
    lab_update_keyboard,
    main_menu,
    questionnaire_not_found,
    sync_failed,
    weak_spot_keyboard,
)
from config import settings
from constants import CORE_METRICS_LABELS, LAB_MARKER_LABELS, WEAK_SPOT_LABELS
from constants import format_lab_panel_list, get_lab_panel_markers
from models import LabResult, StartProfile, User, WeeklyCheckin
from services.tracker import TrackerService

PAUSE = 0.35


def _mock_user_with_data() -> User:
    profile = StartProfile(
        name="Влад",
        age=27,
        weight=65.0,
        waist=80.0,
        main_request="Вернуть энергию",
        goal_3_months="Снизить стресс и улучшить сон",
        state_matrix={
            "sleep": 4,
            "energy": 5,
            "libido": 4,
            "morning_erection": 3,
            "recovery": 4,
            "stress": 7,
        },
    )
    now = datetime.utcnow()
    user = User(
        id=1,
        telegram_id=0,
        email="demo@example.com",
        point_a_created=True,
        tracker_connected=True,
        user_start_at=now - timedelta(days=45),
        tracker_started_at=now - timedelta(days=40),
        tracking_90_days_started_at=now - timedelta(days=40),
        current_lesson=2,
        profile=profile,
    )
    user.checkins = [
        WeeklyCheckin(
            user_id=1,
            week_number=1,
            sleep=5,
            energy=6,
            libido=5,
            morning_erection=4,
            recovery=5,
            stress=6,
            weight=64.0,
            waist=79.0,
            created_at=now - timedelta(days=33),
        ),
        WeeklyCheckin(
            user_id=1,
            week_number=5,
            sleep=3,
            energy=4,
            libido=3,
            morning_erection=2,
            recovery=3,
            stress=8,
            weight=66.0,
            waist=81.0,
            created_at=now - timedelta(days=5),
        ),
    ]
    user.lab_results = [
        LabResult(user_id=1, marker="total_testosterone", value="12.4", test_date=now - timedelta(days=30)),
        LabResult(user_id=1, marker="shbg", value="38", test_date=now - timedelta(days=30)),
    ]
    return user


async def send(bot: Bot, chat_id: int, section: str, text: str, **kwargs) -> None:
    header = f"━━ <b>{section}</b> ━━"
    await bot.send_message(chat_id, header, parse_mode=ParseMode.HTML)
    await asyncio.sleep(PAUSE)
    await bot.send_message(chat_id, text, **kwargs)
    await asyncio.sleep(PAUSE)


async def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Превью всех сообщений бота")
    parser.add_argument("--chat-id", type=int, default=None, help="Telegram ID получателя")
    args = parser.parse_args()

    admin_ids = settings.admin_telegram_ids
    chat_id = args.chat_id or (admin_ids[0] if admin_ids else None)
    if not chat_id:
        print("Укажи --chat-id или ADMIN_TELEGRAM_IDS в .env")
        sys.exit(1)
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    tracker = TrackerService(session=None)  # type: ignore[arg-type]
    mock_user = _mock_user_with_data()

    try:
        await bot.send_message(
            chat_id,
            "🧪 <b>Превью всех сообщений бота</b>\n"
            "Ниже — все тексты, которые бот отправляет участникам.",
            parse_mode=ParseMode.HTML,
        )
        await asyncio.sleep(PAUSE)

        # --- /start ---
        await send(
            bot,
            chat_id,
            "/start — новый пользователь",
            "Привет! Я трекер «Код тестостерона».\n\n"
            "Я подтягиваю стартовую анкету и даты из GetCourse — "
            "трекинг начинается от даты старта курса, а не от первого сообщения боту.\n\n"
            "Укажи email, который использовал при регистрации в GetCourse:",
        )
        await send(
            bot,
            chat_id,
            "/start — возвращение",
            f"С возвращением!\n"
            f"День трекинга: 41 из 90.\n"
            f"Неделя: 6.",
            reply_markup=main_menu(),
        )
        await send(bot, chat_id, "Ошибка email", "Введи корректный email:")
        await send(bot, chat_id, "Загрузка из базы", "Нашёл анкету в базе, создаю точку А…")
        await send(
            bot,
            chat_id,
            "Загрузка из GetCourse",
            "Подтягиваю данные из GetCourse, подожди 10–30 секунд…",
        )
        await send(
            bot,
            chat_id,
            "Ошибка синка",
            "Произошла ошибка при загрузке данных. Попробуй ещё раз через минуту.",
            reply_markup=sync_failed(),
        )

        point_a = tracker.format_point_a(mock_user.profile)
        await send(bot, chat_id, "Точка А", point_a, parse_mode=ParseMode.MARKDOWN, reply_markup=main_menu())

        await send(
            bot,
            chat_id,
            "Свежие анализы (этап 1)",
            "Есть ли у тебя свежие анализы за последние 1–3 месяца?",
            reply_markup=fresh_labs_keyboard(),
        )
        await send(
            bot,
            chat_id,
            "Нет анкеты",
            "Я не вижу заполненную стартовую анкету.\n"
            "Заполни её в GetCourse после первого урока. "
            "Без неё трекер не сможет зафиксировать точку А.",
            reply_markup=questionnaire_not_found(),
        )
        await send(
            bot,
            chat_id,
            "Анкета неполная",
            "Сначала заполни стартовую анкету.\nБез точки А мы не увидим динамику.",
        )
        await send(bot, chat_id, "Точка А уже есть", "Точка А уже создана.")

        await send(
            bot,
            chat_id,
            "/help",
            "Я фиксирую состояние, анализы и динамику за 90 дней.\n\n"
            "Команды:\n"
            "/start — начало / подключение\n"
            "/checkin — недельный check-in\n"
            "/labs — анализы\n"
            "/report — отчёт\n"
            "/sync — обновить данные из GetCourse\n\n"
            "Я не ставлю диагноз и не назначаю лечение — "
            "только помогаю видеть динамику.\n\n"
            "<b>Админ</b>\n"
            "/import — загрузить CSV/XLSX экспорт анкет из GetCourse",
        )

        # --- Check-in ---
        await send(
            bot,
            chat_id,
            "/checkin — старт",
            CHECKIN_FLOW[0][2],
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=main_menu(),
        )
        for _, _, question in CHECKIN_FLOW[1:]:
            await send(bot, chat_id, "Check-in — вопрос", question, parse_mode=ParseMode.MARKDOWN)
        await send(bot, chat_id, "Check-in — факторы", "Отметь факторы, которые были на этой неделе:")

        drop_text = (
            "Check-in за неделю 5 сохранён ✅\n\n"
            + tracker.format_drop_alert(["sleep", "energy", "libido", "morning_erection", "recovery"])
        )
        await send(bot, chat_id, "Check-in — сохранён + просадка", drop_text, parse_mode=ParseMode.MARKDOWN)
        await send(bot, chat_id, "Отмена", "Отменено.", reply_markup=main_menu())

        # --- Уроки ---
        await send(
            bot,
            chat_id,
            "Урок 2",
            "После урока 2 — блок «слабое место в системе».\n"
            "Где, по твоему мнению, может быть просадка?",
            reply_markup=weak_spot_keyboard(),
        )
        await send(
            bot,
            chat_id,
            "Слабое место выбрано",
            f"Зафиксировал: **{WEAK_SPOT_LABELS['sleep']}**.\n"
            "Если видишь просадку — напиши в чат, что изменилось.",
            parse_mode=ParseMode.MARKDOWN,
        )
        await send(
            bot,
            chat_id,
            "Урок 3",
            "После урока 3 — блок «анализы как цепочка».\n\n"
            "Цепочка:\n"
            "состояние → симптомы → общий тестостерон → ГСПГ → "
            "свободный тестостерон → ЛГ/ФСГ → пролактин → эстрадиол → "
            "щитовидка → вес/глюкоза → гипотеза\n\n"
            "Какой вопрос нужно задать в чат? Напиши одним сообщением:",
        )
        await send(bot, chat_id, "Вопрос в чат сохранён", "Вопрос сохранён. Задай его в чат курса.")

        # --- Анализы ---
        lab_status = {
            "filled": ["total_testosterone", "shbg"],
            "missing": ["free_testosterone", "lh", "fsh", "estradiol"],
        }
        await send(
            bot,
            chat_id,
            "/labs — статус",
            tracker.format_lab_status(lab_status),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=lab_markers_keyboard(),
        )
        await send(
            bot,
            chat_id,
            "Ввод анализа",
            f"Введи значение для **{LAB_MARKER_LABELS['total_testosterone']}**:",
            parse_mode=ParseMode.MARKDOWN,
        )
        await send(bot, chat_id, "Дата анализа", "Дата сдачи (ДД.ММ.ГГГГ) или «Пропустить»:")
        await send(
            bot,
            chat_id,
            "Анализ сохранён",
            f"{LAB_MARKER_LABELS['total_testosterone']} сохранён ✅",
            reply_markup=main_menu(),
        )
        await send(bot, chat_id, "Ещё анализ?", "Добавить ещё?", reply_markup=lab_markers_keyboard())

        fresh_labs = [
            (
                "Анализы — базовые",
                "Зафиксировал: **сдавал базовые анализы**.\n\n"
                + format_lab_panel_list("базовые")
                + "\n\nЗагружай показатели через «🧪 Анализы».",
            ),
            (
                "Анализы — расширенные",
                "Зафиксировал: **сдавал расширенные анализы**.\n\n"
                + format_lab_panel_list("расширенные")
                + "\n\nЗагружай показатели через «🧪 Анализы».",
            ),
            (
                "Анализы — не сдавал",
                "Ок. Когда сдашь анализы — загружай результаты через «🧪 Анализы».",
            ),
        ]
        for title, text in fresh_labs:
            await send(bot, chat_id, title, text)

        await send(
            bot,
            chat_id,
            "Обновление анализов (30/60 дней)",
            "Ты обновлял анализы после старта?",
            reply_markup=lab_update_keyboard(),
        )
        await send(
            bot,
            chat_id,
            "Обновлю анализы — выбор панели",
            "Есть ли у тебя свежие анализы за последние 1–3 месяца?\n"
            "Выбери тип панели:",
            reply_markup=fresh_labs_keyboard(),
        )
        await send(
            bot,
            chat_id,
            "Обновлю анализы — показатели",
            "Обновляем **базовые анализы**.\n\n" + format_lab_panel_list("базовые"),
            reply_markup=lab_markers_keyboard(get_lab_panel_markers("базовые"), show_back=True),
        )
        await send(bot, chat_id, "Не обновлял", "Понял. Напомню позже.")

        # --- Напоминания (scheduler) ---
        await send(
            bot,
            chat_id,
            "Напоминание — check-in",
            "Пора на недельный check-in.\n"
            "Фиксируем состояние — смотрим динамику, не ощущения.",
            reply_markup=main_menu(),
        )
        await send(
            bot,
            chat_id,
            "Напоминание — follow-up",
            "Напоминание: недельный check-in ещё не заполнен.",
            reply_markup=main_menu(),
        )
        await send(
            bot,
            chat_id,
            "Напоминание — анализы (3 неделя)",
            tracker.format_lab_status(lab_status),
            parse_mode=ParseMode.MARKDOWN,
        )

        # --- Отчёт и динамика ---
        def _mock_report(user: User) -> str:
            profile = user.profile
            checkins = user.checkins or []
            filled = [lab.marker for lab in (user.lab_results or []) if lab.value]
            missing = [m for m in ("free_testosterone", "lh", "fsh") if m not in filled]

            def metric_dynamics(key: str) -> str:
                start_val = (profile.state_matrix or {}).get(key)
                end_val = getattr(checkins[-1], key, None) if checkins else None
                arrow = "→"
                if start_val and end_val:
                    diff = end_val - start_val
                    arrow = f"→ ({'+' if diff > 0 else ''}{diff})"
                return f"{CORE_METRICS_LABELS.get(key, key)}: {start_val or '—'} {arrow} {end_val or '—'}"

            lines = [
                "**Это твоя динамика за 90 дней.**\n"
                "Теперь ты видишь не ощущения, а систему.\n",
                f"Дата старта курса: {user.user_start_at.strftime('%d.%m.%Y') if user.user_start_at else '—'}",
                f"Точка А создана: {user.tracker_started_at.strftime('%d.%m.%Y') if user.tracker_started_at else '—'}",
                "",
                "**Динамика состояния:**",
            ]
            for key in CORE_METRICS_LABELS:
                lines.append(metric_dynamics(key))
            lines.append(f"\nВес: {profile.weight} → {checkins[-1].weight if checkins else '—'}")
            lines.append(f"Талия: {profile.waist} → {checkins[-1].waist if checkins else '—'}")
            lines.append("\n**Анализы на старте:**")
            for m in filled:
                lines.append(f"  • {LAB_MARKER_LABELS.get(m, m)}")
            if missing:
                lines.append("\n**Не хватает:**")
                for m in missing:
                    lines.append(f"  • {LAB_MARKER_LABELS.get(m, m)}")
            lines.append(f"\nНедельных check-in: {len(checkins)}")
            lines.append(f"\nСтартовый запрос: {profile.main_request}")
            return "\n".join(lines)

        report = _mock_report(mock_user)
        await send(bot, chat_id, "Отчёт 90 дней", report, parse_mode=ParseMode.MARKDOWN)

        lines = ["День 41 / 90 | Неделя 6\n"]
        for key, label in CORE_METRICS_LABELS.items():
            val = (mock_user.profile.state_matrix or {}).get(key)
            if val is not None:
                lines.append(f"{label}: {val}/10 (старт)")
        await send(bot, chat_id, "Моя динамика", "\n".join(lines))

        # --- Админ ---
        await send(
            bot,
            chat_id,
            "/import",
            "Пришли файл экспорта анкет из GetCourse — CSV или XLSX.\n\n"
            "Можно присылать каждый день: повторяющиеся email обновятся, "
            "новые добавятся.\n\n"
            "После импорта участник вводит email в боте — данные подтянутся из базы.",
        )
        await send(
            bot,
            chat_id,
            "Импорт — итог",
            "Импорт анкет завершён.\n\n"
            "Строк в файле: 15\n"
            "Новых записей: 3\n"
            "Обновлено: 12\n"
            "Полных анкет: 14\n"
            "Неполных: 1\n"
            "Без email: 0\n\n"
            "Участники могут вводить email в боте — данные подтянутся из кэша.",
        )

        await bot.send_message(
            chat_id,
            "✅ <b>Превью завершено</b> — все основные сообщения отправлены.",
            parse_mode=ParseMode.HTML,
        )
        print(f"Готово. Сообщения отправлены пользователю {chat_id}")
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
