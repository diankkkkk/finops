import { useEffect, useRef, useState } from "react";
import { api, Persona, VenueKpis } from "../api";

export function VenueKpiPopover({
  venue,
  color,
  persona,
  onClose,
}: {
  venue: string | null;
  color: string;
  persona: Persona;
  onClose: () => void;
}) {
  const [data, setData] = useState<VenueKpis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!venue) return;
    setData(null);
    setError(null);
    api
      .venueKpis(venue, 30, persona)
      .then(setData)
      .catch((e) => setError(String(e)));
  }, [venue, persona]);

  useEffect(() => {
    if (!venue) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("mousedown", onDoc);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("mousedown", onDoc);
    };
  }, [venue, onClose]);

  if (!venue) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-24 pointer-events-none">
      <div
        ref={ref}
        className="pointer-events-auto rounded-lg border border-terminal-border bg-terminal-card shadow-2xl p-4 w-[340px] animate-slide-up"
        role="dialog"
        aria-modal="true"
      >
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <span
              className="inline-block w-2.5 h-2.5 rounded-sm"
              style={{ background: color }}
            />
            <span className="text-sm font-semibold uppercase tracking-widest text-white">
              {venue}
            </span>
          </div>
          <span className="text-[10px] uppercase tracking-widest text-gray-500">
            30 days
          </span>
        </div>

        {error && <div className="text-xs text-accent-loss">⚠ {error}</div>}
        {!data && !error && <Skeleton />}
        {data && (
          <div className="grid grid-cols-2 gap-3">
            <Kpi label="RFQs" value={data.rfq_count.toLocaleString()} />
            <Kpi label="Notional" value={`$${data.notional_mm.toFixed(1)}MM`} />
            <Kpi
              label="Hit ratio"
              value={`${data.hit_ratio_pct.toFixed(1)}%`}
              tone={data.hit_ratio_pct >= 50 ? "good" : "bad"}
            />
            <Kpi
              label="Win rate"
              value={`${data.win_rate_pct.toFixed(1)}%`}
              tone={data.win_rate_pct >= 50 ? "good" : "bad"}
            />
            <Kpi
              label="Avg spread"
              value={`${data.avg_spread_bps.toFixed(1)} bps`}
            />
            <Kpi
              label="P&L"
              value={`$${data.pnl_k.toFixed(1)}K`}
              tone={data.pnl_k >= 0 ? "good" : "bad"}
            />
            <Kpi
              label="Top dealer"
              value={data.top_dealer ?? "—"}
              sub={
                data.top_dealer
                  ? `$${data.top_dealer_notional_mm.toFixed(1)}MM`
                  : undefined
              }
              wide
            />
            <Kpi
              label="Top sector"
              value={data.top_sector ?? "—"}
              wide
            />
          </div>
        )}
      </div>
    </div>
  );
}

function Kpi({
  label,
  value,
  sub,
  tone,
  wide,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "good" | "bad";
  wide?: boolean;
}) {
  const valueColor =
    tone === "good"
      ? "text-accent-profit"
      : tone === "bad"
      ? "text-accent-loss"
      : "text-white";
  return (
    <div
      className={`rounded border border-terminal-border bg-terminal-bg/40 px-3 py-2 ${
        wide ? "col-span-2" : ""
      }`}
    >
      <div className="text-[9px] font-semibold uppercase tracking-widest text-gray-500">
        {label}
      </div>
      <div className={`text-sm font-mono font-semibold mt-0.5 truncate ${valueColor}`}>
        {value}
      </div>
      {sub && (
        <div className="text-[10px] text-gray-500 font-mono mt-0.5">{sub}</div>
      )}
    </div>
  );
}

function Skeleton() {
  return (
    <div className="grid grid-cols-2 gap-3 animate-pulse-glow">
      {Array.from({ length: 8 }).map((_, i) => (
        <div
          key={i}
          className="h-[52px] rounded border border-terminal-border bg-terminal-elevated/20"
        />
      ))}
    </div>
  );
}
