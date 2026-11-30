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
