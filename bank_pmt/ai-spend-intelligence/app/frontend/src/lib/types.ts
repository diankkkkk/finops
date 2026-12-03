export interface Kpi { t: string; v: string; vc: string; hot?: boolean; d: string; dir?: string }
export interface Insight { cls: string; bulb: string; html: string; act: string; jump: string }
export interface OpexStack { name: string; color: string; hot?: boolean; values: number[] }
export interface OpexBudget { name: string; color: string; values: number[] }
export interface OpexStat { k: string; n: string; sub: string; bad?: boolean; good?: boolean }
export interface TaxRow { name: string; short: string; kind: string; spend: number; budget: number; mom: number; frontier: number; attr: string }
export interface Provider { name: string; short: string; color: string; share: number }
export interface Surface { name: string; color: string; share: number }
export interface RosterRow { model: string; provider: string; calls: number }

export interface Providers {
  tax: TaxRow[]; lob_count: number
  frontier: Provider[]; nonfrontier: Provider[]; surfaces: Surface[]
  frontier_pct: number; open_pct: number; frontier_dollars: number
  live: { provider: boolean; surface: boolean }
  roster: RosterRow[]
  telemetry: { requests_3d?: number; endpoints?: number; days?: number }
  method_provider: string; method_surface: string
}
export interface ControlRow { name: string; kind: string; spend: number; budget: number; util: number; status: string; owner?: string; owner_title?: string }
export interface ReallocRow { cc: string; spend: number; basis: string; top_lob: string; top_share: number; color: string; amounts: number[]; owner?: string }
export interface LobNet { name: string; short: string; direct: number; allocated: number; net: number }
export interface ValueCell { cls: string; lane: string; k: string; n: string; sub: string }
export interface ValuePoint { name: string; short: string; x: number; y: number; net: number; run: number; change: number; opex: number; revenue: number }
export interface RiskRow { entity: string; init: string; prov: string; p: number; exp: string }
export interface WorkforceRow {
  name: string; short: string; kind: string
  hc_budget: number; hc_actual: number; delta_fte: number
  people_cost_k: number; ai_spend_k: number; ai_pct_people: number
}
export interface Workforce {
  months: string[]; ai_trend: number[]; hc_trend: number[]
  workforce_mo_k: number; avoided_mo_k: number; fte_gap: number
  hc_actual_total: number; hc_budget_total: number; ai_pct_workforce: number
  stats: OpexStat[]; rows: WorkforceRow[]; hook: string
}

export interface Dashboard {
  timestamp?: string; as_of_iso?: string; source?: string
  meta: { months: string[]; group_spend: number; group_budget: number; frontier_pct: number; open_pct: number; variance: number; at_risk: number; cc_total: number; genie_url?: string }
  kpis: Kpi[]
  exec: { insights: Insight[] }
  opex: {
    months: string[]; stacks: OpexStack[]; budget: OpexBudget; totals: number[]
    ai_pct_opex: number[]; ai_pct_rev: number[]; revenue: number[]; ai_trend: number[]
    stats: OpexStat[]; hook: string
  }
  providers: Providers
  genie: { questions: string[]; answers: string[] }
  control: { stats: OpexStat[]; rows: ControlRow[] }
  realloc: { cc_total: number; cc_pct: number; lob_net: LobNet[]; rows: ReallocRow[]; total_to_pc: number; cc_colors: Record<string, string>; cc_order: string[] }
  value: { cells: ValueCell[]; points: ValuePoint[]; median_x: number; median_y: number }
  workforce: Workforce
  risk: { sub: string; rows: RiskRow[]; method: string }
  personas: { list: Persona[]; insights: Record<string, Insight[]> }
  filters: {
    options: { region: string[]; legal_entity: string[]; lob: string[]; workspace: string[]; provider: string[] }
    entity_dims: Record<string, { legal: string; region: Record<string, number>; workspace: Record<string, number> }>
    lob_financials: Record<string, { revenue: number; opex: number; runShare: number }>
  }
  activeProvider?: string | null   // set by client-side filter recompute
}

export interface Persona { id: string; name: string; role: string; avatar: string; kpi_order: number[]; kpi_hot: number[]; chips: string[] }
export interface FilterState { region: string; legal_entity: string; lob: string; workspace: string; provider: string }
