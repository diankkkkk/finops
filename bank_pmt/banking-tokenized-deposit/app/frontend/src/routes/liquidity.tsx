import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import { Shell } from "@/components/td/shell";
import {
  PageHeader,
  Card,
  Kpi,
  Callout,
  Loading,
  DataError,
} from "@/components/td/primitives";
import { apiGet, fmtBig } from "@/lib/api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/liquidity")({ component: LiquidityPage });

function LiquidityPage() {
  const q = useQuery({ queryKey: ["liquidity"], queryFn: () => apiGet("/liquidity") });
  const d = q.data;
  const locData = d?.by_location.map((l: any) => ({ name: l.bank_location, liquidity: l.current_liquidity })) ?? [];

  return (
    <Shell active="liquidity">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Liquidity"
          title="Intraday liquidity, tokenized movement made visible"
          sub="Intraday liquidity by location and currency — tokenized movement made visible."
        />

        {q.isLoading && <Loading what="liquidity positions" />}
        {q.isError && <DataError what="liquidity" />}

        {d && (
          <>
            <div className="grid gap-3 sm:grid-cols-3">
              <Kpi label="Total current liquidity" value={fmtBig(d.totals.current_liquidity)}
                   foot={`across ${d.positions.length} location/currency positions`} />
              <Kpi label="Tokenized inflows" value={fmtBig(d.totals.tokenized_inflows)} variant="green" foot="on-chain settlement in" />
              <Kpi label="Tokenized outflows" value={fmtBig(d.totals.tokenized_outflows)} variant="accent" foot="on-chain settlement out" />
            </div>

            <Callout tone="green">
              <b>The Acme effect is visible here:</b> New York USD shows a $50M tokenized outflow and Singapore USD a
              $50M tokenized inflow — the same transfer that settled on-chain, now reflected in intraday liquidity.
            </Callout>

            <div className="grid gap-4 lg:grid-cols-2">
              <Card title="Liquidity by location" desc="Current position, all currencies"
                    tag={{ kind: "lakehouse", label: "liquidity_positions" }}>
                <div className="h-[240px]">
                  <ResponsiveContainer>
                    <BarChart data={locData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                      <XAxis dataKey="name" tick={{ fontSize: 12, fill: "currentColor", opacity: 0.6 }} axisLine={false} tickLine={false} />
                      <YAxis tickFormatter={(v) => fmtBig(v)} tick={{ fontSize: 11, fill: "currentColor", opacity: 0.6 }} axisLine={false} tickLine={false} width={64} />
                      <Tooltip formatter={(v: any) => fmtBig(v)} cursor={{ fill: "rgba(148,163,184,0.12)" }}
                               contentStyle={{ borderRadius: 8, border: "1px solid rgba(148,163,184,0.3)", background: "var(--card)", color: "var(--foreground)", fontSize: 12 }} />
                      <Bar dataKey="liquidity" radius={[6, 6, 0, 0]}>
                        {locData.map((r: any) => (
                          <Cell key={r.name} fill={r.name === "Singapore" || r.name === "New York" ? "#f43f5e" : "#64748b"} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card title="Positions by location & currency" desc={`As of ${d.as_of}`}
                    tag={{ kind: "lakehouse", label: "gold" }}>
                <div className="overflow-x-auto">
                  <table className="w-full text-[13px]">
                    <thead>
                      <tr className="border-b border-border/70 text-left text-[11px] uppercase tracking-wide text-muted-foreground">
                        <th className="py-2 pr-3 font-medium">Location</th>
                        <th className="py-2 pr-3 font-medium">Ccy</th>
                        <th className="py-2 pr-3 text-right font-medium">Tokenized net</th>
                        <th className="py-2 pr-3 text-right font-medium">Current</th>
                        <th className="py-2 text-right font-medium">Forecast</th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.positions.map((p: any, i: number) => (
                        <tr key={i} className={cn("border-b border-border/40", Math.abs(p.net_tokenized) > 0 && "bg-brass/[0.06]")}>
                          <td className="py-2 pr-3">{p.bank_location}</td>
                          <td className="py-2 pr-3">{p.currency}</td>
                          <td className="py-2 pr-3 text-right tabular-nums"
                              style={{ color: p.net_tokenized < 0 ? "#f43f5e" : p.net_tokenized > 0 ? "#10b981" : undefined, fontWeight: p.net_tokenized ? 700 : 400 }}>
                            {p.net_tokenized ? (p.net_tokenized < 0 ? "−" : "+") + fmtBig(Math.abs(p.net_tokenized)) : "—"}
                          </td>
                          <td className="py-2 pr-3 text-right tabular-nums">{fmtBig(p.current_liquidity)}</td>
                          <td className="py-2 text-right tabular-nums">{fmtBig(p.forecast_liquidity)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </div>
          </>
        )}
      </div>
    </Shell>
  );
}
