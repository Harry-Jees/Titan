# ETHER

ETHER is a separate, cloud-hosted personal agent project inside the Titan repository. It does not modify Titan's existing Worker, database, migrations, schedules, or deployment configuration.

## Stack
- Cloudflare Workers + Durable Objects
- Cloudflare Agents SDK with the experimental Think harness
- Workers AI for inference
- TypeScript

## Local setup

```bash
cd ETHER
npm install
npx wrangler types
npm run typecheck
npm run dev
```

Set the access token before using the agent:

```bash
npx wrangler secret put ETHER_ACCESS_TOKEN
```

The token is required for agent routes. The health endpoint is public and does not expose secrets.

## Deploy

Deployment is deliberately manual:

```bash
npm run deploy
```

Do not deploy until the account's Workers AI model availability, free-tier budget, Durable Object migration, and access-token setup have been checked.

## Current milestone

This folder contains the isolated ETHER Worker foundation, Think-powered durable agent entry point, access gate, health route, and deployment configuration. Browser UI, richer tool integrations, user/device identity, memory controls, approval workflows, scheduled tasks, and end-to-end tests are subsequent implementation milestones. No production deployment is implied.
