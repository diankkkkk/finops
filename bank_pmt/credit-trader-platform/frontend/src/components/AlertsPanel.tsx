import { useEffect, useState } from "react";
import { ActiveAlert, api, Persona } from "../api";

const SEVERITY_STYLES: Record<
  ActiveAlert["severity"],
  { dot: string; label: string; color: string }
> = {
  high: {
    dot: "bg-accent-loss",
    label: "HIGH",
    color: "text-accent-loss",
  },
  medium: {
    dot: "bg-accent-warning",
    label: "MED",
    color: "text-accent-warning",
  },
  low: {
    dot: "bg-accent-cyan",
    label: "LOW",
    color: "text-accent-cyan",
  },
};

const KIND_ICON: Record<ActiveAlert["kind"], string> = {
  pending: "⏱",
  lost: "↘",
  quiet: "🌙",
  vs_market: "⚠",
  underperforming: "📉",
  narrow_loss: "≈",
  concentration: "⚖",
};

export function AlertsPanel({ persona }: { persona: Persona }) {
  const [data, setData] = useState<ActiveAlert[] | null>(null);
  const [openIdx, setOpenIdx] = useState<number | null>(null);

  useEffect(() => {
    api
      .alerts(persona)
      .then((r) => setData(r.alerts))
      .catch(() => setData([]));
    setOpenIdx(null);
  }, [persona]);

  return (
    <aside className="rounded-lg border border-accent-ai/40 bg-gradient-to-b from-accent-ai/15 to-terminal-card flex flex-col overflow-hidden">
      <div className="px-5 py-3 border-b border-accent-ai/30 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center justify-center w-6 h-6 rounded bg-accent-warning/20 text-accent-warning text-[11px] font-bold">
            !
          </span>
          <span className="text-sm font-semibold text-gray-100 uppercase tracking-widest">
            Active Alerts
          </span>
        </div>
        {data && (
          <span className="text-[10px] uppercase tracking-widest text-gray-500 font-mono">
            {data.length}
          </span>
        )}
      </div>

      <div className="px-5 py-3 space-y-2">
        {data === null && (
          <div className="space-y-2 animate-pulse-glow">
            {Array.from({ length: 3 }).map((_, i) => (
              <div
                key={i}
                className="h-[58px] rounded border border-terminal-border bg-terminal-elevated/15"
              />
            ))}
          </div>
        )}
        {data && data.length === 0 && (
          <div className="text-xs text-gray-500 italic">
            All clear — no active alerts.
          </div>
        )}
        {data?.map((a, i) => {
          const sev = SEVERITY_STYLES[a.severity];
          const isOpen = openIdx === i;
          return (
            <button
              key={i}
              type="button"
              onClick={() => setOpenIdx(isOpen ? null : i)}
              className="w-full text-left rounded border border-terminal-border bg-terminal-bg/40 px-3 py-2 hover:border-accent-warning/50 transition-colors"
              aria-expanded={isOpen}
            >
              <div className="flex items-start justify-between gap-2 mb-1">
                <div className="flex items-center gap-2 min-w-0">
                  <span className={`inline-block w-1.5 h-1.5 rounded-full ${sev.dot}`} />
                  <span className="text-[10px] uppercase tracking-widest text-gray-500">
                    {KIND_ICON[a.kind]} {a.kind.replace("_", " ")}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`text-[9px] font-mono font-semibold uppercase tracking-widest ${sev.color}`}
                  >
                    {sev.label}
                  </span>
                  <span className="text-gray-500 text-[10px]">
                    {isOpen ? "▾" : "▸"}
                  </span>
                </div>
              </div>
              <div className="text-xs font-semibold text-gray-100 leading-snug truncate">
                {a.title}
              </div>
              <div className="text-[11px] text-gray-400 leading-relaxed mt-0.5">
                {a.detail}
              </div>
              {isOpen && a.details?.length ? (
                <div className="mt-3 pt-3 border-t border-terminal-border/60 space-y-1.5">
                  {a.details.map((d, di) => (
                    <div
                      key={di}
                      className="flex items-baseline gap-2 text-[11px]"
                    >
                      <span className="text-[9px] uppercase tracking-widest text-gray-500 w-24 shrink-0">
                        {d.label}
                      </span>
                      <span className="text-gray-100 break-words flex-1">
                        {d.value}
                      </span>
                    </div>
                  ))}
                  {a.rfq_id && (
                    <div className="text-[10px] text-gray-500 pt-1 font-mono">
                      RFQ {a.rfq_id}
                    </div>
                  )}
                </div>
              ) : null}
            </button>
          );
        })}
      </div>
    </aside>
  );
}
