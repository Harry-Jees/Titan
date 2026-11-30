# ETHER implementation milestones

## 1. Runtime foundation
- [x] Isolated Cloudflare Worker project under Titan/ETHER
- [x] Think-based Durable Object agent
- [x] Workers AI model binding
- [x] Durable Think chat sessions and streaming
- [x] Protected agent routes with short-lived signed session tokens
- [x] Separate Wrangler config; Titan root deployment untouched
- [ ] Verify dependency installation, typecheck, build, and dry-run in CI

## 2. Agent core
- [x] Persistent writable session memory context
- [x] Explicit-save, recall, list, and forget memory tools
- [x] Current-time tool
- [x] Read-only public web search tool
- [ ] Memory edit/export and richer semantic retrieval
- [ ] Approval queue for consequential actions
- [ ] Audit trail and emergency STOP
- [ ] Rate limits, token rotation/revocation, and cancellation tests

## 3. Interface and capabilities
- [x] Responsive Jarvis-inspired React chat interface
- [x] Session-key exchange without putting the long-lived key in a URL
- [ ] Safe browser workflows with domain policies
- [ ] File and knowledge retrieval
- [ ] User-approved integrations
- [ ] Durable scheduled tasks and notifications

## Release gate
ETHER is complete only when core flows are implemented, automated tests pass, security boundaries are verified, and a staging deployment is explicitly approved. A green checklist item must represent implemented and tested behavior, not planned work.
