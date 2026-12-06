"""Apify Actor entry point for AI Feed Monitor."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import urlparse

import httpx
from apify import Actor, Event

from .core import (
    FeedItem,
    FeedMonitorError,
    build_output_item,
    extract_article,
    item_key,
    parse_feed,
)


STATE_STORE = "ai-feed-monitor-state"
SEEN_ITEMS_KEY = "seen-item-keys"
MAX_SEEN_ITEMS = 100_000


def validate_input(actor_input: Any) -> dict[str, Any]:
    if not isinstance(actor_input, dict):
        raise FeedMonitorError("Input must be an object.")

    feed_urls = actor_input.get("feedUrls")
    if (
        not isinstance(feed_urls, list)
        or not feed_urls
        or any(not isinstance(value, str) or not value.strip() for value in feed_urls)
    ):
        raise FeedMonitorError("feedUrls must contain at least one URL.")
    normalized_urls: list[str] = []
    for value in feed_urls:
        url = value.strip()
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise FeedMonitorError(f"Invalid feed URL: {url}")
        normalized_urls.append(url)

    new_items_only = actor_input.get("newItemsOnly", True)
    fetch_full_article = actor_input.get("fetchFullArticle", True)
    chunk_for_rag = actor_input.get("chunkForRag", True)
    max_items = actor_input.get("maxItemsPerFeed", 50)
    chunk_size = actor_input.get("chunkSize", 1500)
    chunk_overlap = actor_input.get("chunkOverlap", 150)
    concurrency = actor_input.get("concurrency", 5)
    timeout_seconds = actor_input.get("timeoutSeconds", 20)
    for name, value in (
        ("newItemsOnly", new_items_only),
        ("fetchFullArticle", fetch_full_article),
        ("chunkForRag", chunk_for_rag),
    ):
        if not isinstance(value, bool):
            raise FeedMonitorError(f"{name} must be true or false.")
    for name, value, minimum, maximum in (
        ("maxItemsPerFeed", max_items, 1, 500),
        ("chunkSize", chunk_size, 200, 10_000),
        ("chunkOverlap", chunk_overlap, 0, 2000),
        ("concurrency", concurrency, 1, 20),
        ("timeoutSeconds", timeout_seconds, 5, 120),
    ):
        if not isinstance(value, int) or isinstance(value, bool):
            raise FeedMonitorError(f"{name} must be an integer.")
        if not minimum <= value <= maximum:
            raise FeedMonitorError(f"{name} must be between {minimum} and {maximum}.")
    if chunk_overlap >= chunk_size:
        raise FeedMonitorError("chunkOverlap must be smaller than chunkSize.")

    return {
        "feedUrls": list(dict.fromkeys(normalized_urls)),
        "newItemsOnly": new_items_only,
        "fetchFullArticle": fetch_full_article,
        "chunkForRag": chunk_for_rag,
        "maxItemsPerFeed": max_items,
        "chunkSize": chunk_size,
        "chunkOverlap": chunk_overlap,
        "concurrency": concurrency,
        "timeoutSeconds": timeout_seconds,
    }


async def fetch_bytes(client: httpx.AsyncClient, url: str) -> bytes:
    try:
        response = await client.get(url)
        response.raise_for_status()
        return response.content
    except httpx.HTTPStatusError as exc:
        raise FeedMonitorError(
            f"Request failed with HTTP {exc.response.status_code} for {url}."
        ) from exc
    except httpx.HTTPError as exc:
        raise FeedMonitorError(f"Unable to download {url}.") from exc


async def main() -> None:
    """Run the AI Feed Monitor Actor."""
    async with Actor:
        async def handle_aborting() -> None:
            Actor.log.warning("Actor abort requested; stopping gracefully.")
            await Actor.exit()

        Actor.on(Event.ABORTING, handle_aborting)
        try:
            options = validate_input(await Actor.get_input())
            state_store = await Actor.open_key_value_store(name=STATE_STORE)
            raw_seen = await state_store.get_value(SEEN_ITEMS_KEY, [])
            seen_keys = list(raw_seen) if isinstance(raw_seen, list) else []
            seen_set = set(seen_keys)

            feed_items: list[FeedItem] = []
            failed_feeds: list[dict[str, str]] = []
            limits = httpx.Limits(
                max_connections=max(5, options["concurrency"]),
                max_keepalive_connections=options["concurrency"],
            )
            headers = {
                "User-Agent": "Apify-AI-Feed-Monitor/1.0",
                "Accept": "application/rss+xml, application/atom+xml, "
                "application/feed+json, application/json, application/xml, "
                "text/xml;q=0.9, */*;q=0.1",
            }
            async with httpx.AsyncClient(
                timeout=options["timeoutSeconds"],
                follow_redirects=True,
                headers=headers,
                limits=limits,
            ) as client:
                for feed_url in options["feedUrls"]:
                    try:
                        items = parse_feed(await fetch_bytes(client, feed_url), feed_url)
                        feed_items.extend(items[: options["maxItemsPerFeed"]])
                    except FeedMonitorError as exc:
                        Actor.log.error("Feed failed: %s (%s)", exc, feed_url)
                        failed_feeds.append({"feed_url": feed_url, "error": str(exc)})

                if not feed_items and failed_feeds:
                    details = "; ".join(
                        f"{failure['feed_url']}: {failure['error']}"
                        for failure in failed_feeds
                    )
                    raise FeedMonitorError(f"All feeds failed. {details}")

                unique_items: list[FeedItem] = []
                run_keys: set[str] = set()
                duplicates_skipped = 0
                previously_seen_skipped = 0
                for item in sorted(
                    feed_items,
                    key=lambda value: value.published_at or "",
                    reverse=True,
                ):
                    if not item.title or not item.url:
                        continue
                    key = item_key(item)
                    if key in run_keys:
                        duplicates_skipped += 1
                        continue
                    run_keys.add(key)
                    if options["newItemsOnly"] and key in seen_set:
                        previously_seen_skipped += 1
                        continue
                    unique_items.append(item)

                semaphore = asyncio.Semaphore(options["concurrency"])

                async def enrich(item: FeedItem) -> dict[str, Any]:
                    article_content = None
                    if options["fetchFullArticle"]:
                        async with semaphore:
                            try:
                                article_html = await fetch_bytes(client, item.url)
                                article_content = extract_article(
                                    article_html.decode("utf-8", errors="replace"),
                                    item.url,
                                )
                            except (FeedMonitorError, UnicodeError) as exc:
                                Actor.log.warning(
                                    "Using feed content for %s: %s", item.url, exc
                                )
                    return build_output_item(
                        item,
                        article_content,
                        options["chunkSize"],
                        options["chunkOverlap"],
                        options["chunkForRag"],
                    )

                outputs = await asyncio.gather(*(enrich(item) for item in unique_items))

            persisted_keys: list[str] = []
            if outputs:
                for item, output in zip(unique_items, outputs):
                    charge_result = await Actor.push_data(
                        output,
                        charged_event_name="feed-item",
                    )
                    persisted_keys.append(item_key(item))
                    if charge_result.event_charge_limit_reached:
                        Actor.log.info("User charge limit reached; completing the run.")
                        break

                ordered_keys = persisted_keys
                next_seen = list(dict.fromkeys([*ordered_keys, *seen_keys]))[
                    :MAX_SEEN_ITEMS
                ]
                await state_store.set_value(SEEN_ITEMS_KEY, next_seen)

            summary = {
                "type": "SUMMARY",
                "feeds_requested": len(options["feedUrls"]),
                "feeds_failed": len(failed_feeds),
                "feed_items_found": len(feed_items),
                "items_output": len(persisted_keys),
                "duplicates_skipped": duplicates_skipped,
                "previously_seen_skipped": previously_seen_skipped,
                "failed_feeds": failed_feeds,
            }
            await Actor.push_data(summary)
            Actor.log.info(
                "Feed monitoring complete: found=%d, output=%d, failed=%d",
                len(feed_items),
                len(outputs),
                len(failed_feeds),
            )
        except FeedMonitorError as exc:
            Actor.log.error("AI Feed Monitor failed: %s", exc)
            raise RuntimeError(str(exc)) from None
