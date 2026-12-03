import { useState, useEffect } from 'react';
import { useApi, formatCurrency, getAIHeaders } from '../hooks/useApi';
import { Calculator, ArrowRight, Layers, Sparkles, History } from 'lucide-react';
import { renderMarkdown } from '../utils/markdown';
import { SERIES_BLUE, SERIES_TEAL, POSITIVE_COLOR } from '../theme/colors';
import LoadingSpinner from './LoadingSpinner';

interface FundRow {
  fund_id: string; fund_name: string; strategy: string; custodian: string;
  accounting_system: string; nav_usd: number; custodian_nav_usd: number;
  nav_diff_bps: number; nav_per_share: number; recon_status: string;
}
interface Dashboard { as_of_date: string; funds: FundRow[]; }
interface LineageComponent {
  component_name: string; component_type: string; value_usd: number;
  source_name: string; source_kind: string; source_timestamp: string;
}

const COMPONENT_HINT: Record<string, string> = {
  market: 'Long/short positions valued at market/evaluated price',
  accrual: 'Income & fee accruals from the fund accounting system',
  cash: 'Cash & equivalents from the custodian feed',
  fee: 'Management & performance fee accruals',
};

// Curated valuation model per component type — how each figure is priced.
const VALUATION_MODEL: Record<string, string> = {
  market: 'Mark-to-market (vendor evaluated price)',
  accrual: 'Straight-line accrual model',
  cash: 'Custodian cash statement (par)',
  fee: 'Fee schedule accrual (mgmt + perf)',
};

/**
 * NAV Calculation view — NAV build-up methodology, a component waterfall, an AI
 * explanation of the calc, per-component valuation models, and the custodian
 * comparison for a selected fund. Reuses the dashboard + nav-lineage endpoints.
 */
export default function NavCalculation() {
  const { data: dash } = useApi<Dashboard>('/api/fund-ops/dashboard');
  const [fundId, setFundId] = useState<string | null>(null);

  useEffect(() => {
    if (dash?.funds?.length && !fundId) setFundId(dash.funds[0].fund_id);
  }, [dash, fundId]);

  if (!dash) return <LoadingSpinner />;
  const fund = dash.funds.find((f) => f.fund_id === fundId) || dash.funds[0];

  return (
    <div className="space-y-6">
      {/* Methodology strip */}
      <div className="card p-4">
        <div className="flex items-center gap-2 mb-3">
          <Calculator size={16} className="text-acorn-500" />
          <h2 className="text-sm font-semibold text-gray-700">NAV Build-Up Methodology</h2>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {['Source systems', 'Priced positions', 'Accruals & cash', 'Preliminary NAV', 'Custodian comparison', 'Governed NAV'].map((step, i, arr) => (
            <span key={step} className="flex items-center gap-2">
              <span className="px-2.5 py-1 rounded-lg bg-acorn-600/20 text-acorn-500 border border-acorn-600/40">{step}</span>
              {i < arr.length - 1 && <ArrowRight size={12} className="text-gray-500" />}
            </span>
          ))}
        </div>
        <p className="text-xs text-gray-500 mt-3">
          Positions are priced against the market-data feed, income & fees accrue from the accounting system, and cash reconciles to the custodian —
          all in Delta with Unity Catalog lineage. The preliminary NAV is computed before the ops team opens their laptops, then compared to the custodian's independent NAV.
        </p>
      </div>

      {/* Fund selector */}
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-xs text-gray-500 uppercase mr-1">Fund</span>
        {dash.funds.map((f) => (
          <button key={f.fund_id} onClick={() => setFundId(f.fund_id)}
            className={`text-xs px-3 py-1 rounded-full border transition-colors ${fund.fund_id === f.fund_id ? 'bg-acorn-600 text-white border-acorn-600' : 'bg-surface text-gray-400 border-hairline hover:text-white'}`}>
            {f.fund_name}
          </button>
        ))}
      </div>

      {fund && <NavBuildUp fund={fund} asOf={dash.as_of_date} />}
    </div>
  );
}

interface TrendRow { as_of_date: string; nav_usd: number; custodian_nav_usd: number; nav_diff_bps: number; recon_status: string }

