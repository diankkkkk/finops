import { useEffect, useState } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  Search,
  Building2,
  Wallet,
  ShieldAlert,
  Droplets,
  GitCompareArrows,
  ArrowRight,
  CheckCircle2,
  Lock,
} from "lucide-react";
import { Shell } from "@/components/td/shell";
import { Card, StatusBadge, Callout, Loading } from "@/components/td/primitives";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiGet, fmtUSD, fmtBig, shortHash } from "@/lib/api";
import { usePersona } from "@/components/apx/persona-provider";
import { canResolveIdentity, PERSONAS } from "@/lib/personas";

// Small inline "restricted" marker for identity fields the current persona can't resolve.
function Masked() {
  return (
    <span className="inline-flex items-center gap-1 text-muted-foreground">
      <Lock className="h-3 w-3" /> restricted
    </span>
  );
}

type TxSearch = { id: string };

export const Route = createFileRoute("/transaction360")({
  validateSearch: (s: Record<string, unknown>): TxSearch => ({
    id: typeof s.id === "string" && s.id ? s.id : "0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f",
  }),
  component: Transaction360Page,
});

function KV({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(0,auto)_1fr] gap-x-4 gap-y-2 text-[13px]">
      {rows.map(([k, v], i) => (
        <div key={i} className="contents">
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="text-right font-medium text-foreground">{v ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

function Transaction360Page() {
  const nav = useNavigate();
  const { id } = Route.useSearch();
  const { persona } = usePersona();
  const resolve = canResolveIdentity(persona);
  const [term, setTerm] = useState(id);

  useEffect(() => setTerm(id), [id]);

  const q = useQuery({
    queryKey: ["tx360", id],
    queryFn: () => apiGet(`/transaction360/${encodeURIComponent(id)}`),
    retry: false,
  });

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    nav({ to: "/transaction360", search: { id: term.trim() } });
  };

  const notFound = q.isError && String(q.error).includes("404");
  const d = q.data;

  return (
    <Shell active="tx360">
      <div className="space-y-6">
        <div className="max-w-3xl space-y-1.5">
          <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-brass">Transaction 360</p>
          <h1 className="font-display text-3xl font-semibold tracking-tight sm:text-[2.1rem] leading-tight">
            The lakehouse tells us who, why, risk and impact
          </h1>
          <p className="text-sm text-muted-foreground leading-relaxed">
            Blockchain tells us what happened. The governed lakehouse tells us who, why, risk and impact.
          </p>
        </div>

        <form onSubmit={submit} className="flex flex-wrap items-center gap-2.5">
          <Input className="w-[360px] max-w-full" value={term} onChange={(e) => setTerm(e.target.value)}
                 placeholder="Enter a transaction_id (e.g. 0xc88f6344…6579507f)" />
          <Button type="submit"><Search className="h-4 w-4" /> Look up</Button>
          <Button type="button" variant="outline" size="sm"
                  onClick={() => nav({ to: "/transaction360", search: { id: "0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f" } })}>
            Acme $50M
          </Button>
        </form>

        {notFound && <Callout tone="red">Transaction &quot;{id}&quot; not found.</Callout>}
        {q.isError && !notFound && <Callout tone="red">Query failed.</Callout>}
        {q.isLoading && <Loading what={`transaction ${id}`} />}

        {d && (
          <>
            <Card>
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-[0.05em] text-muted-foreground">
                    Tokenized transfer
                  </div>
                  <div className="my-1 font-mono text-[22px] font-bold" title={d.transaction.transaction_id}>{shortHash(d.transaction.transaction_id)}</div>
                  <div className="text-sm text-foreground">
                    <b>{fmtUSD(d.transaction.amount)}</b> {d.transaction.currency} · {resolve ? d.transaction.customer_name : <span className="inline-flex items-center gap-1 text-muted-foreground"><Lock className="h-3 w-3" /> identity restricted</span>}
                  </div>
                </div>
                <div className="flex items-center gap-3 text-[15px] font-bold text-foreground">
                  <span>New York</span>
                  <ArrowRight className="h-5 w-5 text-brass" />
                  <span>Singapore</span>
                  <span className="ml-2 inline-flex items-center gap-1.5 rounded border border-emerald-500/40 bg-emerald-500/[0.12] px-3 py-1 text-[13px] text-emerald-700 dark:text-emerald-300">
                    <CheckCircle2 className="h-3.5 w-3.5" /> {d.transaction.settlement_status}
                  </span>
                </div>
              </div>
            </Card>

            <Callout tone={resolve ? "green" : "navy"} className="flex items-center gap-2 text-[12.5px]">
              <Lock className="h-3.5 w-3.5 shrink-0" />
              {resolve ? (
                <span>Viewing as <b>{PERSONAS[persona].role}</b> — identity resolved. Access is governed and audited by Unity Catalog.</span>
              ) : (
                <span>Viewing as <b>{PERSONAS[persona].role}</b> — customer identity is <b>restricted</b> (pseudonymous on-chain). Resolution is governed by Unity Catalog; resolve with the AML role.</span>
              )}
            </Callout>

            <div className="grid gap-4 lg:grid-cols-3">
              <Card title="Customer" tag={{ kind: "lakehouse", label: "customer_risk_360" }}>
                <div className="mb-3 inline-flex h-9 w-9 items-center justify-center rounded-lg bg-secondary/70 text-foreground">
                  <Building2 className="h-4.5 w-4.5" />
                </div>
                {resolve ? (
                  <KV rows={[
                    ["Legal entity", d.customer.customer_name],
                    ["Risk rating", <StatusBadge v={d.customer.risk_rating} />],
                    ["KYC", <StatusBadge v={d.customer.kyc_status} />],
                    ["Sanctions", `${d.transaction.sanctions_score}/100`],
                    ["30-day txns", d.customer.txn_count_30d?.toLocaleString?.() ?? "—"],
                  ]} />
                ) : (
                  <div className="rounded-lg border border-border/70 bg-muted/30 p-3.5 text-[13px]">
                    <div className="mb-1.5 flex items-center gap-1.5 font-medium text-foreground">
                      <Lock className="h-3.5 w-3.5" /> Identity restricted
                    </div>
                    <p className="leading-relaxed text-muted-foreground">
                      Legal entity, KYC and risk are pseudonymous in this view — on-chain shows only{" "}
                      <span className="font-mono text-[12px] text-foreground">{d.transaction.wallet}</span>. Resolution is governed by Unity Catalog; resolve with the AML role.
                    </p>
                  </div>
                )}
              </Card>

              <Card title="Wallet & account" tag={{ kind: "lakehouse", label: "transaction_360" }}>
                <div className="mb-3 inline-flex h-9 w-9 items-center justify-center rounded-lg bg-secondary/70 text-foreground">
                  <Wallet className="h-4.5 w-4.5" />
                </div>
                <KV rows={[
                  ["Wallet", <span className="font-mono text-[12px]">{d.transaction.wallet}</span>],
                  ["Rail", <StatusBadge v={d.transaction.rail} />],
                  ["Account", resolve ? (d.transaction.account || "Acme SG DDA (USD)") : <Masked />],
                  ["Counterparty", resolve ? (d.transaction.counterparty || "Acme NY DDA (intragroup)") : <Masked />],
                ]} />
              </Card>

              <Card title="AML screening" tag={{ kind: "lakehouse", label: "aml rules" }}>
                <div className="mb-3 inline-flex h-9 w-9 items-center justify-center rounded-lg bg-secondary/70 text-foreground">
                  <ShieldAlert className="h-4.5 w-4.5" />
                </div>
                <KV rows={[
                  ["Composite score", `${d.transaction.aml_risk_score}/100`],
                  ["Band", <StatusBadge v={d.transaction.aml_band} />],
                  ["Rule fired", d.transaction.aml_risk_score >= 20 ? "LARGE_TRANSACTION" : "—"],
                  ["Disposition", "Benign treasury movement"],
                ]} />
              </Card>
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <Card title="Liquidity impact" desc="Tokenized movement by location & currency"
                    tag={{ kind: "lakehouse", label: "liquidity_positions" }}>
                <div className="mb-3 inline-flex h-9 w-9 items-center justify-center rounded-lg bg-secondary/70 text-foreground">
                  <Droplets className="h-4.5 w-4.5" />
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-[13px]">
                    <thead>
                      <tr className="border-b border-border/70 text-left text-[11px] uppercase tracking-wide text-muted-foreground">
                        <th className="py-2 pr-3 font-medium">Location</th>
                        <th className="py-2 pr-3 font-medium">Ccy</th>
                        <th className="py-2 pr-3 text-right font-medium">Net tokenized</th>
                        <th className="py-2 text-right font-medium">Current liquidity</th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.liquidity.map((l: any, i: number) => (
                        <tr key={i} className="border-b border-border/40">
                          <td className="py-2 pr-3">{l.bank_location}</td>
                          <td className="py-2 pr-3">{l.currency}</td>
                          <td className="py-2 pr-3 text-right font-semibold tabular-nums"
                              style={{ color: l.net_tokenized < 0 ? "#f43f5e" : "#10b981" }}>
                            {l.net_tokenized < 0 ? "−" : "+"}{fmtBig(Math.abs(l.net_tokenized))}
                          </td>
                          <td className="py-2 text-right tabular-nums">{fmtBig(l.current_liquidity)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>

              <Card title="Reconciliation" desc="Blockchain vs. core ledger"
                    tag={{ kind: "lakehouse", label: "reconciliation_status" }}>
                <div className="mb-3 inline-flex h-9 w-9 items-center justify-center rounded-lg bg-secondary/70 text-foreground">
                  <GitCompareArrows className="h-4.5 w-4.5" />
                </div>
                <div className="flex items-center gap-3 rounded-lg border border-border/70 bg-muted/30 p-3">
                  <Seg label="Blockchain" val={d.reconciliation.blockchain_status} />
                  <span className="text-lg font-bold text-muted-foreground">=</span>
                  <Seg label="Core ledger" val={d.reconciliation.core_status} />
                  <span className="text-lg font-bold text-muted-foreground">→</span>
                  <Seg label="Result" val={d.reconciliation.reconciliation_status} good />
                </div>
                <div className="mt-3 text-[13px]">
                  Exception value: <b>{fmtUSD(d.reconciliation.exception_value)}</b>
                </div>
              </Card>
            </div>

            <Callout tone="navy" className="text-[14px] leading-relaxed">
              <b>Blockchain tells us WHAT happened.</b> The governed lakehouse tells us <b>WHO</b> (Acme
              Manufacturing), <b>WHY</b> (intragroup treasury transfer), <b>RISK</b> (LOW, only
              LARGE_TRANSACTION fired), <b>LIQUIDITY IMPACT</b> (New York −$50M / Singapore +$50M) and{" "}
              <b>BUSINESS CONTEXT</b>.
            </Callout>
          </>
        )}
      </div>
    </Shell>
  );
}

function Seg({ label, val, good }: { label: string; val: string; good?: boolean }) {
  return (
    <div className="flex-1 text-center">
      <div className="text-[10px] uppercase tracking-wide text-muted-foreground">{label}</div>
      <div className={"mt-0.5 text-[13px] font-semibold " + (good ? "text-emerald-600 dark:text-emerald-400" : "text-foreground")}>
        {val}
      </div>
    </div>
  );
}
