# PumpCourt — 2-minute demo video script

Target: under 2 minutes. Record the screen at 1920×1080, narrate plainly.
All numbers on screen are either live CMC data (say so) or mock data
(say "mock demo data" — never present mock numbers as real).

## 0:00–0:15 — The problem
> "Every crypto agent gives you a verdict — real or hype. But nobody
> measures whether those verdicts are right. PumpCourt is the verdict
> that proves itself: the same judge, replayed over history, with the
> score on screen."

## 0:15–0:40 — Backtest case 1: REAL, and it held
- Open the backtest view. Pick a row judged **REAL** whose outcome was
  **held** 7 days later (e.g. BTC, 2026-01-15 in the mock run).
- "The judge saw only data up to 15 January. Seven days later the move
  was still there. That's a correct call."

## 0:40–1:00 — Backtest case 2: HYPE, and it collapsed
- Pick a row judged **HYPE** whose outcome was **retraced** (e.g. SHIB,
  2026-01-28 in the mock run).
- "A 38% pump on a 610% volume spike, tiny market cap. The judge called
  it hype — and seven days later it was down 42%."

## 1:00–1:15 — The refusal
- Pick an **UNCLEAR** row. "Here the judge refused to call it. That's
  not a failure — an abstention is never counted right or wrong."

## 1:15–1:35 — The accuracy table + one live check
- Show the accuracy table: decided accuracy, REAL precision, HYPE
  accuracy, and the two baselines (always REAL, always HYPE).
- Then one live check on today's biggest mover, judged on camera.
  Say whether it is live or mock data.

## 1:35–1:50 — One adversarial case
- "And the judge can't be gamed." Show the wash-trading case from the
  attack corpus: an 850% volume spike the judge must reject.

## 1:50–2:00 — Close
- "PumpCourt — Build with CMC R2, AI Agents and Automation track.
  Data: CoinMarketCap API. Judge: Gemini. Not financial advice."
- Show the repo URL on screen.

## Recording checklist
- [ ] Decide live vs mock before recording and say which it is on camera.
- [ ] If live, keys are set in the terminal only — never show them on screen.
- [ ] Say the backtest n out loud (deterministic n=20 mock events; Gemini n=10 if run) — do not present mock accuracy as real-market accuracy.
- [ ] Keep each scene to one take; the app answers in under a second in mock mode.
