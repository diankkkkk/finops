import { ArrowRight, Box, ExternalLink, Sparkles } from "lucide-react";
import { ModulePage } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";

type AppStatus = "available" | "coming-soon";

type HelixApp = {
  id: string;
  name: string;
  category: string;
  status: AppStatus;
  blurb: string;
  details: string;
  usesDatasets: string[];
  usesModels: string[];
  bundleTier: "Standard" | "Enterprise";
};

const APPS: HelixApp[] = [
  {
    id: "climate-var-studio",
    name: "Climate VaR Studio",
    category: "Sustainability",
    status: "available",
    blurb: "Portfolio-level temperature-rise impact scenarios.",
    details:
      "Drop in a holdings file (or share via Delta Sharing), pick a temperature pathway (1.5°C / 2°C / 3°C), get value-at-risk decomposition by sector and issuer. Built on Helix's Climate VaR model.",
    usesDatasets: ["Equity Universe Enriched", "Issuer Reference"],
    usesModels: ["Climate VaR"],
    bundleTier: "Enterprise",
  },
  {
    id: "issuer-esg-browser",
    name: "Issuer ESG Browser",
    category: "ESG",
    status: "available",
    blurb: "Company-level ESG ratings, controversies, and trends with full drilldown.",
    details:
      "Browse 1,200+ issuers by GICS sector, ESG letter, controversy score, and carbon intensity. Drill into individual issuers for trend history, peer comparison, and the most-recent analyst notes mentioning them.",
    usesDatasets: ["Equity Universe Enriched", "Analyst Reports"],
    usesModels: ["ESG Forward Scoring"],
    bundleTier: "Standard",
  },
  {
    id: "factor-lab",
    name: "Factor Lab",
    category: "Risk",
    status: "available",
    blurb: "Multi-factor decomposition + backtest tilts for equities and bonds.",
    details:
      "Decompose any portfolio across Quality / Momentum / Value / LowVol with confidence intervals. Stage a factor tilt and run a 5-year backtest against your benchmark of choice; export to your risk system via REST.",
    usesDatasets: ["Equity Universe Enriched", "Equity Prices Daily"],
    usesModels: ["Factor Risk"],
    bundleTier: "Enterprise",
  },
  {
    id: "index-reviews-tracker",
    name: "Index Reviews Tracker",
    category: "Indexes",
    status: "available",
    blurb: "Constituent additions, deletions, and methodology changes with alerts.",
    details:
      "Subscribe to one or more index families (S&P 500, Russell 1000, MSCI EAFE) and get notified the moment a constituent change is announced — with full historical context and pre-computed impact analysis on your watchlist.",
    usesDatasets: ["Equity Universe", "Corporate Actions"],
    usesModels: [],
    bundleTier: "Standard",
  },
  {
    id: "bond-risk-cockpit",
    name: "Bond Risk Cockpit",
    category: "Fixed Income",
    status: "available",
    blurb: "Curve + spread + stress P&L for your bond book in one workspace.",
    details:
      "Live Treasury curve + IG/HY OAS + one-click stress scenarios (parallel shift, twist, 2008 blowout) applied to your bond ETF holdings. Designed for the fixed income PM who wants the workspace, not just the data.",
    usesDatasets: ["Bond ETF Universe", "Bond ETF Prices Daily", "FRED Series"],
    usesModels: [],
    bundleTier: "Enterprise",
  },
  {
    id: "research-co-pilot",
    name: "Research Co-Pilot",
    category: "Research",
    status: "available",
    blurb: "Watchlist-scoped inbox + full-text search over the analyst corpus.",
    details:
      "Personalized inbox + corpus search grounded on your watchlist. Pinned notes, dismiss + memo workflows, and an AI synthesis button on every note that drafts the brief in your voice.",
    usesDatasets: ["Analyst Reports", "Report-Ticker Mentions"],
    usesModels: [],
    bundleTier: "Standard",
  },
  {
    id: "stress-test-lab",
    name: "Stress Test Lab",
    category: "Risk",
    status: "coming-soon",
    blurb: "DFAST scenario builder + capital impact projection.",
    details:
      "Build your own supervisory scenarios on top of FRED historicals; project capital impact across your bank exposures with the same engine that powers the Stress Testing & Capital Genie space.",
    usesDatasets: ["Bank Universe", "Bank Financials Quarterly", "Macro Scenarios"],
    usesModels: [],
    bundleTier: "Enterprise",
  },
  {
    id: "regime-radar",
    name: "Regime Radar",
    category: "Macro",
    status: "coming-soon",
    blurb: "Live macro regime classifier with persona-tailored implications.",
    details:
      "Five-signal regime classifier (growth, inflation, labor, credit, spreads) with a per-persona 'next-move' panel — trader / fiduciary / quant readouts of the same regime call.",
    usesDatasets: ["FRED Series"],
    usesModels: [],
    bundleTier: "Enterprise",
  },
];

