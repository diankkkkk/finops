import { createFileRoute } from "@tanstack/react-router";
import {
  BarChart3,
  Bot,
  Brain,
  Database,
  ExternalLink,
  FileText,
  GitBranch,
  Layers,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  Workflow,
} from "lucide-react";
import { FpaShell } from "@/components/fpa/fpa-shell";
import { GENIE_SPACE_ID, WORKSPACE_HOST } from "@/lib/genie";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/architecture")({
  component: ArchitecturePage,
});

// Host + Genie space come from the shared (env-overridable) genie module so the
// whole app points at one workspace. Catalog mirrors the backend's
// FPA_BANK_DEMO_UC_CATALOG default and is overridable via VITE_UC_CATALOG.
const HOST = WORKSPACE_HOST;
const CATALOG = import.meta.env.VITE_UC_CATALOG || "fpa_demo_v2";
const GENIE_ID = GENIE_SPACE_ID;

const tableUrl = (schema: string, name: string) =>
  `${HOST}/explore/data/${CATALOG}/${schema}/${name}`;
const schemaUrl = (schema: string) => `${HOST}/explore/data/${CATALOG}/${schema}`;
const endpointUrl = (name: string) => `${HOST}/ml/endpoints/${name}`;
const genieUrl = (id: string) => `${HOST}/genie/rooms/${id}`;
const pipelineUrlByName = (name: string) => `${HOST}/pipelines?searchTerm=${name}`;
const pipelineUrl = pipelineUrlByName("fpa-bank-channel-alerts-pipeline");
const medallionPipelineUrl = pipelineUrlByName("fpa-bank-medallion-pipeline");
// Per-model refresh pipelines (one per specialty model)
const REFRESH_PIPELINES: { name: string; team: string; predicts: string }[] = [
  { name: "fpa-bank-nco-forecast-refresh",         team: "Risk",            predicts: "NCO · Provision · Net income" },
  { name: "fpa-bank-nim-forecast-refresh",         team: "Treasury / ALCO", predicts: "Interest income · COF · NIM%" },
  { name: "fpa-bank-acquisition-forecast-refresh", team: "Marketing",       predicts: "Active accounts · Balances" },
  { name: "fpa-bank-spend-forecast-refresh",       team: "Card analytics",  predicts: "Purchase volume · Interchange · Fee" },
  { name: "fpa-bank-rewards-forecast-refresh",     team: "Loyalty",         predicts: "Rewards expense" },
];
const warehouseUrl = `${HOST}/sql/warehouses`;
const catalogUrl = `${HOST}/explore/data/${CATALOG}`;

type Item = { name: string; url?: string; sub?: string };

function PillLink({
  icon,
  label,
  url,
  tone = "slate",
}: {
  icon: React.ReactNode;
  label: string;
  url: string;
  tone?: "sky" | "orange" | "amber" | "emerald" | "violet" | "slate" | "rose";
}) {
  const palette: Record<string, string> = {
    sky: "border-sky-500/40 bg-sky-500/[0.08] text-sky-700 dark:text-sky-300 hover:bg-sky-500/[0.18]",
    orange:
      "border-orange-500/40 bg-orange-500/[0.08] text-orange-700 dark:text-orange-300 hover:bg-orange-500/[0.18]",
    amber:
      "border-amber-500/40 bg-amber-500/[0.08] text-amber-700 dark:text-amber-300 hover:bg-amber-500/[0.18]",
    emerald:
      "border-emerald-500/40 bg-emerald-500/[0.08] text-emerald-700 dark:text-emerald-300 hover:bg-emerald-500/[0.18]",
    violet:
      "border-violet-500/40 bg-violet-500/[0.08] text-violet-700 dark:text-violet-300 hover:bg-violet-500/[0.18]",
    rose: "border-rose-500/40 bg-rose-500/[0.08] text-rose-700 dark:text-rose-300 hover:bg-rose-500/[0.18]",
    slate:
      "border-slate-500/40 bg-slate-500/[0.08] text-slate-700 dark:text-slate-300 hover:bg-slate-500/[0.18]",
  };
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[11.5px] font-medium transition-colors shadow-sm",
        palette[tone],
      )}
    >
      <span className="opacity-80">{icon}</span>
      {label}
      <ExternalLink className="h-3 w-3 opacity-60" />
    </a>
  );
}

