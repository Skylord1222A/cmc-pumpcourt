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


class TestParseHistoricalV3(unittest.TestCase):
    """v3 with symbol= returns {"data": {"BTC": [<entry with quotes>]}}."""

    def v3_payload(self):
        return {
            "status": {"error_code": 0, "credit_count": 1},
            "data": {"BTC": [{
                "id": 1, "name": "Bitcoin", "symbol": "BTC",
                "is_active": 1, "is_fiat": 0,
                "quotes": [
                    {"timestamp": "2026-11-20T00:00:00.000Z", "quote": {"USD": {
                        "price": 61904.76, "volume_24h": 33507232050.0,
                        "market_cap": 1245179247228.0, "percent_change_24h": -1.72}}},
                    {"timestamp": "2026-11-21T00:00:00.000Z", "quote": {"USD": {
                        "price": 58802.6, "volume_24h": 60854507593.0,
                        "market_cap": 1182812301316.0, "percent_change_24h": -5.01}}},
                ],
            }]},
        }

    def test_parses_v3_symbol_keyed_shape(self):
        pts = parse_historical(self.v3_payload(), "BTC")
        self.assertEqual(len(pts), 2)
        self.assertEqual(pts[0]["timestamp"][:10], "2026-11-20")
        self.assertEqual(pts[0]["price"], 61904.76)
        self.assertEqual(pts[1]["percent_change_24h"], -5.01)

    def test_v3_keeps_only_the_requested_symbol(self):
        payload = self.v3_payload()
        payload["data"]["ETH"] = [{
            "symbol": "ETH", "quotes": [
                {"timestamp": "2026-11-20T00:00:00.000Z", "quote": {"USD": {
                    "price": 1.0, "volume_24h": 1.0, "market_cap": 1.0}}},
            ]},
        ]
        pts = parse_historical(payload, "BTC")
        self.assertEqual(len(pts), 2)
        self.assertTrue(all(p["price"] != 1.0 for p in pts))

    def test_v3_prefers_canonical_asset_over_same_ticker_impostors(self):
        # CMC returns every token whose symbol matches, e.g. Bitcoin (id 1)
        # plus impostor "BTC" tokens. Keep the largest market cap.
        payload = self.v3_payload()
        payload["data"]["BTC"].append({
            "id": 42691, "name": "Big Titty Coin", "symbol": "BTC",
            "quotes": [
                {"timestamp": "2026-11-20T00:00:00.000Z", "quote": {"USD": {
                    "price": 0.0000027, "volume_24h": 10.0,
                    "market_cap": 5000.0, "percent_change_24h": 400.0}}},
            ],
        })
        pts = parse_historical(payload, "BTC")
        self.assertEqual(len(pts), 2)
        self.assertEqual(pts[0]["price"], 61904.76)


class TestEvidenceLog(unittest.TestCase):
    def test_evidence_log_is_a_list(self):
        self.assertIsInstance(EVIDENCE_LOG, list)


if __name__ == "__main__":
    unittest.main()
