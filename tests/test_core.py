import unittest

from src.core import (
    FeedItem,
    build_output_item,
    canonicalize_url,
    chunk_text,
    extract_article,
    item_key,
    parse_feed,
)


class FeedParserTests(unittest.TestCase):
    def test_parses_rss_and_atom_links(self) -> None:
        rss = b"""<?xml version="1.0"?>
        <rss><channel>
          <item>
            <title>First item</title>
            <link>https://example.com/one?utm_source=feed</link>
            <pubDate>Sat, 06 Dec 2025 08:00:00 GMT</pubDate>
            <description><![CDATA[<p>A short summary.</p>]]></description>
          </item>
        </channel></rss>"""

        items = parse_feed(rss, "https://example.com/feed")

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "First item")
        self.assertEqual(items[0].summary, "A short summary.")
        self.assertEqual(items[0].url, "https://example.com/one?utm_source=feed")
        self.assertTrue(items[0].published_at.startswith("2025-12-06"))

    def test_parses_json_feed(self) -> None:
        feed = b"""{
          "version": "https://jsonfeed.org/version/1.1",
          "items": [{
            "id": "post-1",
            "url": "https://example.com/post-1",
            "title": "JSON item",
            "summary": "<p>Useful summary</p>",
            "content_text": "Full post text",
            "tags": ["AI"]
          }]
        }"""

        items = parse_feed(feed, "https://example.com/feed.json")

        self.assertEqual(items[0].title, "JSON item")
        self.assertEqual(items[0].summary, "Useful summary")
        self.assertEqual(items[0].categories, ["AI"])

    def test_parses_atom_content_and_resolves_relative_link(self) -> None:
        atom = b"""<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <id>tag:example.com,2025:post-1</id>
            <title>Atom item</title>
            <link rel="alternate" href="/post-1"/>
            <updated>2025-12-06T08:00:00Z</updated>
            <author><name>Ada</name></author>
            <content type="html">&lt;p&gt;Atom body&lt;/p&gt;</content>
          </entry>
        </feed>"""

        items = parse_feed(atom, "https://example.com/feed.atom")

        self.assertEqual(items[0].url, "https://example.com/post-1")
        self.assertEqual(items[0].author, "Ada")
        self.assertEqual(items[0].published_at, "2025-12-06T08:00:00+00:00")
        self.assertIn("Atom body", items[0].feed_content)

    def test_canonical_url_deduplicates_tracking_variants(self) -> None:
        first = canonicalize_url(
            "https://EXAMPLE.com/article/?utm_source=feed&ref=twitter#comments"
        )
        second = canonicalize_url("https://example.com/article")

        self.assertEqual(first, second)

    def test_canonical_url_preserves_meaningful_query_parameters(self) -> None:
        url = canonicalize_url(
            "https://example.com/search?q=ai-news&page=2&utm_source=rss"
        )

        self.assertEqual(url, "https://example.com/search?q=ai-news&page=2")

    def test_item_key_uses_canonical_url_across_feeds(self) -> None:
        base = {
            "feed_url": "https://one.example/rss",
            "title": "Same article",
            "url": "https://example.com/story",
            "published_at": None,
            "author": None,
            "categories": [],
            "summary": "",
            "feed_content": "",
            "guid": "different-guid",
        }
        other = FeedItem(**{**base, "feed_url": "https://two.example/rss"})
        tracked = FeedItem(
            **{
                **base,
                "url": "https://example.com/story?utm_campaign=test",
                "guid": "another-guid",
            }
        )

        self.assertEqual(item_key(other), item_key(tracked))

    def test_extracts_article_container_and_removes_navigation(self) -> None:
        html = """
          <html><body>
            <nav>Navigation noise</nav>
            <article>
              <h1>Useful article</h1>
              <p>{}</p>
            </article>
          </body></html>
        """.format(" ".join(["substantial content"] * 30))

        extracted = extract_article(html, "https://example.com/article")

        self.assertIsNotNone(extracted)
        plain_text, markdown = extracted
        self.assertNotIn("Navigation noise", plain_text)
        self.assertIn("# Useful article", markdown)

    def test_chunks_with_overlap(self) -> None:
        text = " ".join(f"word{i}" for i in range(100))

        chunks = chunk_text(text, 120, 20)

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 120 for chunk in chunks))
        self.assertTrue(set(chunks[0].split()) & set(chunks[1].split()))

    def test_chunks_without_overlap_progresses(self) -> None:
        text = " ".join(f"word{i}" for i in range(100))

        chunks = chunk_text(text, 120, 0)

        self.assertGreater(len(chunks), 1)
        self.assertEqual(" ".join(chunks), text)

    def test_rejects_html_page_masquerading_as_feed(self) -> None:
        with self.assertRaisesRegex(Exception, "web page instead"):
            parse_feed(
                b"<!DOCTYPE html><html><body>Not a feed</body></html>",
                "https://example.com/feed",
            )

    def test_rejects_json_feed_without_items(self) -> None:
        with self.assertRaisesRegex(Exception, "items array"):
            parse_feed(b'{"version": "1.1"}', "https://example.com/feed.json")

    def test_invalid_rfc_and_iso_date_is_preserved(self) -> None:
        feed = b"""<?xml version="1.0"?>
        <rss><channel><item>
          <title>Unknown date</title>
          <link>https://example.com/date</link>
          <pubDate>not-a-real-date</pubDate>
        </item></channel></rss>"""

        items = parse_feed(feed, "https://example.com/feed")

        self.assertEqual(items[0].published_at, "not-a-real-date")

    def test_builds_ai_ready_item_from_feed_fallback(self) -> None:
        item = FeedItem(
            feed_url="https://example.com/feed",
            title="Example",
            url="https://example.com/story",
            published_at="2025-12-06T08:00:00+00:00",
            author="Ada",
            categories=["AI"],
            summary="Summary",
            feed_content="<p>Feed body with details.</p>",
            guid="1",
        )

        output = build_output_item(item, None, 200, 20, True)

        self.assertEqual(output["content_source"], "feed")
        self.assertEqual(output["plain_text"], "Feed body with details.")
        self.assertEqual(len(output["chunks"]), 1)
        self.assertEqual(output["source_domain"], "example.com")


if __name__ == "__main__":
    unittest.main()
