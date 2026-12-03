import {
  BarChart3, Bot, Brain, Database, ExternalLink, FileText, GitBranch,
  Layers, ShieldCheck, Sparkles, TrendingUp, Workflow,
} from "lucide-react"
import { cn } from "../../lib/utils"
import { WORKSPACE_URL } from "../../lib/links"

// Deep-link targets — baked defaults, overridable at build time via VITE_* env vars.
const env = import.meta.env
const HOST = WORKSPACE_URL
const CATALOG = env.VITE_TREASURY_CATALOG ?? "bank_pmt"
const SCHEMA = env.VITE_TREASURY_SCHEMA ?? "cfo_banking_treasury"
const GENIE_ID = env.VITE_GENIE_SPACE_ID ?? "01f190f52f7c1942a4902e2730275336"
const WAREHOUSE_ID = env.VITE_WAREHOUSE_ID ?? "d5080ca821238922"
const JOB_ID = env.VITE_FE_BUILD_JOB_ID ?? "568626637995646"

const tbl = (name: string) => `${HOST}/explore/data/${CATALOG}/${SCHEMA}/${name}`
const schemaUrl = `${HOST}/explore/data/${CATALOG}/${SCHEMA}`
const catalogUrl = `${HOST}/explore/data/${CATALOG}`
const genieUrl = `${HOST}/genie/rooms/${GENIE_ID}`
const warehouseUrl = `${HOST}/sql/warehouses/${WAREHOUSE_ID}`
const jobUrl = `${HOST}/jobs/${JOB_ID}`
const endpointUrl = (n: string) => `${HOST}/ml/endpoints/${n}`

type Item = { name: string; url?: string }

