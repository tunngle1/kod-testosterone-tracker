"""Импорт анкет из CSV/XLSX в кэш бота."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from services.csv_import import load_users_from_file
from services.getcourse import GetCourseClient
from services.webhook_store import WebhookStore


@dataclass
class ImportStats:
    total_rows: int = 0
    imported: int = 0
    updated: int = 0
    no_email: int = 0
    incomplete: int = 0
    complete: int = 0
    emails: list[str] = field(default_factory=list)


async def import_questionnaires_from_file(
    path: Path,
    session: AsyncSession,
    *,
    dry_run: bool = False,
) -> ImportStats:
    users = load_users_from_file(path)
    store = WebhookStore(session)
    gc = GetCourseClient()
    stats = ImportStats(total_rows=len(users))
    seen_emails: set[str] = set()

    for user in users:
        email = (
            user.get("email")
            or (user.get("fields") or {}).get("email")
            or ""
        ).strip().lower()
        if not email or "@" not in email:
            stats.no_email += 1
            continue

        parsed = gc.parse_questionnaire(user)
        is_complete = gc.is_questionnaire_complete(parsed)
        if not is_complete:
            stats.incomplete += 1
        else:
            stats.complete += 1

        if dry_run:
            if email not in seen_emails:
                stats.emails.append(email)
                seen_emails.add(email)
                stats.imported += 1
            continue

        existing = await store.get_by_email(email)
        cache = await store.upsert_gc_user(
            user,
            source="file_import",
            original_filename=path.name,
        )
        if not cache:
            stats.no_email += 1
            continue

        if email not in seen_emails:
            seen_emails.add(email)
            if existing:
                stats.updated += 1
            else:
                stats.imported += 1
        else:
            stats.updated += 1

    return stats


def format_import_report(stats: ImportStats, *, dry_run: bool = False) -> str:
    lines = [
        "Импорт анкет завершён." if not dry_run else "Проверка файла (без записи в БД):",
        "",
        f"Строк в файле: {stats.total_rows}",
    ]
    if dry_run:
        lines.append(f"Готовы к импорту (уник. email): {stats.imported}")
    else:
        lines.append(f"Новых записей: {stats.imported}")
        lines.append(f"Обновлено: {stats.updated}")
    lines.extend(
        [
            f"Полных анкет: {stats.complete}",
            f"Неполных (сохранены, но /start не пройдёт): {stats.incomplete}",
            f"Без email: {stats.no_email}",
        ]
    )
    if stats.complete == 0 and stats.total_rows > stats.no_email:
        lines.append("")
        lines.append(
            "Колонки файла, возможно, не совпадают с constants.py. "
            "Проверь: scripts/import_questionnaires.py --file файл.csv --columns"
        )
    elif not dry_run and (stats.imported or stats.updated):
        lines.append("")
        lines.append("Участники могут вводить email в боте — данные подтянутся из кэша.")
    return "\n".join(lines)
