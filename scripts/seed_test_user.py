"""Создать тестового участника с анкетой и анализами."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import async_session, init_db
from services.test_data import TEST_EMAIL, TEST_LABS, TEST_USER, seed_test_labs_by_email
from services.webhook_store import WebhookStore
from sqlalchemy import delete
from models import QuestionnaireCache


async def main() -> None:
    await init_db()
    async with async_session() as session:
        await session.execute(
            delete(QuestionnaireCache).where(
                QuestionnaireCache.email == "test.tracker@kodtestosterona.ru"
            )
        )
        await session.commit()

        store = WebhookStore(session)
        cache = await store.save_questionnaire(TEST_USER)
        labs_count = await seed_test_labs_by_email(session, TEST_EMAIL)

        print("Тестовый пользователь создан.")
        print(f"Email:     {TEST_EMAIL}")
        print(f"Имя:       Дмитрий")
        print(f"Точка А:   {'готова' if cache.is_complete else 'неполная'}")
        print(f"Анализов:  {len(TEST_LABS)} в seed ({labs_count} записано в БД бота)")
        print()
        if labs_count == 0:
            print("Анализы: не загружены (has_fresh_labs=нет). Добавь через 🧪 Анализы в боте.")
        print("В Telegram-боте:")
        print("  /start")
        print(f"  {TEST_EMAIL}")


if __name__ == "__main__":
    asyncio.run(main())
