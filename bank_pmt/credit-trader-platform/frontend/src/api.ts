export type Persona = "head_of_credit" | "credit_trader" | "credit_sales";

export interface Rfq {
  id: number;
  rfq_id: string;
  trade_date: string;
  client_id: number | null;
  dealer_id: number | null;
  cusip: string;
  security_name: string;
  side: "buy" | "sell";
  notional: number;
  quoted_spread_bps: number;
  status: "won" | "lost" | "passed" | "pending";
  trader_name: string;
  product_category: string;
  venue: string;
  rating_bucket: string;
  sector: string;
  client_name: string;
  dealer_name: string;
  vs_market_bps: number | null;
  pnl_dollars: number;
  winning_spread_bps: number | null;
}

export interface Trade {
  id: number;
  rfq_id_fk: number;
  trade_date: string;
  cusip: string;
  side: string;
  notional: number;
  exec_spread_bps: number;
  pnl_bps: number;
}

export interface Tile {
  key?: string;
  label: string;
  value: string | number;
  change_pct?: number;
  change_value?: number;
  change_unit?: "%" | "bps";
  series?: number[];
  lower_is_better?: boolean;
}

export interface DrilldownPoint {
  day: string;
  value: number | null;
}

export interface DrilldownBucket {
  bucket: string;
  value: number | null;
}

export interface DrilldownResponse {
  kpi: string;
  unit: string;
  series: DrilldownPoint[];
  by_sector: DrilldownBucket[];
  by_venue: DrilldownBucket[];
  by_rating: DrilldownBucket[];
}

export interface Briefing {
  id: number;
  persona: Persona;
  briefing_date: string;
  headline: string;
  body: string;
  generated_at: string;
}

export interface Citation {
  id: number;
  source: string;
  ref_id: string;
  snippet: string;
  venue?: string | null;
}

