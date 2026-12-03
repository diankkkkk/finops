export interface Alert {
  alert_id: string
  demo: string
  entity_id: string
  entity_name: string
  alert_type: string
  severity: string
  summary: string
  confidence: number
  created_ts: string
  payload: {
    materiality?: { kpi: string; prior: number; current: number; pct_change: number; threshold: number }
    flow_sessions?: { date: string; net_mm: number }[]
    cumulative_net_flow_mm?: number
    client_exposure?: { client_id: string; client_name: string; position_mm: number; direction: string }
    citations?: { doc_title: string; paragraph_idx: number; finding: string }[]
    draft_note_id?: string
  }
}

export interface ScorecardRow {
  company_id: string
  ticker: string
  company_name: string
  sector: string
  recommendation: string
  management_tone: string // Positive | Neutral | Cautious | Negative
  guidance_direction: string // Raised | Maintained | Lowered | Unclear
  top_risk: string
  investment_thesis: string
  leverage_concern: boolean
  filing_sentiment: string // positive | neutral | negative
  net_sell_streak: number
  latest_net_flow_mm: number | null
  material_flag_count: number
  scored_ts: string
}

export interface CoveredRow {
  company_id: string
  ticker: string
  company_name: string
  analyst_id: string
  sector: string
  last_report_date: string
  recommendation: string
  material_flag_count: number
  max_abs_pct_change: number | null
  net_sell_streak: number
  latest_net_flow_mm: number | null
  is_mine: number
}

export interface DocFinding {
  company_id: string
  kpi_name: string
  finding: string
  value: string
  doc_title: string
  paragraph_idx: number
  source_excerpt: string
}

export interface FlowPoint {
  date: string
  net_client_flow_mm: number
  session_count: number
}

export interface MaterialityRow {
  kpi_name: string
  prior_quarter_value: number
  current_value: number
  pct_change: number
  materiality_threshold: number
  is_material: boolean
}

export interface ExposureRow {
  client_id: string
  client_name: string | null
  position_size_mm: number
  direction: string
  entry_date: string
}

export interface CompanyDetail {
  profile: {
    company_id: string
    ticker: string
    company_name: string
    analyst_id: string
    sector: string
    last_report_date: string
    recommendation: string
  }
  scorecard: ScorecardRow | null
  doc_intelligence: DocFinding[]
  flow: FlowPoint[]
  materiality: MaterialityRow[]
  exposure: ExposureRow[]
  draft_note_id: string | null
}

export interface DraftNote {
  note_id: string
  company_id: string
  analyst_id: string
  title: string
  body: string
  created_ts?: string
  /** Set when the note was generated live through a selected serving endpoint. */
  model?: string
  live?: boolean
}

export interface ModelInfo {
  name: string
  display: string
  provider: string
  default: boolean
}

export interface ModelsResponse {
  default: string
  models: ModelInfo[]
}

// ---- Demand & flow intelligence (UDP star schema) ----
export interface DemandRow {
  asset_class: string
  notional_usd: number
  trades: number
  revenue_usd: number
  prev_notional_usd: number | null
  trend_pct: number | null
}

export interface DemandSummary {
  window_days: number
  rows: DemandRow[]
}

export interface ForecastPoint {
  d: string
  kind: 'actual' | 'forecast'
  notional_usd: number
  lo: number | null
  hi: number | null
}

export interface ForecastResponse {
  product: string
  products: string[]
  series: ForecastPoint[]
}

export interface VenueRow {
  region: string
  venue_type: string
  notional_usd: number
  trades: number
}

export interface SegmentRow {
  segment: string
  notional_usd: number
  trades: number
}

export interface FlowResponse {
  window_days: number
  by_venue: VenueRow[]
  by_segment: SegmentRow[]
}

export interface Opportunity {
  account_id: string
  client_name: string
  segment: string
  region: string
  coverage_rep: string
  tier: string
  products_traded: string // JSON-encoded array
  n_products: number
  whitespace_products: string // JSON-encoded array
  top_recommendation: string
  peer_penetration_pct: number
  propensity_score: number
  recommended_action: string
  rationale: string
  current_revenue_usd: number
  est_opportunity_usd: number
}

// ---- Governance (Unity Catalog entitled vs governed account view) ----
export interface GovAccountRow {
  account_id: string
  client_name: string
  segment: string
  region: string
  tier: string
}

export interface GovernanceResponse {
  entitled: GovAccountRow[]
  business: GovAccountRow[]
  entitled_count: number
  business_count: number
}

export interface GeneratedDoc {
  title: string
  body: string
  model: string
  live: boolean
}

// ---- Brief Studio (governed briefs in a UC Volume + brief_library) ----
export interface BriefSummary {
  brief_id: string
  title: string
  model: string
  scope: string | null
  created_ts: string | null
  created_by: string | null
}

export interface Brief {
  brief_id: string
  title: string
  model: string
  context: string
  scope: string
  body: string
  volume_path: string
  created_ts: string | null
  created_by: string | null
  live?: boolean
}

export interface GenieResponse {
  conversation_id: string
  message_id: string
  status: string
  answer: string
  generated_sql: string | null
  columns: string[] | null
  rows: string[][] | null
}
