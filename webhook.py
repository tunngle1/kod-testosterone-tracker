"""HTTP webhook-эндпоинты GetCourse."""

from __future__ import annotations

import logging
import secrets
from datetime import datetime
from typing import Any

from aiohttp import web
from sqlalchemy import select

from bot.handlers.lessons import trigger_lesson_2, trigger_lesson_3
from config import settings
from database import async_session
from models import User
from services.webhook_store import WebhookStore

logger = logging.getLogger(__name__)


def _check_secret(request: web.Request) -> bool:
    if not settings.webhook_secret:
        return True
    secret = request.query.get("secret") or request.headers.get("X-Webhook-Secret")
    return secrets.compare_digest(secret or "", settings.webhook_secret)


async def _read_payload(request: web.Request) -> dict[str, Any]:
    if request.content_type and "json" in request.content_type:
        return await request.json()

    if request.content_type and "form" in request.content_type:
        form = await request.post()
        return {k: str(v) for k, v in form.items()}

    if request.query:
        return {k: v for k, v in request.query.items() if k != "secret"}

    body = await request.text()
    if body:
        return {"raw": body}
    return {}


async def health(request: web.Request) -> web.Response:
    return web.json_response({"ok": True, "service": "testosterone-tracker"})


async def questionnaire_webhook(request: web.Request) -> web.Response:
    """
    Webhook: GetCourse отправляет анкету после заполнения.

    GET/POST /webhook/getcourse/questionnaire?secret=...&email=...&metric_sleep=...
    """
    if not _check_secret(request):
        return web.json_response({"ok": False, "error": "forbidden"}, status=403)

    try:
        payload = await _read_payload(request)
    except Exception as exc:
        logger.warning("Invalid webhook payload: %s", exc)
        return web.json_response({"ok": False, "error": "invalid_payload"}, status=400)

    if not payload:
        return web.json_response({"ok": False, "error": "empty_payload"}, status=400)

    try:
        async with async_session() as session:
            store = WebhookStore(session)
            cache = await store.save_questionnaire(payload)
    except ValueError as exc:
        return web.json_response({"ok": False, "error": str(exc)}, status=400)
    except Exception as exc:
        logger.exception("Webhook save failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)

    return web.json_response(
        {
            "ok": True,
            "email": cache.email,
            "is_complete": cache.is_complete,
        }
    )


async def lesson_webhook(request: web.Request) -> web.Response:
    """Webhook: прохождение урока 2/3 (если пользователь уже в боте)."""
    if not _check_secret(request):
        return web.json_response({"ok": False, "error": "forbidden"}, status=403)

    bot = request.app["bot"]
    try:
        payload = await _read_payload(request)
    except Exception:
        return web.json_response({"ok": False, "error": "invalid_payload"}, status=400)

    email = payload.get("email")
    lesson = payload.get("lesson_number") or payload.get("lesson")
    if not email or not lesson:
        return web.json_response({"ok": False, "error": "missing_fields"}, status=400)

    try:
        lesson = int(lesson)
    except (TypeError, ValueError):
        return web.json_response({"ok": False, "error": "invalid_lesson"}, status=400)

    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.email == email.strip().lower())
        )
        user = result.scalar_one_or_none()
        if not user:
            return web.json_response({"ok": True, "note": "user_not_in_bot_yet"})

        completed_at = payload.get("lesson_completed_at")
        if lesson == 1 and completed_at:
            try:
                user.lesson_1_completed_at = datetime.strptime(
                    completed_at, "%Y-%m-%d %H:%M:%S"
                )
            except ValueError:
                pass
            await session.commit()

        if lesson == 2:
            await trigger_lesson_2(user.telegram_id, bot, session)
        elif lesson == 3:
            await trigger_lesson_3(
                user.telegram_id,
                bot,
                session,
                storage=request.app.get("storage"),
            )

    return web.json_response({"ok": True})


def create_webhook_app(bot, storage=None) -> web.Application:
    app = web.Application()
    app["bot"] = bot
    app["storage"] = storage
    app.router.add_get("/health", health)
    app.router.add_post("/webhook/getcourse/questionnaire", questionnaire_webhook)
    app.router.add_get("/webhook/getcourse/questionnaire", questionnaire_webhook)
    app.router.add_post("/webhook/getcourse/lesson", lesson_webhook)
    app.router.add_get("/webhook/getcourse/lesson", lesson_webhook)
    # legacy
    app.router.add_post("/webhook/getcourse", lesson_webhook)
    return app
