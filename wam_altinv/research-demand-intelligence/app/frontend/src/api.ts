import type {
  Alert,
  Brief,
  BriefSummary,
  CompanyDetail,
  CoveredRow,
  DemandSummary,
  DraftNote,
  FlowResponse,
  ForecastResponse,
  GeneratedDoc,
  GovernanceResponse,
  GenieResponse,
  ModelsResponse,
  Opportunity,
  ScorecardRow,
} from './types'

async function get<T>(url: string): Promise<T> {
  const r = await fetch(url)
  if (!r.ok) throw new Error(`${url} -> ${r.status}`)
  return r.json()
}

async function post<T>(url: string, body: unknown): Promise<T> {
  const r = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) throw new Error(`${url} -> ${r.status}`)
  return r.json()
}

export interface AppConfig {
  analyst_id: string
  brand_name: string
  catalog: string
  volume_root: string
  workspace_host: string
  workspace_name: string
}

export const api = {
  config: () => get<AppConfig>('/api/config'),
  alerts: () => get<Alert[]>('/api/alerts'),
  covered: (analyst: string) => get<CoveredRow[]>(`/api/covered?analyst_id=${analyst}`),
  scorecard: () => get<ScorecardRow[]>('/api/scorecard'),
  company: (companyId: string) => get<CompanyDetail>(`/api/company/${companyId}`),
  note: (noteId: string) => get<DraftNote>(`/api/note/${noteId}`),
  models: () => get<ModelsResponse>('/api/models'),
  generateNote: (companyId: string, model: string) =>
    post<DraftNote>('/api/note/generate', { company_id: companyId, model }),
  // Demand & flow intelligence
  demandSummary: () => get<DemandSummary>('/api/demand/summary'),
  demandForecast: (product?: string) =>
    get<ForecastResponse>(`/api/demand/forecast${product ? `?product=${encodeURIComponent(product)}` : ''}`),
  demandFlow: () => get<FlowResponse>('/api/demand/flow'),
  opportunities: () => get<Opportunity[]>('/api/opportunities'),
  governance: () => get<GovernanceResponse>('/api/governance'),
  opportunity: (accountId: string) => get<Opportunity>(`/api/opportunities/${accountId}`),
  generateBrief: (model: string) => post<GeneratedDoc>('/api/brief/generate', { model }),
  generateOutreach: (accountId: string, model: string) =>
    post<GeneratedDoc>('/api/outreach/generate', { account_id: accountId, model }),
  // Brief Studio — governed briefs persisted to a UC Volume + brief_library
  briefs: () => get<BriefSummary[]>('/api/briefs'),
  brief: (briefId: string) => get<Brief>(`/api/briefs/${briefId}`),
  generateStudioBrief: (model: string, context: string, scope: string) =>
    post<Brief>('/api/briefs/generate', { model, context, scope }),
  genieStart: (content: string) => post<GenieResponse>('/api/genie/start', { content }),
  genieAsk: (conversationId: string, content: string) =>
    post<GenieResponse>('/api/genie/ask', { conversation_id: conversationId, content }),
}
