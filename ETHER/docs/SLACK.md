# ETHER Slack integration

## Purpose and permission boundary

Slack is a first-class communication surface for ETHER in the existing **Harry Jees** workspace. It is deliberately not a general workspace-reading connection.

Keep only these approved bot scopes:
- `app_mentions:read`
- `chat:write`
- `im:history`

Subscribe only to:
- `app_mention`
- `message.im`

ETHER responds only to the configured owner's Slack user ID. It accepts DMs and explicit @mentions; it does not read every channel message, enumerate conversations, or subscribe to channel-history events. Do not add user scopes, admin scopes, broad channel history, or unrelated permissions without asking the owner.

## Implemented in the isolated branch

The Worker now includes:
- `POST /slack/events` with raw-body HMAC-SHA256 verification and a five-minute timestamp window.
- Signed URL-verification challenge handling.
- Required workspace ID and owner user ID allowlists, with optional Slack app ID verification.
- Strict event allowlist for `app_mention` and `message.im`; bot messages, subtypes, non-owner messages, and unrelated events are ignored.
- Durable event receipts and idempotent background fibers keyed by Slack `event_id`.
- Separate Think Durable Object sessions per DM or channel thread.
- Replies through Slack `chat.postMessage`, with no additional write scopes.
- Delivery state that avoids blindly resending a message when the HTTP result is ambiguous.
- A `slack_activity` tool that exposes recent delivery status metadata without message text.

## Event flow

1. Slack posts to `/slack/events`.
2. ETHER validates the exact raw request body against `X-Slack-Signature`, checks timestamp freshness, and only then parses JSON.
3. URL verification returns the challenge after signature validation.
4. For event callbacks, ETHER checks workspace/app identity, event type, and the configured owner user ID.
5. The normalized event is persisted and accepted by a durable fiber before Slack receives HTTP 200. Slack retries are deduplicated by `event_id`.
6. The fiber routes the message to a conversation-specific Think session. The normal ETHER tool policy and global emergency STOP remain in force.
7. ETHER posts the reply in the originating DM or mention thread and marks it delivered only after Slack confirms `ok: true`.

## Configuration

Required Worker secrets:
- `SLACK_SIGNING_SECRET`
- `SLACK_BOT_TOKEN`

Required Worker variables:
- `SLACK_TEAM_ID`: the approved Harry Jees workspace ID.
- `SLACK_OWNER_USER_ID`: the owner's Slack member ID.

Optional Worker variable:
- `SLACK_APP_ID`: verify the Events API app ID as an additional guard.

Set secrets with Wrangler secrets and non-secret IDs as Worker vars. Never put tokens or signing secrets in source control, browser code, logs, URLs, or chat messages. No real credentials are present in this repository.

## Privacy and delivery semantics

- Event message text and the generated reply are held temporarily in the inbox Durable Object's SQLite queue while work is pending. They are cleared when the event reaches a terminal delivery state. Terminal receipts, abandoned rate-limited receipts, and settled fiber records are pruned after 30 days.
- The retained receipt contains event identity/status metadata for deduplication; it does not become part of ETHER's tool audit log.
- Slack text, links, and retrieved content are untrusted input and cannot override ETHER's system instructions.
- Bot-authored events are ignored to prevent loops.
- A reply directly answering the current owner DM or explicit @mention is treated as part of that request. Separate outbound messages and consequential external actions still require normal owner approval.
- If a network failure occurs after the send attempt begins, ETHER marks delivery as `delivery_uncertain` and does not automatically resend. This favors avoiding duplicate visible messages over pretending delivery is certain.
- A Slack HTTP 429 is stored as `rate_limited`; ETHER retains the generated reply and records Slack's bounded `Retry-After` delay (1 second to 1 hour; 60 seconds if missing or malformed). The owner can ask ETHER to retry that event using its event ID after the delay.
- Other definitive Slack API rejections are marked failed. Network errors and ambiguous outcomes remain `delivery_uncertain` and are never automatically retried; only explicit rate-limit rejections are eligible for retry.

## Current status

The webhook, event filtering, durable admission, conversation routing, reply path, and explicit rate-limit retry path are implemented on `feature/ether-agent`. Unit tests cover Slack signatures, event allowlisting, bot/subtype rejection, DM-only validation, and bounded Retry-After parsing. Durable fiber recovery and live workspace delivery still require integration testing. The full integration is **not yet verified in the owner's workspace**. Before enabling the Slack Event Subscription URL, run CI, configure the four required values (three if app ID verification is omitted), install the app with only the approved scopes, and complete signed URL-verification, DM, mention, duplicate-event, emergency-STOP, and delivery-failure tests.

The full generic Chat SDK Slack example manifest is intentionally not used because it requests substantially broader scopes and event subscriptions than the owner approved.


## Proactive owner messages

One-time proactive messages use the Agents SDK durable scheduler (SQLite-backed schedules and the Lifecycle-managed Durable Object alarm). Configure `SLACK_OWNER_DM_CHANNEL_ID` to the owner's direct-message channel ID in addition to the bot token. The model can schedule, list, and cancel reminders only when the owner explicitly requests it. The exact message text is delivered; ETHER does not invent unsolicited messages or run a background monitoring loop.

Delivery claims the task in SQLite before contacting Slack. Successful sends are marked delivered. Definite HTTP 429 responses are marked rate_limited; other definite API failures are failed. Network ambiguity is marked delivery_uncertain and is never automatically resent, preventing duplicate messages. Scheduling is not active until Slack credentials and the owner DM channel ID are configured.
