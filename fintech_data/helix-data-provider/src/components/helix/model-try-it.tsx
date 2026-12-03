"use client";

import { useState } from "react";
import { Play, Loader2, AlertCircle, CheckCircle2 } from "lucide-react";

type TryItProps = {
  /** API endpoint shown in the header (purely cosmetic — Helix calls it server-side). */
  apiEndpoint: string;
  /** Pre-filled sample input — pasted into the JSON box on first render. */
  sampleInput: Record<string, unknown>[];
  /** Mock output returned after a short delay when the user clicks Run. */
  sampleOutput: Record<string, unknown>[];
};

/**
 * Try-It widget for a Helix model. Lets the subscriber paste a small JSON
 * payload (typically a handful of holdings), click Run, and see what the
 * model returns — *without* setting up a Clean Room. Helix orchestrates the
 * invocation server-side and bills per call.
 *
 * For the demo: the Run button mocks the API call with a short delay and
 * returns the model's pre-baked sample output. In production this would
 * POST to `apiEndpoint`.
 */
export function ModelTryIt({ apiEndpoint, sampleInput, sampleOutput }: TryItProps) {
  const [inputText, setInputText] = useState(JSON.stringify(sampleInput, null, 2));
  const [running, setRunning] = useState(false);
  const [output, setOutput] = useState<Record<string, unknown>[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [elapsedMs, setElapsedMs] = useState<number | null>(null);

  const handleRun = async () => {
    // Validate JSON first
    let parsed: unknown;
    try {
      parsed = JSON.parse(inputText);
    } catch (e) {
      setError(`Invalid JSON: ${e instanceof Error ? e.message : String(e)}`);
      setOutput(null);
      return;
    }
    if (!Array.isArray(parsed) || parsed.length === 0) {
      setError("Input must be a non-empty JSON array of objects.");
      setOutput(null);
      return;
    }

    setRunning(true);
    setError(null);
    setOutput(null);
    setElapsedMs(null);

    const start = performance.now();
    // Simulated latency — feels like a real model invocation.
    const delay = 700 + Math.floor(Math.random() * 800);
    await new Promise((r) => setTimeout(r, delay));
    setElapsedMs(Math.round(performance.now() - start));
    setOutput(sampleOutput);
    setRunning(false);
  };

  return (
    <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
      <header className="px-4 py-2.5 border-b border-slate-200 bg-slate-50 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-[12px] font-semibold text-slate-700">POST</span>
          <code className="text-[12px] font-mono text-slate-700 truncate">{apiEndpoint}</code>
        </div>
        <button
          type="button"
          onClick={handleRun}
          disabled={running}
          className="shrink-0 inline-flex items-center gap-1 px-3 py-1 rounded text-[12px] font-medium text-white hover:opacity-90 disabled:opacity-60"
          style={{ background: "var(--brand-topbar)" }}
        >
          {running ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Running
            </>
          ) : (
            <>
              <Play className="h-3.5 w-3.5" />
              Run
            </>
          )}
        </button>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-2">
        {/* Input pane */}
        <div className="lg:border-r border-slate-200">
          <div className="px-4 py-2 border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            Request body (JSON array of input rows)
          </div>
          <textarea
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            spellCheck={false}
            className="block w-full h-[260px] resize-none px-4 py-3 font-mono text-[12px] text-slate-800 bg-white focus:outline-none focus:bg-slate-50/40"
          />
        </div>

        {/* Output pane */}
        <div>
          <div className="px-4 py-2 border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wide text-slate-500 flex items-center gap-2">
            <span>Response (model output rows)</span>
            {output && elapsedMs !== null && (
              <>
                <span className="text-slate-300">·</span>
                <CheckCircle2 className="h-3 w-3 text-green-600" />
                <span className="text-slate-500 normal-case font-normal">
                  {elapsedMs}ms · {output.length} {output.length === 1 ? "row" : "rows"}
                </span>
              </>
            )}
          </div>
          <div className="h-[260px] overflow-auto bg-white">
            {error ? (
              <div className="p-4 flex items-start gap-2 text-[12px] text-red-700 bg-red-50">
                <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
                <pre className="font-mono whitespace-pre-wrap">{error}</pre>
              </div>
            ) : running ? (
              <div className="p-6 flex items-center justify-center text-[12px] text-slate-500">
                <Loader2 className="h-4 w-4 animate-spin mr-2" />
                Running model…
              </div>
            ) : output ? (
              <pre className="px-4 py-3 font-mono text-[12px] text-slate-800 whitespace-pre">
                {JSON.stringify(output, null, 2)}
              </pre>
            ) : (
              <div className="px-4 py-6 text-[12.5px] text-slate-400 italic">
                Click <span className="font-medium text-slate-600">Run</span> to invoke the model with the input above.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
