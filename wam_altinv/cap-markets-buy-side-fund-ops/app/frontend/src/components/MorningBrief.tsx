import { useEffect, useRef, useState } from 'react';
import { X, Sun, AlertTriangle, ArrowRight, MessageSquare } from 'lucide-react';
import { getAIHeaders, formatCurrency } from '../hooks/useApi';
import { renderMarkdown } from '../utils/markdown';
import { STATUS_COLORS, WARNING_COLOR, NEGATIVE_COLOR, NEUTRAL_COLOR } from '../theme/colors';

interface QueueBreak {
  break_id: string; fund_id: string; fund_name: string; break_type: string;
  amount_usd: number; severity: string; status: string; is_material?: boolean;
}

interface MorningBriefProps {
  asOfDate: string;
  kpis: Record<string, number>;
  funds: any[];
  breaks: QueueBreak[];
  onClose: () => void;
}

function Chip({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <div className="rounded-lg px-3 py-2 border border-hairline" style={{ backgroundColor: `${color}12` }}>
      <p className="text-[10px] uppercase tracking-wide text-gray-400">{label}</p>
      <p className="text-lg font-bold leading-tight" style={{ color }}>{value}</p>
    </div>
  );
}

export default function MorningBrief({ asOfDate, kpis, funds, breaks, onClose }: MorningBriefProps) {
  const [summary, setSummary] = useState('');
  const [streaming, setStreaming] = useState(false);
  const started = useRef(false);

  // Most material open/escalated breaks first — these are what needs action.
  const actionable = [...breaks]
    .filter((b) => b.status === 'open' || b.status === 'escalated')
    .sort((a, b) => {
      const esc = (b.status === 'escalated' ? 1 : 0) - (a.status === 'escalated' ? 1 : 0);
      return esc !== 0 ? esc : (b.amount_usd || 0) - (a.amount_usd || 0);
    })
    .slice(0, 8);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    (async () => {
      setStreaming(true);
      try {
        const res = await fetch('/api/morning-brief', {
          method: 'POST',
          headers: getAIHeaders(),
          body: JSON.stringify({ kpis, funds, breaks: actionable }),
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
              try {
                const p = JSON.parse(line.slice(6));
                if (p.content) { full += p.content; setSummary(full); }
              } catch { /* ignore partial chunks */ }
            }
          }
        }
      } finally {
        setStreaming(false);
      }
    })();
  }, []);

  const nav = (tab: string, openChat?: boolean) => {
    window.dispatchEvent(new CustomEvent('navigate-tab', { detail: { tab, openChat } }));
    onClose();
  };

  return (
    <div className="fixed inset-0 z-[10001] bg-black/50 flex items-center justify-center p-8"
         onClick={onClose}>
      <div className="bg-surface rounded-xl shadow-2xl max-w-2xl w-full max-h-[85vh] flex flex-col"
           onClick={(e) => e.stopPropagation()}
           style={{ animation: 'modal-in 0.2s ease-out' }}>
        {/* Header */}
        <div className="flex items-start justify-between px-6 py-4 border-b border-hairline">
          <div className="flex items-center gap-2.5">
            <span className="flex items-center justify-center w-8 h-8 rounded-lg bg-gold-500/15">
              <Sun size={18} className="text-gold-600" />
            </span>
            <div>
              <h2 className="text-base font-bold text-gray-900">Morning Brief</h2>
              <p className="text-xs text-gray-400">As of {asOfDate}</p>
            </div>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700"><X size={20} /></button>
        </div>

        {/* Critical KPI chips */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 px-6 pt-4">
          <Chip label="Open Breaks" value={String(kpis.open_breaks ?? 0)}
                color={kpis.open_breaks ? WARNING_COLOR : STATUS_COLORS.clean} />
          <Chip label="Escalated" value={String(kpis.escalated_breaks ?? 0)}
                color={kpis.escalated_breaks ? NEGATIVE_COLOR : STATUS_COLORS.clean} />
          <Chip label="$ At Risk" value={formatCurrency(kpis.dollar_at_risk ?? 0)} color={WARNING_COLOR} />
          <Chip label="Recon Variance" value={`${(kpis.recon_variance_bps ?? 0).toFixed(1)} bps`}
                color={(kpis.recon_variance_bps ?? 0) >= 15 ? WARNING_COLOR : NEUTRAL_COLOR} />
        </div>

        {/* AI summary */}
        <div className="px-6 py-4 overflow-y-auto">
          {kpis.material_open > 0 && (
            <div className="flex items-center gap-2 rounded-lg border border-amber-400/30 bg-amber-400/10 px-3 py-2 mb-3">
              <AlertTriangle size={15} className="text-amber-600 flex-shrink-0" />
              <p className="text-xs text-amber-600">
                <span className="font-semibold">{kpis.material_open}</span> open break{kpis.material_open === 1 ? '' : 's'} above the materiality threshold.
              </p>
            </div>
          )}
          {summary ? (
            <div className="prose prose-sm max-w-none text-gray-700"
                 dangerouslySetInnerHTML={{ __html: renderMarkdown(summary) }} />
          ) : (
            <div className="flex items-center gap-2 text-sm text-gray-400 py-6">
              <span className="w-2 h-2 rounded-full bg-acorn-400 animate-pulse" />
              Generating your brief…
            </div>
          )}
          {streaming && summary && <span className="inline-block w-1.5 h-4 bg-acorn-400 animate-pulse align-middle ml-0.5" />}
        </div>

        {/* Footer actions */}
        <div className="flex items-center justify-end gap-2 px-6 py-3 border-t border-hairline">
          <button onClick={() => nav('dashboard', true)}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-surface border border-hairline text-gray-700 hover:bg-black/5 transition-colors">
            <MessageSquare size={14} /> Ask AI
          </button>
          <button onClick={() => nav('breaks')}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-acorn-500 text-white hover:bg-acorn-400 transition-colors">
            View Break Queue <ArrowRight size={14} />
          </button>
        </div>
      </div>
    </div>
  );
}
