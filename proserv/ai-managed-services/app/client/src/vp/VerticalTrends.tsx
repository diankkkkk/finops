/**
 * Delivery VP — vertical trend dashboards (PatternIQ-style ops snapshot).
 *
 * Live data: /api/charts/vertical_weekly (gold_incident_daily rolled up per
 * practice per full week). Three blocks:
 *   1. Vertical performance tiles — one per vertical: status pill, 4 mini
 *      KPIs with last-N vs prior-N week deltas (N, the flat band and the verdict thresholds come from the rules registry), and a sparkline.
 *   2. Vertical trends chart — one line per vertical, metric toggle chips.
 *   (The period-comparison table was removed — it repeated the tiles.)
 *   Each tile and the chart carry an Ask Genie button (AskGenieButton).
 */
import { useEffect, useMemo, useState } from 'react';
import { LineChart } from '@databricks/appkit-ui/react';
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react';
import { titleCase } from '@/lib/titleCase';
import { useRules } from '@/lib/useInsights';
import { AskGenieButton } from '@/chat/AskGenieButton';

type Row = {
  practice: string;
  week: string;
  incidents: number;
  breach_pct: number;
  fcr_pct: number;
  handoffs_per_incident: number;
  mttr_hours: number;
  mistriage_pct: number;
  open_backlog: number;
  credits_usd: number;
};

type MetricKey =
  | 'incidents'
  | 'breach_pct'
  | 'fcr_pct'
  | 'handoffs_per_incident'
  | 'mttr_hours'
  | 'credits_usd';

type Metric = {
  key: MetricKey;
  label: string;
  short: string;
  /** 'up' → higher is better, 'down' → lower is better, 'neutral' → demand. */
  better: 'up' | 'down' | 'neutral';
  fmt: (n: number) => string;
  /** Delta formatter for (recent − prior). */
  dfmt: (d: number, prior: number) => string;
  /** Aggregate over a window of weeks. */
  agg: 'sum' | 'avg';
};

const pct = (d: number, prior: number) =>
  prior ? `${d >= 0 ? '+' : '−'}${Math.abs((100 * d) / prior).toFixed(0)}%` : '—';
const pts = (d: number) => `${d >= 0 ? '+' : '−'}${Math.abs(d).toFixed(1)} pts`;

const METRICS: Metric[] = [
  { key: 'incidents', label: 'Incident volume', short: 'Incidents / wk', better: 'neutral', fmt: (n) => Math.round(n).toLocaleString(), dfmt: pct, agg: 'avg' },
  { key: 'breach_pct', label: 'SLA breach rate', short: 'SLA breach', better: 'down', fmt: (n) => `${n.toFixed(1)}%`, dfmt: (d) => pts(d), agg: 'avg' },
  { key: 'fcr_pct', label: 'First-contact resolution', short: 'FCR', better: 'up', fmt: (n) => `${n.toFixed(1)}%`, dfmt: (d) => pts(d), agg: 'avg' },
  { key: 'handoffs_per_incident', label: 'Handoffs per incident', short: 'Handoffs / inc', better: 'down', fmt: (n) => n.toFixed(2), dfmt: (d) => `${d >= 0 ? '+' : '−'}${Math.abs(d).toFixed(2)}`, agg: 'avg' },
  { key: 'mttr_hours', label: 'Mean time to resolve', short: 'MTTR', better: 'down', fmt: (n) => `${n.toFixed(1)}h`, dfmt: (d) => `${d >= 0 ? '+' : '−'}${Math.abs(d).toFixed(1)}h`, agg: 'avg' },
  { key: 'credits_usd', label: 'Service credits', short: 'Credits', better: 'down', fmt: (n) => `$${n >= 1e6 ? (n / 1e6).toFixed(2) + 'M' : (n / 1e3).toFixed(0) + 'K'}`, dfmt: pct, agg: 'sum' },
];

const VERTICAL_COLORS: Record<string, string> = {
  'Financial Services': '#F26B6B',
  'Healthcare & Life Sciences': '#A78BFA',
  Manufacturing: '#3FBF8C',
  'Retail & Consumer': '#5ADBFF',
};
const colorFor = (v: string, i: number) =>
  VERTICAL_COLORS[v] ?? ['#FE9000', '#FFDD4A', '#8FB2FF'][i % 3];

