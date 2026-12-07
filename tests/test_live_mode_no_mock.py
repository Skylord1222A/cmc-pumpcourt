"""Live mode must never serve mock numbers: regime and backtest endpoints.

With "Use mock data" unticked the frontend calls /api/regime (no mock param)
and /api/backtest?mode=live. A live regime failure must be an error, never
fake numbers, and the live backtest payload must contain only real --live
runs. Mock data is available only via the explicit mock paths.

Run: python3 -m unittest discover -s tests -v
"""
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class TestLiveModeNoMock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved_cmc = os.environ.pop("CMC_API_KEY", None)
        from http.server import ThreadingHTTPServer

        from app import Handler
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        if cls._saved_cmc is not None:
            os.environ["CMC_API_KEY"] = cls._saved_cmc

    def _get(self, path):
        url = f"http://127.0.0.1:{self.port}{path}"
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                return resp.status, resp.read().decode()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode()

    def test_live_regime_refuses_mock_numbers(self):
        status, body = self._get("/api/regime")
        payload = json.loads(body)
        self.assertGreaterEqual(status, 400)
        self.assertIn("Live regime unavailable — tick mock data to see demo regime",
                      payload["error"])
        self.assertNotIn("btc_dominance", payload)
        for mock_number in ("58.4", "3400000000000", "62"):
            self.assertNotIn(mock_number, json.dumps(payload))

    def test_live_backtest_payload_has_no_mock_tables(self):
        status, body = self._get("/api/backtest?mode=live")
        payload = json.loads(body)
        self.assertEqual(status, 200)
        self.assertIn("live", payload)
        self.assertNotIn("deterministic", payload)
        self.assertNotIn("gemini", payload)
        for event in payload["live"]:
            self.assertEqual(event["source"], "cmc")
        raw = json.dumps(payload)
        for mock_marker in ("mock events", "always_real", "0.889", "MOCK_EVENTS"):
            self.assertNotIn(mock_marker, raw)

    def test_frontend_switches_sections_on_checkbox(self):
        status, js = self._get("/app.js")
        self.assertEqual(status, 200)
        self.assertIn("?mode=live", js)
        self.assertIn("Live regime unavailable", js)
        self.assertIn('mockBox.addEventListener("change"', js)
        # stale responses from an earlier mock load must never overwrite live state
        self.assertIn("regimeSeq", js)
        self.assertIn("backtestSeq", js)

    def test_frontend_has_no_confidence_and_shows_direction(self):
        status, js = self._get("/app.js")
        self.assertEqual(status, 200)
        self.assertNotIn("confidence", js)
        self.assertIn("Genuine decline", js)
        self.assertIn("Hype pump", js)
        self.assertIn("not enough evidence", js)

    def test_live_check_never_returns_mock_data(self):
        # CMC key is popped in setUpClass: live mode must error, not serve mock.
        status, body = self._get("/api/check?symbol=BTC")
        payload = json.loads(body)
        self.assertEqual(status, 502)
        self.assertIn("error", payload)
        for field in ("price", "verdict", "criteria", "verdict_label"):
            self.assertNotIn(field, payload)
        for marker in ("97432.10", "1920000000000", "58.4"):
            self.assertNotIn(marker, body)

    def test_news_hidden_in_mock_mode(self):
        status, body = self._get("/api/news?symbol=BTC&name=Bitcoin&mock=1")
        payload = json.loads(body)
        self.assertEqual(status, 400)
        self.assertIn("mock mode", payload["error"])
        self.assertNotIn("headlines", payload)

    def test_live_news_never_contains_mock_data(self):
        import app as app_module
        originals = (app_module.collect_news, app_module.rate_headlines)
        app_module.collect_news = lambda *a, **k: {
            "headlines": [], "note": "No recent news found for this token", "error": None}
        app_module.rate_headlines = lambda *a, **k: (
            None, "Gemini is not configured; headlines are unrated.")
        try:
            status, body = self._get("/api/news?symbol=BTC&name=Bitcoin")
        finally:
            app_module.collect_news, app_module.rate_headlines = originals
        payload = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(payload["headlines"], [])
        self.assertEqual(payload["note"], "No recent news found for this token")
        raw = json.dumps(payload).lower()
        for marker in ("mock", "58.4", "0.889", "demo headline"):
            self.assertNotIn(marker, raw)

    def test_mock_mode_still_serves_mock_tables(self):
        status, body = self._get("/api/backtest")
        payload = json.loads(body)
        self.assertEqual(status, 200)
        self.assertIn("deterministic", payload)
        self.assertEqual(payload["deterministic"]["source"], "mock")

    def test_mock_regime_still_explicitly_available(self):
        status, body = self._get("/api/regime?mock=1")
        payload = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(payload["source"], "mock")
        self.assertEqual(payload["btc_dominance"], 58.4)


if __name__ == "__main__":
    unittest.main()
