# ETHER

ETHER is a personal autonomous agent hosted on Cloudflare. It lives in this folder as an independent Worker project inside the Titan repository. Titan's root Worker and deployment configuration are not modified.

## Included
- Think-powered durable chat with streaming and SQLite session history
- Workers AI inference (default model: GLM 4.7 Flash)
- Persistent writable session memory plus explicit save/recall tools
- Read-only public web search and current-time tools
- Privacy-preserving audit trail for tool execution (tool name and outcome only)
- Owner-controlled emergency STOP blocks tool execution across sessions
- React chat interface with a short-lived session-token exchange
- Private access key never placed in the WebSocket URL
- GitHub Actions typecheck, Vite build, and Wrangler dry-run

## Slack integration

Slack is a planned first-class communication surface for ETHER. The approved design is limited to DMs and explicit @mentions in the existing Harry Jees workspace, with no broad channel reading. See [docs/SLACK.md](docs/SLACK.md) for the exact approved scopes, event subscriptions, security design, and implementation status. The integration is not yet deployed or operational.

## Local setup

Use Node.js 24 or newer:

```bash
cd ETHER
npm install
cp .dev.vars.example .dev.vars
```

Set a long random `ETHER_ACCESS_TOKEN` in `.dev.vars`, then:

```bash
npm run typecheck
npm run dev
```

Open the local Vite URL. Enter the access key to exchange it for a 15-minute signed session token. The key is held in application memory only (not local or session storage) and exchanged for a fresh 15-minute token on agent connection or reconnect. Each browser tab uses its own named agent session.

## Deploy

Deployment is manual:

```bash
npx wrangler secret put ETHER_ACCESS_TOKEN
npm run deploy
```

Before deployment, verify model availability and account usage limits. CI does not deploy. No production deployment is implied.

## Security boundary

The current web tool performs public search only; it does not open arbitrary URLs or take actions on third-party services. Memory is written only when the user explicitly asks ETHER to remember something. See [docs/SECURITY.md](docs/SECURITY.md).
