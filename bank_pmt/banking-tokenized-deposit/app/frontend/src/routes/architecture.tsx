import { createFileRoute } from "@tanstack/react-router";
import {
  ArrowRight,
  ExternalLink,
  Database,
  Layers,
  ShieldCheck,
  Brain,
  Sparkles,
  LayoutGrid,
} from "lucide-react";
import { Shell } from "@/components/td/shell";
import { PageHeader, Card, Callout } from "@/components/td/primitives";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/architecture")({ component: ArchitecturePage });

// ---- workspace asset deep-links (env-overridable via VITE_*; defaults target the demo workspace) ----
const ENV = import.meta.env as unknown as Record<string, string | undefined>;
const HOST = ENV.VITE_WORKSPACE_HOST ?? "https://fe-vm-naeem-serverless-demo.cloud.databricks.com";
const CATALOG = ENV.VITE_TD_CATALOG ?? "tokenized_deposits_demo";
const GENIE_ID = ENV.VITE_GENIE_ID ?? "01f1b19085e51864b402442d498f2d36";
const WAREHOUSE_ID = ENV.VITE_WAREHOUSE_ID ?? "19878da49c41243d";
const SERVING = ENV.VITE_SERVING_ENDPOINT ?? "databricks-claude-sonnet-5";
const LAKEBASE = ENV.VITE_LAKEBASE_INSTANCE ?? "cfo-treasury-tokens-db";
const APP_URL = ENV.VITE_APP_URL ?? "https://td-control-tower-3036928383961086.aws.databricksapps.com";

const tableUrl = (schema: string, name: string) => `${HOST}/explore/data/${CATALOG}/${schema}/${name}`;
const schemaUrl = (schema: string) => `${HOST}/explore/data/${CATALOG}/${schema}`;
const catalogUrl = `${HOST}/explore/data/${CATALOG}`;
const genieUrl = `${HOST}/genie/rooms/${GENIE_ID}`;
const endpointUrl = `${HOST}/ml/endpoints/${SERVING}`;
const warehouseUrl = `${HOST}/sql/warehouses/${WAREHOUSE_ID}`;
const lakebaseUrl = `${HOST}/compute/database-instances/${LAKEBASE}`;

type Asset = { label: string; url: string };
type Kind = "rail" | "silver" | "gold" | "uc" | "ai" | "app";
type Stage = { id: string; kind: Kind; icon: any; title: string; detail: string; assets: Asset[] };

const KIND: Record<Kind, { icon: string; chip: string }> = {
  rail: { icon: "bg-red-500", chip: "border-red-500/30 bg-red-500/[0.06] text-red-700 dark:text-red-300 hover:bg-red-500/[0.14]" },
  silver: { icon: "bg-slate-400", chip: "border-slate-400/30 bg-slate-400/[0.06] text-slate-700 dark:text-slate-300 hover:bg-slate-400/[0.16]" },
  gold: { icon: "bg-amber-500", chip: "border-amber-500/30 bg-amber-500/[0.07] text-amber-700 dark:text-amber-300 hover:bg-amber-500/[0.16]" },
  uc: { icon: "bg-sky-600", chip: "border-sky-600/30 bg-sky-600/[0.06] text-sky-700 dark:text-sky-300 hover:bg-sky-600/[0.14]" },
  ai: { icon: "bg-fuchsia-500", chip: "border-fuchsia-500/30 bg-fuchsia-500/[0.06] text-fuchsia-700 dark:text-fuchsia-300 hover:bg-fuchsia-500/[0.14]" },
  app: { icon: "bg-emerald-500", chip: "border-emerald-500/30 bg-emerald-500/[0.06] text-emerald-700 dark:text-emerald-300 hover:bg-emerald-500/[0.14]" },
};

