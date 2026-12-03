import { useEffect, useCallback, Fragment } from "react";
import { X, Copy, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useGetSpanDetail, type SpanDetailOut } from "@/lib/api";

interface SpanViewerProps {
  sessionId: string;
  spanId: string;
  highlightText?: string;
  onClose: () => void;
}

function copyToClipboard(text: string) {
  navigator.clipboard.writeText(text);
}

function HighlightedText({ text, highlight }: { text: string; highlight?: string }) {
  if (!highlight) return <>{text}</>;

  const escaped = highlight.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const trimmedEscaped = highlight.replace(/[.!?,;:]+$/, "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  let regex = new RegExp(`(${escaped})`, "gi");
  if (!regex.test(text)) {
    if (trimmedEscaped) {
      regex = new RegExp(`(${trimmedEscaped})`, "gi");
      if (!regex.test(text)) return <>{text}</>;
    } else {
      return <>{text}</>;
    }
  }
  regex.lastIndex = 0;

  const parts = text.split(regex);
  return (
    <>
      {parts.map((part, i) => {
        regex.lastIndex = 0;
        return (
          <Fragment key={i}>
            {regex.test(part) ? (
              <mark className="rounded bg-yellow-200/80 px-0.5 dark:bg-yellow-500/30">{part}</mark>
            ) : (
              part
            )}
          </Fragment>
        );
      })}
    </>
  );
}

function TextBlock({ label, text, highlight, color }: {
  label: string;
  text: string | null | undefined;
  highlight?: string;
  color: string;
}) {
  if (!text) return null;

  let formatted = text;
  try {
    const parsed = JSON.parse(text);
    formatted = JSON.stringify(parsed, null, 2);
  } catch {
    /* not JSON */
  }

  return (
    <div className="overflow-hidden rounded-lg border bg-background">
      <div className="border-b bg-muted px-3 py-2 font-mono text-[11px] uppercase tracking-wide text-muted-foreground">
        {label}
      </div>
      <pre className={`max-h-80 overflow-auto whitespace-pre-wrap break-words px-3 py-2 text-[12px] leading-relaxed ${color}`}>
        <HighlightedText text={formatted} highlight={highlight} />
      </pre>
    </div>
  );
}

export default function SpanViewer({ sessionId, spanId, highlightText, onClose }: SpanViewerProps) {
  const { data: raw, isLoading, error } = useGetSpanDetail({
    params: { session_id: sessionId, span_id: spanId },
    query: { enabled: !!spanId },
  });

  const s: SpanDetailOut | null = (() => {
    if (!raw) return null;
    const d = (raw as { data?: SpanDetailOut }).data ?? raw;
    return d && typeof d === "object" && "span_id" in d ? d as SpanDetailOut : null;
  })();

  const onKeyDown = useCallback(
    (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    },
    [onClose],
  );

  useEffect(() => {
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onKeyDown]);

  return (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 z-40 bg-black/20 backdrop-blur-[2px]"
        onClick={onClose}
      />

      {/* Panel */}
      <aside
        className="fixed right-0 top-0 z-50 flex h-full w-full max-w-xl flex-col border-l bg-background shadow-2xl animate-in slide-in-from-right duration-200"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b px-5 py-4">
          <div className="min-w-0">
            <h2 className="text-base font-semibold truncate">
              {isLoading ? "Loading span..." : s?.name ?? "Span"}
            </h2>
            {s?.span_type && (
              <Badge variant="secondary" className="mt-1 text-[10px]">
                {s.span_type}
              </Badge>
            )}
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="shrink-0 rounded-full"
            onClick={onClose}
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4" style={{ scrollbarWidth: "thin" }}>
          {isLoading && (
            <div className="flex items-center justify-center py-16">
              <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
            </div>
          )}

          {error && (
            <div className="rounded-lg border border-destructive/30 bg-destructive/10 p-4 text-sm text-destructive">
              Failed to load span: {error instanceof Error ? error.message : "Unknown error"}
            </div>
          )}

          {s && (
            <>
              {/* Metadata */}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <p className="text-[10px] uppercase tracking-wide text-muted-foreground">Trace ID</p>
                  <button
                    type="button"
                    onClick={() => copyToClipboard(s.trace_id)}
                    className="mt-0.5 flex items-center gap-1 font-mono text-xs text-foreground hover:text-primary"
                    title="Click to copy"
                  >
                    {s.trace_id.slice(0, 16)}...
                    <Copy className="h-3 w-3 text-muted-foreground" />
                  </button>
                </div>
                <div>
                  <p className="text-[10px] uppercase tracking-wide text-muted-foreground">Session ID</p>
                  <button
                    type="button"
                    onClick={() => copyToClipboard(s.session_id)}
                    className="mt-0.5 flex items-center gap-1 font-mono text-xs text-foreground hover:text-primary"
                    title="Click to copy"
                  >
                    {s.session_id.slice(0, 20)}...
                    <Copy className="h-3 w-3 text-muted-foreground" />
                  </button>
                </div>
              
              </div>

              {/* Inputs */}
              <TextBlock label="Inputs" text={s.inputs} highlight={highlightText} color="text-amber-700" />

              {/* Outputs -- with highlighted evidence */}
              <TextBlock label="Outputs" text={s.outputs} highlight={highlightText} color="text-emerald-700" />
            </>
          )}
        </div>
      </aside>
    </>
  );
}
