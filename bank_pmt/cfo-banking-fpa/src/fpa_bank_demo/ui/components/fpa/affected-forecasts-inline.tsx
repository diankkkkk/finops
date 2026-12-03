import { useQuery } from "@tanstack/react-query";
import { Brain, ExternalLink } from "lucide-react";
import { fpaApi, type ForecastKpi } from "@/lib/fpa-api";
import { useAppMode } from "@/lib/app-mode-context";
import { WORKSPACE_HOST } from "@/lib/genie";
import { kpisForAssumption } from "@/lib/model-routing";
import { ENDPOINT_TO_MODEL, parseModelEndpoint } from "@/lib/model-endpoint-style";
import { formatForecastTriple } from "@/lib/fpa-format";
import { cn } from "@/lib/utils";

/**
 * Compact "affected forecasts" mini-panel rendered inside an AssumptionCard so the
 * user can see the relevant forecast KPIs right next to the slider — no scroll to
 * the top panel needed.
 *
 * Behaves like a filtered subset of ForecastOutputPanel:
 *   - looks up which KPIs this assumption's metric_name routes to (via model-routing.ts)
 *   - reads forecast_outputs from the same React Query cache the main panel uses
 *   - shows just those 1-9 affected KPIs with the per-row model pill + delta %
 *   - in Live UC, also surfaces the scenario-recomputed value when a slider is active
 */

export function AffectedForecastsInline({
  metricName,
  scenarioActive = false,
}: {
  metricName: string;
  /** Show "Scenario active" label when an override is in flight for this card. */
  scenarioActive?: boolean;
}) {
  const { mode } = useAppMode();
  const affected = kpisForAssumption(metricName);
  const q = useQuery({
    queryKey: ["fpa", "forecast_outputs"],
    queryFn: () => fpaApi.forecastOutputs(),
  });
  const scenarioQ = useQuery<ForecastKpi[]>({
    queryKey: ["fpa", "forecast_outputs_scenario"],
    queryFn: () => Promise.resolve([] as ForecastKpi[]),
    enabled: false,
  });

  if (affected.size === 0) {
    return (
      <div className="rounded-lg border border-dashed border-border/70 bg-muted/30 px-3 py-2 text-[11px] text-muted-foreground">
        No forecast KPIs are routed to this driver in the current model mapping.
      </div>
    );
  }
  if (q.isLoading) {
    return (
      <div className="rounded-lg border border-border/70 bg-card/40 px-3 py-2 text-[11px] text-muted-foreground">
        Loading affected forecasts…
      </div>
    );
  }
  if (!q.data?.length) return null;

  const rows = q.data.filter((k) => affected.has(k.kpi_name));
  const scenarioRows = scenarioQ.data;
  const scenarioByName = new Map<string, ForecastKpi>();
  if (scenarioActive && Array.isArray(scenarioRows)) {
    for (const r of scenarioRows) scenarioByName.set(r.kpi_name, r);
  }

  return (
    <div className="rounded-lg border border-sky-500/30 bg-sky-500/[0.04] px-3 py-2.5 shadow-sm">
      <div className="flex items-center justify-between gap-2 mb-1.5">
        <p className="text-[10px] font-semibold uppercase tracking-wider text-sky-700 dark:text-sky-300">
          Affected forecast outputs
        </p>
        <p className="text-[9.5px] text-muted-foreground">
          {rows.length} KPI{rows.length === 1 ? "" : "s"}
          {scenarioActive ? " · scenario-adjusted" : ""}
        </p>
      </div>
      <ul className="flex flex-col divide-y divide-border/40">
        {rows.map((k) => {
          // Prefer scenario-adjusted row when an override is active on this card.
          const live = scenarioByName.get(k.kpi_name) ?? k;
          const fc = live.forecast_usd ?? live.value_usd;
          const endpoint = mode === "live" ? parseModelEndpoint(live.variance_why) : null;
          const modelMeta = endpoint ? ENDPOINT_TO_MODEL[endpoint] : null;
          return (
            <li key={k.kpi_name} className="flex items-center justify-between gap-3 py-1.5">
              <div className="min-w-0 flex items-center gap-1.5 flex-wrap">
                {modelMeta && (
                  <a
                    href={`${WORKSPACE_HOST}/ml/endpoints/${endpoint}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className={cn(
                      "inline-flex items-center gap-0.5 rounded-full border px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider transition-colors",
                      modelMeta.chipClass,
                    )}
                    title={`Predicted by ${modelMeta.model} — click to open the ${endpoint} serving endpoint`}
                  >
                    <Brain className="h-2.5 w-2.5" />
                    {modelMeta.label}
                    <ExternalLink className="h-2 w-2 opacity-70" />
                  </a>
                )}
                <span className="text-[12px] font-medium leading-tight truncate">{k.kpi_name}</span>
              </div>
              <div className="flex items-center gap-2 shrink-0 tabular-nums">
                <span className="text-[10.5px] text-muted-foreground">
                  {formatForecastTriple(k.kpi_name, live.value_usd, fc, live.plan_usd)}
                </span>
                <span
                  className={cn(
                    "text-[11px] font-semibold",
                    live.delta_pct >= 0
                      ? "text-emerald-700 dark:text-emerald-400"
                      : "text-amber-700 dark:text-amber-300",
                  )}
                >
                  {live.delta_pct >= 0 ? "+" : ""}
                  {live.delta_pct.toFixed(2)}%
                </span>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
