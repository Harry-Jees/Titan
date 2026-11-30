# Titan scheduled research and callable knowledge

## What runs

Titan's public-web crawler runs from a GitHub Actions runner, not from the
Cloudflare Worker. The runner uses the existing shared Python transport
(`training.pinned_http`) which resolves each hostname, rejects non-global DNS
answers, pins the validated address to the TCP socket, preserves TLS hostname
verification, and revalidates every redirect. Worker-side arbitrary outbound
fetching remains disabled.

- **Daily schedule:** 16:30 UTC / 10:00 PM IST and 18:30 UTC / 12:00 AM IST.
- **On demand:** run Actions → Titan Secure Research Crawler → Run workflow.
- **Pause before a run:** manually dispatch with `run_mode=pause`; the workflow records the pause and skips page crawling, OSINT collection and indexing.
- **Local pause/stop:** set `TITAN_CRAWL_PAUSE_FILE` or `TITAN_CRAWL_STOP_FILE` to a local control-file path. Creating that file stops the crawler at the next page boundary while preserving the unprocessed frontier.
- **Active-run cancellation:** SIGINT/SIGTERM is converted into a stop request. The crawler finishes its current bounded fetch where the runner permits, then atomically replaces the checkpoint; hard runner termination can still interrupt this best-effort shutdown, so the previous checkpoint remains the recovery point.
- **Default budget:** 600 new pages and up to 1,000 knowledge chunks per run,
  plus bounded registered OSINT feeds.
- **Retries:** transient timeouts/connections and HTTP 408/425/429/5xx are retried
  at most twice; numeric Retry-After and exponential delays are capped at 30 seconds
  and count against the run deadline.
- **Persistence:** GitHub Actions cache retains the crawler's URL/hash checkpoint,
  bounded HTTP validators and public crawl corpus between runs. Stale pages send
  If-None-Match / If-Modified-Since when a source supplies ETag or Last-Modified;
  HTTP 304 refreshes the checkpoint without creating a duplicate knowledge chunk.
- **Indexing:** new text is split into bounded chunks and sent in batches of at
  most 25 to the authenticated Titan `POST /knowledge` endpoint. Each chunk
  carries its canonical source URL, source identity when available, fetch time,
  source SHA-256, deterministic chunk SHA-256, and zero-based chunk position.
  The Worker verifies supplied chunk hashes and bounds source IDs and chunk
  coordinates before writing to D1.
- **Provenance storage:** `knowledge_units` retains `fetched_at`,
  `updated_at`, `source_id`, `source_hash`, `content_hash`,
  `chunk_index` and `chunk_count`. The original `created_at` timestamp
  remains the first-ingestion time. Duplicate chunks refresh their last-seen
  provenance without being counted as new inserts.
- **Retrieval traceability:** RAG context includes source identity, fetch time
  and chunk position when present. Chat source records also expose source and
  chunk hashes plus indexed/update time, while the actual source URL remains
  the citation target.
- **No model training required:** new knowledge is indexed as evidence-backed
  retrieval context. It does not alter model weights.

OSINT feeds are supplemental to the general web crawl. A timeout, malformed
feed or DNS/redirect policy block is recorded per source and does not discard
successful records from other feeds. The workflow isolates that optional step
and continues to index the successful crawl and feed output. A failure in the
core crawler or Titan ingestion remains a visible job failure.

## Expertise coverage

The operator-managed `training/crawl_sources.txt` covers AI/ML, software
engineering, mathematics, physics, engineering, biology, public health,
economics, public data, climate, environment, history, philosophy, culture,
law, standards, governance and current affairs. Coverage is intentionally
source-diverse rather than dependent on a single search provider.

This is a growing reference corpus, not a claim that Titan has exhaustively
crawled the internet or has professional qualifications. Source quality,
freshness, conflicting evidence and citations still matter. The crawler
respects robots.txt, source terms, pacing and byte/page limits; unavailable or
disallowing sources are skipped.

## One-time GitHub configuration

1. In **Settings → Secrets and variables → Actions → Secrets**, add
   **TITAN_ADMIN_TOKEN**. Its value must exactly match the TITAN_ADMIN_TOKEN
   secret configured on the Titan Worker that serves `/knowledge`.
2. Optionally add the repository variable **TITAN_API_BASE** if the deployed
   Worker origin differs from the default
   `https://titan-ai-core.harryjees.workers.dev`.
3. Run the workflow manually with a small page target (for example, 10) and
   verify the workflow summary and Titan's admin-only `GET /knowledge` count
   before increasing the budget.

The admin token is read only from GitHub Actions secrets and is sent over
HTTPS. It is never written to crawler state, artifacts, logs, source files or
cache. The crawler runner uses the token only for the knowledge-ingestion
endpoint. If the secret is absent, the workflow reports that ingestion is
paused and skips network crawling.

## Calling the knowledge

After indexing, ask Titan questions naturally in chat. Titan's existing chat
route retrieves a small, relevant evidence pack from the RAG index and should
cite source URLs when it uses that material. The corpus is not inserted
wholesale into the prompt. For a fresh topic, trigger the workflow manually,
wait for indexing to complete, then ask Titan.

The GitHub Actions workflow is both scheduled and manually triggerable. The
public Worker `POST /research/run` endpoint remains disabled; do not expose a
public crawl trigger or restore Worker `fetch()` for arbitrary URLs.

## Operational limits

- The default run is deliberately bounded; it does not try to crawl billions
  of pages in one job.
- The current D1 + FTS5 + vector implementation is a prototype, not a
  billion-page production index. See
  `RAG-SCALING-ARCHITECTURE.md`.
- Embedding/indexing is subject to the Worker's available AI quota. Batches are
  bounded and ingestion retries rate limits and transient server errors.
- GitHub Actions cache is a resumable convenience, not a durable archive. For
  larger corpora, move raw page storage and crawler checkpoints to dedicated
  object storage/queue infrastructure.
- Never place user conversations, private URLs, credentials, cookies or API
  keys in the public research corpus.