function PillLink({ icon, label, url, tone = "slate" }: { icon: React.ReactNode; label: string; url: string; tone?: string }) {
  const palette: Record<string, string> = {
    sky: "border-sky-500/40 bg-sky-500/[0.08] text-sky-700 hover:bg-sky-500/[0.18]",
    orange: "border-orange-500/40 bg-orange-500/[0.08] text-orange-700 hover:bg-orange-500/[0.18]",
    amber: "border-amber-500/40 bg-amber-500/[0.08] text-amber-700 hover:bg-amber-500/[0.18]",
    emerald: "border-emerald-500/40 bg-emerald-500/[0.08] text-emerald-700 hover:bg-emerald-500/[0.18]",
    violet: "border-violet-500/40 bg-violet-500/[0.08] text-violet-700 hover:bg-violet-500/[0.18]",
    slate: "border-slate-500/40 bg-slate-500/[0.08] text-slate-700 hover:bg-slate-500/[0.18]",
  }
  return (
    <a href={url} target="_blank" rel="noopener noreferrer"
      className={cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[11.5px] font-medium transition-colors shadow-sm", palette[tone])}>
      <span className="opacity-80">{icon}</span>{label}<ExternalLink className="h-3 w-3 opacity-60" />
    </a>
  )
}

function Chip({ item, color = "sky" }: { item: Item; color?: string }) {
  const palette: Record<string, string> = {
    sky: "border-sky-500/30 bg-sky-500/[0.06] text-sky-700 hover:bg-sky-500/[0.14]",
    cyan: "border-cyan-500/30 bg-cyan-500/[0.06] text-cyan-700 hover:bg-cyan-500/[0.14]",
    violet: "border-violet-500/30 bg-violet-500/[0.06] text-violet-700 hover:bg-violet-500/[0.14]",
    emerald: "border-emerald-500/30 bg-emerald-500/[0.06] text-emerald-700 hover:bg-emerald-500/[0.14]",
    amber: "border-amber-500/30 bg-amber-500/[0.06] text-amber-700 hover:bg-amber-500/[0.14]",
    fuchsia: "border-fuchsia-500/30 bg-fuchsia-500/[0.06] text-fuchsia-700 hover:bg-fuchsia-500/[0.14]",
    rose: "border-rose-500/30 bg-rose-500/[0.06] text-rose-700 hover:bg-rose-500/[0.14]",
  }
  const Tag = item.url ? "a" : "span"
  return (
    <Tag href={item.url} target={item.url ? "_blank" : undefined} rel={item.url ? "noopener noreferrer" : undefined}
      className={cn("inline-flex items-center gap-1 rounded border font-mono leading-tight transition-colors px-1.5 py-0.5 text-[10px]", palette[color] ?? palette.sky)}>
      {item.name}{item.url && <ExternalLink className="h-2.5 w-2.5 opacity-60" />}
    </Tag>
  )
}

function SectionHeader({ num, title, tint }: { num: string; title: string; tint: string }) {
  return (
    <div className="flex items-center gap-2 mb-2">
      <span className={cn("inline-flex h-5 min-w-[20px] items-center justify-center rounded text-[10px] font-bold px-1.5", tint)}>{num}</span>
      <span className="text-[10px] font-bold uppercase tracking-[0.14em] text-muted-foreground">{title}</span>
    </div>
  )
}

function Card({ icon, title, sub, children, borderClass, bgClass }: {
  icon: React.ReactNode; title: React.ReactNode; sub?: string; children: React.ReactNode; borderClass: string; bgClass?: string
}) {
  return (
    <div className={cn("rounded-lg border bg-card p-3 shadow-sm", borderClass, bgClass)}>
      <div className="flex items-start gap-2 mb-2">
        <span className="inline-flex h-6 w-6 items-center justify-center rounded bg-muted text-foreground shrink-0">{icon}</span>
        <div className="min-w-0">
          <div className="text-[12.5px] font-semibold text-foreground leading-tight">{title}</div>
          {sub && <div className="text-[10px] text-muted-foreground leading-tight mt-0.5">{sub}</div>}
        </div>
      </div>
      <div className="ml-8">{children}</div>
    </div>
  )
}

function ColumnHeader({ label, tint }: { label: string; tint: string }) {
  return <div className={cn("rounded-md px-3 py-1.5 text-[10.5px] font-bold uppercase tracking-[0.18em] text-center", tint)}>{label}</div>
}

function StatTile({ value, label }: { value: string; label: string }) {
  return (
    <div className="rounded-lg border border-primary/20 bg-primary/[0.04] px-3 py-2 text-center">
      <div className="text-lg font-bold text-foreground">{value}</div>
      <div className="text-[9.5px] uppercase tracking-[0.14em] text-muted-foreground mt-0.5">{label}</div>
    </div>
  )
}

export function TabArchitecture() {
  return (
    <div className="space-y-5">
      <header className="space-y-2 max-w-4xl">
        <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-red-600">Platform &amp; architecture</p>
        <h1 className="text-3xl font-semibold tracking-tight text-foreground">CFO Treasury Command Center — Platform Architecture</h1>
        <p className="text-sm text-muted-foreground leading-relaxed">
          One Lakehouse, four layers — FIBO source subledgers → Lakeflow medallion pipeline → computed Gold KPIs →
          AI / Genie → app. Every tile in the app traces back to a governed Unity Catalog asset.{" "}
          <span className="text-foreground font-medium">Click any asset below to open it in your workspace.</span>
        </p>
      </header>

      <div className="flex flex-wrap gap-2">
        <PillLink icon={<Database className="h-3.5 w-3.5" />} label="Catalog" url={catalogUrl} tone="sky" />
        <PillLink icon={<Workflow className="h-3.5 w-3.5" />} label="Refresh Job" url={jobUrl} tone="orange" />
        <PillLink icon={<Sparkles className="h-3.5 w-3.5" />} label="Genie One" url={genieUrl} tone="amber" />
        <PillLink icon={<Database className="h-3.5 w-3.5" />} label={`${SCHEMA} schema`} url={schemaUrl} tone="emerald" />
        <PillLink icon={<Bot className="h-3.5 w-3.5" />} label="FMAPI (Claude Sonnet 4.5)" url={endpointUrl("databricks-claude-sonnet-4-5")} tone="violet" />
        <PillLink icon={<BarChart3 className="h-3.5 w-3.5" />} label="SQL Warehouse" url={warehouseUrl} tone="slate" />
      </div>

      <div className="rounded-xl border border-border bg-card p-4 shadow-sm">
        <div className="mb-3 flex items-center justify-between gap-3 border-b border-border pb-3">
          <div>
            <h2 className="text-base font-semibold text-foreground">Treasury — Lakehouse Architecture</h2>
            <p className="text-[11px] text-muted-foreground mt-0.5">
              Source → Lakeflow → Bronze · Silver · Gold → Serving + AI/Genie → App · governed by Unity Catalog end-to-end
            </p>
          </div>
          <div className="hidden md:flex items-center gap-1 text-[10px] text-muted-foreground">
            <span className="inline-block h-2 w-2 rounded-full bg-status-green shadow-[0_0_8px_rgba(16,185,129,0.6)]" /><span>Live</span>
          </div>
        </div>

        <div className="grid gap-3 lg:grid-cols-4 mb-2">
          <ColumnHeader label="Source Systems" tint="bg-slate-500/15 text-slate-700 border border-slate-500/30" />
          <ColumnHeader label="Lakehouse" tint="bg-sky-500/15 text-sky-700 border border-sky-500/30" />
          <ColumnHeader label="AI / Genie" tint="bg-emerald-500/15 text-emerald-700 border border-emerald-500/30" />
          <ColumnHeader label="Consumption" tint="bg-amber-500/15 text-amber-700 border border-amber-500/30" />
        </div>

        <div className="grid gap-3 lg:grid-cols-4">
          {/* COL 1 — SOURCE SYSTEMS */}
          <div className="space-y-2">
            <SectionHeader num="01" title="Upstream" tint="bg-slate-500/20 text-slate-700" />
            <Card icon={<FileText className="h-3.5 w-3.5" />} title="Core Banking / Deposits" sub="deposit subledger" borderClass="border-slate-500/25">
              <div className="text-[10.5px] text-muted-foreground">Account-level balances · segment · product · insured/operational/core flags</div>
            </Card>
            <Card icon={<FileText className="h-3.5 w-3.5" />} title="Loan Servicing" sub="loan subledger" borderClass="border-slate-500/25">
              <div className="text-[10.5px] text-muted-foreground">CRE · C&amp;I · Resi · Auto · HELOC · Consumer — balance, float, yield, risk weight</div>
            </Card>
            <Card icon={<FileText className="h-3.5 w-3.5" />} title="Securities / Custody" sub="investment portfolio" borderClass="border-slate-500/25">
              <div className="text-[10.5px] text-muted-foreground">UST · Agency MBS · Muni · Corp — HQLA levels L1 / L2A / L2B</div>
            </Card>
            <Card icon={<FileText className="h-3.5 w-3.5" />} title="Funding Desk &amp; Capital" sub="wholesale funding + capital structure" borderClass="border-slate-500/25">
              <div className="text-[10.5px] text-muted-foreground">FHLB · brokered · repo · senior debt · CET1 / AT1 / Tier 2</div>
            </Card>
            <Card icon={<FileText className="h-3.5 w-3.5" />} title="Payments &amp; Fed" sub="Fedwire · FedNow · RTP · ACH" borderClass="border-slate-500/25">
              <div className="text-[10.5px] text-muted-foreground">Fed master-account balance · intraday settlement events</div>
            </Card>
            <Card icon={<FileText className="h-3.5 w-3.5" />} title="Market Data" sub="rates &amp; curve" borderClass="border-slate-500/25">
              <div className="text-[10.5px] text-muted-foreground">Fed Funds · SOFR · UST curve · deposit pricing benchmarks</div>
            </Card>
            <Card icon={<GitBranch className="h-3.5 w-3.5" />} title="Lakeflow Connect" sub="auto-ingest → bronze" borderClass="border-slate-500/30" bgClass="bg-slate-500/[0.04]">
              <div className="text-[10.5px] text-muted-foreground leading-snug">Managed ingestion, schema evolution, incremental load — replaces hand-rolled ETL.</div>
            </Card>
          </div>

          {/* COL 2 — LAKEHOUSE */}
          <div className="space-y-2">
            <SectionHeader num="02" title="Lakeflow + Medallion" tint="bg-sky-500/20 text-sky-700" />
            <Card icon={<Workflow className="h-3.5 w-3.5" />}
              title={<a href={jobUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 hover:text-orange-600">Lakeflow refresh pipeline<ExternalLink className="h-2.5 w-2.5 opacity-60" /></a>}
              sub="cfo-treasury-data-model — re-runnable Job" borderClass="border-orange-500/40" bgClass="bg-orange-500/[0.05]">
              <div className="text-[10.5px] text-muted-foreground leading-snug">
                Generates FIBO source subledgers → builds Silver facts → computes Gold KPIs (LCR, NSFR, CET1, RWA, NII) →
                assembles the serving payload. Deterministic + seeded; one job owns the whole medallion.
              </div>
            </Card>
            <Card icon={<Layers className="h-3.5 w-3.5" />}
              title={<a href={schemaUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 hover:text-sky-600">Bronze · raw subledgers<ExternalLink className="h-2.5 w-2.5 opacity-60" /></a>}
              sub="5 generated source tables — landed as-is" borderClass="border-sky-500/30">
              <div className="flex flex-wrap gap-1">
                <Chip item={{ name: "raw_deposit_account", url: tbl("raw_deposit_account") }} />
                <Chip item={{ name: "raw_loan", url: tbl("raw_loan") }} />
                <Chip item={{ name: "raw_security", url: tbl("raw_security") }} />
                <Chip item={{ name: "raw_funding", url: tbl("raw_funding") }} />
                <Chip item={{ name: "raw_capital_structure", url: tbl("raw_capital_structure") }} />
              </div>
            </Card>
            <Card icon={<Layers className="h-3.5 w-3.5" />}
              title={<a href={schemaUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 hover:text-cyan-600">Silver · conformed facts<ExternalLink className="h-2.5 w-2.5 opacity-60" /></a>}
              sub="3 typed + cleansed facts" borderClass="border-cyan-500/30">
              <div className="flex flex-wrap gap-1">
                <Chip item={{ name: "fact_deposit", url: tbl("fact_deposit") }} color="cyan" />
                <Chip item={{ name: "fact_loan", url: tbl("fact_loan") }} color="cyan" />
                <Chip item={{ name: "fact_security", url: tbl("fact_security") }} color="cyan" />
              </div>
            </Card>
            <Card icon={<Database className="h-3.5 w-3.5" />}
              title={<a href={schemaUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 hover:text-sky-600">Gold · computed KPIs<ExternalLink className="h-2.5 w-2.5 opacity-60" /></a>}
              sub="8 tables — Genie queries these directly" borderClass="border-sky-500/40" bgClass="bg-sky-500/[0.04]">
              <div className="flex flex-wrap gap-1">
                <Chip item={{ name: "reg_capital_metrics", url: tbl("reg_capital_metrics") }} />
                <Chip item={{ name: "deposit_stability", url: tbl("deposit_stability") }} />
                <Chip item={{ name: "loan_portfolio", url: tbl("loan_portfolio") }} />
                <Chip item={{ name: "rwa_by_type", url: tbl("rwa_by_type") }} />
                <Chip item={{ name: "funding_mix", url: tbl("funding_mix") }} />
                <Chip item={{ name: "nii_sensitivity", url: tbl("nii_sensitivity") }} />
                <Chip item={{ name: "ccar_projection", url: tbl("ccar_projection") }} />
                <Chip item={{ name: "alco_limits", url: tbl("alco_limits") }} />
              </div>
            </Card>
            <Card icon={<TrendingUp className="h-3.5 w-3.5" />}
              title={<a href={tbl("dashboard_sections")} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 hover:text-violet-600">Serving layer<ExternalLink className="h-2.5 w-2.5 opacity-60" /></a>}
              sub="the contract the app reads" borderClass="border-violet-500/30">
              <div className="flex flex-wrap gap-1">
                <Chip item={{ name: "dashboard_sections", url: tbl("dashboard_sections") }} color="violet" />
              </div>
              <div className="mt-1.5 text-[9.5px] text-muted-foreground leading-snug italic">One row per tab — assembled from the Gold KPIs each refresh.</div>
            </Card>
          </div>

          {/* COL 3 — AI / GENIE */}
          <div className="space-y-2">
            <SectionHeader num="03" title="AI / Genie" tint="bg-emerald-500/20 text-emerald-700" />
            <Card icon={<Sparkles className="h-3.5 w-3.5" />}
              title={<a href={genieUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 hover:text-emerald-600">Genie One — Treasury space<ExternalLink className="h-2.5 w-2.5 opacity-60" /></a>}
              sub="NL SQL over the 8 computed Gold tables" borderClass="border-emerald-500/40" bgClass="bg-emerald-500/[0.05]">
              <div className="text-[10.5px] text-muted-foreground leading-snug">Ask anything across liquidity, ALM, capital, CCAR &amp; ALCO — answers match the tiles because both read the same Gold.</div>
            </Card>
            <Card icon={<Bot className="h-3.5 w-3.5" />}
              title={<a href={endpointUrl("databricks-claude-sonnet-4-5")} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 hover:text-fuchsia-600">Foundation Model API<ExternalLink className="h-2.5 w-2.5 opacity-60" /></a>}
              sub="Claude Sonnet 4.5 · pay-per-token" borderClass="border-fuchsia-500/40" bgClass="bg-fuchsia-500/[0.05]">
              <div className="flex flex-wrap gap-1"><Chip item={{ name: "databricks-claude-sonnet-4-5", url: endpointUrl("databricks-claude-sonnet-4-5") }} color="fuchsia" /></div>
            </Card>
            <Card icon={<Brain className="h-3.5 w-3.5" />} title="Mosaic AI — intraday forecast" sub="FedNow position &amp; dynamic buffer sizing (modeled)" borderClass="border-emerald-500/25">
              <div className="text-[10.5px] text-muted-foreground leading-snug">Real-time intraday position forecast + liquidity-buffer optimization. Modeled today; wires to Model Serving + Lakebase for live streaming.</div>
            </Card>
            <Card icon={<Sparkles className="h-3.5 w-3.5" />} title="AI surfaces in the app" sub="Governed AI at every step" borderClass="border-emerald-500/25">
              <ul className="space-y-1 text-[10.5px] text-muted-foreground leading-snug list-disc ml-3.5">
                <li>Cross-function alert rail — reasoned &amp; routed to persona</li>
                <li>Genie One chat embedded on every tab</li>
                <li>Agentic ALCO pre-read — draft &amp; export</li>
                <li>Genie One — natural-language Q&amp;A over Gold</li>
              </ul>
            </Card>
          </div>

          {/* COL 4 — CONSUMPTION */}
          <div className="space-y-2">
            <SectionHeader num="04" title="Consumption" tint="bg-amber-500/20 text-amber-700" />
            <Card icon={<GitBranch className="h-3.5 w-3.5" />} title="CFO Treasury Command Center" sub="Databricks App · Flask + React · 6 tabs + AI" borderClass="border-rose-500/40" bgClass="bg-rose-500/[0.05]">
              <div className="flex flex-wrap gap-1">
                <Chip item={{ name: "Command Center" }} color="rose" />
                <Chip item={{ name: "ALM / IRR" }} color="rose" />
                <Chip item={{ name: "Liquidity & Funding" }} color="rose" />
                <Chip item={{ name: "Capital" }} color="rose" />
                <Chip item={{ name: "ALCO" }} color="rose" />
                <Chip item={{ name: "FedNow" }} color="rose" />
              </div>
            </Card>
            <Card icon={<Sparkles className="h-3.5 w-3.5" />}
              title={<a href={genieUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 hover:text-amber-600">Genie One space<ExternalLink className="h-2.5 w-2.5 opacity-60" /></a>}
              sub="self-service NL Q&A for the treasurer" borderClass="border-amber-500/40" bgClass="bg-amber-500/[0.05]">
              <div className="text-[10.5px] text-muted-foreground leading-snug">Same UC permissions as the app; scoped to the Gold layer.</div>
            </Card>
            <Card icon={<BarChart3 className="h-3.5 w-3.5" />}
              title={<a href={warehouseUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 hover:text-sky-600">Serverless SQL Warehouse<ExternalLink className="h-2.5 w-2.5 opacity-60" /></a>}
              sub="powers app reads · Genie SQL · the refresh job" borderClass="border-slate-500/30">
              <div className="text-[10.5px] text-muted-foreground leading-snug">One serverless engine for the app, Genie, and the medallion pipeline. Auto-stop.</div>
            </Card>
            <Card icon={<BarChart3 className="h-3.5 w-3.5" />} title="AI/BI Dashboards" sub="Lakeview · same Gold tables" borderClass="border-amber-500/30">
              <div className="text-[10.5px] text-muted-foreground leading-snug">Board-pack surface on the same Gold layer — no separate ETL. The app stays the live workspace.</div>
            </Card>
          </div>
        </div>
      </div>

      {/* Unity Catalog governance footer */}
      <div className="rounded-xl border border-primary/30 bg-primary/[0.04] p-4 shadow-md">
        <div className="flex items-center gap-2 mb-3 pb-3 border-b border-primary/20">
          <ShieldCheck className="h-4 w-4 text-primary" />
          <span className="text-[11px] font-bold uppercase tracking-[0.16em] text-primary">
            Unity Catalog — Governance · Lineage · Access Control · Audit
          </span>
        </div>
        <div className="grid grid-cols-3 md:grid-cols-4 lg:grid-cols-8 gap-2">
          <StatTile value="5" label="Bronze" />
          <StatTile value="3" label="Silver" />
          <StatTile value="8" label="Gold Tables" />
          <StatTile value="1" label="Serving" />
          <StatTile value="1" label="Genie Space" />
          <StatTile value="1" label="SQL Warehouse" />
          <StatTile value="1" label="Refresh Job" />
          <StatTile value="1" label="Databricks App" />
        </div>
        <div className="mt-3 text-[10.5px] text-foreground/80 leading-relaxed">
          Every asset above inherits UC permissions, column-level lineage, and audit logs. The app reads via its
          service principal <code className="font-mono text-[10px] text-primary">40c9cfd6-…0eae80</code> with explicit
          grants on <code className="font-mono text-[10px] text-primary">{CATALOG}.{SCHEMA}.*</code>. Genie One runs the
          same governed tables; the tiles and the assistant answer from one source of truth.
        </div>
      </div>

      {/* How to read */}
      <div className="rounded-lg border border-border bg-card px-4 py-3 text-[11px] text-muted-foreground leading-relaxed">
        <span className="font-semibold text-foreground">How to read this page:</span> left-to-right is the flow — FIBO
        source subledgers on the far left, a single <strong>Lakeflow refresh pipeline</strong> that generates them and
        computes the medallion in the middle, AI + Genie in column 3, and the app on the right.{" "}
        <strong>Gold tables</strong> are the contract every downstream surface agrees on — the app tiles, Genie One, and
        AI/BI all read the same computed KPIs. CCAR, FedNow and ALCO series are modeled by the pipeline; everything else
        is derived from the generated subledgers.
      </div>
    </div>
  )
}
