import { useState } from 'react';
import { useApi, formatCurrency, getAIHeaders, clearCacheKey } from '../hooks/useApi';
import { BREAK_TYPE_COLORS, SERIES_BLUE, POSITIVE_COLOR, NEGATIVE_COLOR } from '../theme/colors';
import { renderMarkdown } from '../utils/markdown';
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend, Line, ComposedChart,
} from 'recharts';
import { X, Check, Sparkles, ShieldCheck, Zap, AlertTriangle } from 'lucide-react';
import LoadingSpinner from './LoadingSpinner';

interface Break {
  break_id: string; fund_id: string; fund_name: string; strategy: string; custodian: string;
  as_of_date: string; break_type: string; predicted_type: string; confidence: number;
  security_id: string; amount_usd: number; is_material: boolean; severity: string;
  status: string; root_cause: string; proposed_resolution: string; resolution_source: string;
  resolved_by: string; detected_at: string; aging_hours: number; audit_trail: string;
  lineage?: { stage: string; detail: string }[];
}

interface Summary {
  by_status: Record<string, number>;
  by_type: Record<string, number>;
  open: number; escalated: number; resolved: number; ai_resolved: number;
  machine_resolution_pct: number; avg_ai_resolution_hours: number; avg_confidence: number;
}

const TYPE_LABEL: Record<string, string> = {
  pricing: 'Pricing', position: 'Position', cash: 'Cash', corporate_action: 'Corp Action',
};

function statusBadge(status: string) {
  const map: Record<string, [string, string]> = {
    open: ['#d97706', 'Open'],
    escalated: ['#dc2626', 'Escalated'],
    auto_resolved: ['#16a34a', 'Auto-resolved'],
    resolved: ['#7c3aed', 'Resolved'],
  };
  const [color, label] = map[status] || ['#64748b', status];
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium"
          style={{ backgroundColor: `${color}18`, color }}>{label}</span>
  );
}

