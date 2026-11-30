import test from "node:test";
import assert from "node:assert/strict";
import { slackRetryDelaySeconds } from "../src/slack-retry.ts";

test("uses Slack Retry-After seconds within the supported range", () => {
  assert.equal(slackRetryDelaySeconds("30"), 30);
  assert.equal(slackRetryDelaySeconds("1"), 1);
});

test("clamps extreme retry delays", () => {
  assert.equal(slackRetryDelaySeconds("0"), 1);
  assert.equal(slackRetryDelaySeconds("99999"), 3600);
});

test("uses a conservative default for missing or malformed headers", () => {
  assert.equal(slackRetryDelaySeconds(null), 60);
  assert.equal(slackRetryDelaySeconds("later"), 60);
  assert.equal(slackRetryDelaySeconds("-5"), 60);
});
