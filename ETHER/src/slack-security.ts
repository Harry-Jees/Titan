export async function verifySlackSignature(request: Request, rawBody: string, signingSecret: string): Promise<boolean> {
  const timestamp = request.headers.get("x-slack-request-timestamp") || "";
  const signature = request.headers.get("x-slack-signature") || "";
  if (!/^\d{1,12}$/.test(timestamp) || !/^v0=[a-f0-9]{64}$/.test(signature)) return false;
  const seconds = Number(timestamp);
  if (!Number.isSafeInteger(seconds) || Math.abs(Math.floor(Date.now() / 1000) - seconds) > 300) return false;
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(signingSecret),
    { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const digest = new Uint8Array(await crypto.subtle.sign("HMAC", key,
    new TextEncoder().encode(`v0:${timestamp}:${rawBody}`)));
  const expected = `v0=${Array.from(digest, (byte) => byte.toString(16).padStart(2, "0")).join("")}`;
  let mismatch = expected.length ^ signature.length;
  for (let i = 0; i < Math.min(expected.length, signature.length); i++) {
    mismatch |= expected.charCodeAt(i) ^ signature.charCodeAt(i);
  }
  return mismatch === 0;
}

export type SlackEventInput = {
  eventId: string;
  teamId: string;
  eventType: "app_mention" | "message.im";
  channelId: string;
  userId: string;
  messageTs: string;
  threadTs: string | null;
  text: string;
};

export type SlackEventEnvelope = {
  type?: string;
  challenge?: string;
  team_id?: string;
  api_app_id?: string;
  event_id?: string;
  event?: {
    type?: string;
    subtype?: string;
    bot_id?: string;
    user?: string;
    channel?: string;
    channel_type?: string;
    ts?: string;
    thread_ts?: string;
    text?: string;
  };
};

export function normalizeSlackEvent(
  payload: SlackEventEnvelope,
  allowlist: { teamId: string; ownerUserId: string; appId?: string },
): SlackEventInput | null {
  if (payload.type !== "event_callback" || payload.team_id !== allowlist.teamId) return null;
  if (allowlist.appId && payload.api_app_id !== allowlist.appId) return null;
  const event = payload.event;
  if (!payload.event_id || !/^[A-Za-z0-9_-]{1,128}$/.test(payload.event_id) ||
      !event || (event.type !== "app_mention" && event.type !== "message.im")) return null;
  if (event.subtype || event.bot_id || !event.user || event.user !== allowlist.ownerUserId ||
      !event.channel || !/^[A-Z0-9]{8,}$/.test(event.channel) ||
      !event.ts || !/^\\d{1,20}\\.\\d{1,10}$/.test(event.ts) ||
      typeof event.text !== "string" || !event.text.trim()) return null;
  if (event.type === "message.im" && event.channel_type !== "im") return null;
  const text = event.text.replace(/<@[A-Z0-9]+>/g, "").trim().slice(0, 6000);
  if (!text) return null;
  return {
    eventId: payload.event_id,
    teamId: payload.team_id,
    eventType: event.type,
    channelId: event.channel,
    userId: event.user,
    messageTs: event.ts,
    threadTs: event.thread_ts || null,
    text,
  };
}
