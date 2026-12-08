"""Синхронизация данных GetCourse → трекер."""

from __future__ import annotations

import html
import logging
from datetime import datetime, time, timedelta
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession

from constants import TRAINING_DAYS
from models import StartProfile, User
from services.cohort import monday_of_week
from services.getcourse import (
    GetCourseError,
    GetCourseNetworkError,
    GetCourseRateLimitError,
    get_getcourse_client,
)
from services.test_data import TEST_SEED_LABS_ON_REGISTER, is_test_email, seed_test_labs
from services.tracker import TrackerService
from services.webhook_store import WebhookStore

logger = logging.getLogger(__name__)


class SyncResult(str, Enum):
    SUCCESS = "success"
    NO_QUESTIONNAIRE = "no_questionnaire"
    SYNC_FAILED = "sync_failed"
    ALREADY_SYNCED = "already_synced"
    FROM_CACHE = "from_cache"


class SyncService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.gc = get_getcourse_client()
        self.tracker = TrackerService(session)

    async def sync_user(
        self,
        user: User,
        email: str | None = None,
        *,
        force: bool = False,
    ) -> tuple[SyncResult, str]:
        if user.point_a_created and user.profile and not force:
            return SyncResult.ALREADY_SYNCED, "Точка А уже создана."

        lookup_email = (email or user.email or "").strip().lower()
        if not lookup_email:
            return SyncResult.NO_QUESTIONNAIRE, (
                "Укажи email, который использовал при регистрации в GetCourse."
            )

        gc_user: dict | None = None
        from_cache = False

        webhook_store = WebhookStore(self.session)
        cached = await webhook_store.get_by_email(lookup_email)

        if cached and cached.is_complete and cached.gc_user:
            gc_user = cached.gc_user
            from_cache = True
            logger.info("Using cached questionnaire for %s", lookup_email)
        else:
            try:
                gc_user = await self.gc.export_user_by_email(lookup_email)
            except (GetCourseRateLimitError, GetCourseNetworkError, GetCourseError) as exc:
                if cached and cached.gc_user:
                    gc_user = cached.gc_user
                    from_cache = True
                    logger.info("API failed (%s), using cache for %s", type(exc).__name__, lookup_email)
                elif isinstance(exc, GetCourseRateLimitError):
                    return SyncResult.SYNC_FAILED, html.escape(str(exc))
                elif isinstance(exc, GetCourseNetworkError):
                    return SyncResult.SYNC_FAILED, (
                        f"{html.escape(str(exc))}\n"
                        "Если анкета уже заполнена — данные могут быть в кэше после webhook/импорта."
                    )
                else:
                    return SyncResult.SYNC_FAILED, (
                        f"Не удалось получить данные из GetCourse.\n{html.escape(str(exc))}\n"
                        "Попробуй позже или напиши в поддержку."
                    )

        if not gc_user:
            return SyncResult.NO_QUESTIONNAIRE, (
                "Я не вижу заполненную стартовую анкету.\n"
                "Заполни её в GetCourse после первого урока. "
                "Без неё трекер не сможет зафиксировать точку А."
            )

        parsed = self.gc.parse_questionnaire(gc_user)
        if not self.gc.is_questionnaire_complete(parsed):
            return SyncResult.NO_QUESTIONNAIRE, (
                "Сначала заполни стартовую анкету.\n"
                "Без точки А мы не увидим динамику."
            )

        dates = parsed["dates"]
        profile_data = parsed["profile"]
        start_date = self.gc.resolve_start_date(dates)
        questionnaire_at = dates.get("start_questionnaire_submitted_at") or datetime.utcnow()

        user.email = (parsed.get("email") or lookup_email).strip().lower()
        user.getcourse_user_id = parsed.get("getcourse_user_id")
        user.user_start_at = start_date
        user.lesson_1_completed_at = dates.get("lesson_1_completed_at")
        user.start_questionnaire_submitted_at = dates.get("start_questionnaire_submitted_at")
        user.cohort_week_start = monday_of_week(questionnaire_at)
        user.tracker_started_at = datetime.utcnow()
        user.tracking_90_days_started_at = datetime.combine(
            user.cohort_week_start + timedelta(days=TRAINING_DAYS),
            time.min,
        )
        user.point_a_created = True
        user.current_lesson = max(user.current_lesson, 1)

        if user.profile:
            profile = user.profile
            for key, val in profile_data.items():
                if key in ("state_matrix", "destruction_factors"):
                    setattr(profile, key, val)
                elif hasattr(profile, key):
                    setattr(profile, key, val)
            profile.raw_getcourse_data = parsed["raw"]
            profile.synced_at = datetime.utcnow()
        else:
            profile = StartProfile(
                user_id=user.id,
                name=profile_data.get("name"),
                age=profile_data.get("age"),
                city=profile_data.get("city"),
                height=profile_data.get("height"),
                weight=profile_data.get("weight"),
                waist=profile_data.get("waist"),
                job=profile_data.get("job"),
                main_request=profile_data.get("main_request"),
                goal_3_months=profile_data.get("goal_3_months"),
                has_trt=profile_data.get("has_trt"),
                has_fresh_labs=profile_data.get("has_fresh_labs"),
                weakest_area=profile_data.get("weakest_area"),
                state_matrix=profile_data.get("state_matrix", {}),
                destruction_factors=profile_data.get("destruction_factors", []),
                raw_getcourse_data=parsed["raw"],
            )
            self.session.add(profile)

        await self.session.commit()
        await self.session.refresh(user)

        if is_test_email(user.email or lookup_email) and TEST_SEED_LABS_ON_REGISTER:
            await seed_test_labs(self.session, user.id)

        user = await self.tracker.get_user_by_telegram(user.telegram_id)
        assert user and user.profile
        return SyncResult.SUCCESS, self.tracker.format_point_a(user.profile)

    async def refresh_user(self, user: User) -> tuple[SyncResult, str]:
        if not user.email:
            return SyncResult.SYNC_FAILED, "Email не указан."
        return await self.sync_user(user, user.email.strip().lower(), force=True)
