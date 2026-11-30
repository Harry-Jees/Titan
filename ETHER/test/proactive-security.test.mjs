import test from "node:test";
import assert from "node:assert/strict";
import { normalizeProactiveMessage } from "../src/proactive-security.ts";

test("normalizes bounded proactive messages and ISO dates", () => {
  const now = Date.now();
  const result = normalizeProactiveMessage("  Reminder: review the notes  ", new Date(now + 120_000).toISOString(), now);
  assert.equal(result?.message, "Reminder: review the notes");
  assert.equal(result?.timestamp, Date.parse(result!.runAt));
});

test("rejects invalid text and control characters", () => {
  const now = Date.now();
  const due = new Date(now + 120_000).toISOString();
  assert.equal(normalizeProactiveMessage("x", due, now), null);
  assert.equal(normalizeProactiveMessage("A\\nB", due, now), null);
  assert.equal(normalizeProactiveMessage("x".repeat(1501), due, now), null);
});

test("requires a future schedule between one minute and ninety days", () => {
  const now = Date.now();
  assert.equal(normalizeProactiveMessage("Reminder", new Date(now + 59_999).toISOString(), now), null);
  assert.equal(normalizeProactiveMessage("Reminder", new Date(now + 90 * 86400000 + 1).toISOString(), now), null);
  assert.equal(normalizeProactiveMessage("Reminder", "not-a-date", now), null);
});
