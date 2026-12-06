"""Feed parsing, article extraction, deduplication, and chunking."""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from xml.etree import ElementTree

from bs4 import BeautifulSoup
from markdownify import markdownify as html_to_markdown


TRACKING_PARAMS = {
    "campaign",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "source",
    "utm_campaign",
    "utm_content",
    "utm_medium",
    "utm_source",
    "utm_term",
}
REMOVED_ELEMENTS = (
    "script",
    "style",
    "noscript",
    "svg",
    "canvas",
    "iframe",
    "form",
    "button",
    "nav",
    "header",
    "footer",
    "aside",
)


class FeedMonitorError(Exception):
    """A safe, user-facing feed processing error."""


@dataclass(frozen=True)
class FeedItem:
    """Normalized entry from an RSS, Atom, or JSON feed."""

    feed_url: str
    title: str
    url: str
    published_at: str | None
    author: str | None
    categories: list[str]
    summary: str
    feed_content: str
    guid: str


def _text(element: ElementTree.Element | None) -> str:
    if element is None:
        return ""
    return " ".join("".join(element.itertext()).split()).strip()


def _child(element: ElementTree.Element, local_name: str) -> ElementTree.Element | None:
    for child in element:
        if child.tag.rsplit("}", 1)[-1].lower() == local_name.lower():
            return child
    return None


def _find_text(element: ElementTree.Element, *local_names: str) -> str:
    for local_name in local_names:
        found = _child(element, local_name)
        if found is not None:
            return _text(found)
    return ""


def _find_link(element: ElementTree.Element, feed_url: str) -> str:
    for child in element:
        if child.tag.rsplit("}", 1)[-1].lower() != "link":
            continue
        relation = child.attrib.get("rel", "alternate")
        if relation in {"alternate", ""}:
            return urljoin(feed_url, child.attrib.get("href") or _text(child))
    return ""


