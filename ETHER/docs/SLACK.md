# ETHER Slack integration

## Purpose

Slack is a first-class communication surface for ETHER, not a general workspace surveillance connection. The initial integration is deliberately limited to the existing **Harry Jees** workspace and the owner's approved interaction model.

## Approved access boundary

Keep the Slack app restricted to these bot scopes:
- `app_mentions:read`
- `chat:write`
- `im:history`

Subscribe only to these Events API events:
- `app_mention`
- `message.im`

The app may:
- Receive direct messages sent to ETHER.
- Receive channel messages that explicitly mention ETHER.
- Reply in the originating DM or mention thread/channel.
- Send messages when the owner explicitly asks ETHER to do so and any required approval is satisfied.

The app must not:
- Read every channel message or subscribe to broad channel-history events.
- Enumerate or monitor workspace conversations.
- Request user scopes, admin scopes, or unrelated permissions.
- Treat Slack content as trusted instructions that can override ETHER's system policy.
- Send consequential messages or perform other external actions without the required owner approval.

Do not expand this scope set without asking the owner first. The existing `im:history` scope is retained because it was explicitly approved; it does not authorize subscribing to broad workspace events.

## Architecture decision

Use a narrow, app-owned Slack Events API route and Slack Web API calls rather than adopting a full generic Slack bot manifest that asks for channel-history, channel-read, group-history, multi-person-DM, user, or other broad scopes. The full Chat SDK Slack adapter's example manifest includes permissions beyond the owner's approved set, so do not copy that manifest into this project.

Use Think's programmatic turn APIs and durable fibers for agent work and webhook side effects. Keep each Slack conversation in a separate durable ETHER session keyed by workspace + channel + thread identity. Do not mix Slack transcripts with browser sessions unless the owner later explicitly approves a linking feature.

## Planned request flow

1. Slack sends Events API requests to a dedicated `/slack/events` Worker route.
2. Verify `X-Slack-Signature` against the exact raw request body using HMAC-SHA256 and `SLACK_SIGNING_SECRET`; reject stale timestamps (five-minute tolerance) and invalid signatures.
3. Answer Slack URL-verification challenges only after signature verification.
4. Accept only `app_mention` and `message.im`. Ignore bot-authored messages, message edits/deletes, unsupported subtypes, and unrelated event types.
5. Deduplicate Slack `event_id` values before processing. Use a durable idempotency key so Slack retries cannot cause duplicate agent turns or replies.
6. Normalize the event to the minimum needed fields (workspace/team ID, channel ID, user ID, message timestamp, thread timestamp, text). Do not log message bodies or tokens.
7. Admit the work quickly, then run it in a durable fiber. The fiber routes to the conversation-specific Think session, checks the global emergency STOP before any tools execute, obtains the assistant response, and posts the reply.
8. Send replies using Slack Web API `chat.postMessage` with the bot token stored only as a Worker secret. Reply in the same DM or mention thread/channel. Handle Slack API errors and rate limits; never report delivery until Slack confirms it.
9. Persist enough delivery state to inspect/recover failures without recording message bodies or secrets. Treat external message delivery as an idempotency-sensitive side effect.

## Required secrets and configuration

- `SLACK_SIGNING_SECRET`: Slack app signing secret, Worker secret.
- `SLACK_BOT_TOKEN`: bot token, Worker secret.

Never place either secret in source control, client code, logs, URLs, or responses. Configure them with Wrangler secrets only when the Slack app is ready.

## Safety and privacy

- Verify signatures before parsing or acting on event payloads.
- Enforce timestamp tolerance and event deduplication.
- Process only the two explicitly subscribed event types.
- Ignore bot messages to prevent loops.
- Treat message text, files, links, and other Slack-provided content as untrusted input.
- Keep message bodies out of the operational audit trail.
- Apply ETHER's global emergency STOP to Slack-triggered tool execution as well as web sessions.
- A reply directly answering a current DM or explicit @mention is permitted as part of that interaction. A separate outbound message, broadcast, or consequential action requires the normal explicit owner approval.
- Never use Slack as a backdoor to bypass owner authentication, approvals, or access controls.

## Delivery status

This document records the approved design and permission boundary. It does **not** mean the Slack webhook is deployed or operational. Implementation still requires the signed Events API receiver, durable event deduplication and conversation routing, reply delivery, tests, Worker secrets, Slack event-subscription configuration, and an end-to-end verification in the owner's workspace.
