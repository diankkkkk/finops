import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Activity, AlertTriangle, Loader2, Sparkles, TrendingDown, TrendingUp, X } from "lucide-react";
import { useMemo, useState } from "react";
import { FullPnlPanel } from "@/components/fpa/full-pnl-panel";
import { driversForPnlLine } from "@/components/fpa/pnl-driver-map";
import { WaterfallBridge } from "@/components/fpa/waterfall-bridge";
import { AssetPillStrip } from "@/components/fpa/asset-pill";
import { AiInsightCell } from "@/components/fpa/ai-insight-cell";
import { PerformanceGenieDock } from "@/components/fpa/performance-genie-dock";
import { FpaShell } from "@/components/fpa/fpa-shell";
import { useAppMode } from "@/lib/app-mode-context";
import {
  fpaApi,
  type ChannelFunnelRow,
  type ForecastKpi,
  type KeyAssumptionBridge,
  type MonthlyTrendPoint,
} from "@/lib/fpa-api";
import { formatPerformanceValue, formatUsdCompact } from "@/lib/fpa-format";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/performance")({
  component: PerformancePage,
});

const LOBS = ["All", "Credit Card", "Retail Banking", "Wholesale / Treasury"] as const;

type PerfView = "pnl" | "bridge";
type PnlGrain = "lines" | "waterfall";
const BRIDGE_CATEGORIES = ["All", "Macro", "Treasury", "Portfolio", "Marketing", "Loss"] as const;
type BridgeCategory = (typeof BRIDGE_CATEGORIES)[number];

