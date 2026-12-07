"""PumpCourt web server — Python standard library only, no dependencies.

Run:  python3 app.py            (serves http://localhost:8000)
Env:   CMC_API_KEY, GEMINI_API_KEY (optional; without them use ?mock=1)
       PORT (default 8000)

Endpoints:
  GET /                        -> frontend/index.html
  GET /app.js, /style.css      -> static frontend files
  GET /api/health              -> {"status": "ok", "cmc_key_set": bool, "gemini_key_set": bool}
  GET /api/check?symbol=BTC    -> live CMC quote + judge verdict + evidence log entry
  GET /api/check?symbol=BTC&mock=1        -> mock CMC data + deterministic judge
  GET /api/check?symbol=BTC&judge=mock    -> live CMC data + deterministic judge
  GET /api/backtest            -> deterministic backtest (mock events, n=20)
                                 + cached Gemini backtest if one has been run
  GET /api/regime              -> global metrics + Fear & Greed (live, or mock)
  GET /api/news?symbol=BTC&name=Bitcoin -> real RSS headlines (never mock data)
  GET /api/evidence            -> evidence log of live CMC calls this process

No API key is ever sent to the browser. The frontend only ever sees
numbers, verdicts and evidence metadata.
"""
import json
import os
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from backtest import (load_gemini_cache, load_live_backtests,
                      run_deterministic_backtest)
from cmc import (CMCError, EVIDENCE_LOG, fetch_quote, fetch_regime,
                 fetch_symbol_names, mock_quote)
from judge import judge
from news import collect as collect_news, rate_headlines

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend")
GEMINI_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "backtest_gemini.json")
LIVE_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "live_backtests.json")


def verdict_label(verdict, direction):
    """Plain-English verdict label: 'REAL' alone reads as praise for a dump."""
    if verdict == "REAL":
        return {"UP": "Genuine rise", "DOWN": "Genuine decline"}.get(direction, "Genuine move")
    if verdict == "HYPE":
        return {"UP": "Hype pump", "DOWN": "Hype collapse"}.get(direction, "Hype move")
    return "Unclear — not enough evidence to call it"


