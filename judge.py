"""Gemini 6-criteria judge for PumpCourt — Python standard library only.

Same judge, same prompt, same thresholds for the live check and the
backtest. Criteria (each scored 0-2, total /12):
  1. momentum_consistency — 24h and 7d moves agree in direction/size
  2. volume_confirmation  — volume moved with the price move
  3. scale_liquidity       — market cap / volume scale (liquidity proxy)
  4. volatility_context    — move size is meaningful, not extreme
  5. data_freshness        — CMC quote is recent
  6. no_manipulation       — no extreme volume spike / parabolic move

Verdict thresholds (same for Gemini and deterministic scoring):
  total >= 9  -> REAL     (move is supported by the data)
  total 6-8   -> UNCLEAR  (mixed signals, do not call it either way)
  total <= 5  -> HYPE     (move is not supported by the data)

Hard gate (both judges): a 24h volume change above +300% can never be
REAL. Extreme volume spikes are pump-like (see scripts/attack_corpus.py),
so when not every criterion is a full 2, REAL is downgraded to UNCLEAR.

There is no probability/confidence number: total/12 is a rule-based
score, not a probability. The result carries `score_out_of_12` only.

This is a judge of data consistency, NOT financial advice.

Backtest freshness: the freshness criterion is scored against `as_of`
(the event date in a backtest), NOT against today. Scoring a 2025 quote
against today's clock would always give 0 and would corrupt the backtest.
For a live check `as_of` defaults to now.

Gemini model: gemini-3.5-flash-lite, key from GEMINI_API_KEY env only.
Without a key (or with --mock / ?judge=mock) the deterministic scorer
below is used and the result is labelled as deterministic, never as Gemini.
"""
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone

MODEL = "gemini-3.5-flash-lite"
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
TIMEOUT_SECONDS = 60

CRITERIA = [
    "momentum_consistency",
    "volume_confirmation",
    "scale_liquidity",
    "volatility_context",
    "data_freshness",
    "no_manipulation",
]


def verdict_for_total(total):
    if total >= 9:
        return "REAL"
    if total >= 6:
        return "UNCLEAR"
    return "HYPE"


def volatility_band(percent_change_24h):
    """Rule for volatility_context, shared by both judges and by the
    Gemini consistency check — the score and its reason cannot disagree."""
    move = abs(float(percent_change_24h or 0.0))
    if 2 <= move <= 15:
        return 2, (f"24h move {move:.2f}% is within the 2-15% range — "
                   "meaningful without being extreme.")
    if 0.5 <= move < 2 or 15 < move <= 30:
        return 1, (f"24h move {move:.2f}% is outside the 2-15% range — "
                   "small or large, a weaker signal.")
    return 0, f"24h move {move:.2f}% is flat or parabolic — not a normal move."


def enforce_volatility_consistency(scores, reasons, percent_change_24h):
    """Force the volatility score to match the data-based band.

    Gemini has produced a 0/2 with a reason saying 'within the 2-15% range'.
    Whether the disagreement comes from the score or the reason, the
    score is corrected to the band the numbers define, and the reason is
    replaced so the two always agree.
    """
    expected, expected_reason = volatility_band(percent_change_24h)
    if scores["volatility_context"] != expected:
        scores["volatility_context"] = expected
        reasons["volatility_context"] = "Score corrected to match the data: " + expected_reason
    return scores, reasons


def finalize_verdict(scores, reasons, volume_change_24h):
    """Thresholds plus the volume-spike gate, applied to both judges.

    A volume change above +300% can never be REAL: extreme spikes are the
    pump signature in the adversarial corpus. If any criterion is below a
    full 2, the REAL verdict is downgraded to UNCLEAR (an abstention).
    """
    verdict = verdict_for_total(sum(scores.values()))
    if verdict == "REAL" and volume_change_24h > 300 and any(s < 2 for s in scores.values()):
        verdict = "UNCLEAR"
        reasons["no_manipulation"] = (
            reasons["no_manipulation"]
            + " Volume spike above +300% blocks a REAL verdict (forced abstention)."
        ).strip()
    return verdict


def _freshness_score(last_updated, as_of=None):
    """Score freshness against `as_of` (event date in a backtest, now live)."""
    if not last_updated:
        return 1, "No timestamp in CMC quote; freshness cannot be verified."
    try:
        ts = datetime.fromisoformat(last_updated.replace("Z", "+00:00"))
    except ValueError:
        return 1, "CMC timestamp could not be parsed; freshness cannot be verified."
    ref = as_of or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    age_min = (ref - ts).total_seconds() / 60
    if age_min < 0:
        # Quote timestamped after the reference time: data from the future.
        # In a backtest this is a no-look-ahead violation, not fresh data.
        return 0, "CMC quote is timestamped after the reference time — future data, not usable."
    if age_min <= 15:
        return 2, f"CMC quote is {age_min:.0f} minutes old."
    if ts.date() == ref.date():
        # Daily historical data: a quote from the event day itself is as
        # fresh as daily data gets — score it 2, same as a live quote.
        return 2, "CMC quote is from the event day (daily data)."
    if age_min <= 60:
        return 1, f"CMC quote is {age_min:.0f} minutes old."
    if age_min <= 60 * 24 * 2:
        return 1, f"CMC quote is {age_min / 60:.1f} hours old — daily data, usable for a backtest."
    return 0, f"CMC quote is {age_min / 60 / 24:.1f} days old — stale for a live move."