function PerformancePage() {
  const [lob, setLob] = useState<string>("All");
  /** Default to Full P&L (summary + driver detail rows). */
  const [view, setView] = useState<PerfView>("pnl");
  const [pnlPeriod, setPnlPeriod] = useState<"month" | "annual">("month");
  const [pnlGrain, setPnlGrain] = useState<PnlGrain>("lines");
  const [bridgeCat, setBridgeCat] = useState<BridgeCategory>("All");
  /** When set, the bridge view filters to drivers of this P&L line item (overrides category). */
  const [bridgeDriverFilter, setBridgeDriverFilter] = useState<string | null>(null);

  const handlePnlLineClick = (lineItem: string) => {
    setBridgeDriverFilter(lineItem);
    setView("bridge");
  };

  const pnlQ = useQuery({
    queryKey: ["fpa", "pnl", lob],
    queryFn: () => fpaApi.pnlLines(lob === "All" ? undefined : lob),
  });

  const bridgeQ = useQuery({
    queryKey: ["fpa", "bridge", lob],
    queryFn: () => fpaApi.keyAssumptionBridge(lob === "All" ? undefined : lob),
  });

  const forecastQ = useQuery({
    queryKey: ["fpa", "forecast_outputs"],
    queryFn: () => fpaApi.forecastOutputs(),
  });
  const channelQ = useQuery({
    queryKey: ["fpa", "channel_funnel"],
    queryFn: () => fpaApi.channelFunnel(),
  });

  return (
    <FpaShell active="performance">
      <>
      <div className="space-y-8">
        <header className="flex flex-col gap-4">
          <div className="space-y-2 max-w-2xl">
            <h1 className="font-display text-3xl font-semibold tracking-tight">
              Performance vs forecast
            </h1>
            <p className="text-sm text-muted-foreground">
              Credit-card <strong className="text-foreground font-normal">Full P&amp;L</strong> (plan
              vs forecast vs actual) and <strong className="text-foreground font-normal">vs Key
              assumptions</strong> driver bridge.
            </p>
          </div>

          <PerformanceExecSummary
            periodLabel={derivePeriodLabel(pnlPeriod, forecastQ.data?.[0]?.as_of_date)}
            forecast={forecastQ.data}
            channels={channelQ.data}
          />
          <PerformanceKpiStrip forecast={forecastQ.data} channels={channelQ.data} />
          <AssetPillStrip section="performance.kpi.net_income" className="-mt-2" />

          <div className="flex flex-wrap gap-3 items-center justify-between">
            <div className="flex rounded-lg border border-input p-0.5 flex-wrap">
              {(
                [
                  ["pnl", "Full P&L"],
                  ["bridge", "vs Key assumptions"],
                ] as const
              ).map(([k, label]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => {
                    setView(k);
                    setBridgeDriverFilter(null);
                  }}
                  className={cn(
                    "rounded-md px-3 py-2 text-xs font-medium",
                    view === k
                      ? "bg-secondary text-secondary-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              {view === "pnl" && (
                <>
                <div className="flex rounded-lg border border-input p-0.5">
                  {(["lines", "waterfall"] as const).map((g) => (
                    <button
                      key={g}
                      type="button"
                      onClick={() => setPnlGrain(g)}
                      className={cn(
                        "rounded-md px-2.5 py-1.5 text-xs font-medium capitalize",
                        pnlGrain === g
                          ? "bg-secondary text-secondary-foreground"
                          : "text-muted-foreground hover:text-foreground",
                      )}
                      title={g === "lines" ? "Tabular P&L line items" : "Driver-bucketed waterfall: Plan → drivers → Actual"}
                    >
                      {g === "lines" ? "Lines" : "Waterfall"}
                    </button>
                  ))}
                </div>
                <div className="flex rounded-lg border border-input p-0.5">
                  {(["month", "annual"] as const).map((p) => (
                    <button
                      key={p}
                      type="button"
                      onClick={() => setPnlPeriod(p)}
                      disabled={pnlGrain === "waterfall"}
                      className={cn(
                        "rounded-md px-2.5 py-1.5 text-xs font-medium capitalize",
                        pnlPeriod === p
                          ? "bg-secondary text-secondary-foreground"
                          : "text-muted-foreground hover:text-foreground",
                        pnlGrain === "waterfall" && "opacity-40 cursor-not-allowed",
                      )}
                    >
                      {p === "month" ? "Month (MTD)" : "Annual (12×)"}
                    </button>
                  ))}
                </div>
                </>
              )}
              <div className="flex items-center gap-2">
                <span className="text-xs text-muted-foreground">LoB</span>
                <select
                  className="h-9 rounded-md border border-input bg-background px-2 text-sm"
                  value={lob}
                  onChange={(e) => setLob(e.target.value)}
                >
                  {LOBS.map((x) => (
                    <option key={x} value={x}>
                      {x}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>
        </header>

        {view === "pnl" && pnlGrain === "lines" && (
          <>
          <PerformancePeriodHeader
            period={pnlPeriod}
            view={view}
            asOfDate={forecastQ.data?.[0]?.as_of_date}
          />
          <AssetPillStrip
            sections={["performance.pnl.lines", "performance.pnl.net_income"]}
            className="mb-2"
          />
          <FullPnlPanel
            rows={pnlQ.data}
            isLoading={pnlQ.isLoading}
            isError={pnlQ.isError}
            periodGrain={pnlPeriod}
            onLineItemClick={handlePnlLineClick}
          />
          </>
        )}

        {view === "pnl" && pnlGrain === "waterfall" && (
          <>
            <PerformancePeriodHeader
              period={pnlPeriod}
              view={view}
              asOfDate={forecastQ.data?.[0]?.as_of_date}
            />
            <AssetPillStrip section="performance.bridge.waterfall" className="mb-2" />
            <WaterfallBridge kpi="Net income ($)" />
          </>
        )}

        {view === "bridge" && (
          <div className="space-y-3">
            <PerformancePeriodHeader
              period={pnlPeriod}
              view={view}
              asOfDate={forecastQ.data?.[0]?.as_of_date}
            />
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs text-muted-foreground max-w-2xl">
                Every assumption from the workspace, lined up next to its actual. Drill in by category to
                isolate which inputs are driving the P&amp;L variance — interchange, new accounts, spend
                per active, deposit beta — and connect them back to the {pnlPeriod === "month" ? "month" : "year"}'s NI delta.
              </p>
              <div className="flex flex-wrap gap-1 rounded-lg border border-input p-0.5">
                {BRIDGE_CATEGORIES.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setBridgeCat(c)}
                    disabled={bridgeDriverFilter !== null}
                    className={cn(
                      "rounded-md px-3 py-1.5 text-xs font-medium",
                      bridgeCat === c && bridgeDriverFilter === null
                        ? "bg-secondary text-secondary-foreground"
                        : "text-muted-foreground hover:text-foreground",
                      bridgeDriverFilter !== null && "opacity-40 cursor-not-allowed hover:text-muted-foreground",
                    )}
                  >
                    {c}
                  </button>
                ))}
              </div>
            </div>
            {bridgeDriverFilter !== null && (
              <div className="flex flex-wrap items-center gap-2 rounded-lg border border-sky-500/40 bg-sky-500/[0.08] dark:bg-sky-500/[0.12] px-3 py-2">
                <span className="text-[10px] font-semibold uppercase tracking-wide text-sky-700 dark:text-sky-300">
                  Drivers of
                </span>
                <span className="text-sm font-medium text-foreground">{bridgeDriverFilter}</span>
                <span className="text-xs text-muted-foreground">
                  · showing only the assumptions driving this P&amp;L line
                </span>
                <button
                  type="button"
                  onClick={() => setBridgeDriverFilter(null)}
                  className="ml-auto inline-flex items-center gap-1 rounded-md border border-input bg-background/80 px-2 py-1 text-xs font-medium text-muted-foreground hover:text-foreground"
                  aria-label="Clear driver filter"
                >
                  <X className="h-3 w-3" />
                  Clear
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setBridgeDriverFilter(null);
                    setView("pnl");
                  }}
                  className="inline-flex items-center rounded-md border border-input bg-background/80 px-2 py-1 text-xs font-medium text-muted-foreground hover:text-foreground"
                >
                  Back to P&amp;L
                </button>
              </div>
            )}
            {(() => {
              const driverNames = bridgeDriverFilter
                ? new Set(driversForPnlLine(bridgeDriverFilter))
                : null;
              const filteredRows = (bridgeQ.data ?? []).filter((r) => {
                if (driverNames) return driverNames.has(r.metric_name);
                return bridgeCat === "All" || r.category === bridgeCat;
              });
              const grouped: Record<string, typeof filteredRows> = {};
              for (const r of filteredRows) {
                (grouped[r.category] ??= []).push(r);
              }
              // Surface the four executive Portfolio metrics first when this group is shown.
              if (grouped["Portfolio"]) {
                grouped["Portfolio"] = sortPortfolioFirst(grouped["Portfolio"]);
              }
              const order = ["Macro", "Treasury", "Portfolio", "Marketing", "Loss"];
              const sortedCats = Object.keys(grouped).sort(
                (a, b) => order.indexOf(a) - order.indexOf(b),
              );
              return (
                <div className="rounded-xl border border-border/90 overflow-x-auto shadow-md ring-1 ring-white/[0.04] dark:shadow-black/40">
                  <table className="w-full text-sm min-w-[860px]">
                    <thead className="bg-gradient-to-r from-sky-500/12 via-teal-500/8 to-brass/10 text-left text-xs uppercase tracking-wide text-muted-foreground">
                      <tr>
                        <th className="px-4 py-3" title="The forecast driver assumption (locked or open) from the assumption workspace.">Metric</th>
                        <th className="px-4 py-3 text-right" title="The value locked into the plan / model — the baseline we are measuring against.">Assumed (locked)</th>
                        <th className="px-4 py-3 text-right" title="Current actual value for the same metric, in the period shown.">Actual</th>
                        <th className="px-4 py-3 text-right" title="(actual − assumed) / |assumed| × 100. Sign convention: + favorable to net income, − unfavorable.">Var %</th>
                        <th className="px-4 py-3 text-right" title="Dollar impact on Net Income attributable to this driver's variance — same sign as Var %.">NI impact ($)</th>
                        <th className="px-4 py-3 min-w-[8rem]" title="Last 6 monthly actuals vs the locked assumption — visual context for whether the variance is a trend or a one-off.">Trend (last 6 mo)</th>
                        <th className="px-4 py-3 min-w-[10rem]" title="WHAT the data shows. Descriptive only — $ and % of the variance, period covered. No causal claims here.">Variance</th>
                        <th className="px-4 py-3 min-w-[10rem]" title="WHAT to do next. Imperative form, names the owning stakeholder + due date. Assignable.">Recommended action</th>
                        <th className="px-4 py-3 min-w-[10rem]" title="WHY it's happening. Root-cause diagnostic from FMAPI (Claude Sonnet 4.5) — structural vs behavioral, persistent vs one-off.">AI insight</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/60">
                      {bridgeQ.isLoading && (
                        <tr>
                          <td colSpan={9} className="px-4 py-6 text-muted-foreground">
                            Loading bridge…
                          </td>
                        </tr>
                      )}
                      {!bridgeQ.isLoading && filteredRows.length === 0 && (
                        <tr>
                          <td colSpan={9} className="px-4 py-6 text-muted-foreground">
                            No assumptions in this category yet — switch the toggle above.
                          </td>
                        </tr>
                      )}
                      {sortedCats.map((cat) => (
                        <>
                          {(bridgeCat === "All" || bridgeDriverFilter !== null) && (
                            <tr key={`hdr-${cat}`} className="bg-secondary/40">
                              <td
                                colSpan={9}
                                className="px-4 py-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground"
                              >
                                {cat} — {grouped[cat].length} assumption{grouped[cat].length === 1 ? "" : "s"}
                              </td>
                            </tr>
                          )}
                          {grouped[cat].map((row) => (
                            <tr key={`${row.category}-${row.metric_name}-${row.period_label}`}>
                              <td className="px-4 py-3">
                                <div className="font-medium text-foreground">{row.metric_name}</div>
                                <div className="text-[10px] text-muted-foreground mt-0.5">
                                  {row.period_label}
                                </div>
                              </td>
                              <td className="px-4 py-3 text-right tabular-nums">
                                {row.assumed_value.toLocaleString(undefined, { maximumFractionDigits: 2 })} {row.unit}
                              </td>
                              <td className="px-4 py-3 text-right tabular-nums">
                                {row.actual_value.toLocaleString(undefined, { maximumFractionDigits: 2 })} {row.unit}
                              </td>
                              <td
                                className={cn(
                                  "px-4 py-3 text-right tabular-nums font-medium",
                                  row.variance_pct >= 0
                                    ? "text-emerald-700 dark:text-emerald-400"
                                    : "text-amber-700 dark:text-amber-300",
                                )}
                              >
                                {row.variance_pct >= 0 ? "+" : ""}
                                {row.variance_pct.toFixed(2)}%
                              </td>
                              <td
                                className={cn(
                                  "px-4 py-3 text-right tabular-nums",
                                  row.ni_impact_usd >= 0
                                    ? "text-emerald-700 dark:text-emerald-400"
                                    : "text-amber-700 dark:text-amber-300",
                                )}
                              >
                                {formatUsdCompact(row.ni_impact_usd)}
                              </td>
                              <td className="px-2 py-2">
                                <BridgeSparkline
                                  trend={row.monthly_trend ?? []}
                                  assumed={row.assumed_value}
                                  variancePct={row.variance_pct}
                                />
                              </td>
                              <td className="px-4 py-3 text-sm text-muted-foreground leading-relaxed">
                                {row.variance_comment ?? "—"}
                              </td>
                              <td className="px-4 py-3 text-sm text-foreground/90 leading-relaxed">
                                {row.recommended_action ?? "—"}
                              </td>
                              <td className="px-4 py-3">
                                <AiInsightCell
                                  metricName={row.metric_name}
                                  category={row.category}
                                  lob={row.lob}
                                  periodLabel={row.period_label}
                                  assumedValue={row.assumed_value}
                                  actualValue={row.actual_value}
                                  unit={row.unit}
                                  variancePct={row.variance_pct}
                                  niImpactUsd={row.ni_impact_usd}
                                  cannedInsight={row.ai_recommendation ?? "—"}
                                />
                              </td>
                            </tr>
                          ))}
                        </>
                      ))}
                    </tbody>
                  </table>
                </div>
              );
            })()}
          </div>
        )}

      </div>
      <PerformanceGenieDock />
      </>
    </FpaShell>
  );
}

