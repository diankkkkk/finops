import { Fragment, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ShieldAlert,
  Sparkles,
  FileText,
  Link2,
  Radio,
  Building2,
  Layers,
  Loader2,
  ChevronRight,
  MousePointerClick,
} from "lucide-react";
import { Shell } from "@/components/td/shell";
import {
  PageHeader,
  Card,
  StatusBadge,
  Callout,
  Loading,
  DataError,
} from "@/components/td/primitives";
import { Button } from "@/components/ui/button";
import { apiGet, apiPost, fmtBig, fmtUSD } from "@/lib/api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/aml")({ component: AmlPage });

const BANDS = [
  { k: "CRITICAL", label: "Critical", tone: "border-red-500/40 bg-red-500/[0.08]" },
  { k: "HIGH", label: "High", tone: "border-orange-500/40 bg-orange-500/[0.07]" },
  { k: "MEDIUM", label: "Medium", tone: "border-amber-500/40 bg-amber-500/[0.06]" },
  { k: "LOW", label: "Low", tone: "border-emerald-500/40 bg-emerald-500/[0.06]" },
];

function ChainGraph({ chain }: { chain: any[] }) {
  return (
    <div className="flex flex-wrap gap-2">
      {chain.map((c, i) => (
        <div
          key={i}
          className={cn(
            "min-w-[150px] flex-1 rounded-lg border p-3",
            c.rail === "SWIFT"
              ? "border-sky-500/40 bg-sky-500/[0.06]"
              : "border-red-500/40 bg-red-500/[0.06]",
          )}
        >
          <div className="text-[10px] font-bold uppercase tracking-wide text-muted-foreground">{c.rail}</div>
          <div className="mt-0.5 font-display text-lg font-semibold tabular-nums">{fmtBig(c.amount)}</div>
          <div className="mt-1 text-[11.5px] text-foreground">{c.from} → {c.to}</div>
          <div className="mt-0.5 text-[10.5px] text-muted-foreground">{c.time} · {c.note}</div>
        </div>
      ))}
    </div>
  );
}

function SignalCol({ icon, head, items, tone }: { icon: React.ReactNode; head: string; items: React.ReactNode[]; tone: string }) {
  return (
    <div className={cn("rounded-lg border p-3", tone)}>
      <div className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold text-foreground">{icon} {head}</div>
      <ul className="space-y-1 text-[11.5px] leading-snug text-muted-foreground list-disc ml-4">
        {items.map((it, i) => <li key={i}>{it}</li>)}
      </ul>
    </div>
  );
}

function RulesRow({ rules }: { rules: string[] }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {rules.filter(Boolean).map((r) => (
        <span key={r} className="inline-flex items-center rounded border border-orange-500/40 bg-orange-500/[0.10] px-2 py-0.5 text-[11px] font-semibold text-orange-700 dark:text-orange-300">
          {r.trim()}
        </span>
      ))}
    </div>
  );
}