function Chip({
  item,
  color = "sky",
  dense = false,
}: {
  item: Item;
  color?: string;
  dense?: boolean;
}) {
  const palette: Record<string, string> = {
    sky: "border-sky-500/30 bg-sky-500/[0.06] text-sky-700 dark:text-sky-300 hover:bg-sky-500/[0.14]",
    cyan: "border-cyan-500/30 bg-cyan-500/[0.06] text-cyan-700 dark:text-cyan-300 hover:bg-cyan-500/[0.14]",
    violet:
      "border-violet-500/30 bg-violet-500/[0.06] text-violet-700 dark:text-violet-300 hover:bg-violet-500/[0.14]",
    emerald:
      "border-emerald-500/30 bg-emerald-500/[0.06] text-emerald-700 dark:text-emerald-300 hover:bg-emerald-500/[0.14]",
    amber:
      "border-amber-500/30 bg-amber-500/[0.06] text-amber-700 dark:text-amber-300 hover:bg-amber-500/[0.14]",
    fuchsia:
      "border-fuchsia-500/30 bg-fuchsia-500/[0.06] text-fuchsia-700 dark:text-fuchsia-300 hover:bg-fuchsia-500/[0.14]",
    orange:
      "border-orange-500/30 bg-orange-500/[0.06] text-orange-700 dark:text-orange-300 hover:bg-orange-500/[0.14]",
    rose: "border-rose-500/30 bg-rose-500/[0.06] text-rose-700 dark:text-rose-300 hover:bg-rose-500/[0.14]",
    slate:
      "border-slate-500/30 bg-slate-500/[0.06] text-slate-700 dark:text-slate-300 hover:bg-slate-500/[0.14]",
  };
  const Tag = item.url ? "a" : "span";
  return (
    <Tag
      href={item.url}
      target={item.url ? "_blank" : undefined}
      rel={item.url ? "noopener noreferrer" : undefined}
      className={cn(
        "inline-flex items-center gap-1 rounded border font-mono leading-tight transition-colors",
        dense ? "px-1.5 py-0.5 text-[10px]" : "px-2 py-0.5 text-[10.5px]",
        palette[color] ?? palette.sky,
      )}
    >
      {item.name}
      {item.url && <ExternalLink className="h-2.5 w-2.5 opacity-60" />}
    </Tag>
  );
}

function SectionHeader({
  num,
  title,
  tint,
}: {
  num: string;
  title: string;
  tint: string;
}) {
  return (
    <div className="flex items-center gap-2 mb-2">
      <span
        className={cn(
          "inline-flex h-5 min-w-[20px] items-center justify-center rounded text-[10px] font-bold px-1.5",
          tint,
        )}
      >
        {num}
      </span>
      <span className="text-[10px] font-bold uppercase tracking-[0.14em] text-muted-foreground">
        {title}
      </span>
    </div>
  );
}

function Card({
  icon,
  title,
  sub,
  children,
  borderClass,
  bgClass,
}: {
  icon: React.ReactNode;
  title: React.ReactNode;
  sub?: string;
  children: React.ReactNode;
  borderClass: string;
  bgClass?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-lg border bg-card/50 p-3 shadow-sm",
        borderClass,
        bgClass,
      )}
    >
      <div className="flex items-start gap-2 mb-2">
        <span className="inline-flex h-6 w-6 items-center justify-center rounded bg-secondary/60 text-foreground shrink-0">
          {icon}
        </span>
        <div className="min-w-0">
          <div className="text-[12.5px] font-semibold text-foreground leading-tight">
            {title}
          </div>
          {sub && (
            <div className="text-[10px] text-muted-foreground leading-tight mt-0.5">
              {sub}
            </div>
          )}
        </div>
      </div>
      <div className="ml-8">{children}</div>
    </div>
  );
}

function ColumnHeader({
  label,
  tint,
}: {
  label: string;
  tint: string;
}) {
  return (
    <div
      className={cn(
        "rounded-md px-3 py-1.5 text-[10.5px] font-bold uppercase tracking-[0.18em] text-center",
        tint,
      )}
    >
      {label}
    </div>
  );
}

function StatTile({ value, label }: { value: string; label: string }) {
  return (
    <div className="rounded-lg border border-fuchsia-500/20 bg-fuchsia-500/[0.04] dark:border-white/10 dark:bg-white/[0.04] px-3 py-2 text-center">
      <div className="text-lg font-bold text-foreground dark:text-white">{value}</div>
      <div className="text-[9.5px] uppercase tracking-[0.14em] text-muted-foreground dark:text-white/60 mt-0.5">
        {label}
      </div>
    </div>
  );
}