function MetricBlock({
  label,
  value,
  warn,
}: {
  label: string;
  value: string;
  warn?: boolean;
}) {
  return (
    <div>
      <p className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
        {label}
      </p>
      <p
        className={cn(
          "font-display text-xl font-semibold tabular-nums",
          warn && "text-amber-700 dark:text-amber-300",
        )}
      >
        {value}
      </p>
    </div>
  );
}

function derivePeriodLabel(period: "month" | "annual", asOfDate: string | undefined): string {
  const d = asOfDate ? new Date(asOfDate) : new Date();
  const month = d.toLocaleString("en-US", { month: "long", timeZone: "UTC" });
  const year = d.getUTCFullYear();
  return period === "month" ? `${month} ${year}` : `YTD ${year}`;
}

/** Portfolio assumptions reordered with the four executive metrics first. */
const PORTFOLIO_TOP_ORDER = [
  "New accounts (portfolio-level)",
  "Activation rate (new accounts)",
  "Spend per active account",
  "Balance per active account",
];

function sortPortfolioFirst(rows: KeyAssumptionBridge[]): KeyAssumptionBridge[] {
  const idx = (m: string) => {
    const i = PORTFOLIO_TOP_ORDER.indexOf(m);
    return i === -1 ? PORTFOLIO_TOP_ORDER.length + 1 : i;
  };
  return [...rows].sort((a, b) => idx(a.metric_name) - idx(b.metric_name));
}

