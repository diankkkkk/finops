// Shared chart theme + formatters (Master Plan 3.0 · V0).
// Charts are built on recharts (bundled by @databricks/appkit-ui) wrapped in the
// AppKit `ChartContainer` for theming. Colors read in both light and dark mode.

export const SERIES_COLORS = [
  '#2563eb', // blue (primary series)
  '#e11d48', // rose (risk / driver)
  '#059669', // emerald (good / baseline-beating)
  '#d97706', // amber (watch)
  '#7c3aed', // violet
  '#0891b2', // cyan
];

export const MARKER_COLOR = '#e11d48'; // event markers (rose)
export const BAND_FILL = '#94a3b8'; // threshold band (slate, low opacity)

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** epoch ms → "Jan '24" */
export function fmtMonth(ms: number): string {
  const d = new Date(ms);
  return `${MONTHS[d.getMonth()]} '${String(d.getFullYear()).slice(2)}`;
}

/** date string (or Date/ms) → epoch ms, for a numeric time axis. */
export function toMs(v: string | number | Date): number {
  if (typeof v === 'number') return v;
  return new Date(v).getTime();
}

export const fmtBps = (v: number) => `${Math.round(Number(v))}`;
export const fmtBpsAxis = (v: number) => `${Math.round(Number(v))}`;
export const fmtPct = (v: number) => `${Number(v).toFixed(1)}%`;
export const fmtPct0 = (v: number) => `${Math.round(Number(v))}%`;
export const fmtX = (v: number) => `${Number(v).toFixed(2)}x`;
export const fmtNum = (v: number) => `${Number(v).toFixed(2)}`;
/** compact large numbers: 19160 → "19.2k" */
export const fmtCompact = (v: number) => {
  const a = Math.abs(Number(v));
  return a >= 1000 ? `${(Number(v) / 1000).toFixed(1)}k` : `${Math.round(Number(v))}`;
};

/** Boeing credit-event markers, shared across screens (epoch ms). */
export const BA_EVENTS: { t: number; label: string }[] = [
  { t: toMs('2024-01-05'), label: 'Door-plug' },
  { t: toMs('2025-09-05'), label: 'CreditWatch' },
  { t: toMs('2026-06-03'), label: 'IG→HY' },
];
