/** FP&A REST client — `/api` prefix is configured by the apx backend. */

import { readAppModeUnsafe } from "@/lib/app-mode-context";

const viteBase = import.meta.env.BASE_URL.replace(/\/$/, "") || "";
const API_BASE = `${viteBase}/api`;

async function jsonFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const mode = readAppModeUnsafe(); // Fix #32 — demo/live toggle
  const res = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-FPA-Mode": mode,
      ...init?.headers,
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || res.statusText);
  }
  return res.json() as Promise<T>;
}

export type ContributorTeam = "Marketing" | "Treasury" | "Product" | "FP&A" | "Risk";
export type AssumptionCategory = "Macro" | "Treasury" | "Portfolio" | "Loss" | "Marketing";

export interface Assumption {
  id: string;
  lob: string;
  metric_name: string;
  category: AssumptionCategory;
  period_label: string;
  value_num: number;
  unit: string;
  rationale: string;
  submitted_by: string;
  contributor_team: ContributorTeam;
  submitted_at: string;
  locked: boolean;
  locked_at: string | null;
  locked_by: string | null;
  plan_value_num?: number | null;
  forecast_value_num?: number | null;
  variance_why_plan?: string | null;
  variance_why_forecast?: string | null;
  ai_recommended_action?: string | null;
}

export interface DashboardSummary {
  assumption_total: number;
  assumptions_open: number;
  assumptions_locked: number;
  metrics_on_track: number;
  metrics_soft: number;
  metrics_critical: number;
}

export interface PerformanceMetric {
  lob: string;
  metric_name: string;
  period_label: string;
  forecast_value: number;
  actual_value: number;
  unit: string;
  variance_pct: number;
  velocity_note: string;
  status: "on_track" | "soft" | "critical";
  downstream_impacts: string[];
  recommended_action?: string;
  ai_recommendation?: string;
}

export interface AssumptionCreate {
  lob: string;
  metric_name: string;
  category: AssumptionCategory;
  period_label: string;
  value_num: number;
  unit: string;
  rationale: string;
  submitted_by: string;
  contributor_team: ContributorTeam;
}

export interface ForecastKpi {
  kpi_name: string;
  display_order: number;
  value_usd: number;
  plan_usd: number;
  delta_pct: number;
  as_of_date: string;
  forecast_usd?: number;
  variance_why?: string;
}

export interface PnlLine {
  lob: string;
  line_item: string;
  /** Rare: some proxies serialize snake_case to camelCase */
  lineItem?: string;
  period_label: string;
  actual_usd: number;
  plan_usd: number;
  variance_pct: number;
  display_order: number;
  forecast_usd?: number;
  ai_insight_why?: string;
  kind?: "row" | "section_header" | "subtotal";
  plan_annual_usd?: number;
}

export interface MonthlyTrendPoint {
  month_label: string;
  actual_value: number;
}

export interface KeyAssumptionBridge {
  lob: string;
  category: AssumptionCategory;
  metric_name: string;
  assumed_value: number;
  actual_value: number;
  unit: string;
  variance_pct: number;
  ni_impact_usd: number;
  period_label: string;
  variance_comment?: string;
  recommended_action?: string;
  ai_recommendation?: string;
  monthly_trend?: MonthlyTrendPoint[];
}

export interface ChannelFunnelRow {
  week_start: string;
  channel: string;
  applications: number;
  booked_accounts: number;
  active_accounts: number;
  new_account_spend_usd: number;
  cpa_plan_usd: number;
  cpa_actual_usd: number;
  app_to_book_pct: number;
  book_to_active_pct: number;
}

export interface ChannelAlert {
  severity: "critical" | "warning" | "watch";
  title: string;
  body: string;
  recommended_action: string;
  sort_order: number;
  channel?: string;
  rule_id?: string;
  rule_threshold?: string;
}

export const fpaApi = {
  summary: () => jsonFetch<DashboardSummary>("/fpa/summary"),
  listAssumptions: (params?: {
    lob?: string;
    locked?: boolean;
    category?: AssumptionCategory;
  }) => {
    const q = new URLSearchParams();
    if (params?.lob) q.set("lob", params.lob);
    if (params?.locked !== undefined) q.set("locked", String(params.locked));
    if (params?.category) q.set("category", params.category);
    const qs = q.toString();
    return jsonFetch<Assumption[]>(`/fpa/assumptions${qs ? `?${qs}` : ""}`);
  },
  createAssumption: (body: AssumptionCreate) =>
    jsonFetch<Assumption>("/fpa/assumptions", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  lockAssumption: (id: string, actor_name: string) =>
    jsonFetch<Assumption>(`/fpa/assumptions/${id}/lock`, {
      method: "POST",
      body: JSON.stringify({ actor_name }),
    }),
  unlockAssumption: async (id: string) => {
    const url = `${API_BASE}/fpa/assumptions/${id}/unlock`;
    const res = await fetch(url, { method: "POST" });
    if (!res.ok) throw new Error(await res.text());
    return res.json() as Promise<Assumption>;
  },
  listPerformance: (lob?: string) => {
    const q = lob ? `?lob=${encodeURIComponent(lob)}` : "";
    return jsonFetch<PerformanceMetric[]>(`/fpa/performance${q}`);
  },
  forecastOutputs: () => jsonFetch<ForecastKpi[]>("/fpa/forecast_outputs"),
  /** Slider-driven scenario recompute. Pass {assumption_id: new_value} map. */
  recomputeForecast: (overrides: Record<string, number>) =>
    jsonFetch<ForecastKpi[]>("/fpa/forecast/recompute", {
      method: "POST",
      body: JSON.stringify({ overrides }),
    }),
  pnlLines: async (lob?: string): Promise<PnlLine[]> => {
    const q = lob ? `?lob=${encodeURIComponent(lob)}` : "";
    const raw = await jsonFetch<unknown>(`/fpa/pnl_lines${q}`);
    let rows: PnlLine[] = [];
    if (Array.isArray(raw)) rows = raw as PnlLine[];
    else if (
      raw &&
      typeof raw === "object" &&
      Array.isArray((raw as { data?: unknown }).data)
    ) {
      rows = (raw as { data: PnlLine[] }).data;
    }
    return rows.map((r) => ({
      ...r,
      line_item: r.line_item ?? r.lineItem ?? "",
      display_order:
        typeof r.display_order === "string"
          ? Number(r.display_order)
          : r.display_order,
      forecast_usd: r.forecast_usd ?? r.plan_usd,
      ai_insight_why: r.ai_insight_why ?? "",
      kind: r.kind ?? "row",
      plan_annual_usd:
        typeof r.plan_annual_usd === "number" && Number.isFinite(r.plan_annual_usd)
          ? r.plan_annual_usd
          : 0,
    }));
  },
  keyAssumptionBridge: (lob?: string) => {
    const q = lob ? `?lob=${encodeURIComponent(lob)}` : "";
    return jsonFetch<KeyAssumptionBridge[]>(`/fpa/key_assumption_bridge${q}`);
  },
  channelFunnel: () => jsonFetch<ChannelFunnelRow[]>("/fpa/channel_funnel"),
  channelAlerts: () => jsonFetch<ChannelAlert[]>("/fpa/channel_alerts"),
};
