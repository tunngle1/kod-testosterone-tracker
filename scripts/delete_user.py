"""
Удаление тестового пользователя из базы бота.

Примеры:
  .venv\\Scripts\\python scripts\\delete_user.py list
  .venv\\Scripts\\python scripts\\delete_user.py email test@example.com
  .venv\\Scripts\\python scripts\\delete_user.py labs email test@example.com
  .venv\\Scripts\\python scripts\\delete_user.py telegram 123456789
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import delete, select

from database import async_session
from models import LabResult, StartProfile, User, WeeklyCheckin


async def list_users() -> None:
    async with async_session() as session:
        result = await session.execute(select(User).order_by(User.id))
        users = result.scalars().all()
        if not users:
            print("База пустая.")
            return
        print(f"{'ID':<4} {'Telegram ID':<14} {'Email':<30} {'Точка А'}")
        print("-" * 60)
        for u in users:
            print(
                f"{u.id:<4} {u.telegram_id:<14} {(u.email or '—'):<30} "
                f"{'да' if u.point_a_created else 'нет'}"
            )


async def delete_user(*, email: str | None = None, telegram_id: int | None = None) -> None:
    async with async_session() as session:
        if email:
            result = await session.execute(select(User).where(User.email == email))
        elif telegram_id is not None:
            result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        else:
            print("Укажи email или telegram_id.")
            return

        user = result.scalar_one_or_none()
        if not user:
            print("Пользователь не найден.")
            return

        uid = user.id
        label = user.email or user.telegram_id
        await session.execute(delete(LabResult).where(LabResult.user_id == uid))
        await session.execute(delete(WeeklyCheckin).where(WeeklyCheckin.user_id == uid))
        await session.execute(delete(StartProfile).where(StartProfile.user_id == uid))
        await session.execute(delete(User).where(User.id == uid))
        await session.commit()
        print(f"Удалён: {label} (id={uid})")
        print("Участник сможет зарегистрироваться заново через /start.")


async def delete_labs(*, email: str | None = None, telegram_id: int | None = None) -> None:
    async with async_session() as session:
        if email:
            result = await session.execute(
                select(User).where(User.email == email.strip().lower())
            )
        elif telegram_id is not None:
            result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        else:
            print("Укажи email или telegram_id.")
            return

        user = result.scalar_one_or_none()
        if not user:
            print("Пользователь не найден.")
            return

        labs = await session.execute(delete(LabResult).where(LabResult.user_id == user.id))
        user.labs_uploaded = False
        await session.commit()
        label = user.email or user.telegram_id
        print(f"Анализы удалены у: {label} ({labs.rowcount or 0} записей)")


async def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        return

    cmd = sys.argv[1].lower()
    if cmd == "list":
        await list_users()
    elif cmd == "labs" and len(sys.argv) >= 4:
        sub = sys.argv[2].lower()
        if sub == "email":
            await delete_labs(email=sys.argv[3].strip())
        elif sub == "telegram":
            await delete_labs(telegram_id=int(sys.argv[3]))
        else:
            print(__doc__)
    elif cmd == "email" and len(sys.argv) >= 3:
        await delete_user(email=sys.argv[2].strip())
    elif cmd == "telegram" and len(sys.argv) >= 3:
        await delete_user(telegram_id=int(sys.argv[2]))
    else:
        print(__doc__)


if __name__ == "__main__":
    asyncio.run(main())
