import unittest

from src.core import FeedMonitorError
from src.main import validate_input


class InputValidationTests(unittest.TestCase):
    def test_defaults_and_deduplicates_feed_urls(self) -> None:
        options = validate_input(
            {
                "feedUrls": [
                    "https://example.com/feed",
                    "https://example.com/feed",
                ]
            }
        )

        self.assertEqual(options["feedUrls"], ["https://example.com/feed"])
        self.assertTrue(options["newItemsOnly"])
        self.assertTrue(options["fetchFullArticle"])
        self.assertEqual(options["maxItemsPerFeed"], 50)

    def test_rejects_non_http_feed(self) -> None:
        with self.assertRaisesRegex(FeedMonitorError, "Invalid feed URL"):
            validate_input({"feedUrls": ["file:///tmp/feed.xml"]})

    def test_rejects_overlap_at_chunk_size(self) -> None:
        with self.assertRaisesRegex(FeedMonitorError, "smaller than chunkSize"):
            validate_input(
                {
                    "feedUrls": ["https://example.com/feed"],
                    "chunkSize": 500,
                    "chunkOverlap": 500,
                }
            )

    def test_rejects_boolean_as_numeric_input(self) -> None:
        with self.assertRaisesRegex(FeedMonitorError, "must be an integer"):
            validate_input(
                {
                    "feedUrls": ["https://example.com/feed"],
                    "maxItemsPerFeed": True,
                }
            )


if __name__ == "__main__":
    unittest.main()
