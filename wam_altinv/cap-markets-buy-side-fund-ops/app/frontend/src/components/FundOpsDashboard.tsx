import { useState, useRef, useEffect, Component, ReactNode } from 'react';
import { useApi, formatCurrency, getAIHeaders } from '../hooks/useApi';
import { STATUS_COLORS, SERIES_BLUE, SERIES_TEAL } from '../theme/colors';
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend,
} from 'recharts';
import { X, ArrowUpRight, ArrowDownRight, AlertTriangle, CheckCircle2, Layers, Sparkles, Send, ChevronRight, Sun } from 'lucide-react';
import { renderMarkdown } from '../utils/markdown';
import LoadingSpinner from './LoadingSpinner';
import MorningBrief from './MorningBrief';

interface FundRow {
  fund_id: string; fund_name: string; strategy: string; aum_millions: number;
  currency: string; custodian: string; accounting_system: string; as_of_date: string;
  nav_usd: number; prior_nav_usd: number; daily_change_usd: number; daily_change_pct: number;
  custodian_nav_usd: number; nav_diff_usd: number; nav_diff_bps: number; nav_per_share: number;
  open_breaks: number; resolved_breaks: number; escalated_breaks: number; recon_status: string;
}

interface Dashboard {
  as_of_date: string;
  kpis: Record<string, number>;
  breaks_by_custodian: { custodian: string; open_breaks: number; escalated: number }[];
  funds: FundRow[];
}

interface LineageComponent {
  component_name: string; component_type: string; value_usd: number;
  source_name: string; source_kind: string; source_timestamp: string;
}

/** Compute a "nice" domain + evenly-spaced tick array for a numeric axis so
 *  Recharts renders consistent gridlines instead of auto-picked uneven values. */
function niceAxis(min: number, max: number, count = 5): { domain: [number, number]; ticks: number[] } {
  if (!isFinite(min) || !isFinite(max) || min === max) {
    const base = isFinite(min) ? min : 0;
    return { domain: [base - 1, base + 1], ticks: [base - 1, base, base + 1] };
  }
  const rawStep = (max - min) / (count - 1);
  const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const norm = rawStep / mag;
  const niceNorm = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10;
  const step = niceNorm * mag;
  const niceMin = Math.floor(min / step) * step;
  const niceMax = Math.ceil(max / step) * step;
  const ticks: number[] = [];
  for (let v = niceMin; v <= niceMax + step / 2; v += step) ticks.push(Math.round(v));
  return { domain: [niceMin, niceMax], ticks };
}

function StatusChip({ status }: { status: string }) {
  const label = status === 'clean' ? 'Clean' : status === 'escalated' ? 'Escalated' : 'Breaks Open';
  const color = STATUS_COLORS[status] || '#6b7280';
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium"
          style={{ backgroundColor: `${color}18`, color }}>
      <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: color }} />
      {label}
    </span>
  );
}

function Kpi({ label, value, sub, tone, onClick }: { label: string; value: string; sub?: string; tone?: 'good' | 'warn' | 'bad'; onClick?: () => void }) {
  const toneColor = tone === 'bad' ? 'text-red-600' : tone === 'warn' ? 'text-amber-600' : tone === 'good' ? 'text-green-600' : 'text-gray-900';
  return (
    <div className={`card p-4 relative ${onClick ? 'cursor-pointer hover:border-acorn-300 hover:shadow-md transition-all group' : ''}`}
         onClick={onClick}>
      <p className="text-xs text-gray-500 uppercase tracking-wide">{label}</p>
      <p className={`text-2xl font-bold mt-1 ${toneColor}`}>{value}</p>
      {sub && <p className="text-xs text-gray-400 mt-1">{sub}</p>}
      {onClick && <ChevronRight size={14} className="absolute top-3 right-3 text-gray-300 group-hover:text-acorn-500 transition-colors" />}
    </div>
  );
}

export type KpiKey = 'total_nav' | 'recon_variance' | 'aum_reconciled' | 'open_breaks' | 'avg_resolution' | 'active_return';

interface QueueBreak {
  break_id: string; fund_id: string; fund_name: string; break_type: string;
  amount_usd: number; severity: string; status: string; proposed_resolution: string;
  resolution_source: string;
}

