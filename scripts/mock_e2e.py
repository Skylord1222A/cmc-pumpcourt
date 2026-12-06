"""Mock end-to-end run: mock CMC data -> judge -> printed verdict.
Run: python3 scripts/mock_e2e.py [SYMBOL] — no API keys needed.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cmc import mock_quote
from judge import judge


def main():
    for symbol in sys.argv[1:] or ["BTC", "ETH", "SOL"]:
        data = mock_quote(symbol)
        result = judge(data, use_mock=True)
        print(f"{data['name']} ({data['symbol']}): {result['verdict']} "
              f"{result['total']}/12, confidence {result['confidence']:.2f} "
              f"[source={data['source']}, judge={result['judge']}]")
        for criterion in result["criteria"]:
            print(f"  {criterion['name']}: {criterion['score']}/2 — {criterion['reason']}")
        print(f"  Note: {result['note']}")


if __name__ == "__main__":
    main()
