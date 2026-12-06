# Apify Store publishing guide

This document records the final Console setup required to publish AI Feed
Monitor. The source repository contains the tested build, schemas, documentation,
sample feeds, and icon; publication settings are managed in Apify Console.

## 1. Display information

- **Title:** AI Feed Monitor — RSS to Markdown and RAG Chunks
- **Short description:** Monitor RSS/Atom/JSON feeds, deduplicate new posts,
  extract full article text, and create clean Markdown and RAG chunks.
- **Icon:** Upload `assets/actor-icon.png`.
- **Primary keywords:** RSS scraper, RSS feed monitor, AI news feed, RSS to
  Markdown, RAG chunks, RSS API, Atom feed, JSON Feed.
- Keep the source code public if participating in Apify Open Source Fair Share.

## 2. Monetization

Choose pay per event and configure:

| Event name | Primary | Title | Description | Price |
| --- | --- | --- | --- | ---: |
| `feed-item` | Yes | AI-ready feed item | One unique article saved to the dataset as plain text, Markdown, metadata, and optional RAG chunks | $0.003 |
| `apify-actor-start` | No | Actor start | Apify synthetic startup event | $0.00005 |

Remove `apify-default-dataset-item`. The Actor already calls `push_data` with
the `feed-item` event, so keeping both would charge for every article twice.

Keep platform usage included in the event price initially. Passing usage costs
to users separately reduces pricing transparency and can lower the quality
score. Revisit the price after enough paid runs to measure cost per 1,000
results.

Launch calculation:

- $0.003 × 1,000 items = $3.00 event revenue.
- Publisher share after Apify commission starts at 80%, or $2.40.
- Platform usage costs are then deducted from that payout.

Recommended minimum user spending limit: `$0.003`, enough to produce one
article event. If Apify's setup requires a larger minimum, use `$0.01`.

## 3. Sample input

Use the file `sample-input.json`:

- BBC News RSS: `https://feeds.bbci.co.uk/news/rss.xml`
- CNN edition RSS: `http://rss.cnn.com/rss/edition.rss`
- Five items per feed
- Full article extraction enabled
- RAG chunks enabled
- New-item filtering disabled for a reproducible sample

For a Store screenshot or video, keep the sample to two feeds and show one
successful article, followed by the final `SUMMARY` record.

## 4. Permissions

Use the lowest permission level accepted by Apify. The Actor needs its own run
storage and outbound HTTP access; it does not need credentials, proxies, browser
automation, or access to unrelated user resources.

## 5. Publishing checklist

- [x] Actor builds successfully.
- [x] Actor runs successfully on Apify.
- [x] Input, output, and dataset schemas are present.
- [x] BBC and CNN example feeds return valid RSS.
- [x] Unit and edge-case tests pass.
- [x] PPE event is charged atomically with dataset writes.
- [x] Sample input and sample output files are included.
- [x] README contains usage, pricing, output, support, and troubleshooting.
- [x] Upload-ready icon is included.
- [x] Store title, SEO metadata, categories, and limited permissions are configured.
- [x] PPE events are configured at $0.003 per `feed-item` and $0.00005 per
  `apify-actor-start`.
- [ ] Accept Apify Store Publishing Terms.
- [ ] Upload the icon in the Publishing tab.
- [ ] Add the sample output in the Publishing tab if it is not imported
  automatically.
- [ ] Enable the scheduled-run and API integration options as desired.
- [ ] Publish on Store and verify `https://apify.com/nikoru/ai-feed-monitor`.

The Actor is intentionally still private. Publishing it is the final manual
account-owner action after reviewing the sample, icon, terms, and pricing.

## 6. Quality and maintenance

- Run both the BBC and CNN sample feeds after each major release.
- Check Actor Analytics for success rate and cost per 1,000 articles.
- Watch the run success rate and user feedback in the quality dashboard.
- Respond to failed publisher layouts by improving extraction or documenting
  intentional feed fallback.
- Release breaking output changes as a new Actor version.
