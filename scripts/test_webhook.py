"""Локальный тест webhook анкеты."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import settings

SAMPLE = {
    "email": "test@example.com",
    "first_name": "Иван",
    "course_start_date": "2026-01-15",
    "questionnaire_submitted": "2026-01-20",
    "age": "35",
    "weight": "92",
    "waist": "98",
    "main_request": "Вернуть энергию",
    "metric_sleep": "4",
    "metric_energy": "5",
    "metric_libido": "4",
    "metric_morning_erection": "3",
    "metric_recovery": "4",
    "metric_stress": "7",
    "metric_motivation": "5",
}


async def main() -> None:
    url = f"http://127.0.0.1:{settings.webhook_port}/webhook/getcourse/questionnaire"
    params = {"secret": settings.webhook_secret} if settings.webhook_secret else {}

    async with aiohttp.ClientSession() as session:
        async with session.post(url, params=params, json=SAMPLE) as resp:
            print(resp.status, await resp.json())


if __name__ == "__main__":
    asyncio.run(main())
