import { useQuery } from "@tanstack/react-query";
import { Brain, ExternalLink, Loader2, RotateCcw, Sparkles, TrendingDown, TrendingUp } from "lucide-react";
import { useMemo } from "react";
import { fpaApi, type ForecastKpi } from "@/lib/fpa-api";
import { useAppMode } from "@/lib/app-mode-context";
import { WORKSPACE_HOST } from "@/lib/genie";
import { formatForecastTriple } from "@/lib/fpa-format";
import {
  ENDPOINT_TO_MODEL,
  parseModelEndpoint,
  type ModelMeta,
} from "@/lib/model-endpoint-style";
import { cn } from "@/lib/utils";

type ForecastWhyResponse = {
  insights: Record<string, string>;
  model: string;
  latency_ms: number;
  source: "fmapi" | "fallback";
};

export function ForecastOutputPanel({
  scenarioActive = false,
  overrideCount = 0,
  onResetScenario,
  hoveredKpis,
  activeKpis,
}: {
  scenarioActive?: boolean;
  overrideCount?: number;
  onResetScenario?: () => void;
  /** KPIs that the currently-hovered assumption card would move (preview). */
  hoveredKpis?: Set<string>;
  /** KPIs moved by the most recently dragged slider (active). */
  activeKpis?: Set<string>;
} = {}) {
  // ALL HOOKS MUST BE CALLED UNCONDITIONALLY — early returns below come AFTER
  // every hook. Don't reorder these without preserving that invariant
  // (React error #310 = "rendered more hooks than during previous render").
  const q = useQuery({
    queryKey: ["fpa", "forecast_outputs"],
    queryFn: () => fpaApi.forecastOutputs(),
  });

  // Scenario-mode payload populated by the recompute mutation in the parent page.
  const scenarioQ = useQuery<ForecastKpi[]>({
    queryKey: ["fpa", "forecast_outputs_scenario"],
    queryFn: () => Promise.resolve([] as ForecastKpi[]),
    enabled: false,
  });

  const { mode } = useAppMode();
  const scenarioRows = scenarioQ.data;
  const useScenario = scenarioActive && Array.isArray(scenarioRows) && scenarioRows.length > 0;
  // `display` may be undefined on first render — every downstream hook handles that.
  const display: ForecastKpi[] = useScenario
    ? (scenarioRows as ForecastKpi[])
    : (q.data ?? []);

  // Highlight tiers (rendered as background tints — never filtered):
  //   active  → KPIs the pinned/last-touched slider moves (strong sky tint)
  //   hover   → KPIs the assumption under the cursor would move (light sky tint)
  // All 12 rows always render so context isn't lost when scrolling.
  const activeSet = activeKpis ?? new Set<string>();
  const hoverSet = hoveredKpis ?? new Set<string>();

  // Live UC: batch-fetch LLM-generated variance commentary for every visible KPI.
  // One FMAPI call per page mount (cached by the row signature), shown in place of
  // the seed `variance_why`. Demo mode keeps the deterministic seed text.
  const rowSig = useMemo(
    () => display.map((k) => `${k.kpi_name}:${k.value_usd}:${k.plan_usd}:${k.delta_pct.toFixed(2)}`).join("|"),
    [display],
  );
  const whyQ = useQuery<ForecastWhyResponse>({
    queryKey: ["fpa", "forecast_why", rowSig],
    queryFn: async () => {
      const res = await fetch("/api/fpa/ai/forecast-why", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          rows: display.map((k) => ({
            kpi_name: k.kpi_name,
            value_usd: k.value_usd,
            plan_usd: k.plan_usd,
            forecast_usd: k.forecast_usd ?? k.value_usd,
            delta_pct: k.delta_pct,
            fallback_why: k.variance_why ?? "",
          })),
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return (await res.json()) as ForecastWhyResponse;
    },
    enabled: mode === "live" && display.length > 0,
    staleTime: 10 * 60 * 1000,
    refetchOnWindowFocus: false,
  });
  const llmInsights = whyQ.data?.insights ?? {};
  const llmActive = mode === "live" && whyQ.data?.source === "fmapi";
  const llmLoading = mode === "live" && whyQ.isLoading;

  // Distinct models referenced by the current rows — rendered as a single legend
  // strip at the top of the panel in Live UC mode. Order follows first appearance.
  const distinctModels = useMemo(() => {
    if (mode !== "live") return [] as { endpoint: string; meta: ModelMeta }[];
    const seen = new Set<string>();
    const out: { endpoint: string; meta: ModelMeta }[] = [];
    for (const k of display) {
      const ep = parseModelEndpoint(k.variance_why);
      if (ep && ENDPOINT_TO_MODEL[ep] && !seen.has(ep)) {
        seen.add(ep);
        out.push({ endpoint: ep, meta: ENDPOINT_TO_MODEL[ep] });
      }
    }
    return out;
  }, [display, mode]);

  // Early returns now happen AFTER every hook above has been called.
  if (q.isLoading) {
    return (
      <div className="rounded-xl border border-border/80 bg-card/40 p-4 text-sm text-muted-foreground">
        Loading forecast outputs…
      </div>
    );
  }
  if (q.isError || !q.data?.length) {
    return (
      <div className="rounded-xl border border-dashed border-border/90 p-4 text-sm text-muted-foreground">
        Forecast outputs unavailable.
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-border/90 bg-card/55 overflow-hidden shadow-md ring-1 ring-white/[0.04] dark:shadow-black/30">
      <div className="border-b border-border/70 bg-gradient-to-r from-amber-500/12 via-transparent to-sky-500/10 px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-display text-sm font-semibold">Forecast outputs</p>
            {llmActive && (
              <span
                className="inline-flex items-center gap-1 rounded-full border border-fuchsia-500/35 bg-fuchsia-500/10 px-2 py-0.5 text-[9.5px] font-semibold uppercase tracking-wider text-fuchsia-800 dark:text-fuchsia-200"
                title={`Variance commentary generated by FMAPI ${whyQ.data?.model ?? ""} (${whyQ.data?.latency_ms ?? 0}ms)`}
              >
                <Sparkles className="h-3 w-3" />
                why via FMAPI
              </span>
            )}
            {llmLoading && (
              <span className="inline-flex items-center gap-1 rounded-full border border-fuchsia-500/25 bg-fuchsia-500/[0.06] px-2 py-0.5 text-[9.5px] font-medium uppercase tracking-wider text-fuchsia-700 dark:text-fuchsia-300">
                <Loader2 className="h-3 w-3 animate-spin" />
                generating why…
              </span>
            )}
          </div>
          {useScenario && (
            <span className="inline-flex items-center gap-1 rounded-full border border-sky-500/40 bg-sky-500/15 px-2 py-0.5 text-[10px] font-medium text-sky-700 dark:text-sky-200">
              Scenario active — {overrideCount} override{overrideCount === 1 ? "" : "s"}
            </span>
          )}
        </div>
        <p className="text-xs text-muted-foreground mt-0.5">
          Actual vs rolling <strong className="text-foreground font-medium">forecast</strong> vs annual{" "}
          <strong className="text-foreground font-medium">plan</strong> — with variance context
        </p>
        {distinctModels.length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <span className="text-[9px] font-semibold uppercase tracking-wider text-muted-foreground">
              Models
            </span>
            {distinctModels.map(({ endpoint, meta }) => (
              <a
                key={endpoint}
                href={`${WORKSPACE_HOST}/ml/endpoints/${endpoint}`}
                target="_blank"
                rel="noopener noreferrer"
                className={cn(
                  "inline-flex items-center gap-1 rounded-full border px-1.5 py-0.5 text-[9.5px] font-semibold uppercase tracking-wider transition-colors",
                  meta.chipClass,
                )}
                title={`Predicted by ${meta.model} — click to open the ${endpoint} serving endpoint`}
              >
                <Brain className="h-2.5 w-2.5" />
                {meta.short}
                <ExternalLink className="h-2 w-2 opacity-70" />
              </a>
            ))}
          </div>
        )}
        {useScenario && onResetScenario && (
          <button
            type="button"
            onClick={onResetScenario}
            className="mt-2 inline-flex items-center gap-1 rounded-md border border-border/70 bg-secondary/40 px-2 py-0.5 text-[11px] text-muted-foreground hover:text-foreground"
          >
            <RotateCcw className="h-3 w-3" />
            Reset to baseline
          </button>
        )}
      </div>
      <ul className="divide-y divide-border/60">
        {display.map((k) => {
          const fc = k.forecast_usd ?? k.value_usd;
          const endpoint = mode === "live" ? parseModelEndpoint(k.variance_why) : null;
          const modelMeta = endpoint ? ENDPOINT_TO_MODEL[endpoint] : null;
          const isActive = activeSet.has(k.kpi_name);
          const isHovered = hoverSet.has(k.kpi_name);
          return (
            <li
              key={k.kpi_name}
              className={cn(
                "px-4 py-3 flex flex-col gap-1.5 transition-colors",
                isActive &&
                  "bg-sky-500/[0.10] border-l-2 border-l-sky-500/70 -ml-[2px] pl-[14px]",
                !isActive && isHovered &&
                  "bg-sky-500/[0.05] border-l-2 border-l-sky-500/30 -ml-[2px] pl-[14px]",
              )}
              title={
                isActive
                  ? "Moved by the last-touched slider"
                  : isHovered
                    ? "Would be moved if you drag this assumption"
                    : undefined
              }
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    {modelMeta && (
                      <a
                        href={`${WORKSPACE_HOST}/ml/endpoints/${endpoint}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className={cn(
                          "inline-flex h-5 w-5 items-center justify-center rounded-full border transition-colors",
                          modelMeta.chipClass,
                        )}
                        title={`${modelMeta.label} — predicted by ${modelMeta.model}. Click to open the ${endpoint} serving endpoint.`}
                        aria-label={modelMeta.label}
                      >
                        <Brain className="h-3 w-3" />
                      </a>
                    )}
                    <p className="text-sm font-medium leading-snug">{k.kpi_name}</p>
                  </div>
                  <p className="text-[11px] text-muted-foreground mt-0.5 tabular-nums leading-relaxed">
                    {formatForecastTriple(k.kpi_name, k.value_usd, fc, k.plan_usd)}
                  </p>
                </div>
                <span
                  className={cn(
                    "inline-flex items-center gap-0.5 shrink-0 text-xs font-semibold tabular-nums",
                    k.delta_pct >= 0
                      ? "text-emerald-700 dark:text-emerald-400"
                      : "text-amber-700 dark:text-amber-300",
                  )}
                >
                  {k.delta_pct >= 0 ? (
                    <TrendingUp className="h-3.5 w-3.5" />
                  ) : (
                    <TrendingDown className="h-3.5 w-3.5" />
                  )}
                  {k.delta_pct >= 0 ? "+" : ""}
                  {k.delta_pct.toFixed(2)}%
                </span>
              </div>
              {(() => {
                // In Live UC, prefer the LLM-generated commentary; fall back to the
                // seed text if the FMAPI call is still in flight or failed.
                const llmText = llmInsights[k.kpi_name];
                const text = llmText && llmText.trim() ? llmText : k.variance_why;
                if (!text) return null;
                return (
                  <p className="text-[11px] leading-relaxed text-sky-800 dark:text-sky-200/85 border-l-2 border-sky-500/40 pl-2">
                    <span className="font-medium text-sky-700 dark:text-sky-300/90">Why: </span>
                    {text}
                  </p>
                );
              })()}
            </li>
          );
        })}
      </ul>
      {useScenario && (
        <p className="text-[10px] text-sky-700 dark:text-sky-300/80 px-4 py-2 border-t border-border/60">
          Scenario-adjusted (linear sensitivity, demo)
        </p>
      )}
    </div>
  );
}
