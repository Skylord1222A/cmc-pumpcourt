"""Unit tests for news.py (offline, synthetic feeds — no network).

Run: python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from news import collect, google_news_url, headline_matches, parse_feed, rate_headlines

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Test feed</title>
<item>
  <title>Lighter launches spot market for perpetuals</title>
  <link>https://example.com/lighter-spot</link>
  <pubDate>Sat, 06 Dec 2026 10:00:00 GMT</pubDate>
  <description>LIT trading expands.</description>
</item>
<item>
  <title>Litentry LIT update draws traders</title>
  <link>https://example.com/litentry-update</link>
  <pubDate>Sat, 06 Dec 2026 09:00:00 GMT</pubDate>
  <description>Litentry is a different token with the same ticker.</description>
</item>
<item>
  <title>LIT rallies as exchange listing confirmed</title>
  <link>https://example.com/lit-listing</link>
  <pubDate>Fri, 05 Dec 2026 08:00:00 GMT</pubDate>
  <description>Exchange listing for the token.</description>
</item>
<item>
  <title>Bitcoin hits a new high</title>
  <link>https://example.com/btc-high</link>
  <pubDate>Sat, 06 Dec 2026 11:00:00 GMT</pubDate>
  <description>BTC market news.</description>
</item>
<item>
  <title>Old Lighter story from last year</title>
  <link>https://example.com/lighter-old</link>
  <pubDate>Mon, 01 Jan 2024 10:00:00 GMT</pubDate>
  <description>Stale.</description>
</item>
</channel></rss>"""


def fake_fetcher(xml=RSS):
    return lambda url: xml.encode()


class TestParseFeed(unittest.TestCase):
    def test_parse_items(self):
        items = parse_feed(RSS.encode(), "CoinTelegraph")
        self.assertEqual(len(items), 5)
        self.assertEqual(items[0]["source"], "CoinTelegraph")
        self.assertIsNotNone(items[0]["published"])

    def test_invalid_xml_raises(self):
        with self.assertRaises(Exception):
            parse_feed(b"<not xml", "feed")


class TestMatching(unittest.TestCase):
    def test_name_first_match(self):
        item = {"title": "Lighter launches spot market", "summary": "", "url": "https://x/1"}
        self.assertTrue(headline_matches(item, "Lighter", "LIT", ["Litentry"]))

    def test_symbol_match_kept_without_impostor(self):
        item = {"title": "LIT rallies after listing", "summary": "", "url": "https://x/2"}
        self.assertTrue(headline_matches(item, "Lighter", "LIT", ["Litentry"]))

    def test_same_ticker_impostor_dropped(self):
        item = {"title": "Litentry LIT update draws traders",
                "summary": "Litentry is a different token.", "url": "https://x/3"}
        self.assertFalse(headline_matches(item, "Lighter", "LIT", ["Litentry"]))

    def test_lowercase_word_is_not_a_ticker(self):
        item = {"title": "I lit a candle", "summary": "", "url": "https://x/4"}
        self.assertFalse(headline_matches(item, "Lighter", "LIT", []))


class TestCollect(unittest.TestCase):
    def test_filters_by_name_symbol_recency_and_impostors(self):
        result = collect("LIT", "Lighter", alt_names=["Litentry"],
                         now=NOW, fetcher=fake_fetcher())
        titles = [h["title"] for h in result["headlines"]]
        self.assertIn("Lighter launches spot market for perpetuals", titles)
        self.assertIn("LIT rallies as exchange listing confirmed", titles)
        self.assertNotIn("Litentry LIT update draws traders", titles)
        self.assertNotIn("Bitcoin hits a new high", titles)
        self.assertNotIn("Old Lighter story from last year", titles)
        self.assertIsNone(result["note"])

    def test_duplicates_across_feeds_are_deduped(self):
        result = collect("LIT", "Lighter", alt_names=["Litentry"],
                         now=NOW, fetcher=fake_fetcher())
        self.assertEqual(len(result["headlines"]), 2)

    def test_no_match_gives_the_exact_honest_note(self):
        result = collect("ZZZ", "Nothingcoin", now=NOW, fetcher=fake_fetcher())
        self.assertEqual(result["headlines"], [])
        self.assertEqual(result["note"], "No recent news found for this token")

    def test_all_feeds_failing_is_an_error_not_fake_news(self):
        def broken(url):
            raise OSError("network down")
        result = collect("LIT", "Lighter", now=NOW, fetcher=broken)
        self.assertEqual(result["headlines"], [])
        self.assertIn("unavailable", result["error"])
        self.assertTrue(result["feed_errors"])

    def test_headlines_capped_at_five(self):
        items = "".join(
            f"<item><title>Lighter update {i}</title><link>https://example.com/l{i}</link>"
            f"<pubDate>Sat, 06 Dec 2026 0{i}:00:00 GMT</pubDate>"
            f"<description>LIT</description></item>" for i in range(1, 8))
        xml = f'<?xml version="1.0"?><rss version="2.0"><channel>{items}</channel></rss>'
        result = collect("LIT", "Lighter", now=NOW, fetcher=fake_fetcher(xml))
        self.assertEqual(len(result["headlines"]), 5)
        # newest first
        self.assertIn("update 7", result["headlines"][0]["title"])

    def test_google_news_url_contains_name_and_symbol(self):
        url = google_news_url("Lighter", "LIT")
        self.assertIn("news.google.com", url)
        self.assertIn("%22Lighter%22", url)
        self.assertIn("LIT", url)


class TestRatings(unittest.TestCase):
    def test_no_key_means_unrated_not_invented(self):
        saved = os.environ.pop("GEMINI_API_KEY", None)
        try:
            ratings, note = rate_headlines(
                [{"title": "Lighter update"}], "LIT", "Lighter")
        finally:
            if saved is not None:
                os.environ["GEMINI_API_KEY"] = saved
        self.assertIsNone(ratings)
        self.assertIn("unrated", note)

    def test_empty_headlines_rate_to_empty(self):
        ratings, note = rate_headlines([], "LIT", "Lighter")
        self.assertEqual(ratings, [])
        self.assertIsNone(note)


if __name__ == "__main__":
    unittest.main()