function ArchitecturePage() {
  return (
    <FpaShell active="architecture">
      <div className="space-y-5">
        {/* Header */}
        <header className="space-y-2 max-w-4xl">
          <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-red-600 dark:text-red-400">
            Platform &amp; architecture
          </p>
          <h1 className="font-display text-3xl font-semibold tracking-tight">
            Meridian FP&amp;A — Platform Architecture
          </h1>
          <p className="text-sm text-muted-foreground leading-relaxed">
            One Lakehouse, four layers — source systems → Lakeflow declarative pipeline → curated
            Gold + Metric Views → AI / ML serving → app + Genie. Every surface in the app traces back
            to a governed Unity Catalog asset.{" "}
            <span className="text-foreground font-medium">
              Click any asset below to open it in your workspace.
            </span>
          </p>
        </header>

        {/* Quick links bar */}
        <div className="flex flex-wrap gap-2">
          <PillLink
            icon={<Database className="h-3.5 w-3.5" />}
            label="Catalog"
            url={catalogUrl}
            tone="sky"
          />
          <PillLink
            icon={<Workflow className="h-3.5 w-3.5" />}
            label="Lakeflow Pipeline"
            url={pipelineUrl}
            tone="orange"
          />
          <PillLink
            icon={<Sparkles className="h-3.5 w-3.5" />}
            label="Genie Space"
            url={genieUrl(GENIE_ID)}
            tone="amber"
          />
          <PillLink
            icon={<Brain className="h-3.5 w-3.5" />}
            label="5 Forecast Models"
            url={schemaUrl("models")}
            tone="emerald"
          />
          <PillLink
            icon={<Bot className="h-3.5 w-3.5" />}
            label="FMAPI (Claude Sonnet 4.5)"
            url={endpointUrl("databricks-claude-sonnet-4-5")}
            tone="violet"
          />
          <PillLink
            icon={<BarChart3 className="h-3.5 w-3.5" />}
            label="SQL Warehouse"
            url={warehouseUrl}
            tone="slate"
          />
        </div>

        {/* Architecture title strip */}
        <div className="rounded-xl border border-border bg-card/40 p-4 shadow-sm">
          <div className="mb-3 flex items-center justify-between gap-3 border-b border-border pb-3">
            <div>
              <h2 className="font-display text-base font-semibold text-foreground">
                Banking FP&amp;A — Lakehouse Architecture
              </h2>
              <p className="text-[11px] text-muted-foreground mt-0.5">
                Source → Lakeflow → Bronze · Silver · Gold → Metric Views + AI/ML → App + Genie ·
                governed by Unity Catalog end-to-end
              </p>
            </div>
            <div className="hidden md:flex items-center gap-1 text-[10px] text-muted-foreground">
              <span className="inline-block h-2 w-2 rounded-full bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.6)]" />
              <span>Live</span>
            </div>
          </div>

          {/* Column headers */}
          <div className="grid gap-3 lg:grid-cols-4 mb-2">
            <ColumnHeader
              label="Source Systems"
              tint="bg-slate-500/15 text-slate-700 dark:text-slate-300 border border-slate-500/30"
            />
            <ColumnHeader
              label="Lakehouse"
              tint="bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30"
            />
            <ColumnHeader
              label="AI / ML / Agents"
              tint="bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30"
            />
            <ColumnHeader
              label="Consumption"
              tint="bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30"
            />
          </div>

          {/* Main 4-column architecture */}
          <div className="grid gap-3 lg:grid-cols-4">
            {/* COL 1 — SOURCE SYSTEMS */}
            <div className="space-y-2">
              <SectionHeader
                num="01"
                title="Upstream"
                tint="bg-slate-500/20 text-slate-700 dark:text-slate-300"
              />
              <Card
                icon={<FileText className="h-3.5 w-3.5" />}
                title="General Ledger"
                sub="SAP, Oracle, Workday Adaptive"
                borderClass="border-slate-500/25"
              >
                <div className="text-[10.5px] text-muted-foreground">
                  Daily P&amp;L lines · cost centers · accounts · departments
                </div>
              </Card>
              <Card
                icon={<FileText className="h-3.5 w-3.5" />}
                title="Card Processor"
                sub="TSYS, FIS, Fiserv"
                borderClass="border-slate-500/25"
              >
                <div className="text-[10.5px] text-muted-foreground">
                  Daily card spend · interchange · authorization · settlement
                </div>
              </Card>
              <Card
                icon={<FileText className="h-3.5 w-3.5" />}
                title="Marketing / Channels"
                sub="Adobe Analytics, Salesforce, Google Ads"
                borderClass="border-slate-500/25"
              >
                <div className="text-[10.5px] text-muted-foreground">
                  Weekly acquisition · channel spend · funnel events · CPA
                </div>
              </Card>
              <Card
                icon={<FileText className="h-3.5 w-3.5" />}
                title="Macro Feeds"
                sub="FRED, BLS, BEA"
                borderClass="border-slate-500/25"
              >
                <div className="text-[10.5px] text-muted-foreground">
                  Fed Funds · 10Y · unemployment · consumer confidence
                </div>
              </Card>

              {/* Lakeflow Connect */}
              <Card
                icon={<GitBranch className="h-3.5 w-3.5" />}
                title="Lakeflow Connect"
                sub="Auto-ingest connectors → bronze"
                borderClass="border-slate-500/30"
                bgClass="bg-slate-500/[0.04]"
              >
                <div className="text-[10.5px] text-muted-foreground leading-snug">
                  Managed ingestion, schema evolution, incremental load — replaces hand-rolled ETL
                  notebooks.
                </div>
              </Card>
            </div>

            {/* COL 2 — LAKEHOUSE (Lakeflow DLT + Bronze / Silver / Gold + Metrics) */}
            <div className="space-y-2">
              <SectionHeader
                num="02"
                title="Lakeflow + Medallion"
                tint="bg-sky-500/20 text-sky-700 dark:text-sky-300"
              />

              {/* Lakeflow Declarative Pipelines — prominent (7 pipelines) */}
              <Card
                icon={<Workflow className="h-3.5 w-3.5" />}
                title="Lakeflow Declarative Pipelines"
                sub="7 DLT pipelines — Live UC mode only"
                borderClass="border-orange-500/40"
                bgClass="bg-orange-500/[0.05]"
              >
                <div className="space-y-2">
                  {/* Medallion */}
                  <div className="rounded-md border border-orange-500/25 bg-card/60 p-2">
                    <a
                      href={medallionPipelineUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[11px] font-semibold text-foreground hover:text-orange-600 dark:hover:text-orange-300 inline-flex items-center gap-1"
                    >
                      Medallion — B/S/G
                      <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                    </a>
                    <div className="text-[10px] text-muted-foreground leading-snug mt-0.5">
                      Bronze → Silver → Gold for P&amp;L, card spend, channel funnel, macro.
                      DQ expectations + materialized aggregates. (Data Platform)
                    </div>
                  </div>

                  {/* Channel alerts */}
                  <div className="rounded-md border border-orange-500/25 bg-card/60 p-2">
                    <a
                      href={pipelineUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[11px] font-semibold text-foreground hover:text-orange-600 dark:hover:text-orange-300 inline-flex items-center gap-1"
                    >
                      Channel Alerts — rule engine
                      <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                    </a>
                    <div className="text-[10px] text-muted-foreground leading-snug mt-0.5">
                      Scans <code className="font-mono">gold.channel_funnel</code> · 3 rules → writes
                      <code className="font-mono"> channel_alerts_dlt</code>. (Marketing Ops)
                    </div>
                  </div>

                  {/* 5 per-model refresh pipelines */}
                  <div className="rounded-md border border-orange-500/35 bg-orange-500/[0.04] p-2">
                    <div className="text-[10px] font-bold uppercase tracking-[0.12em] text-orange-700 dark:text-orange-300 mb-1.5">
                      Per-model refresh pipelines (5)
                    </div>
                    <div className="space-y-1">
                      {REFRESH_PIPELINES.map((p) => (
                        <div key={p.name} className="flex items-start gap-1.5">
                          <a
                            href={pipelineUrlByName(p.name)}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-[10.5px] font-medium text-foreground hover:text-orange-600 dark:hover:text-orange-300 inline-flex items-center gap-1 shrink-0"
                          >
                            <code className="font-mono">{p.name.replace("fpa-bank-", "")}</code>
                            <ExternalLink className="h-2 w-2 opacity-60" />
                          </a>
                          <span className="text-[10px] text-muted-foreground leading-snug">
                            · {p.predicts} ({p.team})
                          </span>
                        </div>
                      ))}
                    </div>
                    <div className="mt-1.5 text-[9.5px] text-muted-foreground leading-snug italic">
                      One pipeline per specialty model so each team (Risk, Treasury, Marketing,
                      Card Analytics, Loyalty) owns its own cadence + audit lineage.
                    </div>
                  </div>
                </div>
              </Card>

              {/* Bronze */}
              <Card
                icon={<Layers className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={schemaUrl("bronze")}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-sky-600 dark:hover:text-sky-300"
                  >
                    Bronze · raw extracts
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="4 streaming tables — landed as-is"
                borderClass="border-sky-500/30"
              >
                <div className="flex flex-wrap gap-1">
                  <Chip item={{ name: "gl_pnl_extract_daily", url: tableUrl("bronze", "gl_pnl_extract_daily") }} color="sky" dense />
                  <Chip item={{ name: "processor_card_spend_daily", url: tableUrl("bronze", "processor_card_spend_daily") }} color="sky" dense />
                  <Chip item={{ name: "channel_acquisition_weekly", url: tableUrl("bronze", "channel_acquisition_weekly") }} color="sky" dense />
                  <Chip item={{ name: "macro_rate_daily", url: tableUrl("bronze", "macro_rate_daily") }} color="sky" dense />
                </div>
              </Card>

              {/* Silver */}
              <Card
                icon={<Layers className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={schemaUrl("silver")}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-cyan-600 dark:hover:text-cyan-300"
                  >
                    Silver · conformed
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="3 typed + cleansed views"
                borderClass="border-cyan-500/30"
              >
                <div className="flex flex-wrap gap-1">
                  <Chip item={{ name: "v_card_spend_conformed", url: tableUrl("silver", "v_card_spend_conformed") }} color="cyan" dense />
                  <Chip item={{ name: "v_pnl_lines_conformed", url: tableUrl("silver", "v_pnl_lines_conformed") }} color="cyan" dense />
                  <Chip item={{ name: "v_channel_funnel_conformed", url: tableUrl("silver", "v_channel_funnel_conformed") }} color="cyan" dense />
                </div>
              </Card>

              {/* Gold */}
              <Card
                icon={<Database className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={schemaUrl("gold")}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-sky-600 dark:hover:text-sky-300"
                  >
                    Gold · curated FP&amp;A
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="11 tables + 2 views — what the app reads"
                borderClass="border-sky-500/40"
                bgClass="bg-sky-500/[0.04]"
              >
                <div className="flex flex-wrap gap-1">
                  <Chip item={{ name: "pnl_actuals_vs_plan", url: tableUrl("gold", "pnl_actuals_vs_plan") }} color="sky" dense />
                  <Chip item={{ name: "assumption_register", url: tableUrl("gold", "assumption_register") }} color="sky" dense />
                  <Chip item={{ name: "forecast_output_kpis", url: tableUrl("gold", "forecast_output_kpis") }} color="sky" dense />
                  <Chip item={{ name: "performance_vs_forecast", url: tableUrl("gold", "performance_vs_forecast") }} color="sky" dense />
                  <Chip item={{ name: "key_assumption_bridge", url: tableUrl("gold", "key_assumption_bridge") }} color="sky" dense />
                  <Chip item={{ name: "channel_funnel", url: tableUrl("gold", "channel_funnel") }} color="sky" dense />
                  <Chip item={{ name: "channel_alerts", url: tableUrl("gold", "channel_alerts") }} color="sky" dense />
                  <Chip item={{ name: "bridge_contributions", url: tableUrl("gold", "bridge_contributions") }} color="sky" dense />
                  <Chip item={{ name: "dim_as_of", url: tableUrl("gold", "dim_as_of") }} color="sky" dense />
                  <Chip item={{ name: "app_interaction_log", url: tableUrl("gold", "app_interaction_log") }} color="sky" dense />
                  <Chip item={{ name: "ai_recommendation_log", url: tableUrl("gold", "ai_recommendation_log") }} color="sky" dense />
                  <Chip item={{ name: "v_pnl_summary", url: tableUrl("gold", "v_pnl_summary") }} color="sky" dense />
                  <Chip item={{ name: "v_bridge_waterfall", url: tableUrl("gold", "v_bridge_waterfall") }} color="sky" dense />
                </div>
              </Card>

              {/* Metric Views */}
              <Card
                icon={<TrendingUp className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={schemaUrl("metrics")}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-violet-600 dark:hover:text-violet-300"
                  >
                    Metric Views
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="Single source of truth for KPIs"
                borderClass="border-violet-500/30"
              >
                <div className="flex flex-wrap gap-1">
                  <Chip item={{ name: "net_income_usd", url: tableUrl("metrics", "net_income_usd") }} color="violet" dense />
                  <Chip item={{ name: "net_revenue_usd", url: tableUrl("metrics", "net_revenue_usd") }} color="violet" dense />
                  <Chip item={{ name: "opex_usd", url: tableUrl("metrics", "opex_usd") }} color="violet" dense />
                  <Chip item={{ name: "v_pnl_summary", url: tableUrl("metrics", "v_pnl_summary") }} color="violet" dense />
                </div>
              </Card>
            </div>

            {/* COL 3 — AI / ML / MODEL SERVING */}
            <div className="space-y-2">
              <SectionHeader
                num="03"
                title="AI / ML / Agents"
                tint="bg-emerald-500/20 text-emerald-700 dark:text-emerald-300"
              />

              {/* MLflow Model Registry */}
              <Card
                icon={<Brain className="h-3.5 w-3.5" />}
                title="MLflow Model Registry"
                sub="5 trained specialty models versioned in fpa_demo_v2.models"
                borderClass="border-emerald-500/30"
              >
                <div className="space-y-1">
                  <div className="text-[10.5px] text-muted-foreground">
                    Tracks <strong>nco</strong>, <strong>nim</strong>, <strong>acquisition</strong>,{" "}
                    <strong>spend</strong>, <strong>rewards</strong> · UC-governed lineage, version +
                    alias management, inference table logging.
                  </div>
                  <Chip
                    item={{ name: "fpa_demo_v2.models", url: schemaUrl("models") }}
                    color="emerald"
                    dense
                  />
                </div>
              </Card>

              {/* NCO Forecast Model */}
              <Card
                icon={<Brain className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={endpointUrl("fpa-bank-nco-forecast")}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-emerald-600 dark:hover:text-emerald-300"
                  >
                    NCO Forecast Model
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="Predicts NCO · Provision · Net Income"
                borderClass="border-emerald-500/40"
                bgClass="bg-emerald-500/[0.05]"
              >
                <div className="space-y-1">
                  <div className="text-[10.5px] text-muted-foreground leading-snug">
                    Features: unemployment, GDP, COF, roll rate, balances, active accounts. GradientBoosting
                    · MultiOutputRegressor · scale-to-zero.
                  </div>
                  <Chip item={{ name: "fpa-bank-nco-forecast", url: endpointUrl("fpa-bank-nco-forecast") }} color="emerald" dense />
                </div>
              </Card>

              {/* NIM Forecast Model */}
              <Card
                icon={<Brain className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={endpointUrl("fpa-bank-nim-forecast")}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-emerald-600 dark:hover:text-emerald-300"
                  >
                    NIM Forecast Model
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="Predicts Interest Income · COF · NIM %"
                borderClass="border-emerald-500/40"
                bgClass="bg-emerald-500/[0.05]"
              >
                <div className="space-y-1">
                  <div className="text-[10.5px] text-muted-foreground leading-snug">
                    Features: Fed Funds, asset yield, FTP pool, deposit beta, balances. ALCO / Treasury
                    domain.
                  </div>
                  <Chip item={{ name: "fpa-bank-nim-forecast", url: endpointUrl("fpa-bank-nim-forecast") }} color="emerald" dense />
                </div>
              </Card>

              {/* Acquisition Forecast Model */}
              <Card
                icon={<Brain className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={endpointUrl("fpa-bank-acquisition-forecast")}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-emerald-600 dark:hover:text-emerald-300"
                  >
                    Acquisition Forecast Model
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="Predicts Active Accounts · Balances"
                borderClass="border-emerald-500/40"
                bgClass="bg-emerald-500/[0.05]"
              >
                <div className="space-y-1">
                  <div className="text-[10.5px] text-muted-foreground leading-snug">
                    Features: marketing spend, blended CPA, conversion + attrition rate, unemployment.
                    Portfolio / Marketing domain.
                  </div>
                  <Chip item={{ name: "fpa-bank-acquisition-forecast", url: endpointUrl("fpa-bank-acquisition-forecast") }} color="emerald" dense />
                </div>
              </Card>

              {/* Spend Forecast Model */}
              <Card
                icon={<Brain className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={endpointUrl("fpa-bank-spend-forecast")}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-emerald-600 dark:hover:text-emerald-300"
                  >
                    Spend Forecast Model
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="Predicts Purchase Volume · Interchange · Other Fee"
                borderClass="border-emerald-500/40"
                bgClass="bg-emerald-500/[0.05]"
              >
                <div className="space-y-1">
                  <div className="text-[10.5px] text-muted-foreground leading-snug">
                    Features: active accounts, GDP, DPI growth, interchange bps, fee yield bps, balances.
                    Card analytics domain.
                  </div>
                  <Chip item={{ name: "fpa-bank-spend-forecast", url: endpointUrl("fpa-bank-spend-forecast") }} color="emerald" dense />
                </div>
              </Card>

              {/* Rewards Forecast Model */}
              <Card
                icon={<Brain className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={endpointUrl("fpa-bank-rewards-forecast")}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-emerald-600 dark:hover:text-emerald-300"
                  >
                    Rewards Forecast Model
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="Predicts Rewards Expense"
                borderClass="border-emerald-500/40"
                bgClass="bg-emerald-500/[0.05]"
              >
                <div className="space-y-1">
                  <div className="text-[10.5px] text-muted-foreground leading-snug">
                    Features: purchase volume, points accrual rate, partner true-up rate. Rewards /
                    Loyalty domain.
                  </div>
                  <Chip item={{ name: "fpa-bank-rewards-forecast", url: endpointUrl("fpa-bank-rewards-forecast") }} color="emerald" dense />
                </div>
              </Card>

              {/* FMAPI — Claude Sonnet 4.5 (all in-app AI insights) */}
              <Card
                icon={<Sparkles className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={endpointUrl("databricks-claude-sonnet-4-5")}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-fuchsia-600 dark:hover:text-fuchsia-300"
                  >
                    Foundation Model API
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="Claude Sonnet 4.5 · pay-per-token · all in-app AI insights"
                borderClass="border-fuchsia-500/40"
                bgClass="bg-fuchsia-500/[0.05]"
              >
                <div className="flex flex-wrap gap-1">
                  <Chip
                    item={{
                      name: "databricks-claude-sonnet-4-5",
                      url: endpointUrl("databricks-claude-sonnet-4-5"),
                    }}
                    color="fuchsia"
                    dense
                  />
                </div>
              </Card>

              {/* AI use cases inside the app */}
              <Card
                icon={<Sparkles className="h-3.5 w-3.5" />}
                title="AI surfaces in the app"
                sub="5 specialty models + FMAPI; every forecast row is model-driven"
                borderClass="border-emerald-500/25"
              >
                <ul className="space-y-1 text-[10.5px] text-muted-foreground leading-snug list-disc ml-3.5">
                  <li>Forecast outputs — 12/12 KPIs routed to one of 5 specialty endpoints</li>
                  <li>Slider recompute — parallel calls to all 5 model endpoints</li>
                  <li>Variance Why (per row) — FMAPI generates the narrative</li>
                  <li>Channel-alert recommendations — FMAPI on each alert</li>
                  <li>Genie space — natural language Q&amp;A over gold tables</li>
                </ul>
              </Card>
            </div>

            {/* COL 4 — CONSUMPTION */}
            <div className="space-y-2">
              <SectionHeader
                num="04"
                title="Consumption"
                tint="bg-amber-500/20 text-amber-700 dark:text-amber-300"
              />

              {/* Genie Space — prominent */}
              <Card
                icon={<Sparkles className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={genieUrl(GENIE_ID)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-amber-600 dark:hover:text-amber-300"
                  >
                    Genie Space — Banking FP&amp;A v2
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="NL SQL over 11 gold tables · custom terminology"
                borderClass="border-amber-500/40"
                bgClass="bg-amber-500/[0.05]"
              >
                <div className="space-y-1">
                  <div className="text-[10.5px] text-muted-foreground leading-snug">
                    Self-service "Ask FP&amp;A" for the CFO &amp; analysts. Scoped to gold + metric
                    views. Same UC permissions as the app.
                  </div>
                  <Chip
                    item={{ name: "Open Genie space", url: genieUrl(GENIE_ID) }}
                    color="amber"
                    dense
                  />
                </div>
              </Card>

              {/* Databricks App */}
              <Card
                icon={<GitBranch className="h-3.5 w-3.5" />}
                title="Meridian FP&A App"
                sub="Databricks App · FastAPI + React · 4 analytics pages + AI"
                borderClass="border-rose-500/40"
                bgClass="bg-rose-500/[0.05]"
              >
                <div className="flex flex-wrap gap-1">
                  <Chip item={{ name: "Overview" }} color="rose" dense />
                  <Chip item={{ name: "Assumption workspace" }} color="rose" dense />
                  <Chip item={{ name: "Performance" }} color="rose" dense />
                  <Chip item={{ name: "Channels" }} color="rose" dense />
                  <Chip item={{ name: "Platform & Architecture" }} color="rose" dense />
                </div>
              </Card>

              {/* SQL Warehouse */}
              <Card
                icon={<BarChart3 className="h-3.5 w-3.5" />}
                title={
                  <a
                    href={warehouseUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 hover:text-sky-600 dark:hover:text-sky-300"
                  >
                    Serverless SQL Warehouse
                    <ExternalLink className="h-2.5 w-2.5 opacity-60" />
                  </a>
                }
                sub="Powers app reads · Genie SQL · model features"
                borderClass="border-slate-500/30"
              >
                <div className="text-[10.5px] text-muted-foreground leading-snug">
                  Serverless PRO · auto-stop · one engine for the app, Genie, and the model serving
                  feature lookups.
                </div>
              </Card>

              {/* AI/BI Dashboard placeholder */}
              <Card
                icon={<BarChart3 className="h-3.5 w-3.5" />}
                title="AI/BI Dashboards"
                sub="Lakeview · same gold tables · for board pack distribution"
                borderClass="border-amber-500/30"
              >
                <div className="text-[10.5px] text-muted-foreground leading-snug">
                  Dashboard surface for the same gold layer — no separate ETL. CFO sends as PDF; the
                  app stays the live workspace.
                </div>
              </Card>
            </div>
          </div>
        </div>

        {/* Unity Catalog governance footer */}
        <div className="rounded-xl border border-fuchsia-500/30 bg-gradient-to-br from-fuchsia-500/[0.06] to-violet-500/[0.04] dark:border-slate-700 dark:from-slate-900 dark:to-slate-950 p-4 shadow-md">
          <div className="flex items-center gap-2 mb-3 pb-3 border-b border-fuchsia-500/20 dark:border-white/10">
            <ShieldCheck className="h-4 w-4 text-fuchsia-600 dark:text-fuchsia-400" />
            <span className="text-[11px] font-bold uppercase tracking-[0.16em] text-fuchsia-700 dark:text-fuchsia-300">
              Unity Catalog — Governance · Lineage · Access Control · Audit
            </span>
          </div>
          <div className="grid grid-cols-3 md:grid-cols-6 lg:grid-cols-9 gap-2">
            <StatTile value="4" label="Bronze" />
            <StatTile value="3" label="Silver" />
            <StatTile value="11" label="Gold Tables" />
            <StatTile value="4" label="Metric Views" />
            <StatTile value="5" label="Models" />
            <StatTile value="6" label="Serving Endpoints" />
            <StatTile value="7" label="DLT Pipelines" />
            <StatTile value="1" label="Genie Space" />
            <StatTile value="1" label="Databricks App" />
          </div>
          <div className="mt-3 text-[10.5px] text-foreground/80 dark:text-white/70 leading-relaxed">
            Every asset above inherits UC permissions, column-level lineage, and audit logs. The
            app reads via service principal{" "}
            <code className="font-mono text-[10px] text-fuchsia-700 dark:text-fuchsia-300">ddc90317-…6a74b</code> with
            explicit grants on{" "}
            <code className="font-mono text-[10px] text-fuchsia-700 dark:text-fuchsia-300">{CATALOG}.gold.*</code>,{" "}
            <code className="font-mono text-[10px] text-fuchsia-700 dark:text-fuchsia-300">{CATALOG}.metrics.*</code>, and{" "}
            <code className="font-mono text-[10px] text-fuchsia-700 dark:text-fuchsia-300">{CATALOG}.models.*</code>. AI
            recommendation events append to{" "}
            <code className="font-mono text-[10px] text-fuchsia-700 dark:text-fuchsia-300">gold.ai_recommendation_log</code>{" "}
            for full audit traceability.
          </div>
        </div>

        {/* How to read */}
        <div className="rounded-lg border border-border/60 bg-card/40 px-4 py-3 text-[11px] text-muted-foreground leading-relaxed">
          <span className="font-semibold text-foreground">How to read this page:</span> left-to-right
          is the flow — source systems on the far left, seven <strong>Lakeflow Declarative Pipelines</strong>{" "}
          in the middle (Medallion B/S/G, Channel Alerts rule-engine, plus one model-refresh pipeline per
          specialty model — NCO / NIM / Acquisition / Spend / Rewards — each owned by its accountable team).
          AI/ML in column 3, and Genie + the app on the right. <strong>Five specialty forecast models</strong> (NCO, NIM,
          Acquisition, Spend, Rewards) cover every KPI in the forecast outputs — each lives on its own
          serving endpoint, called in parallel on every slider move. <strong>Gold tables</strong> +
          <strong> Metric Views</strong> are the contract every downstream surface agrees on. All
          in-app AI insights (variance commentary, channel-alert actions, Committee chat) call the
          <strong>Foundation Model API</strong> (Claude Sonnet 4.5) directly — no agent layer. The
          same diagram holds for <strong>Live UC</strong> mode (real reads, live model scoring) and
          <strong> Demo</strong> mode (in-memory but identical asset shape).
        </div>
      </div>
    </FpaShell>
  );
}