def normalize_datetime(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return value
    return parsed.isoformat()


def clean_html(value: str, base_url: str = "") -> tuple[str, str]:
    """Return plain text and Markdown from a feed or article HTML fragment."""
    soup = BeautifulSoup(value or "", "html.parser")
    if base_url:
        for link in soup.select("[href]"):
            link["href"] = urljoin(base_url, str(link.get("href", "")))
        for image in soup.select("[src]"):
            image["src"] = urljoin(base_url, str(image.get("src", "")))
    for element in soup.select(", ".join(REMOVED_ELEMENTS)):
        element.decompose()
    markdown = html_to_markdown(
        str(soup),
        heading_style="ATX",
        strip=["img", "a"] if not base_url else None,
    ).strip()
    markdown = re.sub(r"\n{3,}", "\n\n", markdown)
    plain_text = " ".join(soup.stripped_strings)
    return plain_text, markdown


def extract_article(html_content: str, article_url: str) -> tuple[str, str] | None:
    """Extract the most article-like HTML container."""
    soup = BeautifulSoup(html_content, "html.parser")
    for element in soup.select(", ".join(REMOVED_ELEMENTS)):
        element.decompose()

    candidates = [
        soup.select_one("article"),
        soup.select_one("main"),
        soup.select_one('[role="main"]'),
        soup.select_one(".post-content"),
        soup.select_one(".article-content"),
        soup.body,
    ]
    for candidate in candidates:
        if candidate is None:
            continue
        plain_text, markdown = clean_html(str(candidate), article_url)
        if len(plain_text) >= 200 and len(plain_text.split()) >= 40:
            return plain_text, markdown
    return None


def chunk_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split text at word boundaries with approximate character overlap."""
    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start, end)
            if boundary > start + chunk_size // 2:
                end = boundary
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def canonicalize_url(value: str) -> str:
    """Remove fragments and common tracking parameters from an item URL."""
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return value.strip()
    query = [
        (key, item)
        for key, item in parse_qsl(parsed.query, keep_blank_values=True)
        if key.lower() not in TRACKING_PARAMS and not key.lower().startswith("utm_")
    ]
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            parsed.params,
            urlencode(query),
            "",
        )
    )


def item_key(item: FeedItem) -> str:
    canonical = canonicalize_url(item.url)
    identity = canonical or item.guid or f"{item.title}|{item.published_at}"
    return hashlib.sha256(identity.strip().casefold().encode("utf-8")).hexdigest()


def _json_feed_items(data: dict[str, Any], feed_url: str) -> list[FeedItem]:
    raw_items = data.get("items")
    if not isinstance(raw_items, list):
        raise FeedMonitorError("JSON feed does not contain an items array.")
    items: list[FeedItem] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        url = str(raw.get("url") or raw.get("external_url") or "").strip()
        authors = raw.get("authors")
        author = raw.get("author")
        if not author and isinstance(authors, list) and authors:
            first = authors[0]
            if isinstance(first, dict):
                author = first.get("name")
        content = str(raw.get("content_html") or raw.get("content_text") or "")
        summary = str(raw.get("summary") or "")
        plain_summary, _ = clean_html(summary, feed_url)
        items.append(
            FeedItem(
                feed_url=feed_url,
                title=html.unescape(str(raw.get("title") or "").strip()),
                url=urljoin(feed_url, url),
                published_at=normalize_datetime(
                    raw.get("date_published") or raw.get("date_modified")
                ),
                author=str(author).strip() if author else None,
                categories=[
                    str(value)
                    for value in raw.get("tags", [])
                    if str(value).strip()
                ] if isinstance(raw.get("tags", []), list) else [],
                summary=plain_summary,
                feed_content=content,
                guid=str(raw.get("id") or url),
            )
        )
    return items


def _xml_feed_items(content: str, feed_url: str) -> list[FeedItem]:
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise FeedMonitorError("Feed response is not valid RSS or Atom XML.") from exc

    entries: list[ElementTree.Element] = []
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1].lower() in {"item", "entry"}:
            entries.append(element)

    if not entries:
        raise FeedMonitorError("Feed does not contain any entries.")

    items: list[FeedItem] = []
    for entry in entries:
        is_atom = entry.tag.rsplit("}", 1)[-1].lower() == "entry"
        url = _find_link(entry, feed_url) if is_atom else _find_text(entry, "link")
        url = urljoin(feed_url, url)
        content_element = _child(entry, "encoded") or _child(entry, "content")
        feed_content = _text(content_element)
        summary = _find_text(entry, "description", "summary")
        published = _find_text(
            entry, "published", "updated", "pubDate", "date"
        )
        author = _find_text(entry, "author", "creator")
        author_child = _child(entry, "author")
        if author_child is not None:
            author = _find_text(author_child, "name") or author
        categories: list[str] = []
        for child in entry:
            if child.tag.rsplit("}", 1)[-1].lower() == "category":
                value = child.attrib.get("term") or _text(child)
                if value:
                    categories.append(value)
        items.append(
            FeedItem(
                feed_url=feed_url,
                title=html.unescape(_find_text(entry, "title")),
                url=url,
                published_at=normalize_datetime(published),
                author=author or None,
                categories=list(dict.fromkeys(categories)),
                summary=clean_html(summary, feed_url)[0],
                feed_content=feed_content or summary,
                guid=_find_text(entry, "guid", "id") or url,
            )
        )
    return items


def parse_feed(raw_content: bytes, feed_url: str) -> list[FeedItem]:
    """Parse RSS, Atom, or JSON Feed bytes into normalized items."""
    try:
        content = raw_content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FeedMonitorError("Feed must be UTF-8 encoded.") from exc
    if not content.strip():
        raise FeedMonitorError("Feed response is empty.")

    stripped = content.lstrip()
    if stripped.startswith(("{", "[")):
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise FeedMonitorError("JSON feed could not be parsed.") from exc
        if not isinstance(data, dict):
            raise FeedMonitorError("JSON feed root must be an object.")
        return _json_feed_items(data, feed_url)
    if "<!doctype html" in stripped[:200].lower() or "<html" in stripped[:200].lower():
        raise FeedMonitorError("URL returned a web page instead of a feed.")
    return _xml_feed_items(content, feed_url)


def build_output_item(
    item: FeedItem,
    article_content: tuple[str, str] | None,
    chunk_size: int,
    chunk_overlap: int,
    include_chunks: bool,
) -> dict[str, Any]:
    """Create the final dataset representation for a feed entry."""
    feed_plain_text, feed_markdown = clean_html(item.feed_content, item.url)
    if article_content is None:
        plain_text, markdown = feed_plain_text, feed_markdown
        content_source = "feed"
    else:
        plain_text, markdown = article_content
        content_source = "article"
    word_count = len(plain_text.split())
    hostname = urlparse(item.url).netloc.lower().removeprefix("www.")
    chunks = chunk_text(markdown, chunk_size, chunk_overlap) if include_chunks else []
    return {
        "item_id": item_key(item),
        "feed_url": item.feed_url,
        "source_domain": hostname,
        "title": item.title,
        "url": item.url,
        "published_at": item.published_at,
        "author": item.author,
        "categories": item.categories,
        "summary": item.summary,
        "plain_text": plain_text,
        "markdown": markdown,
        "chunks": chunks,
        "word_count": word_count,
        "reading_minutes": max(1, math.ceil(word_count / 200)) if word_count else 0,
        "content_source": content_source,
    }
