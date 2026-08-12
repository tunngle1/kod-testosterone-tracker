"""Клиент GetCourse API."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from typing import Any

import aiohttp

from config import settings
from constants import GETCOURSE_FACTOR_MAP, GETCOURSE_FIELD_MAP, GETCOURSE_METRIC_MAP

logger = logging.getLogger(__name__)


class GetCourseError(Exception):
    def __init__(self, message: str, *, code: int | None = None) -> None:
        self.code = code
        super().__init__(message)


class GetCourseRateLimitError(GetCourseError):
    pass


class GetCourseNetworkError(GetCourseError):
    pass


REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=45, connect=15)


def _parse_date(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(str(value).strip(), fmt)
        except ValueError:
            continue
    return None


def _parse_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).replace(",", ".")))
    except (TypeError, ValueError):
        return None


def _parse_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


class GetCourseClient:
    def __init__(self) -> None:
        self.account = settings.getcourse_account
        self.api_key = settings.getcourse_api_key
        self.base_url = f"https://{self.account}.getcourse.ru/pl/api/account"

    async def _request(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        quiet: bool = False,
        session: aiohttp.ClientSession | None = None,
    ) -> dict[str, Any]:
        params = params or {}
        params["key"] = self.api_key
        url = f"{self.base_url}/{path}"

        async def _do_get(active_session: aiohttp.ClientSession) -> str:
            async with active_session.get(url, params=params) as response:
                return await response.text()

        try:
            if session is None:
                async with aiohttp.ClientSession(timeout=REQUEST_TIMEOUT) as own_session:
                    text = await _do_get(own_session)
            else:
                text = await _do_get(session)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
            logger.warning("GetCourse network error: %s", exc)
            raise GetCourseNetworkError(
                "Не удалось подключиться к GetCourse. Проверь интернет или попробуй позже."
            ) from exc

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            logger.error("GetCourse invalid JSON: %s", text[:200])
            return {"success": False, "error": "invalid_json"}

        if isinstance(data, dict) and data.get("success") is False:
            error_code = data.get("error_code")
            if error_code in (909, 903):
                logger.debug("GetCourse API pending/rate-limit: %s", data.get("error_message"))
            elif not quiet:
                logger.error("GetCourse API error: %s", data)
        return data

    @staticmethod
    def _extract_export_id(start: dict[str, Any]) -> str | None:
        info = start.get("info")
        if isinstance(info, dict):
            export_id = info.get("export_id")
            return str(export_id) if export_id else None
        if isinstance(info, list):
            for item in info:
                if isinstance(item, dict) and item.get("export_id"):
                    return str(item["export_id"])
        return None

    def _extract_export_items(self, result: dict[str, Any]) -> list[dict[str, Any]] | None:
        info = result.get("info")
        if isinstance(info, list):
            # Пустой список при polling — ещё не готово; непустой — готовые записи
            if not info:
                return None
            if all(isinstance(item, dict) for item in info):
                return info  # type: ignore[return-value]
            return None

        if not isinstance(info, dict):
            return None

        status = info.get("status")
        if status == "failed":
            logger.error("GetCourse export failed: %s", info)
            return []

        if status != "completed":
            return None

        items = info.get("items", [])
        if isinstance(items, str):
            try:
                items = json.loads(items)
            except json.JSONDecodeError:
                items = []
        return items if isinstance(items, list) else []

    async def _poll_export(
        self,
        export_id: str,
        timeout: int = 300,
        *,
        session: aiohttp.ClientSession | None = None,
    ) -> list[dict[str, Any]]:
        elapsed = 0
        network_failures = 0
        await asyncio.sleep(2)

        while elapsed < timeout:
            try:
                result = await self._request(f"exports/{export_id}", quiet=True, session=session)
            except GetCourseNetworkError:
                network_failures += 1
                logger.warning(
                    "GetCourse export poll network error (%s/%s), export_id=%s",
                    network_failures,
                    export_id,
                )
                if network_failures >= 8:
                    raise
                await asyncio.sleep(6)
                elapsed += 6
                continue

            network_failures = 0
            error_code = result.get("error_code")

            if error_code == 909 or (
                result.get("success") is False and "не создан" in str(result.get("error_message", ""))
            ):
                await asyncio.sleep(4)
                elapsed += 4
                continue

            if error_code == 903:
                raise GetCourseRateLimitError(
                    "GetCourse временно ограничил запросы. Подожди 10–15 минут и попробуй снова.",
                    code=903,
                )

            if result.get("success"):
                items = self._extract_export_items(result)
                if items is not None:
                    return items

            await asyncio.sleep(4)
            elapsed += 4

        logger.warning("GetCourse export timeout (%ss) for id %s", timeout, export_id)
        return []

    async def export_user_by_email(self, email: str, *, timeout: int = 300) -> dict[str, Any] | None:
        users = await self.export_users({"email": email, "status": "active"}, timeout=timeout)
        if not users:
            return None
        user = users[0]
        return user if isinstance(user, dict) else None

    async def export_users(
        self,
        filters: dict[str, Any] | None = None,
        *,
        timeout: int = 300,
    ) -> list[dict[str, Any]]:
        filters = filters or {"status": "active"}
        async with aiohttp.ClientSession(timeout=REQUEST_TIMEOUT) as session:
            start = await self._request("users", filters, session=session)
            if not start.get("success"):
                error_code = start.get("error_code")
                message = str(start.get("error_message") or "Ошибка GetCourse")
                if error_code == 903:
                    raise GetCourseRateLimitError(
                        "GetCourse временно ограничил запросы. Подожди 10–15 минут и попробуй снова.",
                        code=903,
                    )
                logger.error("GetCourse users export failed to start: %s", start)
                raise GetCourseError(message, code=error_code)

            export_id = self._extract_export_id(start)
            if not export_id:
                logger.error("GetCourse export_id not found in response: %s", start)
                return []

            items = await self._poll_export(export_id, timeout=timeout, session=session)
        return [item for item in items if isinstance(item, dict)]

    async def export_group_users(self, group_id: int, *, timeout: int = 300) -> list[dict[str, Any]]:
        return await self.export_users({"id": group_id, "status": "active"}, timeout=timeout)

    async def list_questionnaire_users(
        self,
        *,
        group_id: int | None = None,
    ) -> list[dict[str, Any]]:
        if group_id:
            users = await self.export_group_users(group_id)
        else:
            users = await self.export_users({"status": "active"})

        completed = []
        for user in users:
            parsed = self.parse_questionnaire(user)
            if self.is_questionnaire_complete(parsed):
                completed.append(
                    {
                        "id": parsed.get("getcourse_user_id"),
                        "email": parsed.get("email"),
                        "name": parsed.get("profile", {}).get("name"),
                        "weight": parsed.get("profile", {}).get("weight"),
                        "main_request": parsed.get("profile", {}).get("main_request"),
                        "questionnaire_at": parsed.get("dates", {}).get(
                            "start_questionnaire_submitted_at"
                        ),
                    }
                )
        return completed

    async def get_custom_fields(self) -> dict[str, Any]:
        return await self._request("fields", {"action": "get"})

    def parse_questionnaire(self, gc_user: dict[str, Any]) -> dict[str, Any]:
        """Парсит данные пользователя GetCourse в формат трекера."""
        fields = gc_user.get("fields", gc_user)

        def get_field(key: str) -> Any:
            gc_key = GETCOURSE_FIELD_MAP.get(key, key)
            return fields.get(gc_key) or gc_user.get(gc_key)

        state_matrix: dict[str, int | None] = {}
        for metric, gc_key in GETCOURSE_METRIC_MAP.items():
            state_matrix[metric] = _parse_int(fields.get(gc_key) or gc_user.get(gc_key))

        destruction_factors: list[str] = []
        for factor, gc_key in GETCOURSE_FACTOR_MAP.items():
            raw = fields.get(gc_key) or gc_user.get(gc_key)
            if raw in (True, "1", 1, "да", "yes", "Да"):
                destruction_factors.append(factor)

        dates = {
            "user_start_at": _parse_date(get_field("user_start_at")),
            "lesson_1_completed_at": _parse_date(get_field("lesson_1_completed_at")),
            "start_questionnaire_submitted_at": _parse_date(
                get_field("start_questionnaire_submitted_at")
            ),
            "payment_at": _parse_date(
                gc_user.get("payment_date") or fields.get("payment_date")
            ),
            "access_opened_at": _parse_date(
                gc_user.get("access_opened_at") or fields.get("access_opened_at")
            ),
            "first_login_at": _parse_date(
                gc_user.get("first_login_at") or fields.get("first_login_at")
            ),
        }

        return {
            "getcourse_user_id": _parse_int(gc_user.get("id")),
            "email": gc_user.get("email") or fields.get("email"),
            "dates": dates,
            "profile": {
                "name": get_field("name") or gc_user.get("first_name"),
                "age": _parse_int(get_field("age")),
                "city": get_field("city"),
                "height": _parse_float(get_field("height")),
                "weight": _parse_float(get_field("weight")),
                "waist": _parse_float(get_field("waist")),
                "job": get_field("job"),
                "main_request": get_field("main_request"),
                "goal_3_months": get_field("goal_3_months"),
                "has_trt": get_field("has_trt"),
                "has_fresh_labs": get_field("has_fresh_labs"),
                "weakest_area": get_field("weakest_area"),
                "state_matrix": state_matrix,
                "destruction_factors": destruction_factors,
            },
            "raw": gc_user,
        }

    def resolve_start_date(self, dates: dict[str, datetime | None]) -> datetime | None:
        """Приоритет дат старта по ТЗ."""
        if dates.get("user_start_at"):
            return dates["user_start_at"]
        for key in ("access_opened_at", "payment_at", "first_login_at", "start_questionnaire_submitted_at"):
            if dates.get(key):
                return dates[key]
        return None

    def is_questionnaire_complete(self, parsed: dict[str, Any]) -> bool:
        profile = parsed.get("profile", {})
        matrix = profile.get("state_matrix", {})
        core_filled = sum(1 for v in matrix.values() if v is not None)
        has_personal = bool(profile.get("weight") or profile.get("main_request"))
        return core_filled >= 5 and has_personal


class MockGetCourseClient(GetCourseClient):
    """Mock для разработки без реального GetCourse."""

    async def export_user_by_email(self, email: str) -> dict[str, Any] | None:
        return {
            "id": 1001,
            "email": email,
            "first_name": "Иван",
            "fields": {
                "course_start_date": "2026-01-15",
                "lesson_1_completed": "2026-01-20",
                "questionnaire_submitted": "2026-01-20",
                "age": "35",
                "city": "Москва",
                "height": "180",
                "weight": "92",
                "waist": "98",
                "job": "Предприниматель",
                "main_request": "Вернуть энергию и либидо",
                "goal_3_months": "Снизить вес и улучшить сон",
                "has_trt": "нет",
                "has_fresh_labs": "да",
                "weakest_area": "Сон и энергия",
                "metric_sleep": "4",
                "metric_energy": "5",
                "metric_libido": "4",
                "metric_morning_erection": "3",
                "metric_recovery": "4",
                "metric_stress": "7",
                "metric_motivation": "5",
                "metric_mood": "5",
                "factor_snoring": "1",
                "factor_sleep_deprivation": "1",
            },
        }

    async def get_custom_fields(self) -> dict[str, Any]:
        return {"success": True, "fields": list(GETCOURSE_FIELD_MAP.values())}


def get_getcourse_client() -> GetCourseClient:
    if settings.dev_mode or not settings.getcourse_api_key:
        return MockGetCourseClient()
    return GetCourseClient()
