---
title: PumpCourt
emoji: ⚖️
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# PumpCourt — The verdict that proves itself

**Build with CMC R2 — AI Agents and Automation track** · DoraHacks · individual submission

## Problem

A token pumps 20% in a day. Is the move real — sustained, volume-backed,
liquid — or just hype? A price chart alone cannot tell you. And every
crypto agent that gives you a verdict has the same flaw: **nobody measures
whether its verdicts are right.** Scores are untested assertions.

PumpCourt is a Gemini-judged crypto move checker that shows its track
record. Two modes, one judge, one set of rules.

## What it does

**Live check.** Type a symbol (e.g. `BTC`). PumpCourt fetches the **live
CoinMarketCap API** quote (`/v2/cryptocurrency/quotes/latest`) — price,
24h and 7d change, 24h volume and volume change, market cap — then a
**Gemini judge** (`gemini-3.5-flash-lite`) scores it on six criteria, each
0–2, total /12:

| # | Criterion | What it checks |
|---|-----------|----------------|
| 1 | Momentum consistency | 24h and 7d moves agree in direction and size |
| 2 | Volume confirmation | Volume moved with the price move |
| 3 | Scale / liquidity | Market cap and volume/market-cap ratio |
| 4 | Volatility context | Move is meaningful (2–15%) without being extreme |
| 5 | Data freshness | CMC quote is recent |
| 6 | No-manipulation signals | No extreme volume spike or parabolic move |

**Verdict:** ≥9/12 → **REAL** · 6–8/12 → **UNCLEAR** · ≤5/12 → **HYPE**.
The verdict line is plain English and always states the score and the 7-day
direction — e.g. "Genuine rise — 11/12", "Hype collapse — 4/12", "Unclear —
not enough evidence to call it — 7/12" — plus a one-line explainer. There is
no percentage confidence: the x/12 total is a score on the six criteria, not
a probability. This is a data-consistency check, **not financial advice**, and
the Gemini judge runs off-chain — it never moves money.

**Backtest (the differentiator).** The *same* judge, same prompt, same six
criteria, replayed over historical pump events using
`/v3/cryptocurrency/quotes/historical` (free Basic plan: 1 year of daily
history). The judge sees **only data up to the event date** — a strict
no-look-ahead cutoff enforced in code (`backtest.snapshot_at`) and tested.
The outcome is the price 7 days later: **held** (≥90% of the event-day
price) or **retraced** (<90%). REAL is correct iff the move held; HYPE is
correct iff it retraced; UNCLEAR is an abstention, never counted right or
wrong. The app shows measured accuracy, REAL precision and HYPE accuracy
against two baselines — "always REAL" and "always HYPE" — plus random
(expected 50%).

**Regime context.** `/v1/global-metrics/quotes/latest` and
`/v3/fear-and-greed/latest` (BTC dominance, total market cap, Fear & Greed).
**Event universe.** `/v1/cryptocurrency/listings/latest` (top movers).

**API evidence.** Every live CMC call is logged (endpoint, timestamp,
HTTP status, credit count, response excerpt) and shown in the app, so a
judge can see proof of a real API call. No API key is ever in the log, the
frontend, or any committed file.

## How it works

```
Symbol → CMC Pro API (live quote) → Gemini 6-criteria judge → verdict + breakdown + evidence log
                                      ↘ no key? deterministic scorer, labelled as such

Historical events → same judge, data up to the event date only → verdict
                  → outcome 7 days later → measured accuracy vs baselines
```

- Backend: Python 3 standard library only — no dependencies, no build step.
  `app.py` (HTTP server + API), `cmc.py` (CMC client + evidence log),
  `judge.py` (Gemini + deterministic scorer), `backtest.py` (cutoff,
  outcome checker, accuracy table, 20 mock events).
- Frontend: static `frontend/index.html` + `app.js` + `style.css`. No API keys
  ever reach the browser; the frontend only sees numbers, verdicts and
  evidence metadata.
- Mock mode: tick "Use mock data" (or `?mock=1`) and everything runs with
  no keys at all. Mock numbers are labelled "Mock demo data" on screen and
  `"source": "mock"` in the API — never presented as real market data.

## Setup (under an hour)

Requirements: Python 3.10+ only. Nothing to install.

```bash
git clone <your-repo-url>
cd cmc-pumpcourt
# Live mode only — never commit these:
export CMC_API_KEY="paste-your-free-key-here"        # pro.coinmarketcap.com → Dashboard → API Keys (Basic, free)
export GEMINI_API_KEY="paste-your-key-here"          # Google AI Studio; Gemini judge only
python3 app.py
# Open http://localhost:8000
```

Without either key, the app still runs — use mock mode. Without a Gemini key,
the deterministic scorer (same rules, same thresholds) is used and the result
is labelled "deterministic", never as Gemini.

## Deploy

`render.yaml` (Render blueprint) and `Procfile` (Railway) are included; a
`Dockerfile` covers container hosts. The server binds `0.0.0.0` and honours
`$PORT`, with `/api/health` as the health check. Set `CMC_API_KEY` and
`GEMINI_API_KEY` in the host's environment/secret store — never in the repo.

## Tests and measured results

```bash
python3 -m unittest discover -s tests -v   # judge, CMC parsing, backtest cutoff, attack corpus, HTTP API
python3 scripts/mock_e2e.py               # mock live checks: BTC / ETH / SOL verdicts, no keys needed
python3 scripts/run_backtest.py           # deterministic backtest, mock events n=20
python3 scripts/run_backtest.py --gemini  # also Gemini backtest, n=10 (needs GEMINI_API_KEY)
python3 scripts/attack_corpus.py          # 6 adversarial cases, mock only
```

Measured results are printed by those scripts with n stated. The mock
backtest numbers are **mock-event results, not real-market accuracy** — the
events are demo fixtures so the backtest runs with no key. A real-market
backtest needs `--live` runs against CMC historical data (see
`scripts/run_backtest.py --live SYMBOL --date YYYY-MM-DD`).

## Honest limits

- **Small-n backtest.** The deterministic backtest is n=20 mock events;
  the Gemini backtest is n=10. That is weak evidence, not a proof — the
  small-n limit is stated on screen, in the API response and here. Do not
  present these numbers as real-market accuracy.
- **Mock events are not real history.** The demo tables are mock fixtures;
  real-market accuracy appears only in the separate live backtest table
  (currently n=13 — small-n evidence, not a proof).
- **Gemini is an off-chain judge, not financial advice.** It scores data
  consistency; it cannot know about news, unlocks, or off-exchange activity.
- **CMC Basic (free) plan rate limits apply** — the free tier allows a limited
  number of calls per minute/month; the app makes one call per check and
  caches nothing, so heavy use will hit the limit. The error is shown honestly.
- **Historical volume change is unavailable.** The historical endpoint has
  no volume-change field, so `--live` events score volume confirmation as
  neutral (0.0) — stated in the code, not hidden.
- **Data freshness depends on CMC.** A stale quote scores low on criterion 5
  instead of being silently trusted.
- **Volume/market-cap is a liquidity proxy, not real order-book depth.**
- Mock results are mock. Live results come only from real CMC and Gemini runs
  and are labelled as such; the live backtest cache holds n=13 Gemini-judged
  real-market events, kept separate from the mock fixtures.
- AI-generated code: this project was built with AI assistance (Muse) and
  reviewed/adapted by the author, as the CMC rules require disclosing.

## Submission

See [SUBMISSION.md](SUBMISSION.md) for the DoraHacks checklist and
[DEMO.md](DEMO.md) for the 2-minute demo script.
