import { useMemo, useState } from 'react';
import {
  useAnalyticsQuery,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Badge,
  Button,
  Skeleton,
  cn,
} from '@databricks/appkit-ui/react';
import type { QueryRegistry } from '@databricks/appkit-ui/react';
import {
  Boxes,
  CheckCircle2,
  Circle,
  AlertTriangle,
  Fuel,
  Users,
  Layers,
  BadgeCheck,
  TrendingDown,
  ShieldCheck,
  Target,
  FlaskConical,
  MessageSquareText,
  Play,
  Loader2,
  Download,
  Send,
} from 'lucide-react';
import { ArchitectureBar } from '../../components/ArchitectureBar';
import { Radar, DivergingBars, type RadarSeries } from '../../charts';
import { exportOnePagerPdf } from '../../lib/compliancePdf';
import { SCREENS } from '../../data/screens';

const SCREEN = SCREENS.find((s) => s.id === 'construction')!;

// The PM states the problem in plain language; the agent defines constraints, solves
// within the bond universe, validates on prior scenarios, and explains. (MP 4.0 · F4 —
// recast from the old "Sparse Index Replication" framing the quant flagged as off.)
const REBALANCE_QUESTION =
  'Rebalance our Boeing position into a higher-rated peer basket — keep sector exposure neutral, lift the weighted rating to at least A-, and cut single-name risk. Solve within our IG industrials bond universe and validate against prior stress scenarios.';
const REBALANCE_CONSTRAINTS = [
  'Replace BA’s 2.50% weight; stay sector-neutral vs benchmark',
  'Weighted credit rating ≥ A- after the trade',
  'Reduce issuer VaR and single-name concentration',
  'Solve within the governed IG industrials bond universe',
];

const num = (v: unknown) => Number(v ?? 0);
const f1 = (v: unknown) => num(v).toFixed(1);
const f2 = (v: unknown) => num(v).toFixed(2);
// BOOLEAN columns arrive from the analytics stream as the strings "true"/"false";
// "false" is truthy in JS, so coerce explicitly (Boolean("false") === true is the trap).
const truthy = (v: unknown) => String(v) === 'true';

export function PortfolioConstructionPage() {
  const Icon = SCREEN.icon;
  const opts = useAnalyticsQuery('rebalance_options');
  const basket = useAnalyticsQuery('rebalance_peer_basket');
  const stress = useAnalyticsQuery('rebalance_stress');
  const options = opts.data ?? [];
  const recommended = options.find((o) => truthy(o.is_recommended));
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const activeId =
    selectedId ?? (recommended ? num(recommended.option_id) : options[0] ? num(options[0].option_id) : null);
  const active = options.find((o) => num(o.option_id) === activeId);
  const [tab, setTab] = useState<'recommend' | 'construct'>('recommend');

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

      {/* NL problem statement → frames both tabs. */}
      <Card className="mt-6">
        <CardContent className="p-5">
          <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
            Problem — stated in plain language
          </p>
          <p className="mt-2 rounded-lg border border-border bg-muted/40 p-3 text-sm italic text-foreground">
            “{REBALANCE_QUESTION}”
          </p>
          <p className="mt-3 text-xs font-medium uppercase tracking-wider text-muted-foreground">
            Constraints the agent derived
          </p>
          <ul className="mt-1.5 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
            {REBALANCE_CONSTRAINTS.map((c) => (
              <li key={c} className="flex items-start gap-2 text-sm text-muted-foreground">
                <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" /> {c}
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>

      {/* Recommendations (grounded options) ↔ Construct (run the optimizer on the picked option) */}
      <div className="mt-6 inline-flex rounded-lg border border-border bg-muted/40 p-0.5">
        <CTabButton active={tab === 'recommend'} onClick={() => setTab('recommend')}>
          Recommendations
        </CTabButton>
        <CTabButton active={tab === 'construct'} onClick={() => setTab('construct')}>
          Construct the trade
        </CTabButton>
      </div>

      {tab === 'recommend' ? (
        <RebalanceBoeing
          options={options}
          optsLoading={opts.loading}
          activeId={activeId}
          onSelect={setSelectedId}
          basket={basket.data ?? []}
          basketLoading={basket.loading}
          stress={stress.data ?? []}
          stressLoading={stress.loading}
          onConstruct={() => setTab('construct')}
        />
      ) : (
        <ConstructTrade
          option={active}
          basket={basket.data ?? []}
          basketLoading={basket.loading}
          stress={stress.data ?? []}
          stressLoading={stress.loading}
        />
      )}
    </div>
  );
}

function CTabButton({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'rounded-md px-3.5 py-1.5 text-sm font-medium transition-colors',
        active ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
      )}
    >
      {children}
    </button>
  );
}

