# Deploy PumpCourt on Vercel (free Hobby plan, no card, no Docker)

Vercel Hobby is free, requires no payment card, and runs Python
serverless functions. The app's logic is unchanged: the `api/*.py`
functions import the same handler code as the local server.

## One-time deploy (web UI, no CLI needed)

1. Sign up at <https://vercel.com> with your GitHub account (Hobby plan,
   no card required).
2. **Add New… → Project → Import Git Repository** and pick
   `Skylord1222A/cmc-pumpcourt`. (If the repo is not listed, click
   "Adjust GitHub App Permissions" and grant access to it.)
3. Leave the framework preset as **Other** and the build settings empty —
   there is no build step. Root directory stays the repo root. `vercel.json`
   pins `"framework": null` for the same reason: if Vercel detects a Python
   framework preset, it routes every request into the root `app.py` entry
   and `api/*.py` stop becoming separate functions (the site then 404s).
4. Under **Environment Variables**, add both keys (Production and Preview):
   - `CMC_API_KEY` — your CoinMarketCap Pro (Basic) key
   - `GEMINI_API_KEY` — your Google AI Studio key
   Paste the values only into Vercel's form. Never commit them, and never
   put them in `vercel.json` — it contains no keys.
5. Click **Deploy**. When it finishes, open the project URL. Tick "Use
   mock data" for a no-key demo, or untick it to use the live CMC +
   Gemini path. Check `/api/health` — it reports only whether each key is
   set, never the key itself.

Every push to `main` redeploys automatically.

## What the Vercel files are

- `api/check.py` → `GET /api/check?symbol=BTC[&mock=1|&judge=mock]`
- `api/regime.py` → `GET /api/regime[?mock=1]`
- `api/backtest.py` → `GET /api/backtest[?mode=live]`
- `api/news.py` → `GET /api/news?symbol=BTC&name=Bitcoin`
- `api/health.py` → `GET /api/health`
- Each function subclasses the existing `Handler` in `app.py` and calls
  the same `_handle_*` method the local server uses, so verdict wording,
  judge criteria, the volume-spike gate, mock rules and price handling
  are identical. `frontend/` is served as static files; `vercel.json`
  rewrites `/` to `frontend/index.html` and bundles the shared modules
  plus the `data/*.json` caches into each function.
- `requirements.txt` stays dependency-free (Python standard library only).

## Notes for this deployment target

- **Serverless, not a sleeping container.** There is no idle process to
  wake, but the first request after a period of inactivity can take a few
  seconds while the function cold-starts. Subsequent requests are fast.
- **60 s function duration.** `vercel.json` sets `maxDuration: 60` to
  match the Gemini judge's 60 s timeout — keep it, or slow judge calls
  will be cut off.
- **Per-invocation memory.** Each function invocation starts fresh, so
  the in-memory `/api/evidence` log does not persist across requests on
  Vercel. The live check is unaffected: `/api/check` returns the CMC
  evidence for that check inside its own response, which is what the
  page displays.
- **The backtest caches are read-only** (`data/live_backtests.json`,
  `data/backtest_gemini.json`). The app displays them as-is. To add
  events, run `scripts/run_backtest.py` locally and commit the updated
  cache; functions are not a durable filesystem.

## Local server remains the default

`python app.py` still runs the full local server at
<http://localhost:8000> exactly as before; nothing in the Vercel setup
changes it. If you have the Vercel CLI installed (`npm i -g vercel`),
`vercel dev` serves the same function/static layout locally.
