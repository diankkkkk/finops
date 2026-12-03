import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  useAnalyticsQuery,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Badge,
  Button,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  cn,
} from '@databricks/appkit-ui/react';
import {
  AlertTriangle,
  Activity,
  ShieldAlert,
  Search,
  FileSignature,
  CheckCircle2,
  Loader2,
  Download,
  Send,
  ScrollText,
  Landmark,
  ChevronUp,
  ChevronDown,
  Sparkles,
  ShieldCheck,
  Radar,
  Plus,
  Reply,
  ReplyAll,
  Forward,
} from 'lucide-react';
import type { QueryRegistry } from '@databricks/appkit-ui/react';
import { ArchitectureBar } from '../../components/ArchitectureBar';
import { TimeSeries, toMs, BA_EVENTS } from '../../charts';
import { exportCompliancePdf } from '../../lib/compliancePdf';
import { SCREENS } from '../../data/screens';

type StratRow = QueryRegistry['strategy_cards']['result'][number];

import {
  getEscalation,
  approveEscalation,
  type EscalationState,
  type Approval,
} from '../../lib/escalations';

const SCREEN = SCREENS.find((s) => s.id === 'sentinel')!;
// BOOLEAN columns arrive from the analytics stream as the strings "true"/"false",
// and "false" is truthy in JS — so coerce explicitly everywhere it matters.
const holdsBoeing = (s: StratRow) => String(s.holds_boeing) === 'true';
const num = (v: unknown) => Number(v ?? 0);
const f1 = (v: unknown) => num(v).toFixed(1);
const f2 = (v: unknown) => num(v).toFixed(2);
const musd = (v: unknown) => `$${num(v).toFixed(1)}M`;

function asList(v: unknown): string[] {
  if (Array.isArray(v)) return v.map(String);
  if (typeof v === 'string') {
    const s = v.trim().replace(/^\[|\]$/g, '');
    return s.split(',').map((t) => t.trim().replace(/^"|"$/g, '')).filter(Boolean);
  }
  return [];
}

// Email helpers for the escalation memo reading-pane.
const FROM_EMAIL = 'sentinel-agent@fi-desk.internal';
function initials(name: string): string {
  return name
    .replace(/[—–-].*$/, '') // drop the " — role" suffix
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? '')
    .join('');
}
// Turn the structured memo body into conversational email paragraphs: drop the
// Subject (shown in the header) and Lineage (shown on the attachment) lines, strip the
// **bold labels**, and soften the recommended-action line into a sentence.
function memoParagraphs(body: string): string[] {
  return body
    .split('\n')
    .map((l) => l.replace(/\*\*/g, '').trim())
    .filter(Boolean)
    .filter((l) => !/^subject:/i.test(l) && !/^lineage:/i.test(l))
    .map((l) =>
      l
        .replace(/^what happened:\s*/i, '')
        .replace(/^breach:\s*/i, '')
        .replace(/^root cause:\s*/i, '')
        .replace(/^recommended action:\s*/i, 'Recommended next step — '),
    );
}

export function StrategySentinelPage() {
  const Icon = SCREEN.icon;
  const [auditTick, setAuditTick] = useState(0);
  const { data, loading } = useAnalyticsQuery('strategy_cards');
  const strategies: StratRow[] = data ?? [];
  const [selectedId, setSelectedId] = useState<string | null>(null);
  // Default to the first strategy (query is RED-first), so the headline breach is open.
  const selected = strategies.find((s) => s.strategy_id === selectedId) ?? strategies[0] ?? null;

  return (
    <div className="mx-auto max-w-[1500px] px-8 py-8">
      {/* Header */}
      <div className="flex items-center gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-lg bg-muted text-foreground">
          <Icon className="h-5 w-5" />
        </div>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">{SCREEN.title}</h1>
          <p className="text-sm italic text-muted-foreground">{SCREEN.subtitle}</p>
        </div>
      </div>
      <div className="mt-5">
        <ArchitectureBar chips={SCREEN.arch} />
      </div>

      <FleetSummary strategies={strategies} />

      <StrategyGrid
        strategies={strategies}
        loading={loading}
        selectedId={selected?.strategy_id ?? null}
        onSelect={setSelectedId}
      />

      {selected && (
        <StrategyDetail
          key={selected.strategy_id}
          strategy={selected}
          onApproved={() => setAuditTick((t) => t + 1)}
          auditTick={auditTick}
        />
      )}
    </div>
  );
}

// "Live" indicator — a green dot that breathes (ping halo + steady core) so the
// Drift Monitor visibly reads as actively running, not a static screenshot.
function LiveDot({ className }: { className?: string }) {
  return (
    <span className={cn('relative flex h-2.5 w-2.5', className)}>
      <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-500 opacity-75" />
      <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-500" />
    </span>
  );
}

// Recent Drift Monitor runs — the agent re-evaluates each sleeve every pre-open
// session. A short, timestamped history (most recent first) reads as a live cadence,
// not a one-off check. Static + deterministic relative to the demo as-of (2026-06-03).
const DRIFT_RUN_TS = [
  '2026-06-03 06:02:14',
  '2026-06-02 06:01:58',
  '2026-06-01 06:02:09',
  '2026-05-29 06:02:03',
  '2026-05-28 06:01:47',
];

// ── Fleet summary — what the surveillance system sees at a glance ────────────────
function FleetSummary({ strategies }: { strategies: StratRow[] }) {
  if (!strategies.length) return null;
  const red = strategies.filter((s) => s.rag_status === 'RED').length;
  const amber = strategies.filter((s) => s.rag_status === 'AMBER').length;
  const green = strategies.length - red - amber;
  const aumB = strategies.reduce((a, s) => a + num(s.aum_musd), 0) / 1000;

  return (
    <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-2 rounded-lg border border-border bg-muted/30 px-4 py-3 text-sm">
      <span className="flex items-center gap-2 font-medium text-foreground">
        <Radar className="h-4 w-4 text-primary" /> Portfolio surveillance
      </span>
      <span className="text-muted-foreground">
        {strategies.length} strategies · ${aumB.toFixed(1)}B AUM monitored
      </span>
      {red > 0 && (
        <span className="flex items-center gap-1.5 font-medium text-rose-600 dark:text-rose-400">
          <span className="h-2 w-2 rounded-full bg-rose-500" /> {red} breach{red === 1 ? '' : 'es'}
        </span>
      )}
      {amber > 0 && (
        <span className="flex items-center gap-1.5 font-medium text-amber-600 dark:text-amber-400">
          <span className="h-2 w-2 rounded-full bg-amber-500" /> {amber} watch
        </span>
      )}
      <span className="flex items-center gap-1.5 text-muted-foreground">
        <span className="h-2 w-2 rounded-full bg-emerald-500" /> {green} within policy
      </span>
      <span className="ml-auto flex items-center gap-2 text-xs text-muted-foreground">
        <LiveDot /> Continuously checked by the Drift Monitor agent · as of 2026-06-03
      </span>
    </div>
  );
}

