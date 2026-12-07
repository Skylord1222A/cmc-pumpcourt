"""CoinMarketCap Pro API client — Python standard library only.

Endpoints used (named explicitly, as the CMC rules require):
  GET /v2/cryptocurrency/quotes/latest?symbol=BTC&convert=USD
      — live check (free Basic plan)
  GET /v3/cryptocurrency/quotes/historical?symbol=BTC&time_start=...&time_end=...&interval=daily&convert=USD
      — backtest (free Basic plan: 1 year of daily history, 1 credit per
        100 points). Do NOT use OHLCV historical — it starts at Startup.
  GET /v1/cryptocurrency/listings/latest?limit=100&convert=USD
      — event universe (top movers)
  GET /v1/global-metrics/quotes/latest — regime context
  GET /v3/fear-and-greed/latest — regime context (Fear & Greed index)

Key comes from the CMC_API_KEY environment variable only. Never put a
key in this file, in the frontend, or in any committed file.

Every live call is recorded in EVIDENCE_LOG (endpoint, timestamp,
credit count, HTTP status, raw-response excerpt) so a judge can see
proof of a real API call. The log holds metadata and excerpts only —
never the API key.
"""
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE_URL = "https://pro-api.coinmarketcap.com"
TIMEOUT_SECONDS = 30

# In-memory evidence log of live CMC calls (reset per process run).
EVIDENCE_LOG = []


def _log_evidence(endpoint, status_code, credit_count, excerpt):
    EVIDENCE_LOG.append({
        "endpoint": endpoint,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "http_status": status_code,
        "credit_count": credit_count,
        "response_excerpt": excerpt,
    })
    return EVIDENCE_LOG[-1]


class CMCError(Exception):
    """Raised when the CMC API cannot be used (missing key, HTTP error, bad data)."""


def mock_quote(symbol="BTC"):
    """Clearly labelled demo data. Used only when ?mock=1 is requested.

    No number here is real market data. It exists so the app, judge and
    demo can run with no API key at all.
    """
    fixtures = {
        "BTC": {
            "symbol": "BTC", "name": "Bitcoin", "cmc_rank": 1,
            "price": 97432.10, "percent_change_24h": 3.42,
            "percent_change_7d": 8.15, "volume_24h": 48200000000.0,
            "volume_change_24h": 24.6, "market_cap": 1920000000000.0,
            "circulating_supply": 19700000.0,
            "last_updated": "2026-12-06T22:00:00.000Z",
        },
        "ETH": {
            "symbol": "ETH", "name": "Ethereum", "cmc_rank": 2,
            "price": 3120.55, "percent_change_24h": -1.84,
            "percent_change_7d": -4.20, "volume_24h": 21400000000.0,
            "volume_change_24h": -8.3, "market_cap": 376000000000.0,
            "circulating_supply": 120500000.0,
            "last_updated": "2026-12-06T22:00:00.000Z",
        },
        "SOL": {
            "symbol": "SOL", "name": "Solana", "cmc_rank": 5,
            "price": 142.30, "percent_change_24h": 18.90,
            "percent_change_7d": 31.40, "volume_24h": 9800000000.0,
            "volume_change_24h": 412.0, "market_cap": 73000000000.0,
            "circulating_supply": 513000000.0,
            "last_updated": "2026-12-06T22:00:00.000Z",
        },
    }
    data = dict(fixtures.get(symbol.upper(), fixtures["BTC"]))
    if symbol.upper() not in fixtures:
        data["symbol"] = symbol.upper()
        data["name"] = symbol.upper() + " (mock)"
    data["source"] = "mock"
    return data