/** Trend-verdict parameters — all from config/detection_rules.csv (gold_detection_rules). */
type TrendParams = { window: number; flatRelPct: number; deterioratingMin: number };

function useVerticalWeekly() {
  const [rows, setRows] = useState<Row[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    fetch('/api/charts/vertical_weekly')
      .then(async (r) => {
        const b = await r.json();
        if (!r.ok) throw new Error(b?.error ?? `HTTP ${r.status}`);
        return (b.data ?? []) as Row[];
      })
      .then((d) => alive && setRows(d))
      .catch((e) => alive && setError(String(e?.message ?? e)));
    return () => {
      alive = false;
    };
  }, []);

  // Per-vertical series, trimmed of the ramp-up first week and the most
  // recent week (its incidents haven't all resolved yet, which inflates FCR).
  const byVertical = useMemo(() => {
    const m = new Map<string, Row[]>();
    for (const r of rows) {
      const arr = m.get(r.practice) ?? [];
      arr.push(r);
      m.set(r.practice, arr);
    }
    for (const [k, arr] of m) {
      arr.sort((a, b) => a.week.localeCompare(b.week));
      m.set(k, arr.length > 4 ? arr.slice(1, -1) : arr);
    }
    return m;
  }, [rows]);

  return { byVertical, error, loading: !rows.length && !error };
}

function windowAgg(series: Row[], m: Metric, from: number, to: number): number {
  // Missing weeks/values are skipped, not counted as 0; NaN = no data.
  const xs = series
    .slice(Math.max(0, from), Math.max(0, to))
    .map((r) => (r[m.key] == null ? NaN : Number(r[m.key])))
    .filter((x) => Number.isFinite(x));
  if (!xs.length) return NaN;
  const s = xs.reduce((a, b) => a + b, 0);
  return m.agg === 'sum' ? s : s / xs.length;
}

function compare(series: Row[], m: Metric, P: TrendParams) {
  const n = series.length;
  const recent = windowAgg(series, m, n - P.window, n);
  const prior = windowAgg(series, m, n - 2 * P.window, n - P.window);
  const d = recent - prior;
  const noData = !Number.isFinite(d);
  const rel = prior ? Math.abs(d / prior) : 0;
  const tone: 'better' | 'worse' | 'flat' =
    noData || m.better === 'neutral' || rel < P.flatRelPct / 100 ? 'flat' : (m.better === 'up' ? d > 0 : d < 0) ? 'better' : 'worse';
  return { recent, prior, d, tone };
}

const TONE_TEXT = {
  better: 'text-[var(--success-subtle-foreground)]',
  worse: 'text-[var(--severity-danger)]',
  flat: 'text-muted-foreground',
} as const;

function DeltaIcon({ d, tone }: { d: number; tone: 'better' | 'worse' | 'flat' }) {
  const cls = `size-3 ${TONE_TEXT[tone]}`;
  if (Math.abs(d) < 1e-9) return <Minus className={cls} />;
  return d > 0 ? <ArrowUpRight className={cls} /> : <ArrowDownRight className={cls} />;
}

function verticalStatus(series: Row[], P: TrendParams) {
  const quality = METRICS.filter((m) => m.better !== 'neutral').map((m) => compare(series, m, P).tone);
  const worse = quality.filter((t) => t === 'worse').length;
  const better = quality.filter((t) => t === 'better').length;
  if (worse >= P.deterioratingMin) return { label: 'DETERIORATING', cls: 'bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]' };
  if (worse > better) return { label: 'WATCH', cls: 'bg-[var(--warning-subtle)] text-[var(--warning-subtle-foreground)]' };
  if (better > worse) return { label: 'IMPROVING', cls: 'bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]' };
  return { label: 'STABLE', cls: 'bg-muted text-muted-foreground' };
}

function Sparkline({ values, color, height = 40 }: { values: number[]; color: string; height?: number }) {
  if (values.length < 2) return null;
  const w = 100;
  const max = Math.max(...values);
  const min = Math.min(...values);
  const span = max - min || 1;
  const pts = values.map((v, i) => [(i / (values.length - 1)) * w, height - 4 - ((v - min) / span) * (height - 8)]);
  const d = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const area = `${d} L${w},${height} L0,${height} Z`;
  const [lx, ly] = pts[pts.length - 1];
  return (
    <svg viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none" className="w-full" style={{ height }}>
      <path d={area} fill={color} opacity={0.12} />
      <path d={d} fill="none" stroke={color} strokeWidth={1.6} vectorEffect="non-scaling-stroke" />
      <circle cx={lx} cy={ly} r={2.2} fill={color} />
    </svg>
  );
}

