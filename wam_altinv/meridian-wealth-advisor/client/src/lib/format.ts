/** Shared display formatting for the relationship-intelligence screens.
 *  Pure + node-testable — no React, no DOM. Currency abbreviation matches the
 *  screenshots ($312.4M, $185.7M, $18.7M, $240B). */

export function fmtMoney(v: number, opts?: { decimals?: number }): string {
  const n = Number(v);
  const abs = Math.abs(n);
  if (abs >= 1e9) return `$${(n / 1e9).toFixed(opts?.decimals ?? 1)}B`;
  if (abs >= 1e6) return `$${(n / 1e6).toFixed(opts?.decimals ?? 0)}M`;
  if (abs >= 1e3) return `$${(n / 1e3).toFixed(opts?.decimals ?? 0)}K`;
  return `$${n.toFixed(opts?.decimals ?? 0)}`;
}

export function fmtMoneyExact(v: number): string {
  return `$${Number(v).toLocaleString('en-US')}`;
}

export function fmtPct(v: number, decimals = 0): string {
  return `${Number(v).toFixed(decimals)}%`;
}

export function fmtSignedPct(v: number, decimals = 0): string {
  const n = Number(v);
  return `${n >= 0 ? '+' : ''}${n.toFixed(decimals)}%`;
}

export type Tone = 'critical' | 'warning' | 'positive' | 'neutral';

export function riskTone(level: string): Tone {
  const l = (level ?? '').toLowerCase();
  if (l === 'high' || l === 'elevated') return 'critical';
  if (l === 'moderate') return 'warning';
  if (l === 'low') return 'positive';
  return 'neutral';
}

export function priorityTone(priority: string): Tone {
  const p = (priority ?? '').toLowerCase();
  if (p === 'high') return 'critical';
  if (p === 'medium') return 'warning';
  if (p === 'low') return 'positive';
  return 'neutral';
}

/** yyyy-mm-dd date portion of a timestamp string; '' for null/empty. */
export function fmtDate(ts: string): string {
  return (ts ?? '').slice(0, 10);
}
