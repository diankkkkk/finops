import { createFileRoute, useNavigate } from "@tanstack/react-router";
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
import {
  Coins,
  Layers,
  Wallet,
  ShieldAlert,
  AlertOctagon,
  GitCompareArrows,
  ArrowRight,
  MessageCircleQuestion,
} from "lucide-react";
import { Shell } from "@/components/td/shell";
import { Card, Kpi, Callout, Loading, DataError } from "@/components/td/primitives";
import { Button } from "@/components/ui/button";
import { apiGet, fmtBig } from "@/lib/api";
import { cn } from "@/lib/utils";
import { usePersona } from "@/components/apx/persona-provider";
import { PERSONAS, type PersonaId } from "@/lib/personas";

export const Route = createFileRoute("/")({ component: OverviewPage });

const RAIL_COLOR: Record<string, string> = {
  TOKENIZED: "#f43f5e",
  FEDWIRE: "#0ea5e9",
  SWIFT: "#64748b",
  ACH: "#a1a1aa",
};

function OverviewPage() {
  const nav = useNavigate();
  const { persona } = usePersona();
  const p = PERSONAS[persona];
  const q = useQuery({ queryKey: ["overview"], queryFn: () => apiGet("/overview") });

  return (
    <Shell active="overview">
      <div className="space-y-6">
        <div className="max-w-3xl space-y-1.5">
          <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-brass">
            {p.role} · {p.office}
          </p>
          <h1 className="font-display text-3xl font-semibold tracking-tight sm:text-[2.1rem] leading-tight">
            {p.overview.headline}
          </h1>
          <p className="text-sm text-muted-foreground leading-relaxed">{p.blurb}</p>
        </div>

        {q.isLoading && <Loading what="the overview" />}
        {q.isError && <DataError what="the overview" />}

        {q.data && <Overview d={q.data} nav={nav} persona={persona} />}
      </div>
    </Shell>
  );
}

