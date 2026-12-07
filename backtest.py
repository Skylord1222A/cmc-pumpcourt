"""PumpCourt backtest — the verdict that proves itself.

The SAME Gemini judge, SAME prompt, SAME 6 criteria as the live check,
replayed over historical pump events. The judge sees ONLY data up to the
event date. The outcome is checked 7 days later.

No-look-ahead rule (enforced in code, tested in tests/test_backtest.py):
  * `snapshot_at(points, cutoff)` returns only points with
    timestamp <= cutoff. Points after the cutoff are dropped, never used.
  * An event's judge input `last_updated` must be <= its event date; if a
    snapshot is timestamped after the event date, `build_event` raises.
  * The outcome is read ONLY from the price 7 days after the event date.

Outcome rule (stated on screen and in the README):
  * held     — price 7 days later >= 90% of the event-day price
               (the move mostly survived)
  * retraced — price 7 days later <  90% of the event-day price
  * A REAL verdict is correct iff the move held.
  * A HYPE verdict is correct iff the move retraced.
  * UNCLEAR is an abstention: counted separately, never as correct/wrong.

Accuracy is reported three ways, always with n stated:
  * decided accuracy = correct / (correct + wrong), UNCLEAR excluded
  * overall accuracy = correct / all events
  * REAL precision = correct REAL calls / all REAL calls
  * HYPE accuracy  = correct HYPE calls / all HYPE calls
Baselines: "always REAL" = held / all events; "always HYPE" =
retraced / all events; random = 50% expected on a binary held/retraced
call (stated as expected, not measured).

Mock events (n=20, deterministic scorer) are labelled mock everywhere.
The Gemini backtest (n=10, the first 10 mock events) runs ONLY when a
GEMINI_API_KEY is set, and its results are cached to
data/backtest_gemini.json — never invented, never merged with the
deterministic numbers. Small-n limits are stated on screen and in the
README: n=10 Gemini is weak evidence, not a proof.
"""
import json
import os
from datetime import date, datetime, timedelta, timezone

from judge import judge, score_deterministic

