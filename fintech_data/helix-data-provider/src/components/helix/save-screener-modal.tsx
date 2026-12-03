"use client";

import { useEffect, useRef, useState } from "react";
import { Bookmark, Check, X } from "lucide-react";

/**
 * Save-screener modal — styled save dialog matching the existing
 * demo-modal pattern (request-license-modal, Index Submit). Two
 * stages: input (name field + filter preview) → done (UC-path
 * confirmation that mirrors the bottom-right SaveToast).
 *
 * The user-facing copy frames the write as a governed UC Delta
 * write even though the actual persistence is localStorage in this
 * demo. The page-level Save button + the LLM-driven save-screener
 * action both open this modal.
 */
export function SaveScreenerModal({
  filterSummary,
  matchCount,
  initialName,
  initialDescription,
  onSave,
  onClose,
}: {
  filterSummary: string;
  matchCount: number;
  initialName?: string;
  initialDescription?: string;
  onSave: (name: string, description: string) => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(initialName ?? "");
  const [description, setDescription] = useState(initialDescription ?? "");
  const [stage, setStage] = useState<"input" | "done">("input");
  const [progress, setProgress] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  // Autofocus the name field on open.
  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  // Esc closes; Enter in the input submits.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  // Brief progress animation for the "writing to UC" stage feel.
  useEffect(() => {
    if (stage !== "done") return;
    if (progress >= 100) return;
    const id = setInterval(() => setProgress((p) => Math.min(100, p + 18)), 40);
    return () => clearInterval(id);
  }, [stage, progress]);

  const trimmedName = name.trim();
  const canSubmit = trimmedName.length > 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-sm">
      <div
        className="bg-white rounded-md shadow-xl border border-slate-200 p-5"
        style={{ width: 440, maxWidth: "calc(100vw - 2rem)" }}
      >
        <div className="flex items-start justify-between mb-3 gap-3">
          <div className="min-w-0">
            <div className="text-[10.5px] uppercase tracking-wide font-semibold text-violet-700">
              Save screen
            </div>
            <h2 className="text-[15px] font-semibold text-slate-900 mt-0.5 leading-snug">
              {stage === "input" ? "Save this filter as a named screen" : "Saved"}
            </h2>
            <div className="text-[11.5px] text-slate-500 mt-0.5">
              {matchCount} {matchCount === 1 ? "name" : "names"} match this filter today
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-slate-400 hover:text-slate-700 rounded shrink-0"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {stage === "input" && (
          <>
            <div className="mb-3 rounded border border-violet-200 bg-violet-50/60 px-3 py-2.5">
              <div className="flex items-center gap-1.5 text-[10.5px] uppercase tracking-wide font-semibold text-violet-700 mb-1">
                <Bookmark className="h-3 w-3 text-violet-700 shrink-0" />
                Filter to save
              </div>
              <div className="text-[11.5px] text-violet-900 leading-snug">
                {filterSummary}
              </div>
            </div>

            <label className="block mb-3">
              <span className="block text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1">
                Screen name
              </span>
              <input
                ref={inputRef}
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && canSubmit && (e.metaKey || e.ctrlKey)) {
                    setStage("done");
                    setProgress(0);
                    onSave(trimmedName, description.trim());
                  }
                }}
                placeholder='e.g. "Mid-Cap Defenders"'
                className="w-full px-3 py-2 text-[13px] border border-slate-300 rounded focus:border-[color:var(--brand-topbar)] focus:outline-none focus:ring-1 focus:ring-[color:var(--brand-topbar)]"
              />
            </label>

            <label className="block mb-4">
              <span className="block text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1">
                Description <span className="font-normal normal-case text-slate-400">(optional)</span>
              </span>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                rows={2}
                placeholder="What this screen captures — e.g., 'Defensive mid-cap names with positive quality and low-vol z-scores. Rebalance quarterly.'"
                className="w-full px-3 py-2 text-[12.5px] border border-slate-300 rounded focus:border-[color:var(--brand-topbar)] focus:outline-none focus:ring-1 focus:ring-[color:var(--brand-topbar)] resize-none leading-snug"
              />
              <span className="block mt-1 text-[10.5px] text-slate-500">
                Writes to <code className="font-mono text-[10px] bg-slate-100 px-1 py-0.5 rounded">saved_screens</code>
              </span>
            </label>

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={onClose}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[12px] text-slate-600 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!canSubmit}
                onClick={() => {
                  setStage("done");
                  setProgress(0);
                  onSave(trimmedName, description.trim());
                }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[12px] font-semibold bg-[color:var(--brand-topbar)] text-white hover:opacity-90 disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <Bookmark className="h-3 w-3" />
                Save screen
              </button>
            </div>
          </>
        )}

        {stage === "done" && (
          <>
            <div className="mb-3 rounded border border-emerald-200 bg-emerald-50/70 px-3 py-2.5 flex items-start gap-2">
              <Check className="h-4 w-4 text-emerald-700 shrink-0 mt-0.5" />
              <div className="text-[11.5px] text-emerald-900 leading-snug">
                <strong>&ldquo;{trimmedName}&rdquo;</strong> saved to{" "}
                <code className="font-mono text-[10.5px] bg-white/60 text-emerald-900 px-1 py-0.5 rounded">
                  saved_screens
                </code>
                .
                <div className="mt-1 text-emerald-800">
                  Now queryable from Genie + MCP consumers under your subscriber scope.
                </div>
              </div>
            </div>
            <div className="mb-4">
              <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1">
                Write progress
              </div>
              <div className="h-1.5 bg-slate-100 rounded overflow-hidden">
                <div
                  className="h-full bg-emerald-500 transition-all"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
            <div className="flex justify-end">
              <button
                type="button"
                onClick={onClose}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[12px] font-semibold bg-[color:var(--brand-topbar)] text-white hover:opacity-90"
              >
                Done
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
