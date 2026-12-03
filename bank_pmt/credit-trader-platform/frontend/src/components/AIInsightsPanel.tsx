import { useRef, useState } from "react";
import { Briefing, ChatModel, Citation, MODEL_OPTIONS, Persona } from "../api";
import { ChatPanel } from "./ChatPanel";

function BriefingBody({
  body,
  citationCount,
  onChipClick,
}: {
  body: string;
  citationCount: number;
  onChipClick: (idx: number) => void;
}) {
  const parts = body.split(/(\[\d+\])/g);
  return (
    <p className="text-xs leading-relaxed text-gray-300 whitespace-pre-wrap">
      {parts.map((part, i) => {
        const m = part.match(/^\[(\d+)\]$/);
        if (m) {
          const n = parseInt(m[1], 10);
          if (n >= 1 && n <= citationCount) {
            return (
              <button
                key={i}
                type="button"
                onClick={() => onChipClick(n - 1)}
                className="inline-flex items-center justify-center align-baseline mx-0.5 px-1.5 py-0 min-w-[18px] h-[16px] rounded-full bg-accent-cyan/15 hover:bg-accent-cyan/30 border border-accent-cyan/40 hover:border-accent-cyan text-accent-cyan font-mono text-[10px] font-semibold leading-none transition-colors cursor-pointer focus:outline-none focus:ring-1 focus:ring-accent-cyan/60"
                aria-label={`Jump to source ${n}`}
              >
                {n}
              </button>
            );
          }
        }
        return <span key={i}>{part}</span>;
      })}
    </p>
  );
}

export function AIInsightsPanel({
  briefing,
  citations,
  loading,
  persona,
}: {
  briefing: Briefing | null;
  citations: Citation[];
  loading: boolean;
  persona: Persona;
}) {
  const [model, setModel] = useState<ChatModel>("genie");
  const sourceRefs = useRef<Array<HTMLLIElement | null>>([]);
  const [flashIdx, setFlashIdx] = useState<number | null>(null);

  const handleChipClick = (idx: number) => {
    const el = sourceRefs.current[idx];
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    setFlashIdx(idx);
    window.setTimeout(() => {
      setFlashIdx((cur) => (cur === idx ? null : cur));
    }, 1200);
  };

  const suggestions = briefing
    ? [
        "Summarize the briefing in 3 bullets",
        "Why is this confidence high?",
        "What's the biggest risk today?",
      ]
    : [
        "What's my hit ratio this week?",
        "Top sector by notional?",
        "Any RFQs wide of market?",
      ];

  return (
    <aside className="rounded-lg border border-accent-ai/40 bg-gradient-to-b from-accent-ai/15 to-terminal-card flex flex-col w-full h-full overflow-hidden">
      <div className="px-5 py-4 border-b border-accent-ai/30 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center justify-center w-6 h-6 rounded bg-accent-ai/40 text-accent-cyan text-[10px] font-bold tracking-widest">
            AI
          </span>
          <span className="text-sm font-semibold text-gray-100 uppercase tracking-widest">
            AI Insights
          </span>
        </div>
        <select
          value={model}
          onChange={(e) => setModel(e.target.value as ChatModel)}
          aria-label="Model"
          className="text-[10px] uppercase tracking-widest text-gray-300 font-mono bg-terminal-card border border-terminal-border rounded px-2 py-1 focus:outline-none focus:border-accent-cyan/50 hover:border-accent-cyan/40 transition-colors cursor-pointer"
        >
          {MODEL_OPTIONS.map((m) => (
            <option key={m.id} value={m.id} className="bg-terminal-card">
              {m.label}
            </option>
          ))}
        </select>
      </div>

      <div className="border-b border-terminal-border px-5 py-4 space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-[10px] font-semibold uppercase tracking-widest text-gray-300">
            Morning Briefing
          </span>
          {briefing && (
            <span className="text-[10px] uppercase tracking-widest text-gray-500 font-mono">
              {briefing.briefing_date}
            </span>
          )}
        </div>

        {loading && (
          <div className="space-y-2 animate-pulse-glow">
            <div className="h-4 bg-terminal-elevated/30 rounded" />
            <div className="h-3 bg-terminal-elevated/30 rounded w-11/12" />
            <div className="h-3 bg-terminal-elevated/30 rounded w-9/12" />
          </div>
        )}

        {!loading && !briefing && (
          <div className="text-xs text-gray-500">
            No briefing available for this persona yet.
          </div>
        )}

        {!loading && briefing && (
          <>
            <div className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-widest bg-accent-profit/15 text-accent-profit border border-accent-profit/25">
              High Confidence
            </div>
            <h3 className="font-display text-base font-semibold text-white leading-snug">
              {briefing.headline}
            </h3>
            <BriefingBody
              body={briefing.body}
              citationCount={Math.min(citations.length, 4)}
              onChipClick={handleChipClick}
            />
            {citations.length > 0 && (
              <div className="pt-3 border-t border-terminal-border/60">
                <div className="text-[10px] font-semibold uppercase tracking-widest text-gray-500 mb-2">
                  Sources
                </div>
                <ol className="space-y-1.5">
                  {citations.slice(0, 4).map((c, i) => {
                    const isFlashing = flashIdx === i;
                    return (
                      <li
                        key={c.id}
                        ref={(el) => {
                          sourceRefs.current[i] = el;
                        }}
                        className={`group relative flex gap-2 text-[11px] leading-relaxed text-gray-400 rounded px-1.5 py-1 -mx-1.5 transition-colors duration-300 ${
                          isFlashing
                            ? "bg-accent-cyan/15 ring-1 ring-accent-cyan/40"
                            : ""
                        }`}
                      >
                        <span className="font-mono text-accent-cyan shrink-0">
                          [{i + 1}]
                        </span>
                        <span className="flex-1 min-w-0">
                          <span className="font-semibold text-gray-300">
                            {c.ref_id}
                          </span>{" "}
                          <span className="text-gray-500">{c.snippet}</span>
                        </span>
                        {c.venue && (
                          <span
                            className="pointer-events-none absolute right-1.5 -top-2 inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full bg-terminal-elevated/90 border border-accent-cyan/40 text-[9px] font-mono font-semibold uppercase tracking-widest text-accent-cyan shadow-lg opacity-0 -translate-y-0.5 group-hover:opacity-100 group-hover:translate-y-0 transition-all duration-150"
                            aria-hidden
                          >
                            <span className="text-gray-500">venue</span>
                            <span>{c.venue}</span>
                          </span>
                        )}
                      </li>
                    );
                  })}
                </ol>
              </div>
            )}
          </>
        )}
      </div>

      <ChatPanel persona={persona} suggestions={suggestions} model={model} />
    </aside>
  );
}
