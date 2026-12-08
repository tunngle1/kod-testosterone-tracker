"""Импорт анкет GetCourse из CSV/XLSX (только для админов)."""

from __future__ import annotations

import html
import logging
import tempfile
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.utils.admin import is_admin
from services.questionnaire_import import format_import_report, import_questionnaires_from_file

logger = logging.getLogger(__name__)

router = Router()

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xlsm", ".xltx", ".xltm"}


@router.message(F.document)
async def import_document(message: Message, bot: Bot, session: AsyncSession) -> None:
    user_id = message.from_user.id if message.from_user else None
    if not is_admin(user_id):
        return

    document = message.document
    if not document or not document.file_name:
        return

    suffix = Path(document.file_name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        await message.answer("Нужен файл CSV или XLSX.")
        return

    progress = await message.answer("Загружаю и обрабатываю файл…")

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp_path = Path(tmp.name)

        await bot.download(document, destination=tmp_path)
        stats = await import_questionnaires_from_file(tmp_path, session)
        report = format_import_report(stats)
        await progress.edit_text(report)
    except ValueError as exc:
        logger.warning("Import validation error: %s", exc)
        await progress.edit_text(f"Не удалось прочитать файл.\n{html.escape(str(exc))}")
    except Exception:
        logger.exception("Import failed for admin %s", user_id)
        await progress.edit_text("Ошибка при импорте. Проверь формат файла и попробуй снова.")
    finally:
        if tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