function AlertDetail({ alert, d }: { alert: any; d: any }) {
  const isNova = alert.is_nova;
  const caseInfo = isNova ? d.nova_case : null;
  const [inv, setInv] = useState<string | null>(null);
  const [invLoading, setInvLoading] = useState(false);

  const runInvestigation = () => {
    setInvLoading(true); setInv(null);
    apiPost("/aml/investigate", { alert_id: alert.alert_id, customer_name: alert.customer_name })
      .then((r) => setInv(r.summary))
      .catch(() => setInv("Investigation summary unavailable — the deterministic rule result above stands on its own."))
      .finally(() => setInvLoading(false));
  };

  return (
    <div className="space-y-4">
      <Card
        title={`${alert.risk_band === "CRITICAL" ? "Critical" : alert.risk_band[0] + alert.risk_band.slice(1).toLowerCase()} alert — ${alert.customer_name}`}
        desc={isNova ? "One customer, two rails, one unified risk picture" : "Composite AML risk from synthetic transaction-monitoring rules"}
        tag={{ kind: "ai", label: alert.cross_rail ? "cross-rail typology" : "single-rail" }}
        right={<StatusBadge v={alert.risk_band} />}
      >
        <div className="mb-4 grid gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-border/70 bg-muted/30 p-3">
            <div className="text-[11px] uppercase tracking-wider text-muted-foreground">Composite AML score</div>
            <div className={cn("mt-1 font-display text-3xl font-semibold tabular-nums", alert.risk_band === "CRITICAL" && "text-red-600 dark:text-red-400")}>{alert.aml_risk_score}</div>
          </div>
          <div className="rounded-lg border border-border/70 bg-muted/30 p-3">
            <div className="text-[11px] uppercase tracking-wider text-muted-foreground">Total moved</div>
            <div className="mt-1 font-display text-3xl font-semibold tabular-nums">{fmtBig(alert.total_amount)}</div>
          </div>
          <div className="rounded-lg border border-border/70 bg-muted/30 p-3">
            <div className="text-[11px] uppercase tracking-wider text-muted-foreground">Rail mix</div>
            <div className="mt-1 font-display text-xl font-semibold">{alert.rail_mix}</div>
          </div>
        </div>

        <div className="mb-1.5 text-[11px] font-bold uppercase tracking-[0.14em] text-muted-foreground">Triggered rules</div>
        <div className="mb-4"><RulesRow rules={alert.rules_triggered} /></div>

        {alert.narrative && (
          <>
            <div className="mb-1.5 text-[11px] font-bold uppercase tracking-[0.14em] text-muted-foreground">Why it fired</div>
            <p className="mb-4 text-[13px] leading-relaxed text-muted-foreground">{alert.narrative}</p>
          </>
        )}

        {isNova && (
          <>
            <div className="mb-1.5 text-[11px] font-bold uppercase tracking-[0.14em] text-muted-foreground">Cross-rail movement chain</div>
            <ChainGraph chain={d.nova_chain} />
            <div className="mt-4 grid gap-3 lg:grid-cols-3">
              <SignalCol icon={<Radio className="h-4 w-4" />} head="On-chain signals" tone="border-red-500/25 bg-red-500/[0.04]"
                items={["3 tokenized transfers, $19.9M, in ~26 min", "Layering wallet_main → b → c", "wallet_nova_c age 4 days (NEW_WALLET)"]} />
              <SignalCol icon={<Building2 className="h-4 w-4" />} head="Off-chain context" tone="border-sky-500/25 bg-sky-500/[0.04]"
                items={["Nova = corporate customer, base risk MEDIUM", "$3.9M SWIFT to Zephyria (high-risk jurisdiction)", "Velocity ≈ 6× the 30-day baseline"]} />
              <SignalCol icon={<Layers className="h-4 w-4" />} head="Unified risk view" tone="border-fuchsia-500/25 bg-fuchsia-500/[0.04]"
                items={["Cross-rail: tokenized + SWIFT within 11 min", <>6 rules → score 100 → <b>CRITICAL</b></>, "Neither rail alone tells this story"]} />
            </div>
          </>
        )}
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="AI investigation summary" desc="Grounded in the retrieved aggregates — decision support only"
              tag={{ kind: "ai", label: "databricks-claude-sonnet-5" }}
              right={<Button size="sm" onClick={runInvestigation} disabled={invLoading}>{invLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />} Generate</Button>}>
          {!inv && !invLoading && (
            <div className="text-[13px] text-muted-foreground">Click <b>Generate</b> to summarize this case from computed aggregates. The model never invents evidence.</div>
          )}
          {invLoading && <Loading what="the case" />}
          {inv && <div className="whitespace-pre-wrap text-[13.5px] leading-relaxed text-foreground">{inv}</div>}
        </Card>

        <Card title="Operational case — Lakebase" desc="Live investigation state, system of record" tag={{ kind: "lakebase", label: "aml_cases" }}>
          {isNova && caseInfo?.available && caseInfo.case ? (
            <>
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-[13px]">
                <dt className="text-muted-foreground">Case</dt><dd className="text-right font-mono">{caseInfo.case.case_id}</dd>
                <dt className="text-muted-foreground">Alert</dt><dd className="text-right font-mono">{caseInfo.case.alert_id}</dd>
                <dt className="text-muted-foreground">Status</dt><dd className="text-right"><StatusBadge v={caseInfo.case.status} /></dd>
                <dt className="text-muted-foreground">Priority</dt><dd className="text-right"><StatusBadge v={caseInfo.case.priority} /></dd>
                <dt className="text-muted-foreground">Assigned</dt><dd className="text-right font-medium">{caseInfo.case.assigned_to}</dd>
              </dl>
              <div className="mb-2 mt-4 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-[0.14em] text-muted-foreground">
                <FileText className="h-3.5 w-3.5" /> Case notes
              </div>
              <div className="space-y-2 border-l-2 border-border/70 pl-3">
                {caseInfo.notes.map((n: any) => (
                  <div key={n.note_id}>
                    <div className="text-[11px] font-semibold text-foreground">{n.author}</div>
                    <div className="text-[12.5px] text-muted-foreground">{n.note}</div>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <Callout tone="navy">
              No operational case opened for this alert yet. In the live workflow, triaging an alert creates a case here in Lakebase (as seeded for Nova Shipping).
            </Callout>
          )}
        </Card>
      </div>
    </div>
  );
}

function AmlPage() {
  const q = useQuery({ queryKey: ["aml"], queryFn: () => apiGet("/aml") });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const d = q.data;
  const selected = d?.queue?.find((a: any) => a.alert_id === selectedId) ?? null;

  return (
    <Shell active="aml">
      <div className="space-y-6">
        <PageHeader
          eyebrow="AML control center"
          title="On-chain signals + off-chain context, unified"
          sub="Start with the risk picture, then open any alert for the full cross-rail detail."
        />

        {q.isLoading && <Loading what="AML alerts" />}
        {q.isError && <DataError what="AML control center" />}

        {d && (
          <>
            {/* 1 · summary pills */}
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {BANDS.map((b) => (
                <div key={b.k} className={cn("rounded-xl border p-4 shadow-sm", b.tone)}>
                  <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
                    <ShieldAlert className="h-3.5 w-3.5" /> {b.label} risk customers
                  </div>
                  <div className="mt-2 font-display text-3xl font-semibold tabular-nums">{d.bands[b.k] ?? 0}</div>
                  <div className="mt-1 font-mono text-[10.5px] text-muted-foreground">gold.customer_risk_360</div>
                </div>
              ))}
            </div>

            {/* 2 · alert queue (click a row to open detail) */}
            <Card title="Alert queue" desc={`${d.queue.length} alerts · rolling 30-day window · select one to investigate`}
                  tag={{ kind: "lakehouse", label: "gold.aml_alerts" }}>
              <div className="overflow-x-auto">
                <table className="w-full text-[13px]">
                  <thead>
                    <tr className="border-b border-border/70 text-left text-[11px] uppercase tracking-wide text-muted-foreground">
                      <th className="py-2 pr-3 font-medium">Alert</th>
                      <th className="py-2 pr-3 font-medium">Customer</th>
                      <th className="py-2 pr-3 text-right font-medium">Score</th>
                      <th className="py-2 pr-3 font-medium">Band</th>
                      <th className="py-2 pr-3 font-medium">Rail mix</th>
                      <th className="py-2 pr-3 text-right font-medium">Amount</th>
                      <th className="py-2 pr-3 font-medium">Cross-rail</th>
                      <th className="py-2 font-medium sr-only">Open</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.queue.map((a: any) => {
                      const isSel = a.alert_id === selectedId;
                      return (
                        <Fragment key={a.alert_id}>
                          <tr
                            onClick={() => setSelectedId(isSel ? null : a.alert_id)}
                            className={cn(
                              "cursor-pointer transition-colors hover:bg-muted/50",
                              !isSel && "border-b border-border/40",
                              a.is_nova && !isSel && "bg-red-500/[0.05]",
                              isSel && "bg-brass/[0.12] ring-1 ring-inset ring-brass/50",
                            )}
                          >
                            <td className="py-2 pr-3 font-mono text-[12px]">{a.alert_id}</td>
                            <td className="py-2 pr-3 font-medium">{a.customer_name}</td>
                            <td className="py-2 pr-3 text-right font-semibold tabular-nums">{a.aml_risk_score}</td>
                            <td className="py-2 pr-3"><StatusBadge v={a.risk_band} /></td>
                            <td className="py-2 pr-3 text-[12px]">{a.rail_mix}</td>
                            <td className="py-2 pr-3 text-right tabular-nums">{fmtUSD(a.total_amount)}</td>
                            <td className="py-2 pr-3">{a.cross_rail ? <Link2 className="h-3.5 w-3.5 text-red-500" /> : "—"}</td>
                            <td className="py-2 text-right"><ChevronRight className={cn("h-4 w-4 text-muted-foreground transition-transform", isSel && "rotate-90 text-brass")} /></td>
                          </tr>
                          {isSel && (
                            <tr className="border-b border-border/40 bg-brass/[0.03]">
                              <td colSpan={8} className="px-0 pb-4 pt-3">
                                <AlertDetail key={a.alert_id} alert={a} d={d} />
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {!selected && (
                <Callout tone="navy" className="mt-4">
                  <span className="inline-flex items-center gap-2">
                    <MousePointerClick className="h-4 w-4" />
                    Select an alert from the queue above to open its full risk picture — rules, cross-rail chain, AI investigation and the Lakebase case.
                  </span>
                </Callout>
              )}
            </Card>
          </>
        )}
      </div>
    </Shell>
  );
}
