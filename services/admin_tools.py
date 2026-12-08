"""Утилиты админ-панели."""

from __future__ import annotations

import html
from datetime import datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from constants import TRAINING_DAYS
from models import User
from services.cohort import (
    cohort_for_program_day,
    format_cohort_label,
    format_progress,
    get_program_day,
    get_tracking_day,
)
from services.tracker import TrackerService


async def build_users_report(session: AsyncSession) -> str:
    result = await session.execute(
        select(User)
        .options(selectinload(User.checkins), selectinload(User.lab_results))
        .where(User.point_a_created.is_(True))
        .order_by(User.cohort_week_start, User.email)
    )
    users = list(result.scalars().all())
    if not users:
        return "Нет зарегистрированных участников с точкой А."

    total = await session.scalar(select(func.count()).select_from(User).where(User.point_a_created.is_(True)))
    tracker = TrackerService(session)
    lines = [f"<b>Участники ({total})</b>\n"]
    for user in users:
        email = user.email or "—"
        tg = user.telegram_id
        progress = tracker.format_progress(user)
        cohort = format_cohort_label(user.cohort_week_start)
        checkins = len(user.checkins) if user.checkins else 0
        labs = len(user.lab_results) if user.lab_results else 0
        lines.append(
            f"• <code>{html.escape(email)}</code>\n"
            f"  TG: {tg} | {progress}\n"
            f"  {cohort} | check-in: {checkins} | анализы: {labs}"
        )
    return "\n".join(lines)


async def apply_program_day(
    session: AsyncSession,
    user: User,
    program_day: int,
) -> str:
    if not user.point_a_created:
        return "Сначала создай точку А через /start."

    cohort_start = cohort_for_program_day(program_day)
    user.cohort_week_start = cohort_start
    user.tracking_90_days_started_at = datetime.combine(
        cohort_start + timedelta(days=TRAINING_DAYS),
        time.min,
    )
    user.tracking_90_days_finished_at = None
    await session.commit()
    await session.refresh(user)

    tracker = TrackerService(session)
    return (
        f"⏩ Перемотка для <code>{html.escape(str(user.email or user.telegram_id))}</code>\n"
        f"День программы: {get_program_day(user)}\n"
        f"{tracker.format_progress(user)}\n"
        f"День трекинга: {get_tracking_day(user) or '—'}"
    )
