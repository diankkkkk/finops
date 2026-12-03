/**
 * Client Benchmarking — one focus client vs. a selected benchmark.
 *
 * FCR, cost to serve, and open backlog for the FOCUS CLIENT against a
 * COMPARE-WITH benchmark: the median over any mix of verticals and named
 * clients (multi-select), computed server-side via /api/benchmark. Each
 * metric gets a LAGGING / IN-LINE / AHEAD verdict and a bar where the dot is
 * the focus client and the dashed line is the benchmark. An ASK WHY ask-bar
 * hands the comparison to the chat dock; a Get-comparison-report button drafts
 * the privacy-safe PDF via the agent. Read-only over /api/scorecard.
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router';
import { fetchScorecard, fetchFindings } from '@/lib/findings';
import { dataMutated } from '@/lib/events';
import { useSession } from '@/lib/api';
import { HealthBadge } from '@/shared/badges';
import type { ClientScorecard, Finding, ReportOps } from '@/shared/types';
import { useChart } from '@/lib/useChart';
import { useRules } from '@/lib/useInsights';
import { ComparisonReport } from './ComparisonReport';
import { buildPeerReport } from './peerReport';
import { usePageAssistant } from '@/chat/pageContext';
import { CompareMultiSelect } from './CompareMultiSelect';

type Bench = {
  members: string[];
  fcrPct: number;
  costToServe: number;
  openBacklog: number;
};

type MetricKey = 'fcr' | 'cost' | 'backlog';
type MetricDef = {
  key: MetricKey;
  label: string;
  get: (c: ClientScorecard) => number;
  fmt: (n: number) => string;
  /** true → higher is better (FCR); false → lower is better (cost, backlog). */
  higherBetter: boolean;
};

const METRICS: MetricDef[] = [
  {
    key: 'fcr',
    label: 'First-contact resolution',
    get: (c) => c.fcrPct,
    fmt: (n) => `${n.toFixed(1)}%`,
    higherBetter: true,
  },
  {
    key: 'cost',
    label: 'Cost to serve',
    get: (c) => c.costPerTicketUsd,
    fmt: (n) => `$${n.toFixed(2)}`,
    higherBetter: false,
  },
  {
    key: 'backlog',
    label: 'Open backlog',
    get: (c) => c.openBacklog,
    fmt: (n) => `${Math.round(n)}`,
    higherBetter: false,
  },
];

