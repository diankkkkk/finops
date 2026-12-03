import { useEffect, useState } from 'react';
import { useApi, formatCurrency } from '../hooks/useApi';
import { fetchConfig, buildDashboardUrl, buildGenieUrl, WorkspaceConfig } from '../hooks/useConfig';
import { STATUS_COLORS, BREAK_TYPE_COLORS, POSITIVE_COLOR, NEGATIVE_COLOR, SERIES_BLUE, SERIES_TEAL, SERIES_AMBER } from '../theme/colors';
import {
  BarChart, Bar, LineChart, Line, PieChart, Pie, Cell, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid, Legend, ReferenceLine,
} from 'recharts';
import { BarChart3, ExternalLink, MessageSquare } from 'lucide-react';
import LoadingSpinner from './LoadingSpinner';

interface Analytics {
  kpis: { total_nav: number; fund_count: number; avg_abs_diff_bps: number; open_breaks: number; escalated: number; machine_resolution_pct: number };
  nav_by_fund: { fund_name: string; strategy: string; nav_usd: number; nav_diff_bps: number; recon_status: string }[];
  break_trend: { as_of_date: string; total: number; ai_resolved: number; open_breaks: number }[];
  break_type_mix: { break_type: string; count: number }[];
  active_return: { fund_name: string; active_bps: number }[];
}

const TYPE_LABEL: Record<string, string> = { pricing: 'Pricing', position: 'Position', cash: 'Cash', corporate_action: 'Corp Action' };

function shortName(n: string) { return n.replace(/ Fund.*| Partners.*/,'').replace('Summit ','').replace('Harbor ','').replace('Meridian ',''); }

