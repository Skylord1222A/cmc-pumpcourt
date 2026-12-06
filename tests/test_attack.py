"""Unit tests for the PumpCourt adversarial corpus (scripts/attack_corpus.py).

Run: python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from attack_corpus import run_corpus


class TestAttackCorpus(unittest.TestCase):
    def test_all_six_cases_pass(self):
        results = run_corpus()
        self.assertEqual(len(results), 6)
        for case in results:
            self.assertTrue(case["passed"], f"corpus case failed: {case['case']} ({case['detail']})")

    def test_no_case_is_labelled_real_wrongly(self):
        # Every attacking case must end HYPE or UNCLEAR; the duplicate case
        # only has to be identical on both passes (it is a clean case).
        results = {r["case"]: r for r in run_corpus()}
        for name in ("wash-trading volume spike", "forged low-liquidity pump",
                     "parabolic move", "vague data (missing volume and market cap)"):
            self.assertNotIn("REAL", results[name]["detail"].split(":")[0])


if __name__ == "__main__":
    unittest.main()
