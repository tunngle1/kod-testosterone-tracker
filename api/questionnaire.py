"""Vercel: приём анкеты GetCourse (без Telegram-бота)."""

from __future__ import annotations

import asyncio
import os
import sys
from http.server import BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from api._http import check_webhook_secret, json_response, parse_query, read_payload
from database import async_session, init_db
from services.webhook_store import WebhookStore


async def _save_questionnaire(payload: dict) -> dict:
    await init_db()
    async with async_session() as session:
        store = WebhookStore(session)
        cache = await store.save_questionnaire(payload)
    return {
        "ok": True,
        "email": cache.email,
        "is_complete": cache.is_complete,
    }


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def _handle(self) -> None:
        query = parse_query(self)
        if not check_webhook_secret(query):
            json_response(self, 403, {"ok": False, "error": "forbidden"})
            return

        try:
            payload = read_payload(self, query)
        except Exception:
            json_response(self, 400, {"ok": False, "error": "invalid_payload"})
            return

        if not payload:
            json_response(self, 400, {"ok": False, "error": "empty_payload"})
            return

        try:
            result = asyncio.run(_save_questionnaire(payload))
            json_response(self, 200, result)
        except ValueError as exc:
            json_response(self, 400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            json_response(self, 500, {"ok": False, "error": str(exc)})
