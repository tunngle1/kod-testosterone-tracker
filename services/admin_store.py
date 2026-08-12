"""Хранение дополнительных админов (главные — только в ADMIN_TELEGRAM_IDS)."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models.entities import BotAdmin

_db_admin_ids: set[int] = set()


def is_super_admin(telegram_id: int | None) -> bool:
    if telegram_id is None:
        return False
    return telegram_id in settings.admin_telegram_ids


def is_admin(telegram_id: int | None) -> bool:
    if telegram_id is None:
        return False
    return is_super_admin(telegram_id) or telegram_id in _db_admin_ids


async def refresh_admin_cache(session: AsyncSession) -> None:
    global _db_admin_ids
    result = await session.execute(select(BotAdmin.telegram_id))
    _db_admin_ids = {row[0] for row in result.all()}


async def list_db_admins(session: AsyncSession) -> list[BotAdmin]:
    result = await session.execute(select(BotAdmin).order_by(BotAdmin.created_at))
    return list(result.scalars().all())


async def add_bot_admin(
    session: AsyncSession,
    telegram_id: int,
    added_by: int,
) -> tuple[bool, str]:
    if is_super_admin(telegram_id):
        return False, "Этот пользователь уже главный админ."
    if telegram_id in _db_admin_ids:
        return False, "У этого пользователя уже есть права админа."
    session.add(BotAdmin(telegram_id=telegram_id, added_by=added_by))
    await session.commit()
    _db_admin_ids.add(telegram_id)
    return True, f"✅ Админ добавлен: <code>{telegram_id}</code>"


async def remove_bot_admin(session: AsyncSession, telegram_id: int) -> tuple[bool, str]:
    if is_super_admin(telegram_id):
        return False, "Главных админов из .env нельзя удалить через бота."
    if telegram_id not in _db_admin_ids:
        return False, "Этого админа нет в списке."
    await session.execute(delete(BotAdmin).where(BotAdmin.telegram_id == telegram_id))
    await session.commit()
    _db_admin_ids.discard(telegram_id)
    return True, f"✅ Админ удалён: <code>{telegram_id}</code>"


async def format_admins_report(session: AsyncSession) -> str:
    lines = ["<b>🛡️ Админы бота</b>\n"]
    if settings.admin_telegram_ids:
        lines.append("<b>Главные</b> (из .env, нельзя удалить через бота):")
        for tg_id in settings.admin_telegram_ids:
            lines.append(f"• <code>{tg_id}</code>")
    else:
        lines.append("⚠️ ADMIN_TELEGRAM_IDS не задан — добавь хотя бы одного главного админа в .env")

    db_admins = await list_db_admins(session)
    lines.append("\n<b>Добавленные через бота:</b>")
    if db_admins:
        for admin in db_admins:
            lines.append(f"• <code>{admin.telegram_id}</code>")
    else:
        lines.append("— пока никого —")
    return "\n".join(lines)
