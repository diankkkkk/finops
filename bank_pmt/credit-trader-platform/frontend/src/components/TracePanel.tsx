type TraceStep = { step: number; tool: string; args: any; summary: string };

export function TracePanel({ trace }: { trace: TraceStep[] }) {
  if (!trace?.length) {
    return (
      <div className="text-sm text-gray-500">No agent trace available.</div>
    );
  }
  return (
    <ol className="space-y-2">
      {trace.map((s) => (
        <li
          key={s.step}
          className="rounded border border-terminal-border bg-terminal-bg/40 px-3 py-2"
        >
          <div className="flex items-center gap-2 mb-1">
            <span className="text-[10px] font-mono text-gray-500">
              #{String(s.step).padStart(2, "0")}
            </span>
            <span className="text-[10px] font-semibold uppercase tracking-widest text-accent-cyan">
              {s.tool}
            </span>
          </div>
          <div className="text-xs text-gray-300 leading-relaxed">
            {s.summary}
          </div>
        </li>
      ))}
    </ol>
  );
}