# ---------------------------------------------------------------- mock events
# Each event: the judge's snapshot (data as of the event date only) plus
# the outcome 7 days later. All numbers are mock demo data — they exist so
# the backtest can run with no API key. They are NOT real market data.
# outcome_7d_pct: price change 7 days after the event date, in %.
MOCK_EVENTS = [
    # --- held, clean numbers -> REAL (correct) ---
    {"symbol": "BTC", "name": "Bitcoin", "event_date": "2026-01-15",
     "price": 97432.10, "percent_change_24h": 4.1, "percent_change_7d": 9.2,
     "volume_24h": 48_200_000_000.0, "volume_change_24h": 32.0,
     "market_cap": 1_920_000_000_000.0, "outcome_7d_pct": 6.2},
    {"symbol": "ETH", "name": "Ethereum", "event_date": "2026-02-03",
     "price": 3120.55, "percent_change_24h": 5.6, "percent_change_7d": 11.0,
     "volume_24h": 21_400_000_000.0, "volume_change_24h": 41.0,
     "market_cap": 376_000_000_000.0, "outcome_7d_pct": 4.8},
    {"symbol": "SOL", "name": "Solana", "event_date": "2026-03-10",
     "price": 142.30, "percent_change_24h": 7.8, "percent_change_7d": 14.5,
     "volume_24h": 9_800_000_000.0, "volume_change_24h": 55.0,
     "market_cap": 95_000_000_000.0, "outcome_7d_pct": 9.1},
    {"symbol": "LINK", "name": "Chainlink", "event_date": "2026-04-08",
     "price": 18.40, "percent_change_24h": 3.9, "percent_change_7d": 6.7,
     "volume_24h": 1_100_000_000.0, "volume_change_24h": 28.0,
     "market_cap": 12_000_000_000.0, "outcome_7d_pct": 3.5},
    {"symbol": "AVAX", "name": "Avalanche", "event_date": "2026-05-12",
     "price": 41.00, "percent_change_24h": 6.2, "percent_change_7d": 10.3,
     "volume_24h": 620_000_000.0, "volume_change_24h": 22.0,
     "market_cap": 9_000_000_000.0, "outcome_7d_pct": 5.0},
    {"symbol": "DOT", "name": "Polkadot", "event_date": "2026-06-02",
     "price": 7.20, "percent_change_24h": 2.8, "percent_change_7d": 5.1,
     "volume_24h": 410_000_000.0, "volume_change_24h": 18.0,
     "market_cap": 8_100_000_000.0, "outcome_7d_pct": 2.4},
    {"symbol": "ADA", "name": "Cardano", "event_date": "2026-07-14",
     "price": 0.62, "percent_change_24h": 4.4, "percent_change_7d": 7.9,
     "volume_24h": 1_400_000_000.0, "volume_change_24h": 26.0,
     "market_cap": 28_000_000_000.0, "outcome_7d_pct": 2.9},
    {"symbol": "LTC", "name": "Litecoin", "event_date": "2026-08-19",
     "price": 112.00, "percent_change_24h": 3.1, "percent_change_7d": 4.6,
     "volume_24h": 900_000_000.0, "volume_change_24h": 35.0,
     "market_cap": 7_500_000_000.0, "outcome_7d_pct": 1.8},
    {"symbol": "ATOM", "name": "Cosmos", "event_date": "2026-09-05",
     "price": 9.80, "percent_change_24h": 5.0, "percent_change_7d": 8.8,
     "volume_24h": 380_000_000.0, "volume_change_24h": 12.0,
     "market_cap": 3_900_000_000.0, "outcome_7d_pct": 4.2},
    {"symbol": "NEAR", "name": "NEAR Protocol", "event_date": "2026-10-07",
     "price": 5.40, "percent_change_24h": 6.9, "percent_change_7d": 12.1,
     "volume_24h": 480_000_000.0, "volume_change_24h": 48.0,
     "market_cap": 6_000_000_000.0, "outcome_7d_pct": 7.7},
    # --- held, but pump-like numbers -> judge says HYPE (wrong) ---
    {"symbol": "PEPE", "name": "Pepe", "event_date": "2026-03-22",
     "price": 0.000012, "percent_change_24h": 34.0, "percent_change_7d": -2.0,
     "volume_24h": 300_000_000.0, "volume_change_24h": 480.0,
     "market_cap": 45_000_000.0, "outcome_7d_pct": 1.2},
    # --- held, mixed signals -> UNCLEAR (abstain) ---
    {"symbol": "ARB", "name": "Arbitrum", "event_date": "2026-11-03",
     "price": 1.12, "percent_change_24h": 1.2, "percent_change_7d": -3.0,
     "volume_24h": 180_000_000.0, "volume_change_24h": 8.0,
     "market_cap": 2_200_000_000.0, "outcome_7d_pct": 0.8},
    # --- retraced, pump-like numbers -> HYPE (correct) ---
    {"symbol": "SHIB", "name": "Shiba Inu", "event_date": "2026-01-28",
     "price": 0.00002, "percent_change_24h": 38.0, "percent_change_7d": -6.0,
     "volume_24h": 400_000_000.0, "volume_change_24h": 610.0,
     "market_cap": 30_000_000.0, "outcome_7d_pct": -42.0},
    {"symbol": "FLOKI", "name": "Floki", "event_date": "2026-02-20",
     "price": 0.00021, "percent_change_24h": 31.5, "percent_change_7d": -4.0,
     "volume_24h": 250_000_000.0, "volume_change_24h": 520.0,
     "market_cap": 60_000_000.0, "outcome_7d_pct": -35.0},
    {"symbol": "BONK", "name": "Bonk", "event_date": "2026-05-20",
     "price": 0.00003, "percent_change_24h": 44.0, "percent_change_7d": -2.0,
     "volume_24h": 500_000_000.0, "volume_change_24h": 380.0,
     "market_cap": 90_000_000.0, "outcome_7d_pct": -51.0},
    {"symbol": "WIF", "name": "dogwifhat", "event_date": "2026-06-18",
     "price": 2.10, "percent_change_24h": 33.0, "percent_change_7d": -3.5,
     "volume_24h": 90_000_000.0, "volume_change_24h": 120.0,
     "market_cap": 80_000_000.0, "outcome_7d_pct": -28.0},
    {"symbol": "MEME", "name": "Memecoin", "event_date": "2026-09-14",
     "price": 0.00001, "percent_change_24h": 36.0, "percent_change_7d": -8.0,
     "volume_24h": 180_000_000.0, "volume_change_24h": 700.0,
     "market_cap": 25_000_000.0, "outcome_7d_pct": -47.0},
    {"symbol": "TIA", "name": "Celestia", "event_date": "2026-10-21",
     "price": 6.40, "percent_change_24h": 29.0, "percent_change_7d": -5.0,
     "volume_24h": 150_000_000.0, "volume_change_24h": 560.0,
     "market_cap": 70_000_000.0, "outcome_7d_pct": -31.0},
    # --- retraced, but clean numbers -> judge says REAL (wrong) ---
    {"symbol": "UNI", "name": "Uniswap", "event_date": "2026-04-15",
     "price": 11.20, "percent_change_24h": 4.8, "percent_change_7d": 9.5,
     "volume_24h": 420_000_000.0, "volume_change_24h": 38.0,
     "market_cap": 5_000_000_000.0, "outcome_7d_pct": -12.0},
    # --- retraced, mixed signals -> UNCLEAR (abstain) ---
    {"symbol": "OP", "name": "Optimism", "event_date": "2026-08-02",
     "price": 2.40, "percent_change_24h": 0.8, "percent_change_7d": 6.0,
     "volume_24h": 260_000_000.0, "volume_change_24h": -6.0,
     "market_cap": 3_000_000_000.0, "outcome_7d_pct": -12.0},
]

