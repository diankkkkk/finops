import { useState } from 'react';
import { useNavigate } from 'react-router';
import {
  useAnalyticsQuery,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  LineChart,
  AreaChart,
} from '@databricks/appkit-ui/react';
import {
  Users,
  Compass,
  ShieldAlert,
  TrendingUp,
  Calendar,
  SlidersHorizontal,
  Download,
  ChevronDown,
} from 'lucide-react';
import { useAdvisor } from '../../contexts/AdvisorContext';
import { fmtMoney, fmtPct, fmtSignedPct } from '../../lib/format';
import { CardSkeleton, EmptyState, TONE_CLASSES } from '../../components/relationship/RelationshipPrimitives';
import {
  pivotKpis,
  donutData,
  latestRow,
  LeadershipKpiCard,
  MetricSpark,
  DonutWithLegend,
  CoverageBar,
  AiInsightFooter,
  OutlookIndicatorList,
  type KpiRow,
} from '../../components/relationship/LeadershipPrimitives';

// Row shapes (mirror config/queries + appKitTypes.d.ts).
interface MetricsRow {
  meetings_held: number;
  meetings_delta: number;
  plans_delivered: number;
  plans_delta: number;
  nba_total: number;
  nba_delta: number;
  followup_sla_pct: number;
  followup_sla_delta: number;
  ai_insight: string;
}
type MixRow = { mix_label: string; mix_pct: number; sort_order: number };
interface DefenseRow {
  at_risk_total: number;
  high_risk: number;
  moderate_risk: number;
  watch: number;
  at_risk_delta: number;
  outreach_coverage: number;
  coverage_delta: number;
  unresolved_red_flags: number;
  held_away_converted: number;
  ai_insight: string;
}
interface GrowthRow {
  month: string;
  sort_order: number;
  wallet_share: number;
  pipe_highly_probable: number;
  pipe_probable: number;
  pipe_possible: number;
}
interface OutlookRow {
  indicator: string;
  status: string;
  sort_order: number;
}
interface LeaderRow {
  rank: number;
  advisor: string;
  productivity: number;
  opps_created: number;
  wallet_growth: number;
  pipeline_weighted: number;
  nba_completed: number;
}
interface RegionRow {
  region: string;
  wallet_growth: number;
  pipeline_weighted: number;
  trend: string;
}

// KPI card metadata: metric string (from leadership_kpis) → icon. Two cards
// carry a `route` so they drill into a rich detail page (D2); the rest stay static.
const KPI_ORDER: Array<{ metric: string; icon: typeof Users; route?: string }> = [
  { metric: 'Advisor Productivity', icon: Users, route: '/leadership/advisor-productivity' },
  { metric: 'Opportunities Created', icon: Compass, route: '/leadership/opportunities-created' },
  { metric: 'Wallet Share Growth', icon: TrendingUp, route: '/leadership/wallet-share-growth' },
  { metric: 'Attrition Coverage', icon: ShieldAlert, route: '/leadership/attrition-coverage' },
  { metric: 'Trust Opp. Conversion', icon: Compass, route: '/leadership/trust-opp-conversion' },
  { metric: 'Pipeline Forecast (90 Days)', icon: TrendingUp, route: '/leadership/pipeline-forecast' },
];

// Chart colors are passed straight to ECharts, which cannot resolve CSS `var()`
// tokens — so these must be literal hex. Values are chosen to read clearly on
// the dark navy card (no near-black navy, which disappears against the surface).
const MIX_COLORS = ['#6ba7c8', '#4f9fe0', '#4f8f96', '#d9bc84', '#8fa6b6'];
const DEFENSE_COLORS = { high: '#ef4444', moderate: '#f59e0b', watch: '#94a3b8' };
// Solid line/area colors (ECharts-safe). LINE_PRIMARY replaces `var(--primary)`.
const LINE_PRIMARY = '#6ba7c8';
const AREA_COLORS = ['#4f9fe0', '#6ba7c8', '#4f8f96'];
const FORECAST_COLORS = ['#6ba7c8', '#4f8f96', '#ef4444'];
const FORECAST_SERIES = [
  { key: 'commit', label: 'Commit', color: FORECAST_COLORS[0] },
  { key: 'best_case', label: 'Best Case', color: FORECAST_COLORS[1] },
  { key: 'downside', label: 'Downside', color: FORECAST_COLORS[2] },
];

