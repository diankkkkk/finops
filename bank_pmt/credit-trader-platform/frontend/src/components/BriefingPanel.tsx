import { Briefing, Citation } from "../api";

export function BriefingPanel({
  briefing,
  citations,
  loading,
}: {
  briefing: Briefing | null;
  citations: Citation[];
  loading: boolean;
}) {
  return (
    <aside className="rounded-lg border border-accent-ai/40 bg-gradient-to-b from-accent-ai/15 to-terminal-card flex flex-col h-full">
      <div className="px-5 py-4 border-b border-accent-ai/30 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center justify-center w-6 h-6 rounded bg-accent-ai/40 text-accent-cyan text-[10px] font-bold tracking-widest">
            AI
          </span>
          <span className="text-sm font-semibold text-gray-100">
            Daily Briefing
          </span>
        </div>
        {briefing && (
          <span className="text-[10px] uppercase tracking-widest text-gray-500 font-mono">
            {briefing.briefing_date}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
        {loading && (
          <div className="space-y-3 animate-pulse-glow">
            <div className="h-5 bg-terminal-elevated/30 rounded" />
            <div className="h-3 bg-terminal-elevated/30 rounded w-11/12" />
            <div className="h-3 bg-terminal-elevated/30 rounded w-10/12" />
            <div className="h-3 bg-terminal-elevated/30 rounded w-9/12" />
          </div>
        )}

        {!loading && !briefing && (
          <div className="text-sm text-gray-500">
            No briefing available for this persona yet.
          </div>
        )}

        {!loading && briefing && (
          <>
            <h3 className="font-display text-lg font-semibold text-white leading-snug">
              {briefing.headline}
            </h3>
            <p className="text-sm leading-relaxed text-gray-300 whitespace-pre-wrap">
              {briefing.body}
            </p>
          </>
        )}

        {!loading && citations.length > 0 && (
          <div className="pt-4 border-t border-terminal-border/60">
            <div className="text-[10px] font-semibold uppercase tracking-widest text-gray-500 mb-2">
              Sources
            </div>
            <ol className="space-y-2">
              {citations.slice(0, 5).map((c, i) => (
                <li
                  key={c.id}
                  className="flex gap-2 text-xs leading-relaxed text-gray-400"
                >
                  <span className="font-mono text-accent-cyan shrink-0">
                    [{i + 1}]
                  </span>
                  <span className="flex-1">
                    <span className="font-semibold text-gray-300">
                      {c.ref_id}
                    </span>{" "}
                    <span className="text-gray-500">{c.snippet}</span>
                  </span>
                </li>
              ))}
            </ol>
          </div>
        )}
      </div>
    </aside>
  );
}
