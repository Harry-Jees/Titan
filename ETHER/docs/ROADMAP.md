# ETHER implementation milestones

## 1. Runtime foundation
- [x] Isolated Cloudflare Worker project under Titan/ETHER
- [x] Think-based Durable Object agent entry point
- [x] Workers AI model binding
- [x] Protected agent route and public health check
- [x] Separate Wrangler config; no changes to Titan's root deployment
- [ ] Install dependencies and verify typecheck/build in a real Node environment

## 2. Agent core
- [ ] Durable conversation history and explicit memory model
- [ ] Tool registry with strict schemas and permission levels
- [ ] Approval queue for consequential actions
- [ ] Audit trail and emergency STOP
- [ ] Retry, timeout, cancellation, and usage-budget controls

## 3. Personal agent capabilities
- [ ] Web search and source-grounded research
- [ ] Safe browser workflows
- [ ] File and knowledge retrieval
- [ ] User-approved integrations
- [ ] Scheduled and recurring tasks that run while the user's PC is off

## 4. Interface and identity
- [ ] Responsive Jarvis-inspired control interface
- [ ] Device-bound identity and secure session handling
- [ ] Live task status, approvals, and activity history
- [ ] Memory inspection, correction, export, and deletion

## Release gate
ETHER is complete only when its core flows are implemented, tests pass, security boundaries are verified, and a staging deployment is explicitly approved. A green checklist item must represent implemented and tested behavior, not planned work.
