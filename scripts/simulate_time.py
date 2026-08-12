"""
Перемотка времени для тестирования напоминаний бота.

Примеры:
  .venv\\Scripts\\python scripts\\simulate_time.py list
  .venv\\Scripts\\python scripts\\simulate_time.py telegram 8038300449 --program-day 51 --send
  .venv\\Scripts\\python scripts\\simulate_time.py telegram 8038300449 --training-day 21
  .venv\\Scripts\\python scripts\\simulate_time.py telegram 8038300449 --tracking-day 30 --send
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from bot.keyboards import lab_update_keyboard, main_menu
from config import settings
from constants import TRAINING_DAYS
from database import async_session
from models import LabResult, User, WeeklyCheckin
from services.cohort import cohort_for_program_day, format_progress, get_program_day, get_tracking_day
from services.tracker import TrackerService


def _shift_dt(dt: datetime | None, delta: timedelta) -> datetime | None:
    if dt is None:
        return None
    return dt - delta


def _resolve_program_day(args) -> int:
    if args.program_day:
        return args.program_day
    if args.training_day:
        return args.training_day
    if args.tracking_day:
        return TRAINING_DAYS + args.tracking_day
    if args.day:
        return TRAINING_DAYS + args.day
    return TRAINING_DAYS + 30


async def list_users() -> None:
    async with async_session() as session:
        result = await session.execute(select(User).order_by(User.id))
        users = result.scalars().all()
        if not users:
            print("База пустая.")
            return
        print(f"{'ID':<4} {'Telegram ID':<14} {'Email':<28} {'Прогресс'}")
        print("-" * 75)
        tracker = TrackerService(session)
        for user in users:
            print(
                f"{user.id:<4} {user.telegram_id:<14} {(user.email or '—'):<28} "
                f"{tracker.format_progress(user)}"
            )


async def _load_user(session, *, telegram_id: int | None, email: str | None) -> User | None:
    query = (
        select(User)
        .options(
            selectinload(User.profile),
            selectinload(User.checkins),
            selectinload(User.lab_results),
        )
    )
    if telegram_id is not None:
        query = query.where(User.telegram_id == telegram_id)
    elif email:
        query = query.where(User.email == email.strip().lower())
    else:
        return None
    result = await session.execute(query)
    return result.scalar_one_or_none()


async def simulate_day(
    *,
    telegram_id: int | None = None,
    email: str | None = None,
    program_day: int = TRAINING_DAYS + 30,
    send: bool = False,
    dry_run: bool = False,
) -> None:
    async with async_session() as session:
        user = await _load_user(session, telegram_id=telegram_id, email=email)
        if not user:
            print("Пользователь не найден.")
            return
        if not user.point_a_created:
            print("У пользователя нет точки А — сначала пройди онбординг в боте.")
            return

        tracker = TrackerService(session)
        before = tracker.format_progress(user)
        cohort_start = cohort_for_program_day(program_day)
        delta = timedelta(days=program_day - 1)

        print(f"Пользователь: {user.email or user.telegram_id}")
        print(f"Сейчас: {before}")
        print(f"Цель: день программы {program_day} (когорта с {cohort_start.isoformat()})")

        if not dry_run:
            user.cohort_week_start = cohort_start
            user.tracking_90_days_started_at = datetime.combine(
                cohort_start + timedelta(days=TRAINING_DAYS),
                time.min,
            )
            user.tracking_90_days_finished_at = None
            user.last_weekly_checkin_at = datetime.utcnow() - timedelta(days=8)
            user.checkin_reminder_sent = False
            user.last_checkin_reminder_at = None

            for checkin in user.checkins:
                checkin.created_at = _shift_dt(checkin.created_at, delta) or datetime.combine(
                    cohort_start, time.min
                )

            labs = await session.execute(
                select(LabResult).where(LabResult.user_id == user.id)
            )
            anchor = datetime.combine(cohort_start, time.min)
            for lab in labs.scalars().all():
                lab.test_date = _shift_dt(lab.test_date, delta) or anchor
                lab.created_at = _shift_dt(lab.created_at, delta) or anchor

            await session.commit()
            await session.refresh(user)

        after_progress = tracker.format_progress(user)
        week = tracker.get_week_number(user)
        lab_reminder = tracker.should_send_lab_reminder(user)
        needs_checkin = tracker.needs_weekly_checkin(user)

        print(f"\nПосле перемотки: {after_progress}")
        print(f"  День программы: {get_program_day(user)}")
        print(f"  День трекинга: {get_tracking_day(user) or '—'}")
        print(f"  Неделя: {week}")
        print(f"  Нужен weekly check-in: {'да' if needs_checkin else 'нет'}")
        print(f"  Напоминание по анализам: {lab_reminder or 'нет'}")

        if not send:
            print("\nЧтобы бот отправил сообщения как по расписанию, добавь --send")
            return

        if dry_run:
            print("\n--send игнорируется в dry-run.")
            return

        if not settings.bot_token:
            print("BOT_TOKEN не задан в .env")
            return

        bot = Bot(token=settings.bot_token)
        try:
            sent: list[str] = []

            if needs_checkin and not user.checkin_reminder_sent:
                await bot.send_message(
                    user.telegram_id,
                    "Пора на недельный check-in.\n"
                    "Фиксируем состояние — смотрим динамику, не ощущения.",
                    reply_markup=main_menu(),
                )
                user.last_checkin_reminder_at = datetime.utcnow()
                user.checkin_reminder_sent = True
                sent.append("weekly check-in")

            if lab_reminder == "week3":
                status = await tracker.get_lab_status(user)
                text = tracker.format_lab_status(status)
                await bot.send_message(user.telegram_id, text, parse_mode="Markdown")
                sent.append("статус анализов (21 день обучения)")
            elif lab_reminder in ("day30", "day60"):
                await bot.send_message(
                    user.telegram_id,
                    "Ты обновлял анализы после старта?",
                    reply_markup=lab_update_keyboard(),
                )
                sent.append(f"вопрос об анализах ({lab_reminder})")
            elif lab_reminder == "day90":
                report = await tracker.build_90_day_report(user)
                await bot.send_message(user.telegram_id, report, parse_mode="Markdown")
                user.tracking_90_days_finished_at = datetime.utcnow()
                sent.append("отчёт 90 дней")

            await session.commit()

            if sent:
                print("\nОтправлено в Telegram:")
                for item in sent:
                    print(f"  • {item}")
            else:
                print("\nСейчас нет сообщений для отправки по правилам планировщика.")
        finally:
            await bot.session.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Перемотка времени трекера (когорты)")
    parser.add_argument("mode", choices=["list", "telegram", "email"])
    parser.add_argument("value", nargs="?", help="Telegram ID или email")
    parser.add_argument("--program-day", type=int, help="День программы (1..111)")
    parser.add_argument("--training-day", type=int, help="День обучения (1..21)")
    parser.add_argument("--tracking-day", type=int, help="День трекинга (1..90)")
    parser.add_argument(
        "--day",
        type=int,
        help="Устар.: день трекинга (эквивалент --tracking-day)",
    )
    parser.add_argument("--send", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.mode == "list":
        asyncio.run(list_users())
        return

    if not args.value:
        parser.error("Укажи telegram ID или email")

    telegram_id = int(args.value) if args.mode == "telegram" else None
    email = args.value if args.mode == "email" else None

    asyncio.run(
        simulate_day(
            telegram_id=telegram_id,
            email=email,
            program_day=_resolve_program_day(args),
            send=args.send,
            dry_run=args.dry_run,
        )
    )


if __name__ == "__main__":
    main()
