import { useEffect, useState } from "react";
import { api, AxeRecommendation } from "../api";
import { Button } from "./ui/Button";

export function AxeRecommendationsDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const [data, setData] = useState<AxeRecommendation[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setData(null);
    setError(null);
    api
      .axesRecommendations(30, 10)
      .then((r) => setData(r.recommendations))
      .catch((e) => setError(String(e)));
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <>
      <div
        className="fixed inset-0 bg-black/60 z-40"
        onClick={onClose}
        aria-hidden
      />
      <aside
        className="fixed right-0 top-0 bottom-0 w-[620px] max-w-full z-50 bg-terminal-card border-l border-terminal-border flex flex-col animate-slide-in-right"
        role="dialog"
        aria-modal="true"
      >
        <div className="sticky top-0 px-5 py-4 border-b border-terminal-border bg-terminal-card flex items-start justify-between gap-4">
          <div>
            <div className="text-[10px] uppercase tracking-widest text-gray-500">
              Recommendations
            </div>
            <div className="font-display text-xl font-extrabold text-white leading-tight mt-1">
              Axe Tightening
            </div>
            <div className="text-[11px] text-gray-400 mt-1">
              Top axes by inventory sold · 30-day window
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close"
            className="text-gray-400 hover:text-gray-100 text-2xl leading-none px-2 -mr-2"
          >
            ×
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-3">
          {error && <div className="text-xs text-accent-loss">⚠ {error}</div>}
          {!data && !error && <Skeleton />}
          {data && data.length === 0 && (
            <div className="text-sm text-gray-500">No recommendations.</div>
          )}
          {data?.map((r) => <Card key={r.axe} rec={r} />)}
        </div>

        <div className="sticky bottom-0 px-5 py-3 border-t border-terminal-border bg-terminal-card flex justify-end">
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        </div>
      </aside>
    </>
  );
}

function Card({ rec }: { rec: AxeRecommendation }) {
  return (
    <div className="rounded-lg border border-terminal-border bg-terminal-bg/40 p-4 space-y-2">
      <div className="grid grid-cols-[110px_1fr] gap-y-1 gap-x-3 text-[12px] leading-relaxed">
        <Row k="BOND" v={<span className="text-white">{rec.bond_name}</span>} />
        <Row
          k="SECTOR"
          v={
            <span className="text-gray-200">
              {rec.sector} · {rec.rating_bucket}
            </span>
          }
        />
        <Row
          k="CURRENT AXE"
          v={
            <span className="font-mono text-gray-100">
              {rec.current_spread_bps.toFixed(1)} bps{" "}
              <span className="text-gray-500">(your quoted spread)</span>
            </span>
          }
        />
        <Row
          k="SUGGESTED"
          v={
            <span className="font-mono text-accent-cyan font-semibold">
              {rec.suggested_spread_bps.toFixed(1)} bps{" "}
              <span className="text-gray-500 font-normal">
                (tighten by {rec.tighten_bps.toFixed(1)}bps)
              </span>
            </span>
          }
        />
        <Row
          k="BASIS"
          v={<span className="text-gray-300">{rec.basis}</span>}
        />
        <Row
          k="EFFECTIVE"
          v={<span className="text-gray-400">{rec.effective}</span>}
        />
      </div>
    </div>
  );
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <>
      <span className="text-[10px] font-semibold uppercase tracking-widest text-gray-500 pt-0.5">
        {k}
      </span>
      <span>{v}</span>
    </>
  );
}

function Skeleton() {
  return (
    <div className="space-y-3 animate-pulse-glow">
      {Array.from({ length: 4 }).map((_, i) => (
        <div
          key={i}
          className="h-[150px] rounded-lg border border-terminal-border bg-terminal-bg/40"
        />
      ))}
    </div>
  );
}
