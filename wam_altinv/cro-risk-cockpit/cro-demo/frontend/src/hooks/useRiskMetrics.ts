import { useState, useEffect } from 'react'
import { fetchApi } from '@/lib/api'

export function useVarHistory(fundId: string, days = 90) {
  const [data, setData] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    if (!fundId) return
    setLoading(true)
    fetchApi<any[]>(`/api/risk/var-history?fund_id=${fundId}&days=${days}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [fundId, days])
  return { data, loading }
}

export function useRiskLimits(fundId: string) {
  const [data, setData] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    if (!fundId) return
    setLoading(true)
    fetchApi<any[]>(`/api/risk/limits?fund_id=${fundId}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [fundId])
  return { data, loading }
}
