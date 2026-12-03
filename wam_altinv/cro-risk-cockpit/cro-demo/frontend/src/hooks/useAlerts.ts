import { useState, useEffect, useCallback } from 'react'
import { fetchApi, putApi } from '@/lib/api'

export function useAlerts(fundId: string, acknowledged?: boolean) {
  const [data, setData] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(() => {
    if (!fundId) return
    setLoading(true)
    const params = new URLSearchParams({ fund_id: fundId })
    if (acknowledged !== undefined) params.set('acknowledged', String(acknowledged))
    fetchApi<any[]>(`/api/alerts?${params}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [fundId, acknowledged])

  useEffect(() => { refresh() }, [refresh])

  return { data, loading, refresh }
}

export function useAlertsSummary(fundId: string) {
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    if (!fundId) return
    fetchApi<any>(`/api/alerts/summary?fund_id=${fundId}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [fundId])
  return { data, loading }
}

export async function acknowledgeAlert(id: number) {
  // No query string — backend resolves the user from the Databricks Apps
  // proxy headers (x-forwarded-email) so the ack record reflects the
  // actual signed-in user, not a hardcoded label.
  return putApi<any>(`/api/alerts/${id}/acknowledge`)
}
