# ETHER security baseline

- The agent route is closed unless a 32-character-or-longer `ETHER_ACCESS_TOKEN` is configured.
- Agent requests require an Authorization: Bearer header.
- Token comparison uses fixed-length SHA-256 digests and a constant-time byte comparison.
- The public health endpoint returns no credentials or user data.
- No tools that perform external side effects are registered in this initial milestone.
- No browser, shell, filesystem, email, payment, or account-control capability is enabled yet.
- Secrets belong in Wrangler secrets or local `.dev.vars`; never commit real values.
- Deployments remain manual and require explicit owner approval.

This is a starting access gate, not a complete identity or authorization system. Before real personal use, ETHER needs per-device identity, scoped sessions, revocation, audit events, rate limits, approval records, and a tested emergency stop.
