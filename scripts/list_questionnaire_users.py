"""
Список участников с заполненной анкетой в GetCourse.

  .venv\\Scripts\\python scripts\\list_questionnaire_users.py
  .venv\\Scripts\\python scripts\\list_questionnaire_users.py --group 12345
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import settings
from services.getcourse import get_getcourse_client


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--group", type=int, default=None, help="ID группы GetCourse (курс)")
    args = parser.parse_args()

    group_id = args.group or settings.getcourse_course_id or None
    gc = get_getcourse_client()

    print("Экспорт пользователей из GetCourse...")
    if group_id:
        print(f"Фильтр: группа {group_id}")
    else:
        print("Фильтр: все active-пользователи (может занять 1–3 мин)")

    users = await gc.list_questionnaire_users(group_id=group_id or None)
    print(f"\nНайдено с заполненной анкетой: {len(users)}\n")

    if not users:
        print("Возможные причины:")
        print("- поля анкеты в GetCourse не совпадают с constants.py")
        print("- анкета сохраняется не в доп. поля пользователя")
        print("- у участников ещё нет ≥5 показателей + вес/запрос")
        return

    for u in users:
        email = u.get("email") or "—"
        name = u.get("name") or "—"
        qdate = u.get("questionnaire_at")
        qdate_str = qdate.strftime("%d.%m.%Y") if qdate else "—"
        print(f"{email:<35} {name:<20} анкета: {qdate_str}")


if __name__ == "__main__":
    asyncio.run(main())
