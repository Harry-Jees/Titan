# ETHER security baseline

## Implemented
- Agent routes are protected by signed, short-lived session JWTs.
- The long-lived access key is held in application memory only and exchanged through a same-origin POST request for a short-lived token; neither the key nor token is persisted in browser storage, and the key is never placed in a WebSocket URL.
- Session tokens are HMAC-SHA256 signed, scoped to agent connection, and expire after 15 minutes.
- Agent WebSocket and HTTP routes validate tokens before routing to the Durable Object.
- The public health endpoint returns no credentials or user data.
- Memory is written only through explicit user-directed tools or Think's session memory context.
- Web search queries a fixed public provider and does not fetch arbitrary user-supplied URLs.
- Search results are untrusted data.
- Secrets belong in Wrangler secrets or local `.dev.vars`; never commit real values.
- Tool audit records capture tool name, status, and timestamps without arguments or private content.
- Owner-controlled emergency STOP is stored in a dedicated Durable Object instance and checked before each tool executes.
- Deployments remain manual.

## Not yet implemented
This is a single-owner access layer, not a full identity platform. Before real personal use, ETHER needs per-device identity, key rotation/revocation, rate limits, approval records, rate limits, tests, and broader security controls.

No shell, arbitrary browser, email, payment, or account-control capability is enabled in this milestone.


## Tool activity audit

ETHER records tool execution start, completion, or failure in the agent's Durable Object SQLite database. The audit table stores the tool name, status, and timestamps only; it deliberately does not store tool arguments, prompts, memory contents, or returned data. The `recent_activity` tool exposes the latest 30 entries to the authenticated agent session. This is an operational trace, not a tamper-proof compliance log.


The emergency STOP blocks new tool executions across ETHER sessions until the owner explicitly resumes it. It does not currently guarantee cancellation of text generation already in progress; it is a tool-execution safety gate, not a full runtime kill switch.