export default function AppsPage() {
  const available = APPS.filter((a) => a.status === "available");
  const comingSoon = APPS.filter((a) => a.status === "coming-soon");

  return (
    <ModulePage
      breadcrumb={[{ label: "Apps" }]}
      title="Apps"
      blurb="Packaged Helix UIs you launch into your own Databricks workspace. Each app is a Databricks App — same governance, same Unity Catalog data, no glue code. For raw tables see Datasets; for services you call against your data, see Models."
      toolbar={<WhyDatabricks sectionId="apps-catalog" />}
    >
      <div className="mb-4 flex items-center gap-2 text-[11px] uppercase tracking-wide text-slate-500 font-semibold">
        <Box className="h-3.5 w-3.5" />
        <span>{available.length} apps available · {comingSoon.length} on the roadmap</span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-10">
        {available.map((a) => (
          <AppCard key={a.id} app={a} />
        ))}
      </div>

      {comingSoon.length > 0 && (
        <>
          <div className="mb-3 mt-4 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            On the roadmap
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {comingSoon.map((a) => (
              <AppCard key={a.id} app={a} />
            ))}
          </div>
        </>
      )}
    </ModulePage>
  );
}

function AppCard({ app }: { app: HelixApp }) {
  const isComingSoon = app.status === "coming-soon";
  return (
    <div
      className={`group rounded-md border p-5 flex flex-col transition-all ${
        isComingSoon
          ? "bg-white border-dashed border-slate-300 opacity-80"
          : "bg-white border-slate-200 hover:border-[color:var(--brand-topbar)] hover:shadow-sm"
      }`}
    >
      <div className="flex items-start justify-between gap-3 mb-2">
        <div className="flex items-center gap-2 min-w-0">
          <div className="h-8 w-8 rounded bg-blue-50 text-[color:var(--brand-topbar)] inline-flex items-center justify-center shrink-0">
            <Box className="h-4 w-4" />
          </div>
          <h3 className="text-[14.5px] font-semibold text-slate-900 leading-snug truncate">
            {app.name}
          </h3>
        </div>
        <span className="shrink-0 text-[10px] font-semibold uppercase tracking-wide text-slate-500 bg-slate-100 px-1.5 py-[1px] rounded">
          {app.category}
        </span>
      </div>

      <p className="text-[12.5px] text-slate-700 leading-snug font-medium">{app.blurb}</p>
      <p className="mt-1 text-[12px] text-slate-600 leading-relaxed line-clamp-3 flex-1">
        {app.details}
      </p>

      <div className="mt-3 space-y-1 text-[11px] text-slate-500">
        {app.usesDatasets.length > 0 && (
          <div>
            <span className="font-semibold text-slate-600">Datasets:</span>{" "}
            {app.usesDatasets.join(", ")}
          </div>
        )}
        {app.usesModels.length > 0 && (
          <div>
            <span className="font-semibold text-slate-600">Models:</span>{" "}
            {app.usesModels.join(", ")}
          </div>
        )}
      </div>

      <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-[11.5px]">
        <span
          className={`inline-flex items-center gap-1 text-[10px] uppercase tracking-wide font-semibold px-1.5 py-[1px] rounded-full border ${
            app.bundleTier === "Enterprise"
              ? "border-violet-200 bg-violet-50 text-violet-700"
              : "border-blue-200 bg-blue-50 text-[color:var(--brand-topbar)]"
          }`}
        >
          <Sparkles className="h-2.5 w-2.5" />
          {app.bundleTier}
        </span>
        {isComingSoon ? (
          <span className="text-[11px] text-slate-400 font-medium">Coming soon</span>
        ) : (
          <button
            type="button"
            className="inline-flex items-center gap-1 text-[12px] font-medium text-[color:var(--brand-topbar)] hover:underline"
            title="Launch this app in your Databricks workspace"
          >
            Launch app
            <ExternalLink className="h-3 w-3" />
          </button>
        )}
      </div>
    </div>
  );
}
