import { useEffect, useState } from "react";
import { Rfq, Trade, api } from "../api";
import { Badge, BadgeVariant } from "./ui/Badge";
import { Button } from "./ui/Button";
import { TracePanel } from "./TracePanel";

const fmtNotional = (v: number) => `$${(v / 1_000_000).toFixed(1)}MM`;
const fmtSpread = (v: number) => `${v.toFixed(1)}bps`;
const fmtDate = (v: string) =>
  v ? new Date(v).toISOString().slice(0, 16).replace("T", " ") : "";

const statusVariant = (s: Rfq["status"]): BadgeVariant => {
  if (s === "won") return "success";
  if (s === "lost") return "loss";
  if (s === "pending") return "warning";
  return "default";
};

type TraceStep = { step: number; tool: string; args: any; summary: string };

export function DetailDrawer({
  rfq,
  trace,
  onClose,
}: {
  rfq: Rfq | null;
  trace: TraceStep[];
  onClose: () => void;
}) {
  const [trades, setTrades] = useState<Trade[]>([]);
  const [tradesLoading, setTradesLoading] = useState(false);

  useEffect(() => {
    if (!rfq) return;
    let cancelled = false;
    setTradesLoading(true);
    api
      .trades(rfq.id)
      .then((r) => {
        if (!cancelled) setTrades(r.trades);
      })
      .finally(() => {
        if (!cancelled) setTradesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [rfq?.id]);

  useEffect(() => {
    if (!rfq) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [rfq, onClose]);

  if (!rfq) return null;

  return (
    <>
      <div
        className="fixed inset-0 bg-black/60 z-40"
        onClick={onClose}
        aria-hidden
      />
      <aside
        className="fixed right-0 top-0 bottom-0 w-[460px] max-w-full z-50 bg-terminal-card border-l border-terminal-border flex flex-col animate-slide-in-right"
        role="dialog"
        aria-modal="true"
      >
        <div className="sticky top-0 px-5 py-4 border-b border-terminal-border bg-terminal-card flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="font-mono text-accent-cyan text-sm font-semibold">
                {rfq.rfq_id}
              </span>
              <Badge variant={statusVariant(rfq.status)}>{rfq.status}</Badge>
            </div>
            <div className="font-display text-lg font-semibold text-white leading-tight">
              {rfq.security_name}
            </div>
            <div className="text-[11px] uppercase tracking-widest text-gray-500 mt-1">
              {rfq.sector} · {rfq.rating_bucket} · {rfq.product_category}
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

        <div className="flex-1 overflow-y-auto p-5 space-y-6">
          <Section title="Quote">
            <div className="grid grid-cols-2 gap-x-4 gap-y-3 text-xs">
              <KV k="Side" v={
                <Badge variant={rfq.side === "buy" ? "buy" : "sell"}>
                  {rfq.side}
                </Badge>
              } />
              <KV k="Notional" v={<span className="font-mono">{fmtNotional(rfq.notional)}</span>} />
              <KV k="Quoted Spread" v={<span className="font-mono">{fmtSpread(rfq.quoted_spread_bps)}</span>} />
              {rfq.status === "lost" && rfq.winning_spread_bps != null && (
                <KV
                  k="Winning Spread"
                  v={
                    <span className="font-mono font-semibold text-accent-cyan">
                      {fmtSpread(rfq.winning_spread_bps)}
                    </span>
                  }
                />
              )}
              <KV k="Venue" v={rfq.venue} />
              <KV k="Trade Date" v={<span className="font-mono">{fmtDate(rfq.trade_date)}</span>} />
              <KV k="CUSIP" v={<span className="font-mono">{rfq.cusip}</span>} />
            </div>
          </Section>

          <Section title="Counterparties">
            <div className="grid grid-cols-2 gap-x-4 gap-y-3 text-xs">
              <KV k="Client" v={rfq.client_name} />
              <KV k="Dealer" v={rfq.dealer_name || "—"} />
              <KV k="Trader" v={rfq.trader_name} />
            </div>
          </Section>

          <Section title="Fills">
            {tradesLoading ? (
              <div className="text-sm text-gray-500">loading…</div>
            ) : trades.length === 0 ? (
              <div className="text-sm text-gray-500">
                No fills (status: {rfq.status}).
              </div>
            ) : (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-[10px] uppercase tracking-widest text-gray-500 border-b border-terminal-border">
                    <th className="text-left py-2">Time</th>
                    <th className="text-right py-2">Notional</th>
                    <th className="text-right py-2">Exec</th>
                    <th className="text-right py-2">P&amp;L</th>
                  </tr>
                </thead>
                <tbody>
                  {trades.map((t) => (
                    <tr key={t.id} className="border-b border-terminal-border/40">
                      <td className="py-2 font-mono text-gray-400">
                        {fmtDate(t.trade_date)}
                      </td>
                      <td className="py-2 text-right font-mono text-gray-100">
                        {fmtNotional(t.notional)}
                      </td>
                      <td className="py-2 text-right font-mono text-gray-100">
                        {fmtSpread(t.exec_spread_bps)}
                      </td>
                      <td
                        className={`py-2 text-right font-mono ${
                          t.pnl_bps >= 0 ? "text-accent-profit" : "text-accent-loss"
                        }`}
                      >
                        {t.pnl_bps >= 0 ? "+" : ""}
                        {t.pnl_bps.toFixed(2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Section>

          <Section title="Agent Trace">
            <TracePanel trace={trace} />
          </Section>
        </div>

        <div className="sticky bottom-0 px-5 py-3 border-t border-terminal-border bg-terminal-card flex gap-2 justify-end">
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
          <Button variant="primary">Send Quote</Button>
        </div>
      </aside>
    </>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section>
      <div className="text-[10px] font-semibold uppercase tracking-widest text-gray-500 mb-2">
        {title}
      </div>
      {children}
    </section>
  );
}

function KV({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[10px] uppercase tracking-widest text-gray-500">
        {k}
      </span>
      <span className="text-gray-100">{v}</span>
    </div>
  );
}