const median = (xs: number[]): number => {
  if (!xs.length) return 0;
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

type Verdict = 'LAGGING' | 'IN-LINE' | 'AHEAD' | 'NO DATA';
/** In-line band = benchmark_inline_band_pct (gold_detection_rules); no verdict
 *  until both the benchmark and the band have loaded. */
function verdict(focus: number, bench: number | null, higherBetter: boolean, bandPct: number | null): Verdict {
  if (bench == null || bandPct == null || !Number.isFinite(focus)) return 'NO DATA';
  if (focus === bench) return 'IN-LINE';
  if (bench !== 0 && Math.abs((focus - bench) / bench) * 100 < bandPct) return 'IN-LINE';
  const ahead = higherBetter ? focus > bench : focus < bench;
  return ahead ? 'AHEAD' : 'LAGGING';
}

const VERDICT_STYLE: Record<Verdict, string> = {
  LAGGING: 'bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]',
  'IN-LINE': 'bg-muted text-muted-foreground',
  'NO DATA': 'bg-muted text-muted-foreground',
  AHEAD: 'bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]',
};

export function BenchmarkingView() {
  const { me } = useSession();
  const navigate = useNavigate();
  const [rows, setRows] = useState<ClientScorecard[]>([]);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [focusName, setFocusName] = useState<string | null>(null);
  const [selClients, setSelClients] = useState<string[]>([]);
  const [selVerticals, setSelVerticals] = useState<string[]>([]);
  const [bench, setBench] = useState<Bench | null>(null);
  const [reportOpen, setReportOpen] = useState(false);
  const rules = useRules();
  const bandPct = rules?.benchmark_inline_band_pct ?? null;

  const load = useCallback(() => {
    fetchScorecard()
      .then(setRows)
      .catch((e) => setError(String(e?.message ?? e)));
    fetchFindings().then(setFindings).catch(() => {});
  }, []);
  useEffect(() => load(), [load]);
  useEffect(() => dataMutated.subscribe(load), [load]);

  // Default focus = the most at-risk client (highest credits exposed).
  useEffect(() => {
    if (!focusName && rows.length) {
      const atRisk = rows.find((r) => r.healthStatus === 'at_risk') ?? rows[0];
      setFocusName(atRisk.clientName);
    }
  }, [rows, focusName]);

  const focus = useMemo(
    () => rows.find((r) => r.clientName === focusName) ?? null,
    [rows, focusName],
  );

  // Drop the focus client from the compare set if it gets picked as focus.
  useEffect(() => {
    if (focusName) setSelClients((xs) => xs.filter((x) => x !== focusName));
  }, [focusName]);

  // Benchmark is computed server-side: median over the union of the selected
  // clients + every client in the selected verticals (focus excluded).
  useEffect(() => {
    if (!focusName) return;
    const q = new URLSearchParams({
      focus: focusName,
      clients: selClients.join('|'),
      verticals: selVerticals.join('|'),
    });
    let alive = true;
    fetch(`/api/benchmark?${q}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((b: Bench) => alive && setBench(b))
      .catch((e) => alive && setError(String(e?.message ?? e)));
    return () => {
      alive = false;
    };
  }, [focusName, selClients, selVerticals, rows]);

  const benchValue = useCallback(
    (m: MetricDef): number | null => {
      if (!bench || !bench.members?.length) return null;
      return m.key === 'fcr' ? bench.fcrPct : m.key === 'cost' ? bench.costToServe : bench.openBacklog;
    },
    [bench],
  );

  // Operating profile (gold_client_ops_profile) for the report tiles:
  // focus client's own row; benchmark = median over the benchmark members.
  const { rows: opsRows } = useChart<Record<string, unknown>>('ops_profile');
  const focusOps = useMemo<ReportOps | null>(() => {
    const o = opsRows?.find((r) => r.client_name === focusName);
    if (!o) return null;
    const n = (v: unknown) => (v == null ? null : Number(v));
    return {
      queues: n(o.queues_used),
      kbPct: n(o.kb_usage_pct),
      autoResolvePct: n(o.auto_resolve_pct),
      slaPct: n(o.sla_attainment_pct),
      topPath: (o.top_multi_hop_payments_path as string | null) ?? null,
    };
  }, [opsRows, focusName]);
  const benchOps = useMemo<ReportOps | null>(() => {
    const members = new Set(bench?.members ?? []);
    const ms = (opsRows ?? []).filter((r) => members.has(String(r.client_name)));
    if (!ms.length) return null;
    const med = (k: string) => {
      const xs = ms.map((r) => r[k]).filter((v) => v != null).map(Number);
      return xs.length ? Number(median(xs).toFixed(1)) : null;
    };
    return {
      queues: med('queues_used'),
      kbPct: med('kb_usage_pct'),
      autoResolvePct: med('auto_resolve_pct'),
      slaPct: med('sla_attainment_pct'),
    };
  }, [opsRows, bench]);
  const focusFindings = useMemo(
    () =>
      findings.filter(
        (f) => !!focusName && f.clientsAffected.includes(focusName) && f.status !== 'concluded',
      ),
    [findings, focusName],
  );

  const { rows: rootCauseRows } = useChart<Record<string, unknown>>('finding_root_causes');
  // Peer report: auto-matched peer, or the single client picked in Compare with.
  const peerReport = useMemo(
    () =>
      focus
        ? buildPeerReport({
            focus,
            scorecards: rows,
            opsRows: opsRows ?? [],
            findings: focusFindings,
            rootCauseRows: rootCauseRows ?? [],
            selectedPeer: selClients.length === 1 && selVerticals.length === 0 ? selClients[0] : null,
          })
        : null,
    [focus, rows, opsRows, focusFindings, rootCauseRows, selClients, selVerticals],
  );

  const verticals = useMemo(
    () => [...new Set(rows.map((r) => r.practice).filter((p): p is string => !!p))].sort(),
    [rows],
  );

  const isPortfolio = selClients.length === 0 && selVerticals.length === 0;
  const selectionParts = [...selVerticals.map((v) => `${v} vertical`), ...selClients];
  const benchShort = isPortfolio
    ? 'All clients'
    : selectionParts.length <= 2
      ? selectionParts.join(' + ')
      : `${selectionParts.length} selections`;
  const nMembers = bench?.members.length ?? 0;
  const benchLabel = isPortfolio
    ? 'All clients (portfolio median)'
    : `${selectionParts.join(', ')} (median of ${nMembers} client${nMembers === 1 ? '' : 's'})`;

  // Page-aware starters for the docked assistant (registered before any early return).
  usePageAssistant(
    focus
      ? {
          label: `${focus.clientName} vs ${benchShort}`,
          starters: [
            `Compare ${focus.clientName} against ${benchLabel} on FCR, cost to serve, and open backlog. What's the root cause and one step to close the gap?`,
            `Weekly FCR trend for ${focus.clientName} over the last 8 weeks`,
            `Which incident categories drive ${focus.clientName}'s open backlog?`,
          ],
        }
      : null,
  );

  if (!focus) {
    return (
      <div className="h-full flex items-center justify-center text-sm text-muted-foreground">
        {error ?? 'Loading…'}
      </div>
    );
  }


  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-6 sm:py-10 space-y-5">
        <div>
          <div className="flex items-center justify-between gap-3 flex-wrap mb-2">
            <h1 className="display text-4xl font-semibold tracking-tight text-foreground">
              Client Benchmarking
            </h1>
          </div>
          <p className="text-muted-foreground max-w-2xl">
            FCR, cost to serve, and open backlog versus the selected benchmark.
            Dashed line is the comparison; the dot is this client.
          </p>
        </div>

        {/* Selectors */}
        <div className="rounded-xl border border-border bg-card p-4 flex items-center gap-4 flex-wrap">
          <label className="flex items-center gap-2">
            <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
              Focus Client
            </span>
            <select
              value={focusName ?? ''}
              onChange={(e) => setFocusName(e.target.value)}
              className="rounded-lg border border-border bg-background px-3 py-1.5 text-sm font-medium outline-none"
            >
              {rows.map((r) => (
                <option key={r.clientName} value={r.clientName}>
                  {r.clientName}
                </option>
              ))}
            </select>
          </label>
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
              Compare With
            </span>
            <CompareMultiSelect
              verticals={verticals}
              clients={rows.filter((r) => r.clientName !== focusName).map((r) => ({ name: r.clientName, practice: r.practice }))}
              selectedVerticals={selVerticals}
              selectedClients={selClients}
              onChange={(v, c) => {
                setSelVerticals(v);
                setSelClients(c);
              }}
              summary={benchShort}
            />
            {!isPortfolio && (
              <span className="text-[11px] text-muted-foreground">
                median of {nMembers} client{nMembers === 1 ? '' : 's'}
              </span>
            )}
          </div>
          <HealthBadge status={focus.healthStatus} />
          <button
            onClick={() => navigate(`/clients/${encodeURIComponent(focus.clientName)}`)}
            className="ml-auto px-3 py-1.5 rounded-lg border border-border text-xs font-medium text-foreground hover:border-foreground/40 transition-colors"
          >
            View {focus.clientName} profile
          </button>
        </div>

        {/* KPI tiles */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
          {METRICS.map((m) => {
            const fv = m.get(focus);
            const bv = benchValue(m);
            const v = verdict(fv, bv, m.higherBetter, bandPct);
            return (
              <div key={m.key} className="rounded-xl border border-border bg-card p-4 sm:p-5">
                <div className="text-xs text-muted-foreground">{m.label}</div>
                <div className="mt-1 display text-3xl font-semibold tracking-tight text-foreground">
                  {m.fmt(fv)}
                </div>
                <div className="mt-2 flex items-center gap-2">
                  <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider ${VERDICT_STYLE[v]}`}>
                    {v}
                  </span>
                  <span className="text-xs text-muted-foreground">vs {bv != null ? m.fmt(bv) : '—'}</span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Versus bars */}
        <div className="rounded-xl border border-border bg-card p-4 sm:p-5">
          <div className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)] mb-1">
            Versus {isPortfolio ? 'all-client median' : `${benchShort} median`}
          </div>
          <div className="text-sm font-semibold text-foreground">
            Lagging · in-line · ahead
          </div>
          <div className="text-xs text-muted-foreground mb-4">
            Dashed line = benchmark. Dot = {focus.clientName}.
          </div>
          <div className="space-y-5">
            {METRICS.map((m) => {
              const fv = m.get(focus);
              const bv = benchValue(m);
              const v = verdict(fv, bv, m.higherBetter, bandPct);
              const scale = Math.max(fv, bv ?? 0) * 1.25 || 1;
              return (
                <div key={m.key}>
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-sm font-medium text-foreground">
                      {m.label}
                    </span>
                    <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider ${VERDICT_STYLE[v]}`}>
                      {v}
                    </span>
                  </div>
                  <Bar
                    focusPct={(fv / scale) * 100}
                    benchPct={bv != null ? (bv / scale) * 100 : null}
                    tone={bv == null || fv === bv ? 'even' : (m.higherBetter ? fv > bv : fv < bv) ? 'better' : 'worse'}
                  />
                  <div className="text-xs text-muted-foreground mt-1">
                    {m.fmt(fv)} · dashed line {bv != null ? m.fmt(bv) : 'no benchmark data'}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Ask why — answered inline by Genie */}

        {/* Comparison report */}
        <div className="rounded-xl border border-border bg-card p-4 sm:p-5">
          <div className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)] mb-1">
            Step 1 · Prepare pack
          </div>
          <div className="text-base font-semibold text-foreground mb-1">
            Learn-from-a-peer report for the Client Manager
          </div>
          <p className="text-sm text-muted-foreground mb-3">
            Compares {focus.clientName} with{' '}
            {peerReport?.peer ? <span className="font-medium text-foreground">{peerReport.peer.client}</span> : 'its practice'}
            {peerReport?.peer && selClients.length !== 1 ? ' (best comparable client — pick one client in Compare with to override)' : ''}
            : what they do differently, why the gap exists, and what to change. Nothing is emailed until you review it.
          </p>
          {!reportOpen && (
            <button
              disabled={benchValue(METRICS[0]) == null}
              onClick={() => setReportOpen(true)}
              className="px-4 py-2 rounded-lg bg-[var(--severity-danger)] text-white text-sm font-semibold hover:opacity-90 transition-opacity"
            >
              Get comparison report
            </button>
          )}
          {reportOpen && benchValue(METRICS[0]) != null && peerReport && (
            <ComparisonReport
              focus={focus}
              benchName={benchShort}
              focusKpis={{
                fcr: METRICS[0].get(focus),
                cost: METRICS[1].get(focus),
                backlog: METRICS[2].get(focus),
              }}
              benchKpis={{
                fcr: benchValue(METRICS[0]) as number,
                cost: benchValue(METRICS[1]) as number,
                backlog: benchValue(METRICS[2]) as number,
              }}
              allKpis={{
                fcr: median(rows.map(METRICS[0].get)),
                cost: median(rows.map(METRICS[1].get)),
                backlog: median(rows.map(METRICS[2].get)),
              }}
              findings={focusFindings}
              focusOps={focusOps}
              benchOps={benchOps}
              userEmail={me?.userName ?? 'you@databricks.com'}
              report={peerReport}
            />
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * One comparison bar: a filled track to the focus client's dot, plus a dashed
 * vertical marker at the benchmark position.
 */
function Bar({
  focusPct,
  benchPct,
  tone,
}: {
  focusPct: number;
  benchPct: number | null;
  /** better → green, worse → red, even → grey (direction-aware per metric). */
  tone: 'better' | 'worse' | 'even';
}) {
  const fill =
    tone === 'better'
      ? 'var(--success, #22C55E)'
      : tone === 'worse'
        ? 'var(--severity-danger)'
        : 'var(--muted-foreground)';
  const clamp = (n: number) => Math.max(2, Math.min(98, n));
  return (
    <div className="relative h-3 rounded-full bg-muted overflow-visible">
      <div
        className="absolute left-0 top-0 h-full rounded-full"
        style={{ width: `${clamp(focusPct)}%`, background: fill, opacity: tone === 'better' ? 0.85 : 0.5 }}
      />
      {/* benchmark dashed marker */}
      {benchPct != null && (
        <div
          className="absolute top-[-3px] h-[18px] border-l-2 border-dashed border-foreground/50"
          style={{ left: `${clamp(benchPct)}%` }}
        />
      )}
      {/* focus-client dot */}
      <div
        className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 size-4 rounded-full border-2 border-white shadow"
        style={{ left: `${clamp(focusPct)}%`, background: fill }}
      />
    </div>
  );
}