type ExecSummaryResponse = {
  summary: string;
  model: string;
  latency_ms: number;
  source: "fmapi" | "fallback";
};

/**
 * 2-sentence LLM exec summary above the KPI strip. Live UC only — Demo mode
 * shows a static line so the panel never goes empty.
 */
function PerformanceExecSummary({
  periodLabel,
  forecast,
  channels,
}: {
  periodLabel: string;
  forecast: ForecastKpi[] | undefined;
  channels: ChannelFunnelRow[] | undefined;
}) {
  const { mode } = useAppMode();

  const kpiPayload = useMemo(() => {
    if (!forecast?.length) return [] as Array<Record<string, unknown>>;
    const find = (name: string) =>
      forecast.find((k) => k.kpi_name.toLowerCase() === name.toLowerCase());
    const ni = find("Net income ($)");
    const nim = find("NIM %");
    const balances = find("Balances / receivables ($)");
    const active = find("Active accounts");
    const spend = find("Purchase volume ($)");
    const losses = find("Losses / NCO ($)");
    const newAcctSpend = (channels ?? []).reduce(
      (acc, c) => acc + (c.new_account_spend_usd || 0),
      0,
    );
    const ncoPct =
      losses && balances && balances.value_usd
        ? (Math.abs(losses.value_usd) / Math.abs(balances.value_usd)) * 100
        : null;
    return [
      ni && {
        label: "Net income",
        value: ni.forecast_usd ?? ni.value_usd,
        plan: ni.plan_usd,
        delta_pct: ni.delta_pct,
        unit: "USD",
      },
      nim && {
        label: "NIM %",
        value: nim.value_usd,
        plan: nim.plan_usd,
        delta_pct: nim.delta_pct,
        unit: "%",
      },
      ncoPct !== null && { label: "NCO %", value: ncoPct, unit: "%" },
      active && {
        label: "Active accounts",
        value: active.value_usd,
        plan: active.plan_usd,
        delta_pct: active.delta_pct,
        unit: "accounts",
      },
      balances && {
        label: "Receivables",
        value: balances.value_usd,
        plan: balances.plan_usd,
        delta_pct: balances.delta_pct,
        unit: "USD",
      },
      spend && {
        label: "Spend",
        value: spend.value_usd,
        plan: spend.plan_usd,
        delta_pct: spend.delta_pct,
        unit: "USD",
      },
      newAcctSpend > 0 && {
        label: "New account spend",
        value: newAcctSpend,
        unit: "USD",
      },
    ].filter(Boolean) as Array<Record<string, unknown>>;
  }, [forecast, channels]);

  // Stable cache key so we don't refire FMAPI on every render
  const sig = useMemo(
    () =>
      kpiPayload
        .map(
          (k) =>
            `${k.label}:${
              typeof k.value === "number" ? Math.round(k.value as number) : k.value
            }`,
        )
        .join("|"),
    [kpiPayload],
  );

  const q = useQuery<ExecSummaryResponse>({
    queryKey: ["fpa", "perf_exec_summary", periodLabel, sig],
    queryFn: async () => {
      const r = await fetch("/api/fpa/ai/performance-exec-summary", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ period_label: periodLabel, kpis: kpiPayload }),
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json();
    },
    enabled: mode === "live" && kpiPayload.length > 0,
    staleTime: 10 * 60 * 1000,
    refetchOnWindowFocus: false,
  });

  const llmText = q.data?.summary?.trim();
  const llmActive = mode === "live" && q.data?.source === "fmapi" && !!llmText;
  const llmLoading = mode === "live" && q.isLoading;
  if (mode !== "live" && kpiPayload.length === 0) return null;

  return (
    <div className="rounded-xl border border-fuchsia-500/30 bg-gradient-to-r from-fuchsia-500/[0.04] via-sky-500/[0.03] to-transparent px-4 py-3 ring-1 ring-fuchsia-500/10">
      <div className="flex items-center gap-2 mb-1">
        <span className="font-display text-[10px] font-semibold uppercase tracking-wider text-fuchsia-800 dark:text-fuchsia-200">
          Executive summary — {periodLabel}
        </span>
        {llmActive && (
          <span
            className="inline-flex items-center gap-1 rounded-full border border-fuchsia-500/35 bg-fuchsia-500/10 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-fuchsia-800 dark:text-fuchsia-200"
            title={`Generated by FMAPI ${q.data?.model ?? ""} (${q.data?.latency_ms ?? 0}ms)`}
          >
            <Sparkles className="h-2.5 w-2.5" />
            via FMAPI
          </span>
        )}
        {llmLoading && (
          <span className="inline-flex items-center gap-1 rounded-full border border-fuchsia-500/25 bg-fuchsia-500/[0.06] px-1.5 py-0.5 text-[9px] font-medium uppercase tracking-wider text-fuchsia-700 dark:text-fuchsia-300">
            <Loader2 className="h-2.5 w-2.5 animate-spin" />
            generating…
          </span>
        )}
      </div>
      <p className="text-[12.5px] leading-relaxed text-foreground/90">
        {llmActive
          ? llmText
          : mode === "live"
            ? "Preparing executive summary…"
            : "Net income forecast tracking modestly off plan with offsetting drivers; active-account scale and unit economics within range — drill into the KPI tiles below to inspect."}
      </p>
    </div>
  );
}

