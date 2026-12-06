"""Unit tests for CMC historical parsing and the evidence log (cmc.py).

Run: python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cmc import CMCError, EVIDENCE_LOG, parse_historical


def historical_payload():
    return {
        "status": {"error_code": 0, "credit_count": 1},
        "data": {
            "quotes": [
                {"timestamp": "2026-01-08T00:00:00.000Z", "quote": {"USD": {
                    "price": 110.0, "volume_24h": 1_200_000.0,
                    "market_cap": 1_100_000_000.0, "percent_change_24h": 10.0}}},
                {"timestamp": "2026-01-01T00:00:00.000Z", "quote": {"USD": {
                    "price": 100.0, "volume_24h": 1_000_000.0,
                    "market_cap": 1_000_000_000.0, "percent_change_24h": 1.0}}},
            ],
        },
    }


class TestParseHistorical(unittest.TestCase):
    def test_parses_and_sorts_ascending(self):
        pts = parse_historical(historical_payload(), "BTC")
        self.assertEqual(len(pts), 2)
        self.assertEqual(pts[0]["timestamp"][:10], "2026-01-01")
        self.assertEqual(pts[1]["price"], 110.0)
        self.assertEqual(pts[1]["percent_change_24h"], 10.0)

    def test_empty_quotes_raises(self):
        with self.assertRaises(CMCError):
            parse_historical({"data": {"quotes": []}}, "BTC")

    def test_malformed_payload_raises(self):
        with self.assertRaises(CMCError):
            parse_historical({}, "BTC")
        with self.assertRaises(CMCError):
            parse_historical({"data": {}}, "BTC")

    def test_bad_entries_are_skipped_not_fatal(self):
        payload = historical_payload()
        payload["data"]["quotes"].append({"timestamp": "2026-01-15T00:00:00.000Z"})
        pts = parse_historical(payload, "BTC")
        self.assertEqual(len(pts), 2)


class TestEvidenceLog(unittest.TestCase):
    def test_evidence_log_is_a_list(self):
        self.assertIsInstance(EVIDENCE_LOG, list)


if __name__ == "__main__":
    unittest.main()