GEMINI_BACKTEST_N = 10  # first 10 mock events, Gemini only when a key is set


# ---------------------------------------------------------------- cutoff logic
def parse_date(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).date() if "T" in value else date.fromisoformat(value)


def snapshot_at(points, cutoff):
    """Return only points with timestamp <= cutoff (date or datetime).

    This is the no-look-ahead enforcement: anything after the cutoff is
    dropped and can never reach the judge. Raises if nothing is left.
    """
    cutoff_date = parse_date(cutoff) if isinstance(cutoff, str) else cutoff
    kept = []
    for point in points:
        ts = point["timestamp"]
        point_date = parse_date(ts) if isinstance(ts, str) else ts
        if point_date <= cutoff_date:
            kept.append(point)
    if not kept:
        raise ValueError("No historical points on or before the cutoff date — cannot judge without look-ahead.")
    return kept


def outcome_label(outcome_7d_pct):
    """held if the price 7 days later is >= 90% of the event-day price."""
    return "held" if outcome_7d_pct >= -10.0 else "retraced"


def is_correct(verdict, outcome):
    if verdict == "UNCLEAR":
        return None  # abstention
    if verdict == "REAL":
        return outcome == "held"
    if verdict == "HYPE":
        return outcome == "retraced"
    return None


def build_event(event):
    """Build the judge's input for one mock event, enforcing the cutoff.

    The snapshot timestamp is the event date at noon UTC; the judge's
    reference time (`as_of`) is the end of the event date, so freshness is
    scored against the event day, never against today.
    """
    event_date = date.fromisoformat(event["event_date"])
    snapshot = {
        "symbol": event["symbol"],
        "name": event["name"],
        "price": event["price"],
        "percent_change_24h": event["percent_change_24h"],
        "percent_change_7d": event["percent_change_7d"],
        "volume_24h": event["volume_24h"],
        "volume_change_24h": event["volume_change_24h"],
        "market_cap": event["market_cap"],
        "last_updated": event["event_date"] + "T12:00:00.000Z",
        "source": "mock",
    }
    # Cutoff enforcement: the snapshot must not be dated after the event.
    if parse_date(snapshot["last_updated"]) > event_date:
        raise ValueError(f"{event['symbol']}: snapshot is after the event date — look-ahead leak.")
    as_of = datetime(event_date.year, event_date.month, event_date.day, 23, 59, tzinfo=timezone.utc)
    return snapshot, as_of


def build_event_from_history(symbol, name, points, event_date):
    """Build a judge input from REAL CMC historical points.

    `points` are daily points from fetch_historical (sorted ascending).
    Only points on/before `event_date` are used; the 7d/24h changes are
    computed from the points themselves, so no future data can leak in.
    Returns (snapshot, as_of, outcome_7d_pct) or raises ValueError.
    """
    event_d = date.fromisoformat(event_date)
    kept = snapshot_at(points, event_d)
    latest = kept[-1]
    if parse_date(latest["timestamp"]) != event_d:
        raise ValueError(f"{symbol}: no historical point on the event date {event_date}.")
    # 24h change: latest price vs the previous day's point, if present.
    p24 = latest.get("percent_change_24h")
    if p24 is None and len(kept) >= 2:
        p24 = (latest["price"] / kept[-2]["price"] - 1) * 100
    # 7d change: latest price vs the point 7 days earlier, if present.
    p7 = 0.0
    week_ago = [p for p in kept if parse_date(p["timestamp"]) <= event_d - timedelta(days=7)]
    if week_ago:
        p7 = (latest["price"] / week_ago[-1]["price"] - 1) * 100
    # Outcome: price 7 days after the event date, from points AFTER it.
    later = [p for p in points if parse_date(p["timestamp"]) >= event_d + timedelta(days=7)]
    if not later:
        raise ValueError(f"{symbol}: no historical point 7 days after {event_date} — outcome unknown.")
    outcome_pct = (later[0]["price"] / latest["price"] - 1) * 100
    snapshot = {
        "symbol": symbol, "name": name, "price": latest["price"],
        "percent_change_24h": float(p24 or 0.0),
        "percent_change_7d": float(p7),
        "volume_24h": latest["volume_24h"],
        "volume_change_24h": 0.0,  # historical endpoint has no volume-change field; scored as neutral
        "market_cap": latest["market_cap"],
        "last_updated": latest["timestamp"],
        "source": "cmc",
    }
    as_of = datetime(event_d.year, event_d.month, event_d.day, 23, 59, tzinfo=timezone.utc)
    return snapshot, as_of, outcome_pct