def score_deterministic(data, as_of=None):
    """Transparent rule-based scoring. Used for --mock and as the fallback.

    Every score is derived from the CMC numbers in `data`; nothing is invented.
    `as_of` is the reference time for the freshness criterion (event date
    in a backtest, now for a live check).
    """
    p24 = data.get("percent_change_24h", 0.0)
    p7 = data.get("percent_change_7d", 0.0)
    vol_chg = data.get("volume_change_24h", 0.0)
    mcap = data.get("market_cap", 0.0)
    vol = data.get("volume_24h", 0.0)

    scores = {}
    reasons = {}

    # 1. Momentum consistency
    if p24 * p7 > 0 and abs(p24) >= 1 and abs(p7) >= 1:
        scores["momentum_consistency"] = 2
        reasons["momentum_consistency"] = f"24h {p24:+.2f}% and 7d {p7:+.2f}% agree in direction."
    elif p24 * p7 > 0:
        scores["momentum_consistency"] = 1
        reasons["momentum_consistency"] = f"24h {p24:+.2f}% and 7d {p7:+.2f}% agree, but one leg is small."
    else:
        scores["momentum_consistency"] = 0
        reasons["momentum_consistency"] = f"24h {p24:+.2f}% and 7d {p7:+.2f}% disagree — the move is not sustained."

    # 2. Volume confirmation
    if vol_chg >= 20:
        scores["volume_confirmation"] = 2
        reasons["volume_confirmation"] = f"Volume up {vol_chg:+.1f}% in 24h — the move has participation."
    elif vol_chg >= 0:
        scores["volume_confirmation"] = 1
        reasons["volume_confirmation"] = f"Volume up only {vol_chg:+.1f}% in 24h — weak confirmation."
    else:
        scores["volume_confirmation"] = 0
        reasons["volume_confirmation"] = f"Volume down {vol_chg:+.1f}% in 24h — price moved without volume."

    # 3. Scale / liquidity proxy (market cap, plus volume/market-cap ratio)
    ratio = (vol / mcap) if mcap else 0.0
    if mcap >= 1_000_000_000 and ratio >= 0.02:
        scores["scale_liquidity"] = 2
        reasons["scale_liquidity"] = f"Market cap ${mcap:,.0f}; 24h volume is {ratio:.1%} of market cap."
    elif mcap >= 100_000_000:
        scores["scale_liquidity"] = 1
        reasons["scale_liquidity"] = f"Market cap ${mcap:,.0f} — mid-scale; thinner than large caps."
    else:
        scores["scale_liquidity"] = 0
        reasons["scale_liquidity"] = f"Market cap ${mcap:,.0f} — small cap; moves are cheap to push."

    # 4. Volatility context
    scores["volatility_context"], reasons["volatility_context"] = volatility_band(p24)

    # 5. Data freshness (against as_of: event date in a backtest, now live)
    scores["data_freshness"], reasons["data_freshness"] = _freshness_score(data.get("last_updated"), as_of=as_of)

    # 6. No-manipulation signals
    move = abs(p24)
    if vol_chg < 200 and move < 30:
        scores["no_manipulation"] = 2
        reasons["no_manipulation"] = "No extreme volume spike or parabolic move detected."
    elif vol_chg < 500 and move < 50:
        scores["no_manipulation"] = 1
        reasons["no_manipulation"] = f"Volume spike {vol_chg:+.1f}% / move {move:.2f}% is elevated — watch it."
    else:
        scores["no_manipulation"] = 0
        reasons["no_manipulation"] = f"Volume spike {vol_chg:+.1f}% with a {move:.2f}% move — looks pump-like."

    total = sum(scores.values())
    verdict = finalize_verdict(scores, reasons, vol_chg)
    return {
        "criteria": [{"name": name, "score": scores[name], "max": 2, "reason": reasons[name]} for name in CRITERIA],
        "total": total,
        "max_total": 12,
        "verdict": verdict,
        "score_out_of_12": total,
        "judge": "deterministic",
        "model": None,
    }


