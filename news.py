"""Live crypto news for one token — free RSS feeds, no API key.

Feeds (only the ones that actually respond from this network; CoinDesk's
feed sits behind a bot checkpoint and is not used):
  * CoinTelegraph RSS  https://cointelegraph.com/rss
  * Google News RSS    https://news.google.com/rss/search?q=...

Matching rules, in order:
  1. Full token name match (word boundary) wins — "Lighter" for LIT.
  2. Otherwise the uppercase ticker must appear in the title, and the
     headline must not name a DIFFERENT asset that shares the ticker
     (alt_names from the CMC symbol map), so "Litentry surges" is dropped
     for Lighter/LIT.
  3. Only headlines published in the last 7 days are kept.

Only real, fetched headlines are ever returned. There are no mock
headlines in this module: mock mode hides the news section entirely.
Gemini ratings are advisory context only — they never touch the verdict
score.
"""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from judge import GEMINI_URL, TIMEOUT_SECONDS

MAX_HEADLINES = 5
WINDOW_DAYS = 7
USER_AGENT = "PumpCourt/1.0 (crypto news reader)"

COINTELEGRAPH_RSS = "https://cointelegraph.com/rss"


def google_news_url(name, symbol):
    query = f'"{name}" {symbol} crypto' if name else f"{symbol} crypto"
    params = urllib.parse.urlencode({"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    return "https://news.google.com/rss/search?" + params


def _http_get(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/rss+xml, application/xml, text/xml, */*",
    })
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
        return resp.read()


def _text(element, tag):
    child = element.find(tag)
    if child is None or child.text is None:
        return ""
    return child.text.strip()


def _parse_date(value):
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def parse_feed(xml_bytes, feed_name):
    """Parse an RSS 2.0 feed into headline dicts. Raises on invalid XML."""
    root = ET.fromstring(xml_bytes)
    items = []
    for item in root.iter("item"):
        title = _text(item, "title")
        link = _text(item, "link")
        if not title or not link:
            continue
        source = _text(item, "source") or feed_name
        summary = re.sub(r"<[^>]+>", " ", _text(item, "description"))
        items.append({
            "title": title,
            "url": link,
            "source": source,
            "published": _parse_date(_text(item, "pubDate")),
            "summary": summary,
        })
    return items


def _word_pattern(term):
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", re.IGNORECASE)


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def headline_matches(item, name, symbol, alt_names):
    """Name-first matching; symbol-only matches are dropped when the same
    headline clearly names a different asset with the same ticker."""
    haystack = f"{item['title']} {item['summary']}"
    if name and _word_pattern(name).search(haystack):
        return True
    slug = _slug(name) if name else ""
    if slug and slug in item["url"].lower():
        return True
    if not re.search(r"(?<![A-Za-z0-9])" + re.escape(symbol) + r"(?![A-Za-z0-9])", item["title"]):
        return False
    for alt in alt_names:
        if alt and alt.lower() != (name or "").lower() and _word_pattern(alt).search(haystack):
            return False
    return True


def collect(symbol, name=None, alt_names=None, now=None, fetcher=None):
    """Fetch, filter and return up to MAX_HEADLINES real headlines.

    Returns {"headlines": [...], "note": str|None, "error": str|None}.
    `error` is set only when every feed failed (not when feeds worked but
    nothing matched — that is the honest "no recent news" state).
    """
    symbol = symbol.strip().upper()
    name = (name or "").strip()
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=WINDOW_DAYS)
    fetch = fetcher or _http_get

    feeds = [
        ("CoinTelegraph", COINTELEGRAPH_RSS),
        ("Google News", google_news_url(name, symbol)),
    ]
    items, feed_errors = [], []
    for feed_name, url in feeds:
        try:
            items.extend(parse_feed(fetch(url), feed_name))
        except Exception as exc:  # noqa: BLE001 — one bad feed must not kill the section
            feed_errors.append(f"{feed_name}: {exc}")
    if not items:
        return {
            "headlines": [],
            "note": None,
            "error": "News feeds unavailable — live headlines could not be fetched.",
            "feed_errors": feed_errors,
        }

    matched, seen = [], set()
    for item in items:
        published = item.get("published")
        if published is None or published < cutoff:
            continue
        if published > now + timedelta(hours=1):  # future-dated feed entry
            continue
        if not headline_matches(item, name, symbol, alt_names or []):
            continue
        key = re.sub(r"\W+", "", item["title"].lower())
        if key in seen:
            continue
        seen.add(key)
        matched.append(item)
    matched.sort(key=lambda i: i["published"], reverse=True)
    matched = matched[:MAX_HEADLINES]

    headlines = [{
        "title": item["title"],
        "url": item["url"],
        "source": item["source"],
        "published": item["published"].isoformat().replace("+00:00", "Z"),
    } for item in matched]
    return {
        "headlines": headlines,
        "note": None if headlines else "No recent news found for this token",
        "error": None,
    }


def _rate_prompt(symbol, name, headlines):
    lines = "\n".join(f"{i + 1}. {h['title']}" for i, h in enumerate(headlines))
    return (
        f"You are rating real news headlines for their likely short-term price "
        f"impact on {symbol} ({name}). Use only the headline text; do not invent facts. "
        'Reply with JSON only: {"ratings": [{"index": 0, "rating": "UP|DOWN|NEUTRAL", '
        '"reason": "<one short line>"}]}. One entry per headline, same order. '
        "NEUTRAL if the headline does not clearly point up or down.\n\n"
        f"Headlines:\n{lines}"
    )


def rate_headlines(headlines, symbol, name, api_key=None):
    """Ask Gemini for an UP/DOWN/NEUTRAL rating per headline.

    Returns (ratings|None, note|None). On any failure returns
    (None, reason) — never a fabricated rating. Ratings are context only
    and never feed the verdict score.
    """
    if not headlines:
        return [], None
    key = api_key or os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, "Gemini is not configured; headlines are unrated."
    body = json.dumps({
        "system_instruction": {"parts": [{"text": "Reply with JSON only. No markdown, no extra text."}]},
        "contents": [{"parts": [{"text": _rate_prompt(symbol, name, headlines)}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0},
    }).encode()
    req = urllib.request.Request(
        f"{GEMINI_URL}?key={key}",
        data=body, headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            payload = json.load(resp)
        text = payload["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE))
        by_index = {int(r["index"]): r for r in parsed["ratings"]}
    except (urllib.error.HTTPError, urllib.error.URLError, KeyError, IndexError,
            TypeError, ValueError) as exc:
        return None, f"Gemini could not rate these headlines ({exc})."
    ratings = []
    for i in range(len(headlines)):
        entry = by_index.get(i) or {}
        rating = str(entry.get("rating", "")).upper()
        if rating not in ("UP", "DOWN", "NEUTRAL"):
            rating = "NEUTRAL"
            reason = "Gemini returned no usable rating."
        else:
            reason = str(entry.get("reason") or "Gemini gave no reason.")
        ratings.append({"rating": rating, "reason": reason})
    return ratings, None
