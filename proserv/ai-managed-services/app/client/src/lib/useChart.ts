/**
 * Shared, cached fetch of /api/charts/:key (config/queries/<key>.sql).
 * One in-flight request per key; every component reading the same key
 * shares the result. Numeric-looking cells are coerced to numbers.
 */
import { useEffect, useState } from 'react';

type Row = Record<string, unknown>;
const cache = new Map<string, Promise<Row[]>>();

function coerce(rows: Row[]): Row[] {
  return rows.map((r) => {
    const out: Row = {};
    for (const [k, v] of Object.entries(r)) {
      if (typeof v === 'string' && v.trim() !== '' && /^-?[\d.]+(E-?\d+)?$/i.test(v)) out[k] = Number(v);
      else out[k] = v;
    }
    return out;
  });
}

export function fetchChart<T = Row>(key: string): Promise<T[]> {
  if (!cache.has(key)) {
    const p = fetch(`/api/charts/${key}`)
      .then(async (r) => {
        const b = await r.json();
        if (!r.ok) throw new Error(b?.error ?? `HTTP ${r.status}`);
        return coerce((b.data ?? []) as Row[]);
      })
      .catch((e) => {
        cache.delete(key); // allow retry on next mount
        throw e;
      });
    cache.set(key, p);
  }
  return cache.get(key)! as Promise<T[]>;
}

export function useChart<T = Row>(key: string) {
  const [rows, setRows] = useState<T[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    fetchChart<T>(key)
      .then((d) => alive && setRows(d))
      .catch((e) => alive && setError(String(e?.message ?? e)));
    return () => {
      alive = false;
    };
  }, [key]);
  return { rows, error, loading: rows == null && !error };
}

export type ScanContext = {
  as_of_ts: string;
  current_quarter: string;
  week_of_year: number;
  migration_go_live_date: string;
  clients: number;
  practices: number;
  domains: number;
  /** config/focus_segment.csv label (e.g. the incident segment the handoff signals monitor). */
  focus_segment: string | null;
};

/** The demo's scan clock + book size (silver_scan_metadata). */
export function useScanContext() {
  const { rows } = useChart<ScanContext>('scan_context');
  const ctx = rows?.[0] ?? null;
  const scanTime = ctx ? new Date(ctx.as_of_ts) : null;
  const hhmm = scanTime ? scanTime.toISOString().slice(11, 16) : null;
  return {
    ctx,
    scanTime,
    period: ctx ? `Week ${ctx.week_of_year} · ${ctx.current_quarter}` : '',
    segment: ctx?.focus_segment ?? null,
    book: ctx ? `${ctx.practices} practices · ${ctx.clients} clients` : '',
    scanLine: ctx
      ? `scan ${hhmm} UTC · ${ctx.clients} clients · ${ctx.practices} practices · ${ctx.domains} domains`
      : '',
  };
}
