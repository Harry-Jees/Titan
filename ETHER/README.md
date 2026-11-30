# ETHER

ETHER is an autonomous personal agent hosted on Cloudflare. It lives in this folder as an independent Worker project inside the Titan repository. Titan's root Worker and deployment configuration are not modified.

## Stack
- Cloudflare Workers + Durable Objects
- Cloudflare Agents SDK and the experimental Think harness
- Workers AI for inference
- TypeScript

## Included capabilities
- Durable Think chat sessions and streaming
- Workers AI model binding (default: GLM 4.7 Flash)
- Persistent SQLite-backed personal memory tools
- Read-only public web search tool
- Current-time tool
- Bearer-token protection for agent routes
- GitHub Actions typecheck and Wrangler dry-run

## Local setup

Use Node.js 24 or newer:

```bash
cd ETHER
npm install
cp .dev.vars.example .dev.vars
```

Set a long random `ETHER_ACCESS_TOKEN` in `.dev.vars`, then run:

```bash
npm run typecheck
npm run dev
```

The chat route is `/agents/ether-agent/<session-name>`. Send the bearer token in the Authorization header. The public `/health` endpoint does not expose secrets.

## Deploy

Deployment is manual:

```bash
npx wrangler secret put ETHER_ACCESS_TOKEN
npm run deploy
```

Do not deploy until the account's Workers AI model availability, Durable Object migration, access-token setup, and usage budget have been checked. No deployment is performed by CI.

## Security boundary

The current web tool performs public search only; it does not open arbitrary URLs or take actions on third-party services. Memory is written only when the user explicitly asks ETHER to remember something. External side effects require a separate approval layer before any such tools are introduced.

See [docs/SECURITY.md](docs/SECURITY.md) and [docs/ROADMAP.md](docs/ROADMAP.md).