def verdict_explainer(verdict, direction):
    if verdict == "REAL":
        move = {"UP": "rise", "DOWN": "fall"}.get(direction, "move")
        return (f"The {move} is real — real trading, real volume — not a fake pump. "
                "This is not a buy signal.")
    if verdict == "HYPE":
        if direction == "DOWN":
            return "The fall looks like hype, not real trading."
        return "The rise looks fake — driven by hype, not real trading."
    return "Mixed signals — the data does not support a clear call either way."


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=FRONTEND_DIR, **kwargs)

    def log_message(self, *args):  # keep the console quiet
        pass

    def _send_json(self, payload, status=200):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/health":
            self._send_json({
                "status": "ok",
                "cmc_key_set": bool(os.environ.get("CMC_API_KEY")),
                "gemini_key_set": bool(os.environ.get("GEMINI_API_KEY")),
            })
            return
        if parsed.path == "/api/check":
            self._handle_check(parsed)
            return
        if parsed.path == "/api/backtest":
            mode = urllib.parse.parse_qs(parsed.query).get("mode", ["all"])[0]
            live = load_live_backtests(LIVE_CACHE)
            if mode == "live":
                # Live mode: only real --live runs, never the mock tables.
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
            return
        if parsed.path == "/api/regime":
            self._handle_regime(parsed)
            return
        if parsed.path == "/api/news":
            self._handle_news(parsed)
            return
        if parsed.path == "/api/evidence":
            self._send_json({"calls": EVIDENCE_LOG})
            return
        if parsed.path == "/":
            self.path = "/index.html"
        super().do_GET()

    def _handle_regime(self, parsed):
        params = urllib.parse.parse_qs(parsed.query)
        if params.get("mock", ["0"])[0] == "1":
            self._send_json({
                "btc_dominance": 58.4, "total_market_cap_usd": 3_400_000_000_000.0,
                "fear_and_greed": 62, "fear_and_greed_label": "Greed",
                "source": "mock",
            })
            return
        # Live mode: never fall back to mock numbers.
        if not os.environ.get("CMC_API_KEY"):
            self._send_json({"error": "Live regime unavailable — tick mock data to see "
                                      "demo regime (CMC_API_KEY is not set on the server)."},
                            status=503)
            return
        try:
            self._send_json(fetch_regime())
        except CMCError as exc:
            self._send_json({"error": f"Live regime unavailable — tick mock data to see demo "
                                      f"regime ({exc})"}, status=502)

    def _handle_news(self, parsed):
        params = urllib.parse.parse_qs(parsed.query)
        if params.get("mock", ["0"])[0] == "1":
            # The news section is hidden in mock mode; never serve demo headlines.
            self._send_json({"error": "News is hidden in mock mode — untick mock data "
                                      "to see real headlines."}, status=400)
            return
        symbol = (params.get("symbol", [""])[0] or "").strip().upper()
        if not symbol.isalnum() or len(symbol) > 10:
            self._send_json({"error": "Symbol must be 1-10 alphanumeric characters (e.g. BTC)."}, status=400)
            return
        name = (params.get("name", [""])[0] or "").strip()[:100]
        move = {}
        for key in ("p24", "p7"):
            try:
                move_key = "percent_change_24h" if key == "p24" else "percent_change_7d"
                move[move_key] = float(params.get(key, [""])[0])
            except (TypeError, ValueError):
                pass
        alt_names = fetch_symbol_names(symbol)  # same-ticker impostors, best effort
        collected = collect_news(symbol, name, alt_names=alt_names)
        if collected.get("error"):
            self._send_json({"error": collected["error"]}, status=502)
            return
        headlines = collected["headlines"]
        ratings, rating_note = rate_headlines(headlines, symbol, name, move=move)
        if ratings:
            for headline, rating in zip(headlines, ratings):
                headline["rating"] = rating["rating"]
                headline["rating_reason"] = rating["reason"]
        self._send_json({
            "symbol": symbol,
            "headlines": headlines,
            "note": collected.get("note"),
            "rating_note": rating_note,
            "source": "rss",
        })

    def _handle_check(self, parsed):
        params = urllib.parse.parse_qs(parsed.query)
        symbol = (params.get("symbol", ["BTC"])[0] or "BTC").strip().upper()
        use_mock = params.get("mock", ["0"])[0] == "1"
        judge_mock = use_mock or params.get("judge", [""])[0] == "mock"
        if not symbol.isalnum() or len(symbol) > 10:
            self._send_json({"error": "Symbol must be 1-10 alphanumeric characters (e.g. BTC)."}, status=400)
            return
        before = len(EVIDENCE_LOG)
        try:
            data = mock_quote(symbol) if use_mock else fetch_quote(symbol)
        except CMCError as exc:
            self._send_json({"error": str(exc)}, status=502)
            return
        result = judge(data, use_mock=judge_mock)
        direction = ("UP" if data["percent_change_7d"] > 0
                     else "DOWN" if data["percent_change_7d"] < 0 else "FLAT")
        self._send_json({
            "symbol": data["symbol"],
            "name": data["name"],
            "cmc_rank": data.get("cmc_rank"),
            "price": data["price"],
            "percent_change_24h": data["percent_change_24h"],
            "percent_change_7d": data["percent_change_7d"],
            "volume_24h": data["volume_24h"],
            "volume_change_24h": data["volume_change_24h"],
            "market_cap": data["market_cap"],
            "circulating_supply": data.get("circulating_supply"),
            "last_updated": data.get("last_updated"),
            "source": data["source"],  # "cmc" or "mock"
            "verdict": result["verdict"],
            # direction is the 7d sign: a -28% week is "DOWN", never a bare REAL
            "direction": direction,
            "verdict_label": verdict_label(result["verdict"], direction),
            "explainer": verdict_explainer(result["verdict"], direction),
            "score_out_of_12": result["total"],
            "total": result["total"],
            "max_total": result["max_total"],
            "criteria": result["criteria"],
            "judge": result["judge"],  # "gemini" or "deterministic"
            "model": result.get("model"),
            "note": result.get("note"),
            "evidence": EVIDENCE_LOG[before:],  # the live CMC call(s) behind this check
            "disclaimer": "Data-consistency check only — not financial advice.",
        })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"PumpCourt running at http://localhost:{port}  (Ctrl+C to stop)")
    print(f"CMC key set: {bool(os.environ.get('CMC_API_KEY'))} | Gemini key set: {bool(os.environ.get('GEMINI_API_KEY'))}")
    print("No keys? Open http://localhost:8000 and tick 'Use mock data'.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