function Overview({
  d,
  nav,
  persona,
}: {
  d: any;
  nav: ReturnType<typeof useNavigate>;
  persona: PersonaId;
}) {
  const m = d.metrics;
  const p = PERSONAS[persona];
  const railData = d.rails.map((r: any) => ({ name: r.rail, volume: r.volume }));

  const kpiDefs: Record<string, React.ReactNode> = {
    tokenized_volume: (
      <Kpi label="Tokenized volume (30d)" value={fmtBig(m.tokenized_volume)}
           icon={<Coins className="h-4 w-4" />} variant="accent"
           foot={`${(m.tokenized_share * 100).toFixed(1)}% of all money movement`} />
    ),
    traditional_volume: (
      <Kpi label="Traditional volume (30d)" value={fmtBig(m.traditional_volume)}
           icon={<Layers className="h-4 w-4" />} foot="SWIFT · FEDWIRE · ACH" />
    ),
    tokenized_txn_count: (
      <Kpi label="Tokenized transactions" value={m.tokenized_txn_count.toLocaleString()}
           icon={<ArrowRight className="h-4 w-4" />} foot="settled on-chain" />
    ),
    active_wallets: (
      <Kpi label="Active wallets" value={m.active_wallets.toLocaleString()}
           icon={<Wallet className="h-4 w-4" />} foot="1:1 backed by core deposits" />
    ),
    aml_alerts: (
      <Kpi label="AML alerts" value={m.aml_alerts}
           icon={<ShieldAlert className="h-4 w-4" />} foot="rolling 30-day monitoring" />
    ),
    critical_aml_alerts: (
      <Kpi label="Critical AML alerts" value={m.critical_aml_alerts}
           icon={<AlertOctagon className="h-4 w-4" />} variant="critical"
           foot="score ≥ 80 — human review" onClick={() => nav({ to: "/aml" })} />
    ),
    reconciliation_rate: (
      <Kpi label="Reconciliation rate" value={`${(m.reconciliation_rate * 100).toFixed(2)}%`}
           icon={<GitCompareArrows className="h-4 w-4" />} variant="green"
           foot={`${m.recon_exceptions} exceptions to work`} onClick={() => nav({ to: "/reconciliation" })} />
    ),
    cross_rail_alerts: (
      <Kpi label="Cross-rail alerts" value={m.cross_rail_alerts}
           icon={<GitCompareArrows className="h-4 w-4" />} foot="tokenized → traditional in 60 min" />
    ),
  };

  const orderedKeys = p.overview.kpiOrder.filter((k) => k in kpiDefs);

  return (
    <>
      <Callout tone="navy" className={cn("flex flex-wrap items-center justify-between gap-3", p.soft)}>
        <span className="min-w-0 flex-1 text-[13.5px]">
          <b>{p.role}</b> · {p.office} — {p.blurb}
        </span>
        <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">
          {p.overview.signatureQuestion && (
            <Button size="sm" variant="outline"
                    className="h-auto max-w-full items-start whitespace-normal py-1.5 text-left leading-snug"
                    onClick={() => nav({ to: "/genie", search: { q: p.overview.signatureQuestion ?? "" } })}>
              <MessageCircleQuestion className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>Ask: {p.overview.signatureQuestion}</span>
            </Button>
          )}
          {p.overview.cta && (
            <Button size="sm" className="max-w-full"
                    onClick={() => nav({ to: p.overview.cta!.to, search: p.overview.cta!.search })}>
              <span className="truncate">{p.overview.cta.label}</span> <ArrowRight className="h-3.5 w-3.5 shrink-0" />
            </Button>
          )}
        </div>
      </Callout>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {orderedKeys.map((k, i) => (
          <div key={k} className={cn(i >= 4 && "opacity-60")}>
            {kpiDefs[k]}
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Money movement by rail"
              desc="Total value moved over the 30-day window, by settlement rail"
              tag={{ kind: "lakehouse", label: "gold.transaction_360" }}>
          <div className="h-[260px]">
            <ResponsiveContainer>
              <BarChart data={railData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                <XAxis dataKey="name" tick={{ fontSize: 12, fill: "currentColor", opacity: 0.6 }} axisLine={false} tickLine={false} />
                <YAxis tickFormatter={(v) => fmtBig(v)} tick={{ fontSize: 11, fill: "currentColor", opacity: 0.6 }} axisLine={false} tickLine={false} width={64} />
                <Tooltip formatter={(v: any) => fmtBig(v)} cursor={{ fill: "rgba(148,163,184,0.12)" }}
                         contentStyle={{ borderRadius: 8, border: "1px solid rgba(148,163,184,0.3)", background: "var(--card)", color: "var(--foreground)", fontSize: 12 }} />
                <Bar dataKey="volume" radius={[6, 6, 0, 0]}>
                  {railData.map((r: any) => (
                    <Cell key={r.name} fill={RAIL_COLOR[r.name] || "#64748b"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="Two moves, both explained" desc="One transfer, one alert — the platform accounts for each">
          <div className="flex flex-col gap-3">
            <Callout tone="green">
              <b>Acme Manufacturing</b> moved <b>$50M New York → Singapore</b> on the tokenized rail,
              settled in seconds, matched 1:1 to core, zero exceptions.
              <div className="mt-2">
                <Button size="sm" onClick={() => nav({ to: "/transaction360", search: { id: "0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f" } })}>
                  Open 0xc88f6344…6579507f <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </Callout>
            <Callout tone="red">
              <b>Nova Shipping Ltd</b> layered funds across wallets, then split to a high-risk
              jurisdiction across the tokenized <i>and</i> SWIFT rails — one <b>CRITICAL</b> alert.
              <div className="mt-2">
                <Button size="sm" variant="outline" onClick={() => nav({ to: "/aml" })}>
                  Open AML control center <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </Callout>
          </div>
        </Card>
      </div>

      <Callout tone="navy" className="text-[14px]">
        <b>Tokenization moved the money. It didn&apos;t move the hard part.</b> Reconciliation, AML,
        liquidity and business context still have to be solved — that is what the control tower does.
      </Callout>
    </>
  );
}
