import { useState } from 'react';
import { useApi, formatCurrency, getAIHeaders } from '../hooks/useApi';
import { renderMarkdown } from '../utils/markdown';
import { X, Check, FileCheck, Sparkles, Send, ShieldCheck, Layers, Clock } from 'lucide-react';
import LoadingSpinner from './LoadingSpinner';

interface PackListItem {
  pack_id: string; fund_id: string; fund_name: string; strategy: string; period: string;
  final_nav_usd: number; prior_nav_usd: number; nav_per_share: number;
  breaks_resolved: number; breaks_open: number; lineage_source_count: number;
  model_version: string; status: string; prepared_by: string; distribution_targets: string[];
}

interface PackDetail extends PackListItem {
  custodian: string; accounting_system: string; shares_outstanding: number;
  approvals: { approver_role: string; approver_name: string; status: string; decision_at: string | null; comment: string }[];
  lineage: { component_name: string; component_type: string; value_usd: number; source_name: string; source_kind: string; source_timestamp: string | null; version: string }[];
  break_log: { break_id: string; break_type: string; amount_usd: number; status: string; resolution_source: string; resolved_by: string; root_cause: string }[];
  performance_summary: { benchmark_name: string; active_bps: number; portfolio_return_pct: number; benchmark_return_pct: number } | null;
}

function packStatusBadge(status: string) {
  const map: Record<string, [string, string]> = {
    draft: ['#64748b', 'Draft'],
    pending_approval: ['#d97706', 'Pending Approval'],
    approved: ['#16a34a', 'Approved'],
  };
  const [color, label] = map[status] || ['#64748b', status];
  return <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium" style={{ backgroundColor: `${color}18`, color }}>{label}</span>;
}

