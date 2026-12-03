import { useMemo, useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router';
import { useAnalyticsQuery, Card, CardContent, CardHeader, CardTitle, DonutChart } from '@databricks/appkit-ui/react';
import { ArrowLeft, Wallet, PiggyBank, PieChart, Layers, Search, TrendingUp, TrendingDown } from 'lucide-react';
import { useAdvisor } from '../../contexts/AdvisorContext';
import { useHousehold } from '../../contexts/HouseholdContext';
import { fmtMoney, fmtPct, fmtSignedPct, type Tone } from '../../lib/format';
import {
  KpiCard,
  RestrictedBadge,
  EmptyState,
  CardSkeleton,
  TONE_CLASSES,
} from '../../components/relationship/RelationshipPrimitives';
import { AgenticIcon } from '../../components/AgenticIcon';
import { buildAssetInsights } from './assetInsights';

// Allocation donut ramp — reuse the Meridian category ramp used by Trust & Estate's
// Complex Assets Overview so the two surfaces read as one system.
const ALLOC_COLORS = ['#4f9fe0', '#4f8f96', '#8b7fd6', '#d9bc84', '#8fa6b6', '#7d8f9c'];
const COMPLEX_COLORS = ['#6ba7c8', '#4f9fe0', '#4f8f96', '#d9bc84', '#8fa6b6', '#7d8f9c'];

interface HouseholdRow {
  household_id: string;
  name: string;
  managed_assets: number;
  held_away_assets: number;
  wallet_share: number;
}
interface AllocRow {
  alloc_label: string;
  alloc_pct: number;
  net_value: number;
  as_of: string;
}
interface HoldingRow {
  holding_id: string;
  name: string;
  asset_class: string;
  strategy: string;
  aum: number;
  risk_flag: string;
}
interface ComplexRow {
  asset_class: string;
  value: number;
  pct: number;
}
interface LiquidityRow {
  available: number;
  sufficiency_note: string;
}
interface CategoryRow {
  category: string;
  managed_value: number;
  held_away_value: number;
}
interface PerfRow {
  ytd_return: number;
  qtd_return: number;
  benchmark_ytd: number;
  as_of: string;
}

/** Deterministic sparkline path from a YTD scalar — an eased ramp from 0 to the
 *  YTD value with light wobble, so no time-series data (or array column) is needed. */
function sparklinePath(ytd: number, w = 96, h = 28): string {
  const pts = 16;
  const wobble = [0, 0.4, -0.3, 0.6, 0.1, 0.8, 0.5, 1.1, 0.7, 1.3, 1.0, 1.5, 1.2, 1.7, 1.5, 1.9];
  const vals = wobble.map((wb, i) => {
    const base = (i / (pts - 1)) * ytd;
    return base + wb * (ytd * 0.03);
  });
  const min = Math.min(0, ...vals);
  const max = Math.max(...vals, 0.0001);
  const span = max - min || 1;
  return vals
    .map((v, i) => {
      const x = (i / (pts - 1)) * w;
      const y = h - ((v - min) / span) * h;
      return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');
}

export function ManagedAssetsPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { params: advisorParams } = useAdvisor();
  const { household, params: hhParams } = useHousehold();

  const { data: householdsData, loading: householdsLoading } = useAnalyticsQuery('households', advisorParams);
  const { data: allocData } = useAnalyticsQuery('asset_context', hhParams);
  const { data: holdingsData } = useAnalyticsQuery('holdings_list', hhParams);
  const { data: complexData } = useAnalyticsQuery('complex_assets', hhParams);
  const { data: liquidityData } = useAnalyticsQuery('household_liquidity', hhParams);
  const { data: categoryData } = useAnalyticsQuery('household_assets', hhParams);
  const { data: perfData } = useAnalyticsQuery('managed_performance', hhParams);

  const row = useMemo(
    () => ((householdsData ?? []) as unknown as HouseholdRow[]).find((h) => h.household_id === household.householdId),
    [householdsData, household.householdId]
  );
  const alloc = (allocData ?? []) as unknown as AllocRow[];
  const holdings = (holdingsData ?? []) as unknown as HoldingRow[];
  const complex = (complexData ?? []) as unknown as ComplexRow[];
  const liquidity = (liquidityData ?? []) as unknown as LiquidityRow[];
  const categories = (categoryData ?? []) as unknown as CategoryRow[];
  const perf = ((perfData ?? []) as unknown as PerfRow[])[0];

  const isRestricted = household.accessTier === 'restricted';

  const complexTotal = useMemo(() => complex.reduce((s, c) => s + Number(c.value), 0), [complex]);
  const asOf = alloc[0]?.as_of ?? perf?.as_of ?? '';

  // Client-side holdings search + asset-class filter (mirrors the screenshot).
  const [search, setSearch] = useState('');
  const [assetClass, setAssetClass] = useState('all');
  const classes = useMemo(() => Array.from(new Set(holdings.map((h) => h.asset_class))).sort(), [holdings]);
  const filteredHoldings = useMemo(() => {
    const q = search.trim().toLowerCase();
    return holdings.filter(
      (h) =>
        (assetClass === 'all' || h.asset_class === assetClass) &&
        (!q || h.name.toLowerCase().includes(q) || h.strategy.toLowerCase().includes(q))
    );
  }, [holdings, search, assetClass]);

  const insights = useMemo(
    () => buildAssetInsights({ categories, complex, liquidity, holdings }),
    [categories, complex, liquidity, holdings]
  );

  // Deep-link: /managed-assets#complex scrolls the illiquid section into view once
  // the data has rendered.
  useEffect(() => {
    if (location.hash === '#complex' && complex.length) {
      document.getElementById('complex')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [location.hash, complex.length]);

  if (householdsLoading || !row) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-64 rounded bg-muted animate-pulse" />
        <CardSkeleton rows={4} />
      </div>
    );
  }

  const perfPositive = perf ? Number(perf.ytd_return) >= Number(perf.benchmark_ytd) : true;

  return (
    <div className="space-y-6">
      {/* Header + back */}
      <div className="space-y-2">
        <button
          type="button"
          onClick={() => void navigate(-1)}
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          <ArrowLeft size={14} /> Back
        </button>
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight text-foreground">Managed Assets</h2>
            <p className="text-sm text-muted-foreground">
              {row.name}
              {asOf ? ` · as of ${asOf}` : ''}
            </p>
          </div>
          {isRestricted && <RestrictedBadge />}
        </div>
      </div>

      {/* KPI strip — harmonized with Home (Total Managed / Held-Away / Wallet Share)
          and Trust & Estate (Complex & Illiquid = the same complex_assets total). */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KpiCard
          label="Total Managed Assets"
          value={fmtMoney(Number(row.managed_assets), { decimals: 1 })}
          sub="in custody at Meridian Partners"
          icon={Wallet}
        />
        <KpiCard
          label="Complex & Illiquid"
          value={fmtMoney(complexTotal, { decimals: 1 })}
          sub={`${complex.length} asset classes`}
          icon={Layers}
        />
        <KpiCard
          label="Est. Held-Away"
          value={fmtMoney(Number(row.held_away_assets), { decimals: 1 })}
          sub="with competitive firms"
          icon={PiggyBank}
        />
        <KpiCard
          label="Wallet Share"
          value={fmtPct(Number(row.wallet_share))}
          sub="vs. estimated potential"
          icon={PieChart}
        />
      </div>

      {/* Managed Assets section: allocation donut + light performance strip */}
      <div id="managed" className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="shadow-sm">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">In-Custody Allocation</CardTitle>
          </CardHeader>
          <CardContent>
            {alloc.length === 0 ? (
              <EmptyState message="No allocation data" />
            ) : (
              <>
                <div className="relative">
                  <DonutChart
                    data={alloc.map((a, i) => ({
                      alloc_label: a.alloc_label,
                      alloc_pct: Number(a.alloc_pct),
                      itemStyle: {
                        color: ALLOC_COLORS[i % ALLOC_COLORS.length],
                        borderWidth: 2,
                        borderColor: 'var(--card)',
                      },
                    }))}
                    colors={alloc.map((_a, i) => ALLOC_COLORS[i % ALLOC_COLORS.length])}
                    showLegend={false}
                    showLabels={false}
                    innerRadius={52}
                    height={180}
                  />
                  <div className="absolute left-[60%] top-1/2 -translate-x-1/2 -translate-y-1/2 flex flex-col items-center text-center pointer-events-none">
                    <span className="text-lg font-semibold text-foreground">
                      {fmtMoney(Number(row.managed_assets), { decimals: 1 })}
                    </span>
                    <span className="text-[10px] text-muted-foreground">In Custody</span>
                  </div>
                </div>
                <ul className="space-y-1.5 mt-2">
                  {alloc.map((a, i) => (
                    <li key={i} className="flex items-center justify-between text-xs">
                      <span className="flex items-center gap-1.5 text-foreground">
                        <span
                          className="w-2 h-2 rounded-full inline-block"
                          style={{ background: ALLOC_COLORS[i % ALLOC_COLORS.length] }}
                        />
                        {a.alloc_label}
                      </span>
                      <span className="text-muted-foreground tabular-nums">{fmtPct(Number(a.alloc_pct))}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </CardContent>
        </Card>

        {/* Light performance strip (scalars + client-side sparkline; no time-series). */}
        <Card className="shadow-sm lg:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Performance</CardTitle>
          </CardHeader>
          <CardContent>
            {!perf ? (
              <EmptyState message="No performance data" />
            ) : (
              <div className="space-y-4">
                <div className="grid grid-cols-3 gap-4">
                  <div>
                    <p className="text-xs text-muted-foreground uppercase tracking-wider">YTD Return</p>
                    <p className="text-2xl font-semibold text-foreground">{fmtSignedPct(Number(perf.ytd_return), 1)}</p>
                  </div>
                  <div>
                    <p className="text-xs text-muted-foreground uppercase tracking-wider">QTD Return</p>
                    <p className="text-2xl font-semibold text-foreground">{fmtSignedPct(Number(perf.qtd_return), 1)}</p>
                  </div>
                  <div>
                    <p className="text-xs text-muted-foreground uppercase tracking-wider">vs. Benchmark</p>
                    <p
                      className={`text-2xl font-semibold inline-flex items-center gap-1 ${
                        perfPositive ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'
                      }`}
                    >
                      {perfPositive ? <TrendingUp size={18} /> : <TrendingDown size={18} />}
                      {fmtSignedPct(Number(perf.ytd_return) - Number(perf.benchmark_ytd), 1)}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <svg width={192} height={40} viewBox="0 0 96 28" preserveAspectRatio="none" className="flex-1">
                    <path
                      d={sparklinePath(Number(perf.ytd_return))}
                      fill="none"
                      stroke={perfPositive ? '#16a34a' : '#d97706'}
                      strokeWidth={1.5}
                      vectorEffect="non-scaling-stroke"
                    />
                  </svg>
                  <span className="text-[10px] text-muted-foreground whitespace-nowrap">
                    YTD trend · benchmark {fmtSignedPct(Number(perf.benchmark_ytd), 1)}
                  </span>
                </div>
                <p className="text-[10px] text-muted-foreground">
                  Illustrative — indicative returns for the in-custody managed book.
                </p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Top Holdings + Agentic Insights */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="shadow-sm lg:col-span-2">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <CardTitle className="text-sm font-semibold">Top Holdings</CardTitle>
              <span className="text-xs text-muted-foreground">{holdings.length} holdings</span>
            </div>
            <div className="flex items-center gap-2 pt-2">
              <div className="relative flex-1 max-w-[220px]">
                <Search size={13} className="absolute left-2 top-1/2 -translate-y-1/2 text-muted-foreground" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search name…"
                  className="w-full pl-7 pr-2 py-1 text-xs rounded border border-border bg-background text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary/40"
                />
              </div>
              <select
                value={assetClass}
                onChange={(e) => setAssetClass(e.target.value)}
                className="py-1 px-2 text-xs rounded border border-border bg-background text-foreground focus:outline-none focus:ring-1 focus:ring-primary/40"
              >
                <option value="all">All classes</option>
                {classes.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
          </CardHeader>
          <CardContent>
            {holdings.length === 0 ? (
              <EmptyState message="No holdings on record for this household" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-muted-foreground border-b border-border">
                      <th className="text-left font-medium py-2">NAME</th>
                      <th className="text-left font-medium py-2 px-3">ASSET CLASS</th>
                      <th className="text-left font-medium py-2 px-3">STRATEGY</th>
                      <th className="text-right font-medium py-2">VALUE</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredHoldings.map((h) => (
                      <tr key={h.holding_id} className="border-b border-border/50 last:border-0">
                        <td className="py-2 pr-3">
                          <span className="flex items-center gap-2">
                            <span className="text-foreground">{h.name}</span>
                            {h.risk_flag === 'alert' && <RiskChip label="Alert" tone="critical" />}
                            {h.risk_flag === 'watch' && <RiskChip label="Watch" tone="warning" />}
                          </span>
                        </td>
                        <td className="py-2 px-3 text-muted-foreground">{h.asset_class}</td>
                        <td className="py-2 px-3 text-muted-foreground">{h.strategy}</td>
                        <td className="py-2 text-right tabular-nums text-foreground">
                          {fmtMoney(Number(h.aum) * 1e6, { decimals: 1 })}
                        </td>
                      </tr>
                    ))}
                    {filteredHoldings.length === 0 && (
                      <tr>
                        <td colSpan={4} className="py-6 text-center text-muted-foreground">
                          No holdings match your filter
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Agentic Insights — replaces the screenshot's "Active Alerts" panel. */}
        <Card className="shadow-sm">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold flex items-center gap-1.5">
              <AgenticIcon size={14} className="text-primary" />
              Agentic Insights
            </CardTitle>
          </CardHeader>
          <CardContent>
            {insights.length === 0 ? (
              <EmptyState message="No agentic insights for this household" />
            ) : (
              <ul className="space-y-3">
                {insights.map((ins) => {
                  const c = TONE_CLASSES[ins.tone];
                  return (
                    <li key={ins.kind} className={`rounded-lg border ${c.border} ${c.bg} p-3`}>
                      <p className={`text-[10px] font-semibold uppercase tracking-wider ${c.text}`}>{ins.eyebrow}</p>
                      <p className="text-sm font-semibold text-foreground leading-snug mt-0.5">{ins.title}</p>
                      <p className="text-xs text-muted-foreground mt-1 leading-snug">{ins.body}</p>
                      <div className="mt-2 flex items-center justify-between text-[10px]">
                        <span className="text-muted-foreground">{ins.chipLabel}</span>
                        <span className={`font-semibold ${c.text}`}>{ins.chipValue}</span>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Complex & Illiquid Assets — harmonized with Trust & Estate's "Complex
          Assets Overview" (same complex_assets query, total, and color ramp). */}
      <Card id="complex" className="shadow-sm scroll-mt-4">
        <CardHeader className="pb-2">
          <div className="flex items-center gap-2">
            <CardTitle className="text-sm font-semibold">Complex &amp; Illiquid Assets</CardTitle>
            <span className="text-[10px] px-2 py-0.5 rounded border border-border bg-muted text-muted-foreground font-medium">
              {complex.length} Assets
            </span>
          </div>
        </CardHeader>
        <CardContent>
          {complex.length === 0 ? (
            <EmptyState message="No complex assets" />
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-center">
              <div className="relative">
                <DonutChart
                  data={complex.map((c, i) => ({
                    asset_class: c.asset_class,
                    value: Number(c.value),
                    itemStyle: {
                      color: COMPLEX_COLORS[i % COMPLEX_COLORS.length],
                      borderWidth: 2,
                      borderColor: 'var(--card)',
                    },
                  }))}
                  colors={complex.map((_c, i) => COMPLEX_COLORS[i % COMPLEX_COLORS.length])}
                  showLegend={false}
                  showLabels={false}
                  innerRadius={52}
                  height={200}
                />
                <div className="absolute left-[60%] top-1/2 -translate-x-1/2 -translate-y-1/2 flex flex-col items-center text-center pointer-events-none">
                  <span className="text-lg font-semibold text-foreground">
                    {fmtMoney(complexTotal, { decimals: 1 })}
                  </span>
                  <span className="text-[10px] text-muted-foreground">Total Value</span>
                </div>
              </div>
              <div>
                <ul className="space-y-1.5">
                  {complex.map((c, i) => (
                    <li key={i} className="flex items-center justify-between text-xs">
                      <span className="flex items-center gap-1.5 text-foreground">
                        <span
                          className="w-2 h-2 rounded-full inline-block"
                          style={{ background: COMPLEX_COLORS[i % COMPLEX_COLORS.length] }}
                        />
                        {c.asset_class}
                      </span>
                      <span className="text-muted-foreground tabular-nums">
                        {fmtMoney(Number(c.value), { decimals: 1 })} · {fmtPct(Number(c.pct))}
                      </span>
                    </li>
                  ))}
                </ul>
                {liquidity.length > 0 && (
                  <p className="text-[11px] text-muted-foreground mt-3 border-t border-border pt-2">
                    Readily available liquidity:{' '}
                    <span className="text-foreground font-medium">
                      {fmtMoney(
                        liquidity.reduce((s, l) => s + Number(l.available), 0),
                        { decimals: 1 }
                      )}
                    </span>
                    {liquidity.find((l) => l.sufficiency_note)?.sufficiency_note
                      ? ` — ${liquidity.find((l) => l.sufficiency_note)?.sufficiency_note}.`
                      : ''}
                  </p>
                )}
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function RiskChip({ label, tone }: { label: string; tone: Tone }) {
  const c = TONE_CLASSES[tone];
  return <span className={`text-[9px] px-1.5 py-0.5 rounded border font-medium ${c.badge}`}>{label}</span>;
}
