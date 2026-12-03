import { useNavigate, useParams } from 'react-router';
import {
  useAnalyticsQuery,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  LineChart,
  AreaChart,
  BarChart,
} from '@databricks/appkit-ui/react';
import { ArrowLeft, Users, Compass, TrendingUp, ShieldAlert } from 'lucide-react';
import { useAdvisor } from '../../contexts/AdvisorContext';
import { fmtMoney, fmtPct } from '../../lib/format';
import { CardSkeleton, EmptyState } from '../../components/relationship/RelationshipPrimitives';
import {
  pivotKpis,
  AiInsightFooter,
  type KpiRow,
  type EvidenceItem,
} from '../../components/relationship/LeadershipPrimitives';

// Row shapes (mirror config/queries + appKitTypes.d.ts).
interface LeaderRow {
  rank: number;
  advisor: string;
  productivity: number;
  opps_created: number;
  wallet_growth: number;
  pipeline_weighted: number;
  nba_completed: number;
}

interface WalletGrowthDetailRow {
  advisor_id: string;
  advisor: string;
  month: string;
  sort_order: number;
  wallet_share_gain: number;
  net_new_assets: number;
  households_expanded: number;
}

interface AttritionCoverageDetailRow {
  advisor_id: string;
  advisor: string;
  at_risk_households: number;
  outreach_coverage_pct: number;
  coverage_delta: number;
  households_retained: number;
  red_flags_open: number;
}

const LINE_PRIMARY = '#6ba7c8';
const AREA_COLORS = ['#4f9fe0', '#6ba7c8', '#4f8f96'];

/** Static per-metric configuration for the two supported detail pages. */
type MetricKey =
  | 'advisor-productivity'
  | 'opportunities-created'
  | 'wallet-share-growth'
  | 'attrition-coverage'
  | 'trust-opp-conversion'
  | 'pipeline-forecast';

interface MetricConfig {
  /** matches the `metric` string in leadership_kpis (for the headline card). */
  kpiMetric: string;
  title: string;
  subtitle: string;
  icon: typeof Users;
  /** leaderboard column this metric ranks/highlights on. */
  sortKey: keyof Pick<LeaderRow, 'productivity' | 'opps_created'>;
  columnLabel: string;
  /** how to render the highlighted column cell. */
  format: (r: LeaderRow) => string;
  insight: string;
}

const METRICS: Record<MetricKey, MetricConfig> = {
  'advisor-productivity': {
    kpiMetric: 'Advisor Productivity',
    title: 'Advisor Productivity',
    subtitle: 'Per-advisor productivity index, activity mix, and momentum across the book.',
    icon: Users,
    sortKey: 'productivity',
    columnLabel: 'Productivity',
    format: (r) => String(r.productivity),
    insight:
      'Productivity is concentrated in the top quartile of advisors, driven by higher meeting cadence and stronger Next Best Action completion. Coaching the middle tier toward the leaders would lift firm-wide output without adding headcount.',
  },
  'opportunities-created': {
    kpiMetric: 'Opportunities Created',
    title: 'Opportunities Created',
    subtitle: 'Per-advisor opportunity origination, pipeline contribution, and conversion trend.',
    icon: Compass,
    sortKey: 'opps_created',
    columnLabel: 'Opps Created',
    format: (r) => String(r.opps_created),
    insight:
      'Opportunity creation is accelerating, led by advisors who pair proactive outreach with AI-surfaced Next Best Actions. The weighted pipeline shows these opportunities are also higher quality, not just higher volume.',
  },
  'wallet-share-growth': {
    kpiMetric: 'Wallet Share Growth',
    title: 'Wallet Share Growth',
    subtitle:
      'Per-advisor wallet share gains, net-new-asset capture, and household expansion over the trailing months.',
    icon: TrendingUp,
    sortKey: 'productivity',
    columnLabel: 'Productivity',
    format: (r) => String(r.productivity),
    insight:
      'Wallet share gains are broadening across the book, with net-new-asset capture accelerating as advisors expand their share of existing household wealth before chasing new relationships.',
  },
  'attrition-coverage': {
    kpiMetric: 'Attrition Coverage',
    title: 'Attrition Coverage',
    subtitle: 'At-risk household outreach coverage, retention outcomes, and open red flags across advisors.',
    icon: ShieldAlert,
    sortKey: 'productivity',
    columnLabel: 'Productivity',
    format: (r) => String(r.productivity),
    insight:
      'Outreach coverage of at-risk households has improved, but red flags remain open in pockets of the book. Advisors with the highest coverage rates show measurably better retention outcomes — coverage is the leading indicator to watch.',
  },
  'trust-opp-conversion': {
    kpiMetric: 'Trust Opp. Conversion',
    title: 'Trust Opp. Conversion',
    subtitle: 'Trust & estate opportunity conversion by advisor, pipeline contribution, and momentum.',
    icon: Compass,
    sortKey: 'opps_created',
    columnLabel: 'Opps Created',
    format: (r) => String(r.opps_created),
    insight:
      'Trust and estate opportunities convert at a higher rate when advisors engage the trust officer early. The advisors converting best are those pairing the Clause Intelligence review with a proactive family conversation, turning fiduciary events into consolidation wins.',
  },
  'pipeline-forecast': {
    kpiMetric: 'Pipeline Forecast (90 Days)',
    title: 'Pipeline Forecast (90 Days)',
    subtitle: 'Weighted 90-day pipeline outlook by advisor, origination momentum, and conversion trend.',
    icon: TrendingUp,
    sortKey: 'opps_created',
    columnLabel: 'Opps Created',
    format: (r) => String(r.opps_created),
    insight:
      'The weighted 90-day pipeline is building steadily, led by advisors sustaining both origination volume and quality. Momentum in opportunity creation is the strongest leading indicator of where the next quarter of net-new assets will land.',
  },
};

