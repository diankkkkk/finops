import { useState } from "react";
import { Rfq } from "../api";
import { Badge, BadgeVariant } from "./ui/Badge";

const fmtNotional = (v: number) => `$${(v / 1_000_000).toFixed(1)}MM`;
const fmtSpread = (v: number) => `${v.toFixed(1)}bps`;
const fmtDate = (v: string) =>
  v ? new Date(v).toISOString().slice(5, 16).replace("T", " ") : "";

const fmtSignedBps = (v: number | null | undefined) => {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(2)}`;
};

const fmtPnl = (v: number) => {
  if (v === 0) return "+$0";
  const abs = Math.abs(v);
  const sign = v > 0 ? "+" : "-";
  if (abs >= 1000) return `${sign}$${(abs / 1000).toFixed(1)}K`;
  return `${sign}$${abs.toFixed(0)}`;
};

const statusVariant = (s: Rfq["status"]): BadgeVariant => {
  if (s === "won") return "success";
  if (s === "lost") return "loss";
  if (s === "pending") return "warning";
  return "default";
};

const statusTextColor = (s: Rfq["status"]) => {
  if (s === "won") return "text-accent-profit";
  if (s === "lost") return "text-accent-loss";
  if (s === "pending") return "text-accent-warning";
  return "text-gray-400";
};

const vsMarketColor = (v: number | null | undefined) => {
  if (v === null || v === undefined || Number.isNaN(v)) return "text-gray-500";
  if (v > 0) return "text-accent-profit";
  if (v < 0) return "text-accent-loss";
  return "text-gray-400";
};

type OptionalCol = "date" | "client" | "dealer" | "trader";
type Visibility = Record<OptionalCol, boolean>;

const COLUMN_LABELS: Record<OptionalCol, string> = {
  date: "Date",
  client: "Client",
  dealer: "Dealer",
  trader: "Trader",
};

export function RfqGrid({
  rows,
  loading,
  selectedId,
  onSelect,
}: {
  rows: Rfq[];
  loading: boolean;
  selectedId: number | null;
  onSelect: (rfq: Rfq) => void;
}) {
  // Optional columns hidden by default to keep the table narrow so the AI
  // panel fits on the right at typical laptop widths.
  const [visible, setVisible] = useState<Visibility>({
    date: false,
    client: false,
    dealer: false,
    trader: false,
  });

  const toggle = (k: OptionalCol) =>
    setVisible((v) => ({ ...v, [k]: !v[k] }));

  const colCount = 11 + Object.values(visible).filter(Boolean).length;

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-[10px] font-semibold uppercase tracking-widest text-gray-500">
          Columns
        </span>
        {(Object.keys(COLUMN_LABELS) as OptionalCol[]).map((k) => {
          const on = visible[k];
          return (
            <button
              key={k}
              onClick={() => toggle(k)}
              className={[
                "text-[11px] px-2.5 py-1 rounded-full border transition-colors",
                on
                  ? "bg-accent-cyan/15 border-accent-cyan/40 text-accent-cyan"
                  : "bg-terminal-card border-terminal-border text-gray-400 hover:text-gray-200",
              ].join(" ")}
              aria-pressed={on}
            >
              {on ? "✓" : "+"} {COLUMN_LABELS[k]}
            </button>
          );
        })}
      </div>

      <div className="overflow-auto rounded-lg border border-terminal-border bg-terminal-card">
        <table className="w-full text-xs">
          <thead className="sticky top-0 bg-terminal-card z-10">
            <tr className="border-b border-terminal-border text-gray-400 uppercase tracking-widest text-[10px]">
              <Th>RFQ ID</Th>
              {visible.date && <Th>Date</Th>}
              {visible.client && <Th>Client</Th>}
              {visible.dealer && <Th>Dealer</Th>}
              <Th>Security</Th>
              <Th>Side</Th>
              <Th align="right">Notional</Th>
              <Th align="right">Spread</Th>
              <Th align="right">Vs Mkt</Th>
              <Th>Rating</Th>
              <Th>Sector</Th>
              <Th>Venue</Th>
              {visible.trader && <Th>Trader</Th>}
              <Th>Status</Th>
              <Th align="right">P&amp;L</Th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan={colCount} className="p-6 text-center text-gray-500">
                  loading…
                </td>
              </tr>
            )}
            {!loading && rows.length === 0 && (
              <tr>
                <td colSpan={colCount} className="p-6 text-center text-gray-500">
                  No RFQs.
                </td>
              </tr>
            )}
            {!loading &&
              rows.map((r) => {
                const active = selectedId === r.id;
                const statusColor = statusTextColor(r.status);
                return (
                  <tr
                    key={r.id}
                    onClick={() => onSelect(r)}
                    className={[
                      "border-b border-terminal-border/60 cursor-pointer",
                      active
                        ? "bg-accent-primary/10"
                        : "hover:bg-terminal-elevated/10",
                    ].join(" ")}
                  >
                    <Td className="font-mono text-accent-cyan">{r.rfq_id}</Td>
                    {visible.date && (
                      <Td className="font-mono text-gray-400">
                        {fmtDate(r.trade_date)}
                      </Td>
                    )}
                    {visible.client && (
                      <Td className="text-gray-100">{r.client_name}</Td>
                    )}
                    {visible.dealer && (
                      <Td className="text-gray-300">{r.dealer_name || "—"}</Td>
                    )}
                    <Td className="text-gray-100 max-w-[180px] truncate">
                      {r.security_name}
                    </Td>
                    <Td>
                      <Badge variant={r.side === "buy" ? "buy" : "sell"}>
                        {r.side}
                      </Badge>
                    </Td>
                    <Td align="right" className="font-mono text-gray-100">
                      {fmtNotional(r.notional)}
                    </Td>
                    <Td align="right" className="font-mono text-gray-100">
                      {fmtSpread(r.quoted_spread_bps)}
                    </Td>
                    <Td
                      align="right"
                      className={`font-mono ${vsMarketColor(r.vs_market_bps)}`}
                    >
                      {fmtSignedBps(r.vs_market_bps)}
                    </Td>
                    <Td className="font-mono text-gray-300">
                      {r.rating_bucket}
                    </Td>
                    <Td className="text-gray-300">{r.sector}</Td>
                    <Td className="text-gray-400">{r.venue}</Td>
                    {visible.trader && (
                      <Td className="text-gray-300">{r.trader_name}</Td>
                    )}
                    <Td>
                      <Badge variant={statusVariant(r.status)}>
                        {r.status}
                      </Badge>
                    </Td>
                    <Td align="right" className={`font-mono ${statusColor}`}>
                      {fmtPnl(r.pnl_dollars)}
                    </Td>
                  </tr>
                );
              })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Th({
  children,
  align = "left",
}: {
  children: React.ReactNode;
  align?: "left" | "right";
}) {
  return (
    <th className={`px-3 py-2.5 font-semibold text-${align} whitespace-nowrap`}>
      {children}
    </th>
  );
}

function Td({
  children,
  align = "left",
  className = "",
}: {
  children: React.ReactNode;
  align?: "left" | "right";
  className?: string;
}) {
  return (
    <td
      className={`px-3 py-2 text-${align} whitespace-nowrap ${className}`.trim()}
    >
      {children}
    </td>
  );
}
