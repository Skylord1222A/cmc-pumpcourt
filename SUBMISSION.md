# PumpCourt — DoraHacks submission checklist

**Event:** Build with CMC R2 (Build with CMC: API Hackathon, Round 2)
**Page:** https://dorahacks.io/hackathon/coinmarketcap-api-202611/detail
**Track:** AI Agents and Automation
**Deadline:** Wednesday 9 Dec 2026, 23:59 UTC
**Submission type:** individual (no teams)

## Checklist

- [x] **GitHub repo (public)** — https://github.com/Skylord1222A/cmc-pumpcourt,
      pushed to `main` (the repo was created in the GitHub web UI and this
      folder pushed to it).
- [x] **README** — done in this repo. Problem, how it works, endpoints named
      explicitly, setup, honest limits.
- [ ] **Demo video** — record from [DEMO.md](DEMO.md) (2 minutes). Upload to
      YouTube (unlisted is fine) and keep the link.
- [ ] **CMC API key** — free Basic key from pro.coinmarketcap.com
      (Dashboard → API Keys). Set `CMC_API_KEY` in your environment only.
      Do NOT publish the key. The DoraHacks form asks for the key — it is
      not published publicly.
- [ ] **Gemini key (optional but recommended for a real verdict)** — set
      `GEMINI_API_KEY` in your environment only. Without it the app still
      works, but the verdict is labelled deterministic, not Gemini.
- [ ] **Live run before submitting** — with both keys set, run
      `python3 app.py`, check BTC live, and confirm the verdict says
      "Judged by Gemini". Do not claim a live result you have not run.
- [ ] **Gemini backtest before submitting (recommended)** — run
      `python3 scripts/run_backtest.py --gemini` with `GEMINI_API_KEY` set.
      It caches n=10 results to `data/backtest_gemini.json`, which the app
      then shows. If you do not run it, the app honestly says it was not run.
- [ ] **Live backtest evidence** — the repo already ships 13 real,
      CMC-backed live events in `data/live_backtests.json` (BTC, ETH, SOL,
      SHIB, PEPE, LINK, AVAX, DOGE, UNI, XRP, HIPPO, SUNDOG, MEME), shown in
      the app's "Live backtest evidence" section. Optionally add another
      with `python3 scripts/run_backtest.py --live <SYMBOL> --date <YYYY-MM-DD>`
      (7+ days ago) and `CMC_API_KEY` set, and quote the aggregate in the
      submission.
- [x] **Deployed app (Vercel, free Hobby plan)** — live at
      <https://cmc-pumpcourt.vercel.app>, auto-deployed from `main`
      (deploy notes in [VERCEL.md](VERCEL.md); keys are Vercel environment
      variables, never in the repo). Verified live on 2026-12-08: static
      page, live BTC check judged by Gemini, live regime, news and the
      n=13 live backtest evidence all working. This URL goes in the
      DoraHacks form.
- [ ] **DoraHacks submission** — register on the page above, submit the repo
      link + demo video link + CMC API key in the form.
- [ ] **X post (required)** — post with a link to your DoraHacks submission
      and the demo video, with the hashtag **#BuildwithCMC**, then paste the
      post URL into the submission form.
- [ ] **AI disclosure** — the form/rules ask you to disclose AI-generated
      code. This project was built with AI assistance (Muse) and reviewed
      by the author.

## CMC endpoints used (named explicitly, as the rules require)

- `GET /v2/cryptocurrency/quotes/latest` — live check
- `GET /v3/cryptocurrency/quotes/historical` — backtest (free Basic plan)
- `GET /v1/cryptocurrency/listings/latest` — event universe (top movers)
- `GET /v1/global-metrics/quotes/latest` — regime context
- `GET /v3/fear-and-greed/latest` — regime context

What the API made possible: live quotes plus a year of daily history on
the free plan, which is what makes the backtest possible at all. Where it
got in the way: the historical endpoint has no volume-change field, so
live historical events score volume confirmation as neutral; OHLCV
historical data starts at the Startup plan, so it was not used.

## Prizes (value, not cash — do not claim cash)

- Top 3: 12-month CMC API grant (Professional / Growth / Startup)
- Top 10: exclusive CMC Plushie
- Top 30: exclusive CMC Keyboard
- Every participant: free Startup-tier plan during the event

## Judging (per track, /100)

Does it work 30 · track criterion 25 (AI Agents: "does the agent do
something a plain API call could not") · interesting use of the API 20 ·
code quality/documentation 15 · presentation 10.