/**
 * Period banner: "May 2026 Performance" (monthly) or "YTD 2026 Performance" (annual).
 * Derives the month/year from the first forecast KPI's as_of_date.
 */
function PerformancePeriodHeader({
  period,
  view,
  asOfDate,
}: {
  period: "month" | "annual";
  view: PerfView;
  asOfDate: string | undefined;
}) {
  const d = asOfDate ? new Date(asOfDate) : new Date();
  const monthName = d.toLocaleString("en-US", { month: "long", timeZone: "UTC" });
  const year = d.getUTCFullYear();
  const label =
    period === "month" ? `${monthName} ${year} Performance` : `YTD ${year} Performance`;
  const sub =
    view === "pnl"
      ? "P&L and metrics for the selected period"
      : "Key assumption drivers vs actual for the selected period";
  return (
    <div className="flex flex-col gap-0.5 border-l-4 border-sky-500/70 pl-3 py-1">
      <p className="font-display text-lg font-semibold tracking-tight text-foreground">
        {label}
      </p>
      <p className="text-[11px] text-muted-foreground">{sub}</p>
    </div>
  );
}

function PerformanceKpiStrip({
  forecast,
  channels,
}: {
  forecast: ForecastKpi[] | undefined;
  channels: ChannelFunnelRow[] | undefined;
}) {
  const findKpi = (name: string): ForecastKpi | undefined =>
    forecast?.find((k) => k.kpi_name.toLowerCase() === name.toLowerCase());

  const ni = findKpi("Net income ($)");
  const nim = findKpi("NIM %");
  const losses = findKpi("Losses / NCO ($)");
  const balances = findKpi("Balances / receivables ($)");
  const activeAccts = findKpi("Active accounts");
  const spend = findKpi("Purchase volume ($)");

  // NCO % = abs(Losses) / Balances * 100 (annualized when balances ≈ avg receivables).
  const ncoPct =
    losses && balances && balances.value_usd
      ? (Math.abs(losses.value_usd) / Math.abs(balances.value_usd)) * 100
      : null;
  const ncoPlanPct =
    losses && balances && balances.plan_usd
      ? (Math.abs(losses.plan_usd) / Math.abs(balances.plan_usd)) * 100
      : null;

  const newAcctSpend = (channels ?? []).reduce(
    (acc, c) => acc + (c.new_account_spend_usd || 0),
    0,
  );

  // Total accounts = Active / activation rate. Industry-standard ~85% activation
  // for credit-card portfolios; this is a derived display value, not a stored fact.
  const ACTIVATION_RATE = 0.85;
  const activeActual = activeAccts?.value_usd ?? 0;
  const activePlan = activeAccts?.plan_usd ?? 0;
  const totalActual = activeActual ? activeActual / ACTIVATION_RATE : 0;
  const totalPlan = activePlan ? activePlan / ACTIVATION_RATE : 0;
  const totalDelta =
    totalPlan ? ((totalActual - totalPlan) / Math.abs(totalPlan)) * 100 : 0;

  const balPerActive =
    balances && activeActual ? balances.value_usd / activeActual : 0;
  const balPerActivePlan =
    balances && activePlan ? balances.plan_usd / activePlan : 0;
  const balPerActiveDelta =
    balPerActivePlan
      ? ((balPerActive - balPerActivePlan) / Math.abs(balPerActivePlan)) * 100
      : 0;

  const spendPerActive =
    spend && activeActual ? spend.value_usd / activeActual : 0;
  const spendPerActivePlan =
    spend && activePlan ? spend.plan_usd / activePlan : 0;
  const spendPerActiveDelta =
    spendPerActivePlan
      ? ((spendPerActive - spendPerActivePlan) / Math.abs(spendPerActivePlan)) * 100
      : 0;

  const niDelta = ni ? ni.delta_pct : 0;
  const nimDelta = nim ? nim.delta_pct : 0;
  const ncoDelta =
    ncoPct !== null && ncoPlanPct !== null && ncoPlanPct !== 0
      ? ((ncoPct - ncoPlanPct) / Math.abs(ncoPlanPct)) * 100
      : 0;

  return (
    <div className="space-y-3">
      {/* Row 1 — Financial P&L summary (existing tiles) */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <KpiTile
          label="Net income (forecast)"
          value={ni ? formatUsdCompact(ni.forecast_usd ?? ni.value_usd) : "—"}
          plan={ni ? `Plan ${formatUsdCompact(ni.plan_usd)}` : ""}
          delta={ni ? `${niDelta >= 0 ? "+" : ""}${niDelta.toFixed(2)}% vs plan` : "—"}
          good={niDelta >= 0}
        />
        <KpiTile
          label="NIM %"
          value={nim ? `${nim.value_usd.toFixed(2)}%` : "—"}
          plan={nim ? `Plan ${nim.plan_usd.toFixed(2)}%` : ""}
          delta={nim ? `${nimDelta >= 0 ? "+" : ""}${nimDelta.toFixed(2)}% vs plan` : "—"}
          good={nimDelta >= 0}
        />
        <KpiTile
          label="NCO %"
          value={ncoPct !== null ? `${ncoPct.toFixed(2)}%` : "—"}
          plan={ncoPlanPct !== null ? `Plan ${ncoPlanPct.toFixed(2)}%` : ""}
          delta={ncoPct !== null ? `${ncoDelta >= 0 ? "+" : ""}${ncoDelta.toFixed(2)}% vs plan` : "—"}
          good={ncoDelta <= 0 /* lower NCO is better */}
        />
        <KpiTile
          label="New account spend"
          value={newAcctSpend ? formatUsdCompact(newAcctSpend) : "—"}
          plan="Acquisition $ (all channels)"
          delta=""
          good={null}
        />
      </div>

      {/* Row 2 — Portfolio scale + unit economics */}
      <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
        <KpiTile
          size="sm"
          label="Total accounts"
          value={totalActual ? formatCountCompact(totalActual) : "—"}
          plan={totalPlan ? `Plan ${formatCountCompact(totalPlan)}` : ""}
          delta={
            totalPlan
              ? `${totalDelta >= 0 ? "+" : ""}${totalDelta.toFixed(2)}% vs plan`
              : ""
          }
          good={totalDelta >= 0}
        />
        <KpiTile
          size="sm"
          label="Active accounts"
          value={activeActual ? formatCountCompact(activeActual) : "—"}
          plan={activePlan ? `Plan ${formatCountCompact(activePlan)}` : ""}
          delta={
            activeAccts
              ? `${activeAccts.delta_pct >= 0 ? "+" : ""}${activeAccts.delta_pct.toFixed(2)}% vs plan`
              : ""
          }
          good={activeAccts ? activeAccts.delta_pct >= 0 : null}
        />
        <KpiTile
          size="sm"
          label="Receivables"
          value={balances ? formatUsdCompact(balances.value_usd) : "—"}
          plan={balances ? `Plan ${formatUsdCompact(balances.plan_usd)}` : ""}
          delta={
            balances
              ? `${balances.delta_pct >= 0 ? "+" : ""}${balances.delta_pct.toFixed(2)}% vs plan`
              : ""
          }
          good={balances ? balances.delta_pct >= 0 : null}
        />
        <KpiTile
          size="sm"
          label="Spend"
          value={spend ? formatUsdCompact(spend.value_usd) : "—"}
          plan={spend ? `Plan ${formatUsdCompact(spend.plan_usd)}` : ""}
          delta={
            spend
              ? `${spend.delta_pct >= 0 ? "+" : ""}${spend.delta_pct.toFixed(2)}% vs plan`
              : ""
          }
          good={spend ? spend.delta_pct >= 0 : null}
        />
        <KpiTile
          size="sm"
          label="Balance / active"
          value={balPerActive ? `$${Math.round(balPerActive).toLocaleString()}` : "—"}
          plan={
            balPerActivePlan
              ? `Plan $${Math.round(balPerActivePlan).toLocaleString()}`
              : ""
          }
          delta={
            balPerActivePlan
              ? `${balPerActiveDelta >= 0 ? "+" : ""}${balPerActiveDelta.toFixed(2)}% vs plan`
              : ""
          }
          good={balPerActiveDelta >= 0}
        />
        <KpiTile
          size="sm"
          label="Spend / active"
          value={spendPerActive ? `$${Math.round(spendPerActive).toLocaleString()}` : "—"}
          plan={
            spendPerActivePlan
              ? `Plan $${Math.round(spendPerActivePlan).toLocaleString()}`
              : ""
          }
          delta={
            spendPerActivePlan
              ? `${spendPerActiveDelta >= 0 ? "+" : ""}${spendPerActiveDelta.toFixed(2)}% vs plan`
              : ""
          }
          good={spendPerActiveDelta >= 0}
        />
      </div>
    </div>
  );
}

function formatCountCompact(n: number): string {
  const abs = Math.abs(n);
  if (abs >= 1e9) return `${(n / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${(n / 1e6).toFixed(1)}M`;
  if (abs >= 1e3) return `${(n / 1e3).toFixed(0)}K`;
  return n.toLocaleString();
}

function KpiTile({
  label,
  value,
  plan,
  delta,
  good,
  size = "md",
}: {
  label: string;
  value: string;
  plan: string;
  delta: string;
  good: boolean | null;
  size?: "sm" | "md";
}) {
  const compact = size === "sm";
  return (
    <div
      className={cn(
        "rounded-lg border border-border/90 bg-card/55 shadow-sm ring-1 ring-white/[0.03]",
        compact ? "p-2.5" : "p-3",
      )}
    >
      <p
        className={cn(
          "font-medium uppercase tracking-wide text-muted-foreground",
          compact ? "text-[9px]" : "text-[10px]",
        )}
      >
        {label}
      </p>
      <p
        className={cn(
          "mt-1 font-display font-bold tabular-nums tracking-tight",
          compact ? "text-base" : "text-xl",
        )}
      >
        {value}
      </p>
      {delta && (
        <p
          className={cn(
            "tabular-nums font-semibold",
            compact ? "mt-0.5 text-[10px]" : "mt-1 text-[11px]",
            good === null && "text-muted-foreground",
            good === true && "text-emerald-700 dark:text-emerald-400",
            good === false && "text-amber-700 dark:text-amber-300",
          )}
        >
          {delta}
        </p>
      )}
      {plan && (
        <p
          className={cn(
            "text-muted-foreground",
            compact ? "mt-0.5 text-[9px]" : "mt-0.5 text-[10px]",
          )}
        >
          {plan}
        </p>
      )}
    </div>
  );
}

function StatusPill({ status }: { status: "on_track" | "soft" | "critical" }) {
  if (status === "on_track") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:text-emerald-300">
        <TrendingUp className="h-3 w-3" /> On track
      </span>
    );
  }
  if (status === "soft") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-xs font-medium text-amber-700 dark:text-amber-200">
        <TrendingDown className="h-3 w-3" /> Soft vs plan
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-red-500/40 bg-red-500/10 px-2 py-0.5 text-xs font-medium text-red-700 dark:text-red-300">
      <AlertTriangle className="h-3 w-3" /> Critical
    </span>
  );
}

