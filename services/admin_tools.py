"""Утилиты админ-панели."""

from __future__ import annotations

import html
from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from constants import TRAINING_DAYS
from models import QuestionnaireCache, User
from services.admin_store import is_admin
from services.cohort import (
    cohort_for_program_day,
    format_cohort_label,
    format_progress,
    get_program_day,
    get_tracking_day,
)
from services.tracker import TrackerService

WAITING_PREVIEW_LIMIT = 15


async def build_users_report(session: AsyncSession) -> str:
    users_result = await session.execute(
        select(User)
        .options(selectinload(User.checkins), selectinload(User.lab_results))
        .order_by(User.cohort_week_start, User.email)
    )
    all_users = list(users_result.scalars().all())

    cache_result = await session.execute(
        select(QuestionnaireCache).order_by(QuestionnaireCache.email)
    )
    cached_rows = list(cache_result.scalars().all())

    registered = [u for u in all_users if u.point_a_created]
    started_no_point_a = [
        u for u in all_users if not u.point_a_created and not is_admin(u.telegram_id)
    ]

    registered_emails = {(u.email or "").strip().lower() for u in registered if u.email}
    cached_by_email = {
        (c.email or "").strip().lower(): c for c in cached_rows if c.email
    }
    registered_without_email = sum(1 for u in registered if not u.email)
    total_all = len(registered_emails | set(cached_by_email.keys())) + registered_without_email
    cached_complete = sum(1 for c in cached_by_email.values() if c.is_complete)
    cached_incomplete = len(cached_by_email) - cached_complete
    waiting_cache = [
        c for email, c in cached_by_email.items() if email not in registered_emails
    ]

    tracker = TrackerService(session)
    lines = [
        "<b>👥 Участники — сводка</b>\n",
        f"Всего участников в базе: <b>{total_all}</b>",
        f"• Прошли регистрацию в боте (точка А): <b>{len(registered)}</b>",
        f"• Ещё не зашли в бот (анкета в базе): <b>{len(waiting_cache)}</b>",
        f"• Нажали /start без точки А: <b>{len(started_no_point_a)}</b>",
        f"• Анкет из GetCourse в базе: <b>{len(cached_by_email)}</b> "
        f"(полных: {cached_complete}, неполных: {cached_incomplete})",
    ]

    if registered:
        lines.append(f"\n<b>В боте с точкой А ({len(registered)}):</b>")
        for user in registered:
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
    else:
        lines.append("\nПока никто не завершил регистрацию в боте.")

    if waiting_cache:
        lines.append(f"\n<b>Ещё не зашли в бот ({len(waiting_cache)}):</b>")
        for c in waiting_cache[:WAITING_PREVIEW_LIMIT]:
            status_tag = "" if c.is_complete else " <i>(неполная анкета)</i>"
            lines.append(f"• <code>{html.escape(c.email)}</code>{status_tag}")
        if len(waiting_cache) > WAITING_PREVIEW_LIMIT:
            lines.append(
                f"<i>… и ещё {len(waiting_cache) - WAITING_PREVIEW_LIMIT} чел.</i>"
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
