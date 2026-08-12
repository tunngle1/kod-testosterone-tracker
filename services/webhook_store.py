"""Приём и хранение анкет из webhook GetCourse."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from constants import GETCOURSE_FACTOR_MAP, GETCOURSE_FIELD_MAP, GETCOURSE_METRIC_MAP
from models import QuestionnaireCache
from services.getcourse import GetCourseClient

logger = logging.getLogger(__name__)


def _normalize_key(key: str) -> str:
    return key.strip().lower().replace("-", "_")


def flatten_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Разворачивает вложенные user/fields из JSON webhook."""
    flat = dict(data)
    for nested_key in ("user", "object", "fields"):
        nested = data.get(nested_key)
        if isinstance(nested, dict):
            flat.update(nested)
    return flat


def build_gc_user_from_webhook(data: dict[str, Any]) -> dict[str, Any]:
    """Приводит payload webhook к формату export GetCourse."""
    flat = flatten_payload(data)
    fields: dict[str, Any] = {}

    for _tracker_key, gc_key in GETCOURSE_FIELD_MAP.items():
        if gc_key in flat and flat[gc_key] not in (None, ""):
            fields[gc_key] = flat[gc_key]

    for _metric, gc_key in GETCOURSE_METRIC_MAP.items():
        if gc_key in flat and flat[gc_key] not in (None, ""):
            fields[gc_key] = flat[gc_key]

    for _factor, gc_key in GETCOURSE_FACTOR_MAP.items():
        if gc_key in flat and flat[gc_key] not in (None, ""):
            fields[gc_key] = flat[gc_key]

    # Допускаем передачу полей напрямую по ключам трекера
    for tracker_key, gc_key in GETCOURSE_FIELD_MAP.items():
        if tracker_key in flat and flat[tracker_key] not in (None, ""):
            fields[gc_key] = flat[tracker_key]

    for metric, gc_key in GETCOURSE_METRIC_MAP.items():
        if metric in flat and flat[metric] not in (None, ""):
            fields[gc_key] = flat[metric]

    for factor, gc_key in GETCOURSE_FACTOR_MAP.items():
        if factor in flat and flat[factor] not in (None, ""):
            fields[gc_key] = flat[factor]

    email = flat.get("email") or flat.get("user_email")
    first_name = flat.get("first_name") or flat.get("name") or fields.get("first_name")
    user_id = flat.get("getcourse_user_id") or flat.get("id") or flat.get("user_id")

    gc_user = {
        "id": user_id,
        "email": email,
        "first_name": first_name,
        "fields": fields,
        **fields,
    }
    return gc_user


class WebhookStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.gc_parser = GetCourseClient()

    async def get_by_email(self, email: str) -> QuestionnaireCache | None:
        result = await self.session.execute(
            select(QuestionnaireCache).where(QuestionnaireCache.email == email.strip().lower())
        )
        return result.scalar_one_or_none()

    async def save_questionnaire(self, data: dict[str, Any]) -> QuestionnaireCache:
        gc_user = build_gc_user_from_webhook(data)
        email = (gc_user.get("email") or "").strip().lower()
        if not email or "@" not in email:
            raise ValueError("email обязателен")

        parsed = self.gc_parser.parse_questionnaire(gc_user)
        is_complete = self.gc_parser.is_questionnaire_complete(parsed)

        existing = await self.get_by_email(email)
        if existing:
            existing.payload = data
            existing.gc_user = gc_user
            existing.is_complete = is_complete
            existing.getcourse_user_id = parsed.get("getcourse_user_id")
            existing.updated_at = datetime.utcnow()
            cache = existing
        else:
            cache = QuestionnaireCache(
                email=email,
                getcourse_user_id=parsed.get("getcourse_user_id"),
                payload=data,
                gc_user=gc_user,
                is_complete=is_complete,
            )
            self.session.add(cache)

        await self.session.commit()
        await self.session.refresh(cache)
        logger.info("Webhook cache saved: %s complete=%s", email, is_complete)
        return cache

    async def save_from_gc_export(self, gc_user: dict[str, Any]) -> QuestionnaireCache | None:
        """Сохраняет пользователя из bulk-export GetCourse API."""
        cache = await self.upsert_gc_user(gc_user, source="api_export")
        if cache and not cache.is_complete:
            return None
        return cache

    async def upsert_gc_user(
        self,
        gc_user: dict[str, Any],
        *,
        source: str = "import",
        original_filename: str | None = None,
    ) -> QuestionnaireCache | None:
        email = (
            gc_user.get("email")
            or (gc_user.get("fields") or {}).get("email")
            or ""
        ).strip().lower()
        if not email or "@" not in email:
            return None

        parsed = self.gc_parser.parse_questionnaire(gc_user)
        is_complete = self.gc_parser.is_questionnaire_complete(parsed)
        payload: dict[str, Any] = {
            "source": source,
            "imported_at": datetime.utcnow().isoformat(),
        }
        if original_filename:
            payload["filename"] = original_filename

        existing = await self.get_by_email(email)
        if existing:
            existing.payload = payload
            existing.gc_user = gc_user
            existing.is_complete = is_complete
            existing.getcourse_user_id = parsed.get("getcourse_user_id")
            existing.updated_at = datetime.utcnow()
            cache = existing
        else:
            cache = QuestionnaireCache(
                email=email,
                getcourse_user_id=parsed.get("getcourse_user_id"),
                payload=payload,
                gc_user=gc_user,
                is_complete=is_complete,
            )
            self.session.add(cache)

        await self.session.commit()
        await self.session.refresh(cache)
        logger.info("Import cache upsert: %s complete=%s source=%s", email, is_complete, source)
        return cache
