import { useMemo, useState } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Star, ArrowRight } from "lucide-react";
import { Shell } from "@/components/td/shell";
import {
  PageHeader,
  Card,
  Kpi,
  StatusBadge,
  Loading,
  DataError,
} from "@/components/td/primitives";
import { Input } from "@/components/ui/input";
import { apiGet, fmtBig, fmtUSD, shortHash } from "@/lib/api";

export const Route = createFileRoute("/payments")({ component: PaymentsPage });

function PaymentsPage() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const query = useQuery({ queryKey: ["payments"], queryFn: () => apiGet("/payments") });
  const d = query.data;

  const rows = useMemo(() => {
    if (!d) return [];
    const term = q.trim().toLowerCase();
    if (!term) return d.rows;
    return d.rows.filter(
      (r: any) =>
        r.transaction_id.toLowerCase().includes(term) ||
        (r.customer_name || "").toLowerCase().includes(term),
    );
  }, [q, d]);

  const gotoTx = (id: string) =>
    nav({ to: "/transaction360", search: { id } });

  return (
    <Shell active="payments">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Tokenized payments"
          title="On-chain transfers, backed 1:1 by core"
          sub="Every deposit token, 1:1 backed by the core ledger — settled on-chain in seconds."
        />

        {query.isLoading && <Loading what="tokenized payments" />}
        {query.isError && <DataError what="tokenized payments" />}

        {d && (
          <>
            <div className="grid gap-3 sm:grid-cols-3">
              <Kpi label="Tokenized transactions" value={d.total_count.toLocaleString()} variant="accent" foot="settled on-chain (30d)" />
              <Kpi label="Tokenized volume (30d)" value={fmtBig(d.total_volume)} foot="deposit-token movement" />
              <Kpi label="Featured transfer" value="0xc88f6344…6579507f" variant="green" foot="Acme $50M · NY → SG" />
            </div>

            <Card
              title="Tokenized rail — on-chain transfers"
              desc="Deposit tokens moving 1:1 backed by the core ledger"
              tag={{ kind: "lakehouse", label: "gold.transaction_360" }}
              right={
                <Input
                  placeholder="Search id or customer…"
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  className="w-56"
                />
              }
            >
              <div className="overflow-x-auto">
                <table className="w-full text-[13px]">
                  <thead>
                    <tr className="border-b border-border/70 text-left text-[11px] uppercase tracking-wide text-muted-foreground">
                      <th className="py-2 pr-3 font-medium">Transaction</th>
                      <th className="py-2 pr-3 font-medium">Customer</th>
                      <th className="py-2 pr-3 text-right font-medium">Amount</th>
                      <th className="py-2 pr-3 font-medium">Wallet</th>
                      <th className="py-2 pr-3 text-right font-medium">AML score</th>
                      <th className="py-2 pr-3 font-medium">Reconciliation</th>
                      <th className="py-2" />
                    </tr>
                  </thead>
                  <tbody>
                    {rows.slice(0, 150).map((r: any) => (
                      <tr
                        key={r.transaction_id}
                        onClick={() => gotoTx(r.transaction_id)}
                        className={
                          "cursor-pointer border-b border-border/40 transition-colors hover:bg-muted/50 " +
                          (r.showcase ? "bg-brass/[0.06]" : "")
                        }
                      >
                        <td className="py-2 pr-3 font-mono text-[12px]" title={r.transaction_id}>
                          {r.showcase && (
                            <Star className="mr-1 inline h-3.5 w-3.5 -translate-y-px text-brass" fill="currentColor" />
                          )}
                          {shortHash(r.transaction_id)}
                        </td>
                        <td className="py-2 pr-3">{r.customer_name}</td>
                        <td className="py-2 pr-3 text-right tabular-nums">{fmtUSD(r.amount)}</td>
                        <td className="py-2 pr-3 font-mono text-[11.5px] text-muted-foreground">{r.wallet}</td>
                        <td className="py-2 pr-3 text-right tabular-nums">{r.aml_risk_score}</td>
                        <td className="py-2 pr-3"><StatusBadge v={r.reconciliation_status} /></td>
                        <td className="py-2 text-muted-foreground"><ArrowRight className="h-3.5 w-3.5" /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {rows.length > 150 && (
                <div className="mt-3 text-[12px] text-muted-foreground">
                  Showing top 150 of {rows.length} matches.
                </div>
              )}
            </Card>
          </>
        )}
      </div>
    </Shell>
  );
}
