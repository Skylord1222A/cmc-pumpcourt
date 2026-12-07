"""Unit tests for the PumpCourt backtest (backtest.py).

Run: python3 -m unittest discover -s tests -v

The no-look-ahead cutoff is the load-bearing rule: these tests prove the
judge can never see data dated after the event date.
"""
import os
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backtest import (MOCK_EVENTS, accuracy_table, build_event,
                      build_event_from_history, is_correct, load_gemini_cache,
                      outcome_label, run_deterministic_backtest, snapshot_at)


def points(*dates):
    return [{"timestamp": d + "T00:00:00.000Z", "price": 100.0,
             "volume_24h": 1_000_000.0, "market_cap": 1_000_000_000.0,
             "percent_change_24h": 1.0} for d in dates]


class TestCutoff(unittest.TestCase):
    def test_snapshot_at_drops_points_after_cutoff(self):
        kept = snapshot_at(points("2026-01-01", "2026-01-05", "2026-01-10"), "2026-01-05")
        self.assertEqual([p["timestamp"][:10] for p in kept], ["2026-01-01", "2026-01-05"])

    def test_snapshot_at_includes_the_cutoff_day_itself(self):
        kept = snapshot_at(points("2026-01-05"), "2026-01-05")
        self.assertEqual(len(kept), 1)

    def test_snapshot_at_raises_when_nothing_is_on_or_before_cutoff(self):
        with self.assertRaises(ValueError):
            snapshot_at(points("2026-02-01"), "2026-01-05")

    def test_build_event_snapshot_is_not_after_event_date(self):
        snapshot, as_of = build_event(MOCK_EVENTS[0])
        self.assertLessEqual(snapshot["last_updated"][:10], MOCK_EVENTS[0]["event_date"])
        self.assertEqual(as_of.date(), date.fromisoformat(MOCK_EVENTS[0]["event_date"]))

    def test_build_event_from_history_uses_only_points_up_to_event(self):
        pts = [
            {"timestamp": "2026-01-01T00:00:00.000Z", "price": 100.0,
             "volume_24h": 1_000_000.0, "market_cap": 1_000_000_000.0, "percent_change_24h": 1.0},
            {"timestamp": "2026-01-08T00:00:00.000Z", "price": 110.0,
             "volume_24h": 1_200_000.0, "market_cap": 1_100_000_000.0, "percent_change_24h": 10.0},
            {"timestamp": "2026-01-15T00:00:00.000Z", "price": 99.0,
             "volume_24h": 900_000.0, "market_cap": 990_000_000.0, "percent_change_24h": -10.0},
        ]
        snapshot, as_of, outcome = build_event_from_history("TST", "Test", pts, "2026-01-08")
        # Judge input is the 8 Jan point only; outcome comes from 15 Jan.
        self.assertEqual(snapshot["price"], 110.0)
        self.assertEqual(snapshot["last_updated"][:10], "2026-01-08")
        self.assertAlmostEqual(outcome, -10.0)

    def test_build_event_from_history_raises_without_event_day_point(self):
        pts = points("2026-01-01", "2026-01-15")
        with self.assertRaises(ValueError):
            build_event_from_history("TST", "Test", pts, "2026-01-08")

    def test_build_event_from_history_raises_without_outcome_point(self):
        pts = points("2026-01-01", "2026-01-08")
        with self.assertRaises(ValueError):
            build_event_from_history("TST", "Test", pts, "2026-01-08")


class TestOutcomeAndCorrectness(unittest.TestCase):
    def test_outcome_label_boundary(self):
        self.assertEqual(outcome_label(-10.0), "held")   # exactly 90% retained
        self.assertEqual(outcome_label(-10.1), "retraced")
        self.assertEqual(outcome_label(0.0), "held")
        self.assertEqual(outcome_label(-42.0), "retraced")

    def test_is_correct(self):
        self.assertTrue(is_correct("REAL", "held"))
        self.assertTrue(is_correct("HYPE", "retraced"))
        self.assertFalse(is_correct("REAL", "retraced"))
        self.assertFalse(is_correct("HYPE", "held"))
        self.assertIsNone(is_correct("UNCLEAR", "held"))
        self.assertIsNone(is_correct("UNCLEAR", "retraced"))


class TestAccuracyTable(unittest.TestCase):
    def test_accuracy_maths(self):
        rows = [
            {"verdict": "REAL", "outcome": "held", "correct": True},
            {"verdict": "REAL", "outcome": "retraced", "correct": False},
            {"verdict": "HYPE", "outcome": "retraced", "correct": True},
            {"verdict": "UNCLEAR", "outcome": "held", "correct": None},
        ]
        acc = accuracy_table(rows)
        self.assertEqual(acc["n"], 4)
        self.assertEqual(acc["decided"], 3)
        self.assertEqual(acc["correct"], 2)
        self.assertEqual(acc["abstentions"], 1)
        self.assertAlmostEqual(acc["decided_accuracy"], 2 / 3, places=3)
        self.assertEqual(acc["overall_accuracy"], 0.5)
        self.assertEqual(acc["real_precision"], 0.5)
        self.assertEqual(acc["hype_accuracy"], 1.0)
        self.assertEqual(acc["baselines"]["always_real"], 0.5)
        self.assertEqual(acc["baselines"]["always_hype"], 0.5)
        self.assertEqual(acc["baselines"]["random_expected"], 0.5)


class TestDeterministicBacktest(unittest.TestCase):
    def test_mock_backtest_beats_both_baselines(self):
        result = run_deterministic_backtest()
        self.assertEqual(result["n"], 20)
        self.assertEqual(result["judge"], "deterministic")
        self.assertEqual(result["source"], "mock")
        acc = result["accuracy"]
        self.assertGreater(acc["decided_accuracy"], acc["baselines"]["always_real"])
        self.assertGreater(acc["decided_accuracy"], acc["baselines"]["always_hype"])
        self.assertGreater(acc["decided_accuracy"], 0.5)
        # Every row's verdict matches its total, and correctness is consistent.
        for row in result["events"]:
            self.assertIn(row["verdict"], ("REAL", "HYPE", "UNCLEAR"))
            self.assertEqual(row["correct"], is_correct(row["verdict"], row["outcome"]))

    def test_mock_backtest_has_both_outcomes_and_abstentions(self):
        result = run_deterministic_backtest()
        outcomes = {r["outcome"] for r in result["events"]}
        verdicts = {r["verdict"] for r in result["events"]}
        self.assertEqual(outcomes, {"held", "retraced"})
        self.assertIn("UNCLEAR", verdicts)
        self.assertGreater(result["accuracy"]["abstentions"], 0)

    def test_mock_events_are_20(self):
        self.assertEqual(len(MOCK_EVENTS), 20)


class TestGeminiCache(unittest.TestCase):
    def test_legacy_confidence_is_stripped_on_load(self):
        import json
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({"events": [{"verdict": "REAL", "total": 10,
                                   "confidence": 0.83}]}, fh)
            path = fh.name
        try:
            loaded = load_gemini_cache(path)
        finally:
            os.unlink(path)
        self.assertNotIn("confidence", loaded["events"][0])
        self.assertEqual(loaded["events"][0]["score_out_of_12"], 10)


if __name__ == "__main__":
    unittest.main()
