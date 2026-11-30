export function normalizeApprovalRequest(action: string, summary: string): { action: string; summary: string } | null {
  const cleanAction = action.trim();
  const cleanSummary = summary.trim();
  if (cleanAction.length < 2 || cleanAction.length > 80 ||
      cleanSummary.length < 5 || cleanSummary.length > 500 ||
      /[\u0000-\u001f\u007f]/.test(cleanAction) ||
      /[\u0000-\u001f\u007f]/.test(cleanSummary)) return null;
  return { action: cleanAction, summary: cleanSummary };
}

export function canResolveApproval(status: string, expiresAt: number, now: number): boolean {
  return status === "pending" && Number.isFinite(expiresAt) && expiresAt > now;
}
