# AI Feed Monitor

Turn **RSS, Atom, and JSON feeds into clean, AI-ready article data**. AI Feed
Monitor combines multiple sources, keeps only new stories, removes duplicates,
extracts full article content, and produces Markdown plus overlap-aware chunks
for RAG, AI agents, newsletters, monitoring dashboards, and automations.

Try the BBC and CNN news feeds together:

```json
{
  "feedUrls": [
    "https://feeds.bbci.co.uk/news/rss.xml",
    "http://rss.cnn.com/rss/edition.rss"
  ],
  "newItemsOnly": false,
  "maxItemsPerFeed": 10,
  "fetchFullArticle": true,
  "chunkForRag": true,
  "chunkSize": 1500,
  "chunkOverlap": 150
}
```

## What can this AI feed scraper do?

- Monitor several public RSS, Atom, and JSON feeds in one run.
- Return only new items when the Actor runs on a schedule.
- Deduplicate syndicated or repeated stories across feeds.
- Remove common tracking parameters such as `utm_source` and `fbclid`.
- Fetch linked articles and extract readable text and Markdown.
- Fall back to feed content when a publisher blocks article extraction.
- Split article Markdown into overlap-aware chunks for embeddings and RAG.
- Provide titles, URLs, dates, authors, categories, reading time, and metrics.
- Export output through Apify dataset downloads, API, webhooks, and integrations.

No OpenAI key or paid AI service is required. The Actor performs deterministic
HTML-to-text processing without sending your feed data to a third-party model.

## How to use AI Feed Monitor

1. Open the Actor in Apify Console.
2. Add one or more direct RSS, Atom, or JSON Feed URLs.
3. For your first test, set **New items only** to `false`.
4. Keep **Fetch full articles** and **Create RAG chunks** enabled.
5. Click **Start**.
6. Open the **Output** tab to preview or download the dataset.
7. For monitoring, set **New items only** to `true` and schedule the Actor every
   15, 30, or 60 minutes.

The named key-value store `ai-feed-monitor-state` remembers the most recent
100,000 item identifiers. Each new item is emitted once, including when another
feed later publishes the same canonical URL.

## Test another feed URL

Provide the direct URL that returns feed XML or JSON, not a normal homepage.
Typical examples include:

- `https://example.com/feed.xml`
- `https://example.com/rss`
- `https://example.com/atom.xml`
- `https://example.com/feed.json`

Fast validation example:

```json
{
  "feedUrls": ["https://feeds.bbci.co.uk/news/rss.xml"],
  "newItemsOnly": false,
  "fetchFullArticle": false,
  "chunkForRag": false,
  "maxItemsPerFeed": 3
}
```

This mode checks that the URL is a supported feed without downloading the
linked articles.

Full extraction and RAG example:

```json
{
  "feedUrls": [
    "https://feeds.bbci.co.uk/news/rss.xml",
    "http://rss.cnn.com/rss/edition.rss"
  ],
  "newItemsOnly": false,
  "fetchFullArticle": true,
  "chunkForRag": true,
  "maxItemsPerFeed": 5,
  "chunkSize": 1500,
  "chunkOverlap": 150
}
```

## Input options

| Field | Default | Description |
| --- | --- | --- |
| `feedUrls` | Required | Public RSS, Atom, or JSON Feed URLs. |
| `newItemsOnly` | `true` | Skip item identifiers emitted by earlier runs. |
| `maxItemsPerFeed` | `50` | Newest entries to process per feed, from 1 to 500. |
| `fetchFullArticle` | `true` | Download and extract linked article content. |
| `chunkForRag` | `true` | Create overlap-aware Markdown chunks. |
| `chunkSize` | `1500` | Approximate maximum characters in one chunk. |
| `chunkOverlap` | `150` | Characters shared by neighboring chunks. |
| `concurrency` | `5` | Simultaneous article requests, from 1 to 20. |
| `timeoutSeconds` | `20` | Timeout for each feed or article request. |

For large news feeds, start with `maxItemsPerFeed` between 5 and 20. Increase it
after confirming article extraction quality and expected event cost.

`chunkOverlap` must be smaller than `chunkSize`. Lower values reduce
duplication; higher values preserve more context at chunk boundaries.

## Output

One article item is emitted for each new, unique feed entry:

