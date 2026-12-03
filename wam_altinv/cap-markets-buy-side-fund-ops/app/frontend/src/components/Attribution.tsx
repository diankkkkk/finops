import { useState, useEffect } from 'react';
import { useApi, getAIHeaders } from '../hooks/useApi';
import { fetchConfig, buildGenieUrl, WorkspaceConfig } from '../hooks/useConfig';
import { POSITIVE_COLOR, NEGATIVE_COLOR } from '../theme/colors';
import { renderMarkdown } from '../utils/markdown';
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell, ReferenceLine,
} from 'recharts';
import { Sparkles, GitBranch, MessageSquare, ChevronRight, ChevronDown } from 'lucide-react';
import LoadingSpinner from './LoadingSpinner';

interface AttrGroup {
  group_by: string; group_id: string; group_label: string;
  fund_id?: string; fund_name?: string; strategy?: string; portfolio_manager?: string;
  benchmark_name?: string; fund_count?: number;
  allocation_bps: number; selection_bps: number; interaction_bps: number; active_bps: number;
  portfolio_return_pct: number; benchmark_return_pct: number;
}

interface Sector { sector: string; allocation_bps: number; selection_bps: number; interaction_bps: number; total_bps: number }
interface AttrDetail {
  fund_id: string; fund_name: string; strategy: string; period: string; benchmark_name: string;
  portfolio_return_pct: number; benchmark_return_pct: number; active_bps: number; sectors: Sector[];
}
interface SecurityRow { security_id: string; ticker: string; security_name: string; selection_bps: number }

function bpsColor(v: number) { return v >= 0 ? POSITIVE_COLOR : NEGATIVE_COLOR; }