// ── Strategy grid — every strategy is clickable ─────────────────────────────────
function StrategyGrid({
  strategies,
  loading,
  selectedId,
  onSelect,
}: {
  strategies: StratRow[];
  loading: boolean;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  return (
    <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {loading && Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-40 w-full rounded-xl" />)}
      {strategies.map((s) => {
        const red = s.rag_status === 'RED';
        const amber = s.rag_status === 'AMBER';
        const isSelected = selectedId === s.strategy_id;
        const boeing = holdsBoeing(s);
        const isDuration = !boeing && red;
        const breachLabel = boeing ? 'IG-only mandate breach' : 'Duration-band breach';
        return (
          <Card
            key={s.strategy_id}
            onClick={() => onSelect(s.strategy_id)}
            className={cn(
              'relative cursor-pointer overflow-hidden transition-all hover:border-primary/50',
              red && 'border-rose-300 dark:border-rose-800',
              amber && 'border-amber-300 dark:border-amber-800',
              isSelected && 'ring-2 ring-primary',
            )}
          >
            <span
              className={cn(
                'absolute right-3 top-3 h-2.5 w-2.5 rounded-full',
                red ? 'animate-pulse bg-rose-500' : amber ? 'bg-amber-500' : 'bg-emerald-500',
              )}
            />
            <CardContent className="p-4">
              <p className="text-sm font-semibold text-foreground">{s.strategy_name}</p>
              <p className="text-xs text-muted-foreground">{s.strategy_type}</p>
              <dl className="mt-3 space-y-1 text-xs">
                <Row label="AUM" value={musd(s.aum_musd)} />
                <Row label="Dur vs bench" value={`${num(s.duration_vs_bench_yrs) > 0 ? '+' : ''}${f2(s.duration_vs_bench_yrs)}y`} danger={isDuration} />
                <Row label="Tracking error" value={`${f1(s.tracking_error_bps)}bps`} danger={red && boeing && num(s.tracking_error_bps) > 60} />
                <Row label="ESG drift" value={f2(s.esg_drift)} />
              </dl>
              <p
                className={cn(
                  'mt-2 flex items-center gap-1 text-xs font-medium',
                  red ? 'text-rose-600 dark:text-rose-400' : amber ? 'text-amber-600 dark:text-amber-400' : 'text-emerald-600 dark:text-emerald-400',
                )}
              >
                {red || amber ? <AlertTriangle className="h-3.5 w-3.5" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                {red ? breachLabel : amber ? 'Watch' : 'Within policy'}
              </p>
            </CardContent>
          </Card>
        );
      })}
      {!loading && <AddStrategyCard />}
    </div>
  );
}

// "Add strategy" cell — fills the grid to a symmetric 2×3 and reinforces that the
// surveillance set is something the desk composes, not a fixed product.
function AddStrategyCard() {
  return (
    <button
      type="button"
      className="flex min-h-[160px] flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-border bg-muted/20 text-muted-foreground transition-colors hover:border-primary/50 hover:text-foreground"
    >
      <span className="flex h-9 w-9 items-center justify-center rounded-full border border-dashed border-current">
        <Plus className="h-4 w-4" />
      </span>
      <span className="text-sm font-medium">Add strategy</span>
      <span className="px-6 text-center text-xs text-muted-foreground">Bring another sleeve under surveillance</span>
    </button>
  );
}

// ── Detail router — healthy monitoring view or the right breach workspace ────────
function StrategyDetail({
  strategy,
  onApproved,
  auditTick,
}: {
  strategy: StratRow;
  onApproved: () => void;
  auditTick: number;
}) {
  if (strategy.rag_status !== 'RED') return <HealthyDetail strategy={strategy} />;
  return holdsBoeing(strategy) ? (
    <BoeingWorkspace strategy={strategy} onApproved={onApproved} auditTick={auditTick} />
  ) : (
    <DurationWorkspace strategy={strategy} onApproved={onApproved} auditTick={auditTick} />
  );
}

// ── Healthy strategy — "all clear" monitoring view ──────────────────────────────
function HealthyDetail({ strategy }: { strategy: StratRow }) {
  const metrics = [
    { label: 'AUM', value: musd(strategy.aum_musd) },
    { label: 'Duration vs benchmark', value: `${num(strategy.duration_vs_bench_yrs) > 0 ? '+' : ''}${f2(strategy.duration_vs_bench_yrs)}y` },
    { label: 'Tracking error', value: `${f1(strategy.tracking_error_bps)}bps` },
    { label: 'ESG drift', value: f2(strategy.esg_drift) },
  ];
  const guidelines = ['Duration band', 'Tracking-error ceiling', 'Credit-rating mandate', 'ESG drift limit'];
  return (
    <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
      <Card className="border-emerald-200 dark:border-emerald-900 lg:col-span-2">
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <ShieldCheck className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
            {strategy.strategy_name} — within policy
          </CardTitle>
          <p className="text-xs text-muted-foreground">{strategy.strategy_type} · no active breach</p>
        </CardHeader>
        <CardContent className="space-y-4">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2 sm:grid-cols-4">
            {metrics.map((m) => (
              <div key={m.label}>
                <dt className="text-xs text-muted-foreground">{m.label}</dt>
                <dd className="text-sm font-semibold tabular-nums text-foreground">{m.value}</dd>
              </div>
            ))}
          </dl>
          <div className="rounded-lg border border-border p-3">
            <p className="mb-2 text-xs font-medium uppercase tracking-wider text-muted-foreground">IPS guideline checks</p>
            <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
              {guidelines.map((g) => (
                <span key={g} className="flex items-center gap-2 text-sm text-foreground">
                  <CheckCircle2 className="h-4 w-4 text-emerald-500" /> {g}
                </span>
              ))}
            </div>
          </div>
          <p className="rounded-md bg-muted/50 p-2 text-xs text-muted-foreground">
            All IPS guidelines within policy as of 2026-06-03. No agent escalation required — the supervisor only
            orchestrates the diagnosis-and-escalation cascade when a guideline is breached.
          </p>
        </CardContent>
      </Card>

      <Card className="lg:sticky lg:top-20">
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <Activity className="h-4 w-4 text-primary" /> Drift Monitor
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <div className="flex items-center gap-2">
            <LiveDot />
            <span className="text-foreground">Watching — no drift detected</span>
          </div>
          <p className="text-xs text-muted-foreground">
            The Drift Monitor agent evaluates this sleeve against its IPS rule set each session and only wakes the
            supervisor cascade on a breach.
          </p>
          <div>
            <p className="mb-1.5 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
              Recent checks · strategy_metrics_daily
            </p>
            <ul className="space-y-1">
              {DRIFT_RUN_TS.map((ts, i) => (
                <li key={ts} className="flex items-center gap-2 font-mono text-[11px] text-muted-foreground">
                  <CheckCircle2 className="h-3 w-3 shrink-0 text-emerald-500" />
                  <span className="text-foreground/80">{ts}</span>
                  <span>· clear{i === 0 ? ' · latest' : ''}</span>
                </li>
              ))}
            </ul>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

// ── Breach banners — the one-line "what's going on" header per breach type ───────
function CreditBreachBanner({ strategy }: { strategy: StratRow }) {
  const { data } = useAnalyticsQuery('breach_detail');
  const ig = (data ?? []).find((r) => r.constraint_type === 'IG_ONLY');
  return (
    <BreachBannerShell name={strategy.strategy_name} label="IG-only mandate breach">
      {ig
        ? `Boeing (BA) fallen-angel downgrade BBB-→BB+. ${f2(ig.magnitude)}% of AUM ($${f1(ig.driver_mv_musd)}M across ${num(ig.driver_positions)} lots) is now sub-investment-grade, breaching the client's IG-only mandate.`
        : 'A client IG-only mandate guideline is breached.'}
    </BreachBannerShell>
  );
}

function DurationBreachBanner({ strategy }: { strategy: StratRow }) {
  const { data } = useAnalyticsQuery('duration_breach_detail');
  const d = data?.[0];
  return (
    <BreachBannerShell name={strategy.strategy_name} label="Duration-band breach">
      {d
        ? `Effective duration ${f2(d.gap_years)}y outside the ±${f2(d.threshold_years)}y IPS band (running ${d.direction}). ${d.primary_cause}`
        : 'A duration-band IPS guideline is breached.'}
    </BreachBannerShell>
  );
}

function BreachBannerShell({ name, label, children }: { name: string; label: string; children: React.ReactNode }) {
  return (
    <Card className="border-rose-300 bg-rose-50 dark:border-rose-900 dark:bg-rose-950/30">
      <CardContent className="flex items-start gap-3 p-5">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600 dark:text-rose-400" />
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-semibold text-rose-800 dark:text-rose-200">{name} — {label}</p>
            <Badge className="bg-rose-100 text-rose-700 ring-1 ring-inset ring-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:ring-rose-900">RED</Badge>
          </div>
          <p className="mt-1 text-sm leading-relaxed text-rose-900/90 dark:text-rose-100/90">{children}</p>
          <p className="mt-1.5 text-xs text-rose-700/80 dark:text-rose-300/80">
            Detected by the Drift Monitor agent — the supervisor has orchestrated the cascade below.
          </p>
        </div>
      </CardContent>
    </Card>
  );
}

// ── Boeing IG-only credit breach workspace ──────────────────────────────────────
function BoeingWorkspace({
  strategy,
  onApproved,
  auditTick,
}: {
  strategy: StratRow;
  onApproved: () => void;
  auditTick: number;
}) {
  // Cascade run state is lifted here so the audit trail emerges in lock-step with it.
  const [step, setStep] = useState(0); // 0 = not started; 1..4 nodes revealed
  const [running, setRunning] = useState(false);
  function runCascade() {
    setRunning(true);
    setStep(0);
    [1, 2, 3, 4].forEach((s) =>
      setTimeout(() => {
        setStep(s);
        if (s === 4) setRunning(false);
      }, s * 900),
    );
  }

  return (
    <div className="mt-6 space-y-6">
      <CreditBreachBanner strategy={strategy} />
      <BoeingSpreadChart />
      <BreachDrilldown />
      {/* Cascade + audit trail side-by-side, equal height; audit fills as the cascade runs. */}
      <div className="grid grid-cols-1 items-stretch gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <AgentCascade step={step} running={running} onRun={runCascade} />
        </div>
        <div className="lg:col-span-1">
          <AuditTrail step={step} refreshKey={auditTick} />
        </div>
      </div>
      <EscalationMemo onApproved={onApproved} cascadeComplete={step >= 4} />
    </div>
  );
}

// Primary breach chart: BA credit spread blowing out through the door-plug, CreditWatch,
// and the IG→HY downgrade. Mirrors the duration drift chart on the other sleeve.
function BoeingSpreadChart() {
  const series = useAnalyticsQuery('boeing_spread_series');
  const data = useMemo(
    () => (series.data ?? []).map((r) => ({ t: toMs(String(r.date_key)), oas: num(r.oas_bps) })),
    [series.data],
  );
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          <Activity className="h-4 w-4 text-primary" /> Boeing credit spread (OAS) — the breach in the market
        </CardTitle>
        <p className="text-xs text-muted-foreground">
          Option-adjusted spread widening into the fallen-angel downgrade that breaches the IG-only mandate.
        </p>
      </CardHeader>
      <CardContent>
        {series.loading ? (
          <Skeleton className="h-[260px] w-full rounded-lg" />
        ) : (
          <TimeSeries
            data={data}
            series={[{ key: 'oas', label: 'Boeing OAS (bps)' }]}
            markers={BA_EVENTS}
            yFmt={(v) => `${Math.round(v)}`}
            height={260}
          />
        )}
      </CardContent>
    </Card>
  );
}

function Row({ label, value, danger }: { label: string; value: string; danger?: boolean }) {
  return (
    <div className="flex justify-between">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className={cn('tabular-nums', danger ? 'font-semibold text-rose-600 dark:text-rose-400' : 'text-foreground')}>{value}</dd>
    </div>
  );
}

// ── Agent cascade ───────────────────────────────────────────────────────────────
const CASCADE_AGENTS = [
  { key: 'detect', name: 'Drift Monitor', icon: Activity },
  { key: 'constraint', name: 'Constraint Checker', icon: ShieldAlert },
  { key: 'rootcause', name: 'Root Cause Analyser', icon: Search },
  { key: 'escalation', name: 'Escalation Drafter', icon: FileSignature },
] as const;

function AgentCascade({ step, running, onRun }: { step: number; running: boolean; onRun: () => void }) {
  const breach = useAnalyticsQuery('breach_detail');
  const ips = useAnalyticsQuery('ips_constraints');
  const exposure = useAnalyticsQuery('boeing_exposure');
  const memo = useAnalyticsQuery('escalation_memo');

  const ready = !breach.loading && !ips.loading && !exposure.loading && !memo.loading;

  const outputs = useMemo(() => {
    const ig = (breach.data ?? []).find((r) => r.constraint_type === 'IG_ONLY');
    const breaches = (ips.data ?? []).filter((c) => c.breached);
    const lots = exposure.data ?? [];
    const m = memo.data?.[0];
    return {
      detect: ig
        ? `Boeing (BA) fallen-angel downgrade BBB-→BB+. ${f2(ig.magnitude)}% of AUM ($${f1(ig.driver_mv_musd)}M, ${num(ig.driver_positions)} lots) now sub-investment-grade. Breach confirmed.`
        : 'No breach detected.',
      constraint:
        breaches.length > 0
          ? `${breaches.length} IPS guideline(s) breached: ${breaches
              .map((c) => `${c.constraint_type} (${f1(c.actual_value)}${c.unit === 'bps' ? 'bps' : c.unit === 'years' ? 'y' : '%'} vs ${f1(c.threshold_value)})`)
              .join('; ')}.`
          : 'All IPS guidelines within policy.',
      rootcause: ig
        ? `Primary driver: ${ig.rationale} Exposure: ${lots.length} lots (${lots.map((l) => l.bond_id).join(', ')}).`
        : '',
      escalation: m
        ? `Draft memo generated. Recipients: ${asList(m.recipients).join(', ')}. Recommended action: ${m.recommended_action}`
        : '',
    };
  }, [breach.data, ips.data, exposure.data, memo.data]);

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
        <div>
          <CardTitle className="text-base">Agent Cascade</CardTitle>
          <p className="text-xs text-muted-foreground">Supervisor orchestrates four agents on breach</p>
        </div>
        <Button size="sm" onClick={onRun} disabled={!ready || running}>
          {running ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : <Activity className="mr-1.5 h-4 w-4" />}
          {step === 0 ? 'Run cascade' : running ? 'Running…' : 'Re-run'}
        </Button>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-2">
        {CASCADE_AGENTS.map((a, i) => {
          const idx = i + 1;
          const state = step >= idx ? 'done' : step === i && running ? 'running' : 'idle';
          const AIcon = a.icon;
          return (
            <div
              key={a.key}
              className={cn(
                'flex flex-1 gap-3 rounded-lg border p-3 transition-all',
                state === 'done' ? 'border-primary/30 bg-primary/[0.03]' : 'border-border',
                state === 'idle' && 'opacity-50',
              )}
            >
              <div className="flex flex-col items-center">
                <div className={cn('flex h-7 w-7 items-center justify-center rounded-full', state === 'done' ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground')}>
                  {state === 'done' ? <CheckCircle2 className="h-4 w-4" /> : state === 'running' ? <Loader2 className="h-4 w-4 animate-spin" /> : <AIcon className="h-4 w-4" />}
                </div>
                {i < CASCADE_AGENTS.length - 1 && <div className={cn('mt-1 w-px flex-1', step > idx ? 'bg-primary/40' : 'bg-border')} />}
              </div>
              <div className="flex min-w-0 flex-col justify-center pb-1">
                <p className="text-sm font-medium text-foreground">
                  Agent {idx}: {a.name}
                </p>
                {step >= idx && (
                  <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">{outputs[a.key]}</p>
                )}
              </div>
            </div>
          );
        })}
        <CascadeFooter step={step} />
      </CardContent>
    </Card>
  );
}

// Fills the cascade column to match the audit trail's height and explains the
// orchestration; on completion it confirms the run end-to-end.
function CascadeFooter({ step }: { step: number }) {
  return (
    <div className="mt-auto space-y-2 pt-2">
      {step >= 4 && (
        <p className="flex items-center gap-1.5 rounded-md border border-emerald-200 bg-emerald-50 p-2.5 text-xs font-medium text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-300">
          <CheckCircle2 className="h-3.5 w-3.5" /> Cascade complete — breach diagnosed and the escalation memo drafted below.
        </p>
      )}
      <p className="flex items-start gap-1.5 rounded-md bg-muted/50 p-2.5 text-xs text-muted-foreground">
        <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
        Orchestrated by the MAS supervisor over Genie (NL→SQL) and the Knowledge Assistant — every step
        writes Unity Catalog lineage into the audit trail on the right.
      </p>
    </div>
  );
}

// ── Breach drill-down: IPS checklist + Boeing exposure ──────────────────────────
function BreachDrilldown() {
  const ips = useAnalyticsQuery('ips_constraints');
  const exposure = useAnalyticsQuery('boeing_exposure');
  const totalMv = (exposure.data ?? []).reduce((a, l) => a + num(l.market_value_musd), 0);
  const totalWt = (exposure.data ?? []).reduce((a, l) => a + num(l.weight_pct), 0);

  return (
    <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
      {/* IPS checklist */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">IPS constraint checklist</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {ips.loading && <Skeleton className="h-24 w-full" />}
          {(ips.data ?? []).map((c) => (
            <div key={c.constraint_type} className="flex items-start gap-2">
              {c.breached ? (
                <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0 text-rose-500" />
              ) : (
                <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0 text-emerald-500" />
              )}
              <div className="min-w-0 flex-1">
                <p className={cn('text-sm', c.breached ? 'font-medium text-foreground' : 'text-muted-foreground')}>
                  {c.description}
                </p>
                <p className="text-xs text-muted-foreground">
                  {c.actual_value == null ? 'within policy' : `actual ${f1(c.actual_value)} ${c.unit} · limit ${c.operator} ${f1(c.threshold_value)} ${c.unit}`}
                </p>
              </div>
              {c.breached && <Badge className="bg-rose-50 text-rose-700 ring-1 ring-inset ring-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:ring-rose-900">Breach</Badge>}
            </div>
          ))}
        </CardContent>
      </Card>

      {/* Boeing exposure */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Boeing exposure — position drivers</CardTitle>
        </CardHeader>
        <CardContent>
          {exposure.loading && <Skeleton className="h-24 w-full" />}
          {!exposure.loading && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Lot</TableHead>
                  <TableHead className="text-right">Weight</TableHead>
                  <TableHead className="text-right">Mkt value</TableHead>
                  <TableHead className="text-center">Rating</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(exposure.data ?? []).map((l) => (
                  <TableRow key={l.holding_id}>
                    <TableCell className="font-medium">{l.bond_id}</TableCell>
                    <TableCell className="text-right tabular-nums">{f2(l.weight_pct)}%</TableCell>
                    <TableCell className="text-right tabular-nums">{musd(l.market_value_musd)}</TableCell>
                    <TableCell className="text-center">
                      <Badge variant="outline" className="border-rose-300 text-rose-700 dark:border-rose-800 dark:text-rose-300">{l.eff_rating}</Badge>
                    </TableCell>
                  </TableRow>
                ))}
                <TableRow className="border-t-2">
                  <TableCell className="font-semibold">Total sub-IG</TableCell>
                  <TableCell className="text-right font-semibold tabular-nums">{f2(totalWt)}%</TableCell>
                  <TableCell className="text-right font-semibold tabular-nums">{musd(totalMv)}</TableCell>
                  <TableCell />
                </TableRow>
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

// ── Live escalation memo (chain-of-thought → polished, collapsible) ─────────────
// The Escalation Drafter compiles the breach + lineage into a maker-checker memo,
// shown drafting live then as a structured memo. Shared by the Boeing-credit and
// duration breaches; each call site supplies the data + the approval controls.
const MEMO_STEPS = [
  'Compiling the breach facts',
  'Pulling IPS guideline + lineage refs',
  'Drafting the escalation',
  'Formatting for maker-checker sign-off',
];
const MEMO_STEP_MS = 380;

const STATUS_BADGE: Record<string, string> = {
  DRAFT: 'bg-muted text-muted-foreground ring-border',
  PENDING_CHECKER: 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:ring-amber-900',
  APPROVED: 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900',
};
function statusLabel(s: string) {
  return s === 'PENDING_CHECKER' ? 'PENDING CHECKER' : s === 'APPROVED' ? 'APPROVED & ROUTED' : 'DRAFT';
}

function ThinkingSteps({ label, steps, stepIdx }: { label: string; steps: string[]; stepIdx: number }) {
  return (
    <div className="rounded-md border border-border bg-muted/30 p-3">
      <p className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin text-primary" /> {label}
      </p>
      <ul className="mt-3 space-y-1.5">
        {steps.map((s, i) => (
          <li
            key={s}
            className={cn('flex items-center gap-2 text-sm transition-colors', i <= stepIdx ? 'text-foreground' : 'text-muted-foreground/50')}
          >
            {i < stepIdx ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-500" />
            ) : i === stepIdx ? (
              <Loader2 className="h-4 w-4 animate-spin text-primary" />
            ) : (
              <span className="h-4 w-4 rounded-full border border-current opacity-40" />
            )}
            {s}
          </li>
        ))}
      </ul>
    </div>
  );
}

function PmApproveRow({ busy, onApprove }: { status: string; busy: boolean; onApprove: () => void }) {
  // Human-in-the-loop: the PM submits the memo for sign-off. Driven by a local flag
  // (not the persisted Lakebase status) so the "Submit" gesture is demoable every load.
  const [submitted, setSubmitted] = useState(false);
  return (
    <div className="flex items-center gap-3">
      <Button
        onClick={() => {
          setSubmitted(true);
          onApprove();
        }}
        disabled={busy || submitted}
      >
        {submitted ? (
          <>
            <CheckCircle2 className="mr-1.5 h-4 w-4" /> Submitted
          </>
        ) : (
          <>
            <Send className="mr-1.5 h-4 w-4" /> Submit
          </>
        )}
      </Button>
      <span className="text-xs text-muted-foreground">
        {submitted
          ? 'Routed to Compliance for checker sign-off — logged to the audit trail.'
          : 'Human-in-the-loop: submit to route to Compliance for maker-checker sign-off.'}
      </span>
    </div>
  );
}

function LiveEscalationMemo({
  status,
  loading,
  subject,
  to,
  from = 'Strategy Sentinel — Escalation Drafter',
  date = '2026-06-03',
  severity,
  lineage,
  body,
  controls,
  autoDraft = false,
}: {
  status: string;
  loading: boolean;
  subject: string;
  to: string;
  from?: string;
  date?: string;
  severity: string;
  lineage: string;
  body: string;
  controls: React.ReactNode;
  /** When true (cascade finished), the memo drafts itself — no separate button. */
  autoDraft?: boolean;
}) {
  const [phase, setPhase] = useState<'idle' | 'thinking' | 'done'>('idle');
  const [stepIdx, setStepIdx] = useState(0);
  const [open, setOpen] = useState(true);

  // Timers live in a ref so a re-render never cancels the in-flight draft animation
  // (the previous bug: the auto effect returned draft's cleanup → stalled at "thinking").
  const timersRef = useRef<ReturnType<typeof setTimeout>[]>([]);
  const draft = useCallback(() => {
    timersRef.current.forEach(clearTimeout);
    setPhase('thinking');
    setStepIdx(0);
    setOpen(true);
    timersRef.current = [
      ...MEMO_STEPS.map((_, i) => setTimeout(() => setStepIdx(i), i * MEMO_STEP_MS)),
      setTimeout(() => setPhase('done'), MEMO_STEPS.length * MEMO_STEP_MS + 200),
    ];
  }, []);
  useEffect(() => () => timersRef.current.forEach(clearTimeout), []);

  // Auto-draft exactly once the cascade completes (Escalation Drafter is its last agent).
  const autoStartedRef = useRef(false);
  useEffect(() => {
    if (autoDraft && !autoStartedRef.current && phase === 'idle' && !loading) {
      autoStartedRef.current = true;
      draft();
    }
  }, [autoDraft, phase, loading, draft]);

  const sevTone = /high|critical|severe/i.test(severity)
    ? 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:ring-rose-900'
    : 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:ring-amber-900';

  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          <FileSignature className="h-4 w-4 text-primary" /> Escalation memo
        </CardTitle>
        {phase === 'done' && (
          <div className="flex items-center gap-2">
            <Badge className={cn('ring-1 ring-inset', STATUS_BADGE[status])}>{statusLabel(status)}</Badge>
            <button
              onClick={() => setOpen((o) => !o)}
              aria-label={open ? 'Collapse memo' : 'Expand memo'}
              className="text-muted-foreground hover:text-foreground"
            >
              {open ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </button>
          </div>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        {loading && <Skeleton className="h-32 w-full" />}
        {!loading && phase === 'idle' && (
          <div className="flex flex-wrap items-center gap-3 rounded-lg border border-dashed border-border bg-muted/20 p-4">
            <FileSignature className="h-4 w-4 text-muted-foreground" />
            <span className="text-sm text-muted-foreground">
              Run the agent cascade — the Escalation Drafter compiles the breach and lineage into a maker-checker memo here.
            </span>
            <Button size="sm" variant="outline" className="ml-auto" onClick={() => draft()}>
              <Sparkles className="mr-1.5 h-4 w-4" /> Draft now
            </Button>
          </div>
        )}
        {!loading && phase === 'thinking' && <ThinkingSteps label="Escalation Drafter working…" steps={MEMO_STEPS} stepIdx={stepIdx} />}
        {!loading && phase === 'done' && (
          <>
            {/* Email reading-pane */}
            <div className="overflow-hidden rounded-xl border border-border shadow-sm">
              {/* subject line */}
              <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-3.5">
                <p className="text-base font-semibold leading-snug text-foreground">{subject}</p>
                <Badge className={cn('mt-0.5 shrink-0 ring-1 ring-inset', sevTone)}>{severity || 'Escalation'}</Badge>
              </div>
              {/* sender + recipients */}
              <div className="flex items-start gap-3 border-b border-border bg-muted/30 px-5 py-3">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground">
                  {initials(from)}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="truncate text-sm font-medium text-foreground">{from}</p>
                    <span className="shrink-0 text-[11px] text-muted-foreground">{date} · 11:47</span>
                  </div>
                  <p className="text-[11px] text-muted-foreground">&lt;{FROM_EMAIL}&gt;</p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="text-muted-foreground">To:</span>
                    {to
                      .split(',')
                      .map((r) => r.trim())
                      .filter(Boolean)
                      .map((r) => (
                        <span key={r} className="rounded-full bg-background px-2 py-0.5 ring-1 ring-inset ring-border">
                          {r}
                        </span>
                      ))}
                  </div>
                </div>
              </div>
              {/* body */}
              {open && (
                <div className="space-y-3 px-5 py-4 text-sm leading-relaxed text-foreground">
                  <p>Hi team,</p>
                  {memoParagraphs(body).map((p, i) => (
                    <p key={i}>{p}</p>
                  ))}
                  <p>The full audit trail and Unity Catalog lineage are attached.</p>
                  {/* attachment */}
                  <div className="flex w-fit items-center gap-2 rounded-lg border border-border bg-muted/30 px-3 py-2">
                    <span className="flex h-8 w-8 items-center justify-center rounded bg-rose-50 text-rose-600 dark:bg-rose-950/40 dark:text-rose-300">
                      <FileSignature className="h-4 w-4" />
                    </span>
                    <div className="text-[11px]">
                      <p className="font-medium text-foreground">compliance-escalation-record.pdf</p>
                      <p className="text-muted-foreground">Audit trail · lineage {lineage}</p>
                    </div>
                  </div>
                  <div className="pt-1">
                    <p>Best,</p>
                    <p className="font-medium">{from}</p>
                  </div>
                </div>
              )}
              {/* email action bar */}
              {open && (
                <div className="flex items-center gap-2 border-t border-border bg-muted/20 px-5 py-2.5">
                  <button className="inline-flex items-center gap-1.5 rounded-md border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground hover:bg-muted/50">
                    <Reply className="h-3.5 w-3.5" /> Reply
                  </button>
                  <button className="inline-flex items-center gap-1.5 rounded-md border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground hover:bg-muted/50">
                    <ReplyAll className="h-3.5 w-3.5" /> Reply all
                  </button>
                  <button className="inline-flex items-center gap-1.5 rounded-md border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground hover:bg-muted/50">
                    <Forward className="h-3.5 w-3.5" /> Forward
                  </button>
                </div>
              )}
            </div>
            {open && controls}
          </>
        )}
      </CardContent>
    </Card>
  );
}

// ── Escalation memo + approve (Boeing IG-only breach) ───────────────────────────
function EscalationMemo({ onApproved, cascadeComplete = false }: { onApproved: () => void; cascadeComplete?: boolean }) {
  const { data, loading } = useAnalyticsQuery('escalation_memo');
  const memo = data?.[0];
  const memoId = memo?.memo_id ?? '';

  const [esc, setEsc] = useState<EscalationState | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!memoId) return;
    getEscalation(memoId).then(setEsc).catch(() => setEsc(null));
  }, [memoId]);

  async function approve(role: 'maker' | 'checker') {
    if (!memoId) return;
    setBusy(true);
    try {
      const approver = role === 'maker' ? 'PM — Active Duration IG' : 'Compliance Officer';
      setEsc(await approveEscalation(memoId, role, approver));
      onApproved();
    } catch {
      /* surfaced via status not changing */
    } finally {
      setBusy(false);
    }
  }

  const status = esc?.status ?? 'DRAFT';
  const controls = <PmApproveRow status={status} busy={busy} onApprove={() => void approve('maker')} />;

  return (
    <LiveEscalationMemo
      status={status}
      loading={loading || !memo}
      subject={String(memo?.subject ?? '')}
      to={memo ? asList(memo.recipients).join(', ') : ''}
      from="Strategy Sentinel — Escalation Drafter"
      date="2026-06-03"
      severity={String(memo?.severity ?? '')}
      lineage={String(memo?.lineage_ref ?? '')}
      body={String(memo?.body_md ?? '')}
      controls={controls}
      autoDraft={cascadeComplete}
    />
  );
}

// ── Audit trail ─────────────────────────────────────────────────────────────────
// Starts empty and writes one entry per cascade step as the supervisor runs, so the
// compliance log visibly accrues in lock-step with the agents (then the Lakebase
// maker-checker approvals append on sign-off).
function AuditTrail({ step, refreshKey }: { step: number; refreshKey: number }) {
  const breach = useAnalyticsQuery('breach_detail');
  const memo = useAnalyticsQuery('escalation_memo');
  const memoId = memo.data?.[0]?.memo_id ?? '';
  const ig = (breach.data ?? []).find((r) => r.constraint_type === 'IG_ONLY');
  const ts = ig ? String(ig.breach_ts).replace('T', ' ').slice(0, 19) : '2026-06-03 11:47:00';

  const [events, setEvents] = useState<Approval[]>([]);
  useEffect(() => {
    if (!memoId) return;
    getEscalation(memoId).then((e) => setEvents(e.approvals)).catch(() => setEvents([]));
  }, [memoId, refreshKey]);

  const steps = [
    { who: 'Drift Monitor', what: 'IG-only breach detected', src: 'gold_strategy_drift' },
    { who: 'Constraint Checker', what: 'IPS rule set evaluated', src: 'client_ips_table v.2026-06' },
    { who: 'Root Cause Analyser', what: 'Position snapshot reconciled', src: 'strategy_holdings' },
    { who: 'Escalation Drafter', what: 'Memo drafted with lineage', src: 'escalation_memos' },
  ];
  const shown = steps.slice(0, Math.max(0, step));

  function onExport() {
    const m = memo.data?.[0];
    exportCompliancePdf({
      title: 'Compliance Escalation Record',
      strategy: 'Active Duration IG',
      breachHeadline: ig
        ? `Boeing (BA) fallen-angel downgrade BBB-→BB+. ${f2(ig.magnitude)}% of AUM ($${f1(ig.driver_mv_musd)}M, ${num(ig.driver_positions)} lots) now sub-investment-grade — breaches the IG-only mandate.`
        : 'Boeing IG-only mandate breach.',
      asOf: '2026-06-03',
      severity: String(m?.severity ?? 'Critical'),
      lineage: String(m?.lineage_ref ?? 'gold_strategy_drift'),
      memo: m
        ? { subject: String(m.subject), to: asList(m.recipients).join(', '), from: 'Strategy Sentinel — Escalation Drafter', body: String(m.body_md ?? '') }
        : undefined,
      steps: (shown.length ? shown : steps).map((s) => ({ ...s, ts })),
      approvals: events.map((e) => ({
        role: e.role === 'maker' ? 'Maker approval' : 'Checker approval',
        approver: e.approver,
        at: String(e.created_at).replace('T', ' ').slice(0, 19),
      })),
      fileName: 'compliance-escalation-active-duration-ig.pdf',
    });
  }

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          <ScrollText className="h-4 w-4 text-primary" /> Audit trail
        </CardTitle>
        <Button variant="outline" size="sm" disabled={shown.length === 0} onClick={onExport}>
          <Download className="mr-1.5 h-3.5 w-3.5" /> Export for compliance
        </Button>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col space-y-3">
        {shown.length === 0 && events.length === 0 ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-2 rounded-md border border-dashed border-border py-10 text-center">
            <ScrollText className="h-5 w-5 text-muted-foreground/50" />
            <p className="text-xs text-muted-foreground">
              No entries yet — run the cascade and each agent step is logged here with its
              Unity Catalog lineage.
            </p>
          </div>
        ) : (
          <>
            {shown.map((s, i) => (
              <div key={i} className="border-l-2 border-l-primary/40 pl-3">
                <p className="text-sm font-medium text-foreground">{s.who}</p>
                <p className="text-xs text-muted-foreground">{s.what}</p>
                <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">{s.src}</p>
                <p className="text-[11px] text-muted-foreground">{ts}</p>
              </div>
            ))}
            {events.map((e, i) => (
              <div key={`ev-${i}`} className="border-l-2 border-l-emerald-400 pl-3">
                <p className="text-sm font-medium text-foreground">
                  {e.role === 'maker' ? 'Maker approval' : 'Checker approval'}
                </p>
                <p className="text-xs text-muted-foreground">{e.approver}</p>
                <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">app.escalation_approvals (Lakebase)</p>
                <p className="text-[11px] text-muted-foreground">{String(e.created_at).replace('T', ' ').slice(0, 19)}</p>
              </div>
            ))}
            <p className="mt-auto rounded-md bg-muted/50 p-2 text-xs text-muted-foreground">
              Agent steps carry Unity Catalog lineage; approvals are persisted to Lakebase
              (app.escalation_approvals) — the compliance audit trail is automatic.
            </p>
          </>
        )}
      </CardContent>
    </Card>
  );
}

// ── Duration breach workspace (Master Plan 2.0 · P1) ────────────────────────────
// The "Active Duration — Govt/Rates" sleeve: a duration-band breach from a Treasury
// roll-off. Per §3a this is the autonomous-ops proof — detect → diagnose → draft the
// $42M fix → approve, all in-screen (no handoff). Data-driven cascade (Liveness §3b).
const DUR_MEMO_ID = 'ESC_DUR_2026_0603';

function DurationWorkspace({
  strategy,
  onApproved,
  auditTick,
}: {
  strategy: StratRow;
  onApproved: () => void;
  auditTick: number;
}) {
  // Cascade run state lifted so the audit trail emerges in lock-step (mirrors Boeing).
  const [step, setStep] = useState(0);
  const [running, setRunning] = useState(false);
  function runCascade() {
    setRunning(true);
    setStep(0);
    [1, 2, 3, 4].forEach((s) =>
      setTimeout(() => {
        setStep(s);
        if (s === 4) setRunning(false);
      }, s * 900),
    );
  }

  return (
    <div className="mt-6 space-y-6">
      <DurationBreachBanner strategy={strategy} />
      <DurationDriftChart />
      <DurationDrilldown />
      <div className="grid grid-cols-1 items-stretch gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <DurationCascade step={step} running={running} onRun={runCascade} />
        </div>
        <div className="lg:col-span-1">
          <DurationAudit step={step} refreshKey={auditTick} />
        </div>
      </div>
      <DurationMemo onApproved={onApproved} cascadeComplete={step >= 4} />
    </div>
  );
}

// Drift-band trajectory (Master Plan 4.0 · F3 / 3.0 V3): the sleeve's effective
// duration vs benchmark drifting out of the ±0.30y policy band, with tracking error
// on the right axis. Replaces a "tells you it's out of band" number with the picture.
function DurationDriftChart() {
  const series = useAnalyticsQuery('duration_drift_series');
  const detail = useAnalyticsQuery('duration_breach_detail');
  const d = detail.data?.[0];
  const threshold = d ? num(d.threshold_years) : 0.3;

  const data = useMemo(
    () =>
      (series.data ?? []).map((r) => ({
        t: toMs(String(r.date_key)),
        duration: num(r.duration_vs_bench_yrs),
        te: num(r.tracking_error_bps),
      })),
    [series.data],
  );

  const markers = useMemo(() => {
    if (!d?.breach_ts) return [];
    return [{ t: toMs(String(d.breach_ts)), label: 'Breach confirmed' }];
  }, [d]);

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          <Activity className="h-4 w-4 text-primary" /> Duration drift vs the ±{threshold.toFixed(2)}y policy band
        </CardTitle>
        <p className="text-xs text-muted-foreground">
          Effective duration vs benchmark (left) and tracking error (right), into the breach.
        </p>
      </CardHeader>
      <CardContent>
        {series.loading ? (
          <Skeleton className="h-[260px] w-full rounded-lg" />
        ) : (
          <TimeSeries
            data={data}
            series={[
              { key: 'duration', label: 'Duration vs benchmark (yrs)', yAxis: 'left' },
              { key: 'te', label: 'Tracking error (bps)', yAxis: 'right', dashed: true },
            ]}
            band={{ y1: -threshold, y2: threshold, label: `±${threshold.toFixed(2)}y in-policy band` }}
            markers={markers}
            yFmt={(v) => `${v.toFixed(2)}y`}
            yFmtRight={(v) => `${Math.round(v)}`}
            height={260}
          />
        )}
      </CardContent>
    </Card>
  );
}

function DurationCascade({ step, running, onRun }: { step: number; running: boolean; onRun: () => void }) {
  const detail = useAnalyticsQuery('duration_breach_detail');
  const positions = useAnalyticsQuery('duration_breach_positions');
  const ips = useAnalyticsQuery('duration_ips');
  const ready = !detail.loading && !positions.loading && !ips.loading;

  const outputs = useMemo(() => {
    const d = detail.data?.[0];
    const pos = positions.data ?? [];
    const breaches = (ips.data ?? []).filter((c) => c.breached);
    return {
      detect: d
        ? `Effective duration ${f2(d.gap_years)}y outside the ±${f2(d.threshold_years)}y band (running ${d.direction}). Breach confirmed ${String(d.breach_ts).replace('T', ' ').slice(0, 16)}.`
        : 'No breach detected.',
      constraint:
        breaches.length > 0
          ? `${breaches.length} IPS guideline(s) breached: ${breaches
              .map((c) => `${c.constraint_type} (${f2(c.actual_value)}${c.unit === 'bps' ? 'bps' : c.unit === 'years' ? 'y' : '%'} vs ${f2(c.threshold_value)})`)
              .join('; ')}.`
          : 'All IPS guidelines within policy.',
      rootcause: d
        ? `Primary: ${d.primary_cause} Secondary: ${d.secondary_cause} Drivers: ${pos.length} Treasuries (${pos.map((p) => p.instrument).join('; ')}).`
        : '',
      escalation: d
        ? `Draft memo generated. Recipients: PM — Active Duration, Head of Risk. Recommended action: ${d.recommended_action}`
        : '',
    };
  }, [detail.data, positions.data, ips.data]);

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
        <div>
          <CardTitle className="text-base">Agent Cascade</CardTitle>
          <p className="text-xs text-muted-foreground">Supervisor orchestrates four agents on the duration breach</p>
        </div>
        <Button size="sm" onClick={onRun} disabled={!ready || running}>
          {running ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : <Activity className="mr-1.5 h-4 w-4" />}
          {step === 0 ? 'Run cascade' : running ? 'Running…' : 'Re-run'}
        </Button>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-2">
        {CASCADE_AGENTS.map((a, i) => {
          const idx = i + 1;
          const state = step >= idx ? 'done' : step === i && running ? 'running' : 'idle';
          const AIcon = a.icon;
          return (
            <div
              key={a.key}
              className={cn(
                'flex flex-1 gap-3 rounded-lg border p-3 transition-all',
                state === 'done' ? 'border-primary/30 bg-primary/[0.03]' : 'border-border',
                state === 'idle' && 'opacity-50',
              )}
            >
              <div className="flex flex-col items-center">
                <div className={cn('flex h-7 w-7 items-center justify-center rounded-full', state === 'done' ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground')}>
                  {state === 'done' ? <CheckCircle2 className="h-4 w-4" /> : state === 'running' ? <Loader2 className="h-4 w-4 animate-spin" /> : <AIcon className="h-4 w-4" />}
                </div>
                {i < CASCADE_AGENTS.length - 1 && <div className={cn('mt-1 w-px flex-1', step > idx ? 'bg-primary/40' : 'bg-border')} />}
              </div>
              <div className="flex min-w-0 flex-col justify-center pb-1">
                <p className="text-sm font-medium text-foreground">Agent {idx}: {a.name}</p>
                {step >= idx && <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">{outputs[a.key]}</p>}
              </div>
            </div>
          );
        })}
        <CascadeFooter step={step} />
      </CardContent>
    </Card>
  );
}

function DurationDrilldown() {
  const ips = useAnalyticsQuery('duration_ips');
  const positions = useAnalyticsQuery('duration_breach_positions');
  const totalPar = (positions.data ?? []).reduce((a, p) => a + num(p.par_musd), 0);
  const totalDur = (positions.data ?? []).reduce((a, p) => a + num(p.duration_contribution_yrs), 0);

  return (
    <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">IPS constraint checklist</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {ips.loading && <Skeleton className="h-24 w-full" />}
          {(ips.data ?? []).map((c) => (
            <div key={c.constraint_type} className="flex items-start gap-2">
              {c.breached ? (
                <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0 text-rose-500" />
              ) : (
                <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0 text-emerald-500" />
              )}
              <div className="min-w-0 flex-1">
                <p className={cn('text-sm', c.breached ? 'font-medium text-foreground' : 'text-muted-foreground')}>{c.description}</p>
                <p className="text-xs text-muted-foreground">
                  {c.actual_value == null ? 'within policy' : `actual ${f2(c.actual_value)} ${c.unit} · limit ${c.operator} ${f2(c.threshold_value)} ${c.unit}`}
                </p>
              </div>
              {c.breached && <Badge className="bg-rose-50 text-rose-700 ring-1 ring-inset ring-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:ring-rose-900">Breach</Badge>}
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <Landmark className="h-4 w-4 text-primary" /> Rolled-off Treasuries — position drivers
          </CardTitle>
        </CardHeader>
        <CardContent>
          {positions.loading && <Skeleton className="h-24 w-full" />}
          {!positions.loading && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Instrument</TableHead>
                  <TableHead className="text-right">Par</TableHead>
                  <TableHead className="text-right">Δ dur</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(positions.data ?? []).map((p) => (
                  <TableRow key={p.position_id}>
                    <TableCell className="font-medium">{p.instrument}</TableCell>
                    <TableCell className="text-right tabular-nums">{musd(p.par_musd)}</TableCell>
                    <TableCell className="text-right tabular-nums text-rose-600 dark:text-rose-400">−{f2(p.duration_contribution_yrs)}y</TableCell>
                    <TableCell className="text-xs text-muted-foreground">{p.replacement_status}</TableCell>
                  </TableRow>
                ))}
                <TableRow className="border-t-2">
                  <TableCell className="font-semibold">Total rolled off</TableCell>
                  <TableCell className="text-right font-semibold tabular-nums">{musd(totalPar)}</TableCell>
                  <TableCell className="text-right font-semibold tabular-nums text-rose-600 dark:text-rose-400">−{f2(totalDur)}y</TableCell>
                  <TableCell />
                </TableRow>
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function DurationMemo({ onApproved, cascadeComplete = false }: { onApproved: () => void; cascadeComplete?: boolean }) {
  const { data, loading } = useAnalyticsQuery('duration_breach_detail');
  const d = data?.[0];
  const [esc, setEsc] = useState<EscalationState | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getEscalation(DUR_MEMO_ID).then(setEsc).catch(() => setEsc(null));
  }, []);

  async function approve(role: 'maker' | 'checker') {
    setBusy(true);
    try {
      const approver = role === 'maker' ? 'PM — Active Duration' : 'Compliance Officer';
      setEsc(await approveEscalation(DUR_MEMO_ID, role, approver));
      onApproved();
    } catch {
      /* surfaced via status */
    } finally {
      setBusy(false);
    }
  }

  const status = esc?.status ?? 'DRAFT';

  const body = d
    ? `**Breach:** Effective duration ${f2(d.gap_years)}y outside the ±${f2(d.threshold_years)}y IPS band (running ${d.direction}).\n**Root cause:** ${d.primary_cause} ${d.secondary_cause}\n**Recommended action:** ${d.recommended_action}`
    : '';

  const controls = <PmApproveRow status={status} busy={busy} onApprove={() => void approve('maker')} />;

  return (
    <LiveEscalationMemo
      status={status}
      loading={loading || !d}
      subject="Duration-band breach — Active Duration (Govt/Rates)"
      to="PM — Active Duration, Head of Risk"
      from="Strategy Sentinel — Escalation Drafter"
      date="2026-06-03"
      severity={String(d?.severity ?? '')}
      lineage="gold_duration_breach_detail"
      body={body}
      controls={controls}
      autoDraft={cascadeComplete}
    />
  );
}

function DurationAudit({ step, refreshKey }: { step: number; refreshKey: number }) {
  const { data } = useAnalyticsQuery('duration_breach_detail');
  const ts = data?.[0] ? String(data[0].breach_ts).replace('T', ' ').slice(0, 19) : '2026-06-03 11:47:00';
  const [events, setEvents] = useState<Approval[]>([]);
  useEffect(() => {
    getEscalation(DUR_MEMO_ID).then((e) => setEvents(e.approvals)).catch(() => setEvents([]));
  }, [refreshKey]);

  const steps = [
    { who: 'Drift Monitor', what: 'Duration-band breach detected', src: 'gold_duration_breach_detail' },
    { who: 'Constraint Checker', what: 'IPS rule set evaluated', src: 'client_ips_table v.2026-06' },
    { who: 'Root Cause Analyser', what: 'Treasury roll-off reconciled', src: 'gold_duration_breach_positions' },
    { who: 'Escalation Drafter', what: 'Memo drafted with lineage', src: 'gold_duration_breach_detail' },
  ];
  const shown = steps.slice(0, Math.max(0, step));

  function onExport() {
    const d = data?.[0];
    exportCompliancePdf({
      title: 'Compliance Escalation Record',
      strategy: 'Active Duration — Govt/Rates',
      breachHeadline: d
        ? `Effective duration ${f2(d.gap_years)}y outside the ±${f2(d.threshold_years)}y IPS band (running ${d.direction}). ${d.primary_cause}`
        : 'Duration-band breach.',
      asOf: '2026-06-03',
      severity: String(d?.severity ?? 'High'),
      lineage: 'gold_duration_breach_detail',
      memo: d
        ? {
            subject: 'Duration-band breach — Active Duration (Govt/Rates)',
            to: 'PM — Active Duration, Head of Risk',
            from: 'Strategy Sentinel — Escalation Drafter',
            body: `Breach: Effective duration ${f2(d.gap_years)}y outside the ±${f2(d.threshold_years)}y IPS band (running ${d.direction}).\nRoot cause: ${d.primary_cause} ${d.secondary_cause}\nRecommended action: ${d.recommended_action}`,
          }
        : undefined,
      steps: (shown.length ? shown : steps).map((s) => ({ ...s, ts })),
      approvals: events.map((e) => ({
        role: e.role === 'maker' ? 'Maker approval' : 'Checker approval',
        approver: e.approver,
        at: String(e.created_at).replace('T', ' ').slice(0, 19),
      })),
      fileName: 'compliance-escalation-active-duration-govt-rates.pdf',
    });
  }

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          <ScrollText className="h-4 w-4 text-primary" /> Audit trail
        </CardTitle>
        <Button variant="outline" size="sm" disabled={shown.length === 0} onClick={onExport}>
          <Download className="mr-1.5 h-3.5 w-3.5" /> Export for compliance
        </Button>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col space-y-3">
        {shown.length === 0 && events.length === 0 ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-2 rounded-md border border-dashed border-border py-10 text-center">
            <ScrollText className="h-5 w-5 text-muted-foreground/50" />
            <p className="text-xs text-muted-foreground">
              No entries yet — run the cascade and each agent step is logged here with its
              Unity Catalog lineage.
            </p>
          </div>
        ) : (
          <>
            {shown.map((s, i) => (
              <div key={i} className="border-l-2 border-l-primary/40 pl-3">
                <p className="text-sm font-medium text-foreground">{s.who}</p>
                <p className="text-xs text-muted-foreground">{s.what}</p>
                <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">{s.src}</p>
                <p className="text-[11px] text-muted-foreground">{ts}</p>
              </div>
            ))}
            {events.map((e, i) => (
              <div key={`ev-${i}`} className="border-l-2 border-l-emerald-400 pl-3">
                <p className="text-sm font-medium text-foreground">{e.role === 'maker' ? 'Maker approval' : 'Checker approval'}</p>
                <p className="text-xs text-muted-foreground">{e.approver}</p>
                <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">app.escalation_approvals (Lakebase)</p>
                <p className="text-[11px] text-muted-foreground">{String(e.created_at).replace('T', ' ').slice(0, 19)}</p>
              </div>
            ))}
            <p className="mt-auto rounded-md bg-muted/50 p-2 text-xs text-muted-foreground">
              Agent steps carry Unity Catalog lineage; approvals are persisted to Lakebase
              (app.escalation_approvals) — the compliance audit trail is automatic.
            </p>
          </>
        )}
      </CardContent>
    </Card>
  );
}