export default function BreakQueue() {
  const { data: summary, refetch: refetchSummary } = useApi<Summary>('/api/breaks/summary');
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [typeFilter, setTypeFilter] = useState<string>('');
  const qs = new URLSearchParams();
  if (statusFilter) qs.set('status', statusFilter);
  if (typeFilter) qs.set('break_type', typeFilter);
  const { data: queue, loading, refetch } = useApi<Break[]>(`/api/breaks/queue?${qs.toString()}`, [statusFilter, typeFilter]);
  const { data: trend } = useApi<{ as_of_date: string; total: number; ai_resolved: number; open_breaks: number }[]>('/api/breaks/trend');
  const [selected, setSelected] = useState<Break | null>(null);

  const trendData = (trend || []).slice(-30).map((t) => ({
    date: t.as_of_date.slice(5),
    Total: t.total,
    'AI Resolved': t.ai_resolved,
    Open: t.open_breaks,
  }));

  return (
    <div className="space-y-6">
      {/* Summary strip — State Street framing */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <div className="card p-4">
          <p className="text-xs text-gray-500 uppercase">Open Breaks</p>
          <p className="text-2xl font-bold text-amber-600 mt-1">{summary?.open ?? '--'}</p>
          <p className="text-xs text-gray-400 mt-1">{summary?.escalated ?? 0} escalated</p>
        </div>
        <div className="card p-4">
          <p className="text-xs text-gray-500 uppercase">Machine Resolution</p>
          <p className="text-2xl font-bold text-green-600 mt-1">{summary ? `${summary.machine_resolution_pct.toFixed(0)}%` : '--'}</p>
          <p className="text-xs text-gray-400 mt-1">AI straight-through</p>
        </div>
        <div className="card p-4">
          <p className="text-xs text-gray-500 uppercase">Avg AI Resolution</p>
          <p className="text-2xl font-bold text-gray-900 mt-1">{summary ? `${summary.avg_ai_resolution_hours.toFixed(1)}h` : '--'}</p>
          <p className="text-xs text-gray-400 mt-1">vs 2–3 days manual</p>
        </div>
        <div className="card p-4">
          <p className="text-xs text-gray-500 uppercase">Avg Confidence</p>
          <p className="text-2xl font-bold text-gray-900 mt-1">{summary ? `${(summary.avg_confidence * 100).toFixed(0)}%` : '--'}</p>
          <p className="text-xs text-gray-400 mt-1">classification model</p>
        </div>
        <div className="card p-4">
          <p className="text-xs text-gray-500 uppercase">Resolved (window)</p>
          <p className="text-2xl font-bold text-gray-900 mt-1">{summary?.resolved ?? '--'}</p>
          <p className="text-xs text-gray-400 mt-1">{summary?.ai_resolved ?? 0} by AI</p>
        </div>
      </div>

      <div className="rounded-lg border border-acorn-300 bg-acorn-500/10 px-4 py-2 text-xs text-acorn-500 flex items-center gap-2">
        <ShieldCheck size={14} />
        Reference: State Street on Databricks reached a 97% machine-driven resolution rate, compressing reconciliation from 2–3 days to under 4 hours.
      </div>

      {/* Break trend */}
      {trendData.length > 0 && (
        <div className="card p-4">
          <h2 className="text-sm font-semibold text-gray-700 mb-2">Reconciliation Break Trend (last 30 days)</h2>
          <div style={{ height: 220 }}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={trendData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="date" tick={{ fontSize: 10, fill: "#64748b" }} interval={4} />
                <YAxis tick={{ fontSize: 10, fill: "#64748b" }} width={30} />
                <Tooltip />
                <Legend />
                <Bar dataKey="AI Resolved" fill={POSITIVE_COLOR} stackId="a" />
                <Bar dataKey="Open" fill="#fbbf24" stackId="a" />
                <Line type="monotone" dataKey="Total" stroke={SERIES_BLUE} strokeWidth={2} dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="flex items-center gap-2 flex-wrap" data-tour="break-queue">
        <span className="text-xs text-gray-500 uppercase mr-1">Filter</span>
        {['', 'open', 'escalated', 'auto_resolved'].map((s) => (
          <button key={s || 'all'} onClick={() => setStatusFilter(s)}
            className={`text-xs px-3 py-1 rounded-full border transition-colors ${statusFilter === s ? 'bg-acorn-500 text-white border-acorn-500' : 'bg-surface text-gray-600 border-gray-300 hover:bg-gray-50'}`}>
            {s === '' ? 'All' : s === 'auto_resolved' ? 'Auto-resolved' : s.charAt(0).toUpperCase() + s.slice(1)}
          </button>
        ))}
        <span className="mx-2 text-gray-300">|</span>
        {['', 'pricing', 'position', 'cash', 'corporate_action'].map((t) => (
          <button key={t || 'all'} onClick={() => setTypeFilter(t)}
            className={`text-xs px-3 py-1 rounded-full border transition-colors ${typeFilter === t ? 'bg-acorn-500 text-white border-acorn-500' : 'bg-surface text-gray-600 border-gray-300 hover:bg-gray-50'}`}>
            {t === '' ? 'All types' : TYPE_LABEL[t]}
          </button>
        ))}
      </div>

      {/* Top break — highest-value open/escalated exception with AI proposal */}
      {(() => {
        const topBreak = (queue || [])
          .filter((b) => b.status === 'open' || b.status === 'escalated')
          .sort((a, b) => b.amount_usd - a.amount_usd)[0];
        if (!topBreak) return null;
        return (
          <div className="rounded-xl border-2 border-acorn-200 bg-acorn-50/40 p-4 cursor-pointer hover:bg-acorn-50 transition-colors"
               onClick={() => setSelected(topBreak)}>
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-acorn-800">
                <Sparkles size={15} /> Top Break — AI proposed resolution ready
              </div>
              {statusBadge(topBreak.status)}
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <p className="text-sm font-medium text-gray-900">{topBreak.fund_name}</p>
                <p className="text-xs text-gray-500">{TYPE_LABEL[topBreak.break_type]} · {topBreak.custodian} · {formatCurrency(topBreak.amount_usd, false)}</p>
              </div>
              <div className="md:col-span-2">
                <p className="text-xs text-gray-500">Root cause: <span className="text-gray-700">{topBreak.root_cause}</span></p>
                <p className="text-xs text-gray-500 mt-1">Proposed: <span className="text-gray-700">{topBreak.proposed_resolution}</span></p>
              </div>
            </div>
          </div>
        );
      })()}

      {/* Queue */}
      <div className="card overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-200">
          <h2 className="text-sm font-semibold text-gray-700">Break Management Queue</h2>
        </div>
        {loading && !queue ? <LoadingSpinner /> : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr>
                  <th className="table-header">Fund</th>
                  <th className="table-header">Type</th>
                  <th className="table-header">AI Classification</th>
                  <th className="table-header text-right">Amount</th>
                  <th className="table-header">Severity</th>
                  <th className="table-header">Status</th>
                  <th className="table-header"></th>
                </tr>
              </thead>
              <tbody>
                {(queue || []).map((b) => (
                  <tr key={b.break_id} className="hover:bg-gray-50 cursor-pointer" onClick={() => setSelected(b)}>
                    <td className="table-cell font-medium text-gray-900">{b.fund_name}<div className="text-xs text-gray-400">{b.custodian}</div></td>
                    <td className="table-cell">
                      <span className="inline-flex items-center gap-1 text-xs font-medium"
                            style={{ color: BREAK_TYPE_COLORS[b.break_type] }}>
                        <span className="w-2 h-2 rounded-full" style={{ backgroundColor: BREAK_TYPE_COLORS[b.break_type] }} />
                        {TYPE_LABEL[b.break_type]}
                      </span>
                    </td>
                    <td className="table-cell">
                      <span className="inline-flex items-center gap-1 text-xs">
                        <Sparkles size={11} className="text-acorn-500" />
                        {TYPE_LABEL[b.predicted_type]}
                        <span className={`ml-1 ${b.confidence >= 0.85 ? 'text-green-600' : 'text-amber-600'}`}>
                          {(b.confidence * 100).toFixed(0)}%
                        </span>
                      </span>
                    </td>
                    <td className="table-cell-num">{formatCurrency(b.amount_usd, false)}</td>
                    <td className="table-cell">
                      {b.is_material
                        ? <span className="inline-flex items-center gap-1 text-xs text-red-600 font-medium"><AlertTriangle size={11} /> Material</span>
                        : <span className="text-xs text-gray-500">{b.severity}</span>}
                    </td>
                    <td className="table-cell">{statusBadge(b.status)}</td>
                    <td className="table-cell text-right">
                      {b.resolution_source === 'AI'
                        ? <span className="inline-flex items-center gap-1 text-xs text-green-600"><Zap size={11} /> STP</span>
                        : <span className="text-xs text-acorn-600">Review →</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selected && <BreakDetail brk={selected} onClose={() => setSelected(null)} onResolved={() => {
        setSelected(null);
        // Invalidate dashboard KPI caches so counts update across tabs, then re-query here.
        clearCacheKey('/api/fund-ops/dashboard');
        refetch();
        refetchSummary();
      }} />}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Break detail / AI resolution panel
// ---------------------------------------------------------------------------
function BreakDetail({ brk, onClose, onResolved }: { brk: Break; onClose: () => void; onResolved: () => void }) {
  const [resolving, setResolving] = useState(false);
  const [resolved, setResolved] = useState(brk.status === 'resolved' || brk.status === 'auto_resolved');
  const [explanation, setExplanation] = useState('');
  const [explaining, setExplaining] = useState(false);

  const handleResolve = async () => {
    setResolving(true);
    try {
      await fetch('/api/breaks/resolve', {
        method: 'POST', headers: getAIHeaders(), body: JSON.stringify({ break_id: brk.break_id }),
      });
      setResolved(true);
      setTimeout(onResolved, 1200);
    } finally { setResolving(false); }
  };

  const handleExplain = async () => {
    setExplaining(true);
    setExplanation('');
    try {
      const res = await fetch('/api/breaks/explain', {
        method: 'POST', headers: getAIHeaders(), body: JSON.stringify({ break_data: brk }),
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
            try { const p = JSON.parse(line.slice(6)); if (p.content) { full += p.content; setExplanation(full); } } catch {}
          }
        }
      }
    } finally { setExplaining(false); }
  };

  return (
    <div className="fixed inset-0 z-[10001] flex justify-end">
      <div className="absolute inset-0 bg-black/40" onClick={onClose} />
      <div className="relative w-full max-w-xl bg-surface shadow-2xl overflow-y-auto" style={{ animation: 'slide-in-right 0.2s ease-out' }}>
        <div className="sticky top-0 bg-surface border-b px-6 py-4 flex items-start justify-between z-10">
          <div>
            <h2 className="text-lg font-bold text-gray-900">{brk.fund_name}</h2>
            <p className="text-sm text-gray-500">{TYPE_LABEL[brk.break_type]} break · {brk.custodian} · {formatCurrency(brk.amount_usd, false)}</p>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600"><X size={20} /></button>
        </div>

        <div className="p-6 space-y-5">
          {/* AI classification */}
          <div className="rounded-lg border border-acorn-100 bg-acorn-50 p-4">
            <div className="flex items-center gap-2 mb-2">
              <Sparkles size={15} className="text-acorn-500" />
              <span className="text-sm font-semibold text-acorn-800">AI Classification &amp; Proposed Resolution</span>
            </div>
            <div className="grid grid-cols-2 gap-3 text-sm">
              <div><span className="text-gray-500">Predicted type:</span> <span className="font-medium">{TYPE_LABEL[brk.predicted_type]}</span></div>
              <div><span className="text-gray-500">Confidence:</span> <span className={`font-medium ${brk.confidence >= 0.85 ? 'text-green-600' : 'text-amber-600'}`}>{(brk.confidence * 100).toFixed(0)}%</span></div>
            </div>
            <p className="text-sm text-gray-700 mt-3"><span className="text-gray-500">Root cause:</span> {brk.root_cause}</p>
            <p className="text-sm text-gray-700 mt-2"><span className="text-gray-500">Proposed resolution:</span> {brk.proposed_resolution}</p>
          </div>

          {/* Actions */}
          <div className="flex items-center gap-3">
            {resolved ? (
              <span className="inline-flex items-center gap-1.5 text-sm text-green-600 font-medium">
                <Check size={16} /> Resolution accepted — logged to audit trail
              </span>
            ) : (
              <button onClick={handleResolve} disabled={resolving}
                className="inline-flex items-center gap-1.5 px-4 py-2 bg-acorn-500 text-white rounded-lg text-sm font-medium hover:bg-acorn-600 disabled:opacity-50">
                <Check size={15} /> {resolving ? 'Approving…' : 'Approve resolution'}
              </button>
            )}
            <button onClick={handleExplain} disabled={explaining}
              className="inline-flex items-center gap-1.5 px-4 py-2 border border-acorn-300 text-acorn-700 rounded-lg text-sm font-medium hover:bg-acorn-50 disabled:opacity-50">
              <Sparkles size={15} /> {explaining ? 'Analyzing…' : 'Ask AI'}
            </button>
          </div>

          {explanation && (
            <div className="rounded-lg bg-gray-50 p-4 text-sm text-gray-800 prose prose-sm max-w-none"
                 dangerouslySetInnerHTML={{ __html: renderMarkdown(explanation) }} />
          )}

          {/* Data lineage trail */}
          {brk.lineage && brk.lineage.length > 0 && (
            <div>
              <h3 className="text-xs font-semibold text-gray-500 uppercase mb-2">Data Lineage Trail</h3>
              <div className="flex flex-col gap-0">
                {brk.lineage.map((s, i) => (
                  <div key={i} className="flex items-start gap-2">
                    <div className="flex flex-col items-center">
                      <span className="w-2 h-2 rounded-full bg-acorn-500 mt-1.5" />
                      {i < brk.lineage!.length - 1 && <span className="w-px flex-1 bg-acorn-200 min-h-[18px]" />}
                    </div>
                    <div className="pb-2">
                      <p className="text-xs font-medium text-gray-700">{s.stage}</p>
                      <p className="text-xs text-gray-500">{s.detail}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Audit trail */}
          <div>
            <h3 className="text-xs font-semibold text-gray-500 uppercase mb-1">Audit Trail</h3>
            <p className="text-sm text-gray-600 bg-gray-50 rounded p-3 font-mono text-xs leading-relaxed">{brk.audit_trail}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
