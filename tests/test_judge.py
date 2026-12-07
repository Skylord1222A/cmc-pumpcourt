"""Unit tests for the PumpCourt judge (judge.py). Run: python3 -m unittest discover -s tests -v"""
import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from judge import (CRITERIA, enforce_volatility_consistency,
                   score_deterministic, verdict_for_total, volatility_band)


def fresh_data(**overrides):
    """A strongly 'real' move, with a timestamp from right now."""
    data = {
        "symbol": "BTC", "name": "Bitcoin",
        "price": 97432.10, "percent_change_24h": 3.42,
        "percent_change_7d": 8.15, "volume_24h": 48_200_000_000.0,
        "volume_change_24h": 24.6, "market_cap": 1_920_000_000_000.0,
        "last_updated": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    data.update(overrides)
    return data


class TestVerdictThresholds(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual(verdict_for_total(12), "REAL")
        self.assertEqual(verdict_for_total(9), "REAL")
        self.assertEqual(verdict_for_total(8), "UNCLEAR")
        self.assertEqual(verdict_for_total(6), "UNCLEAR")
        self.assertEqual(verdict_for_total(5), "HYPE")
        self.assertEqual(verdict_for_total(0), "HYPE")

    def test_score_is_not_a_probability(self):
        result = score_deterministic(fresh_data())
        self.assertEqual(result["score_out_of_12"], result["total"])
        self.assertNotIn("confidence", result)


class TestVolumeSpikeGate(unittest.TestCase):
    def test_clean_momentum_with_850pct_volume_spike_is_not_real(self):
        # Every other signal is strong; the 850% spike alone must block REAL.
        result = score_deterministic(fresh_data(volume_change_24h=850.0))
        self.assertEqual(result["total"], 10)
        self.assertNotEqual(result["verdict"], "REAL")
        self.assertIn(result["verdict"], ("UNCLEAR", "HYPE"))
        self.assertIn("blocks a REAL verdict", result["criteria"][-1]["reason"])

    def test_normal_volume_keeps_real(self):
        result = score_deterministic(fresh_data())  # volume change +24.6%
        self.assertEqual(result["verdict"], "REAL")


class TestVolatilityAgreement(unittest.TestCase):
    def test_782pct_move_scores_2_with_matching_reason(self):
        result = score_deterministic(fresh_data(percent_change_24h=7.82))
        crit = {c["name"]: c for c in result["criteria"]}["volatility_context"]
        self.assertEqual(crit["score"], 2)
        self.assertIn("2-15% range", crit["reason"])
        self.assertNotIn("0/2", crit["reason"])

    def test_band_boundaries(self):
        self.assertEqual(volatility_band(7.82)[0], 2)
        self.assertEqual(volatility_band(2.0)[0], 2)
        self.assertEqual(volatility_band(15.0)[0], 2)
        self.assertEqual(volatility_band(1.0)[0], 1)
        self.assertEqual(volatility_band(20.0)[0], 1)
        self.assertEqual(volatility_band(0.1)[0], 0)
        self.assertEqual(volatility_band(40.0)[0], 0)

    def test_gemini_contradiction_is_corrected(self):
        scores = {name: 1 for name in CRITERIA}
        scores["volatility_context"] = 0
        reasons = {name: "placeholder" for name in CRITERIA}
        reasons["volatility_context"] = "7.82% falls within the 2-15% range."
        scores, reasons = enforce_volatility_consistency(scores, reasons, 7.82)
        self.assertEqual(scores["volatility_context"], 2)
        self.assertIn("2-15% range", reasons["volatility_context"])
        self.assertIn("corrected", reasons["volatility_context"])


class TestDeterministicScoring(unittest.TestCase):
    def test_strong_real_move(self):
        result = score_deterministic(fresh_data())
        self.assertEqual(result["total"], 12)
        self.assertEqual(result["verdict"], "REAL")
        self.assertEqual(result["score_out_of_12"], 12)
        self.assertEqual([c["name"] for c in result["criteria"]], CRITERIA)

    def test_pump_like_move_is_hype(self):
        # Parabolic +31% in 24h on a 412% volume spike, tiny cap, stale data.
        result = score_deterministic(fresh_data(
            percent_change_24h=31.0, percent_change_7d=2.0,
            volume_change_24h=412.0, market_cap=8_000_000.0,
            volume_24h=900_000.0,
            last_updated="2026-12-01T00:00:00.000Z",
        ))
        self.assertLessEqual(result["total"], 5)
        self.assertEqual(result["verdict"], "HYPE")

    def test_diverging_momentum_loses_momentum_point(self):
        result = score_deterministic(fresh_data(percent_change_24h=3.42, percent_change_7d=-4.0))
        by_name = {c["name"]: c["score"] for c in result["criteria"]}
        self.assertEqual(by_name["momentum_consistency"], 0)

    def test_volume_down_loses_volume_point(self):
        result = score_deterministic(fresh_data(volume_change_24h=-15.0))
        by_name = {c["name"]: c["score"] for c in result["criteria"]}
        self.assertEqual(by_name["volume_confirmation"], 0)

    def test_small_cap_loses_scale_point(self):
        result = score_deterministic(fresh_data(market_cap=5_000_000.0))
        by_name = {c["name"]: c["score"] for c in result["criteria"]}
        self.assertEqual(by_name["scale_liquidity"], 0)

    def test_every_criterion_scored_0_to_2(self):
        result = score_deterministic(fresh_data())
        for criterion in result["criteria"]:
            self.assertIn(criterion["score"], (0, 1, 2))
            self.assertTrue(criterion["reason"])

    def test_mock_btc_is_real_and_mock_sol_is_not_clean(self):
        # Mock fixtures are defined in cmc.mock_quote; BTC is the clean case.
        from cmc import mock_quote
        btc = score_deterministic({**mock_quote("BTC"),
                                   "last_updated": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")})
        self.assertEqual(btc["verdict"], "REAL")
        sol = score_deterministic({**mock_quote("SOL"),
                                   "last_updated": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")})
        # SOL's 18.9% move on a 412% volume spike must not score a clean 12/12.
        self.assertLess(sol["total"], 12)


if __name__ == "__main__":
    unittest.main()
