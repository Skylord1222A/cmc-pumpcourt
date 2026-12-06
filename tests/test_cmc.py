"""Unit tests for CMC response parsing (cmc.py). Run: python3 -m unittest discover -s tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cmc import CMCError, mock_quote, parse_quote


def sample_payload():
    return {
        "status": {"error_code": 0},
        "data": {
            "BTC": [{
                "symbol": "BTC", "name": "Bitcoin", "cmc_rank": 1,
                "quote": {"USD": {
                    "price": 97432.10, "percent_change_24h": 3.42,
                    "percent_change_7d": 8.15, "volume_24h": 48200000000.0,
                    "volume_change_24h": 24.6, "market_cap": 1920000000000.0,
                    "circulating_supply": 19700000.0,
                    "last_updated": "2026-12-06T22:00:00.000Z",
                }},
            }],
        },
    }


class TestParseQuote(unittest.TestCase):
    def test_parses_real_shape(self):
        q = parse_quote(sample_payload(), "BTC")
        self.assertEqual(q["symbol"], "BTC")
        self.assertEqual(q["name"], "Bitcoin")
        self.assertEqual(q["price"], 97432.10)
        self.assertEqual(q["percent_change_24h"], 3.42)
        self.assertEqual(q["percent_change_7d"], 8.15)
        self.assertEqual(q["volume_24h"], 48200000000.0)
        self.assertEqual(q["volume_change_24h"], 24.6)
        self.assertEqual(q["market_cap"], 1920000000000.0)
        self.assertEqual(q["source"], "cmc")

    def test_symbol_case_insensitive(self):
        self.assertEqual(parse_quote(sample_payload(), "btc")["symbol"], "BTC")

    def test_missing_symbol_raises(self):
        with self.assertRaises(CMCError):
            parse_quote(sample_payload(), "DOGE")

    def test_malformed_payload_raises(self):
        with self.assertRaises(CMCError):
            parse_quote({"data": {}}, "BTC")
        with self.assertRaises(CMCError):
            parse_quote({}, "BTC")


class TestMockQuote(unittest.TestCase):
    def test_mock_is_labelled_mock(self):
        self.assertEqual(mock_quote("BTC")["source"], "mock")
        self.assertEqual(mock_quote("BTC")["symbol"], "BTC")

    def test_mock_unknown_symbol_is_generic(self):
        q = mock_quote("ZZZ")
        self.assertEqual(q["symbol"], "ZZZ")
        self.assertEqual(q["source"], "mock")


if __name__ == "__main__":
    unittest.main()
