export function normalizeProactiveMessage(
  message: string, runAt: string, now: number,
): { message: string; runAt: string; timestamp: number } | null {
  const clean = message.trim();
  if (clean.length < 2 || clean.length > 1500 || /[\\u0000-\\u0008\\u000b\\u000c\\u000e-\\u001f\\u007f]/.test(clean)) return null;
  const timestamp = Date.parse(runAt);
  if (!Number.isFinite(timestamp) || timestamp < now + 60_000 || timestamp > now + 90 * 24 * 60 * 60 * 1000) return null;
  return { message: clean, runAt: new Date(timestamp).toISOString(), timestamp };
}
