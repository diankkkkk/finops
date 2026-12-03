/**
 * Live-mode operator panel (only rendered when /api/mode says 'live'):
 *   - Advance one day (runs the live scan job: advance_day → pipeline → freeze)
 *     with a scenario knob, live task progress, then the app reconciles
 *   - Re-check gold now (manual reconcile)
 *   - Reset live to day 0 (job in seed mode → wipe app state → re-sync)
 *   - Scan history: per-scan new / changed / not-seen counts + recent runs
 * See specifications/13-state-and-modes.md (Live mode).
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { Spinner } from '@databricks/appkit-ui/react';
import { AlertTriangle, CalendarClock, CheckCircle2, FastForward, History, RefreshCw, RotateCcw } from 'lucide-react';
import { dataMutated } from '@/lib/events';
import { conversationStore } from '@/lib/conversations';
import {
  advanceDay, fetchMode, fetchRun, fetchScanHistory, fmtScan, rescanSync, resetLive,
  type AppModeInfo, type LiveRun, type ScanHistory,
} from '@/lib/live';

const EVENT_STYLE: Record<string, string> = {
  new: 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/30',
  changed: 'bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/30',
  absent: 'bg-muted text-muted-foreground border-border',
  unchanged: 'bg-background text-muted-foreground border-border',
};
const EVENT_LABEL: Record<string, string> = { new: 'new', changed: 'changed', absent: 'not seen', unchanged: 'unchanged' };

export function LivePanel({ mode }: { mode: AppModeInfo }) {
  const [scenario, setScenario] = useState('keep');
  const [run, setRun] = useState<LiveRun | null>(null);
  const [busy, setBusy] = useState<'advance' | 'reset' | 'rescan' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);
  const [history, setHistory] = useState<ScanHistory | null>(null);
  const timer = useRef<number | null>(null);

  const loadHistory = useCallback(() => {
    fetchScanHistory().then(setHistory).catch(() => undefined);
  }, []);
  useEffect(() => { loadHistory(); return () => { if (timer.current) window.clearTimeout(timer.current); }; }, [loadHistory]);

  const poll = useCallback((runId: number, kind: 'advance' | 'reset') => {
    const tick = async () => {
      try {
        const { run: r, sync } = await fetchRun(runId);
        setRun(r);
        const done = ['TERMINATED', 'SKIPPED', 'INTERNAL_ERROR'].includes(r.lifeCycle);
        if (!done || (r.result === 'SUCCESS' && (!sync || sync === 'pending'))) {
          timer.current = window.setTimeout(() => void tick(), 5000);
          return;
        }
        setBusy(null);
        if (r.result !== 'SUCCESS') { setError(`Job run ${r.result ?? r.lifeCycle}: ${r.message ?? ''}`); return; }
        if (kind === 'reset') {
          conversationStore.clear();
          try { window.localStorage.removeItem('app:dock:active-conversation-id'); } catch { /* no-op */ }
        }
        const s = sync as { new?: number; reopened?: number; absent?: number; refreshed?: number } | null;
        setNote(kind === 'reset'
          ? 'Live reset to day 0 — app state cleared and re-synced.'
          : `Scan applied: ${s?.new ?? 0} new, ${s?.refreshed ?? 0} refreshed, ${s?.reopened ?? 0} re-opened, ${s?.absent ?? 0} not seen.`);
        await fetchMode();
        dataMutated.emit();
        loadHistory();
      } catch (e) {
        setBusy(null);
        setError((e as Error).message);
      }
    };
    void tick();
  }, [loadHistory]);

  async function start(kind: 'advance' | 'reset') {
    setError(null); setNote(null); setRun(null); setBusy(kind); setConfirmReset(false);
    try {
      const { runId } = kind === 'advance' ? await advanceDay(scenario) : await resetLive();
      poll(runId, kind);
    } catch (e) {
      setBusy(null);
      setError((e as Error).message);
    }
  }

  async function rescan() {
    setError(null); setNote(null); setBusy('rescan');
    try {
      const r = await rescanSync();
      const s = r.result as { skipped?: boolean } | null;
      setNote(s?.skipped ? 'Gold unchanged since the last reconcile.' : 'Reconciled with the latest gold scan.');
      await fetchMode(); dataMutated.emit(); loadHistory();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="rounded-xl border border-emerald-500/40 bg-card p-5 space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold flex items-center gap-2">
            <CalendarClock className="size-4" /> Live portfolio scan
          </h2>
          <p className="text-sm text-muted-foreground mt-1">
            Scan of <b className="text-foreground">{fmtScan(mode.scanTs)}</b>. Each day appends new incidents,
            closes resolved ones and re-runs the pipeline; the app reconciles findings and keeps every decision.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void rescan()}
          disabled={!!busy}
          className="shrink-0 inline-flex items-center gap-1.5 rounded-full border border-border px-3 py-1.5 text-xs font-medium hover:border-foreground/40 disabled:opacity-50"
        >
          <RefreshCw className={`size-3.5 ${busy === 'rescan' ? 'animate-spin' : ''}`} /> Re-check gold
        </button>
      </div>

      {!mode.jobConfigured && (
        <div className="rounded-md border border-amber-500/40 bg-amber-500/5 px-3 py-2 text-sm">LIVE_JOB_ID is not configured on this app.</div>
      )}

      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs text-muted-foreground space-y-1">
          <span className="block font-medium">Scenario for the next days</span>
          <select
            value={scenario}
            onChange={(e) => setScenario(e.target.value)}
            disabled={!!busy}
            className="block rounded-md border border-border bg-background px-2 py-1.5 text-sm text-foreground min-w-72"
          >
            {mode.scenarios.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
          </select>
        </label>
        <button
          type="button"
          onClick={() => void start('advance')}
          disabled={!!busy || !mode.jobConfigured}
          className="inline-flex items-center gap-1.5 rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium disabled:opacity-50"
        >
          {busy === 'advance' ? <Spinner className="size-3.5" /> : <FastForward className="size-4" />} Advance one day
        </button>
        <button
          type="button"
          onClick={() => setConfirmReset(true)}
          disabled={!!busy || !mode.jobConfigured}
          className="inline-flex items-center gap-1.5 rounded-full border border-border px-3 py-2 text-xs font-medium hover:border-foreground/40 disabled:opacity-50"
        >
          <RotateCcw className="size-3.5" /> Reset live to day 0
        </button>
      </div>

      {confirmReset && (
        <div className="rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2.5 text-sm flex items-center justify-between gap-3">
          <span>Restore the day-0 seed data and clear all live decisions, tasks, escalations and chats?</span>
          <span className="flex gap-2">
            <button type="button" className="rounded-full border border-border px-3 py-1 text-xs" onClick={() => setConfirmReset(false)}>Cancel</button>
            <button type="button" className="rounded-full bg-destructive text-white px-3 py-1 text-xs" onClick={() => void start('reset')}>Reset live</button>
          </span>
        </div>
      )}

      {run && (
        <div className="rounded-lg border border-border bg-muted/30 px-3 py-2.5 text-xs space-y-1.5">
          <div className="font-medium">Run {run.runId} · {run.mode || 'advance'} · {run.result ?? run.lifeCycle.toLowerCase()}</div>
          <div className="flex flex-wrap gap-2">
            {run.tasks.map((t) => (
              <span key={t.key} className="inline-flex items-center gap-1 rounded-full border border-border bg-background px-2 py-0.5">
                {t.result === 'SUCCESS' ? <CheckCircle2 className="size-3 text-emerald-600" />
                  : t.result ? <AlertTriangle className="size-3 text-destructive" />
                  : ['PENDING', 'BLOCKED', 'QUEUED'].includes(t.lifeCycle) ? <span className="size-2 rounded-full bg-muted-foreground/40" />
                  : <Spinner className="size-3" />}
                {t.key}
              </span>
            ))}
            {busy && run.result === 'SUCCESS' && <span className="text-muted-foreground">reconciling…</span>}
          </div>
        </div>
      )}
      {note && <div className="rounded-md border border-emerald-500/40 bg-emerald-500/5 px-3 py-2 text-sm">{note}</div>}
      {error && <div className="rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm text-destructive">{error}</div>}

      <div className="space-y-2">
        <h3 className="text-sm font-semibold flex items-center gap-1.5"><History className="size-3.5" /> Scan history</h3>
        {!history?.scans.length && <div className="text-xs text-muted-foreground">No scans reconciled yet.</div>}
        <ul className="divide-y divide-border rounded-lg border border-border">
          {history?.scans.slice(0, 14).map((s) => (
            <li key={s.scanTs} className="px-3 py-2 text-xs flex flex-wrap items-center gap-2">
              <span className="font-medium w-36">{fmtScan(s.scanTs)}</span>
              {['new', 'changed', 'absent', 'unchanged'].filter((e) => s.counts[e]).map((e) => (
                <span key={e} className={`rounded-full border px-2 py-0.5 ${EVENT_STYLE[e]}`}>{s.counts[e]} {EVENT_LABEL[e]}</span>
              ))}
              <span className="text-muted-foreground truncate">
                {s.items.filter((i) => i.event !== 'unchanged').map((i) => `${i.findingId}${i.reason ? ` (${i.reason})` : ''}`).join(' · ')}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