def _gemini_prompt(data):
    return (
        "You are a strict data-consistency judge, not a financial adviser. "
        "Score each criterion 0, 1 or 2 using ONLY the numbers below. "
        "Do not invent data. Reply with JSON only: "
        '{"scores": {"momentum_consistency": n, "volume_confirmation": n, '
        '"scale_liquidity": n, "volatility_context": n, "data_freshness": n, '
        '"no_manipulation": n}, "reasons": {"<criterion>": "<one short sentence quoting a number>"}}.\n\n'
        f"Symbol: {data.get('symbol')} ({data.get('name')})\n"
        f"Price USD: {data.get('price')}\n"
        f"Percent change 24h: {data.get('percent_change_24h')}\n"
        f"Percent change 7d: {data.get('percent_change_7d')}\n"
        f"Volume 24h USD: {data.get('volume_24h')}\n"
        f"Volume change 24h %: {data.get('volume_change_24h')}\n"
        f"Market cap USD: {data.get('market_cap')}\n"
        f"CMC last updated: {data.get('last_updated')}\n\n"
        "Scoring rules — your score MUST agree with your stated reason. "
        "momentum_consistency: 2 if 24h and 7d agree and both are at least 1%; 1 if they agree but one leg is under 1%; 0 if they disagree. "
        "volume_confirmation: 2 if volume change is at least +20%; 1 if 0 to +20%; 0 if volume fell. "
        "scale_liquidity: 2 if market cap is at least $1B and 24h volume is at least 2% of market cap; 1 if market cap is at least $100M; else 0. "
        "volatility_context: 2 if the 24h move is between 2% and 15% inclusive; 1 if 0.5-2% or 15-30%; 0 if under 0.5% or over 30%. "
        "Never say a move is 'within range' and give it less than 2. "
        "data_freshness: 2 if the quote is from the event day / very recent; 1 if a day or two old; 0 if stale or timestamped in the future. "
        "no_manipulation: 2 if volume change is under +200% and the move is under 30%; 1 if volume change is under +500% and the move is under 50%; 0 otherwise. "
        "If your reason quotes a number that falls inside a score-2 band, the score must be 2. "
        "Every reason must quote a number from the data above."
    )


def judge_with_gemini(data, api_key=None):
    """Call Gemini. Raises on any failure so the caller can fall back honestly."""
    key = api_key or os.environ.get("GEMINI_API_KEY")
    if not key:
        raise ValueError("GEMINI_API_KEY is not set.")
    body = json.dumps({
        "system_instruction": {"parts": [{"text": "Reply with JSON only. No markdown, no extra text."}]},
        "contents": [{"parts": [{"text": _gemini_prompt(data)}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0},
    }).encode()
    req = urllib.request.Request(
        f"{GEMINI_URL}?key={key}",
        data=body, headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            payload = json.load(resp)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Gemini API HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Gemini API request failed: {exc.reason}") from exc
    try:
        text = payload["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE))
        raw_scores = parsed["scores"]
        raw_reasons = parsed.get("reasons", {})
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise RuntimeError("Gemini returned output that could not be parsed as JSON scores.") from exc
    scores = {}
    for name in CRITERIA:
        value = int(raw_scores[name])
        if value not in (0, 1, 2):
            raise RuntimeError(f"Gemini returned an out-of-range score for {name}: {value}")
        scores[name] = value
    reasons = {n: str(raw_reasons.get(n, "Gemini gave no reason for this criterion."))
               for n in CRITERIA}
    enforce_volatility_consistency(scores, reasons, data.get("percent_change_24h"))
    total = sum(scores.values())
    verdict = finalize_verdict(scores, reasons, float(data.get("volume_change_24h") or 0.0))
    return {
        "criteria": [{"name": n, "score": scores[n], "max": 2, "reason": reasons[n]} for n in CRITERIA],
        "total": total,
        "max_total": 12,
        "verdict": verdict,
        "score_out_of_12": total,
        "judge": "gemini",
        "model": MODEL,
    }


def judge(data, use_mock=False, as_of=None):
    """Judge `data`. Mock/deterministic unless a Gemini key is present.

    Returns the result dict plus a `note` when Gemini was unavailable and
    the deterministic scorer was used instead — never silently relabelled.
    `as_of` is passed through to the freshness criterion (backtest only).
    """
    if use_mock:
        result = score_deterministic(data, as_of=as_of)
        result["note"] = "Mock/deterministic judge — not a Gemini verdict."
        return result
    if os.environ.get("GEMINI_API_KEY"):
        try:
            result = judge_with_gemini(data)
            result["note"] = None
            return result
        except Exception as exc:  # noqa: BLE001 — fall back honestly, with the reason
            result = score_deterministic(data, as_of=as_of)
            result["note"] = f"Gemini unavailable ({exc}); deterministic score used instead."
            return result
    result = score_deterministic(data, as_of=as_of)
    result["note"] = "No GEMINI_API_KEY set; deterministic score used instead of Gemini."
    return result
