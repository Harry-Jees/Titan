import test from "node:test";
import assert from "node:assert/strict";
import { normalizeApprovalRequest } from "../src/approval-security.ts";

test("approval request trims bounded action and summary", () => {
  assert.deepEqual(normalizeApprovalRequest("  Send message  ", "  Send the exact message to the selected Slack DM.  "), {
    action: "Send message",
    summary: "Send the exact message to the selected Slack DM.",
  });
});

test("approval request rejects empty and oversized fields", () => {
  assert.equal(normalizeApprovalRequest("x", "too short"), null);
  assert.equal(normalizeApprovalRequest("a".repeat(81), "A valid summary."), null);
  assert.equal(normalizeApprovalRequest("Valid action", "a".repeat(501)), null);
});

test("approval request rejects control characters", () => {
  assert.equal(normalizeApprovalRequest("Send\nmessage", "A valid summary."), null);
  assert.equal(normalizeApprovalRequest("Send message", "A valid\u0000summary."), null);
});
