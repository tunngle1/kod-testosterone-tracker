"""Общие утилиты для Vercel serverless handlers."""

from __future__ import annotations

import json
import os
import secrets
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, parse_qsl, urlparse


def check_webhook_secret(query: dict[str, list[str]]) -> bool:
    secret = os.environ.get("WEBHOOK_SECRET", "")
    if not secret:
        return True
    provided = (query.get("secret") or [""])[0]
    return secrets.compare_digest(provided, secret)


def read_payload(handler: BaseHTTPRequestHandler, query: dict[str, list[str]]) -> dict:
    if handler.command == "GET":
        return {key: values[0] for key, values in query.items() if key != "secret"}

    content_length = int(handler.headers.get("Content-Length", 0))
    body = handler.rfile.read(content_length) if content_length else b""
    if not body:
        return {}

    content_type = handler.headers.get("Content-Type", "")
    text = body.decode("utf-8", errors="replace")

    if "json" in content_type:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
        return {"data": data}

    if "form" in content_type:
        return dict(parse_qsl(text))

    return {"raw": text}


def json_response(handler: BaseHTTPRequestHandler, status: int, payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def parse_query(handler: BaseHTTPRequestHandler) -> dict[str, list[str]]:
    return parse_qs(urlparse(handler.path).query)
