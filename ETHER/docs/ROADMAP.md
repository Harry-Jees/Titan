# ETHER implementation milestones

## 1. Runtime foundation
- [x] Isolated Cloudflare Worker project under Titan/ETHER
- [x] Think-based Durable Object agent
- [x] Workers AI model binding
- [x] Durable Think chat sessions and streaming
- [x] Protected agent routes with short-lived signed session tokens
- [x] Separate Wrangler config; Titan root deployment untouched
- [ ] Verify dependency installation, typecheck, build, and dry-run in CI

## 2. Agent core and safety
- [x] Persistent writable session memory context
- [x] Explicit-save, recall, list, and forget memory tools
- [x] Current-time tool
- [x] Read-only public web search tool
- [x] Privacy-preserving tool audit trail (tool name, status, timestamps only)
- [x] Owner-controlled global emergency STOP for tool execution
- [ ] Approval queue and durable approval records for consequential actions
- [ ] Memory edit/export and richer semantic retrieval
- [ ] Rate limits, token rotation/revocation, and cancellation tests

## 3. Slack communication
- [x] Record approved least-privilege scope and event boundary in [SLACK.md](SLACK.md)
- [x] Implement signed Slack Events API receiver with timestamp validation
- [x] Implement signed URL-verification challenge handling
- [x] Enforce owner/workspace allowlist and accept only `app_mention` and `message.im`
- [x] Add durable event deduplication and bot-message loop prevention
- [x] Route into isolated durable Think sessions per Slack conversation/thread
- [x] Add Slack `chat.postMessage` reply delivery and ambiguous-send protection
- [ ] Run CI and Slack signature/event/recovery tests
- [ ] Configure secrets, install the minimal-scope app, and verify end-to-end in the owner's workspace

## 4. Interface and capabilities
- [x] Responsive Jarvis-inspired React chat interface
- [x] Session-key exchange without putting the long-lived key in a URL
- [ ] Safe browser workflows with domain policies
- [ ] File and knowledge retrieval
- [ ] User-approved integrations beyond the initial Slack surface
- [ ] Durable scheduled tasks and notifications

## Release gate
ETHER is complete only when core flows are implemented, automated tests pass, security boundaries are verified, and a staging deployment is explicitly approved. A green checklist item must represent implemented and tested behavior, not planned work.

## Operating constraints
- Keep all ETHER work inside `ETHER/` on `feature/ether-agent`, plus the existing ETHER CI workflow.
- Do not change Titan root files/configuration.
- Do not merge to `main` or deploy without explicit owner approval.
- Do not claim checks or integrations are operational unless verified.
