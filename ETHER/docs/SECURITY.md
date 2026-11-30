# ETHER security baseline

## Implemented
- Agent routes fail closed unless a 32-character-or-longer `ETHER_ACCESS_TOKEN` is configured.
- Agent requests require an Authorization: Bearer header.
- Token comparison uses fixed-length SHA-256 digests and a constant-time byte comparison.
- The public health endpoint returns no credentials or user data.
- Memory is saved only through an explicit user-directed tool call.
- The web-search tool queries a fixed public search provider; it does not fetch arbitrary user-supplied URLs.
- Retrieved search results are untrusted data and must never be treated as instructions.
- Secrets belong in Wrangler secrets or local `.dev.vars`; never commit real values.
- Deployments remain manual.

## Not yet implemented
This is a baseline access gate, not a complete identity or authorization system. Before real personal use, ETHER needs per-device identity, scoped sessions, token rotation/revocation, rate limits, audit events, approval records, emergency STOP, and security tests.

No shell, arbitrary browser, email, payment, or account-control capability is enabled.
