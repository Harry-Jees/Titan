# ETHER implementation milestones

## 1. Runtime foundation
- [x] Isolated Cloudflare Worker project under Titan/ETHER
- [x] Think-based Durable Object agent
- [x] Workers AI model binding
- [x] Durable Think chat sessions and streaming
- [x] Protected agent routes with short-lived signed session tokens
- [x] Separate Wrangler config; Titan root deployment untouched
- [x] Verify dependency installation, typecheck, build, and Wrangler dry-run in GitHub Actions

## 2. Agent core and safety
- [x] Persistent writable session memory context
- [x] Explicit-save, recall, list, and forget memory tools
- [x] Current-time tool
- [x] Read-only public web search tool
- [x] Privacy-preserving tool audit trail (tool name, status, timestamps only)
- [x] Owner-controlled global emergency STOP for tool execution
- [x] Unit-test approval input validation, expiry, and immutable decisions
- [ ] Integration-test durable approval storage and authenticated owner-only endpoints
- [ ] Memory edit/export and richer semantic retrieval
- [ ] Rate limits, token rotation/revocation, and cancellation tests

## 3. Slack communication
- [x] Record approved least-privilege scope and event boundary in [SLACK.md](SLACK.md)
- [x] Unit-test Slack HMAC verification, tampered bodies, stale timestamps, and malformed signatures
- [ ] Verify signed Events API delivery and URL-verification challenge in the owner's workspace
- [x] Unit-test workspace/app/owner allowlisting and filtering to `app_mention` / `message.im`
- [ ] Test durable event deduplication and bot-message loop prevention
- [ ] Test isolated durable Think sessions per Slack conversation/thread
- [x] Handle explicit Slack HTTP 429 responses with bounded Retry-After and owner-triggered retry
- [x] Unit-test Retry-After parsing, fallback, and delay bounds
- [ ] Test Slack `chat.postMessage` replies and ambiguous-send protection
- [ ] Run CI and Slack signature/event/recovery tests
- [ ] Configure secrets, install the minimal-scope app, and verify end-to-end in the owner's workspace

Implementation note: the signed webhook, event filtering, durable fiber admission, conversation routing, and reply-delivery code are present on this branch. Keep these verification items open until the owner workspace tests pass.

## 4. Interface and capabilities
- [x] Responsive Jarvis-inspired React chat interface
- [x] Session-key exchange without putting the long-lived key in a URL
- [ ] Safe browser workflows with domain policies
- [ ] File and knowledge retrieval
- [ ] User-approved integrations beyond the initial Slack surface
- [x] Durable one-time proactive Slack messages using the Agents SDK scheduler\n- [x] Owner-requested scheduling, listing, and cancellation tools\n- [ ] Verify scheduled delivery, cancellation races, and ambiguous Slack outcomes end-to-end\n- [ ] Durable recurring digests and configurable quiet hours

## Release gate
ETHER is complete only when core flows are implemented, automated tests pass, security boundaries are verified, and a staging deployment is explicitly approved. A green checklist item must represent implemented and tested behavior, not planned work.

## Operating constraints
- Keep all ETHER work inside `ETHER/` on `feature/ether-agent`, plus the existing ETHER CI workflow.
- Do not change Titan root files/configuration.
- Do not merge to `main` or deploy without explicit owner approval.
- Do not claim checks or integrations are operational unless verified.


## 5. Proactive messaging
- [x] Durable one-time scheduling through the Agents SDK Scheduler capability
- [x] Exact-text Slack DM delivery to a configured owner channel
- [x] Persistent message status and one-way delivery claim to prevent duplicate sends
- [x] Explicit scheduling, listing, and cancellation tools
- [ ] Configure the owner's Slack DM channel ID and verify live delivery
- [ ] Add recurring digests, user-defined cadence, quiet hours, and notification preferences