function isMetricKey(v: string | undefined): v is MetricKey {
  return (
    v === 'advisor-productivity' ||
    v === 'opportunities-created' ||
    v === 'wallet-share-growth' ||
    v === 'attrition-coverage' ||
    v === 'trust-opp-conversion' ||
    v === 'pipeline-forecast'
  );
}

export function LeadershipDetailPage() {
  const { metric } = useParams();
  const navigate = useNavigate();
  const { params: advisorParams } = useAdvisor();

  const { data: kpiData, loading: kpiLoading } = useAnalyticsQuery('leadership_kpis', advisorParams);
  const { data: leaderData, loading: leaderLoading } = useAnalyticsQuery('advisor_leaderboard');
  const { data: growthData, loading: growthLoading } = useAnalyticsQuery('leadership_growth', advisorParams);
  const { data: walletGrowthDetailData, loading: walletGrowthDetailLoading } = useAnalyticsQuery(
    'leadership_wallet_growth_detail',
    advisorParams
  );
  const { data: attritionCoverageDetailData, loading: attritionCoverageDetailLoading } = useAnalyticsQuery(
    'leadership_attrition_coverage_detail',
    advisorParams
  );

  const backButton = (
    <button
      type="button"
      onClick={() => void navigate('/leadership')}
      className="flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground cursor-pointer"
    >
      <ArrowLeft size={15} strokeWidth={1.75} /> Back to Leadership Dashboard
    </button>
  );

  if (!isMetricKey(metric)) {
    return (
      <div className="space-y-4">
        {backButton}
        <Card className="shadow-sm">
          <CardContent className="py-8">
            <EmptyState message="Unknown leadership metric." />
          </CardContent>
        </Card>
      </div>
    );
  }

  // ── Wallet Share Growth detail page ────────────────────────────────────────
  if (metric === 'wallet-share-growth') {
    return (
      <WalletShareGrowthDetail
        backButton={backButton}
        kpiLoading={kpiLoading}
        kpiData={(kpiData ?? []) as KpiRow[]}
        walletGrowthDetailData={((walletGrowthDetailData ?? []) as WalletGrowthDetailRow[]).map((r) => ({
          ...r,
          // Databricks SQL returns numeric columns as strings in the data array;
          // coerce so downstream .toFixed()/arithmetic never crashes.
          sort_order: Number(r.sort_order),
          wallet_share_gain: Number(r.wallet_share_gain),
          net_new_assets: Number(r.net_new_assets),
          households_expanded: Number(r.households_expanded),
        }))}
        walletGrowthDetailLoading={walletGrowthDetailLoading}
      />
    );
  }

  // ── Attrition Coverage detail page ─────────────────────────────────────────
  if (metric === 'attrition-coverage') {
    return (
      <AttritionCoverageDetail
        backButton={backButton}
        kpiLoading={kpiLoading}
        attritionCoverageDetailData={((attritionCoverageDetailData ?? []) as AttritionCoverageDetailRow[]).map((r) => ({
          ...r,
          // SQL numeric columns arrive as strings — coerce for .toFixed()/arithmetic.
          at_risk_households: Number(r.at_risk_households),
          outreach_coverage_pct: Number(r.outreach_coverage_pct),
          coverage_delta: Number(r.coverage_delta),
          households_retained: Number(r.households_retained),
          red_flags_open: Number(r.red_flags_open),
        }))}
        attritionCoverageDetailLoading={attritionCoverageDetailLoading}
      />
    );
  }

  // ── Advisor Productivity / Opportunities Created (original metrics) ─────────
  const cfg = METRICS[metric];
  const Icon = cfg.icon;

  const kpis = pivotKpis((kpiData ?? []) as KpiRow[]);
  const headline = kpis[cfg.kpiMetric];
  const leaders = [...((leaderData ?? []) as LeaderRow[])].sort(
    (a, b) => Number(b[cfg.sortKey]) - Number(a[cfg.sortKey])
  );
  const growth = (growthData ?? []) as Array<Record<string, unknown>>;

  const leaderboardTotal = leaders.reduce((sum, l) => sum + Number(l[cfg.sortKey]), 0);
  const topAdvisor = leaders[0];

  // Evidence for the AI-insight panel, synthesized from the loaded rows.
  const evidence: EvidenceItem[] = [
    ...(topAdvisor
      ? [
          {
            label: 'Top Performer',
            detail: `${topAdvisor.advisor} leads on ${cfg.columnLabel.toLowerCase()} with ${cfg.format(topAdvisor)}, and also carries ${fmtMoney(topAdvisor.pipeline_weighted, { decimals: 1 })} of weighted pipeline.`,
            source: 'advisor_leaderboard',
          },
        ]
      : []),
    {
      label: 'Book Total',
      detail: `${leaderboardTotal.toLocaleString()} across ${leaders.length} advisors, distributed unevenly — the top quartile accounts for a disproportionate share.`,
      source: 'advisor_leaderboard',
    },
    {
      label: 'NBA Completion',
      detail: topAdvisor
        ? `Leaders average ${Math.round(leaders.slice(0, Math.max(1, Math.ceil(leaders.length / 4))).reduce((s, l) => s + l.nba_completed, 0) / Math.max(1, Math.ceil(leaders.length / 4)))} completed Next Best Actions, the strongest correlate with this metric.`
        : 'Next Best Action completion is the strongest correlate with this metric.',
      source: 'relationship_next_best_actions',
    },
    {
      label: 'Trend',
      detail:
        'The trailing trend line shows sustained momentum rather than a single-period spike, supporting the headline read.',
      source: 'leadership_growth',
    },
  ];

  const loading = kpiLoading || leaderLoading;

  return (
    <div className="space-y-5">
      {backButton}

      {/* Header */}
      <div className="flex items-start gap-3">
        <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center text-primary flex-shrink-0">
          <Icon size={20} strokeWidth={1.75} />
        </div>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">{cfg.title}</h1>
          <p className="text-sm text-muted-foreground mt-0.5">{cfg.subtitle}</p>
        </div>
      </div>

      {/* Headline KPI strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {kpiLoading ? (
          <Card className="shadow-sm col-span-2 lg:col-span-4">
            <CardContent className="pt-5 pb-4">
              <CardSkeleton rows={2} />
            </CardContent>
          </Card>
        ) : headline ? (
          <>
            <HeadlineTile label={headline.metric} value={headline.value} sub={headline.delta} />
            <HeadlineTile label="vs Target" value={headline.vs_target.split(' ').slice(-1)[0]} sub={headline.period} />
            <HeadlineTile label="Advisors Ranked" value={String(leaders.length)} sub="Contributing to this metric" />
            <HeadlineTile
              label="Top Advisor"
              value={topAdvisor ? topAdvisor.advisor : '—'}
              sub={topAdvisor ? `${cfg.columnLabel}: ${cfg.format(topAdvisor)}` : ''}
            />
          </>
        ) : (
          <Card className="shadow-sm col-span-2 lg:col-span-4">
            <CardContent className="py-6">
              <EmptyState message="No headline metric available." />
            </CardContent>
          </Card>
        )}
      </div>

      {/* Trend + Insight row */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card className="shadow-sm xl:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">
              {metric === 'opportunities-created' ? 'Pipeline Contribution Trend' : 'Wallet-Share Momentum'}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {growthLoading ? (
              <CardSkeleton rows={4} />
            ) : !growth.length ? (
              <EmptyState message="No trend data for this period." />
            ) : metric === 'opportunities-created' ? (
              <>
                <p className="text-[11px] text-muted-foreground">Weighted pipeline by stage, trailing months</p>
                <AreaChart
                  queryKey="leadership_growth"
                  parameters={advisorParams}
                  xKey="month"
                  yKey={['pipe_highly_probable', 'pipe_probable', 'pipe_possible']}
                  height={220}
                  stacked
                  showLegend={false}
                  colors={AREA_COLORS}
                />
              </>
            ) : (
              <>
                <p className="text-[11px] text-muted-foreground">Wallet-share gains, trailing months</p>
                <LineChart
                  queryKey="leadership_growth"
                  parameters={advisorParams}
                  xKey="month"
                  yKey={['wallet_share']}
                  height={220}
                  showLegend={false}
                  smooth
                  colors={[LINE_PRIMARY]}
                />
              </>
            )}
          </CardContent>
        </Card>

        <Card className="shadow-sm">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold flex items-center gap-1.5">
              <TrendingUp size={14} className="text-primary" /> Executive Read
            </CardTitle>
          </CardHeader>
          <CardContent>
            <AiInsightFooter text={cfg.insight} title={cfg.title} evidence={evidence} />
          </CardContent>
        </Card>
      </div>

      {/* Per-advisor breakdown */}
      <Card className="shadow-sm">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-semibold">Per-Advisor Breakdown</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <CardSkeleton rows={6} />
          ) : !leaders.length ? (
            <EmptyState message="No advisor breakdown available." />
          ) : (
            <table className="w-full text-xs">
              <thead>
                <tr className="text-muted-foreground text-left">
                  <th className="font-medium pb-2">Rank</th>
                  <th className="font-medium pb-2">Advisor</th>
                  <th className="font-medium pb-2 text-right">{cfg.columnLabel}</th>
                  <th className="font-medium pb-2 text-right">Wallet Growth</th>
                  <th className="font-medium pb-2 text-right">Pipeline</th>
                  <th className="font-medium pb-2 text-right">NBA Done</th>
                </tr>
              </thead>
              <tbody>
                {leaders.map((l, i) => {
                  const pctOfMax = topAdvisor
                    ? Math.min(100, (Number(l[cfg.sortKey]) / Math.max(1, Number(topAdvisor[cfg.sortKey]))) * 100)
                    : 0;
                  return (
                    <tr key={l.advisor} className="border-t border-border">
                      <td className="py-1.5 text-muted-foreground">{i + 1}</td>
                      <td className="py-1.5 text-foreground font-medium">{l.advisor}</td>
                      <td className="py-1.5 text-right">
                        <span className="inline-flex items-center gap-1.5 justify-end">
                          <span className="text-foreground font-semibold">{cfg.format(l)}</span>
                          <span className="w-12 h-1.5 rounded-full bg-muted overflow-hidden hidden sm:inline-block">
                            <span className="block h-full bg-primary" style={{ width: `${pctOfMax}%` }} />
                          </span>
                        </span>
                      </td>
                      <td className="py-1.5 text-right text-foreground">{fmtPct(l.wallet_growth, 2)}</td>
                      <td className="py-1.5 text-right text-foreground">
                        {fmtMoney(l.pipeline_weighted, { decimals: 1 })}
                      </td>
                      <td className="py-1.5 text-right text-foreground">{l.nba_completed}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      <p className="text-[10px] text-muted-foreground text-center pt-2">
        Figures are representative demo values, refreshed on the firm&rsquo;s analytics cadence.
      </p>
    </div>
  );
}

// ── Wallet Share Growth sub-page ────────────────────────────────────────────

function WalletShareGrowthDetail({
  backButton,
  kpiLoading,
  kpiData,
  walletGrowthDetailData,
  walletGrowthDetailLoading,
}: {
  backButton: React.ReactNode;
  kpiLoading: boolean;
  kpiData: KpiRow[];
  walletGrowthDetailData: WalletGrowthDetailRow[];
  walletGrowthDetailLoading: boolean;
}) {
  const kpis = pivotKpis(kpiData);
  const headline = kpis['Wallet Share Growth'];

  // Latest row per advisor (highest sort_order) for headline tiles.
  const latestPerAdvisor = Object.values(
    walletGrowthDetailData.reduce<Record<string, WalletGrowthDetailRow>>((acc, r) => {
      if (!acc[r.advisor_id] || r.sort_order > acc[r.advisor_id].sort_order) acc[r.advisor_id] = r;
      return acc;
    }, {})
  );
  const allRow = latestPerAdvisor.find((r) => r.advisor_id === 'ALL');
  const advisorRows = latestPerAdvisor.filter((r) => r.advisor_id !== 'ALL');

  // The query returns every advisor's series plus the firm-wide 'ALL' rollup
  // (the ('ALL' = :advisor_id OR …) predicate). Charting all of them against
  // xKey="month" repeats each month N times and garbles the line. Plot a single
  // series: the 'ALL' rollup when present (leader/firm-wide view), else the one
  // advisor's rows (a specific advisor's scope).
  const trendRows = (() => {
    const all = walletGrowthDetailData.filter((r) => r.advisor_id === 'ALL');
    if (all.length) return [...all].sort((a, b) => a.sort_order - b.sort_order);
    const firstAdvisor = walletGrowthDetailData[0]?.advisor_id;
    return walletGrowthDetailData
      .filter((r) => r.advisor_id === firstAdvisor)
      .sort((a, b) => a.sort_order - b.sort_order);
  })();

  const totalNetNew = allRow?.net_new_assets ?? walletGrowthDetailData.reduce((s, r) => s + r.net_new_assets, 0);
  const totalExpanded =
    allRow?.households_expanded ?? walletGrowthDetailData.reduce((s, r) => s + r.households_expanded, 0);
  const latestGain = allRow?.wallet_share_gain ?? 0;

  const evidence: EvidenceItem[] = [
    {
      label: 'Latest Wallet Share Gain',
      detail: `The firm-wide wallet share gain reached ${latestGain.toFixed(2)}% this period, reflecting genuine net-new-asset capture rather than market appreciation alone.`,
      source: 'leadership_wallet_growth_detail',
    },
    {
      label: 'Net New Assets',
      detail: `${fmtMoney(totalNetNew, { decimals: 0 })} in net new assets captured in the most recent period, the primary driver of wallet share expansion.`,
      source: 'leadership_wallet_growth_detail',
    },
    {
      label: 'Households Expanded',
      detail: `${totalExpanded} households increased their share of wallet this period, indicating broad-based growth rather than concentration in a single relationship.`,
      source: 'leadership_wallet_growth_detail',
    },
  ];

  return (
    <div className="space-y-5">
      {backButton}

      {/* Header */}
      <div className="flex items-start gap-3">
        <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center text-primary flex-shrink-0">
          <TrendingUp size={20} strokeWidth={1.75} />
        </div>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Wallet Share Growth</h1>
          <p className="text-sm text-muted-foreground mt-0.5">
            Per-advisor wallet share gains, net-new-asset capture, and household expansion over the trailing months.
          </p>
        </div>
      </div>

      {/* Headline KPI strip */}
      <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
        {kpiLoading || walletGrowthDetailLoading ? (
          <Card className="shadow-sm col-span-2 lg:col-span-3">
            <CardContent className="pt-5 pb-4">
              <CardSkeleton rows={2} />
            </CardContent>
          </Card>
        ) : (
          <>
            <HeadlineTile
              label="Latest Wallet Share Gain"
              value={`${latestGain.toFixed(2)}%`}
              sub={headline ? headline.delta : ''}
            />
            <HeadlineTile
              label="Net New Assets (Latest)"
              value={fmtMoney(totalNetNew, { decimals: 0 })}
              sub="Firm-wide capture"
            />
            <HeadlineTile label="Households Expanded" value={String(totalExpanded)} sub="Increased wallet share" />
          </>
        )}
      </div>

      {/* Trend + Insight row */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card className="shadow-sm xl:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Wallet Share Gain by Month</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {walletGrowthDetailLoading ? (
              <CardSkeleton rows={4} />
            ) : !walletGrowthDetailData.length ? (
              <EmptyState message="No trend data for this period." />
            ) : (
              <>
                <p className="text-[11px] text-muted-foreground">Wallet share gain (%) by month, trailing periods</p>
                <LineChart
                  data={trendRows as unknown as Record<string, unknown>[]}
                  xKey="month"
                  yKey={['wallet_share_gain']}
                  height={220}
                  showLegend={false}
                  smooth
                  colors={['#6ba7c8']}
                />
              </>
            )}
          </CardContent>
        </Card>

        <Card className="shadow-sm">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold flex items-center gap-1.5">
              <TrendingUp size={14} className="text-primary" /> Executive Read
            </CardTitle>
          </CardHeader>
          <CardContent>
            <AiInsightFooter
              text="Wallet share gains are broadening across the book, with net-new-asset capture accelerating as advisors expand their share of existing household wealth before chasing new relationships."
              title="Wallet Share Growth"
              evidence={evidence}
            />
          </CardContent>
        </Card>
      </div>

      {/* Per-advisor breakdown */}
      <Card className="shadow-sm">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-semibold">Per-Advisor Breakdown</CardTitle>
        </CardHeader>
        <CardContent>
          {walletGrowthDetailLoading ? (
            <CardSkeleton rows={6} />
          ) : !advisorRows.length ? (
            <EmptyState message="No advisor breakdown available." />
          ) : (
            <table className="w-full text-xs">
              <thead>
                <tr className="text-muted-foreground text-left">
                  <th className="font-medium pb-2">Advisor</th>
                  <th className="font-medium pb-2 text-right">Latest Gain</th>
                  <th className="font-medium pb-2 text-right">Net New Assets</th>
                  <th className="font-medium pb-2 text-right">HH Expanded</th>
                </tr>
              </thead>
              <tbody>
                {advisorRows
                  .sort((a, b) => b.wallet_share_gain - a.wallet_share_gain)
                  .map((r) => (
                    <tr key={r.advisor_id} className="border-t border-border">
                      <td className="py-1.5 text-foreground font-medium">{r.advisor}</td>
                      <td className="py-1.5 text-right text-foreground font-semibold">
                        {r.wallet_share_gain.toFixed(2)}%
                      </td>
                      <td className="py-1.5 text-right text-foreground">
                        {fmtMoney(r.net_new_assets, { decimals: 0 })}
                      </td>
                      <td className="py-1.5 text-right text-foreground">{r.households_expanded}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      <p className="text-[10px] text-muted-foreground text-center pt-2">
        Figures are representative demo values, refreshed on the firm&rsquo;s analytics cadence.
      </p>
    </div>
  );
}

// ── Attrition Coverage sub-page ─────────────────────────────────────────────

function AttritionCoverageDetail({
  backButton,
  kpiLoading,
  attritionCoverageDetailData,
  attritionCoverageDetailLoading,
}: {
  backButton: React.ReactNode;
  kpiLoading: boolean;
  attritionCoverageDetailData: AttritionCoverageDetailRow[];
  attritionCoverageDetailLoading: boolean;
}) {
  const allRow = attritionCoverageDetailData.find((r) => r.advisor_id === 'ALL');
  const advisorRows = attritionCoverageDetailData.filter((r) => r.advisor_id !== 'ALL');

  // Per-advisor rows shaped for the charts (BarChart wants a generic record array).
  const chartRows = advisorRows as unknown as Record<string, unknown>[];

  const atRiskTotal = allRow?.at_risk_households ?? advisorRows.reduce((s, r) => s + r.at_risk_households, 0);
  const coveragePct = allRow?.outreach_coverage_pct ?? 0;
  const retained = allRow?.households_retained ?? advisorRows.reduce((s, r) => s + r.households_retained, 0);
  const redFlagsOpen = allRow?.red_flags_open ?? advisorRows.reduce((s, r) => s + r.red_flags_open, 0);

  const evidence: EvidenceItem[] = [
    {
      label: 'At-Risk Households',
      detail: `${atRiskTotal} households flagged at-risk firm-wide, requiring active outreach to prevent attrition.`,
      source: 'leadership_attrition_coverage_detail',
    },
    {
      label: 'Outreach Coverage',
      detail: `${coveragePct.toFixed(0)}% of at-risk households have active outreach coverage, ${allRow ? `up ${allRow.coverage_delta.toFixed(0)}pp` : 'trending upward'} period-over-period.`,
      source: 'leadership_attrition_coverage_detail',
    },
    {
      label: 'Households Retained',
      detail: `${retained} at-risk households successfully retained this period, the direct outcome of the coverage motion.`,
      source: 'leadership_attrition_coverage_detail',
    },
    {
      label: 'Red Flags Open',
      detail:
        redFlagsOpen > 0
          ? `${redFlagsOpen} red flags remain unresolved and are gating the risk score until closed.`
          : 'No unresolved red flags — every escalated signal has an owner and a plan.',
      source: 'leadership_attrition_coverage_detail',
    },
  ];

  return (
    <div className="space-y-5">
      {backButton}

      {/* Header */}
      <div className="flex items-start gap-3">
        <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center text-primary flex-shrink-0">
          <ShieldAlert size={20} strokeWidth={1.75} />
        </div>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Attrition Coverage</h1>
          <p className="text-sm text-muted-foreground mt-0.5">
            At-risk household outreach coverage, retention outcomes, and open red flags across advisors.
          </p>
        </div>
      </div>

      {/* Headline KPI strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {kpiLoading || attritionCoverageDetailLoading ? (
          <Card className="shadow-sm col-span-2 lg:col-span-4">
            <CardContent className="pt-5 pb-4">
              <CardSkeleton rows={2} />
            </CardContent>
          </Card>
        ) : (
          <>
            <HeadlineTile label="At-Risk Households" value={String(atRiskTotal)} sub="Flagged firm-wide" />
            <HeadlineTile
              label="Outreach Coverage"
              value={`${coveragePct.toFixed(0)}%`}
              sub={allRow ? `+${allRow.coverage_delta.toFixed(0)}pp vs prior` : 'Of at-risk households'}
            />
            <HeadlineTile label="Households Retained" value={String(retained)} sub="This period" />
            <HeadlineTile
              label="Red Flags Open"
              value={String(redFlagsOpen)}
              sub={redFlagsOpen > 0 ? 'Require resolution' : 'All clear'}
            />
          </>
        )}
      </div>

      {/* Insight card */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card className="shadow-sm xl:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Coverage vs At-Risk</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {attritionCoverageDetailLoading ? (
              <CardSkeleton rows={4} />
            ) : !chartRows.length ? (
              // Guard on chartRows (per-advisor rows), not the raw data: a dataset with only the
              // firm-wide 'ALL' row would otherwise render two empty bar charts.
              <EmptyState message="No trend data for this period." />
            ) : (
              <>
                {/* Count and percentage are separate units, so each gets its own single-scale chart.
                    orientation="vertical" is required: at runtime appkit's BaseChart treats a bar chart
                    with categorical data and NO orientation prop as horizontal (see base.js `isHorizontal`),
                    which would put advisor names — not the value — on the y-axis and mis-target the % formatter.
                    (The "vertical" JSDoc default does not apply when orientation is omitted for categorical bars.) */}
                <p className="text-[11px] text-muted-foreground">At-risk households per advisor</p>
                <BarChart
                  data={chartRows}
                  xKey="advisor"
                  yKey={['at_risk_households']}
                  orientation="vertical"
                  height={130}
                  showLegend={false}
                  colors={['#4f9fe0']}
                  options={{ tooltip: { trigger: 'axis' } }}
                />
                <p className="text-[11px] text-muted-foreground pt-1">Outreach coverage per advisor</p>
                <BarChart
                  data={chartRows}
                  xKey="advisor"
                  yKey={['outreach_coverage_pct']}
                  orientation="vertical"
                  height={130}
                  showLegend={false}
                  colors={['#6ba7c8']}
                  options={{
                    // outreach_coverage_pct is percent-native — keep the value axis and tooltip in the same unit.
                    tooltip: { trigger: 'axis', valueFormatter: (v: number) => `${v}%` },
                    yAxis: { axisLabel: { formatter: (v: number) => `${v}%` } },
                  }}
                />
              </>
            )}
          </CardContent>
        </Card>

        <Card className="shadow-sm">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold flex items-center gap-1.5">
              <TrendingUp size={14} className="text-primary" /> Executive Read
            </CardTitle>
          </CardHeader>
          <CardContent>
            <AiInsightFooter
              text="Outreach coverage of at-risk households has improved, but red flags remain open in pockets of the book. Advisors with the highest coverage rates show measurably better retention outcomes — coverage is the leading indicator to watch."
              title="Attrition Coverage"
              evidence={evidence}
            />
          </CardContent>
        </Card>
      </div>

      {/* Per-advisor breakdown */}
      <Card className="shadow-sm">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-semibold">Per-Advisor Breakdown</CardTitle>
        </CardHeader>
        <CardContent>
          {attritionCoverageDetailLoading ? (
            <CardSkeleton rows={6} />
          ) : !advisorRows.length ? (
            <EmptyState message="No advisor breakdown available." />
          ) : (
            <table className="w-full text-xs">
              <thead>
                <tr className="text-muted-foreground text-left">
                  <th className="font-medium pb-2">Advisor</th>
                  <th className="font-medium pb-2 text-right">At-Risk HH</th>
                  <th className="font-medium pb-2 text-right">Coverage %</th>
                  <th className="font-medium pb-2 text-right">Coverage Δ</th>
                  <th className="font-medium pb-2 text-right">Retained</th>
                  <th className="font-medium pb-2 text-right">Red Flags</th>
                </tr>
              </thead>
              <tbody>
                {advisorRows.map((r) => (
                  <tr key={r.advisor_id} className="border-t border-border">
                    <td className="py-1.5 text-foreground font-medium">{r.advisor}</td>
                    <td className="py-1.5 text-right text-foreground">{r.at_risk_households}</td>
                    <td className="py-1.5 text-right text-foreground font-semibold">
                      {r.outreach_coverage_pct.toFixed(0)}%
                    </td>
                    <td className="py-1.5 text-right text-foreground">
                      {r.coverage_delta >= 0 ? '+' : ''}
                      {r.coverage_delta.toFixed(0)}pp
                    </td>
                    <td className="py-1.5 text-right text-foreground">{r.households_retained}</td>
                    <td className="py-1.5 text-right text-foreground">{r.red_flags_open}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      <p className="text-[10px] text-muted-foreground text-center pt-2">
        Figures are representative demo values, refreshed on the firm&rsquo;s analytics cadence.
      </p>
    </div>
  );
}

/** Small labeled headline tile used in the detail header strip. */
function HeadlineTile({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <Card className="shadow-sm">
      <CardContent className="pt-4 pb-4">
        <p className="text-[11px] text-muted-foreground font-medium">{label}</p>
        <p className="text-xl font-semibold text-foreground mt-1 truncate">{value}</p>
        {sub && <p className="text-[11px] text-muted-foreground mt-0.5 truncate">{sub}</p>}
      </CardContent>
    </Card>
  );
}
