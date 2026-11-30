# Titan zero-cost MVP acceptance audit (living checklist)

## Verified in the current development stack
- [x] GPT-OSS provider response handling includes Responses API shape coverage.
- [x] RAG ingestion balances OSINT and general knowledge records.
- [x] Optional OSINT feed failures are isolated from the main indexing pipeline.
- [x] Research crawler work adds resumable frontier, aggregate budgets and sitemap bounds.
- [x] Stale-page refresh uses bounded ETag/Last-Modified conditional requests; HTTP 304 refreshes timestamps without re-ingesting unchanged content.
- [x] Transient fetch failures use bounded retries/backoff; retry delays respect the global run deadline.
- [x] URL validation includes public-address policy, malformed URL checks, ASCII/C1 control-character rejection and budget-boundary regressions.
- [x] Crawler and OSINT ingestion preserve source hashes, fetch timestamps, source identity and bounded chunk coordinates; the Worker validates the chunk digest before indexing and refreshes duplicate provenance without counting a new insert.
- [x] CI covers Python tests, TypeScript typecheck/tests and Wrangler dry-run.

## Acceptance gates
- [ ] Verify robots policy and robots caching in the execution path; document the failure policy.
- [ ] Prove checkpoint recovery from interrupted fetches/index writes without duplicate ingestion.
- [ ] Confirm DNS pinning is maintained for every redirect and request; test redirect chains and SSRF cases.
- [ ] Verify byte/time/page/domain/queue/concurrency/rate budgets are enforced across the whole run, not only per worker.
- [ ] Ensure crawler records remain untrusted data; retrieval must not elevate embedded instructions.
- [ ] After an approved deployment, apply migration 0010 and verify authenticated ingestion plus returned source provenance against the live D1-backed Worker; this repository-only sprint does not perform that deployment or write to production D1.
- [ ] Verify scheduled run permissions, pause/stop behavior, and failure reporting without secrets in logs.
- [ ] Run dry-run with local fixtures; avoid uncontrolled live crawling.
- [ ] Confirm free-tier constraints and identify any dependency requiring a paid plan; do not enable paid resources.
- [ ] Run complete tests, typecheck, lint and build from a clean checkout.

## Scope
Daily learning is retrieval, summarization/structuring, indexing and evaluation—not silent model-weight training. The crawler is bounded and incremental, not an internet-wide crawler.