export default function FundOpsDashboard() {
  const { data, loading } = useApi<Dashboard>('/api/fund-ops/dashboard');
  const { data: queueRaw } = useApi<QueueBreak[]>('/api/breaks/queue');
  const openQueue = (queueRaw || []).filter((b) => b.status === 'open' || b.status === 'escalated');
  const [drillFund, setDrillFund] = useState<FundRow | null>(null);
  const [activeKpi, setActiveKpi] = useState<KpiKey | null>(null);
  const [inspectFundId, setInspectFundId] = useState<string | null>(null);
  const [briefOpen, setBriefOpen] = useState(false);

  if (loading && !data) return <LoadingSpinner />;
  if (!data) return <div className="card p-8 text-gray-500">No data available.</div>;

  const k = data.kpis;
  const inspectFund = data.funds.find((f) => f.fund_id === inspectFundId) || data.funds[0];

  return (
    <div className="space-y-6">
      {/* View header — Morning Brief action */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-gray-900">Fund Operations — {data.as_of_date}</h2>
          <p className="text-xs text-gray-400">NAV integrity, reconciliation, and the open break queue at a glance.</p>
        </div>
        <button onClick={() => setBriefOpen(true)} data-tour="morning-brief"
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-acorn-500 text-white hover:bg-acorn-600 transition-colors shadow-sm">
          <Sun size={14} /> Morning Brief
        </button>
      </div>

      {briefOpen && (
        <MorningBrief asOfDate={data.as_of_date} kpis={data.kpis} funds={data.funds}
                      breaks={openQueue} onClose={() => setBriefOpen(false)} />
      )}


      {/* KPI row — CFO integrity set; each card opens a detail overlay with an embedded assistant */}
      <div className="grid grid-cols-2 md:grid-cols-6 gap-4" data-tour="kpi-row">
        <Kpi label="Total NAV" value={formatCurrency(k.total_nav)}
             sub={`${k.nav_daily_change_pct >= 0 ? '▲ +' : '▼ '}${k.nav_daily_change_pct.toFixed(2)}% today`}
             tone={k.nav_daily_change_pct >= 0 ? 'good' : 'bad'} onClick={() => setActiveKpi('total_nav')} />
        <Kpi label="Recon Variance" value={`${k.recon_variance_bps.toFixed(1)} bps`}
             sub={`${formatCurrency(k.recon_variance_usd)} vs custodian`}
             tone={k.recon_variance_bps >= 15 ? 'warn' : 'good'} onClick={() => setActiveKpi('recon_variance')} />
        <Kpi label="AUM Reconciled" value={`${k.aum_reconciled_pct.toFixed(0)}%`}
             sub={`${formatCurrency(k.aum_pending)} pending`}
             tone={k.aum_pending === 0 ? 'good' : 'warn'} onClick={() => setActiveKpi('aum_reconciled')} />
        <Kpi label="Open Breaks" value={String(k.open_breaks)} sub={`${formatCurrency(k.dollar_at_risk)} at risk`}
             tone={k.escalated_breaks > 0 ? 'bad' : k.open_breaks > 0 ? 'warn' : 'good'} onClick={() => setActiveKpi('open_breaks')} />
        <Kpi label="Avg Resolution" value={`${k.avg_resolution_hours.toFixed(1)}h`} sub={`SLA ${k.sla_hours}h`}
             tone={k.avg_resolution_hours <= k.sla_hours ? 'good' : 'warn'} onClick={() => setActiveKpi('avg_resolution')} />
        <Kpi label="Active Return" value={`${k.active_return_bps >= 0 ? '+' : ''}${k.active_return_bps.toFixed(0)} bps`}
             sub="vs benchmark" tone={k.active_return_bps >= 0 ? 'good' : 'bad'} onClick={() => setActiveKpi('active_return')} />
      </div>

      {/* Fund grid — NAV by fund daily snapshot */}
      <div className="card overflow-hidden">
        <div className="px-4 py-3 border-b border-hairline flex items-center justify-between">
          <h2 className="text-sm font-semibold text-gray-700">NAV by Fund — Daily Snapshot ({data.as_of_date})</h2>
          <span className="text-xs text-gray-500">Click a row to inspect its NAV lineage below · click the NAV cell to open full trace</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr>
                <th className="table-header">Fund</th>
                <th className="table-header">Strategy</th>
                <th className="table-header">Custodian</th>
                <th className="table-header text-right">NAV</th>
                <th className="table-header text-right">Daily Δ</th>
                <th className="table-header text-right">Diff (bps)</th>
                <th className="table-header text-right">Breaks</th>
                <th className="table-header">Status</th>
              </tr>
            </thead>
            <tbody>
              {data.funds.map((f) => (
                <tr key={f.fund_id} onClick={() => { setInspectFundId(f.fund_id); setDrillFund(f); }}
                    className={`cursor-pointer transition-colors ${inspectFund.fund_id === f.fund_id ? 'bg-acorn-600/15' : 'hover:bg-black/5'}`}>
                  <td className="table-cell font-medium text-gray-900">{f.fund_name}</td>
                  <td className="table-cell text-gray-400">{f.strategy}</td>
                  <td className="table-cell text-gray-400">{f.custodian}</td>
                  <td className="table-cell-num">{formatCurrency(f.nav_usd)}</td>
                  <td className={`table-cell-num ${f.daily_change_pct >= 0 ? 'text-green-600' : 'text-red-600'}`}>
                    <span className="inline-flex items-center gap-0.5">
                      {f.daily_change_pct >= 0 ? <ArrowUpRight size={12} /> : <ArrowDownRight size={12} />}
                      {f.daily_change_pct >= 0 ? '+' : ''}{f.daily_change_pct.toFixed(2)}%
                    </span>
                  </td>
                  <td className={`table-cell-num ${Math.abs(f.nav_diff_bps) >= 35 ? 'text-amber-500 font-semibold' : 'text-gray-500'}`}>
                    {f.nav_diff_bps >= 0 ? '+' : ''}{f.nav_diff_bps.toFixed(1)}
                  </td>
                  <td className="table-cell-num">
                    {f.open_breaks > 0
                      ? <span className="text-amber-500 font-medium">{f.open_breaks} open</span>
                      : <span className="inline-flex items-center gap-1 text-green-600"><CheckCircle2 size={12} /> 0</span>}
                  </td>
                  <td className="table-cell"><StatusChip status={f.recon_status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Morning-View band: Open Break Queue + persistent NAV Lineage */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Open Break Queue preview */}
        <div className="card overflow-hidden self-start">
          <div className="px-4 py-3 border-b border-hairline flex items-center justify-between">
            <h3 className="text-sm font-semibold text-gray-700 flex items-center gap-1.5"><AlertTriangle size={14} className="text-amber-500" /> Open Break Queue</h3>
            <span className="text-xs text-gray-500">{(openQueue || []).length} open</span>
          </div>
          <div className="divide-y divide-hairline max-h-[360px] overflow-y-auto">
            {(openQueue || []).slice(0, 8).map((b) => (
              <button key={b.break_id} onClick={() => setDrillFund(data.funds.find((f) => f.fund_id === b.fund_id) || null)}
                className="w-full text-left px-4 py-2.5 hover:bg-black/5 transition-colors">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-gray-900">{b.fund_name}</span>
                  <span className="text-sm font-mono text-gray-700">{formatCurrency(b.amount_usd, false)}</span>
                </div>
                <div className="flex items-center gap-2 mt-0.5">
                  <span className="text-xs px-1.5 py-0.5 rounded" style={{ backgroundColor: `${STATUS_COLORS.breaks_open}22`, color: STATUS_COLORS.breaks_open }}>{b.break_type.replace('_', ' ')}</span>
                  <span className="text-xs text-acorn-500 inline-flex items-center gap-1"><Sparkles size={10} /> AI proposed</span>
                </div>
              </button>
            ))}
            {(openQueue || []).length === 0 && <p className="px-4 py-6 text-sm text-gray-500 text-center">No open breaks — all funds reconciled.</p>}
          </div>
        </div>

        {/* Persistent NAV Lineage panel */}
        <InlineLineage fund={inspectFund} />
      </div>

      {/* Lakeflow governance strip */}
      <div className="rounded-lg border border-hairline bg-acorn-600/10 px-4 py-2.5 flex items-center gap-4 text-xs text-gray-400">
        <span className="inline-flex items-center gap-1.5 text-green-600"><span className="w-1.5 h-1.5 rounded-full bg-green-400 animate-pulse" /> Lakeflow morning ingest complete</span>
        <span className="text-gray-600">·</span>
        <span>Delta Tables — single governed NAV store</span>
        <span className="text-gray-600">·</span>
        <span>Unity Catalog lineage active</span>
      </div>

      {drillFund && (
        <DrawerErrorBoundary onClose={() => setDrillFund(null)}>
          <LineageOverlay fund={drillFund} onClose={() => setDrillFund(null)} />
        </DrawerErrorBoundary>
      )}

      {activeKpi && (
        <DrawerErrorBoundary onClose={() => setActiveKpi(null)}>
          <KpiOverlay kpiKey={activeKpi} data={data} onClose={() => setActiveKpi(null)} />
        </DrawerErrorBoundary>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Error boundary — a runtime error in the drawer must not silently no-op the
// click; show a visible fallback drawer instead.
// ---------------------------------------------------------------------------
class DrawerErrorBoundary extends Component<{ onClose: () => void; children: ReactNode }, { error: boolean }> {
  state = { error: false };
  static getDerivedStateFromError() { return { error: true }; }
  componentDidCatch(err: unknown) { console.error('NAV lineage drawer error:', err); }
  render() {
    if (this.state.error) {
      return (
        <div className="fixed inset-0 z-[10001] flex justify-end">
          <div className="absolute inset-0 bg-black/40" onClick={this.props.onClose} />
          <div className="relative w-full max-w-md bg-surface shadow-2xl p-6">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-lg font-bold text-gray-900">NAV Lineage</h2>
              <button onClick={this.props.onClose} className="text-gray-400 hover:text-gray-600"><X size={20} /></button>
            </div>
            <p className="text-sm text-gray-600">Could not render the lineage detail. Please try again.</p>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

// ---------------------------------------------------------------------------
// Persistent inline NAV lineage panel (Morning-View band, right column)
// ---------------------------------------------------------------------------
function InlineLineage({ fund }: { fund: FundRow }) {
  const { data: lineage } = useApi<{ components: LineageComponent[]; total: number }>(`/api/fund-ops/nav-lineage/${fund.fund_id}`);
  const components = lineage?.components || [];
  return (
    <div className="card overflow-hidden self-start">
      <div className="px-4 py-3 border-b border-hairline flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-700 flex items-center gap-1.5"><Layers size={14} className="text-acorn-500" /> NAV Lineage — {fund.fund_name}</h3>
        <span className="text-xs text-gray-500">click a fund to inspect</span>
      </div>
      <div className="p-4 space-y-3">
        <div className="grid grid-cols-3 gap-2 text-center">
          <div><p className="text-[10px] text-gray-500 uppercase">Internal</p><p className="text-sm font-bold text-gray-900">{formatCurrency(fund.nav_usd)}</p></div>
          <div><p className="text-[10px] text-gray-500 uppercase">Custodian</p><p className="text-sm font-bold text-gray-900">{formatCurrency(fund.custodian_nav_usd)}</p></div>
          <div><p className="text-[10px] text-gray-500 uppercase">Diff</p><p className={`text-sm font-bold ${Math.abs(fund.nav_diff_bps) >= 35 ? 'text-amber-500' : 'text-green-600'}`}>{fund.nav_diff_bps >= 0 ? '+' : ''}{fund.nav_diff_bps.toFixed(1)} bps</p></div>
        </div>
        <table className="w-full">
          <tbody>
            {components.map((c, i) => (
              <tr key={i} className="border-t border-hairline">
                <td className="py-1.5 text-sm text-gray-700">{c.component_name}</td>
                <td className="py-1.5 text-sm text-right font-mono text-gray-700">{formatCurrency(c.value_usd)}</td>
                <td className="py-1.5 text-xs text-gray-500 text-right pl-3">{c.source_name}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-[11px] text-gray-500">Every figure traced from raw custodian / pricing feed to displayed NAV via Unity Catalog.</p>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// NAV lineage drill-down overlay
// ---------------------------------------------------------------------------
function LineageOverlay({ fund, onClose }: { fund: FundRow; onClose: () => void }) {
  const { data: lineage } = useApi<{ components: LineageComponent[]; total: number }>(`/api/fund-ops/nav-lineage/${fund.fund_id}`);
  const { data: trend } = useApi<{ as_of_date: string; nav_usd: number; custodian_nav_usd: number }[]>(`/api/fund-ops/nav-trend/${fund.fund_id}`);

  const trendData = (trend || []).map((t) => ({
    date: t.as_of_date.slice(5),
    Internal: Math.round(t.nav_usd / 1e6),
    Custodian: Math.round(t.custodian_nav_usd / 1e6),
  }));

  const navAxis = (() => {
    if (trendData.length === 0) return { domain: [0, 1] as [number, number], ticks: [0, 1] };
    let lo = Infinity, hi = -Infinity;
    for (const d of trendData) { lo = Math.min(lo, d.Internal, d.Custodian); hi = Math.max(hi, d.Internal, d.Custodian); }
    return niceAxis(lo, hi, 6);
  })();

  const seed = `Explain ${fund.fund_name}'s NAV: how do the components build to the total, and why does it differ from the custodian by ${fund.nav_diff_bps.toFixed(1)} bps?`;

  return (
    <div className="fixed inset-0 z-[10001] bg-black/50 flex items-center justify-center p-6" onClick={onClose}>
      <div className="bg-surface rounded-xl shadow-2xl max-w-5xl w-full max-h-[88vh] flex flex-col overflow-hidden"
           onClick={(e) => e.stopPropagation()} style={{ animation: 'modal-in 0.2s ease-out' }}>
        <div className="flex items-start justify-between px-6 py-4 border-b border-hairline flex-shrink-0">
          <div>
            <h2 className="text-lg font-bold text-gray-900">{fund.fund_name}</h2>
            <p className="text-sm text-gray-500">NAV lineage — every component traced to its source system</p>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700"><X size={20} /></button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-[1.5fr_1fr] min-h-0 flex-1">
          <div className="p-6 space-y-6 overflow-y-auto">
            {/* NAV vs custodian summary */}
            <div className="grid grid-cols-3 gap-4">
              <div className="card p-4">
                <p className="text-xs text-gray-500 uppercase">Internal NAV</p>
                <p className="text-xl font-bold text-gray-900">{formatCurrency(fund.nav_usd)}</p>
              </div>
              <div className="card p-4">
                <p className="text-xs text-gray-500 uppercase">Custodian NAV</p>
                <p className="text-xl font-bold text-gray-900">{formatCurrency(fund.custodian_nav_usd)}</p>
              </div>
              <div className="card p-4">
                <p className="text-xs text-gray-500 uppercase">Difference</p>
                <p className={`text-xl font-bold ${Math.abs(fund.nav_diff_bps) >= 35 ? 'text-amber-600' : 'text-green-600'}`}>
                  {fund.nav_diff_bps >= 0 ? '+' : ''}{fund.nav_diff_bps.toFixed(1)} bps
                </p>
              </div>
            </div>

            {/* Component lineage */}
            <div>
              <h3 className="text-sm font-semibold text-gray-700 flex items-center gap-1.5 mb-2">
                <Layers size={14} className="text-acorn-500" /> NAV Components &amp; Sources
              </h3>
              <div className="card overflow-hidden">
                <table className="w-full">
                  <thead>
                    <tr>
                      <th className="table-header">Component</th>
                      <th className="table-header text-right">Value</th>
                      <th className="table-header">Source</th>
                      <th className="table-header">Kind</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(lineage?.components || []).map((c, i) => (
                      <tr key={i} className="hover:bg-black/5">
                        <td className="table-cell font-medium text-gray-900">{c.component_name}</td>
                        <td className="table-cell-num">{formatCurrency(c.value_usd)}</td>
                        <td className="table-cell text-gray-700">{c.source_name}</td>
                        <td className="table-cell text-gray-500 text-xs">{c.source_kind}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="text-xs text-gray-400 mt-1">
                Every figure is governed in Unity Catalog and traceable from the raw custodian / pricing feed to this displayed NAV.
              </p>
            </div>

            {/* NAV trend */}
            {trendData.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-gray-700 mb-2">Internal vs Custodian NAV ($M)</h3>
                <div className="card p-4" style={{ height: 240 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={trendData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                      <XAxis dataKey="date" tick={{ fontSize: 10, fill: "#64748b" }} interval={Math.ceil(trendData.length / 8)} />
                      <YAxis
                        tick={{ fontSize: 10, fill: "#64748b" }} width={60}
                        domain={navAxis.domain}
                        ticks={navAxis.ticks}
                        allowDecimals={false}
                        tickFormatter={(v: number) => `$${v.toLocaleString()}M`}
                      />
                      <Tooltip formatter={(v: number) => [`$${v.toLocaleString()}M`, '']} />
                      <Legend />
                      <Line type="monotone" dataKey="Internal" stroke={SERIES_BLUE} dot={false} strokeWidth={2} />
                      <Line type="monotone" dataKey="Custodian" stroke={SERIES_TEAL} dot={false} strokeWidth={1.5} strokeDasharray="4 2" />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <p className="text-xs text-gray-400 mt-1">Custodian's independent NAV tracks the firm's internal NAV; the gap is the reconciliation variance.</p>
              </div>
            )}
          </div>
          <div className="border-t md:border-t-0 md:border-l border-hairline min-h-0">
            <MiniAssistant kpis={{}} funds={[fund]} seed={seed} />
          </div>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// KPI detail overlay — deeper info per top-level card + embedded assistant
// ---------------------------------------------------------------------------
const KPI_META: Record<KpiKey, { title: string; subtitle: string; seed: string }> = {
  total_nav: { title: 'Total NAV', subtitle: 'Net asset value across all funds, with daily change', seed: 'Explain the total NAV and today\'s move — which funds contribute most?' },
  recon_variance: { title: 'NAV Reconciliation Variance', subtitle: 'Difference between internal and custodian NAV', seed: 'Explain the NAV reconciliation variance — which funds diverge most from their custodian and why?' },
  aum_reconciled: { title: 'AUM Reconciled vs Pending', subtitle: 'Share of AUM that reconciles cleanly vs pending review', seed: 'Explain AUM reconciled vs pending — which funds are pending and why?' },
  open_breaks: { title: 'Open Breaks & Exposure', subtitle: 'Open reconciliation exceptions by custodian and fund, and $ at risk', seed: 'Summarize the open breaks and exposure — which custodians and funds are driving them?' },
  avg_resolution: { title: 'Average Resolution Time', subtitle: 'Time to resolve breaks vs the SLA', seed: 'Explain the average break resolution time vs SLA and how AI is helping.' },
  active_return: { title: 'Active Return vs Benchmark', subtitle: 'AUM-weighted active return, latest period', seed: 'Explain the active return vs benchmark — which funds are adding or detracting alpha?' },
};

function KpiOverlay({ kpiKey, data, onClose }: { kpiKey: KpiKey; data: Dashboard; onClose: () => void }) {
  const meta = KPI_META[kpiKey];
  const k = data.kpis;
  const funds = data.funds;

  const body = (() => {
    switch (kpiKey) {
      case 'total_nav':
        return (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <StatCard label="Total NAV" value={formatCurrency(k.total_nav)} sub={`${k.fund_count} funds`} />
              <StatCard label="Today" value={`${k.nav_daily_change_pct >= 0 ? '+' : ''}${k.nav_daily_change_pct.toFixed(2)}%`}
                tone={k.nav_daily_change_pct >= 0 ? 'good' : 'warn'} />
            </div>
            <DetailTable title="NAV by fund" headers={['Fund', 'NAV', 'Daily Δ']}
              rows={funds.map((f) => [f.fund_name, formatCurrency(f.nav_usd), `${f.daily_change_pct >= 0 ? '+' : ''}${f.daily_change_pct.toFixed(2)}%`])} />
          </div>
        );
      case 'recon_variance':
        return (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <StatCard label="Variance vs custodian" value={`${k.recon_variance_bps.toFixed(1)} bps`} tone={k.recon_variance_bps >= 15 ? 'warn' : 'good'} />
              <StatCard label="Unreconciled $" value={formatCurrency(k.recon_variance_usd)} />
            </div>
            <DetailTable title="Variance by fund" headers={['Fund', 'Diff ($)', 'Diff (bps)']}
              rows={[...funds].sort((a, b) => Math.abs(b.nav_diff_bps) - Math.abs(a.nav_diff_bps))
                .map((f) => [f.fund_name, formatCurrency(f.nav_diff_usd), `${f.nav_diff_bps >= 0 ? '+' : ''}${f.nav_diff_bps.toFixed(1)}`])} />
          </div>
        );
      case 'aum_reconciled': {
        const clean = funds.filter((f) => f.recon_status === 'clean');
        const pending = funds.filter((f) => f.recon_status !== 'clean');
        return (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <StatCard label="Reconciled (clean)" value={formatCurrency(k.aum_reconciled)} sub={`${clean.length} funds`} tone="good" />
              <StatCard label="Pending review" value={formatCurrency(k.aum_pending)} sub={`${pending.length} funds`} tone="warn" />
            </div>
            <DetailTable title="Pending funds" headers={['Fund', 'NAV', 'Status']}
              rows={pending.map((f) => [f.fund_name, formatCurrency(f.nav_usd), f.recon_status.replace('_', ' ')])} />
          </div>
        );
      }
      case 'open_breaks':
        return (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-3">
              <StatCard label="Open" value={String(k.open_breaks)} tone={k.open_breaks > 0 ? 'warn' : 'good'} />
              <StatCard label="Escalated" value={String(k.escalated_breaks)} tone={k.escalated_breaks > 0 ? 'warn' : 'good'} />
              <StatCard label="$ at risk" value={formatCurrency(k.dollar_at_risk)} />
            </div>
            <div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">By custodian</h4>
              <div className="grid grid-cols-2 gap-3">
                {(data.breaks_by_custodian || []).map((c) => (
                  <div key={c.custodian} className="rounded-lg border border-gray-200 px-3 py-2">
                    <p className="text-sm font-medium text-gray-800">{c.custodian}</p>
                    <div className="flex items-baseline gap-2 mt-1">
                      <span className={`text-xl font-bold ${c.open_breaks > 0 ? 'text-amber-600' : 'text-green-600'}`}>{c.open_breaks}</span>
                      <span className="text-xs text-gray-400">open</span>
                      {c.escalated > 0 && <span className="text-xs text-red-600 font-medium">· {c.escalated} escalated</span>}
                    </div>
                  </div>
                ))}
              </div>
            </div>
            <DetailTable title="By fund" headers={['Fund', 'Open', 'Escalated']}
              rows={funds.filter((f) => f.open_breaks > 0).map((f) => [f.fund_name, String(f.open_breaks), String(f.escalated_breaks)])} />
          </div>
        );
      case 'avg_resolution':
        return (
          <div className="space-y-3">
            <div className="grid grid-cols-3 gap-3">
              <StatCard label="Avg resolution" value={`${k.avg_resolution_hours.toFixed(1)}h`} tone={k.avg_resolution_hours <= k.sla_hours ? 'good' : 'warn'} />
              <StatCard label="SLA" value={`${k.sla_hours}h`} />
              <StatCard label="AI straight-through" value={`${k.machine_resolution_pct.toFixed(0)}%`} tone="good" />
            </div>
            <p className="text-xs text-gray-500">
              {k.resolved_breaks} breaks resolved · {k.material_open} material still open. AI resolution keeps the average well inside the {k.sla_hours}h SLA — vs the 2–3 day manual benchmark.
            </p>
          </div>
        );
      case 'active_return':
        return (
          <div className="space-y-4">
            <StatCard label="AUM-weighted active return" value={`${k.active_return_bps >= 0 ? '+' : ''}${k.active_return_bps.toFixed(0)} bps`}
              sub="latest period, vs benchmark" tone={k.active_return_bps >= 0 ? 'good' : 'warn'} />
            <p className="text-xs text-gray-500">Full attribution (allocation / selection / interaction, by fund / strategy / PM, with security-level drill-down) is on the Attribution tab.</p>
          </div>
        );
    }
  })();

  return (
    <div className="fixed inset-0 z-[10001] bg-black/50 flex items-center justify-center p-6" onClick={onClose}>
      <div className="bg-surface rounded-xl shadow-2xl max-w-5xl w-full max-h-[88vh] flex flex-col overflow-hidden"
           onClick={(e) => e.stopPropagation()} style={{ animation: 'modal-in 0.2s ease-out' }}>
        <div className="flex items-start justify-between px-6 py-4 border-b border-hairline flex-shrink-0">
          <div>
            <h2 className="text-lg font-bold text-gray-900">{meta.title}</h2>
            <p className="text-sm text-gray-500">{meta.subtitle}</p>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700"><X size={20} /></button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-[1.5fr_1fr] min-h-0 flex-1">
          <div className="p-6 space-y-6 overflow-y-auto">{body}</div>
          <div className="border-t md:border-t-0 md:border-l border-hairline min-h-0">
            <MiniAssistant kpis={k} funds={funds} seed={meta.seed} />
          </div>
        </div>
      </div>
    </div>
  );
}

function StatCard({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: 'good' | 'warn' }) {
  const c = tone === 'good' ? 'text-green-600' : tone === 'warn' ? 'text-amber-600' : 'text-gray-900';
  return (
    <div className="card p-4">
      <p className="text-xs text-gray-500 uppercase">{label}</p>
      <p className={`text-xl font-bold mt-1 ${c}`}>{value}</p>
      {sub && <p className="text-xs text-gray-400 mt-1">{sub}</p>}
    </div>
  );
}

function DetailTable({ title, headers, rows }: { title: string; headers: string[]; rows: string[][] }) {
  return (
    <div>
      <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">{title}</h4>
      <div className="card overflow-hidden">
        <table className="w-full">
          <thead><tr>{headers.map((h, i) => <th key={i} className={`table-header ${i > 0 ? 'text-right' : ''}`}>{h}</th>)}</tr></thead>
          <tbody>
            {rows.length === 0 ? (
              <tr><td className="table-cell text-xs text-gray-400" colSpan={headers.length}>None.</td></tr>
            ) : rows.map((r, i) => (
              <tr key={i} className="hover:bg-gray-50">
                {r.map((cell, j) => <td key={j} className={j === 0 ? 'table-cell font-medium' : 'table-cell-num'}>{cell}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// Compact embedded assistant, scoped to a KPI; reuses /api/portfolio-summary.
function MiniAssistant({ kpis, funds, seed }: { kpis: Record<string, number>; funds: FundRow[]; seed: string }) {
  const [messages, setMessages] = useState<{ role: 'user' | 'assistant'; content: string }[]>([]);
  const [input, setInput] = useState('');
  const [streaming, setStreaming] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages]);

  const send = async (prompt: string) => {
    if (!prompt.trim() || streaming) return;
    const next = [...messages, { role: 'user' as const, content: prompt }];
    setMessages(next);
    setInput('');
    setStreaming(true);
    try {
      const res = await fetch('/api/portfolio-summary', {
        method: 'POST', headers: getAIHeaders(),
        body: JSON.stringify({ kpis, funds, messages: next }),
      });
      const reader = res.body?.getReader();
      if (!reader) return;
      const decoder = new TextDecoder();
      let full = '';
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        for (const line of decoder.decode(value, { stream: true }).split('\n')) {
          if (line.startsWith('data: ') && line.trim() !== 'data: [DONE]') {
            try { const p = JSON.parse(line.slice(6)); if (p.content) { full += p.content; setMessages([...next, { role: 'assistant', content: full }]); } } catch { /* noop */ }
          }
        }
      }
    } finally { setStreaming(false); }
  };

  return (
    <div className="flex flex-col h-full min-h-0 bg-canvas/40">
      <div className="flex items-center gap-1.5 px-4 py-3 border-b border-hairline text-sm font-semibold text-acorn-400 flex-shrink-0">
        <Sparkles size={14} /> Ask about this metric
      </div>
      <div className="flex-1 min-h-0 overflow-y-auto px-4 py-3 space-y-2">
        {messages.length === 0 && (
          <button onClick={() => send(seed)} disabled={streaming}
            className="text-left text-xs bg-acorn-500/10 text-acorn-300 border border-acorn-500/30 rounded-lg px-3 py-2 hover:bg-acorn-500/20 w-full">
            {seed}
          </button>
        )}
        {messages.map((m, i) => (
          <div key={i} className={m.role === 'user' ? 'ml-6' : 'mr-1'}>
            <div className={`rounded-lg px-3 py-2 text-sm ${m.role === 'user' ? 'bg-acorn-500/20 text-gray-900' : 'bg-elevated text-gray-700'}`}>
              {m.role === 'assistant'
                ? <div className="prose prose-sm max-w-none" dangerouslySetInnerHTML={{ __html: renderMarkdown(m.content) }} />
                : m.content}
            </div>
          </div>
        ))}
        {streaming && messages[messages.length - 1]?.role === 'user' && (
          <div className="flex items-center gap-2 text-sm text-gray-500"><div className="w-4 h-4 border-2 border-acorn-500/40 border-t-acorn-400 rounded-full animate-spin" /> Analyzing…</div>
        )}
        <div ref={endRef} />
      </div>
      <div className="flex items-center gap-2 px-4 py-3 border-t border-hairline flex-shrink-0">
        <input value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && send(input)}
          placeholder="Ask a follow-up…" disabled={streaming}
          className="flex-1 text-sm bg-surface border border-hairline text-gray-900 rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-acorn-500 placeholder:text-gray-500" />
        <button onClick={() => send(input)} disabled={streaming || !input.trim()}
          className="flex items-center gap-1.5 px-3 py-2 bg-acorn-500 text-white rounded-lg text-sm font-medium hover:bg-acorn-400 disabled:opacity-50">
          <Send size={14} />
        </button>
      </div>
    </div>
  );
}
