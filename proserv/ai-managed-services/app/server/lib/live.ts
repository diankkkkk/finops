import { getExecutionContext } from '@databricks/appkit';
import { syncFromDelta, type DataConfig, type SyncResult } from '../db/sync.js';
import type { AppDb } from '../db/index.js';

/**
 * Live mode (APP_MODE=live) — specifications/13-state-and-modes.md.
 * The demo app never sets APP_MODE, so none of this runs there.
 *   - LIVE_JOB_ID: the live scan job (advance_day → pipeline → freeze_narratives)
 *   - LIVE_POLL_MINUTES: periodic gold-fingerprint reconcile (default 5)
 */
export const APP_MODE: 'demo' | 'live' = process.env.APP_MODE === 'live' ? 'live' : 'demo';
export const LIVE_JOB_ID = process.env.LIVE_JOB_ID ?? '';

export const SCENARIOS = [
  { id: 'keep', label: 'Keep current scenario' },
  { id: 'none', label: 'Business as usual (clear knobs)' },
  { id: 'spread_misroute', label: 'Mis-routing spreads to Cavendish Wealth' },
  { id: 'fix_intake', label: 'FS clients fix intake (misroute fades)' },
  { id: 'relieve_ridgeway', label: 'Relieve Ridgeway senior analysts' },
  { id: 'overload_ridgeway', label: 'Overload Ridgeway senior analysts' },
] as const;

async function api<T>(method: 'GET' | 'POST', path: string, payload?: unknown, query: Record<string, string> = {}): Promise<T> {
  const { client } = getExecutionContext();
  return (await client.apiClient.request({
    method, path, payload, headers: new Headers(), raw: false, query,
  })) as T;
}

export type RunState = {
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

export async function triggerLiveJob(mode: 'advance' | 'seed', scenario: string): Promise<number> {
  if (!LIVE_JOB_ID) throw new Error('LIVE_JOB_ID not set');
  const r = await api<{ run_id: number }>('POST', '/api/2.1/jobs/run-now', {
    job_id: Number(LIVE_JOB_ID),
    job_parameters: { mode, scenario },
  });
  return r.run_id;
}

type RunResp = {
  run_id: number;
  start_time?: number;
  end_time?: number;
  state: { life_cycle_state: string; result_state?: string; state_message?: string };
  job_parameters?: Array<{ name: string; value?: string; default?: string }>;
  tasks?: Array<{ task_key: string; state: { life_cycle_state: string; result_state?: string } }>;
};

function toRunState(r: RunResp): RunState {
  const p = (n: string) => {
    const x = r.job_parameters?.find((j) => j.name === n);
    return x?.value ?? x?.default ?? '';
  };
  return {
    runId: r.run_id,
    lifeCycle: r.state.life_cycle_state,
    result: r.state.result_state ?? null,
    message: r.state.state_message ?? null,
    mode: p('mode'),
    scenario: p('scenario'),
    startedAt: r.start_time ?? null,
    endedAt: r.end_time || null,
    tasks: (r.tasks ?? []).map((t) => ({ key: t.task_key, lifeCycle: t.state.life_cycle_state, result: t.state.result_state ?? null })),
  };
}

export async function getRun(runId: number): Promise<RunState> {
  return toRunState(await api<RunResp>('GET', '/api/2.1/jobs/runs/get', undefined, { run_id: String(runId) }));
}

export async function listRuns(limit = 10): Promise<RunState[]> {
  if (!LIVE_JOB_ID) return [];
  const r = await api<{ runs?: RunResp[] }>('GET', '/api/2.1/jobs/runs/list', undefined, {
    job_id: LIVE_JOB_ID, limit: String(limit), expand_tasks: 'true',
  });
  return (r.runs ?? []).map(toRunState);
}

export const isTerminal = (s: RunState) => ['TERMINATED', 'SKIPPED', 'INTERNAL_ERROR'].includes(s.lifeCycle);

/** Single-flight reconcile so the poller and the admin button never overlap. */
let inflight: Promise<SyncResult> | null = null;
export function reconcileNow(db: AppDb, data: DataConfig, opts: { forceIfAnyEmpty?: boolean } = {}): Promise<SyncResult> {
  if (!inflight) {
    inflight = syncFromDelta(db, data, opts).finally(() => { inflight = null; });
  }
  return inflight;
}

export function startLivePoller(db: AppDb, data: DataConfig | undefined): void {
  if (APP_MODE !== 'live' || !data) return;
  const mins = Math.max(1, Number(process.env.LIVE_POLL_MINUTES ?? 5));
  console.log(`[live] reconcile poller every ${mins} min (job ${LIVE_JOB_ID || 'unset'})`);
  setInterval(() => {
    reconcileNow(db, data).then((r) => {
      if (!r.skipped) console.log('[live] reconciled', JSON.stringify(r));
    }).catch((e) => console.warn('[live] reconcile failed:', (e as Error).message));
  }, mins * 60_000).unref();
}
