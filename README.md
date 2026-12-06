# AI Feed Monitor

Turn RSS, Atom, and JSON feeds into one clean, deduplicated stream of
AI-ready posts. Use it with AI agents, RAG pipelines, newsletters, dashboards,
or automation workflows.

## Why this Actor

- Monitors multiple feeds in one run.
- Returns only new items by default, making scheduled runs efficient.
- Deduplicates the same story when it appears in multiple feeds.
- Extracts article text instead of outputting feed snippets alone.
- Produces clean Markdown, plain text, metadata, and overlap-aware RAG chunks.
- Requires no paid AI model or third-party API key.

## Quick start

```json
{
  "feedUrls": [
    "https://hnrss.org/frontpage",
    "https://blog.apify.com/rss/"
  ],
  "newItemsOnly": true,
  "fetchFullArticle": true,
  "chunkForRag": true
}
```

Run the Actor manually once to initialize its monitor. Then schedule it every
15, 30, or 60 minutes. Each feed item is output once, including when another
feed publishes the same canonical URL.

## Input

| Field | Default | Description |
| --- | --- | --- |
| `feedUrls` | Required | Public RSS, Atom, or JSON Feed URLs. |
| `newItemsOnly` | `true` | Skip records emitted in earlier runs. |
| `maxItemsPerFeed` | `50` | Newest entries to inspect from each feed. |
| `fetchFullArticle` | `true` | Fetch and extract the linked article. |
| `chunkForRag` | `true` | Produce overlap-aware Markdown chunks. |
| `chunkSize` | `1500` | Maximum approximate characters per chunk. |
| `chunkOverlap` | `150` | Characters shared by neighboring chunks. |
| `concurrency` | `5` | Concurrent article requests. |
| `timeoutSeconds` | `20` | Feed and article request timeout. |

## Output

One dataset item is emitted per new feed entry:

```json
{
  "item_id": "74f5a79f...",
  "feed_url": "https://example.com/feed.xml",
  "source_domain": "example.com",
  "title": "A useful article",
  "url": "https://example.com/article",
  "published_at": "2026-12-06T08:00:00+00:00",
  "author": "Jane Doe",
  "categories": ["AI"],
  "summary": "A short feed description.",
  "plain_text": "The extracted article text...",
  "markdown": "# Article body...",
  "chunks": ["The extracted article text..."],
  "word_count": 842,
  "reading_minutes": 5,
  "content_source": "article"
}
```

The final dataset item has `type: "SUMMARY"` and reports run-level counts. Feed
consumers should ignore that item when only processing articles.

## Persistent state

Seen-item keys are stored in the named Apify key-value store
`ai-feed-monitor-state`, so repeated runs for the same Actor instance can detect
new entries. Set `newItemsOnly` to `false` for a full replay. The state store is
bounded to the newest 100,000 keys.

## Monetization recommendation

Configure a pay-per-event model in Apify Store with the event name `feed-item`,
charged once for each emitted article. Use a low per-item price because feeds
are inexpensive to fetch; optional full-article extraction and RAG chunks make
the output valuable without adding third-party AI cost.

Suggested retail position: emphasize **scheduled AI-ready feeds**, not generic
RSS reading. Offer a modest trial allocation and publish example integrations
for Make, Zapier, n8n, and direct API use.

## Local development

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## Deployment

Push this folder to a dedicated Git repository connected to an Apify Actor, or
run `apify push` from the project root.
