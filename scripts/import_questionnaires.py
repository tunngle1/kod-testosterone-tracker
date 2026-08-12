"""
Одноразовый импорт анкет из GetCourse в кэш бота.

Без API (рекомендуется):
  1. GetCourse → экспорт результатов анкетирования → CSV или XLSX
  2. .venv\\Scripts\\python scripts\\import_questionnaires.py --file users.csv --dry-run
  3. .venv\\Scripts\\python scripts\\import_questionnaires.py --file users.csv

Или отправь файл боту (админ): /import

Через API (если лимит снят):
  .venv\\Scripts\\python scripts\\import_questionnaires.py --group 12345
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import settings
from database import async_session, init_db
from services.csv_import import show_csv_columns
from services.getcourse import GetCourseError, GetCourseRateLimitError, get_getcourse_client
from services.questionnaire_import import format_import_report, import_questionnaires_from_file
from services.webhook_store import WebhookStore


async def fetch_users(group_id: int | None) -> list[dict]:
    gc = get_getcourse_client()
    if group_id:
        print(f"Экспорт группы {group_id}...")
        return await gc.export_group_users(group_id)
    print("Экспорт всех active-пользователей (1 запрос)...")
    return await gc.export_users({"status": "active"})


async def run_api_import(*, group_id: int | None, dry_run: bool) -> None:
    gc = get_getcourse_client()
    try:
        users = await fetch_users(group_id)
    except GetCourseRateLimitError:
        print("\n❌ GetCourse API в лимите (903).")
        print("\nИспользуй ручной экспорт CSV/XLSX — API не нужен:\n")
        print("  .venv\\Scripts\\python scripts\\import_questionnaires.py --file users.csv")
        print("\nИли отправь файл боту: /import")
        return
    except GetCourseError as exc:
        print(f"\n❌ Ошибка GetCourse: {exc}")
        return

    print(f"Получено записей: {len(users)}")
    imported = updated = incomplete = no_email = 0

    async with async_session() as session:
        store = WebhookStore(session)
        for user in users:
            email = (user.get("email") or (user.get("fields") or {}).get("email") or "").strip().lower()
            if not email or "@" not in email:
                no_email += 1
                continue

            parsed = gc.parse_questionnaire(user)
            if not gc.is_questionnaire_complete(parsed):
                incomplete += 1
                continue

            if dry_run:
                imported += 1
                continue

            existing = await store.get_by_email(email)
            saved = await store.save_from_gc_export(user)
            if not saved:
                incomplete += 1
                continue
            if existing:
                updated += 1
            else:
                imported += 1

    print("\n--- Итог ---")
    if dry_run:
        print(f"Готовы к импорту: {imported}")
    else:
        print(f"Импортировано:     {imported}")
        print(f"Обновлено:         {updated}")
    print(f"Без email:         {no_email}")
    print(f"Анкета неполная:   {incomplete}")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Импорт анкет GetCourse в кэш бота")
    parser.add_argument("--group", type=int, default=None, help="ID группы (только через API)")
    parser.add_argument("--file", type=str, default=None, help="CSV, XLSX или JSON экспорт")
    parser.add_argument("--dry-run", action="store_true", help="Показать без записи в БД")
    parser.add_argument("--columns", action="store_true", help="Показать колонки CSV")
    args = parser.parse_args()

    data_file = Path(args.file) if args.file else None
    if data_file and not data_file.exists():
        print(f"Файл не найден: {data_file}")
        sys.exit(1)

    if args.columns:
        if not data_file:
            print("Укажи --file users.csv")
            sys.exit(1)
        show_csv_columns(data_file)
        return

    await init_db()

    if data_file:
        async with async_session() as session:
            stats = await import_questionnaires_from_file(
                data_file,
                session,
                dry_run=args.dry_run,
            )
        print(format_import_report(stats, dry_run=args.dry_run))
        return

    if settings.dev_mode:
        print("⚠ DEV_MODE=true — для API будет mock. Для реальных данных используй --file\n")

    group_id = args.group or settings.getcourse_course_id or None
    await run_api_import(group_id=group_id or None, dry_run=args.dry_run)


if __name__ == "__main__":
    asyncio.run(main())
