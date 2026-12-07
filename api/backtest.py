"""Vercel Python function: GET /api/backtest[?mode=live]

Same JSON as the local server's /api/backtest branch: deterministic mock
backtest + cached Gemini backtest, or only real --live events when
mode=live. Subclasses app.Handler for the shared JSON helper.
"""
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import GEMINI_CACHE, LIVE_CACHE, Handler  # noqa: E402
from backtest import (load_gemini_cache, load_live_backtests,  # noqa: E402
                      run_deterministic_backtest)


class handler(Handler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path not in ("/api/backtest", "/backtest", "/api/backtest.py"):
            return self._send_json({"error": "Not found."}, status=404)
        mode = urllib.parse.parse_qs(parsed.query).get("mode", ["all"])[0]
        live = load_live_backtests(LIVE_CACHE)
        if mode == "live":
            self._send_json({
                "live": live or [],
                "live_note": None if live else (
                    "No live backtest events yet — run "
                    "python3 scripts/run_backtest.py --live <SYMBOL> --date <YYYY-MM-DD>."),
            })
            return
        gemini = load_gemini_cache(GEMINI_CACHE)
        self._send_json({
            "deterministic": run_deterministic_backtest(),
            "gemini": gemini,
            "gemini_note": ("Gemini backtest not run yet — run "
                            "`python3 scripts/run_backtest.py --gemini` with "
                            "GEMINI_API_KEY set. No Gemini result is claimed until then.")
            if gemini is None else None,
            "live": live,
        })
