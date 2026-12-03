/**
 * Live mode client helpers (APP_MODE=live on the server). In the demo app
 * /api/mode returns { mode: 'demo' } and every live surface stays hidden.
 */
import { useEffect, useState } from 'react';
import { okOrThrow } from './api';
import { dataMutated } from './events';

export type AppModeInfo = {
  mode: 'demo' | 'live';
  scanTs: string | null;
  syncedAt: string | null;
  jobConfigured: boolean;
  scenarios: Array<{ id: string; label: string }>;
};

export type LiveRun = {
  runId: number;
  lifeCycle: string;
  result: string | null;
  message: string | null;
  mode: string;
  scenario: string;
  startedAt: number | null;
  endedAt: number | null;
  tasks: Array<{ key: string; lifeCycle: string; result: string | null }>;
};

export type ScanHistory = {
  scans: Array<{ scanTs: string; counts: Record<string, number>; items: Array<{ findingId: string; event: string; reason: string | null }> }>;
  runs: LiveRun[];
};

let cached: AppModeInfo | null = null;
const listeners = new Set<(m: AppModeInfo) => void>();

export async function fetchMode(): Promise<AppModeInfo> {
  const res = await okOrThrow(await fetch('/api/mode'), '/api/mode');
  cached = (await res.json()) as AppModeInfo;
  listeners.forEach((l) => l(cached!));
  return cached;
}

/** Mode + scan clock; refetches whenever app data is mutated (a reconcile). */
export function useAppMode(): AppModeInfo | null {
  const [m, setM] = useState<AppModeInfo | null>(cached);
  useEffect(() => {
    listeners.add(setM);
    if (!cached) void fetchMode().catch(() => undefined);
    const off = dataMutated.subscribe(() => void fetchMode().catch(() => undefined));
    return () => { listeners.delete(setM); off(); };
  }, []);
  return m;
}

async function post<T>(path: string, body?: unknown): Promise<T> {
  const res = await okOrThrow(
    await fetch(path, {
      method: 'POST',
      headers: body ? { 'content-type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    }),
    path,
  );
  return res.json();
}

export const advanceDay = (scenario: string) => post<{ runId: number }>('/api/admin/advance', { scenario });
export const resetLive = () => post<{ runId: number }>('/api/admin/reset-live');
export const rescanSync = () => post<{ ok: boolean; result: unknown }>('/api/admin/rescan-sync');

export async function fetchRun(id: number): Promise<{ run: LiveRun; sync: unknown }> {
  const res = await okOrThrow(await fetch(`/api/admin/runs/${id}`), `/api/admin/runs/${id}`);
  return res.json();
}

export async function fetchScanHistory(): Promise<ScanHistory> {
  const res = await okOrThrow(await fetch('/api/admin/scan-history'), '/api/admin/scan-history');
  return res.json();
}

export function fmtScan(ts: string | null): string {
  if (!ts) return '—';
  return new Date(ts).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
}
