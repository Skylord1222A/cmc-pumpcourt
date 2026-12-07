"""Vercel Python function: GET /api/health

Same payload as the local server's health check; only reports whether
the keys are configured, never the keys themselves.
"""
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import Handler  # noqa: E402  (path above must be set first)


class handler(Handler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path not in ("/api/health", "/health", "/api/health.py"):
            return self._send_json({"error": "Not found."}, status=404)
        self._send_json({
            "status": "ok",
            "cmc_key_set": bool(os.environ.get("CMC_API_KEY")),
            "gemini_key_set": bool(os.environ.get("GEMINI_API_KEY")),
        })