/**
 * Inline 6-month sparkline for the vs Key Assumptions table.
 *
 * Renders the monthly actuals as a line, with a dashed reference line at the locked
 * (assumed) plan value. Color is keyed off the variance sign so the reader sees
 * "above or below plan?" at a glance — the same question the user asked during the
 * call ("is interchange above or below? Are new accounts above or below?").
 */
function BridgeSparkline({
  trend,
  assumed,
  variancePct,
}: {
  trend: MonthlyTrendPoint[];
  assumed: number;
  variancePct: number;
}) {
  if (!trend || trend.length === 0) {
    return <span className="text-[10px] text-muted-foreground">—</span>;
  }

  const W = 132;
  const H = 40;
  const PAD_X = 4;
  const PAD_Y = 6;

  // Y-domain spans the actuals AND the locked baseline so the dashed line is always visible
  const values = [...trend.map((p) => p.actual_value), assumed];
  const minV = Math.min(...values);
  const maxV = Math.max(...values);
  const span = maxV - minV || 1;
  // 8% top/bottom breathing room
  const lo = minV - span * 0.08;
  const hi = maxV + span * 0.08;
  const range = hi - lo || 1;

  const xFor = (i: number) =>
    PAD_X + (i / Math.max(1, trend.length - 1)) * (W - 2 * PAD_X);
  const yFor = (v: number) => PAD_Y + (1 - (v - lo) / range) * (H - 2 * PAD_Y);

  const yLocked = yFor(assumed);
  const points = trend.map((p, i) => `${xFor(i)},${yFor(p.actual_value)}`).join(" ");
  const lastIdx = trend.length - 1;
  const lastX = xFor(lastIdx);
  const lastY = yFor(trend[lastIdx].actual_value);

  // Color the actual line by the variance sign — green when actual is above plan,
  // amber when below. (Some metrics flip this — e.g. losses above plan is bad —
  // but visually "above the dashed line in green" still reads as "above plan".)
  const aboveLocked = trend[lastIdx].actual_value >= assumed;
  const lineClass = aboveLocked
    ? "stroke-emerald-700 dark:stroke-emerald-400"
    : "stroke-amber-700 dark:stroke-amber-300";
  const dotClass = aboveLocked
    ? "fill-emerald-700 dark:fill-emerald-400"
    : "fill-amber-700 dark:fill-amber-300";

  // Above/below summary chip — answers the speaker's "is interchange above or below?" prompt
  const summary = `${variancePct >= 0 ? "+" : ""}${variancePct.toFixed(1)}% vs locked`;

  return (
    <div className="flex flex-col gap-0.5">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        width={W}
        height={H}
        className="block"
        role="img"
        aria-label={`6-month trend, ${summary}`}
      >
        {/* Locked-plan reference line */}
        <line
          x1={PAD_X}
          y1={yLocked}
          x2={W - PAD_X}
          y2={yLocked}
          className="stroke-muted-foreground/60"
          strokeWidth={1}
          strokeDasharray="3 3"
        />
        {/* Actual trajectory */}
        <polyline
          fill="none"
          strokeWidth={1.6}
          className={lineClass}
          points={points}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {/* Last-month emphasis dot */}
        <circle cx={lastX} cy={lastY} r={2.6} className={dotClass} />
      </svg>
      <div className="flex justify-between text-[9px] text-muted-foreground/80 px-0.5">
        <span>{trend[0]?.month_label}</span>
        <span>{trend[lastIdx]?.month_label}</span>
      </div>
    </div>
  );
}