// ── Rebalance Boeing — grounded recommendations (Master Plan 2.0 · P4) ───────────
const OPTION_ICON: Record<number, typeof Fuel> = { 1: Fuel, 2: Users, 3: Layers };

function RebalanceBoeing({
  options,
  optsLoading,
  activeId,
  onSelect,
  basket,
  basketLoading,
  stress,
  stressLoading,
  onConstruct,
}: {
  options: RebalOption[];
  optsLoading: boolean;
  activeId: number | null;
  onSelect: (id: number) => void;
  basket: BasketRow[];
  basketLoading: boolean;
  stress: StressRow[];
  stressLoading: boolean;
  onConstruct: () => void;
}) {
  const active = options.find((o) => num(o.option_id) === activeId);

  return (
    <div className="mt-4 space-y-6">
      {/* Flagged-position context */}
      <Card className="border-rose-200 bg-rose-50 dark:border-rose-900 dark:bg-rose-950/30">
        <CardContent className="flex items-start gap-2 p-4">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
          <p className="text-sm leading-relaxed text-rose-900/90 dark:text-rose-100/90">
            <span className="font-semibold">Flagged position — Boeing (BA):</span> IG&rarr;HY downgrade, currently{' '}
            <span className="font-medium">2.50%</span> (overweight vs ~1.28% benchmark). Three credible institution-style
            paths, all from the same starting book:
          </p>
        </CardContent>
      </Card>

      {/* 3 option cards */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {optsLoading && Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-44 w-full rounded-xl" />)}
        {options.map((o) => {
          const id = num(o.option_id);
          const OIcon = OPTION_ICON[id] ?? Boxes;
          const isActive = id === activeId;
          const rec = truthy(o.is_recommended);
          return (
            <button
              key={id}
              onClick={() => onSelect(id)}
              className={cn(
                'flex flex-col rounded-xl border bg-card p-4 text-left transition-all hover:shadow-sm',
                isActive ? 'border-primary ring-1 ring-primary/30' : 'border-border',
              )}
            >
              <div className="flex items-start justify-between gap-2">
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-muted text-foreground">
                  <OIcon className="h-4 w-4" />
                </span>
                {rec ? (
                  <Badge className="bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900">
                    Recommended
                  </Badge>
                ) : (
                  <Badge variant="outline" className="text-[10px]">{truthy(o.is_solved) ? 'Solved' : 'Decision card'}</Badge>
                )}
              </div>
              <p className="mt-2 text-sm font-semibold text-foreground">{o.option_name}</p>
              <div className="mt-3 grid grid-cols-3 gap-2 border-t border-border pt-3">
                <MiniMetric label="VaR ↓" value={`${num(o.var_reduction_pct)}%`} accent="text-emerald-600 dark:text-emerald-400" />
                <MiniMetric label="BA after" value={`${f2(o.ba_weight_after)}%`} />
                <MiniMetric label="Avg rating" value={String(o.avg_rating_after)} />
              </div>
            </button>
          );
        })}
      </div>

      {/* 3-option comparison radar */}
      {options.length > 0 && <OptionsRadar options={options} />}

      {/* Selected option detail */}
      {active && (
        <OptionDetail
          option={active}
          basket={basket}
          basketLoading={basketLoading}
          stress={stress}
          stressLoading={stressLoading}
        />
      )}

      {/* Hand off to the construction tab for the picked option */}
      {active && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/30 bg-primary/5 p-4">
          <p className="text-sm text-foreground">
            Picked <span className="font-semibold">{active.option_name}</span> — run the optimizer to actually build and
            validate the trade.
          </p>
          <Button onClick={onConstruct}>
            <Boxes className="mr-1.5 h-4 w-4" /> Construct this trade
          </Button>
        </div>
      )}

      <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
        Decision recorded &rarr; the escalation memo for this Boeing position is already drafted back in Strategy Sentinel.
      </p>
    </div>
  );
}

function MiniMetric({ label, value, accent }: { label: string; value: string; accent?: string }) {
  return (
    <div>
      <p className="text-[10px] uppercase tracking-wider text-muted-foreground">{label}</p>
      <p className={cn('text-sm font-semibold tabular-nums text-foreground', accent)}>{value}</p>
    </div>
  );
}

// S&P notch scale → numeric, so "higher rating = better" is comparable on the radar.
const RATING_NOTCH: Record<string, number> = {
  'BB+': 6, 'BBB-': 7, BBB: 8, 'BBB+': 9, 'A-': 10, A: 11, 'A+': 12, 'AA-': 13, AA: 14, 'AA+': 15, AAA: 16,
};
// Scale values across the options to [50,100] (best=100) so every option still shows
// some area — the radar reads as a relative comparison, not pass/fail.
function scaleRel(vals: number[], higherBetter: boolean): number[] {
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  return vals.map((v) => {
    if (max === min) return 100;
    const t = higherBetter ? (v - min) / (max - min) : (max - v) / (max - min);
    return Math.round(50 + 50 * t);
  });
}

// 3-option comparison across the five axes a PM weighs (MP 4.0 · F3). Each axis is
// normalised across the three options; outer = better on every axis.
function OptionsRadar({ options }: { options: RebalOption[] }) {
  const { data, series } = useMemo(() => {
    const varRed = scaleRel(options.map((o) => num(o.var_reduction_pct)), true);
    const rating = scaleRel(options.map((o) => RATING_NOTCH[String(o.avg_rating_after)] ?? 7), true);
    const turn = scaleRel(options.map((o) => num(o.turnover_pct)), false);
    const te = scaleRel(options.map((o) => num(o.te_bps)), false);
    const conc = scaleRel(options.map((o) => num(o.single_name_conc_after_pct)), false);
    const axisRow = (axis: string, scores: number[]) => {
      const row: Record<string, string | number> = { axis };
      options.forEach((o, i) => (row[`o${num(o.option_id)}`] = scores[i]));
      return row;
    };
    return {
      data: [
        axisRow('VaR ↓', varRed),
        axisRow('Rating ↑', rating),
        axisRow('Low turnover', turn),
        axisRow('Tight TE', te),
        axisRow('Diversified', conc),
      ],
      series: options.map<RadarSeries>((o) => ({ key: `o${num(o.option_id)}`, label: String(o.option_name) })),
    };
  }, [options]);

  return (
    <Card>
      <CardHeader className="pb-1">
        <CardTitle className="text-base">Option comparison</CardTitle>
        <p className="text-xs text-muted-foreground">
          Each axis normalised across the three options — further out is better.
        </p>
      </CardHeader>
      <CardContent>
        <Radar data={data} angleKey="axis" series={series} height={320} />
      </CardContent>
    </Card>
  );
}

type RebalOption = QueryRegistry['rebalance_options']['result'][number];
type BasketRow = QueryRegistry['rebalance_peer_basket']['result'][number];
type StressRow = QueryRegistry['rebalance_stress']['result'][number];

function OptionDetail({
  option,
  basket,
  basketLoading,
  stress,
  stressLoading,
}: {
  option: RebalOption;
  basket: BasketRow[];
  basketLoading: boolean;
  stress: StressRow[];
  stressLoading: boolean;
}) {
  const solved = truthy(option.is_solved);
  const points = String(option.talking_points).split(' ||| ').filter(Boolean);

  return (
    <Card className={cn(solved && 'border-primary/40')}>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          {option.option_name}
          {truthy(option.is_recommended) && <BadgeCheck className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />}
        </CardTitle>
        <p className="text-sm text-muted-foreground">{option.objective}</p>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* comparable metrics */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <Metric4 label="BA weight" value={`${f2(option.ba_weight_before)}% → ${f2(option.ba_weight_after)}%`} />
          <Metric4 label="VaR reduction" value={`${num(option.var_reduction_pct)}%`} accent="text-emerald-600 dark:text-emerald-400" />
          <Metric4 label="Single-name conc." value={`${f2(option.single_name_conc_after_pct)}%`} />
          <Metric4 label="Avg rating" value={String(option.avg_rating_after)} />
          <Metric4 label="Tracking error" value={`${f1(option.te_bps)}bps`} />
          <Metric4 label="Turnover" value={`${f1(option.turnover_pct)}%`} />
        </div>

        {/* structure + idiosyncratic risk */}
        <div className="rounded-lg border border-border bg-muted/40 p-3">
          <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">Structure</p>
          <p className="mt-1 text-sm text-foreground">{option.structure}</p>
          <p className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
            <TrendingDown className="h-3.5 w-3.5" /> Idiosyncratic risk: {option.idiosyncratic_risk}
          </p>
        </div>

        {/* talking points */}
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">PM talking points</p>
          <ul className="mt-1.5 space-y-1.5">
            {points.map((p, i) => (
              <li key={i} className="flex gap-2 text-sm text-foreground">
                <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-primary/60" />
                <span className="italic">&ldquo;{p}&rdquo;</span>
              </li>
            ))}
          </ul>
        </div>

        {/* solved: active-weight bars (replace BA) + stress tornado */}
        {solved && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div>
              <p className="mb-1.5 text-xs font-medium uppercase tracking-wider text-muted-foreground">
                Active weights — sell BA, buy the higher-rated peer basket
              </p>
              {basketLoading ? (
                <Skeleton className="h-48 w-full" />
              ) : (
                <DivergingBars
                  data={[
                    { label: 'BA · sell', value: -2.5, flagged: true },
                    ...basket.map((b) => ({ label: `${b.ticker} · ${b.credit_rating}`, value: num(b.weight_pct) })),
                  ]}
                  valueFmt={(v) => `${v > 0 ? '+' : ''}${v.toFixed(2)}%`}
                  height={Math.max(180, (basket.length + 1) * 34)}
                />
              )}
            </div>
            <div>
              <p className="mb-1.5 text-xs font-medium uppercase tracking-wider text-muted-foreground">
                Stress — rotation’s edge over holding BA (relative return, pp)
              </p>
              {stressLoading ? (
                <Skeleton className="h-48 w-full" />
              ) : (
                <DivergingBars
                  data={stress.map((s) => ({
                    label: String(s.scenario).replace(/_/g, ' '),
                    value: num(s.improvement_pp),
                    flagged: truthy(s.is_worst_case),
                  }))}
                  valueFmt={(v) => `${v > 0 ? '+' : ''}${v.toFixed(1)}pp`}
                  height={Math.max(180, stress.length * 40)}
                />
              )}
            </div>
          </div>
        )}
        {!solved && (
          <p className="rounded-md bg-muted/50 p-2.5 text-xs text-muted-foreground">
            Decision card — metrics are computed from the same starting book (BA energy beta for the hedge sizing; the
            quality-ladder reallocation). Select the recommended peer-rotation option to see the live optimizer solve.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function Metric4({ label, value, accent }: { label: string; value: string; accent?: string }) {
  return (
    <div>
      <p className="text-[11px] uppercase tracking-wider text-muted-foreground">{label}</p>
      <p className={cn('text-sm font-semibold tabular-nums text-foreground', accent)}>{value}</p>
    </div>
  );
}

// ── Construct the trade — the optimizer actually builds the picked rebalance ──────
// Restores the Define → Constrain → Solve → Validate → Explain agent flow, but pointed
// at the SELECTED rebalance option (not the old index-replication problem).
const CONSTRUCT_STEPS = [
  { key: 'define', name: 'Define', icon: Target },
  { key: 'constrain', name: 'Constrain', icon: ShieldCheck },
  { key: 'solve', name: 'Solve', icon: Boxes },
  { key: 'validate', name: 'Validate', icon: FlaskConical },
  { key: 'explain', name: 'Explain', icon: MessageSquareText },
] as const;

function ConstructTrade({
  option,
  basket,
  basketLoading,
  stress,
  stressLoading,
}: {
  option: RebalOption | undefined;
  basket: BasketRow[];
  basketLoading: boolean;
  stress: StressRow[];
  stressLoading: boolean;
}) {
  const [step, setStep] = useState(0);
  const [running, setRunning] = useState(false);

  function run(fromStep = 1) {
    setRunning(true);
    setStep(fromStep - 1);
    CONSTRUCT_STEPS.map((_, i) => i + 1)
      .filter((s) => s >= fromStep)
      .forEach((s, i) =>
        setTimeout(() => {
          setStep(s);
          if (s === CONSTRUCT_STEPS.length) setRunning(false);
        }, (i + 1) * 800),
      );
  }

  if (!option) return <Skeleton className="mt-4 h-64 w-full rounded-xl" />;
  const solved = truthy(option.is_solved);

  return (
    <div className="mt-4 grid grid-cols-1 gap-6 lg:grid-cols-3">
      <div className="space-y-3 lg:col-span-2">
        {/* Run header */}
        <Card>
          <CardContent className="flex flex-wrap items-center justify-between gap-3 p-5">
            <div>
              <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">Constructing</p>
              <p className="mt-0.5 text-sm font-semibold text-foreground">{option.option_name}</p>
              <p className="text-xs text-muted-foreground">{option.objective}</p>
            </div>
            <Button onClick={() => run(1)} disabled={running}>
              {running ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : <Play className="mr-1.5 h-4 w-4" />}
              {step === 0 ? 'Run construction' : running ? 'Running…' : 'Re-run'}
            </Button>
          </CardContent>
        </Card>

        {CONSTRUCT_STEPS.map((s, i) => (
          <ConstructStepCard
            key={s.key}
            index={i + 1}
            step={s}
            active={step >= i + 1}
            running={running && step === i}
            option={option}
            solved={solved}
            basket={basket}
            basketLoading={basketLoading}
            stress={stress}
            stressLoading={stressLoading}
          />
        ))}
      </div>

      <div className="lg:col-span-1">
        <ConstructOnePager option={option} done={step >= CONSTRUCT_STEPS.length} />
      </div>
    </div>
  );
}

function ConstructStepCard({
  index,
  step,
  active,
  running,
  option,
  solved,
  basket,
  basketLoading,
  stress,
  stressLoading,
}: {
  index: number;
  step: (typeof CONSTRUCT_STEPS)[number];
  active: boolean;
  running: boolean;
  option: RebalOption;
  solved: boolean;
  basket: BasketRow[];
  basketLoading: boolean;
  stress: StressRow[];
  stressLoading: boolean;
}) {
  const SIcon = step.icon;
  return (
    <Card className={cn('transition-all', active ? 'border-primary/30' : 'opacity-50')}>
      <CardHeader className="flex-row items-center gap-3 space-y-0 pb-3">
        <div className={cn('flex h-8 w-8 items-center justify-center rounded-full', active ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground')}>
          {running ? <Loader2 className="h-4 w-4 animate-spin" /> : active ? <CheckCircle2 className="h-4 w-4" /> : <SIcon className="h-4 w-4" />}
        </div>
        <CardTitle className="text-base">
          Step {index} — {step.name}
        </CardTitle>
      </CardHeader>
      {active && (
        <CardContent>
          {step.key === 'define' && (
            <div className="space-y-2 text-sm text-muted-foreground">
              <p>
                Parsed objective: <span className="font-medium text-foreground">{option.objective}</span>
              </p>
              <ul className="space-y-1">
                <li>• Starting book: Boeing (BA) held at {f2(option.ba_weight_before)}% — target {f2(option.ba_weight_after)}%</li>
                <li>• Universe: governed IG industrials bond universe</li>
                <li>• 4 constraints identified, conflict-checked — no infeasibility detected</li>
              </ul>
            </div>
          )}
          {step.key === 'constrain' && (
            <div className="space-y-2">
              <p className="text-sm text-muted-foreground">Constraints bound to governed Unity Catalog inputs:</p>
              {REBALANCE_CONSTRAINTS.map((c) => (
                <div key={c} className="flex items-start gap-2 text-sm">
                  <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
                  <span className="text-foreground">{c}</span>
                </div>
              ))}
              <div className="flex flex-wrap gap-1.5 pt-1">
                {['fi_demo.dim_issuer', 'fi_demo.silver_issuer_spread_daily', 'fi_demo.gold_rebalance_options'].map((t) => (
                  <Badge key={t} variant="outline" className="font-mono text-[10px]">
                    <ShieldCheck className="mr-1 h-3 w-3 text-emerald-600 dark:text-emerald-400" /> {t}
                  </Badge>
                ))}
              </div>
            </div>
          )}
          {step.key === 'solve' && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                <Metric4 label="BA weight" value={`${f2(option.ba_weight_before)}% → ${f2(option.ba_weight_after)}%`} />
                <Metric4 label="VaR ↓" value={`${num(option.var_reduction_pct)}%`} accent="text-emerald-600 dark:text-emerald-400" />
                <Metric4 label="Avg rating" value={String(option.avg_rating_after)} />
                <Metric4 label="Tracking error" value={`${f1(option.te_bps)}bps`} />
                <Metric4 label="Turnover" value={`${f1(option.turnover_pct)}%`} />
              </div>
              {solved ? (
                <div>
                  <p className="mb-1.5 text-xs font-medium uppercase tracking-wider text-muted-foreground">
                    Optimizer build — sell BA, buy the higher-rated peer basket
                  </p>
                  {basketLoading ? (
                    <Skeleton className="h-48 w-full" />
                  ) : (
                    <DivergingBars
                      data={[
                        { label: 'BA · sell', value: -2.5, flagged: true },
                        ...basket.map((b) => ({ label: `${b.ticker} · ${b.credit_rating}`, value: num(b.weight_pct) })),
                      ]}
                      valueFmt={(v) => `${v > 0 ? '+' : ''}${v.toFixed(2)}%`}
                      height={Math.max(180, (basket.length + 1) * 34)}
                    />
                  )}
                </div>
              ) : (
                <div className="rounded-lg border border-border bg-muted/40 p-3">
                  <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">Structure</p>
                  <p className="mt-1 text-sm text-foreground">{option.structure}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Decision card — select the recommended peer-rotation option to run the full optimizer build.
                  </p>
                </div>
              )}
            </div>
          )}
          {step.key === 'validate' && (
            <div className="space-y-2">
              <p className="text-sm text-muted-foreground">Validated against prior stress scenarios (relative to holding BA):</p>
              {stressLoading ? (
                <Skeleton className="h-44 w-full" />
              ) : (
                <DivergingBars
                  data={stress.map((s) => ({
                    label: String(s.scenario).replace(/_/g, ' '),
                    value: num(s.improvement_pp),
                    flagged: truthy(s.is_worst_case),
                  }))}
                  valueFmt={(v) => `${v > 0 ? '+' : ''}${v.toFixed(1)}pp`}
                  height={Math.max(160, stress.length * 40)}
                />
              )}
              <p className="rounded-md bg-muted/50 p-2 text-xs text-muted-foreground">
                Rotation outperforms holding Boeing across every scenario; worst case flagged.
              </p>
            </div>
          )}
          {step.key === 'explain' && (
            <div className="space-y-2.5 text-sm leading-relaxed text-foreground">
              <p>
                The optimizer builds {option.option_name.toLowerCase()} from the same starting book, taking Boeing from{' '}
                {f2(option.ba_weight_before)}% to {f2(option.ba_weight_after)}% — cutting issuer VaR by{' '}
                {num(option.var_reduction_pct)}% and lifting the weighted rating to {String(option.avg_rating_after)}, within a{' '}
                {f1(option.turnover_pct)}% turnover budget and {f1(option.te_bps)}bps tracking error.
              </p>
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">PM talking points</p>
                <ul className="mt-1.5 space-y-1.5">
                  {String(option.talking_points)
                    .split(' ||| ')
                    .filter(Boolean)
                    .map((p, i) => (
                      <li key={i} className="flex gap-2">
                        <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-primary/60" />
                        <span className="italic text-foreground">&ldquo;{p}&rdquo;</span>
                      </li>
                    ))}
                </ul>
              </div>
            </div>
          )}
        </CardContent>
      )}
    </Card>
  );
}

// The full Boeing arc, told as a client-facing summary: breach → why → forward
// signal → decision → validation. Woven from the picked option's solved numbers.
function buildNarrative(option: RebalOption): string[] {
  return [
    `On 2026-06-03, Boeing (BA) was downgraded BBB-→BB+, moving ${f2(option.ba_weight_before)}% of the Active Duration IG sleeve to sub-investment-grade and breaching the portfolio's IG-only mandate.`,
    `Alternative-data signals — air-travel demand, supplier-credit and shipping activity, and frontline safety sentiment — had been weakening for roughly 46 days before the downgrade. The widening credit spread and deteriorating covenant headroom confirmed the impairment across the financials, management tone, and market price.`,
    `To restore compliance and de-risk the position, we rebalanced into ${option.option_name.toLowerCase()} (${option.objective}), taking Boeing from ${f2(option.ba_weight_before)}% to ${f2(option.ba_weight_after)}%.`,
    `The trade lifts the weighted credit rating to ${option.avg_rating_after} and reduces issuer VaR by ${num(option.var_reduction_pct)}%, within a ${f1(option.turnover_pct)}% turnover budget and ${f1(option.te_bps)}bps tracking error. It was stress-tested to outperform holding Boeing across the 2020 COVID and 2022 rate-shock scenarios.`,
  ];
}

function ConstructOnePager({ option, done }: { option: RebalOption; done: boolean }) {
  const narrative = buildNarrative(option);
  const checks = [
    { label: 'Weighted rating ≥ A-', ok: /^A/.test(String(option.avg_rating_after)), detail: String(option.avg_rating_after) },
    { label: 'Issuer VaR reduced', ok: num(option.var_reduction_pct) > 0, detail: `${num(option.var_reduction_pct)}%` },
    { label: 'Tracking error in budget', ok: num(option.te_bps) < 50, detail: `${f1(option.te_bps)}bps` },
    { label: 'Boeing trimmed', ok: num(option.ba_weight_after) < num(option.ba_weight_before), detail: `${f2(option.ba_weight_after)}%` },
  ];
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base">Client one-pager</CardTitle>
        <p className="text-xs text-muted-foreground">{option.option_name} — Boeing rebalance</p>
      </CardHeader>
      <CardContent className="space-y-4">
        {!done ? (
          <p className="text-sm text-muted-foreground">Run the construction to generate the client-ready summary.</p>
        ) : (
          <>
            <div>
              <p className="mb-1 text-xs font-medium uppercase tracking-wider text-muted-foreground">Summary</p>
              <div className="space-y-2 text-xs leading-relaxed text-muted-foreground">
                {narrative.map((p, i) => (
                  <p key={i}>{p}</p>
                ))}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Metric4 label="BA after" value={`${f2(option.ba_weight_after)}%`} />
              <Metric4 label="VaR ↓" value={`${num(option.var_reduction_pct)}%`} accent="text-emerald-600 dark:text-emerald-400" />
              <Metric4 label="Avg rating" value={String(option.avg_rating_after)} />
              <Metric4 label="Turnover" value={`${f1(option.turnover_pct)}%`} />
            </div>
            <div className="space-y-1.5">
              {checks.map((c) => (
                <div key={c.label} className="flex items-center gap-2 text-sm">
                  {c.ok ? <CheckCircle2 className="h-4 w-4 text-emerald-500" /> : <Circle className="h-4 w-4 text-muted-foreground" />}
                  <span className="flex-1 text-foreground">{c.label}</span>
                  <span className="text-xs text-muted-foreground">{c.detail}</span>
                </div>
              ))}
            </div>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                className="flex-1"
                onClick={() =>
                  exportOnePagerPdf({
                    title: 'Boeing Rebalance — Client One-Pager',
                    subtitle: option.option_name,
                    narrative,
                    metrics: [
                      { label: 'BA after', value: `${f2(option.ba_weight_after)}%` },
                      { label: 'VaR reduction', value: `${num(option.var_reduction_pct)}%` },
                      { label: 'Avg rating', value: String(option.avg_rating_after) },
                      { label: 'Turnover', value: `${f1(option.turnover_pct)}%` },
                    ],
                    checks: checks.map((c) => ({ label: c.label, detail: c.detail, ok: c.ok })),
                    points: String(option.talking_points).split(' ||| ').filter(Boolean),
                    fileName: 'boeing-rebalance-one-pager.pdf',
                  })
                }
              >
                <Download className="mr-1.5 h-4 w-4" /> Download PDF
              </Button>
              <Button variant="outline" size="sm" className="flex-1">
                <Send className="mr-1.5 h-4 w-4" /> Send to PM
              </Button>
            </div>
            <p className="text-[11px] text-muted-foreground">Governed, citable output — every input carries Unity Catalog lineage.</p>
          </>
        )}
      </CardContent>
    </Card>
  );
}