function NavBuildUp({ fund, asOf }: { fund: FundRow; asOf: string }) {
  // Available business dates + per-date NAV figures (governed history).
  const { data: trend } = useApi<TrendRow[]>(`/api/fund-ops/nav-trend/${fund.fund_id}`, [fund.fund_id]);
  const [asOfDate, setAsOfDate] = useState<string>('');
  // Default to the latest date once trend loads / fund changes.
  useEffect(() => { setAsOfDate(''); }, [fund.fund_id]);
  const dates = (trend || []).map((t) => t.as_of_date);
  const effectiveDate = asOfDate || dates[dates.length - 1] || asOf;
  const isLatest = !asOfDate || asOfDate === dates[dates.length - 1];

  const { data: lineage } = useApi<{ components: LineageComponent[]; total: number; as_of_date?: string }>(
    `/api/fund-ops/nav-lineage/${fund.fund_id}?as_of_date=${effectiveDate}`, [fund.fund_id, effectiveDate]);
  const components = lineage?.components || [];

  // Point-in-time figures for the selected date (fall back to the fund's latest).
  const row = (trend || []).find((t) => t.as_of_date === effectiveDate);
  const navUsd = isLatest ? fund.nav_usd : (row?.nav_usd ?? fund.nav_usd);
  const custodianNav = isLatest ? fund.custodian_nav_usd : (row?.custodian_nav_usd ?? fund.custodian_nav_usd);
  const navDiffBps = isLatest ? fund.nav_diff_bps : (row?.nav_diff_bps ?? fund.nav_diff_bps);
  const reconStatus = isLatest ? fund.recon_status : (row?.recon_status ?? fund.recon_status);
  // Shares outstanding is constant; derive per-share from the point-in-time NAV.
  const shares = fund.nav_per_share ? fund.nav_usd / fund.nav_per_share : 0;
  const navPerShare = shares ? navUsd / shares : fund.nav_per_share;

  const [explanation, setExplanation] = useState('');
  const [explaining, setExplaining] = useState(false);
  useEffect(() => { setExplanation(''); }, [fund.fund_id, effectiveDate]);

  const explain = async () => {
    setExplaining(true);
    setExplanation('');
    try {
      const res = await fetch('/api/nav-calc/explain', {
        method: 'POST', headers: getAIHeaders(),
        body: JSON.stringify({
          fund_name: fund.fund_name, as_of_date: effectiveDate, nav_usd: navUsd, custodian_nav_usd: custodianNav,
          nav_diff_bps: navDiffBps, nav_per_share: navPerShare, components,
        }),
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
            try { const p = JSON.parse(line.slice(6)); if (p.content) { full += p.content; setExplanation(full); } } catch { /* noop */ }
          }
        }
      }
    } finally { setExplaining(false); }
  };

  return (
    <div className="space-y-6">
      {/* Waterfall + AI explain */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 card p-4 self-start">
          <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
            <div className="flex items-center gap-2 flex-wrap">
              <Layers size={14} className="text-acorn-500" />
              <h3 className="text-sm font-semibold text-gray-700">{fund.fund_name} — NAV Build-Up</h3>
              <span className="inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full bg-acorn-50 text-acorn-700 border border-acorn-200">
                <History size={11} /> Powered by Delta Lake time travel
              </span>
            </div>
            <div className="flex items-center gap-2" data-tour="nav-asof">
              <label className="text-xs text-gray-500 flex items-center gap-1"><History size={13} className="text-acorn-500" /> As of</label>
              <select value={effectiveDate} onChange={(e) => setAsOfDate(e.target.value)}
                className="text-xs bg-surface border border-hairline text-gray-700 rounded-lg px-2 py-1 focus:outline-none focus:ring-2 focus:ring-acorn-500">
                {[...dates].reverse().map((d, i) => (
                  <option key={d} value={d}>{d}{i === 0 ? ' (latest)' : ''}</option>
                ))}
              </select>
              <button onClick={explain} disabled={explaining}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-acorn-500 text-white rounded-lg text-xs font-medium hover:bg-acorn-400 disabled:opacity-50">
                <Sparkles size={14} /> {explaining ? 'Explaining…' : 'Explain this NAV'}
              </button>
            </div>
          </div>
          <NavWaterfall components={components} total={navUsd} />
          <p className="text-xs text-gray-400 mt-3 flex items-start gap-1.5">
            <History size={13} className="text-acorn-500 flex-shrink-0 mt-0.5" />
            Point-in-time reconstruction on Delta Lake + Unity Catalog governed history — what the NAV
            showed on any reporting date, durable for SEC&nbsp;17a-4 / FINRA recordkeeping.
          </p>
        </div>

        {/* Custodian comparison + NAV/share */}
        <div className="space-y-4 self-start">
          <div className="card p-4">
            <p className="text-xs text-gray-500 uppercase mb-2">Custodian Comparison</p>
            <div className="space-y-2 text-sm">
              <div className="flex justify-between"><span className="text-gray-400">Internal NAV</span><span className="font-medium text-gray-900">{formatCurrency(navUsd)}</span></div>
              <div className="flex justify-between"><span className="text-gray-400">Custodian NAV</span><span className="font-medium text-gray-900">{formatCurrency(custodianNav)}</span></div>
              <div className="flex justify-between border-t border-hairline pt-2">
                <span className="text-gray-400">Variance</span>
                <span className={`font-bold ${Math.abs(navDiffBps) >= 35 ? 'text-amber-500' : 'text-green-600'}`}>
                  {navDiffBps >= 0 ? '+' : ''}{navDiffBps.toFixed(1)} bps
                </span>
              </div>
            </div>
            <p className="text-xs text-gray-500 mt-3">Custodian: {fund.custodian} · Accounting: {fund.accounting_system}</p>
          </div>
          <div className="card p-4">
            <p className="text-xs text-gray-500 uppercase">NAV per Share</p>
            <p className="text-2xl font-bold text-gray-900 mt-1">{navPerShare.toFixed(4)}</p>
            <p className="text-xs text-gray-500 mt-1">Reconciliation status: {reconStatus.replace('_', ' ')}</p>
          </div>
        </div>
      </div>

      {explanation && (
        <div className="card p-4 border-l-4 border-acorn-500">
          <div className="flex items-center gap-1.5 mb-2 text-sm font-semibold text-acorn-400"><Sparkles size={14} /> AI NAV Explanation</div>
          <div className="prose prose-sm max-w-none text-gray-700" dangerouslySetInnerHTML={{ __html: renderMarkdown(explanation) }} />
        </div>
      )}

      {/* Components table with valuation model + source timestamp */}
      <div className="card overflow-hidden">
        <div className="px-4 py-3 border-b border-hairline flex items-center gap-1.5">
          <Layers size={14} className="text-acorn-500" />
          <h3 className="text-sm font-semibold text-gray-700">Components, Valuation Models &amp; Sources</h3>
        </div>
        <table className="w-full">
          <thead><tr>
            <th className="table-header">Component</th>
            <th className="table-header text-right">Value</th>
            <th className="table-header">Valuation model</th>
            <th className="table-header">Source system</th>
            <th className="table-header">Ingested</th>
          </tr></thead>
          <tbody>
            {components.map((c, i) => (
              <tr key={i} className="hover:bg-black/5">
                <td className="table-cell font-medium text-gray-900">{c.component_name}
                  <div className="text-xs text-gray-500">{COMPONENT_HINT[c.component_type] || c.component_type}</div>
                </td>
                <td className="table-cell-num">{formatCurrency(c.value_usd)}</td>
                <td className="table-cell text-gray-700 text-xs">{VALUATION_MODEL[c.component_type] || c.source_kind}</td>
                <td className="table-cell text-gray-700">{c.source_name}</td>
                <td className="table-cell text-gray-500 text-xs">{(c.source_timestamp || '').replace('T', ' ').slice(0, 16) || '—'}</td>
              </tr>
            ))}
            <tr className="bg-acorn-600/10">
              <td className="table-cell font-bold text-gray-900">Preliminary NAV</td>
              <td className="table-cell-num font-bold text-gray-900">{formatCurrency(fund.nav_usd)}</td>
              <td className="table-cell text-xs text-gray-500" colSpan={3}>Delta single governed NAV store</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}

// Horizontal floating-bar waterfall: each component stacks onto the running
// total, ending in the preliminary NAV bar.
function NavWaterfall({ components, total }: { components: LineageComponent[]; total: number }) {
  if (components.length === 0) return <div className="text-sm text-gray-500 py-8 text-center">No component data.</div>;
  // Sort largest-magnitude first so the biggest drivers lead the build-up.
  const ordered = [...components].sort((a, b) => Math.abs(b.value_usd) - Math.abs(a.value_usd));
  const maxAbs = Math.max(total, ...ordered.map((c) => Math.abs(c.value_usd))) || 1;
  let running = 0;
  const bars = ordered.map((c) => {
    const start = running;
    running += c.value_usd;
    const leftPct = (Math.min(start, running) / maxAbs) * 100;
    const widthPct = (Math.abs(c.value_usd) / maxAbs) * 100;
    return { ...c, leftPct, widthPct, positive: c.value_usd >= 0 };
  });

  return (
    <div className="space-y-2">
      {bars.map((b, i) => (
        <div key={i} className="flex items-center gap-3">
          <div className="w-40 text-xs text-gray-400 text-right truncate">{b.component_name}</div>
          <div className="flex-1 relative h-6 rounded bg-canvas/40">
            <div className="absolute top-0 h-6 rounded" title={b.source_name}
              style={{ left: `${b.leftPct}%`, width: `${Math.max(b.widthPct, 0.5)}%`, background: b.positive ? SERIES_BLUE : POSITIVE_COLOR, opacity: 0.85 }} />
          </div>
          <div className="w-24 text-xs font-mono text-gray-700 text-right">{formatCurrency(b.value_usd)}</div>
        </div>
      ))}
      {/* Total */}
      <div className="flex items-center gap-3 pt-2 border-t border-hairline">
        <div className="w-40 text-xs font-semibold text-gray-900 text-right">Preliminary NAV</div>
        <div className="flex-1 relative h-7 rounded bg-canvas/40">
          <div className="absolute top-0 h-7 rounded" style={{ left: 0, width: `${(total / maxAbs) * 100}%`, background: SERIES_TEAL }} />
        </div>
        <div className="w-24 text-xs font-mono font-bold text-gray-900 text-right">{formatCurrency(total)}</div>
      </div>
    </div>
  );
}
