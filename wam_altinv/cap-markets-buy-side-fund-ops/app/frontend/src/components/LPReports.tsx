import { useEffect, useState } from 'react';
import { useApi, formatCurrency, getAIHeaders } from '../hooks/useApi';
import { renderMarkdown } from '../utils/markdown';
import { Users, FileText, Sparkles, Building2, Eye, Pencil, Download } from 'lucide-react';
import LoadingSpinner from './LoadingSpinner';

interface LPFund {
  fund_id: string; fund_name: string; strategy: string; portfolio_manager: string;
  investor_count: number; total_commitment: number; total_nav: number; total_distributed: number;
}
interface LPInvestor {
  investor_id: string; investor_name: string; investor_type: string; domicile: string;
  ownership_pct: number; commitment_usd: number; contributed_usd: number;
  distributed_usd: number; current_nav_usd: number; total_value_usd: number; as_of_date: string;
}
interface FundDetail { fund_id: string; investors: LPInvestor[]; total_nav: number; as_of_date: string | null }

export default function LPReports() {
  const { data: funds } = useApi<LPFund[]>('/api/lp/funds');
  const [selected, setSelected] = useState<string | null>(null);
  const fundId = selected || funds?.[0]?.fund_id || null;
  const fund = funds?.find((f) => f.fund_id === fundId) || null;
  const { data: detail } = useApi<FundDetail>(fundId ? `/api/lp/fund/${fundId}` : null, [fundId]);

  const [letter, setLetter] = useState('');
  const [streaming, setStreaming] = useState(false);
  const [editing, setEditing] = useState(false);

  // Reset the letter when the fund changes.
  useEffect(() => { setLetter(''); setEditing(false); }, [fundId]);

  const currentPeriod = 'Q2 2026';

  const openLetterPdf = async () => {
    if (!fund || !letter) return;
    const res = await fetch('/api/lp/letter/pdf', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ markdown: letter, fund_name: fund.fund_name, period: currentPeriod }),
    });
    const htmlText = await res.text();
    const blob = new Blob([htmlText], { type: 'text/html' });
    const url = URL.createObjectURL(blob);
    window.open(url, '_blank', 'noopener');
    // Revoke shortly after the new tab has loaded it.
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  };

  const generateLetter = async () => {
    if (!fund || streaming) return;
    setLetter('');
    setStreaming(true);
    try {
      const res = await fetch('/api/lp/letter', {
        method: 'POST', headers: getAIHeaders(),
        body: JSON.stringify({
          fund_id: fund.fund_id, fund_name: fund.fund_name, period: currentPeriod,
          kpis: { total_nav: fund.total_nav, total_commitment: fund.total_commitment, total_distributed: fund.total_distributed },
          investors: detail?.investors || [],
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
            try { const p = JSON.parse(line.slice(6)); if (p.content) { full += p.content; setLetter(full); } } catch { /* noop */ }
          }
        }
      }
    } finally { setStreaming(false); }
  };

  if (!funds) return <LoadingSpinner />;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[260px_1fr] gap-6">
      {/* Fund list */}
      <div className="card overflow-hidden self-start">
        <div className="px-4 py-3 border-b border-hairline">
          <h3 className="text-sm font-semibold text-gray-700">Funds</h3>
        </div>
        <div className="divide-y divide-hairline max-h-[70vh] overflow-y-auto">
          {funds.map((f) => (
            <button key={f.fund_id} onClick={() => setSelected(f.fund_id)}
              className={`w-full text-left px-4 py-3 transition-colors ${fundId === f.fund_id ? 'bg-acorn-600/15' : 'hover:bg-black/5'}`}>
              <div className="text-sm font-medium text-gray-900">{f.fund_name}</div>
              <div className="text-xs text-gray-400 mt-0.5 flex items-center gap-1.5">
                <Users size={11} /> {f.investor_count} LPs · {formatCurrency(f.total_nav)}
              </div>
            </button>
          ))}
        </div>
      </div>

      {/* Detail */}
      <div className="space-y-6">
        {fund && (
          <>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <div className="card p-4"><p className="text-xs text-gray-500 uppercase">Fund NAV</p><p className="text-xl font-bold text-gray-900">{formatCurrency(fund.total_nav)}</p></div>
              <div className="card p-4"><p className="text-xs text-gray-500 uppercase">Commitments</p><p className="text-xl font-bold text-gray-900">{formatCurrency(fund.total_commitment)}</p></div>
              <div className="card p-4"><p className="text-xs text-gray-500 uppercase">Distributed</p><p className="text-xl font-bold text-gray-900">{formatCurrency(fund.total_distributed)}</p></div>
              <div className="card p-4"><p className="text-xs text-gray-500 uppercase">Investors</p><p className="text-xl font-bold text-gray-900">{fund.investor_count}</p></div>
            </div>

            {/* Capital accounts */}
            <div className="card overflow-hidden">
              <div className="px-4 py-3 border-b border-hairline flex items-center justify-between">
                <h3 className="text-sm font-semibold text-gray-700 flex items-center gap-1.5">
                  <Building2 size={14} className="text-acorn-500" /> Capital Accounts — {fund.fund_name}
                </h3>
                <span className="text-xs text-gray-500">as of {detail?.as_of_date || '—'}</span>
              </div>
              <table className="w-full">
                <thead><tr>
                  <th className="table-header">Investor</th>
                  <th className="table-header">Type</th>
                  <th className="table-header text-right">Ownership</th>
                  <th className="table-header text-right">Commitment</th>
                  <th className="table-header text-right">Contributed</th>
                  <th className="table-header text-right">Distributed</th>
                  <th className="table-header text-right">Current NAV</th>
                </tr></thead>
                <tbody>
                  {(detail?.investors || []).map((i) => (
                    <tr key={i.investor_id} className="hover:bg-black/5">
                      <td className="table-cell font-medium text-gray-900">{i.investor_name}<div className="text-xs text-gray-500">{i.domicile}</div></td>
                      <td className="table-cell text-gray-400 text-xs">{i.investor_type}</td>
                      <td className="table-cell-num">{i.ownership_pct.toFixed(1)}%</td>
                      <td className="table-cell-num">{formatCurrency(i.commitment_usd)}</td>
                      <td className="table-cell-num">{formatCurrency(i.contributed_usd)}</td>
                      <td className="table-cell-num">{formatCurrency(i.distributed_usd)}</td>
                      <td className="table-cell-num font-medium">{formatCurrency(i.current_nav_usd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Investor letter */}
            <div className="card overflow-hidden">
              <div className="px-4 py-3 border-b border-hairline flex items-center justify-between flex-wrap gap-2">
                <h3 className="text-sm font-semibold text-gray-700 flex items-center gap-1.5">
                  <FileText size={14} className="text-acorn-500" /> Quarterly Investor Letter — {currentPeriod}
                </h3>
                <div className="flex items-center gap-2">
                  {letter && !streaming && (
                    <>
                      <button onClick={() => setEditing((e) => !e)}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-hairline text-gray-600 hover:bg-black/5 transition-colors">
                        {editing ? <><Eye size={14} /> Preview</> : <><Pencil size={14} /> Edit</>}
                      </button>
                      <button onClick={openLetterPdf}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-hairline text-gray-600 hover:bg-black/5 transition-colors">
                        <Download size={14} /> Download PDF
                      </button>
                    </>
                  )}
                  <button onClick={generateLetter} disabled={streaming} data-tour="lp-letter"
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-acorn-500 text-white hover:bg-acorn-400 disabled:opacity-50 transition-colors">
                    <Sparkles size={14} /> {streaming ? 'Generating…' : letter ? 'Regenerate' : 'Generate investor letter'}
                  </button>
                </div>
              </div>
              <div className="p-5">
                {letter ? (
                  editing ? (
                    <textarea value={letter} onChange={(e) => setLetter(e.target.value)}
                      className="w-full h-96 text-sm font-mono bg-surface border border-hairline text-gray-900 rounded-lg p-3 focus:outline-none focus:ring-2 focus:ring-acorn-500 resize-y"
                      spellCheck={false} />
                  ) : (
                    <div className="prose prose-sm max-w-none text-gray-700"
                         dangerouslySetInnerHTML={{ __html: renderMarkdown(letter) }} />
                  )
                ) : (
                  <p className="text-sm text-gray-500 py-6 text-center">
                    Generate an AI-drafted quarterly letter for {fund.fund_name}'s limited partners — grounded in the fund's NAV, performance, and capital activity.
                  </p>
                )}
                {streaming && letter && <span className="inline-block w-1.5 h-4 bg-acorn-400 animate-pulse align-middle ml-0.5" />}
                {editing && <p className="text-xs text-gray-400 mt-2">Edit the markdown above; switch to Preview to see the rendered letter, then Download PDF.</p>}
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