```json
{
  "item_id": "89c8512484b6ea06a4c447020ce655dea8097a1ddcd24a7b5aa24b098514cbcd",
  "feed_url": "https://feeds.bbci.co.uk/news/rss.xml",
  "source_domain": "bbc.com",
  "title": "Example news story",
  "url": "https://www.bbc.com/news/articles/example",
  "published_at": "2026-12-06T08:00:00+00:00",
  "author": "BBC News",
  "categories": ["World"],
  "summary": "A short description from the feed.",
  "plain_text": "The extracted article text...",
  "markdown": "# Article body\n\nThe extracted article text...",
  "chunks": [
    "# Article body\n\nThe extracted article text..."
  ],
  "word_count": 842,
  "reading_minutes": 5,
  "content_source": "article"
}
```

`content_source` is:

- `article` when full article extraction succeeded.
- `feed` when the Actor used the feed's own description or content.

The last dataset record is a run summary, not an article:

```json
{
  "type": "SUMMARY",
  "feeds_requested": 2,
  "feeds_failed": 0,
  "feed_items_found": 20,
  "items_output": 18,
  "duplicates_skipped": 2,
  "previously_seen_skipped": 0,
  "failed_feeds": []
}
```

When sending dataset items to a database or AI workflow, skip records whose
`type` is `SUMMARY`.

## Pricing

The recommended Store pricing model is **pay per event (PPE)**:

| Event | Suggested price | Pricing basis |
| --- | ---: | --- |
| `feed-item` | **$0.003** | One successfully saved AI-ready article |

That equals **$3.00 per 1,000 article items** in event charges, before any
platform plan discounts. A run that produces 100 new article items would
therefore incur **$0.30** in Actor event charges.

- The summary record is not charged as an article.
- Duplicate and previously seen items are not charged.
- Feed parsing errors do not produce article charges.
- If the user reaches their maximum run charge, the Actor stops cleanly.
- Keep the synthetic `apify-actor-start` event at Apify's recommended default to
  offset short startup costs.
- Remove the synthetic `apify-default-dataset-item` event. Article billing is
  already handled by the `feed-item` event.

Apify retains its standard commission and platform costs may be deducted from
the publisher payout. Monitor cost per 1,000 results and profit in Actor
Analytics, and adjust the event price if your typical feeds require unusually
expensive article downloads. Pricing shown in Apify Console always takes
precedence over this suggested launch price.

## Use with AI agents and RAG

Pass `markdown` to a language model when one complete document is useful. Use
the `chunks` array when generating embeddings. Each chunk is plain Markdown and
preserves neighboring context through the configured overlap.

Recommended pipeline:

1. Schedule AI Feed Monitor.
2. Send new items to an embedding model.
3. Store chunks with the original `url`, `item_id`, and `published_at`.
4. Retrieve relevant chunks for your AI agent.
5. Keep the source URL as the citation.

The Actor also works with Apify API calls, Make, Zapier, n8n, webhooks, Python,
JavaScript, and scheduled Actor tasks.

## Run through the Apify API

Replace `YOUR_ACTOR_ID` and `YOUR_TOKEN`:

```powershell
curl.exe -X POST `
  "https://api.apify.com/v2/acts/YOUR_ACTOR_ID/runs?token=YOUR_TOKEN" `
  -H "Content-Type: application/json" `
  -d '{\"feedUrls\":[\"https://feeds.bbci.co.uk/news/rss.xml\"],\"newItemsOnly\":false,\"maxItemsPerFeed\":5}'
```

Read the resulting default dataset through the Apify dataset API, or connect
the run to a webhook.

## Troubleshooting

### The URL returned a web page instead of a feed

You entered a homepage or viewer URL. Open the site's RSS/Feed link and copy the
URL that displays XML or JSON. Avoid login pages, app pages, and
JavaScript-rendered viewers.

### The feed works but `content_source` is `feed`

Some publishers block bots, omit the article URL, use JavaScript, or serve only
short descriptions. The Actor intentionally keeps the feed content so the item
is not lost. For these sources, `markdown` may be shorter than the article.

### A scheduled run returned zero items

This is expected when `newItemsOnly` is `true` and the feed has no new stories.
Set it to `false` temporarily to verify the source and output format.

### All feeds failed

Check that every URL is public, returns XML/JSON, and is reachable from Apify.
One feed can fail while valid feeds continue, but the run fails when every
configured source fails.

## Responsible use

Only monitor feeds and articles you are permitted to access. Respect publisher
terms, robots policies, copyright, rate limits, and applicable privacy laws.
This Actor is an extraction and transformation tool; users are responsible for
how they use and redistribute retrieved content.

## Related Actor

- **Dynamic CSV & XLSX Cleaner** — normalize, validate, and deduplicate exported
  tabular data before it enters your workflow.

## Support

Report bugs and request feed support at:
https://github.com/jcbual/ai-feed-monitor/issues