export default function Analytics() {
  const { data, loading } = useApi<Analytics>('/api/analytics');
  const [config, setConfig] = useState<WorkspaceConfig | null>(null);

  useEffect(() => { fetchConfig().then(setConfig).catch(() => {}); }, []);

  if (loading && !data) return <LoadingSpinner />;
  if (!data) return <div className="card p-8 text-gray-500">No analytics data.</div>;

  const k = data.kpis;
  const navData = data.nav_by_fund.map((f) => ({ name: shortName(f.fund_name), NAV: Math.round(f.nav_usd / 1e9 * 100) / 100, status: f.recon_status }));
  const trendData = data.break_trend.map((t) => ({ date: t.as_of_date.slice(5), Total: t.total, 'AI Resolved': t.ai_resolved, Open: t.open_breaks }));
  const mixData = data.break_type_mix.map((b) => ({ name: TYPE_LABEL[b.break_type] || b.break_type, value: b.count, key: b.break_type }));
  const attrData = data.active_return.map((a) => ({ name: shortName(a.fund_name), bps: Math.round(a.active_bps * 10) / 10 }));

  return (
    <div className="space-y-6">
      {/* Header + link-outs */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-1.5">
            <BarChart3 size={16} className="text-acorn-500" /> Fund Operations Analytics
          </h2>
          <p className="text-xs text-gray-400">Governed AI/BI analytics — NAV, reconciliation break trends, and attribution across all funds</p>
        </div>
        {config && (
          <div className="flex items-center gap-2">
            <a href={buildGenieUrl(config)} target="_blank" rel="noopener noreferrer"
               className="inline-flex items-center gap-1.5 px-3 py-2 border border-acorn-300 text-acorn-700 rounded-lg text-sm font-medium hover:bg-acorn-50">
              <MessageSquare size={15} /> Ask Genie
            </a>
            <a href={buildDashboardUrl(config)} target="_blank" rel="noopener noreferrer"
               className="inline-flex items-center gap-1.5 px-3 py-2 border border-gray-300 text-gray-700 rounded-lg text-sm font-medium hover:bg-gray-50">
              <ExternalLink size={15} /> Open in Databricks
            </a>
          </div>
        )}
      </div>

      {/* KPI strip */}
      <div className="grid grid-cols-2 md:grid-cols-6 gap-4">
        <div className="card p-4"><p className="text-xs text-gray-500 uppercase">Total NAV</p><p className="text-2xl font-bold text-gray-900 mt-1">{formatCurrency(k.total_nav)}</p></div>
        <div className="card p-4"><p className="text-xs text-gray-500 uppercase">Funds</p><p className="text-2xl font-bold text-gray-900 mt-1">{k.fund_count}</p></div>
        <div className="card p-4"><p className="text-xs text-gray-500 uppercase">Avg |NAV Diff|</p><p className="text-2xl font-bold text-gray-900 mt-1">{k.avg_abs_diff_bps.toFixed(1)}<span className="text-sm text-gray-400"> bps</span></p></div>
        <div className="card p-4"><p className="text-xs text-gray-500 uppercase">Open Breaks</p><p className="text-2xl font-bold text-amber-600 mt-1">{k.open_breaks}</p></div>
        <div className="card p-4"><p className="text-xs text-gray-500 uppercase">Escalated</p><p className={`text-2xl font-bold mt-1 ${k.escalated > 0 ? 'text-red-600' : 'text-green-600'}`}>{k.escalated}</p></div>
        <div className="card p-4"><p className="text-xs text-gray-500 uppercase">AI Resolution</p><p className="text-2xl font-bold text-green-600 mt-1">{k.machine_resolution_pct.toFixed(0)}%</p></div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* NAV by fund */}
        <div className="card p-4">
          <h3 className="text-sm font-semibold text-gray-700 mb-2">NAV by Fund ($B)</h3>
          <div style={{ height: 300 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={navData} margin={{ bottom: 40 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="name" tick={{ fontSize: 9, fill: "#64748b" }} angle={-40} textAnchor="end" interval={0} />
                <YAxis tick={{ fontSize: 10, fill: "#64748b" }} />
                <Tooltip />
                <Bar dataKey="NAV">
                  {navData.map((d, i) => <Cell key={i} fill={STATUS_COLORS[d.status] || SERIES_BLUE} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="text-xs text-gray-400 mt-1">Bar color = reconciliation status (clean / breaks open / escalated).</p>
        </div>

        {/* Break trend */}
        <div className="card p-4">
          <h3 className="text-sm font-semibold text-gray-700 mb-2">Reconciliation Break Trend (30 days)</h3>
          <div style={{ height: 300 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trendData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="date" tick={{ fontSize: 10, fill: "#64748b" }} interval={4} />
                <YAxis tick={{ fontSize: 10, fill: "#64748b" }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="Total" stroke={SERIES_BLUE} strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="AI Resolved" stroke={POSITIVE_COLOR} strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="Open" stroke={SERIES_AMBER} strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Break type mix */}
        <div className="card p-4">
          <h3 className="text-sm font-semibold text-gray-700 mb-2">Break Type Mix</h3>
          <div style={{ height: 300 }}>
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={mixData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={100} label={(e: any) => `${e.name} (${e.value})`}>
                  {mixData.map((d, i) => <Cell key={i} fill={BREAK_TYPE_COLORS[d.key] || SERIES_TEAL} />)}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Active return by fund */}
        <div className="card p-4">
          <h3 className="text-sm font-semibold text-gray-700 mb-2">Active Return by Fund (bps, latest month)</h3>
          <div style={{ height: 300 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={attrData} layout="vertical" margin={{ left: 30 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis type="number" tick={{ fontSize: 10, fill: "#64748b" }} />
                <YAxis type="category" dataKey="name" tick={{ fontSize: 9, fill: "#64748b" }} width={80} />
                <Tooltip />
                <ReferenceLine x={0} stroke="#999" />
                <Bar dataKey="bps">
                  {attrData.map((d, i) => <Cell key={i} fill={d.bps >= 0 ? POSITIVE_COLOR : NEGATIVE_COLOR} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