async function getJSON<T>(url: string): Promise<T> {
  const r = await fetch(url, { headers: { Accept: "application/json" } });
  if (!r.ok) throw new Error(`${url} → ${r.status}`);
  return r.json() as Promise<T>;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export type ChatModel = "genie" | "claude" | "openai";

export const MODEL_OPTIONS: { id: ChatModel; label: string }[] = [
  { id: "genie", label: "Genie Space" },
  { id: "claude", label: "Claude" },
  { id: "openai", label: "OpenAI" },
];

export interface TimeToClosePoint {
  day: string;
  avg_minutes: number;
  n: number;
}

export interface HitRatioPoint {
  day: string;
  hit_ratio: number;
  n: number;
  won: number;
  lost: number;
}

export interface NetPosition {
  axe: string;
  net_position_mm: number;
  trades: number;
}

export interface NetPositionDetail {
  axe: string;
  bond_name: string;
  sector: string;
  rating_bucket: string;
  bought_mm: number;
  sold_mm: number;
  net_mm: number;
  side: "long" | "short";
  fills: number;
  avg_spread_bps: number;
  suggested_action: string;
  basis: string;
  effective: string;
}

export interface AxeSold {
  axe: string;
  notional_mm: number;
  trades: number;
  pct_sold: number;
}

export interface AxeRecommendation {
  axe: string;
  bond_name: string;
  sector: string;
  rating_bucket: string;
  current_spread_bps: number;
  suggested_spread_bps: number;
  tighten_bps: number;
  lost_count: number;
  total_count: number;
  competitor_avg_bps: number;
  basis: string;
  effective: string;
}

export interface DealerPnlPoint {
  dealer: string;
  [venue: string]: string | number;
}

export interface DealerPnlResponse {
  venues: string[];
  series: DealerPnlPoint[];
}

export interface ActiveAlert {
  kind:
    | "pending"
    | "lost"
    | "quiet"
    | "vs_market"
    | "underperforming"
    | "narrow_loss"
    | "concentration";
  severity: "high" | "medium" | "low";
  title: string;
  detail: string;
  rfq_id: string | null;
  details?: { label: string; value: string }[];
}

export interface VenueKpis {
  venue: string;
  days: number;
  rfq_count: number;
  notional_mm: number;
  win_rate_pct: number;
  hit_ratio_pct: number;
  avg_spread_bps: number;
  pnl_k: number;
  top_dealer: string | null;
  top_dealer_notional_mm: number;
  top_sector: string | null;
}

export interface ScatterPoint {
  x: number;
  y: number;
  status: "won" | "lost" | "passed" | "pending";
  notional: number;
  label: string;
}

export interface DatabricksLink {
  label: string;
  detail: string;
  url: string;
}

export const api = {
  chat: (req: {
    message: string;
    persona: Persona;
    history: ChatMessage[];
    model?: ChatModel;
  }) => {
    return fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(req),
    }).then(async (r) => {
      if (!r.ok) throw new Error(`/api/chat → ${r.status}`);
      return (await r.json()) as { answer: string };
    });
  },
  rfqs: (
    limit = 200,
    persona?: Persona,
    filters: Record<string, string> = {}
  ) => {
    const qs = new URLSearchParams({ limit: String(limit), ...filters });
    if (persona) qs.set("persona", persona);
    return getJSON<{ count: number; rfqs: Rfq[] }>(`/api/rfqs?${qs}`);
  },
  trades: (rfq_id?: number) => {
    const qs = new URLSearchParams();
    if (rfq_id != null) qs.set("rfq_id", String(rfq_id));
    return getJSON<{ trades: Trade[] }>(`/api/trades?${qs}`);
  },
  metrics: (persona: Persona) =>
    getJSON<{ persona: Persona; tiles: Tile[] }>(`/api/metrics/${persona}`),
  briefing: (persona: Persona) =>
    getJSON<Briefing>(`/api/briefing/${persona}`),
  citations: () => getJSON<{ citations: Citation[] }>(`/api/citations`),
  trace: () =>
    getJSON<{ trace: Array<{ step: number; tool: string; args: any; summary: string }> }>(
      `/api/trace`
    ),
  hitRatioTrend: (days = 30, persona?: Persona) =>
    getJSON<{ series: HitRatioPoint[] }>(
      `/api/charts/hit-ratio-trend?days=${days}${persona ? `&persona=${persona}` : ""}`
    ),
  timeToCloseTrend: (days = 30, persona?: Persona) =>
    getJSON<{ series: TimeToClosePoint[] }>(
      `/api/charts/time-to-close-trend?days=${days}${persona ? `&persona=${persona}` : ""}`
    ),
  topDealersPnl: (
    days = 30,
    top = 5,
    persona?: Persona,
    by: "dealer" | "trader" = "dealer"
  ) =>
    getJSON<DealerPnlResponse>(
      `/api/charts/top-dealers-pnl?days=${days}&top=${top}&by=${by}${persona ? `&persona=${persona}` : ""}`
    ),
  venueKpis: (venue: string, days = 30, persona?: Persona) =>
    getJSON<VenueKpis>(
      `/api/charts/venue-kpis?venue=${encodeURIComponent(venue)}&days=${days}${persona ? `&persona=${persona}` : ""}`
    ),
  axesSold: (days = 30, top = 10) =>
    getJSON<{ axes: AxeSold[] }>(
      `/api/charts/axes-sold?days=${days}&top=${top}`
    ),
  axesRecommendations: (days = 30, top = 10) =>
    getJSON<{ recommendations: AxeRecommendation[] }>(
      `/api/charts/axes-recommendations?days=${days}&top=${top}`
    ),
  spreadExecution: (limit = 400, persona?: Persona) =>
    getJSON<{ points: ScatterPoint[] }>(
      `/api/charts/spread-execution?limit=${limit}${persona ? `&persona=${persona}` : ""}`
    ),
  netPosition: (days = 30, top = 8, persona?: Persona) =>
    getJSON<{ positions: NetPosition[] }>(
      `/api/charts/net-position?days=${days}&top=${top}${persona ? `&persona=${persona}` : ""}`
    ),
  netPositionDetails: (days = 30, top = 8, persona?: Persona) =>
    getJSON<{ positions: NetPositionDetail[] }>(
      `/api/charts/net-position-details?days=${days}&top=${top}${persona ? `&persona=${persona}` : ""}`
    ),
  drilldown: (kpi: string, persona?: Persona) =>
    getJSON<DrilldownResponse>(
      `/api/drilldown?kpi=${encodeURIComponent(kpi)}${persona ? `&persona=${persona}` : ""}`
    ),
  alerts: (persona?: Persona) =>
    getJSON<{ alerts: ActiveAlert[] }>(
      `/api/alerts${persona ? `?persona=${persona}` : ""}`
    ),
  databricksLinks: () =>
    getJSON<{ workspace_url: string; links: DatabricksLink[] }>(
      `/api/databricks-links`
    ),
};
