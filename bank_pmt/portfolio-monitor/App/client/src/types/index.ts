export type ViewId = 'dashboard' | 'covenants' | 'credit-risk' | 'quant' | 'positions' | 'documents' | 'agent' | 'supervisor' | 'platform'

export interface ScorecardRow {
  company_id: string
  company_name: string
  sector: string
  fund_name: string
  quarter: string
  risk_score: number
  overall_status: string
  covenant_status: string
  revenue_ltm: number
  ebitda_ltm: number
  ebitda_margin: number
  leverage: number
  interest_coverage: number
  dscr: number
  min_covenant_headroom: number
  mgmt_sentiment: string
  confidence_tier: string
}

export interface KpiRow {
  company_id: string
  company_name?: string
  quarter: string
  revenue: number
  ebitda: number
  leverage: number
  dscr: number
  interest_coverage: number
  ebitda_margin: number
  free_cash_flow?: number
  top_customer_concentration_pct?: number
  ebitda_vs_underwriting_pct?: number
  status?: string
}

export interface DataFreshness {
  latest_quarter: string | null
  company_count: number
}

export interface CovenantRow {
  company_id: string
  company_name: string
  quarter: string
  covenant_name: string
  covenant_type: string
  covenant_direction: string
  threshold: number
  actual_value: number
  headroom: number
  headroom_pct: number
  status: string
  severity: string
  headroom_category: string
  cure_right_available: boolean
  source_document?: string
  extraction_confidence?: number
  cure_right_reference?: string
  notes?: string
  headroom_qoq?: number
}

export interface FundPerformance {
  fund_id: string
  quarter: string
  nav: number
  irr: number
  moic: number
  dpi: number
  called_capital: number
  distributions: number
}

export interface Commentary {
  company_id: string
  company_name?: string
  quarter: string
  theme: string
  sentiment: string
  summary: string
  theme_category?: string
  sentiment_score?: number
}

export interface Prediction {
  company_id: string
  company_name: string
  quarter: string
  risk_probability: number
  risk_band: string
  risk_rank: number
  prediction_date: string
  sector: string
  fund_name: string
}

export interface LegacyFundPerformance {
  fund_id: string
  fund_name: string
  vintage_year: number
  reporting_date: string
  total_nav: number
  net_irr: number
  moic: number
  dpi: number
  called_capital: number
  distributions: number
}

export interface LegacyClientAccount {
  client_id: string
  client_name: string
  client_type: string
  fund_id: string
  commitment_amount: number
  funded_amount: number
  distributions_received: number
  aum: number
  strategy: string
  advisor_name: string
  status: string
  ssn?: string
  tax_id?: string
}

export interface QuantSummary {
  company_id: string
  company_name: string
  quarter: string
  risk_probability: number
  risk_band: string
  revenue_ltm: number
  ebitda_ltm: number
  leverage: number
  dscr: number
  interest_coverage: number
  ebitda_margin: number
  stress_ebitda?: number
  stress_leverage?: number
  stress_dscr?: number
  stress_breaches?: number
  hhi_revenue?: number
  top_customer_concentration_pct?: number
  risk_delta_qoq?: number
}

export interface QuantExecutiveSummary {
  quarter: string
  analysis_date: string
  total_companies: number
  red_count: number
  yellow_count: number
  green_count: number
  avg_risk_score: number
  highest_risk_company: string
  highest_risk_score: number
  hhi_index: number
  portfolio_median_leverage: number
  stress_scenario: string
  stress_new_breaches: number
  stress_breach_companies: string
  prev_quarter: string
  qoq_band_changes: number
}

export interface PositionIntelligence {
  ACCOUNT_CODE: string
  ACCOUNT_NAME: string
  SECURITY_ID: string
  CUSIP: string
  TICKER: string
  SECURITY_DESC: string
  ASSET_CLASS: string
  INSTRUMENT_TYPE: string
  POSITION_DATE: string
  market_value: number
  cost_basis: number
  unrealized_pnl: number
  cr_price: number
  cr_price_source: string
  pct_of_nav: number
  SECTOR_CLASSIFICATION: string
  cr_credit_rating: string
  GS_SECURITY_ID: string | null
  gs_security_name: string | null
  gs_issuer_name: string | null
  gs_industry_sector: string | null
  gs_credit_rating: string | null
  GOLDEN_COPY_FLAG: string | null
  bb_last_price: number | null
  bb_bid: number | null
  bb_ask: number | null
  bb_pricing_date: string | null
  price_variance_pct: number | null
  bbg_price_quality: string | null
  bbg_rating_sp: string | null
  compliance_total_checks: number
  compliance_passed: number
  compliance_failed: number
  compliance_warnings: number
  compliance_overrides: number
  compliance_has_escalation: number
  addepar_portfolio_name: string | null
  addepar_strategy: string | null
  addepar_aum: number | null
  enrichment_status: string
  source_coverage: string
  has_goldensource: number
  has_bloomberg: number
  has_compliance: number
  has_addepar: number
  data_quality_score: number
}

export interface PositionIntelligenceSummary {
  total_positions: number
  total_market_value: number
  avg_data_quality: number
  goldensource_count: number
  bloomberg_count: number
  compliance_count: number
  addepar_count: number
  full_coverage_count: number
  partial_coverage_count: number
  master_only_count: number
  cr_only_count: number
  price_mismatch_count: number
  no_master_match_count: number
  compliance_failures_count: number
  stale_price_count: number
  unique_accounts: number
  unique_asset_classes: number
}

export interface FederationCrossJoin {
  fund_id: string
  fund_name: string
  quarter: string
  lakehouse_nav: number
  legacy_nav: number
  nav_delta: number
  lakehouse_moic: number
  legacy_moic: number
  num_positions: number
  called_capital: number
  distributions: number
}

export interface ToolEvent {
  tool: string
  status: 'calling' | 'done'
  args?: Record<string, unknown>
  result_preview?: string
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  toolEvents?: ToolEvent[]
}
