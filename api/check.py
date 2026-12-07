"""Vercel Python function: GET /api/check?symbol=BTC[&mock=1|&judge=mock]

Same logic as the local server: subclasses app.Handler and calls the
unchanged _handle_check. Keys come from Vercel Environment Variables.
"""
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import Handler  # noqa: E402  (path above must be set first)


class handler(Handler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path not in ("/api/check", "/check", "/api/check.py"):
            return self._send_json({"error": "Not found."}, status=404)
        return self._handle_check(parsed)
