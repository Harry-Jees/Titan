# ETHER implementation milestones

## 1. Runtime foundation
- [x] Isolated Cloudflare Worker project under Titan/ETHER
- [x] Think-based Durable Object agent entry point
- [x] Workers AI model binding
- [x] Protected agent route and public health check
- [x] Separate Wrangler config; Titan root deployment untouched
- [x] Persistent Think chat sessions and streaming (provided by Think)
- [ ] Verify dependency installation, typecheck, and dry-run in CI

## 2. Agent core
- [x] Explicit-save persistent memory tools (SQLite)
- [x] Current-time tool
- [x] Read-only public web search tool
- [ ] Memory edit/export and richer semantic retrieval
- [ ] Approval queue for consequential actions
- [ ] Audit trail and emergency STOP
- [ ] Rate limits, retry budgets, and cancellation tests

## 3. Personal agent capabilities
- [ ] Safe browser workflows with domain policies
- [ ] File and knowledge retrieval
- [ ] User-approved integrations
- [ ] Durable scheduled tasks that run while the user's PC is off
- [ ] Task progress, retries, and notifications

## 4. Interface and identity
- [ ] Responsive Jarvis-inspired control interface
- [ ] Device-bound identity and secure session handling
- [ ] Live task status, approvals, and activity history
- [ ] Memory inspection, correction, export, and deletion

## Release gate
ETHER is complete only when core flows are implemented, automated tests pass, security boundaries are verified, and a staging deployment is explicitly approved. A green checklist item must represent implemented and tested behavior, not planned work.