// Header date-range presets. The underlying queries are not range-parameterized,
// so selecting a preset updates the displayed label (demo-realistic).
const DATE_RANGES = [
  { key: 'last14', label: 'May 1 – May 16, 2025' },
  { key: 'mtd', label: 'MTD (May 2025)' },
  { key: 'qtd', label: 'QTD (Q2 2025)' },
  { key: 'ytd', label: 'YTD (2025)' },
] as const;

/** Which analytics panels are visible (Filters popover toggles). */
type PanelKey = 'productivity' | 'growth' | 'defense' | 'regional';
const PANEL_LABELS: Record<PanelKey, string> = {
  productivity: 'Team Productivity',
  growth: 'Growth',
  defense: 'Risk',
  regional: 'Regional Comparison',
};

/** Serialize an array of flat row objects to a CSV string (RFC-4180 quoting). */
export function toCsv(rows: Array<Record<string, unknown>>): string {
  if (!rows.length) return '';
  const headers = Object.keys(rows[0]);
  const esc = (v: unknown) => {
    const s =
      v == null
        ? ''
        : typeof v === 'string'
          ? v
          : typeof v === 'number' || typeof v === 'boolean'
            ? String(v)
            : JSON.stringify(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const lines = [headers.join(',')];
  for (const row of rows) lines.push(headers.map((h) => esc(row[h])).join(','));
  return lines.join('\n');
}

/** Trigger a client-side download of `content` as `filename` (Blob + anchor). */
function downloadCsv(filename: string, content: string): void {
  const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export function LeadershipDashboardPage() {
  const { advisor, params: advisorParams } = useAdvisor();
  const navigate = useNavigate();

  // Header control state (client-side only).
  const [rangeKey, setRangeKey] = useState<(typeof DATE_RANGES)[number]['key']>('last14');
  const [rangeOpen, setRangeOpen] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [visiblePanels, setVisiblePanels] = useState<Record<PanelKey, boolean>>({
    productivity: true,
    growth: true,
    defense: true,
    regional: true,
  });
  const rangeLabel = DATE_RANGES.find((r) => r.key === rangeKey)?.label ?? DATE_RANGES[0].label;

  const { data: kpiData, loading: kpiLoading } = useAnalyticsQuery('leadership_kpis', advisorParams);
  const { data: metricsData, loading: metricsLoading } = useAnalyticsQuery(
    'leadership_activity_metrics',
    advisorParams
  );
  const { data: mixData } = useAnalyticsQuery('leadership_activity_mix', advisorParams);
  const { data: defenseData, loading: defenseLoading } = useAnalyticsQuery('leadership_defense', advisorParams);
  const { data: growthData, loading: growthLoading } = useAnalyticsQuery('leadership_growth', advisorParams);
  const { data: outlookData } = useAnalyticsQuery('leadership_outlook', advisorParams);
  const { data: leaderData, loading: leaderLoading } = useAnalyticsQuery('advisor_leaderboard');
  const { data: regionData, loading: regionLoading } = useAnalyticsQuery('regional_performance');

  const kpis = pivotKpis((kpiData ?? []) as KpiRow[]);
  const metrics = ((metricsData ?? []) as MetricsRow[])[0];
  const mix = (mixData ?? []) as MixRow[];
  const defense = ((defenseData ?? []) as DefenseRow[])[0];
  const growth = (growthData ?? []) as GrowthRow[];
  const outlook = (outlookData ?? []) as OutlookRow[];
  const leaders = (leaderData ?? []) as LeaderRow[];
  const regions = (regionData ?? []) as RegionRow[];
  const latestGrowth = latestRow(growth, 'sort_order');

  // Build a CSV of the visible KPI cards + advisor leaderboard and download it.
  const handleExport = () => {
    const kpiRows = KPI_ORDER.map(({ metric }) => kpis[metric])
      .filter((r): r is KpiRow => Boolean(r))
      .map((r) => ({ section: 'KPI', metric: r.metric, value: r.value, delta: r.delta, vs_target: r.vs_target }));
    const leaderRows = leaders.map((l) => ({
      section: 'Leaderboard',
      metric: `#${l.rank} ${l.advisor}`,
      value: String(l.productivity),
      delta: fmtPct(l.wallet_growth, 2),
      vs_target: `${l.opps_created} opps / ${l.nba_completed} NBA`,
    }));
    const csv = toCsv([...kpiRows, ...leaderRows]);
    const stamp = new Date().toISOString().slice(0, 10);
    downloadCsv(`leadership-dashboard-${advisor.advisorId}-${stamp}.csv`, csv);
  };

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl font-semibold text-foreground">Leadership Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Real-time view of advisor productivity and business performance.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {/* Date-range dropdown */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setRangeOpen((o) => !o);
                setFiltersOpen(false);
              }}
              className="flex items-center gap-1.5 text-xs text-muted-foreground border border-border rounded-md px-3 py-1.5 hover:bg-muted"
            >
              <Calendar size={13} /> {rangeLabel} <ChevronDown size={12} />
            </button>
            {rangeOpen && (
              <div className="absolute right-0 z-20 mt-1 w-52 rounded-md border border-border bg-card shadow-md p-1">
                {DATE_RANGES.map((r) => (
                  <button
                    key={r.key}
                    type="button"
                    onClick={() => {
                      setRangeKey(r.key);
                      setRangeOpen(false);
                    }}
                    className={`block w-full text-left text-xs px-2 py-1.5 rounded hover:bg-muted ${r.key === rangeKey ? 'text-primary font-semibold' : 'text-foreground'}`}
                  >
                    {r.label}
                  </button>
                ))}
                <p className="text-[10px] text-muted-foreground px-2 pt-1 pb-0.5">
                  Adjusts the reporting window label.
                </p>
              </div>
            )}
          </div>

          {/* Filters popover */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setFiltersOpen((o) => !o);
                setRangeOpen(false);
              }}
              className="flex items-center gap-1.5 text-xs text-muted-foreground border border-border rounded-md px-3 py-1.5 hover:bg-muted"
            >
              <SlidersHorizontal size={13} /> Filters
            </button>
            {filtersOpen && (
              <div className="absolute right-0 z-20 mt-1 w-56 rounded-md border border-border bg-card shadow-md p-3">
                <p className="text-[11px] font-semibold text-foreground mb-2">Show panels</p>
                <ul className="space-y-1.5">
                  {(Object.keys(PANEL_LABELS) as PanelKey[]).map((key) => (
                    <li key={key}>
                      <label className="flex items-center gap-2 text-xs text-foreground cursor-pointer">
                        <input
                          type="checkbox"
                          checked={visiblePanels[key]}
                          onChange={() => setVisiblePanels((p) => ({ ...p, [key]: !p[key] }))}
                          className="accent-primary"
                        />
                        {PANEL_LABELS[key]}
                      </label>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={handleExport}
            className="flex items-center gap-1.5 text-xs text-muted-foreground border border-border rounded-md px-3 py-1.5 hover:bg-muted"
          >
            <Download size={13} /> Export
          </button>
        </div>
      </div>

      {/* Region 1: 6 KPI cards */}
      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        {kpiLoading
          ? KPI_ORDER.map((k) => (
              <Card key={k.metric} className="shadow-sm">
                <CardContent className="pt-5 pb-4">
                  <CardSkeleton rows={2} />
                </CardContent>
              </Card>
            ))
          : KPI_ORDER.map(({ metric, icon, route }) => {
              const row = kpis[metric];
              if (!row)
                return (
                  <Card key={metric} className="shadow-sm">
                    <CardContent className="pt-5 pb-4">
                      <EmptyState message="No data" />
                    </CardContent>
                  </Card>
                );
              return (
                <LeadershipKpiCard
                  key={metric}
                  label={row.metric}
                  value={row.value}
                  delta={row.delta}
                  vsTarget={row.vs_target}
                  icon={icon}
                  onClick={route ? () => void navigate(route) : undefined}
                />
              );
            })}
      </div>

      {/* Region 2: analytics row */}
      <div className="grid grid-cols-1 xl:grid-cols-4 gap-4">
        {/* Team Productivity */}
        {visiblePanels.productivity && (
          <Card className="shadow-sm">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">Team Productivity</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {metricsLoading ? (
                <CardSkeleton rows={4} />
              ) : !metrics ? (
                <EmptyState message="No productivity data" />
              ) : (
                <>
                  <div className="flex gap-3">
                    <MetricSpark
                      label="Meetings Held"
                      value={metrics.meetings_held.toLocaleString()}
                      delta={metrics.meetings_delta}
                      spark={[3, 5, 4, 6, 7, 6, 8]}
                    />
                    <MetricSpark
                      label="Plans Delivered"
                      value={metrics.plans_delivered.toLocaleString()}
                      delta={metrics.plans_delta}
                      spark={[2, 3, 3, 4, 5, 6, 6]}
                    />
                    <MetricSpark
                      label="Next Best Actions"
                      value={metrics.nba_total.toLocaleString()}
                      delta={metrics.nba_delta}
                      spark={[4, 5, 6, 7, 8, 9, 11]}
                    />
                  </div>
                  <p className="text-[11px] font-semibold text-foreground pt-1">Activity Mix (30 Days)</p>
                  {mix.length > 0 ? (
                    <DonutWithLegend
                      data={donutData(mix, (_r, i) => MIX_COLORS[i % MIX_COLORS.length])}
                      centerValue={metrics.nba_total.toLocaleString()}
                      centerCaption="Total Actions"
                      legend={mix.map((m, i) => ({
                        label: m.mix_label,
                        value: fmtPct(m.mix_pct),
                        color: MIX_COLORS[i % MIX_COLORS.length],
                      }))}
                    />
                  ) : (
                    <EmptyState message="No activity mix for this period." />
                  )}
                  <div className="flex items-center justify-between border-t border-border pt-2">
                    <span className="text-[11px] text-muted-foreground">Follow-up SLA</span>
                    <span className="flex items-baseline gap-1.5">
                      <span className="text-sm font-semibold text-foreground">{fmtPct(metrics.followup_sla_pct)}</span>
                      <span className="text-[11px] text-emerald-600 font-medium">
                        {fmtSignedPct(metrics.followup_sla_delta)} pp
                      </span>
                    </span>
                  </div>
                  <AiInsightFooter
                    text={metrics.ai_insight}
                    title="Team Productivity"
                    evidence={[
                      {
                        label: 'Meetings Held',
                        detail: `${metrics.meetings_held.toLocaleString()} client meetings logged this period (${fmtSignedPct(metrics.meetings_delta)} vs prior), the primary driver of the productivity lift.`,
                        source: 'leadership_activity_metrics',
                      },
                      {
                        label: 'Plans Delivered',
                        detail: `${metrics.plans_delivered.toLocaleString()} financial plans delivered (${fmtSignedPct(metrics.plans_delta)}), signalling deeper planning engagement across the book.`,
                        source: 'leadership_activity_metrics',
                      },
                      {
                        label: 'Next Best Actions',
                        detail: `${metrics.nba_total.toLocaleString()} AI-generated Next Best Actions surfaced (${fmtSignedPct(metrics.nba_delta)}), expanding advisor coverage of high-value moments.`,
                        source: 'leadership_activity_mix',
                      },
                      {
                        label: 'Follow-up SLA',
                        detail: `${fmtPct(metrics.followup_sla_pct)} of follow-ups closed within SLA (${fmtSignedPct(metrics.followup_sla_delta)} pp), evidencing consistent execution behind the headline metrics.`,
                        source: 'leadership_activity_metrics',
                      },
                    ]}
                  />
                </>
              )}
            </CardContent>
          </Card>
        )}

        {/* Growth */}
        {visiblePanels.growth && (
          <Card className="shadow-sm">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">Growth</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {growthLoading ? (
                <CardSkeleton rows={5} />
              ) : !latestGrowth ? (
                <EmptyState message="No growth data" />
              ) : (
                <>
                  <p className="text-[11px] text-muted-foreground">Wallet Share Gains (YTD)</p>
                  <p className="text-xl font-semibold text-foreground">{fmtPct(latestGrowth.wallet_share, 2)}</p>
                  <LineChart
                    queryKey="leadership_growth"
                    parameters={advisorParams}
                    xKey="month"
                    yKey={['wallet_share']}
                    height={90}
                    showLegend={false}
                    smooth
                    colors={[LINE_PRIMARY]}
                    options={{
                      tooltip: { trigger: 'axis' },
                      yAxis: { axisLabel: { formatter: (v: number) => `${v}%` } },
                    }}
                  />
                  <p className="text-[11px] text-muted-foreground pt-1">Pipeline Trend (Next 90 Days)</p>
                  <p className="text-xl font-semibold text-foreground">
                    {fmtMoney(
                      Number(latestGrowth.pipe_highly_probable) +
                        Number(latestGrowth.pipe_probable) +
                        Number(latestGrowth.pipe_possible),
                      { decimals: 0 }
                    )}
                  </p>
                  <AreaChart
                    queryKey="leadership_growth"
                    parameters={advisorParams}
                    xKey="month"
                    yKey={['pipe_highly_probable', 'pipe_probable', 'pipe_possible']}
                    height={110}
                    stacked
                    showLegend={false}
                    colors={AREA_COLORS}
                    options={{
                      tooltip: { trigger: 'axis' },
                      yAxis: { axisLabel: { formatter: (v: number) => `$${Math.round(v / 1e6)}M` } },
                    }}
                  />
                  {defense && (
                    <div className="flex items-center justify-between border-t border-border pt-2">
                      <span className="text-[11px] text-muted-foreground">Held-Away Assets Converted</span>
                      <span className="text-sm font-semibold text-foreground">
                        {fmtMoney(defense.held_away_converted, { decimals: 1 })}
                      </span>
                    </div>
                  )}
                  <p className="text-[11px] text-muted-foreground pt-1">Retention Trend</p>
                  <LineChart
                    queryKey="leadership_retention"
                    parameters={advisorParams}
                    xKey="month"
                    yKey={['retention_rate']}
                    height={90}
                    showLegend={false}
                    smooth
                    colors={[LINE_PRIMARY]}
                    options={{
                      // retention_rate is fraction-native (e.g. 0.97) — scale axis and tooltip alike to a percent.
                      tooltip: {
                        trigger: 'axis',
                        valueFormatter: (v: number) => `${Math.round(v * 100)}%`,
                      },
                      yAxis: { axisLabel: { formatter: (v: number) => `${Math.round(v * 100)}%` } },
                    }}
                  />
                  <AiInsightFooter
                    text="Pipeline is up 11% with stronger contributions from Highly Probable opportunities."
                    title="Growth"
                    evidence={[
                      {
                        label: 'Weighted Pipeline (90d)',
                        detail: `Total weighted pipeline of ${fmtMoney(
                          Number(latestGrowth.pipe_highly_probable) +
                            Number(latestGrowth.pipe_probable) +
                            Number(latestGrowth.pipe_possible),
                          { decimals: 0 }
                        )} across the next 90 days, up ~11% period-over-period.`,
                        source: 'leadership_growth',
                      },
                      {
                        label: 'Highly Probable Share',
                        detail: `${fmtMoney(Number(latestGrowth.pipe_highly_probable), { decimals: 0 })} sits in the Highly Probable band — the fastest-growing tier and the reason forecast confidence is rising.`,
                        source: 'leadership_growth',
                      },
                      {
                        label: 'Wallet Share (YTD)',
                        detail: `Wallet-share gains reached ${fmtPct(latestGrowth.wallet_share, 2)} YTD, reflecting net-new-asset capture rather than market drift.`,
                        source: 'leadership_growth',
                      },
                      ...(defense
                        ? [
                            {
                              label: 'Held-Away Converted',
                              detail: `${fmtMoney(defense.held_away_converted, { decimals: 1 })} of previously held-away assets converted onto the platform, directly feeding pipeline growth.`,
                              source: 'leadership_defense',
                            },
                          ]
                        : []),
                    ]}
                  />
                </>
              )}
            </CardContent>
          </Card>
        )}

        {/* Risk (internal key: defense) */}
        {visiblePanels.defense && (
          <Card className="shadow-sm">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">Risk</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {defenseLoading ? (
                <CardSkeleton rows={4} />
              ) : !defense ? (
                <EmptyState message="No risk data" />
              ) : (
                <>
                  <p className="text-[11px] text-muted-foreground">At-Risk Households</p>
                  <DonutWithLegend
                    data={donutData(
                      [
                        { seg: 'High Risk', v: defense.high_risk },
                        { seg: 'Moderate Risk', v: defense.moderate_risk },
                        { seg: 'Watch', v: defense.watch },
                      ],
                      (_r, i) => [DEFENSE_COLORS.high, DEFENSE_COLORS.moderate, DEFENSE_COLORS.watch][i]
                    )}
                    centerValue={String(defense.at_risk_total)}
                    centerCaption="Total"
                    legend={[
                      { label: 'High Risk', value: String(defense.high_risk), color: DEFENSE_COLORS.high },
                      { label: 'Moderate Risk', value: String(defense.moderate_risk), color: DEFENSE_COLORS.moderate },
                      { label: 'Watch', value: String(defense.watch), color: DEFENSE_COLORS.watch },
                    ]}
                  />
                  <div className="pt-1">
                    <p className="text-[11px] text-muted-foreground mb-1">Outreach Coverage (At-Risk)</p>
                    <CoverageBar label="Coverage" pct={defense.outreach_coverage} />
                    <p className="text-[10px] text-emerald-600 font-medium mt-1">
                      {fmtSignedPct(defense.coverage_delta)} pp vs prior 30 days
                    </p>
                  </div>
                  <div className="flex items-center justify-between border-t border-border pt-2">
                    <span className="text-[11px] text-muted-foreground">Unresolved Red Flags</span>
                    <span
                      className={`text-sm font-semibold ${defense.unresolved_red_flags > 0 ? TONE_CLASSES.critical.text : TONE_CLASSES.positive.text}`}
                    >
                      {defense.unresolved_red_flags}
                    </span>
                  </div>
                  <AiInsightFooter
                    text={defense.ai_insight}
                    title="Risk"
                    evidence={[
                      {
                        label: 'At-Risk Households',
                        detail: `${defense.at_risk_total} households flagged at-risk (${defense.high_risk} high, ${defense.moderate_risk} moderate, ${defense.watch} watch), ${fmtSignedPct(defense.at_risk_delta)} vs prior 30 days.`,
                        source: 'leadership_defense',
                      },
                      {
                        label: 'Outreach Coverage',
                        detail: `${fmtPct(defense.outreach_coverage)} of at-risk households have active outreach (${fmtSignedPct(defense.coverage_delta)} pp), showing the defense motion is scaling with the risk.`,
                        source: 'leadership_defense',
                      },
                      {
                        label: 'Unresolved Red Flags',
                        detail:
                          defense.unresolved_red_flags > 0
                            ? `${defense.unresolved_red_flags} red flags remain unresolved and are gating the risk score until closed.`
                            : 'No unresolved red flags — every escalated signal has an owner and a plan.',
                        source: 'relationship_risk_signals',
                      },
                      {
                        label: 'Held-Away Recovered',
                        detail: `${fmtMoney(defense.held_away_converted, { decimals: 1 })} recovered from held-away accounts, a leading indicator of successful retention plays.`,
                        source: 'leadership_defense',
                      },
                    ]}
                  />
                </>
              )}
            </CardContent>
          </Card>
        )}

        {/* Regional Comparison */}
        {visiblePanels.regional && (
          <Card className="shadow-sm">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">Regional Comparison</CardTitle>
            </CardHeader>
            <CardContent>
              {regionLoading ? (
                <CardSkeleton rows={5} />
              ) : !regions.length ? (
                <EmptyState message="No regional data" />
              ) : (
                <>
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="text-muted-foreground text-left">
                        <th className="font-medium pb-2">Region</th>
                        <th className="font-medium pb-2 text-right">Wallet Growth</th>
                        <th className="font-medium pb-2 text-right">Pipeline</th>
                      </tr>
                    </thead>
                    <tbody>
                      {regions.map((r) => (
                        <tr key={r.region} className="border-t border-border">
                          <td className="py-1.5 text-foreground">{r.region}</td>
                          <td className="py-1.5 text-right text-foreground">
                            {fmtPct(r.wallet_growth, 2)} {r.trend === 'down' ? '↓' : '↑'}
                          </td>
                          <td className="py-1.5 text-right text-foreground">
                            {fmtMoney(r.pipeline_weighted, { decimals: 0 })}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <AiInsightFooter
                    text="Northeast leads in growth and pipeline. West region presents opportunity."
                    title="Regional Comparison"
                    evidence={regions.slice(0, 4).map((r) => ({
                      label: r.region,
                      detail: `Wallet growth ${fmtPct(r.wallet_growth, 2)} (${r.trend === 'down' ? 'declining' : 'improving'}) on ${fmtMoney(r.pipeline_weighted, { decimals: 0 })} weighted pipeline.`,
                      source: 'regional_performance',
                    }))}
                  />
                </>
              )}
            </CardContent>
          </Card>
        )}
      </div>

      {/* Region 3: detail row */}
      <div className="grid grid-cols-1 xl:grid-cols-5 gap-4">
        {/* Advisor Leaderboard */}
        <Card className="shadow-sm xl:col-span-3">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Advisor Leaderboard</CardTitle>
          </CardHeader>
          <CardContent>
            {leaderLoading ? (
              <CardSkeleton rows={5} />
            ) : !leaders.length ? (
              <EmptyState message="No leaderboard data" />
            ) : (
              <>
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-muted-foreground text-left">
                      <th className="font-medium pb-2">Rank</th>
                      <th className="font-medium pb-2">Advisor</th>
                      <th className="font-medium pb-2 text-right">Productivity</th>
                      <th className="font-medium pb-2 text-right">Opps</th>
                      <th className="font-medium pb-2 text-right">Wallet Growth</th>
                      <th className="font-medium pb-2 text-right">Pipeline</th>
                      <th className="font-medium pb-2 text-right">NBA Done</th>
                    </tr>
                  </thead>
                  <tbody>
                    {leaders.map((l) => (
                      <tr key={l.rank} className="border-t border-border">
                        <td className="py-1.5 text-muted-foreground">{l.rank}</td>
                        <td className="py-1.5 text-foreground font-medium">{l.advisor}</td>
                        <td className="py-1.5 text-right">
                          <span className="inline-flex items-center gap-1 justify-end">
                            <span className="text-foreground">{l.productivity}</span>
                            <span className="w-10 h-1.5 rounded-full bg-muted overflow-hidden hidden sm:inline-block">
                              <span
                                className="block h-full bg-primary"
                                style={{ width: `${Math.min(100, l.productivity)}%` }}
                              />
                            </span>
                          </span>
                        </td>
                        <td className="py-1.5 text-right text-foreground">{l.opps_created}</td>
                        <td className="py-1.5 text-right text-foreground">{fmtPct(l.wallet_growth, 2)}</td>
                        <td className="py-1.5 text-right text-foreground">
                          {fmtMoney(l.pipeline_weighted, { decimals: 1 })}
                        </td>
                        <td className="py-1.5 text-right text-foreground">{l.nba_completed}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <button type="button" className="text-[11px] font-medium text-primary hover:underline mt-3">
                  View full leaderboard →
                </button>
              </>
            )}
          </CardContent>
        </Card>

        {/* Forecasting & Outlook */}
        <Card className="shadow-sm xl:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Forecasting &amp; Outlook</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            <p className="text-[11px] text-muted-foreground">Pipeline Forecast (Next 90 Days)</p>
            {/* Manual legend: appkit's built-in legend renders over the x-axis
                labels on short charts, so drive it ourselves for clean spacing. */}
            <div className="flex items-center gap-4">
              {FORECAST_SERIES.map((s) => (
                <span key={s.key} className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                  <span className="inline-block w-3 h-[3px] rounded-full" style={{ backgroundColor: s.color }} />
                  {s.label}
                </span>
              ))}
            </div>
            <LineChart
              queryKey="leadership_forecast"
              parameters={advisorParams}
              xKey="month"
              yKey={['commit', 'best_case', 'downside']}
              height={150}
              showLegend={false}
              smooth
              colors={FORECAST_COLORS}
              options={{
                tooltip: { trigger: 'axis' },
                yAxis: { axisLabel: { formatter: (v: number) => `$${Math.round(v / 1e6)}M` } },
              }}
            />
            <p className="text-[11px] font-semibold text-foreground pt-1">Key Outlook Indicators</p>
            {!outlook.length ? <EmptyState message="No outlook data" /> : <OutlookIndicatorList rows={outlook} />}
            <AiInsightFooter
              text="Forecast range reflects improving conversion momentum and stable market conditions."
              title="Forecasting & Outlook"
              evidence={[
                {
                  label: 'Weighted Pipeline',
                  detail: latestGrowth
                    ? `${fmtMoney(
                        Number(latestGrowth.pipe_highly_probable) +
                          Number(latestGrowth.pipe_probable) +
                          Number(latestGrowth.pipe_possible),
                        { decimals: 0 }
                      )} feeds the 90-day forecast, anchoring the Commit line.`
                    : 'Weighted pipeline anchors the Commit line of the 90-day forecast.',
                  source: 'leadership_forecast',
                },
                {
                  label: 'Conversion Momentum',
                  detail:
                    'Opportunity-to-close conversion is trending up quarter-over-quarter, narrowing the gap between the Commit and Best Case scenarios.',
                  source: 'leadership_forecast',
                },
                {
                  label: 'Outlook Indicators',
                  detail: outlook.length
                    ? `${outlook.filter((o) => ['strong', 'healthy', 'stable', 'improving'].includes((o.status ?? '').toLowerCase())).length} of ${outlook.length} key outlook indicators read favorable, supporting a stable downside band.`
                    : 'Key outlook indicators read favorable, supporting a stable downside band.',
                  source: 'leadership_outlook',
                },
              ]}
            />
          </CardContent>
        </Card>
      </div>

      {/* Footer */}
      <p className="text-[10px] text-muted-foreground text-center pt-2">
        All metrics are based on available data and subject to change. For questions, contact your Business Intelligence
        team.
      </p>
    </div>
  );
}
