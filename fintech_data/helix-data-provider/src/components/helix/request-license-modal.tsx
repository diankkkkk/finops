"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Check, LockKeyhole, X } from "lucide-react";
import { licenseIndex, type PublishedIndex } from "@/lib/published-indexes";

/**
 * Request-license modal — fake "talk to sales / contract details" flow.
 * Click "Confirm license" → 1.5s spinner → ownership flip + "View in
 * Your Indexes" CTA. Reuses the demo-modal pattern from /index-builder
 * Submit so the styling and feel match.
 */
export function RequestLicenseModal({
  idx,
  onClose,
}: {
  idx: PublishedIndex;
  onClose: () => void;
}) {
  const [stage, setStage] = useState<"review" | "processing" | "done">("review");
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    if (stage !== "processing") return;
    if (progress >= 100) {
      licenseIndex(idx.id);
      setStage("done");
      return;
    }
    const id = setInterval(() => setProgress((p) => Math.min(100, p + 8)), 80);
    return () => clearInterval(id);
  }, [stage, progress, idx.id]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-sm">
      <div
        className="bg-white rounded-md shadow-xl border border-slate-200 p-5"
        style={{ width: 420, maxWidth: "calc(100vw - 2rem)" }}
      >
        <div className="flex items-start justify-between mb-3 gap-3">
          <div className="min-w-0">
            <div className="text-[10.5px] uppercase tracking-wide font-semibold text-violet-700">
              License an index
            </div>
            <h2 className="text-[15px] font-semibold text-slate-900 mt-0.5 leading-snug truncate">
              {idx.name}
            </h2>
            <div className="text-[11.5px] text-slate-500 mt-0.5">
              {idx.family} · {idx.universe} · {idx.licenseTier}
            </div>
          </div>
          {stage !== "processing" && (
            <button
              type="button"
              onClick={onClose}
              className="p-1 text-slate-400 hover:text-slate-700 rounded shrink-0"
              aria-label="Close"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        {stage === "review" && (
          <>
            <div className="mb-4 rounded border border-violet-200 bg-violet-50/60 px-3 py-2.5">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold text-violet-900 mb-1.5">
                <LockKeyhole className="h-3 w-3 text-violet-700 shrink-0" />
                License terms
              </div>
              <ol className="space-y-1 text-[11px] text-violet-900 leading-snug list-decimal pl-5">
                <li>3–5 bps annual fee on AUM of products tracking the index.</li>
                <li>Daily-calculation feed delivered via Delta Sharing + Iceberg REST.</li>
                <li>Methodology document + rebalance schedule included.</li>
                <li>Cancellable on 90-day notice; feed shuts off when terminated.</li>
              </ol>
            </div>
            <p className="text-[11.5px] text-slate-500 mb-4 leading-relaxed">
              Confirming here logs a license-request to the index-provider's CRM. In production a
              sales rep would contact you within one business day to negotiate AUM tiers and
              redistribution rights.
            </p>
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
                onClick={() => {
                  setStage("processing");
                  setProgress(0);
                }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[12px] font-semibold bg-[color:var(--brand-topbar)] text-white hover:opacity-90"
              >
                Confirm license
              </button>
            </div>
          </>
        )}

        {stage === "processing" && (
          <div className="py-2">
            <div className="text-[12.5px] text-slate-700 mb-2">
              Submitting license request…
            </div>
            <div className="h-1.5 bg-slate-100 rounded">
              <div
                className="h-full bg-[color:var(--brand-topbar)] rounded transition-all"
                style={{ width: `${progress}%` }}
              />
            </div>
          </div>
        )}

        {stage === "done" && (
          <>
            <div className="rounded border border-emerald-200 bg-emerald-50 px-3 py-2.5 mb-4 flex items-start gap-2">
              <Check className="h-3.5 w-3.5 text-emerald-700 shrink-0 mt-0.5" />
              <div className="text-[11.5px] text-emerald-900 leading-snug">
                <strong>License confirmed.</strong> Daily feed access enabled. The index now
                appears under <em>Work → Indexes → Your indexes</em>.
              </div>
            </div>
            <div className="flex flex-col gap-2">
              <Link
                href={`/indexes/${idx.id}`}
                onClick={onClose}
                className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-md text-[12px] font-semibold bg-[color:var(--brand-topbar)] text-white hover:opacity-90"
              >
                Open index detail
              </Link>
              <button
                type="button"
                onClick={onClose}
                className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-md text-[12px] font-medium text-slate-600 hover:bg-slate-50 border border-slate-200"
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