export default function Attribution() {
  const { data: groups, loading } = useApi<AttrGroup[]>('/api/attribution/summary?group_by=fund');
  const [selectedFund, setSelectedFund] = useState<string | null>(null);
  const [config, setConfig] = useState<WorkspaceConfig | null>(null);

  useEffect(() => { fetchConfig().then(setConfig).catch(() => {}); }, []);

  // Seed the detail panel with the first fund.
  useEffect(() => {
    if (groups && groups.length && !selectedFund) {
      setSelectedFund(groups[0].fund_id || null);
    }
  }, [groups, selectedFund]);

  return (
    <div className="space-y-4">
      {/* Controls */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-sm font-semibold text-gray-700">Performance Attribution by Fund</h2>
          <p className="text-xs text-gray-400">Allocation / selection / interaction vs benchmark, with sector & security drill-down.</p>
        </div>
        {config && (
          <a href={buildGenieUrl(config)} target="_blank" rel="noopener noreferrer"
             className="inline-flex items-center gap-1.5 px-3 py-2 border border-acorn-300 text-acorn-700 rounded-lg text-sm font-medium hover:bg-acorn-50">
            <MessageSquare size={15} /> Ask Genie about performance
          </a>
        )}
      </div>

      {loading && !groups ? <LoadingSpinner /> : !groups ? (
        <div className="card p-8 text-gray-500">No attribution data.</div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left: fund list */}
          <div className="lg:col-span-1 card overflow-hidden self-start" data-tour="attribution-funds">
            <div className="px-4 py-3 border-b border-gray-200">
              <h2 className="text-sm font-semibold text-gray-700">Active Return by Fund</h2>
              <p className="text-xs text-gray-400">vs benchmark</p>
            </div>
            <div className="divide-y divide-gray-100 max-h-[70vh] overflow-y-auto">
              {groups.map((g) => {
                const active = selectedFund === g.fund_id;
                return (
                  <button key={g.group_id} onClick={() => setSelectedFund(g.fund_id || null)}
                    className={`w-full text-left px-4 py-3 transition-colors hover:bg-black/5 cursor-pointer ${active ? 'bg-acorn-600/15' : ''}`}>
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-sm font-medium text-gray-900">{g.group_label}</p>
                        <p className="text-xs text-gray-400">{g.benchmark_name}</p>
                      </div>
                      <span className="text-sm font-semibold font-mono" style={{ color: bpsColor(g.active_bps) }}>
                        {g.active_bps >= 0 ? '+' : ''}{g.active_bps.toFixed(0)} bps
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Right: fund detail */}
          <div className="lg:col-span-2">
            {selectedFund
              ? <AttributionDetail fundId={selectedFund} />
              : <div className="card p-8 text-gray-500 text-sm">Select a fund to drill in.</div>}
          </div>
        </div>
      )}
    </div>
  );
}

function AttributionDetail({ fundId }: { fundId: string }) {
  const { data, loading } = useApi<AttrDetail>(`/api/attribution/detail/${fundId}`);
  const [narrative, setNarrative] = useState('');
  const [loadingNarr, setLoadingNarr] = useState(false);
  const [openSector, setOpenSector] = useState<string | null>(null);

  useEffect(() => { setNarrative(''); setOpenSector(null); }, [fundId]);

  if (loading && !data) return <LoadingSpinner />;
  if (!data) return null;

  const chartData = data.sectors.map((s) => ({ sector: s.sector, Total: Math.round(s.total_bps * 10) / 10 }));

  const genNarrative = async () => {
    setLoadingNarr(true);
    setNarrative('');
    try {
      const res = await fetch('/api/attribution/narrative', {
        method: 'POST', headers: getAIHeaders(), body: JSON.stringify({ attribution_data: data }),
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
            try { const p = JSON.parse(line.slice(6)); if (p.content) { full += p.content; setNarrative(full); } } catch { /* noop */ }
          }
        }
      }
    } finally { setLoadingNarr(false); }
  };

  return (
    <div className="space-y-5">
      <div className="card p-5">
        <div className="flex items-start justify-between">
          <div>
            <h2 className="text-lg font-bold text-gray-900">{data.fund_name}</h2>
            <p className="text-sm text-gray-500">{data.strategy} · {data.period} · vs {data.benchmark_name}</p>
          </div>
          <button onClick={genNarrative} disabled={loadingNarr}
            className="inline-flex items-center gap-1.5 px-3 py-2 bg-acorn-500 text-white rounded-lg text-sm font-medium hover:bg-acorn-600 disabled:opacity-50">
            <Sparkles size={15} /> {loadingNarr ? 'Writing…' : 'AI narrative'}
          </button>
        </div>
        <div className="grid grid-cols-3 gap-4 mt-4">
          <div><p className="text-xs text-gray-500 uppercase">Portfolio</p><p className="text-xl font-bold text-gray-900">{data.portfolio_return_pct >= 0 ? '+' : ''}{data.portfolio_return_pct.toFixed(2)}%</p></div>
          <div><p className="text-xs text-gray-500 uppercase">Benchmark</p><p className="text-xl font-bold text-gray-600">{data.benchmark_return_pct >= 0 ? '+' : ''}{data.benchmark_return_pct.toFixed(2)}%</p></div>
          <div><p className="text-xs text-gray-500 uppercase">Active Return</p><p className="text-xl font-bold" style={{ color: bpsColor(data.active_bps) }}>{data.active_bps >= 0 ? '+' : ''}{data.active_bps.toFixed(0)} bps</p></div>
        </div>
      </div>

      <AttributionStory
        allocation={data.sectors.reduce((a, s) => a + s.allocation_bps, 0)}
        selection={data.sectors.reduce((a, s) => a + s.selection_bps, 0)}
        interaction={data.sectors.reduce((a, s) => a + s.interaction_bps, 0)}
        sectors={data.sectors} />

      {narrative && (
        <div className="card p-4 border-l-4 border-acorn-500">
          <div className="flex items-center gap-1.5 mb-2 text-sm font-semibold text-acorn-400"><Sparkles size={14} /> AI Performance Narrative</div>
          <div className="prose prose-sm max-w-none text-gray-700" dangerouslySetInnerHTML={{ __html: renderMarkdown(narrative) }} />
        </div>
      )}

      <div className="card p-4">
        <h3 className="text-sm font-semibold text-gray-700 mb-2">Return Decomposition by Sector (bps)</h3>
        <div style={{ height: 300 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} layout="vertical" margin={{ left: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
              <XAxis type="number" tick={{ fontSize: 10, fill: "#64748b" }} />
              <YAxis type="category" dataKey="sector" tick={{ fontSize: 11, fill: "#64748b" }} width={90} />
              <Tooltip />
              <ReferenceLine x={0} stroke="#999" />
              <Bar dataKey="Total" name="Total active (bps)">
                {chartData.map((d, i) => <Cell key={i} fill={bpsColor(d.Total)} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Sector table with expandable security-level drill-down */}
      <div className="card overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-200 flex items-center gap-1.5">
          <GitBranch size={14} className="text-acorn-500" />
          <h3 className="text-sm font-semibold text-gray-700">Sector Attribution &amp; Lineage — click a sector to drill to securities</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr>
                <th className="table-header">Sector</th>
                <th className="table-header text-right">Allocation</th>
                <th className="table-header text-right">Selection</th>
                <th className="table-header text-right">Interaction</th>
                <th className="table-header text-right">Total (bps)</th>
                <th className="table-header">Source</th>
              </tr>
            </thead>
            <tbody>
              {data.sectors.map((s, i) => (
                <SectorRow key={i} fundId={fundId} period={data.period} sector={s}
                  open={openSector === s.sector}
                  onToggle={() => setOpenSector(openSector === s.sector ? null : s.sector)} />
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-gray-400 px-4 py-2">
          Attribution runs on the same governed dataset as NAV — no reconciliation gap. Drill from sector to security-level selection effects.
        </p>
      </div>

      {/* Lineage panel — trade data, pricing source, benchmark for the open sector */}
      {openSector && <LineagePanel fundId={fundId} sector={openSector} />}
    </div>
  );
}

// Guided "attribution story" strip — explains alloc/selection/interaction + the
// top driver, shown across all groupings to give the tab narrative depth.
function AttributionStory({ allocation, selection, interaction, sectors }: {
  allocation: number; selection: number; interaction: number;
  sectors: { sector: string; total_bps: number }[];
}) {
  const parts = [
    { key: 'Allocation', bps: allocation, desc: 'over/under-weighting sectors vs the benchmark' },
    { key: 'Selection', bps: selection, desc: 'picking the right securities within each sector' },
    { key: 'Interaction', bps: interaction, desc: 'the combined effect of weighting and selection' },
  ].sort((a, b) => Math.abs(b.bps) - Math.abs(a.bps));
  const driver = parts[0];
  const topSector = [...sectors].sort((a, b) => Math.abs(b.total_bps) - Math.abs(a.total_bps))[0];
  return (
    <div className="card p-4">
      <div className="flex items-center gap-1.5 mb-2 text-sm font-semibold text-gray-700"><GitBranch size={14} className="text-acorn-500" /> How to read this attribution</div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-3">
        {parts.map((p) => (
          <div key={p.key} className="rounded-lg border border-hairline px-3 py-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-gray-700">{p.key}</span>
              <span className="text-sm font-mono font-semibold" style={{ color: bpsColor(p.bps) }}>{p.bps >= 0 ? '+' : ''}{p.bps.toFixed(0)}</span>
            </div>
            <p className="text-[11px] text-gray-400 mt-0.5">{p.desc}</p>
          </div>
        ))}
      </div>
      <p className="text-xs text-gray-500">
        <span className="font-medium text-gray-700">{driver.key}</span> is the biggest driver of active return
        ({driver.bps >= 0 ? '+' : ''}{driver.bps.toFixed(0)} bps){topSector ? <> , led by <span className="font-medium text-gray-700">{topSector.sector}</span> ({topSector.total_bps >= 0 ? '+' : ''}{topSector.total_bps.toFixed(0)} bps)</> : null}.
      </p>
    </div>
  );
}

interface LineageData {
  sector: string; benchmark_name: string; benchmark_description: string; pricing_sources: string[];
  trades: { ticker: string; security_name: string; quantity: number; price_internal: number; market_value: number; pricing_source: string }[];
}

function LineagePanel({ fundId, sector }: { fundId: string; sector: string }) {
  const { data } = useApi<LineageData>(`/api/attribution/lineage/${fundId}?sector=${encodeURIComponent(sector)}`, [sector]);
  if (!data) return null;
  return (
    <div className="card overflow-hidden border-l-4 border-acorn-500">
      <div className="px-4 py-3 border-b border-gray-200 flex items-center gap-1.5">
        <GitBranch size={14} className="text-acorn-500" />
        <h3 className="text-sm font-semibold text-gray-700">Lineage — {sector}: trade data, pricing source &amp; benchmark</h3>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 p-4">
        <div>
          <p className="text-xs text-gray-500 uppercase mb-1">Benchmark</p>
          <p className="text-sm font-medium text-gray-800">{data.benchmark_name}</p>
          <p className="text-xs text-gray-400">{data.benchmark_description}</p>
        </div>
        <div>
          <p className="text-xs text-gray-500 uppercase mb-1">Pricing Sources</p>
          {data.pricing_sources.map((s) => (
            <span key={s} className="inline-block text-xs bg-acorn-50 text-acorn-700 border border-acorn-200 rounded-full px-2 py-0.5 mr-1 mb-1">{s}</span>
          ))}
        </div>
        <div>
          <p className="text-xs text-gray-500 uppercase mb-1">Governance</p>
          <p className="text-xs text-gray-600">Trade, pricing, and benchmark data unified in Delta with Unity Catalog source-to-output lineage.</p>
        </div>
      </div>
      <div className="overflow-x-auto border-t border-gray-100">
        <table className="w-full">
          <thead><tr>
            <th className="table-header">Security (trade data)</th>
            <th className="table-header text-right">Quantity</th>
            <th className="table-header text-right">Price</th>
            <th className="table-header text-right">Market Value</th>
            <th className="table-header">Pricing Source</th>
          </tr></thead>
          <tbody>
            {data.trades.map((t, i) => (
              <tr key={i} className="hover:bg-gray-50">
                <td className="table-cell font-medium">{t.ticker} <span className="text-xs text-gray-400">{t.security_name}</span></td>
                <td className="table-cell-num">{t.quantity.toLocaleString()}</td>
                <td className="table-cell-num">{t.price_internal.toFixed(2)}</td>
                <td className="table-cell-num">{(t.market_value / 1e6).toFixed(1)}M</td>
                <td className="table-cell text-gray-600">{t.pricing_source}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function SectorRow({ fundId, period, sector, open, onToggle }: {
  fundId: string; period: string; sector: Sector; open: boolean; onToggle: () => void;
}) {
  const { data: secs } = useApi<SecurityRow[]>(
    open ? `/api/attribution/securities/${fundId}?sector=${encodeURIComponent(sector.sector)}&period=${period}` : null,
    [open],
  );
  return (
    <>
      <tr className="hover:bg-gray-50 cursor-pointer" onClick={onToggle}>
        <td className="table-cell font-medium">
          <span className="inline-flex items-center gap-1">
            {open ? <ChevronDown size={13} /> : <ChevronRight size={13} />}{sector.sector}
          </span>
        </td>
        <td className="table-cell-num" style={{ color: bpsColor(sector.allocation_bps) }}>{sector.allocation_bps >= 0 ? '+' : ''}{sector.allocation_bps.toFixed(1)}</td>
        <td className="table-cell-num" style={{ color: bpsColor(sector.selection_bps) }}>{sector.selection_bps >= 0 ? '+' : ''}{sector.selection_bps.toFixed(1)}</td>
        <td className="table-cell-num" style={{ color: bpsColor(sector.interaction_bps) }}>{sector.interaction_bps >= 0 ? '+' : ''}{sector.interaction_bps.toFixed(1)}</td>
        <td className="table-cell-num font-semibold" style={{ color: bpsColor(sector.total_bps) }}>{sector.total_bps >= 0 ? '+' : ''}{sector.total_bps.toFixed(1)}</td>
        <td className="table-cell text-xs text-gray-400">Trade + pricing + benchmark</td>
      </tr>
      {open && (secs || []).map((sec, j) => (
        <tr key={j} className="bg-gray-50/60">
          <td className="table-cell pl-10 text-gray-700">{sec.ticker} <span className="text-xs text-gray-400">{sec.security_name}</span></td>
          <td className="table-cell-num text-gray-300">—</td>
          <td className="table-cell-num" style={{ color: bpsColor(sec.selection_bps) }}>{sec.selection_bps >= 0 ? '+' : ''}{sec.selection_bps.toFixed(1)}</td>
          <td className="table-cell-num text-gray-300">—</td>
          <td className="table-cell-num text-gray-300">—</td>
          <td className="table-cell text-xs text-gray-400">Security selection</td>
        </tr>
      ))}
      {open && secs && secs.length === 0 && (
        <tr className="bg-gray-50/60"><td className="table-cell pl-10 text-xs text-gray-400" colSpan={6}>No security-level detail for this sector.</td></tr>
      )}
    </>
  );
}