export default function NavPack() {
  const { data: packs, loading, refetch } = useApi<PackListItem[]>('/api/nav-pack/list');
  const [selected, setSelected] = useState<string | null>(null);

  if (loading && !packs) return <LoadingSpinner />;
  if (!packs) return <div className="card p-8 text-gray-500">No NAV packs.</div>;

  const period = packs[0]?.period;
  const pendingCount = packs.filter((p) => p.status !== 'approved').length;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-gray-700">Month-End NAV Packs — {period}</h2>
          <p className="text-xs text-gray-400">Generated continuously from governed data · {pendingCount} awaiting sign-off</p>
        </div>
        <div className="flex items-center gap-2 text-xs text-gray-500">
          <ShieldCheck size={14} className="text-green-600" /> Every figure traceable to source · zero manual extraction
        </div>
      </div>

      <div className="card overflow-hidden" data-tour="nav-pack">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr>
                <th className="table-header">Fund</th>
                <th className="table-header text-right">Final NAV</th>
                <th className="table-header text-right">NAV/Share</th>
                <th className="table-header text-right">Breaks Resolved</th>
                <th className="table-header text-right">Lineage Sources</th>
                <th className="table-header">Status</th>
                <th className="table-header"></th>
              </tr>
            </thead>
            <tbody>
              {packs.map((p) => (
                <tr key={p.pack_id} className="hover:bg-gray-50 cursor-pointer" onClick={() => setSelected(p.pack_id)}>
                  <td className="table-cell font-medium text-gray-900">{p.fund_name}<div className="text-xs text-gray-400">{p.strategy}</div></td>
                  <td className="table-cell-num">{formatCurrency(p.final_nav_usd)}</td>
                  <td className="table-cell-num">{p.nav_per_share.toFixed(2)}</td>
                  <td className="table-cell-num text-green-600">{p.breaks_resolved}</td>
                  <td className="table-cell-num text-gray-600">{p.lineage_source_count}</td>
                  <td className="table-cell">{packStatusBadge(p.status)}</td>
                  <td className="table-cell text-right text-xs text-acorn-600">Open pack →</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {selected && <PackDrawer packId={selected} onClose={() => setSelected(null)} onApproved={refetch} />}
    </div>
  );
}

function PackDrawer({ packId, onClose, onApproved }: { packId: string; onClose: () => void; onApproved: () => void }) {
  const { data, loading, refetch } = useApi<PackDetail>(`/api/nav-pack/${packId}`);
  const [approving, setApproving] = useState(false);
  const [distributed, setDistributed] = useState(false);
  const [narrative, setNarrative] = useState('');
  const [loadingNarr, setLoadingNarr] = useState(false);

  if (loading && !data) return (
    <div className="fixed inset-0 z-[10001] flex justify-end"><div className="absolute inset-0 bg-black/40" onClick={onClose} /><div className="relative w-full max-w-2xl bg-surface p-8"><LoadingSpinner /></div></div>
  );
  if (!data) return null;

  const cfoPending = data.approvals.some((a) => a.approver_role === 'CFO' && a.status === 'pending');
  const isApproved = data.status === 'approved' || distributed;

  const handleApprove = async () => {
    setApproving(true);
    try {
      const res = await fetch('/api/nav-pack/approve', {
        method: 'POST', headers: getAIHeaders(), body: JSON.stringify({ pack_id: packId }),
      });
      await res.json();
      setDistributed(true);
      setTimeout(() => { refetch(); onApproved(); }, 800);
    } finally { setApproving(false); }
  };

  const genNarrative = async () => {
    setLoadingNarr(true);
    setNarrative('');
    try {
      const res = await fetch('/api/nav-pack/narrative', {
        method: 'POST', headers: getAIHeaders(), body: JSON.stringify({ pack_data: data }),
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
            try { const p = JSON.parse(line.slice(6)); if (p.content) { full += p.content; setNarrative(full); } } catch {}
          }
        }
      }
    } finally { setLoadingNarr(false); }
  };

  const navChange = data.final_nav_usd - data.prior_nav_usd;

  return (
    <div className="fixed inset-0 z-[10001] flex justify-end">
      <div className="absolute inset-0 bg-black/40" onClick={onClose} />
      <div className="relative w-full max-w-2xl bg-surface shadow-2xl overflow-y-auto" style={{ animation: 'slide-in-right 0.2s ease-out' }}>
        <div className="sticky top-0 bg-surface border-b px-6 py-4 flex items-start justify-between z-10">
          <div>
            <h2 className="text-lg font-bold text-gray-900 flex items-center gap-2"><FileCheck size={18} className="text-acorn-500" /> NAV Pack — {data.fund_name}</h2>
            <p className="text-sm text-gray-500">{data.period} · {data.model_version} · prepared by {data.prepared_by}</p>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600"><X size={20} /></button>
        </div>

        <div className="p-6 space-y-5">
          {/* NAV figures */}
          <div className="grid grid-cols-3 gap-4">
            <div className="card p-4"><p className="text-xs text-gray-500 uppercase">Final NAV</p><p className="text-xl font-bold text-gray-900">{formatCurrency(data.final_nav_usd)}</p></div>
            <div className="card p-4"><p className="text-xs text-gray-500 uppercase">MoM Change</p><p className={`text-xl font-bold ${navChange >= 0 ? 'text-green-600' : 'text-red-600'}`}>{navChange >= 0 ? '+' : ''}{formatCurrency(navChange)}</p></div>
            <div className="card p-4"><p className="text-xs text-gray-500 uppercase">NAV / Share</p><p className="text-xl font-bold text-gray-900">{data.nav_per_share.toFixed(2)}</p></div>
          </div>

          {/* AI narrative */}
          <div>
            <button onClick={genNarrative} disabled={loadingNarr}
              className="inline-flex items-center gap-1.5 px-3 py-2 border border-acorn-300 text-acorn-700 rounded-lg text-sm font-medium hover:bg-acorn-50 disabled:opacity-50">
              <Sparkles size={15} /> {loadingNarr ? 'Writing…' : 'Generate pack narrative'}
            </button>
            {narrative && (
              <div className="mt-3 rounded-lg bg-gray-50 p-4 text-sm text-gray-800 prose prose-sm max-w-none"
                   dangerouslySetInnerHTML={{ __html: renderMarkdown(narrative) }} />
            )}
          </div>

          {/* Performance summary */}
          {data.performance_summary && (
            <div>
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Performance Summary</h3>
              <div className="grid grid-cols-4 gap-3">
                <div className="card p-3"><p className="text-xs text-gray-500 uppercase">Portfolio</p><p className="text-lg font-bold text-gray-900">{data.performance_summary.portfolio_return_pct >= 0 ? '+' : ''}{data.performance_summary.portfolio_return_pct.toFixed(2)}%</p></div>
                <div className="card p-3"><p className="text-xs text-gray-500 uppercase">Benchmark</p><p className="text-lg font-bold text-gray-600">{data.performance_summary.benchmark_return_pct >= 0 ? '+' : ''}{data.performance_summary.benchmark_return_pct.toFixed(2)}%</p></div>
                <div className="card p-3"><p className="text-xs text-gray-500 uppercase">Active</p><p className={`text-lg font-bold ${data.performance_summary.active_bps >= 0 ? 'text-green-600' : 'text-red-600'}`}>{data.performance_summary.active_bps >= 0 ? '+' : ''}{data.performance_summary.active_bps.toFixed(0)} bps</p></div>
                <div className="card p-3"><p className="text-xs text-gray-500 uppercase">Benchmark</p><p className="text-sm font-medium text-gray-800 mt-1">{data.performance_summary.benchmark_name}</p></div>
              </div>
            </div>
          )}

          {/* Lineage summary — with source version + timestamp */}
          <div>
            <h3 className="text-sm font-semibold text-gray-700 flex items-center gap-1.5 mb-2"><Layers size={14} className="text-acorn-500" /> Data Lineage Summary <span className="text-xs font-normal text-gray-400">(sources · versions · timestamps)</span></h3>
            <div className="card overflow-hidden">
              <table className="w-full">
                <thead><tr><th className="table-header">Component</th><th className="table-header text-right">Value</th><th className="table-header">Source</th><th className="table-header">Version</th><th className="table-header">Timestamp</th></tr></thead>
                <tbody>
                  {data.lineage.map((c, i) => (
                    <tr key={i}>
                      <td className="table-cell">{c.component_name}</td>
                      <td className="table-cell-num">{formatCurrency(c.value_usd)}</td>
                      <td className="table-cell text-gray-600">{c.source_name} <span className="text-xs text-gray-400">({c.source_kind})</span></td>
                      <td className="table-cell text-xs text-gray-500">{c.version}</td>
                      <td className="table-cell text-xs text-gray-500">{c.source_timestamp ? c.source_timestamp.slice(0, 16).replace('T', ' ') : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Break resolution log */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-sm font-semibold text-gray-700">Break Resolution Log</h3>
              <span className="text-xs text-gray-400">{data.breaks_resolved} resolved · {data.breaks_open} open this period</span>
            </div>
            <div className="card overflow-hidden max-h-64 overflow-y-auto">
              <table className="w-full">
                <thead><tr><th className="table-header">Break</th><th className="table-header">Type</th><th className="table-header text-right">Amount</th><th className="table-header">Resolved by</th></tr></thead>
                <tbody>
                  {data.break_log.length === 0 ? (
                    <tr><td className="table-cell text-xs text-gray-400" colSpan={4}>No resolved breaks recorded for this period.</td></tr>
                  ) : data.break_log.map((b, i) => (
                    <tr key={i} className="hover:bg-gray-50">
                      <td className="table-cell font-mono text-xs">{b.break_id}</td>
                      <td className="table-cell text-xs">{b.break_type.replace('_', ' ')}</td>
                      <td className="table-cell-num">{formatCurrency(b.amount_usd, false)}</td>
                      <td className="table-cell text-xs">
                        <span className={b.resolution_source === 'AI' ? 'text-green-600' : 'text-gray-600'}>{b.resolved_by}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Four-eyes approval */}
          <div>
            <h3 className="text-sm font-semibold text-gray-700 mb-2">Four-Eyes Approval</h3>
            <div className="space-y-2">
              {data.approvals.map((a, i) => {
                const approved = a.status === 'approved' || (isApproved && a.approver_role === 'CFO');
                return (
                  <div key={i} className="flex items-center justify-between rounded-lg border border-gray-200 px-4 py-2">
                    <div>
                      <p className="text-sm font-medium text-gray-800">{a.approver_role} — {a.approver_name}</p>
                      {a.comment && <p className="text-xs text-gray-500">{a.comment}</p>}
                    </div>
                    {approved
                      ? <span className="inline-flex items-center gap-1 text-xs text-green-600 font-medium"><Check size={14} /> Approved</span>
                      : <span className="inline-flex items-center gap-1 text-xs text-amber-600"><Clock size={14} /> Pending</span>}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Approve + distribute */}
          {cfoPending && !isApproved ? (
            <button onClick={handleApprove} disabled={approving}
              className="w-full inline-flex items-center justify-center gap-2 px-4 py-3 bg-acorn-500 text-white rounded-lg text-sm font-semibold hover:bg-acorn-600 disabled:opacity-50">
              <Check size={16} /> {approving ? 'Approving & distributing…' : 'Approve NAV pack (CFO sign-off)'}
            </button>
          ) : isApproved ? (
            <div className="rounded-lg border border-green-200 bg-green-50 p-4">
              <div className="flex items-center gap-2 text-sm font-medium text-green-600 mb-2"><Send size={15} /> Approved &amp; distributed</div>
              <div className="flex flex-wrap gap-2">
                {['Fund Administrator', 'Auditor Data Room', 'Board Reporting'].map((t) => (
                  <span key={t} className="text-xs bg-surface border border-green-200 text-green-600 rounded-full px-3 py-1">{t}</span>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
