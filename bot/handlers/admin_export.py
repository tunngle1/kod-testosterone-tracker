"""Экспорт Excel для тренера (только админ)."""

from __future__ import annotations

import tempfile
from datetime import datetime
from pathlib import Path

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.utils.admin import is_admin
from services.export import build_export_workbook

router = Router()


@router.message(Command("export"))
async def cmd_export(message: Message, session: AsyncSession) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        return

    progress = await message.answer("Формирую Excel…")
    try:
        data = await build_export_workbook(session)
        filename = f"tracker_export_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
        await progress.delete()
        await message.answer_document(
            BufferedInputFile(data, filename=filename),
            caption="Экспорт: участники, точка А, check-in, анализы.",
        )
    except Exception:
        await progress.edit_text("Не удалось сформировать экспорт. Попробуй позже.")
