import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Shell } from "@/components/td/shell";
import {
  PageHeader,
  Card,
  Kpi,
  StatusBadge,
  Callout,
  Loading,
  DataError,
} from "@/components/td/primitives";
import { apiGet, fmtBig, fmtUSD } from "@/lib/api";

export const Route = createFileRoute("/reconciliation")({ component: ReconciliationPage });

const STATUS_COLOR: Record<string, string> = {
  MATCHED: "#10b981",
  TOKEN_SETTLED_CORE_PENDING: "#f59e0b",
  CORE_POSTED_TOKEN_FAILED: "#ef4444",
  AMOUNT_MISMATCH: "#f43f5e",
  DUPLICATE_PAYMENT: "#64748b",
};

function ReconciliationPage() {
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["reconciliation"], queryFn: () => apiGet("/reconciliation") });
  const d = q.data;
  const maxN = d ? Math.max(...d.distribution.map((x: any) => x.count)) : 1;
  const gotoTx = (id: string) => nav({ to: "/transaction360", search: { id } });

  return (
    <Shell active="recon">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Reconciliation"
          title="Every tokenized transfer matched 1:1 to core"
          sub="Every tokenized transfer matched 1:1 against the core ledger."
        />

        {q.isLoading && <Loading what="reconciliation" />}
        {q.isError && <DataError what="reconciliation" />}

        {d && (
          <>
            <div className="grid gap-3 sm:grid-cols-3">
              <Kpi label="Reconciliation rate" value={`${(d.reconciliation_rate * 100).toFixed(2)}%`} variant="green"
                   foot={`${d.matched.toLocaleString()} of ${d.total.toLocaleString()} matched`} />
              <Kpi label="Open exceptions" value={(d.total - d.matched).toLocaleString()} variant="accent" foot="to investigate & resolve" />
              <Kpi label="Exception value at risk" value={fmtBig(d.exception_value_total)} foot="|token − core| across breaks" />
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <Card title="Reconciliation status distribution"
                    desc="Every tokenized transfer matched against the core ledger"
                    tag={{ kind: "lakehouse", label: "reconciliation_status" }}>
                <div className="flex flex-col gap-3.5">
                  {d.distribution.map((s: any) => (
                    <div key={s.status}>
                      <div className="mb-1.5 flex items-center justify-between text-[12.5px]">
                        <StatusBadge v={s.status} />
                        <span className="font-semibold tabular-nums">{s.count.toLocaleString()}</span>
                      </div>
                      <div className="h-2 w-full overflow-hidden rounded-full bg-muted/60">
                        <span className="block h-full rounded-full"
                              style={{ width: `${(s.count / maxN) * 100}%`, background: STATUS_COLOR[s.status] || "#64748b" }} />
                      </div>
                    </div>
                  ))}
                </div>
              </Card>

              <Card title="What reconciliation catches" desc="The hard part tokenization did not solve">
                <Callout tone="navy" className="mb-3">
                  Tokenized settlement is instant — but it still has to agree with the bank&apos;s core ledger. These are the
                  break types the control tower detects and routes to operations.
                </Callout>
                <ul className="ml-4 space-y-1.5 text-[13px] leading-relaxed text-foreground list-disc">
                  <li><b>TOKEN_SETTLED_CORE_PENDING</b> — on-chain done, core not yet posted</li>
                  <li><b>CORE_POSTED_TOKEN_FAILED</b> — core moved, token leg failed</li>
                  <li><b>AMOUNT_MISMATCH</b> — token and core amounts disagree</li>
                  <li><b>DUPLICATE_PAYMENT</b> — same value paid twice</li>
                </ul>
              </Card>
            </div>

            <Card title="Exceptions to work" desc={`${d.exceptions.length} non-matched transactions`}
                  tag={{ kind: "lakehouse", label: "gold" }}>
              <div className="overflow-x-auto">
                <table className="w-full text-[13px]">
                  <thead>
                    <tr className="border-b border-border/70 text-left text-[11px] uppercase tracking-wide text-muted-foreground">
                      <th className="py-2 pr-3 font-medium">Transaction</th>
                      <th className="py-2 pr-3 text-right font-medium">Amount</th>
                      <th className="py-2 pr-3 font-medium">Blockchain</th>
                      <th className="py-2 pr-3 font-medium">Core</th>
                      <th className="py-2 pr-3 font-medium">Status</th>
                      <th className="py-2 text-right font-medium">Exception value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.exceptions.slice(0, 100).map((e: any) => (
                      <tr key={e.transaction_id} onClick={() => gotoTx(e.transaction_id)}
                          className="cursor-pointer border-b border-border/40 transition-colors hover:bg-muted/50">
                        <td className="py-2 pr-3 font-mono text-[12px]">{e.transaction_id}</td>
                        <td className="py-2 pr-3 text-right tabular-nums">{fmtUSD(e.amount)}</td>
                        <td className="py-2 pr-3">{e.blockchain_status || "—"}</td>
                        <td className="py-2 pr-3">{e.core_status || "—"}</td>
                        <td className="py-2 pr-3"><StatusBadge v={e.reconciliation_status} /></td>
                        <td className="py-2 text-right font-semibold tabular-nums text-red-600 dark:text-red-400">{fmtUSD(e.exception_value)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </>
        )}
      </div>
    </Shell>
  );
}
