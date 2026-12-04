// Small pure helpers for the Discover page: friendly dates and "new since your last visit".

export const FIRST_VISIT_DAYS = 3;
const DAY_MS = 86_400_000;

function dayNumber(d: Date): number {
  return Math.floor(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()) / DAY_MS);
}

export function relativeDay(iso: string | null, now: Date = new Date()): string {
  if (!iso) return "";
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return "";
  const days = dayNumber(now) - dayNumber(then);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  return then.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
}

// Published after the previous visit; on a first visit, anything from the last few days.
export function isNewSince(publishedAt: string | null, lastSeen: string | null, now: Date = new Date()): boolean {
  if (!publishedAt) return false;
  const published = new Date(publishedAt).getTime();
  if (Number.isNaN(published)) return false;
  const since = lastSeen ? new Date(lastSeen).getTime() : now.getTime() - FIRST_VISIT_DAYS * DAY_MS;
  return published > since;
}

// Per-browser, per-dev-user memory of the last Discover visit (a convenience, not data).
export function lastSeenKey(user: string): string {
  return `delphi.discover.lastSeen.${user}`;
}

export function readLastSeen(user: string): string | null {
  try {
    return window.localStorage.getItem(lastSeenKey(user));
  } catch {
    return null;
  }
}

export function writeLastSeen(user: string, iso: string): void {
  try {
    window.localStorage.setItem(lastSeenKey(user), iso);
  } catch {
    // Storage blocked: every visit counts as a first visit, which is harmless.
  }
}
