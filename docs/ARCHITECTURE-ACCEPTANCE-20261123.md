# Titan architecture and zero-cost MVP acceptance audit

**Audit date:** 2026-11-23  
**Repository main:** `c8b3a797336e5003eebe20c2c9aea705e0462ee7`  
**Open safety PR:** [#26](https://github.com/Harry-Jees/Titan/pull/26), commit `53f027fb0c5c31d78ca5525a02f8a6463e61b14a` (not merged).

This audit updates the 16 November baseline against the actual repository and
current workflow state. It is a feasibility and acceptance crosswalk, not a
claim that a live crawl, ingestion, or deployment was run during this audit.

## Current architecture

| Layer | Current implementation | Boundary |
| --- | --- | --- |
| Chat and agent API | Cloudflare Worker, D1, Workers AI, server-side conversation/memory/tool controls | Main Worker remains a separate public preview; this audit does not deploy it |
| Reasoning and retrieval | GPT-OSS routing, BGE-M3 embeddings, bounded D1 FTS5 + vector retrieval | RAG is the learning path; no paid-model fallback is configured |
| Scheduled public research | GitHub Actions workflow at 16:30 and 18:30 UTC (10:00 PM and 12:00 AM IST), with manual page-target input | Runs pause before crawling/indexing if `TITAN_ADMIN_TOKEN` is absent |
| Crawl transport and policy | `training/crawler_policy.py`, `training/pinned_http.py`, and `training/crawl_web.py` | DNS validation/pinning, redirect revalidation, robots, pacing and bounds are enforced by the Python path |
| State and resume | Crawl state/corpus restored through GitHub Actions cache; bounded JSONL checkpoint/frontier | Cache is resumable best-effort, not a durable distributed queue or guaranteed archive |
| Knowledge ingestion | `training/push_knowledge.py` posts bounded, source-attributed chunks to the authenticated `/knowledge` endpoint | Ingestion requires the matching admin secret and a reachable HTTPS endpoint |
| Optional feeds | Registered feeds are isolated from the core crawl; OTX/Shodan keys are optional secrets | They are not part of the zero-cost MVP; do not enable a paid feed without separate approval |
| Training | Separate candidate LoRA pipeline with provenance/evaluation gates | No automatic weight update is required for daily learning |

## Verified repository and CI evidence

- Main is at the crawler/resume consolidation commit `c8b3a797...`.
- The latest main-branch Secure Research Crawler runs observed during this audit were [#45084940278](https://github.com/Harry-Jees/Titan/actions/runs/45084940278) and [#45074787298](https://github.com/Harry-Jees/Titan/actions/runs/45074787298), both reported successful.
- PR #26 contains additional URL-control-character and configuration-bound regressions. Its CI [#326](https://github.com/Harry-Jees/Titan/actions/runs/45052473039) passed, but those changes are **not yet on main**.
- The Worker research Workflow binding and cron are intentionally disabled in `wrangler.toml`; `POST /research/run` remains fail-closed. The scheduled GitHub Actions runner is the current crawl-and-index path.

Workflow success alone does not prove that a crawl indexed documents: a run can intentionally pause when the admin secret is missing. Verify the run summary and indexed count before treating scheduled ingestion as operationally confirmed.

## Zero-cost-feasible MVP

The bounded MVP uses the existing public GitHub Actions runner, Python crawler,
Cloudflare Worker/D1/Workers AI and the existing knowledge endpoint. It does
not require a local GPU, fine-tuning, or optional feed keys. The repository
reserves a conservative portion of the documented Workers AI free allocation
and has no paid-model fallback; actual account-wide usage and current provider
limits must still be checked before increasing budgets.

Current workflow limits include a default page target of 600, a 55-minute
job timeout, 20-second request timeout, one-second host pacing, 4 MB per-page
limit, 100 MB aggregate bytes, 50 hostnames, a 40-minute crawler deadline and
a 20,000-item queue. The shared configuration validates hard upper bounds.

## Acceptance gates

- [x] A bounded scheduled runner exists and can be manually started.
- [x] The core crawler has a DNS-pinned transport, robots checks, pacing, limits and resumable state.
- [x] Crawled output is sent to the existing authenticated knowledge/RAG path, rather than silently training weights.
- [x] Optional feed failures are isolated from the core ingestion path.
- [ ] Confirm the required admin secret is present without exposing it, and verify a small scheduled/manual run's page/chunk counts.
- [ ] Verify pause, stop, resume and failure isolation with fixtures or a disposable environment; do not use uncontrolled live crawling.
- [ ] Verify current free-tier account-wide usage before any budget increase; never enable paid fallback.
- [ ] Run the complete Python, TypeScript, adapter, and Wrangler dry-run suite on the current PR/main candidate.
- [ ] End-to-end staging verification of retrieved citations, source freshness, and prompt-injection isolation.

## Next safe sequence

1. Verify the configured ingestion secret and latest scheduled run summary, without
   printing or copying the secret.
2. Keep the Worker-side crawl trigger disabled until a separate safe egress
   transport is proven.
3. Use fixtures and mocked endpoints for resume, pause, robots, budget, provenance
   and retrieval regressions.
4. Keep RAG ingestion, source review and optional LoRA evaluation separate; no
   automatic weight promotion.
5. Treat the remaining end-to-end staging gates as incomplete until evidence is
   available.