def parse_quote(payload, symbol):
    """Extract the fields PumpCourt needs from a CMC quotes/latest response.

    Raises CMCError if the symbol is absent or the quote is malformed.
    """
    try:
        entry = payload["data"][symbol.upper()][0]
        q = entry["quote"]["USD"]
    except (KeyError, IndexError, TypeError) as exc:
        raise CMCError(f"CMC response has no usable quote for {symbol.upper()}") from exc
    try:
        return {
            "symbol": entry["symbol"],
            "name": entry["name"],
            "cmc_rank": entry.get("cmc_rank"),
            "price": float(q["price"]),
            "percent_change_24h": float(q["percent_change_24h"]),
            "percent_change_7d": float(q["percent_change_7d"]),
            "volume_24h": float(q["volume_24h"]),
            "volume_change_24h": float(q["volume_change_24h"]),
            "market_cap": float(q["market_cap"]),
            "circulating_supply": float(q["circulating_supply"]) if q.get("circulating_supply") is not None else None,
            "last_updated": q.get("last_updated"),
            "source": "cmc",
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise CMCError(f"CMC quote for {symbol.upper()} is missing a numeric field") from exc


def _get(path, api_key=None):
    """One authenticated GET to the CMC Pro API. Returns (payload, evidence).

    Raises CMCError on any failure. The evidence entry is recorded before
    returning, even for error payloads that still carry a status block.
    """
    key = api_key or os.environ.get("CMC_API_KEY")
    if not key:
        raise CMCError("CMC_API_KEY is not set. Set it in your environment, or use ?mock=1 for demo data.")
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(url, headers={
        "X-CMC_PRO_API_KEY": key,
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            payload = json.load(resp)
            status_code = resp.status
    except urllib.error.HTTPError as exc:
        try:
            payload = json.load(exc)
        except Exception:
            payload = {}
        status = payload.get("status", {}) if isinstance(payload, dict) else {}
        _log_evidence(path, exc.code, status.get("credit_count"),
                      (status.get("error_message") or exc.reason)[:200])
        raise CMCError(f"CMC API HTTP {exc.code}: {status.get('error_message') or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise CMCError(f"CMC API request failed: {exc.reason}") from exc
    status = payload.get("status", {}) if isinstance(payload, dict) else {}
    _log_evidence(path, status_code, status.get("credit_count"),
                  json.dumps(payload)[:300])
    # CMC sometimes returns error_code as the string "0" (e.g. fear-and-greed).
    if status.get("error_code") not in (None, 0, "0"):
        raise CMCError(f"CMC API error: {status.get('error_message', 'unknown error')}")
    return payload


def fetch_quote(symbol, api_key=None):
    """Fetch one live quote from the CMC Pro API. Key from env only."""
    symbol = symbol.strip().upper()
    if not symbol.isalnum() or len(symbol) > 10:
        raise CMCError("Symbol must be 1-10 alphanumeric characters (e.g. BTC).")
    payload = _get(f"/v2/cryptocurrency/quotes/latest?symbol={symbol}&convert=USD", api_key)
    return parse_quote(payload, symbol)


_SYMBOL_NAMES_CACHE = {}


def fetch_symbol_names(symbol, api_key=None):
    """All asset names that share `symbol` from /v1/cryptocurrency/map.

    Used to drop news headlines that are clearly about a different asset
    with the same ticker. Cached per process; fails soft (returns []) so
    news matching still works without a CMC key.
    """
    symbol = symbol.strip().upper()
    if symbol in _SYMBOL_NAMES_CACHE:
        return _SYMBOL_NAMES_CACHE[symbol]
    try:
        payload = _get(f"/v1/cryptocurrency/map?symbol={symbol}&limit=100", api_key)
        names = [str(entry["name"]) for entry in payload.get("data") or []
                 if isinstance(entry, dict) and entry.get("name")]
    except CMCError:
        return []
    _SYMBOL_NAMES_CACHE[symbol] = names
    return names


def _max_market_cap(entry):
    best = 0.0
    for quote_entry in entry.get("quotes") or []:
        try:
            best = max(best, float(quote_entry["quote"]["USD"].get("market_cap") or 0.0))
        except (KeyError, TypeError, ValueError):
            continue
    return best


def parse_historical(payload, symbol):
    """Extract daily points from a /v3/cryptocurrency/quotes/historical response.

    Returns a list of {"timestamp", "price", "volume_24h", "market_cap",
    "percent_change_24h"} sorted by timestamp ascending. Raises CMCError
    if the shape is unusable or no points are present.
    """
    try:
        data = payload["data"]
    except (KeyError, TypeError) as exc:
        raise CMCError(f"CMC historical response has no quotes for {symbol.upper()}") from exc
    # v1 returns {"quotes": [...]}; v3 with symbol= returns {"<SYMBOL>": [<entry>]}
    # and v3 with id= returns {"<id>": <entry>}, where an entry holds "quotes".
    entries = []
    if isinstance(data, dict) and isinstance(data.get("quotes"), list):
        entries = [data]
    elif isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list):
                entries.extend(e for e in value if isinstance(e, dict))
            elif isinstance(value, dict):
                entries.append(value)
        matching = [e for e in entries if str(e.get("symbol", "")).upper() == symbol.upper()]
        if matching:
            # symbol= is ambiguous (many tokens share a ticker, e.g. "BTC"),
            # so keep the canonical asset: the one with the largest market cap.
            entries = [max(matching, key=_max_market_cap)]
    elif isinstance(data, list):
        entries = [e for e in data if isinstance(e, dict)]
    points = []
    for entry in entries:
        for quote_entry in entry.get("quotes") or []:
            try:
                q = quote_entry["quote"]["USD"]
                points.append({
                    "timestamp": quote_entry["timestamp"],
                    "price": float(q["price"]),
                    "volume_24h": float(q["volume_24h"]),
                    "market_cap": float(q["market_cap"]),
                    "percent_change_24h": float(q.get("percent_change_24h") or 0.0),
                })
            except (KeyError, TypeError, ValueError):
                continue
    if not points:
        raise CMCError(f"CMC historical response has no usable points for {symbol.upper()}")
    points.sort(key=lambda p: p["timestamp"])
    return points


def fetch_historical(symbol, time_start, time_end, interval="daily", api_key=None):
    """Fetch daily historical quotes. time_start/time_end are ISO dates
    (YYYY-MM-DD). Free Basic plan: 1 year of daily history."""
    symbol = symbol.strip().upper()
    if not symbol.isalnum() or len(symbol) > 10:
        raise CMCError("Symbol must be 1-10 alphanumeric characters (e.g. BTC).")
    path = (f"/v3/cryptocurrency/quotes/historical?symbol={symbol}"
            f"&time_start={time_start}&time_end={time_end}"
            f"&interval={interval}&convert=USD")
    payload = _get(path, api_key)
    return parse_historical(payload, symbol)


def fetch_listings(limit=100, api_key=None):
    """Top movers / event universe: /v1/cryptocurrency/listings/latest."""
    payload = _get(f"/v1/cryptocurrency/listings/latest?limit={int(limit)}&convert=USD", api_key)
    try:
        return [{"symbol": e["symbol"], "name": e["name"],
                 "percent_change_24h": e["quote"]["USD"]["percent_change_24h"],
                 "price": e["quote"]["USD"]["price"]}
                for e in payload["data"]]
    except (KeyError, TypeError) as exc:
        raise CMCError("CMC listings response is malformed") from exc


def fetch_regime(api_key=None):
    """Regime context: global metrics + Fear & Greed index."""
    metrics = _get("/v1/global-metrics/quotes/latest", api_key)
    fng = _get("/v3/fear-and-greed/latest", api_key)
    try:
        btc_dom = metrics["data"]["btc_dominance"]
        total_mcap = metrics["data"]["quote"]["USD"]["total_market_cap"]
    except (KeyError, TypeError):
        btc_dom, total_mcap = None, None
    try:
        fng_entry = fng["data"][0] if isinstance(fng.get("data"), list) else fng["data"]
        fng_value = fng_entry.get("value")
        fng_label = fng_entry.get("value_classification")
    except (KeyError, TypeError, IndexError):
        fng_value, fng_label = None, None
    return {
        "btc_dominance": btc_dom,
        "total_market_cap_usd": total_mcap,
        "fear_and_greed": fng_value,
        "fear_and_greed_label": fng_label,
        "source": "cmc",
    }