export function VerticalTrends() {
  const { byVertical, error, loading } = useVerticalWeekly();
  const verticals = useMemo(() => [...byVertical.keys()].sort(), [byVertical]);
  const [metric, setMetric] = useState<MetricKey>('breach_pct');
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const m = METRICS.find((x) => x.key === metric)!;
  const rules = useRules();

  const chartData = useMemo(() => {
    const weeks = new Map<string, Record<string, number | string | null>>();
    for (const v of verticals) {
      for (const r of byVertical.get(v) ?? []) {
        const row = weeks.get(r.week) ?? { week: r.week.slice(5) };
        row[v] = r[metric] == null ? null : Number(r[metric]); // gap, not a fake 0
        weeks.set(r.week, row);
      }
    }
    return [...weeks.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([, r]) => r);
  }, [byVertical, verticals, metric]);

  if (error) {
    return (
      <div className="rounded-xl border border-border bg-card p-4 text-sm text-muted-foreground">
        Vertical trends unavailable: {error}
      </div>
    );
  }
  const P: TrendParams | null = rules
    ? {
        window: Number(rules.trend_window_weeks),
        flatRelPct: Number(rules.trend_flat_rel_change_pct),
        deterioratingMin: Number(rules.trend_deteriorating_min_metrics),
      }
    : null;
  if (loading || !P) {
    return (
      <div className="rounded-xl border border-border bg-card p-6 text-sm text-muted-foreground">
        Loading vertical trends…
      </div>
    );
  }

  const anySeries = byVertical.get(verticals[0]) ?? [];
  const nWeeks = anySeries.length;
  const range = nWeeks ? `${anySeries[0].week} → ${anySeries[nWeeks - 1].week}` : '';
  const shown = verticals.filter((v) => !hidden.has(v));

  return (
    <div className="space-y-4">
      {/* 1 · Vertical performance tiles */}
      <div>
        <SectionLabel eyebrow={`Last ${P.window} weeks vs prior ${P.window}`} title="Vertical performance" />
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4">
          {verticals.map((v, i) => {
            const s = byVertical.get(v) ?? [];
            const st = verticalStatus(s, P);
            const color = colorFor(v, i);
            const tiles = METRICS.filter((x) => ['incidents', 'breach_pct', 'fcr_pct', 'handoffs_per_incident'].includes(x.key));
            const credits = compare(s, METRICS[5], P);
            return (
              <div key={v} className="rounded-xl border border-border bg-card p-4 flex flex-col gap-3" style={{ borderTop: `3px solid ${color}` }}>
                <div className="flex items-start justify-between gap-2">
                  <div className="text-sm font-semibold text-foreground leading-snug mr-auto">{v}</div>
                  <span className={`px-2 py-0.5 rounded text-[9px] font-semibold uppercase tracking-[0.12em] shrink-0 ${st.cls}`}>
                    {st.label}
                  </span>
                  <AskGenieButton
                    size="sm"
                    question={`How is the ${v} vertical performing? Last ${P.window} weeks vs prior ${P.window} (status ${st.label.toLowerCase()}): ${[...tiles, METRICS[5]]
                      .map((x) => {
                        const c = compare(s, x, P);
                        return `${x.label} ${Number.isFinite(c.recent) ? x.fmt(c.recent) : 'n/a'} (${Number.isFinite(c.d) ? x.dfmt(c.d, c.prior) : 'no data'})`;
                      })
                      .join('; ')}. Which clients are driving this and what should we do?`}
                    context={`persona=delivery_vp; genie_space=portfolio; vertical (practice) = "${v}"; window = last ${P.window} complete weeks vs the prior ${P.window} (${range}); source = gold_incident_daily aggregated by practice and week; metrics = incidents, breach_pct, fcr_pct, handoffs_per_incident, mttr_hours, credits_usd. Use query_data space=portfolio for the per-client breakdown inside "${v}" over the same window.`}
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {tiles.map((x) => {
                    const c = compare(s, x, P);
                    return (
                      <div key={x.key} className="rounded-lg border border-border bg-background/60 px-2.5 py-2">
                        <div className="text-[9px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">{x.short}</div>
                        <div className="text-xl font-semibold tracking-tight text-foreground tabular-nums">{Number.isFinite(c.recent) ? x.fmt(c.recent) : '—'}</div>
                        <div className={`flex items-center gap-0.5 text-[10px] font-medium tabular-nums ${TONE_TEXT[c.tone]}`}>
                          <DeltaIcon d={c.d} tone={c.tone} />
                          {Number.isFinite(c.d) ? x.dfmt(c.d, c.prior) : 'no data'}
                        </div>
                      </div>
                    );
                  })}
                </div>
                <div>
                  <div className="flex items-center justify-between text-[10px] text-muted-foreground mb-1">
                    <span className="uppercase tracking-[0.12em] font-semibold">SLA breach · weekly</span>
                    <span className="tabular-nums">{nWeeks} wks</span>
                  </div>
                  <Sparkline values={s.filter((r) => r.breach_pct != null).map((r) => Number(r.breach_pct))} color={color} />
                </div>
                <div className="flex items-center justify-between text-xs border-t border-border pt-2">
                  <span className="text-muted-foreground">Credits · last {P.window} wks</span>
                  <span className={`font-semibold tabular-nums ${TONE_TEXT[credits.tone]}`}>
                    {Number.isFinite(credits.recent) ? METRICS[5].fmt(credits.recent) : '—'} <span className="font-normal">({Number.isFinite(credits.d) ? METRICS[5].dfmt(credits.d, credits.prior) : 'no data'})</span>
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 2 · Trend chart */}
      <div className="rounded-xl border border-border bg-card p-4 sm:p-5">
        <div className="flex items-start justify-between gap-3 flex-wrap mb-3">
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
              Trends · {nWeeks} weeks · {range}
            </div>
            <div className="flex items-center gap-2">
              <div className="text-base font-semibold text-foreground">{m.label} by vertical</div>
              <AskGenieButton
                size="sm"
                question={`Explain the weekly trend in ${m.label.toLowerCase()} by vertical from ${range} (${shown
                  .map((v) => {
                    const c = compare(byVertical.get(v) ?? [], m, P);
                    return `${v} ${Number.isFinite(c.recent) ? m.fmt(c.recent) : 'n/a'}, ${Number.isFinite(c.d) ? m.dfmt(c.d, c.prior) : 'no data'} vs prior ${P.window} wks`;
                  })
                  .join('; ')}). Which vertical is diverging, and which clients account for it?`}
                context={`persona=delivery_vp; genie_space=portfolio; metric=${m.key} (${m.label}); verticals=${shown.join(' | ')}; weeks=${range}; comparison = last ${P.window} complete weeks vs prior ${P.window}; source = gold_incident_daily by practice and week. Use query_data space=portfolio for the weekly series / per-client split of ${m.key}.`}
              />
            </div>
          </div>
          <div className="flex items-center gap-1.5 flex-wrap">
            {METRICS.map((x) => (
              <button
                key={x.key}
                onClick={() => setMetric(x.key)}
                className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition-colors ${x.key === metric ? 'bg-foreground text-background' : 'border border-border text-muted-foreground hover:text-foreground'}`}
              >
                {x.short}
              </button>
            ))}
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap mb-2">
          <span className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground mr-1">Click to toggle</span>
          {verticals.map((v, i) => {
            const off = hidden.has(v);
            return (
              <button
                key={v}
                onClick={() =>
                  setHidden((h) => {
                    const n = new Set(h);
                    if (n.has(v)) n.delete(v);
                    else if (n.size < verticals.length - 1) n.add(v);
                    return n;
                  })
                }
                className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border text-[11px] transition-opacity ${off ? 'opacity-40 border-border' : 'border-border'}`}
              >
                <span className="size-2 rounded-full" style={{ background: colorFor(v, i) }} />
                {v}
              </button>
            );
          })}
        </div>
        <LineChart
          key={`${metric}-${shown.join('|')}`}
          data={chartData}
          xKey="week"
          yKey={shown}
          colors={shown.map((v) => colorFor(v, verticals.indexOf(v)))}
          height={300}
          showLegend={false}
          smooth
        />
      </div>

    </div>
  );
}

function SectionLabel({ eyebrow, title }: { eyebrow: string; title: string }) {
  return (
    <div className="mb-2">
      <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">{eyebrow}</div>
      <div className="text-base font-semibold text-foreground">{titleCase(title)}</div>
    </div>
  );
}
