import json
import shutil
import subprocess
import unittest
from pathlib import Path

APP_JS = Path(__file__).resolve().parent.parent / "frontend" / "app.js"

HARNESS = r"""
const fs = require('fs');
const srcPath = process.argv[2] || process.argv[1];
const src = fs.readFileSync(srcPath, 'utf8');

class El {
  constructor(id) { this.id = id; this.hidden = false; this.textContent = ''; this.className = ''; this.value = ''; this.checked = false; this.children = []; this.handlers = {}; this.href = ''; this.target = ''; this.rel = ''; this.style = {}; }
  set innerHTML(v) { this.children = []; }
  get innerHTML() { return ''; }
  addEventListener(type, fn) { (this.handlers[type] ||= []).push(fn); }
  appendChild(child) { this.children.push(child); return child; }
  querySelector() { return getElementById('tbody'); }
}
const els = new Map();
function getElementById(id) { if (!els.has(id)) els.set(id, new El(id)); return els.get(id); }
globalThis.document = {
  getElementById,
  createElement: () => new El(''),
  querySelector: () => getElementById('tbody'),
  querySelectorAll: () => [],
};

const litHeadlines = [1, 2, 3].map((n) => ({ title: `LIT story ${n}`, url: `https://example.com/lit/${n}`, source: 'S', published: '2026-12-06T00:00:00Z', age_days: 1, rating: 'NEUTRAL', rating_reason: 'r' }));
const solHeadlines = [1, 2, 3, 4, 5].map((n) => ({ title: `Solana story ${n}`, url: `https://example.com/sol/${n}`, source: 'S', published: '2026-12-06T00:00:00Z', age_days: 1, rating: 'UP', rating_reason: 'r' }));

let resolveSolNews;
const solNewsPromise = new Promise((r) => { resolveSolNews = r; });

const mkCheck = (symbol, name) => ({ symbol, name, source: 'cmc', verdict: 'UNCLEAR', verdict_label: 'Unclear - not enough evidence to call it', direction: 'DOWN', score_out_of_12: 6, total: 6, price: 1, percent_change_24h: -5, percent_change_7d: -15, volume_24h: 1e9, volume_change_24h: 10, market_cap: 5e10, cmc_rank: 5, last_updated: '2026-12-07T00:00:00Z', criteria: [{ name: 'momentum_consistency', score: 2, reason: 'x' }], judge: 'gemini', model: 'test', evidence: [], note: '' });
const checks = { SOL: mkCheck('SOL', 'Solana'), LIT: mkCheck('LIT', 'Lighter') };

globalThis.fetch = async (url) => {
  const u = new URL(url, 'http://localhost');
  if (u.pathname === '/api/check') return { ok: true, json: async () => checks[u.searchParams.get('symbol')] };
  if (u.pathname === '/api/news') {
    if (u.searchParams.get('symbol') === 'SOL') return solNewsPromise;
    return { ok: true, json: async () => ({ headlines: litHeadlines, note: null, rating_note: null }) };
  }
  if (u.pathname === '/api/regime') return { ok: true, json: async () => ({ source: 'cmc', btc_dominance: 50, total_market_cap_usd: 1e12, fear_and_greed: 50, fear_and_greed_label: 'Neutral' }) };
  if (u.pathname === '/api/backtest') return { ok: true, json: async () => ({ live: [] }) };
  throw new Error('unexpected fetch ' + url);
};

new Function(src)();

(async () => {
  const submit = els.get('check-form').handlers.submit[0];
  els.get('symbol').value = 'SOL';
  await submit({ preventDefault() {} });
  els.get('symbol').value = 'LIT';
  await submit({ preventDefault() {} });
  await new Promise((r) => setTimeout(r, 50));
  resolveSolNews({ ok: true, json: async () => ({ headlines: solHeadlines, note: null, rating_note: null }) });
  await new Promise((r) => setTimeout(r, 100));
  const items = els.get('news-list').children.map((li) => li.children.map((c) => String(c.textContent)).join(' | '));
  console.log(JSON.stringify({ items, newsHidden: els.get('news').hidden, statusHidden: els.get('news-status').hidden }));
})().catch((err) => { console.error(err); process.exit(1); });
"""


@unittest.skipUnless(shutil.which("node"), "node is required to execute the frontend race test")
class TestNewsRaceGuard(unittest.TestCase):
    def test_stale_news_is_discarded(self):
        out = subprocess.run(
            ["node", "-e", HARNESS, str(APP_JS)],
            capture_output=True, text=True, timeout=60, check=True,
        )
        result = json.loads(out.stdout.strip().splitlines()[-1])
        items = result["items"]
        self.assertTrue(items, "LIT news should be rendered")
        self.assertLessEqual(len(items), 5)
        for item in items:
            self.assertTrue(item.startswith("LIT story"), item)
            self.assertNotIn("Solana", item)


if __name__ == "__main__":
    unittest.main()
