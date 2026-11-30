export function slackRetryDelaySeconds(value: string | null): number {
  if (value === null || !/^\d{1,5}$/.test(value.trim())) return 60;
  const seconds = Number(value);
  return Math.max(1, Math.min(3600, seconds));
}
