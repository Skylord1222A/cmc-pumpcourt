"""Run the PumpCourt backtest and print the measured accuracy.

Usage:
  python3 scripts/run_backtest.py            # deterministic, n=20 mock events
  python3 scripts/run_backtest.py --gemini   # also Gemini, n=10 (needs GEMINI_API_KEY)
  python3 scripts/run_backtest.py --live SYMBOL --date YYYY-MM-DD
      # rebuild one event from REAL CMC historical data (needs CMC_API_KEY);
      # judges it with Gemini if set, else deterministic. The outcome is
      # read from the price 7 days after the date — the date must be at
      # least 7 days in the past.

No keys needed for the default mock run. Gemini results are shown
SEPARATELY from deterministic results, never merged. If no Gemini key is
set, --gemini reports "not run" instead of inventing a Gemini result.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backtest import (GEMINI_BACKTEST_N, MOCK_EVENTS, accuracy_table,
                      build_event_from_history, is_correct, outcome_label,
                      run_deterministic_backtest, run_gemini_backtest,
                      save_live_backtest)
from cmc import fetch_historical
from judge import judge

CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "backtest_gemini.json")
LIVE_CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "live_backtests.json")


def _print_result(result, title):
    acc = result["accuracy"]
    print(f"\n== {title} ==")
    print(f"Judge: {result['judge']} | source: {result['source']} | n={result['n']}")
    print(f"Decided accuracy: {acc['decided_accuracy']} "
          f"({acc['correct']}/{acc['decided']} decided; {acc['abstentions']} abstentions)")
    print(f"Overall accuracy: {acc['overall_accuracy']} ({acc['correct']}/{acc['n']})")
    print(f"REAL precision: {acc['real_precision']} ({acc['real_calls']} REAL calls) | "
          f"HYPE accuracy: {acc['hype_accuracy']} ({acc['hype_calls']} HYPE calls)")
    print(f"Baselines: always REAL {acc['baselines']['always_real']} | "
          f"always HYPE {acc['baselines']['always_hype']} | "
          f"random (expected) {acc['baselines']['random_expected']}")
    print(f"Limits: {result['limits']}")
    for row in result["events"]:
        mark = "correct" if row["correct"] is True else ("wrong" if row["correct"] is False else "abstain")
        print(f"  {row['event_date']} {row['symbol']:6} {row['verdict']:7} {row['total']:2}/12 "
              f"outcome={row['outcome']} ({row['outcome_7d_pct']:+.1f}% in 7d) [{mark}]")


def main():
    parser = argparse.ArgumentParser(description="PumpCourt backtest runner")
    parser.add_argument("--gemini", action="store_true", help="also run the n=10 Gemini backtest")
    parser.add_argument("--live", metavar="SYMBOL", help="rebuild one event from real CMC history")
    parser.add_argument("--date", metavar="YYYY-MM-DD", help="event date for --live (7+ days ago)")
    args = parser.parse_args()

    if args.live:
        if not args.date:
            print("Error: --live needs --date YYYY-MM-DD (at least 7 days in the past).")
            return 2
        symbol = args.live.upper()
        # CMC's daily series starts after time_start, so fetch 8 days earlier
        # to include the event day and a point a week before it (7d momentum).
        # The cutoff in backtest.snapshot_at still drops everything after the
        # event date.
        points = fetch_historical(symbol, _minus_days(args.date, 8), _plus_days(args.date, 8))
        snapshot, as_of, outcome_pct = build_event_from_history(symbol, symbol, points, args.date)
        result = judge(snapshot, as_of=as_of)
        outcome = outcome_label(outcome_pct)
        print(f"{symbol} on {args.date} (live CMC history): {result['verdict']} {result['total']}/12, "
              f"judge={result['judge']}, outcome={outcome} ({outcome_pct:+.1f}% in 7d), "
              f"correct={is_correct(result['verdict'], outcome)}")
        print(f"Evidence: {snapshot['source']} data, last updated {snapshot['last_updated']}. "
              "No future data was used — the snapshot uses points on/before the event date only.")
        save_live_backtest(LIVE_CACHE_PATH, {
            "symbol": symbol,
            "event_date": args.date,
            "verdict": result["verdict"],
            "total": result["total"],
            "score_out_of_12": result["total"],
            "judge": result["judge"],
            "model": result.get("model"),
            "outcome": outcome,
            "outcome_7d_pct": round(outcome_pct, 3),
            "correct": is_correct(result["verdict"], outcome),
            "snapshot_last_updated": snapshot["last_updated"],
            "source": "cmc",
        })
        print(f"Saved live evidence to {LIVE_CACHE_PATH}")
        return 0

    det = run_deterministic_backtest()
    _print_result(det, f"Deterministic backtest (mock events, n={det['n']})")

    if args.gemini:
        gem = run_gemini_backtest(cache_path=CACHE_PATH)
        if gem is None:
            print("\n== Gemini backtest (n=%d) ==\nNOT RUN — GEMINI_API_KEY is not set. "
                  "No Gemini backtest result is claimed." % GEMINI_BACKTEST_N)
        else:
            _print_result(gem, f"Gemini backtest (mock events, n={gem['n']}, cached to data/backtest_gemini.json)")
    return 0


def _plus_days(date_str, days):
    from datetime import date, timedelta
    return (date.fromisoformat(date_str) + timedelta(days=days)).isoformat()


def _minus_days(date_str, days):
    from datetime import date, timedelta
    return (date.fromisoformat(date_str) - timedelta(days=days)).isoformat()


if __name__ == "__main__":
    raise SystemExit(main())
