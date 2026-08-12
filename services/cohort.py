"""Когорты по неделям (старт в понедельник) и фазы программы."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from constants import TRACKING_DAYS, TRAINING_DAYS

MSK = ZoneInfo("Europe/Moscow")


def to_msk(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=ZoneInfo("UTC")).astimezone(MSK)
    return dt.astimezone(MSK)


def monday_of_week(dt: datetime) -> date:
    """Понедельник недели, в которую попадает дата (по Москве)."""
    d = to_msk(dt).date()
    return d - timedelta(days=d.weekday())


def today_msk() -> date:
    return datetime.now(MSK).date()


def resolve_cohort_week_start(user) -> date | None:
    if getattr(user, "cohort_week_start", None):
        return user.cohort_week_start
    anchor = (
        user.start_questionnaire_submitted_at
        or user.tracker_started_at
        or user.user_start_at
    )
    if anchor:
        return monday_of_week(anchor)
    return None


def get_program_day(user, *, on_date: date | None = None) -> int | None:
    start = resolve_cohort_week_start(user)
    if not start:
        return None
    on_date = on_date or today_msk()
    return max(1, (on_date - start).days + 1)


def get_phase_info(user, *, on_date: date | None = None) -> tuple[str, int, int] | None:
    """
    (phase, current_day, total_days)
    phase: 'training' | 'tracking'
    """
    program_day = get_program_day(user, on_date=on_date)
    if program_day is None:
        return None
    if program_day <= TRAINING_DAYS:
        return ("training", program_day, TRAINING_DAYS)
    tracking_day = program_day - TRAINING_DAYS
    return ("tracking", min(tracking_day, TRACKING_DAYS), TRACKING_DAYS)


def get_tracking_day(user, *, on_date: date | None = None) -> int | None:
    info = get_phase_info(user, on_date=on_date)
    if not info or info[0] != "tracking":
        return None
    return info[1]


def get_week_number(user, *, on_date: date | None = None) -> int:
    program_day = get_program_day(user, on_date=on_date)
    if not program_day:
        return 0
    return (program_day - 1) // 7 + 1


def format_progress(user, *, on_date: date | None = None) -> str:
    info = get_phase_info(user, on_date=on_date)
    if not info:
        return "—"
    phase, current, total = info
    if phase == "training":
        return f"{current}/{total} — обучение"
    return f"{current}/{total} — трекинг"


def format_cohort_label(week_start: date | None) -> str:
    if not week_start:
        return "—"
    return f"группа от {week_start.strftime('%d.%m.%Y')}"


def is_in_training_period(user, *, on_date: date | None = None) -> bool:
    program_day = get_program_day(user, on_date=on_date)
    if program_day is None:
        return True
    return program_day <= TRAINING_DAYS


def cohort_for_program_day(program_day: int, reference: date | None = None) -> date:
    """Дата якоря когорты, чтобы на reference был заданный program_day (для тестов)."""
    reference = reference or today_msk()
    return reference - timedelta(days=program_day - 1)


def infer_lab_batch(user) -> str:
    tracking_day = get_tracking_day(user)
    if tracking_day is None:
        return "start"
    if tracking_day < 30:
        return "start"
    if tracking_day < 60:
        return "tracking_30"
    if tracking_day < 90:
        return "tracking_60"
    return "tracking_90"
