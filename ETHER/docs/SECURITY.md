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
- Approval requests and owner decisions are stored in Durable Object SQLite with a 24-hour expiry; only the authenticated owner can approve or reject them.
- Approval records are consent metadata only. No external action is executed by approving a request until a separately reviewed action handler is implemented.
- Deployments remain manual.

## Not yet implemented
This is a single-owner access layer, not a full identity platform. Before real personal use, ETHER needs per-device identity, key rotation/revocation, rate limits, key rotation/revocation, and broader security tests.

No shell, arbitrary browser, email, payment, or account-control capability is enabled in this milestone.


## Tool activity audit

ETHER records tool execution start, completion, or failure in the agent's Durable Object SQLite database. The audit table stores the tool name, status, and timestamps only; it deliberately does not store tool arguments, prompts, memory contents, or returned data. The `recent_activity` tool exposes the latest 30 entries to the authenticated agent session. This is an operational trace, not a tamper-proof compliance log.


The emergency STOP blocks new tool executions across ETHER sessions until the owner explicitly resumes it. It does not currently guarantee cancellation of text generation already in progress; it is a tool-execution safety gate, not a full runtime kill switch.


## Slack webhook boundary

The Slack Events API receiver verifies the raw request body using HMAC-SHA256 and rejects timestamps outside a five-minute window before parsing payloads. It accepts only the configured workspace and owner user ID, with an optional app ID check, and only processes `app_mention` and `message.im`. It ignores bot-authored events and message subtypes.

Accepted events are deduplicated by Slack event ID and admitted to a durable fiber. Each Slack conversation is routed to a separate Think session. Inbound text and generated reply text are stored temporarily in the inbox Durable Object while pending and cleared at terminal status; they are not copied into the tool audit table. If a send attempt has an ambiguous network result, delivery is marked uncertain and is not automatically repeated to avoid duplicate messages.

Slack is not configured until the required secrets and owner/workspace IDs are supplied as Worker configuration. The webhook is not considered operational until signed events and reply delivery are verified in the owner's workspace.

## Think capability allowlist

Think's default workspace tools are not exposed to the model. ETHER sets a per-turn allowlist containing only its explicit audited tools and the two memory-context tools. MCP tools are disabled, no skills are loaded, and the optional shell-script runtime is replaced with a fail-closed stub at build time. This prevents accidental exposure of workspace file read/write/delete tools or shell execution through Think defaults.


## Durable approval queue

ETHER can create approval requests with a bounded action label and summary. Requests are stored in the control-plane Durable Object, expire after 24 hours, and can be approved or rejected only through authenticated owner endpoints. Resolved and expired records are pruned after 90 days. Decisions are one-way and recorded with a timestamp. The UI displays pending requests and requires an explicit owner click. Approval does not execute an action or grant an integration permission; action handlers must independently enforce and consume an unexpired approval before any consequential operation is added.
