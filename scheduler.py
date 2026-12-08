"""Планировщик напоминаний."""

from __future__ import annotations

import logging
from datetime import datetime

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from bot.utils.admin import menu_for
from bot.keyboards import lab_update_keyboard
from database import async_session
from models import User
from services.tracker import TrackerService

logger = logging.getLogger(__name__)


async def send_weekly_reminders(bot: Bot) -> None:
    async with async_session() as session:
        tracker = TrackerService(session)
        result = await session.execute(
            select(User).where(User.point_a_created.is_(True))
        )
        users = result.scalars().all()

        for user in users:
            if not await tracker.needs_weekly_checkin(user):
                continue
            try:
                if user.checkin_reminder_sent:
                    continue
                await bot.send_message(
                    user.telegram_id,
                    "Пора на недельный check-in.\n"
                    "Фиксируем состояние — смотрим динамику, не ощущения.",
                    reply_markup=menu_for(user.telegram_id),
                )
                user.last_checkin_reminder_at = datetime.utcnow()
                user.checkin_reminder_sent = True
            except Exception as exc:
                logger.warning("Reminder failed for %s: %s", user.telegram_id, exc)
        await session.commit()


async def send_checkin_followup(bot: Bot) -> None:
    """Второе напоминание, если check-in не заполнен."""
    async with async_session() as session:
        tracker = TrackerService(session)
        result = await session.execute(
            select(User).where(User.point_a_created.is_(True))
        )
        users = result.scalars().all()

        for user in users:
            if not user.checkin_reminder_sent:
                continue
            if not await tracker.needs_weekly_checkin(user):
                continue
            if user.last_checkin_reminder_at:
                days = (datetime.utcnow() - user.last_checkin_reminder_at).days
                if days < 2:
                    continue
            try:
                await bot.send_message(
                    user.telegram_id,
                    "Напоминание: недельный check-in ещё не заполнен.",
                    reply_markup=menu_for(user.telegram_id),
                )
                user.last_checkin_reminder_at = datetime.utcnow()
            except Exception as exc:
                logger.warning("Followup failed for %s: %s", user.telegram_id, exc)
        await session.commit()


async def send_lab_reminders(bot: Bot) -> None:
    async with async_session() as session:
        tracker = TrackerService(session)
        result = await session.execute(
            select(User).where(User.point_a_created.is_(True))
        )
        users = result.scalars().all()

        for user in users:
            reminder_type = tracker.should_send_lab_reminder(user)
            if not reminder_type:
                continue
            try:
                if reminder_type == "week3":
                    status = await tracker.get_lab_status(user)
                    text = tracker.format_lab_status(status)
                    await bot.send_message(user.telegram_id, text)
                elif reminder_type in ("day30", "day60"):
                    await bot.send_message(
                        user.telegram_id,
                        "Ты обновлял анализы после старта?",
                        reply_markup=lab_update_keyboard(),
                    )
                elif reminder_type == "day90":
                    report = await tracker.build_90_day_report(user)
                    await bot.send_message(user.telegram_id, report)
                    user.tracking_90_days_finished_at = datetime.utcnow()
            except Exception as exc:
                logger.warning("Lab reminder failed for %s: %s", user.telegram_id, exc)
        await session.commit()


def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="Europe/Moscow")
    scheduler.add_job(send_weekly_reminders, "cron", hour=10, minute=0, args=[bot])
    scheduler.add_job(send_checkin_followup, "cron", hour=18, minute=0, args=[bot])
    scheduler.add_job(send_lab_reminders, "cron", hour=11, minute=0, args=[bot])
    return scheduler