const STAGES: Stage[] = [
  {
    id: "rails", kind: "rail", icon: Database,
    title: "Clients & payment rails",
    detail: "Traditional rails (SWIFT, FEDWIRE, ACH, core) + the tokenized-deposit rail (wallets, tokens, ledger events) land as raw Bronze events.",
    assets: [
      { label: "bronze.blockchain_transactions", url: tableUrl("bronze", "blockchain_transactions") },
      { label: "bronze.core_payments", url: tableUrl("bronze", "core_payments") },
      { label: "bronze.kyc_events", url: tableUrl("bronze", "kyc_events") },
      { label: "bronze.fx_transactions", url: tableUrl("bronze", "fx_transactions") },
    ],
  },
  {
    id: "silver", kind: "silver", icon: Layers,
    title: "Conform → Silver",
    detail: "Wallet-resolved tokenized transactions and one unified payment-event model across every rail — the cross-rail backbone.",
    assets: [
      { label: "silver.payment_events_unified", url: tableUrl("silver", "payment_events_unified") },
      { label: "silver.token_transactions_enriched", url: tableUrl("silver", "token_transactions_enriched") },
    ],
  },
  {
    id: "gold", kind: "gold", icon: Layers,
    title: "Governed Gold",
    detail: "Curated business model + semantic metric views powering the app and Genie: transaction 360, AML, liquidity, reconciliation, cross-rail, exec metrics.",
    assets: [
      { label: "gold.transaction_360", url: tableUrl("gold", "transaction_360") },
      { label: "gold.aml_alerts", url: tableUrl("gold", "aml_alerts") },
      { label: "gold.liquidity_positions", url: tableUrl("gold", "liquidity_positions") },
      { label: "gold.reconciliation_status", url: tableUrl("gold", "reconciliation_status") },
      { label: "gold.cross_rail_activity", url: tableUrl("gold", "cross_rail_activity") },
      { label: "gold.customer_risk_360", url: tableUrl("gold", "customer_risk_360") },
      { label: "gold.executive_metrics", url: tableUrl("gold", "executive_metrics") },
      { label: "metric views (gold.mv_*)", url: schemaUrl("gold") },
    ],
  },
  {
    id: "uc", kind: "uc", icon: ShieldCheck,
    title: "Unity Catalog",
    detail: "One governance domain across chain + ledger + KYC — lineage, access control, business definitions. Reference/master data lives here.",
    assets: [
      { label: "catalog: tokenized_deposits_demo", url: catalogUrl },
      { label: "reference schema", url: schemaUrl("reference") },
      { label: "reference.customers", url: tableUrl("reference", "customers") },
      { label: "reference.wallets", url: tableUrl("reference", "wallets") },
    ],
  },
  {
    id: "ai", kind: "ai", icon: Brain,
    title: "AI + Genie",
    detail: "Mosaic AI powers the AML investigator; the Genie ontology gives natural-language access across customers, wallets, AML, liquidity and reconciliation.",
    assets: [
      { label: `serving: ${SERVING}`, url: endpointUrl },
      { label: "Genie: Atlas Tokenized Banking Intelligence", url: genieUrl },
    ],
  },
  {
    id: "serve", kind: "app", icon: LayoutGrid,
    title: "Serve & operate",
    detail: "This Databricks App is the delivery surface; Lakebase (managed Postgres) holds the operational state — AML cases, notes, exceptions.",
    assets: [
      { label: "app: td-control-tower", url: APP_URL },
      { label: "Lakebase: atlas_control_tower", url: lakebaseUrl },
      { label: "SQL warehouse", url: warehouseUrl },
    ],
  },
];

function StageCard({ s }: { s: Stage }) {
  const st = KIND[s.kind];
  const Icon = s.icon;
  return (
    <div className="flex h-full min-w-[220px] flex-1 flex-col rounded-xl border border-border/70 bg-card/60 p-4 shadow-sm">
      <div className="mb-2 flex items-center gap-2.5">
        <span className={cn("inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white", st.icon)}>
          <Icon className="h-4 w-4" />
        </span>
        <h4 className="font-display text-[15px] font-semibold leading-tight text-foreground">{s.title}</h4>
      </div>
      <p className="mb-3 text-[12px] leading-relaxed text-muted-foreground">{s.detail}</p>
      <div className="mt-auto flex flex-col gap-1.5">
        {s.assets.map((a) => (
          <a
            key={a.label}
            href={a.url}
            target="_blank"
            rel="noreferrer"
            className={cn(
              "group inline-flex items-center justify-between gap-1.5 rounded-md border px-2 py-1 font-mono text-[10.5px] leading-tight transition-colors",
              st.chip,
            )}
          >
            <span className="truncate">{a.label}</span>
            <ExternalLink className="h-2.5 w-2.5 shrink-0 opacity-50 group-hover:opacity-90" />
          </a>
        ))}
      </div>
    </div>
  );
}

function ArchitecturePage() {
  return (
    <Shell active="architecture">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Architecture"
          title="The Databricks platform behind the control tower"
          sub="Rails → Silver → Gold → Unity Catalog → AI + Genie → Serve. Every chip is a live asset in this workspace — click through."
        />

        <Card
          title="Platform architecture"
          desc="Left to right: how a payment flows from the rails into governed, AI-ready intelligence and back out to the app + operational state."
        >
          {/* left-to-right pipeline (wraps to columns on narrow screens) */}
          <div className="flex flex-col gap-3 lg:flex-row lg:items-stretch lg:gap-0 lg:overflow-x-auto lg:pb-2">
            {STAGES.map((s, i) => (
              <div key={s.id} className="flex flex-col items-stretch lg:flex-row lg:items-center">
                <StageCard s={s} />
                {i < STAGES.length - 1 && (
                  <div className="flex shrink-0 items-center justify-center py-1 lg:px-1.5 lg:py-0">
                    <ArrowRight className="hidden h-5 w-5 text-brass lg:block" />
                    <ArrowRight className="h-4 w-4 rotate-90 text-brass lg:hidden" />
                  </div>
                )}
              </div>
            ))}
          </div>

          <div className="mt-4 rounded-lg border border-sky-600/30 bg-sky-600/[0.05] px-4 py-2.5 text-[12px] text-muted-foreground">
            <span className="font-semibold text-foreground">Unity Catalog governs every stage</span> — lineage and access control span the whole flow, and <span className="font-semibold text-foreground">Lakebase</span> runs alongside as the low-latency operational store the analytics feed.
          </div>
        </Card>

        <Callout tone="brass" className="text-[14px] font-medium">
          Tokenization moved the money. It didn&apos;t move the hard part — governance, AML, liquidity and
          reconciliation all live on this one governed platform.
        </Callout>
      </div>
    </Shell>
  );
}
