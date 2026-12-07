"""Mock end-to-end test: mock CMC data -> judge -> verdict, and the HTTP API.

Run: python3 -m unittest discover -s tests -v
"""
import json
import os
import sys
import threading
import unittest
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cmc import mock_quote
from judge import judge


class TestMockEndToEnd(unittest.TestCase):
    def test_btc_mock_flow(self):
        data = mock_quote("BTC")
        result = judge(data, use_mock=True)
        self.assertEqual(data["source"], "mock")
        self.assertIn(result["verdict"], ("REAL", "HYPE", "UNCLEAR"))
        self.assertEqual(result["total"], sum(c["score"] for c in result["criteria"]))
        self.assertEqual(result["judge"], "deterministic")

    def test_all_mock_fixtures_produce_a_verdict(self):
        for symbol in ("BTC", "ETH", "SOL"):
            result = judge(mock_quote(symbol), use_mock=True)
            self.assertIn(result["verdict"], ("REAL", "HYPE", "UNCLEAR"))


class TestHttpApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app import Handler
        from http.server import ThreadingHTTPServer
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def _get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as resp:
            return resp.status, resp.read().decode()

    def test_health(self):
        status, body = self._get("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "ok")

    def test_check_mock_btc(self):
        status, body = self._get("/api/check?symbol=BTC&mock=1")
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload["symbol"], "BTC")
        self.assertEqual(payload["source"], "mock")
        self.assertEqual(payload["verdict"], "REAL")
        self.assertEqual(payload["direction"], "UP")
        self.assertEqual(payload["verdict_label"], "Genuine rise")
        self.assertIn("real trading, real volume", payload["explainer"])
        self.assertNotIn("%", payload["verdict_label"] + payload["explainer"])
        self.assertEqual(payload["score_out_of_12"], payload["total"])
        self.assertNotIn("confidence", payload)
        self.assertEqual(len(payload["criteria"]), 6)

    def test_mock_down_move_shows_direction(self):
        status, body = self._get("/api/check?symbol=ETH&mock=1")
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertLess(payload["percent_change_7d"], 0)
        self.assertEqual(payload["direction"], "DOWN")
        self.assertTrue(payload["verdict_label"])
        self.assertTrue(payload["explainer"])
        self.assertNotIn("confidence", payload)

    def test_check_bad_symbol_rejected(self):
        with self.assertRaises(Exception):
            self._get("/api/check?symbol=BTC!!!")

    def test_frontend_serves(self):
        status, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("PumpCourt", body)


if __name__ == "__main__":
    unittest.main()
