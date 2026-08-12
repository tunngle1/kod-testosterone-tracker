from http.server import BaseHTTPRequestHandler

from api._http import json_response


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        json_response(self, 200, {"ok": True, "service": "testosterone-tracker", "mode": "vercel-webhook"})
