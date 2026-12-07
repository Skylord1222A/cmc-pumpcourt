import json
import shutil
import subprocess
import unittest
from pathlib import Path

APP_JS = Path(__file__).resolve().parent.parent / "frontend" / "app.js"


@unittest.skipUnless(shutil.which("node"), "node is required to execute the frontend formatter")
class TestPriceFormatting(unittest.TestCase):
    def _fmt(self, values):
        src = APP_JS.read_text(encoding="utf-8")
        start = src.index("function fmtUsd")
        end = src.index("const fmtPct")
        script = src[start:end] + f"\nconsole.log(JSON.stringify({json.dumps(values)}.map(fmtUsd)));"
        out = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, timeout=30, check=True
        )
        return json.loads(out.stdout)

    def test_price_tiers(self):
        rendered = self._fmt([46557.47, 2.04, 0.0123, 0.000123, 0.00001234])
        self.assertEqual(
            rendered,
            ["$46,557.47", "$2.04", "$0.0123", "$0.000123", "$0.00001234"],
        )

    def test_small_prices_never_render_as_zero(self):
        rendered = self._fmt([46557.47, 2.04, 0.0123, 0.000123, 0.00001234])
        self.assertNotIn("$0.00", rendered)

    def test_actual_zero_still_shows_zero(self):
        self.assertEqual(self._fmt([0]), ["$0.00"])


if __name__ == "__main__":
    unittest.main()