# ---------------------------------------------------------------- accuracy
def accuracy_table(results):
    """results: list of {"verdict", "outcome", "correct" (True/False/None)}."""
    total = len(results)
    decided = [r for r in results if r["correct"] is not None]
    correct = [r for r in decided if r["correct"]]
    held = sum(1 for r in results if r["outcome"] == "held")
    retraced = total - held
    real_calls = [r for r in results if r["verdict"] == "REAL"]
    hype_calls = [r for r in results if r["verdict"] == "HYPE"]
    return {
        "n": total,
        "held": held,
        "retraced": retraced,
        "decided": len(decided),
        "abstentions": total - len(decided),
        "correct": len(correct),
        "wrong": len(decided) - len(correct),
        "decided_accuracy": round(len(correct) / len(decided), 3) if decided else None,
        "overall_accuracy": round(len(correct) / total, 3) if total else None,
        "real_precision": round(sum(1 for r in real_calls if r["correct"]) / len(real_calls), 3) if real_calls else None,
        "hype_accuracy": round(sum(1 for r in hype_calls if r["correct"]) / len(hype_calls), 3) if hype_calls else None,
        "real_calls": len(real_calls),
        "hype_calls": len(hype_calls),
        "baselines": {
            "always_real": round(held / total, 3) if total else None,
            "always_hype": round(retraced / total, 3) if total else None,
            "random_expected": 0.50,
        },
    }


def run_backtest(events, judge_fn):
    """Judge every event with `judge_fn(snapshot, as_of)` and score it.

    judge_fn returns a judge result dict (verdict, total, criteria, judge).
    Returns {"events": [...], "accuracy": {...}, "judge": ..., "source": ...}.
    """
    rows = []
    for event in events:
        snapshot, as_of = build_event(event)
        result = judge_fn(snapshot, as_of)
        outcome = outcome_label(event["outcome_7d_pct"])
        rows.append({
            "symbol": event["symbol"],
            "name": event["name"],
            "event_date": event["event_date"],
            "verdict": result["verdict"],
            "total": result["total"],
            "score_out_of_12": result["total"],
            "outcome": outcome,
            "outcome_7d_pct": event["outcome_7d_pct"],
            "correct": is_correct(result["verdict"], outcome),
            "judge": result["judge"],
            "criteria": result["criteria"],
        })
    judge_name = rows[0]["judge"] if rows else "unknown"
    return {
        "judge": judge_name,
        "source": "mock",
        "n": len(rows),
        "events": rows,
        "accuracy": accuracy_table(rows),
        "limits": ("Small-n backtest (n=%d). Mock event data, not real market "
                   "history. Do not present this accuracy as a measured "
                   "real-market result." % len(rows)),
    }


def run_deterministic_backtest(events=None):
    return run_backtest(events or MOCK_EVENTS,
                        lambda snap, as_of: score_deterministic(snap, as_of=as_of))


def run_gemini_backtest(events=None, cache_path=None):
    """Gemini backtest on the first GEMINI_BACKTEST_N events.

    Runs ONLY when GEMINI_API_KEY is set. Results are cached to
    `cache_path` (data/backtest_gemini.json) so the demo can show them
    without re-calling Gemini. Returns None when no key is set — never
    a faked Gemini result.
    """
    if not os.environ.get("GEMINI_API_KEY"):
        return None
    chosen = (events or MOCK_EVENTS)[:GEMINI_BACKTEST_N]
    result = run_backtest(chosen, lambda snap, as_of: judge(snap, as_of=as_of))
    result["source"] = "mock"
    if cache_path:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, "w") as fh:
            json.dump(result, fh, indent=2)
    return result


def load_gemini_cache(cache_path):
    if cache_path and os.path.exists(cache_path):
        with open(cache_path) as fh:
            data = json.load(fh)
        # Older caches carried a `confidence` field; total/12 is a score,
        # never a probability, so drop it on the way out.
        for event in data.get("events", []):
            event.pop("confidence", None)
            event.setdefault("score_out_of_12", event.get("total"))
        return data
    return None


def load_live_backtests(cache_path):
    """Live --live run results saved by scripts/run_backtest.py. None if absent."""
    if cache_path and os.path.exists(cache_path):
        with open(cache_path) as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else None
    return None


def save_live_backtest(cache_path, entry):
    """Upsert one live run (keyed by symbol + event_date) and return the list."""
    events = load_live_backtests(cache_path) or []
    events = [e for e in events
              if not (e.get("symbol") == entry["symbol"]
                      and e.get("event_date") == entry["event_date"])]
    events.append(entry)
    events.sort(key=lambda e: e["event_date"])
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, "w") as fh:
        json.dump(events, fh, indent=2)
    return events
