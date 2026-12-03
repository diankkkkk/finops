import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import type {
  ScorecardRow,
  KpiRow,
  CovenantRow,
  FundPerformance,
  Commentary,
  Prediction,
  LegacyFundPerformance,
  LegacyClientAccount,
  FederationCrossJoin,
  DataFreshness,
  QuantSummary,
  QuantExecutiveSummary,
  PositionIntelligence,
  PositionIntelligenceSummary,
} from '@/types'

const STALE_TIME = 60_000

function logQueryFailure(url: string, payload: unknown, status: number) {
  console.error('[ironshore-ui] query failed', { url, status, payload })
}

function logQuerySuccess(url: string, payload: unknown) {
  const summary = Array.isArray(payload)
    ? { kind: 'array', length: payload.length }
    : { kind: typeof payload }
  console.info('[ironshore-ui] query ok', { url, ...summary })
}

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url)
  const contentType = res.headers.get('content-type') ?? ''
  const isJson = contentType.includes('application/json')
  const payload = isJson ? await res.json() : await res.text()
  if (!res.ok) {
    logQueryFailure(url, payload, res.status)
    const message = typeof payload === 'object' && payload?.detail
      ? payload.detail
      : `API error: ${res.status}`
    throw new Error(message)
  }
  logQuerySuccess(url, payload)
  return payload as T
}

export function useScorecard(quarter?: string) {
  const params = quarter ? `?quarter=${encodeURIComponent(quarter)}` : ''
  return useQuery<ScorecardRow[]>({
    queryKey: ['scorecard', quarter],
    queryFn: () => fetchJson(`/api/portfolio/scorecard${params}`),
    staleTime: STALE_TIME,
  })
}

export function useKpis(quarter?: string) {
  const params = quarter ? `?quarter=${encodeURIComponent(quarter)}` : ''
  return useQuery<KpiRow[]>({
    queryKey: ['kpis', quarter],
    queryFn: () => fetchJson(`/api/portfolio/kpis${params}`),
    staleTime: STALE_TIME,
  })
}

export function useKpiTrends(companyId?: string) {
  const params = companyId ? `?company_id=${encodeURIComponent(companyId)}` : ''
  return useQuery<KpiRow[]>({
    queryKey: ['kpi-trends', companyId],
    queryFn: () => fetchJson(`/api/portfolio/kpi-trends${params}`),
    staleTime: STALE_TIME,
  })
}

export function useCovenants(quarter?: string) {
  const params = quarter ? `?quarter=${encodeURIComponent(quarter)}` : ''
  return useQuery<CovenantRow[]>({
    queryKey: ['covenants', quarter],
    queryFn: () => fetchJson(`/api/portfolio/covenants${params}`),
    staleTime: STALE_TIME,
  })
}

export function useCovenantHistory(companyId: string) {
  return useQuery<CovenantRow[]>({
    queryKey: ['covenant-history', companyId],
    queryFn: () => fetchJson(`/api/portfolio/covenant-history?company_id=${encodeURIComponent(companyId)}`),
    staleTime: STALE_TIME,
    enabled: !!companyId,
  })
}

export function useFundPerformance() {
  return useQuery<FundPerformance[]>({
    queryKey: ['fund-performance'],
    queryFn: () => fetchJson('/api/portfolio/fund-performance'),
    staleTime: STALE_TIME,
  })
}

export function useCommentary(quarter?: string) {
  const params = quarter ? `?quarter=${encodeURIComponent(quarter)}` : ''
  return useQuery<Commentary[]>({
    queryKey: ['commentary', quarter],
    queryFn: () => fetchJson(`/api/portfolio/commentary${params}`),
    staleTime: STALE_TIME,
  })
}

export function usePredictions(quarter?: string) {
  const params = quarter ? `?quarter=${encodeURIComponent(quarter)}` : ''
  return useQuery<Prediction[]>({
    queryKey: ['predictions', quarter],
    queryFn: () => fetchJson(`/api/portfolio/predictions${params}`),
    staleTime: STALE_TIME,
  })
}

export function useQuantSummary(quarter?: string) {
  const params = quarter ? `?quarter=${encodeURIComponent(quarter)}` : ''
  return useQuery<QuantSummary[]>({
    queryKey: ['quant-summary', quarter],
    queryFn: () => fetchJson(`/api/portfolio/quant-summary${params}`),
    staleTime: STALE_TIME,
  })
}

export function useQuantExecutiveSummary(quarter?: string) {
  const params = quarter ? `?quarter=${encodeURIComponent(quarter)}` : ''
  return useQuery<QuantExecutiveSummary[]>({
    queryKey: ['quant-executive-summary', quarter],
    queryFn: () => fetchJson(`/api/portfolio/quant-executive-summary${params}`),
    staleTime: STALE_TIME,
  })
}

export function useDataFreshness() {
  return useQuery<DataFreshness>({
    queryKey: ['data-freshness'],
    queryFn: () => fetchJson('/api/portfolio/data-freshness'),
    staleTime: STALE_TIME * 5,
  })
}

export function useLegacyFundPerformance() {
  return useQuery<LegacyFundPerformance[]>({
    queryKey: ['legacy-fund-performance'],
    queryFn: () => fetchJson('/api/portfolio/legacy/fund-performance'),
    staleTime: STALE_TIME,
  })
}

export function useLegacyClientAccounts() {
  return useQuery<LegacyClientAccount[]>({
    queryKey: ['legacy-client-accounts'],
    queryFn: () => fetchJson('/api/portfolio/legacy/client-accounts'),
    staleTime: STALE_TIME,
  })
}

export function useFederationCrossJoin() {
  return useQuery<FederationCrossJoin[]>({
    queryKey: ['federation-cross-join'],
    queryFn: () => fetchJson('/api/portfolio/federation/cross-join'),
    staleTime: STALE_TIME,
  })
}

export function useToggleColumnMasking() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (action: 'set' | 'unset') => {
      const res = await fetch(`/api/portfolio/column-masking/${action}`, { method: 'POST' })
      if (!res.ok) {
        const err = await res.json().catch(() => ({ error: `HTTP ${res.status}` }))
        throw new Error(err.error || err.detail || `Failed to ${action} masks`)
      }
      return res.json()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['legacy-client-accounts'] })
    },
  })
}

export function usePositionIntelligence() {
  return useQuery<PositionIntelligence[]>({
    queryKey: ['position-intelligence'],
    queryFn: () => fetchJson('/api/portfolio/position-intelligence'),
    staleTime: STALE_TIME,
  })
}

export function usePositionIntelligenceSummary() {
  return useQuery<PositionIntelligenceSummary>({
    queryKey: ['position-intelligence-summary'],
    queryFn: () => fetchJson('/api/portfolio/position-intelligence/summary'),
    staleTime: STALE_TIME,
  })
}
