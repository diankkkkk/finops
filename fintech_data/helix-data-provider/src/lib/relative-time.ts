/**
 * Format an ISO date string as a short relative-time label
 * ("3 days ago", "2 weeks ago", "May 15") — used by tile footers
 * to give a concrete freshness signal without abbreviating to "v2.4".
 */
export function relativeTimeShort(isoDate: string, now: Date = new Date()): string {
  const then = new Date(isoDate);
  if (Number.isNaN(then.getTime())) return isoDate;
  const diffMs = now.getTime() - then.getTime();
  const day = 1000 * 60 * 60 * 24;
  const days = Math.floor(diffMs / day);
  if (days < 0) return "soon";
  if (days === 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  if (days < 14) return "a week ago";
  if (days < 30) return `${Math.floor(days / 7)} weeks ago`;
  if (days < 60) return "a month ago";
  if (days < 365) return `${Math.floor(days / 30)} months ago`;
  return then.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

/** ISO date (YYYY-MM-DD) `days` before today. Used for catalog
 *  "last updated" stamps so they stay recent instead of drifting
 *  further into the past with every month the demo runs. */
export function daysAgo(days: number, now: Date = new Date()): string {
  return new Date(now.getTime() - days * 24 * 60 * 60 * 1000).toISOString().slice(0, 10);
}
