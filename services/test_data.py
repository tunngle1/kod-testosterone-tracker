"""Тестовые данные для разработки."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from models import LabResult, User

TEST_EMAIL = "test2.tracker@kodtestosterona.ru"
TEST_SEED_LABS_ON_REGISTER = False

# Стартовые анализы (январь 2026)
TEST_LABS = [
    {
        "marker": "total_testosterone",
        "value": "12.4",
        "units": "нмоль/л",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
        "comment": "Сдал до старта курса",
    },
    {
        "marker": "free_testosterone",
        "value": "0.28",
        "units": "нмоль/л",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    {
        "marker": "shbg",
        "value": "38",
        "units": "нмоль/л",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    {
        "marker": "lh",
        "value": "4.2",
        "units": "мМЕ/мл",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    {
        "marker": "fsh",
        "value": "3.8",
        "units": "мМЕ/мл",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    {
        "marker": "estradiol",
        "value": "28",
        "units": "пмоль/л",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    {
        "marker": "prolactin",
        "value": "320",
        "units": "мМЕ/л",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    {
        "marker": "tsh",
        "value": "2.1",
        "units": "мМЕ/л",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    {
        "marker": "free_t4",
        "value": "14.5",
        "units": "пмоль/л",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    {
        "marker": "glucose",
        "value": "5.4",
        "units": "ммоль/л",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    {
        "marker": "insulin",
        "value": "9.2",
        "units": "мкЕ/мл",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    {
        "marker": "lipid_profile",
        "value": "4.8/1.1/1.3",
        "units": "ммоль/л",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
        "comment": "Хол/ЛПНП/ЛПВП",
    },
    {
        "marker": "vitamin_d",
        "value": "28",
        "units": "нг/мл",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    {
        "marker": "ferritin",
        "value": "145",
        "units": "мкг/л",
        "test_date": "2026-01-08",
        "laboratory": "Инвитро",
    },
    # Повтор через месяц (февраль 2026) — для динамики
    {
        "marker": "total_testosterone",
        "value": "15.1",
        "units": "нмоль/л",
        "test_date": "2026-02-10",
        "laboratory": "Инвитро",
        "comment": "Контроль через месяц",
    },
    {
        "marker": "free_testosterone",
        "value": "0.35",
        "units": "нмоль/л",
        "test_date": "2026-02-10",
        "laboratory": "Инвитро",
    },
    {
        "marker": "shbg",
        "value": "35",
        "units": "нмоль/л",
        "test_date": "2026-02-10",
        "laboratory": "Инвитро",
    },
    {
        "marker": "vitamin_d",
        "value": "42",
        "units": "нг/мл",
        "test_date": "2026-02-10",
        "laboratory": "Инвитро",
    },
]

TEST_USER = {
    "email": TEST_EMAIL,
    "first_name": "Дмитрий",
    "getcourse_user_id": "999002",
    "course_start_date": "2026-02-01",
    "lesson_1_completed": "2026-02-05",
    "questionnaire_submitted": "2026-02-05",
    "age": "42",
    "city": "Санкт-Петербург",
    "height": "182",
    "weight": "88",
    "waist": "92",
    "job": "Инженер",
    "main_request": "Поднять тестостерон и сон",
    "goal_3_months": "Наладить сон, сбросить 5 кг, сдать анализы дважды",
    "has_trt": "нет",
    "has_fresh_labs": "нет",
    "weakest_area": "Либидо и восстановление",
    "metric_sleep": "5",
    "metric_energy": "6",
    "metric_libido": "3",
    "metric_morning_erection": "4",
    "metric_recovery": "4",
    "metric_stress": "6",
    "metric_motivation": "6",
    "metric_mood": "6",
    "metric_concentration": "7",
    "factor_alcohol": "1",
    "factor_work_overload": "1",
}


def _parse_lab_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None


async def seed_test_labs(session: AsyncSession, user_id: int, *, replace: bool = True) -> int:
    if replace:
        await session.execute(delete(LabResult).where(LabResult.user_id == user_id))

    count = 0
    for lab in TEST_LABS:
        session.add(
            LabResult(
                user_id=user_id,
                marker=lab["marker"],
                value=lab.get("value"),
                units=lab.get("units"),
                test_date=_parse_lab_date(lab.get("test_date")),
                laboratory=lab.get("laboratory"),
                comment=lab.get("comment"),
                source="seed",
            )
        )
        count += 1

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user:
        user.labs_uploaded = True

    await session.commit()
    return count


async def seed_test_labs_by_email(session: AsyncSession, email: str) -> int:
    result = await session.execute(select(User).where(User.email == email.strip().lower()))
    user = result.scalar_one_or_none()
    if not user:
        return 0
    return await seed_test_labs(session, user.id)


def is_test_email(email: str) -> bool:
    return email.strip().lower() == TEST_EMAIL
