"""Проставить cohort_week_start существующим пользователям."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import select

from database import async_session
from models import User
from services.cohort import monday_of_week, resolve_cohort_week_start


async def main() -> None:
    async with async_session() as session:
        result = await session.execute(select(User))
        users = result.scalars().all()
        updated = 0
        for user in users:
            if user.cohort_week_start:
                continue
            anchor = (
                user.start_questionnaire_submitted_at
                or user.tracker_started_at
                or user.user_start_at
            )
            if not anchor:
                continue
            user.cohort_week_start = monday_of_week(anchor)
            updated += 1
        await session.commit()
        print(f"Обновлено пользователей: {updated}")


if __name__ == "__main__":
    asyncio.run(main())
