import { useState } from "react";
import { FileText, List, Zap, Database, Cpu, Quote, ExternalLink, ArrowRight } from "lucide-react";
import type { AuditNodeData, EvidenceLink, EvidenceQuoteData } from "./GraphViewer";
import SpanViewer from "./SpanViewer";

type Props = {
  node?: AuditNodeData;
};

const fallback = (
  <div className="flex h-full flex-col items-center justify-center gap-3 px-6 py-10 text-center text-muted-foreground">
    <FileText className="h-8 w-8 opacity-50" />
    <div className="text-lg font-semibold">Inspector</div>
    <p className="max-w-xs text-sm opacity-70">
      Select a node to review its raw input/output, metadata, and evidence links.
    </p>
  </div>
);

export default function Inspector({ node }: Props) {
  const [activeSpan, setActiveSpan] = useState<{
    spanId: string;
    sessionId: string;
    highlightText?: string;
  } | null>(null);

  if (!node) {
    return fallback;
  }

  return (
    <div className="flex h-full min-w-0 flex-col overflow-hidden">
      {/* Sticky header -- always visible */}
      <div className="flex-shrink-0 border-b bg-background px-5 py-3">
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-secondary px-2.5 py-1 text-[11px] font-semibold uppercase">
            <Zap className="h-3 w-3 text-amber-400" />
            {node.type === "human_review" ? "HITL" : node.type}
          </span>
          {node.detail && <span className="text-xs text-muted-foreground">{node.detail}</span>}
        </div>
        <h3 className="mt-1 text-base font-semibold leading-tight">{node.title}</h3>
      </div>

      {/* Scrollable content */}
      <div className="min-h-0 min-w-0 flex-1 overflow-x-hidden overflow-y-auto">
      <div className="flex min-w-0 flex-col gap-4 p-5">

      {/* Input / Output Summaries */}
      <div className="space-y-2 rounded-xl border bg-card p-4">
        <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          Input / Output
        </div>
        <div className="overflow-hidden rounded-lg border bg-background text-xs">
          <div className="border-b bg-muted px-3 py-2 font-mono text-[11px] uppercase tracking-wide text-muted-foreground">
            Input
          </div>
          <pre className="whitespace-pre-wrap break-words px-3 py-2 text-[13px] leading-relaxed text-amber-700">
            {node.input ?? "—"}
          </pre>
        </div>
        <div className="overflow-hidden rounded-lg border bg-background text-xs">
          <div className="border-b bg-muted px-3 py-2 font-mono text-[11px] uppercase tracking-wide text-muted-foreground">
            Output
          </div>
          <pre className="whitespace-pre-wrap break-words px-3 py-2 text-[13px] leading-relaxed text-emerald-700">
            {node.output ?? "—"}
          </pre>
        </div>
      </div>

      {/* Reasoning */}
      {node.reasoning && (
        <div className="min-w-0 overflow-hidden rounded-xl border bg-card p-4">
          <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            Reasoning
          </div>
          <p className="text-[13px] leading-relaxed text-foreground whitespace-pre-wrap break-words">
            {node.reasoning}
          </p>
        </div>
      )}

      {/* Key Facts */}
      {(() => {
        const facts = node.keyFacts
          ? node.keyFacts.split("\n").filter(Boolean).map((l) => l.replace(/^-\s*/, ""))
          : node.output
            ? node.output
                .split(/\.\s+|\n/)
                .map((s) => s.replace(/^-\s*/, "").trim())
                .filter((s) => s.length > 5)
            : [];
        if (facts.length === 0) return null;
        return (
          <div className="rounded-xl border bg-card p-4 overflow-hidden">
            <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              <List className="h-3.5 w-3.5" />
              Key Facts
            </div>
            <ul className="space-y-1 rounded-lg border bg-amber-50/60 px-4 py-3 text-[13px] leading-relaxed text-foreground overflow-hidden">
              {facts.map((text, i) => (
                <li key={i} className="flex items-start gap-2 min-w-0">
                  <span className="mt-1.5 h-1.5 w-1.5 flex-shrink-0 rounded-full bg-amber-500/70" />
                  <span className="break-words" style={{ overflowWrap: "anywhere" }}>{text}</span>
                </li>
              ))}
            </ul>
          </div>
        );
      })()}

      {/* Evidence Quotes — only for reasoning and decision steps */}
      {(node.type === "reasoning" || node.type === "decision") &&
        node.evidenceQuotes && node.evidenceQuotes.length > 0 && (
        <div className="rounded-xl border bg-card p-4">
          <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            <Quote className="h-3.5 w-3.5" />
            Evidence
            <span className="rounded-full bg-violet-100 px-2 py-0.5 text-[10px] font-bold text-violet-700">
              {node.evidenceQuotes.length}
            </span>
          </div>
          <div className="space-y-2.5">
            {node.evidenceQuotes.map((q: EvidenceQuoteData, i: number) => (
              <div
                key={`eq-${i}`}
                className="min-w-0 max-w-full overflow-hidden rounded-lg border border-violet-200/60 bg-violet-50/40"
              >
                <blockquote className="max-w-full whitespace-pre-wrap break-words border-l-2 border-violet-400 px-3 py-2.5 text-[13px] italic leading-relaxed text-foreground" style={{ overflowWrap: "anywhere" }}>
                  &ldquo;{q.text}&rdquo;
                </blockquote>
                <div className="flex min-w-0 flex-wrap items-center justify-between gap-2 border-t border-violet-200/40 px-3 py-1.5">
                  <div className="flex min-w-0 items-center gap-2 text-[11px] text-muted-foreground">
                    <span className="min-w-0 truncate font-medium text-violet-700">{q.span_name || "span"}</span>
                    <span className="rounded bg-muted px-1.5 py-0.5 text-[10px]">
                      {q.field === "inputs" ? "from inputs" : "from outputs"}
                    </span>
                  </div>
                  {q.span_id && node.sessionId && (
                    <button
                      type="button"
                      className="flex items-center gap-1 text-[11px] font-medium text-violet-600 hover:text-violet-500"
                      onClick={() =>
                        setActiveSpan({
                          spanId: q.span_id,
                          sessionId: node.sessionId!,
                          highlightText: q.text,
                        })
                      }
                    >
                      <ArrowRight className="h-3 w-3" />
                      Trace
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Provenance */}
      <div className="rounded-xl border bg-card p-4 space-y-3">
        <div>
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Model</p>
          {node.modelName ? (
            <div className="mt-1 inline-flex items-center gap-1.5 rounded-full bg-violet-100 px-3 py-1 text-xs font-medium text-violet-800">
              <Cpu className="h-3 w-3" />
              {node.modelName}
            </div>
          ) : (
            <div className="mt-1 text-sm text-muted-foreground">—</div>
          )}
        </div>
        <div>
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Logged at</p>
          <div className="mt-1 text-sm">{node.meta.timestamp}</div>
        </div>
      </div>

      {/* Sources */}
      {((node.dataSources && node.dataSources.length > 0) || (node.evidenceLinks && node.evidenceLinks.length > 0)) && (
        <div className="rounded-xl border bg-card p-4">
          <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            <Database className="h-3.5 w-3.5" />
            Sources
          </div>
          <ul className="space-y-1 rounded-lg border bg-sky-50/60 px-3 py-2">
            {node.dataSources?.map((ds, i) => (
              <li key={`ds-${i}`} className="flex items-start gap-2 text-[13px]">
                <span className="mt-1.5 h-1.5 w-1.5 flex-shrink-0 rounded-full bg-sky-500/70" />
                <span className="font-mono text-xs break-all">{ds}</span>
              </li>
            ))}
            {node.evidenceLinks?.map((link: EvidenceLink, i: number) => (
              <li key={`ev-${i}`} className="flex items-start gap-2 text-[13px]">
                <ExternalLink className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-blue-500" />
                <a
                  href={link.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs text-blue-500 hover:text-blue-400 hover:underline break-all"
                >
                  {link.label}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Span Viewer slide-over */}
      {activeSpan && (
        <SpanViewer
          sessionId={activeSpan.sessionId}
          spanId={activeSpan.spanId}
          highlightText={activeSpan.highlightText}
          onClose={() => setActiveSpan(null)}
        />
      )}
      </div>
      </div>
    </div>
  );
}
