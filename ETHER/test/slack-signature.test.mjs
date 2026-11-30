import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import { test } from "node:test";
import { verifySlackSignature } from "../src/slack-security.ts";

const secret = "ether-test-signing-secret";
const body = JSON.stringify({ type: "event_callback", event_id: "Ev123" });

function requestFor(rawBody, timestamp, signatureBody = rawBody) {
  const signature = createHmac("sha256", secret)
    .update(`v0:${timestamp}:${signatureBody}`)
    .digest("hex");
  return new Request("https://ether.example/slack/events", {
    method: "POST",
    headers: {
      "x-slack-request-timestamp": String(timestamp),
      "x-slack-signature": `v0=${signature}`,
    },
    body: rawBody,
  });
}

test("accepts a valid Slack HMAC signature", async () => {
  const timestamp = Math.floor(Date.now() / 1000);
  const request = requestFor(body, timestamp);
  assert.equal(await verifySlackSignature(request, body, secret), true);
});

test("rejects a modified body", async () => {
  const timestamp = Math.floor(Date.now() / 1000);
  const request = requestFor(body, timestamp);
  assert.equal(await verifySlackSignature(request, body + " ", secret), false);
});

test("rejects stale Slack timestamps", async () => {
  const timestamp = Math.floor(Date.now() / 1000) - 301;
  const request = requestFor(body, timestamp);
  assert.equal(await verifySlackSignature(request, body, secret), false);
});

test("rejects malformed signature headers", async () => {
  const timestamp = Math.floor(Date.now() / 1000);
  const request = new Request("https://ether.example/slack/events", {
    method: "POST",
    headers: {
      "x-slack-request-timestamp": String(timestamp),
      "x-slack-signature": "not-a-signature",
    },
    body,
  });
  assert.equal(await verifySlackSignature(request, body, secret), false);
});

import { normalizeSlackEvent } from "../src/slack-security.ts";

const allowed = {
  teamId: "T12345678",
  ownerUserId: "U12345678",
  appId: "A12345678",
};

function slackEvent(overrides = {}) {
  return {
    type: "event_callback",
    team_id: allowed.teamId,
    api_app_id: allowed.appId,
    event_id: "Ev123456",
    event: {
      type: "app_mention",
      user: allowed.ownerUserId,
      channel: "C12345678",
      ts: "1712345678.123456",
      text: "<@U87654321> hello ETHER",
    },
    ...overrides,
  };
}

test("normalizes owner channel mentions and strips Slack user tags", () => {
  const normalized = normalizeSlackEvent(slackEvent(), allowed);
  assert.equal(normalized?.eventType, "app_mention");
  assert.equal(normalized?.text, "hello ETHER");
  assert.equal(normalized?.threadTs, null);
});

test("accepts owner direct messages only in IM channels", () => {
  const payload = slackEvent({
    event: {
      type: "message.im",
      channel_type: "im",
      user: allowed.ownerUserId,
      channel: "D12345678",
      ts: "1712345678.123456",
      text: "hello",
    },
  });
  assert.equal(normalizeSlackEvent(payload, allowed)?.eventType, "message.im");
});

test("rejects other workspaces, users, apps, and event types", () => {
  assert.equal(normalizeSlackEvent(slackEvent({ team_id: "T87654321" }), allowed), null);
  assert.equal(normalizeSlackEvent(slackEvent({ api_app_id: "A87654321" }), allowed), null);
  assert.equal(normalizeSlackEvent(slackEvent({
    event: { ...slackEvent().event, user: "U87654321" },
  }), allowed), null);
  assert.equal(normalizeSlackEvent(slackEvent({
    event: { ...slackEvent().event, type: "message.channels" },
  }), allowed), null);
});

test("rejects bot messages, subtypes, and non-DM message.im events", () => {
  assert.equal(normalizeSlackEvent(slackEvent({
    event: { ...slackEvent().event, bot_id: "B12345678" },
  }), allowed), null);
  assert.equal(normalizeSlackEvent(slackEvent({
    event: { ...slackEvent().event, subtype: "message_changed" },
  }), allowed), null);
  assert.equal(normalizeSlackEvent(slackEvent({
    event: { ...slackEvent().event, type: "message.im", channel_type: "channel" },
  }), allowed), null);
});
