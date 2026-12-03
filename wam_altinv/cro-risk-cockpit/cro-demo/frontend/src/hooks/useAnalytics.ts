import { useState, useEffect } from 'react'
import { fetchApi } from '@/lib/api'

export function useFactorRisk(fundId: string, benchmark?: string) {
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    if (!fundId) return
    setLoading(true)
    const bmParam = benchmark ? `&benchmark=${encodeURIComponent(benchmark)}` : ''
    fetchApi<any>(`/api/analytics/factor-risk?fund_id=${fundId}${bmParam}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [fundId, benchmark])
  return { data, loading }
}

export function useAttribution(fundId: string, period: string, benchmark?: string) {
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    if (!fundId) return
    setLoading(true)
    const bmParam = benchmark ? `&benchmark=${encodeURIComponent(benchmark)}` : ''
    fetchApi<any>(`/api/analytics/attribution?fund_id=${fundId}&period=${period}${bmParam}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [fundId, period, benchmark])
  return { data, loading }
}

export interface Benchmark { id: string; label: string; asset_class?: string }
export interface BenchmarksResponse { benchmarks: Benchmark[]; default_id: string }

/**
 * Returns the benchmark dropdown items + the natural default for the fund.
 * The server filters by asset class so an FI rates book never sees Russell 2000.
 *
 * Backward compat: handles old array-shaped responses too.
 */
export function useBenchmarks(fundId?: string): BenchmarksResponse {
  const [data, setData] = useState<BenchmarksResponse>({ benchmarks: [], default_id: 'MSCI_WORLD' })
  useEffect(() => {
    const param = fundId ? `?fund_id=${encodeURIComponent(fundId)}` : ''
    fetchApi<BenchmarksResponse | Benchmark[]>(`/api/analytics/benchmarks${param}`)
      .then((res) => {
        if (Array.isArray(res)) {
          setData({ benchmarks: res, default_id: res[0]?.id ?? 'MSCI_WORLD' })
        } else {
          setData(res)
        }
      })
      .catch(() => {})
  }, [fundId])
  return data
}
