import { useEffect, useState } from 'react'
import { fetchApi } from '@/lib/api'

export interface RiskSignal {
  signal_id: string
  fund_id: string
  signal_type: string
  severity: 'critical' | 'warning' | 'info'
  headline: string
  source_event?: string
  source_kind?: string
  calculated_impact_usd?: number | null
  impact_direction?: 'loss' | 'gain' | null
  affected_positions?: string[]
  affected_count?: number
  valid_at?: string
  generated_by?: string
  generated_at?: string
  acknowledged?: boolean
}

export function useSignals(fundId?: string) {
  const [data, setData] = useState<RiskSignal[]>([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    setLoading(true)
    const param = fundId ? `?fund_id=${encodeURIComponent(fundId)}` : ''
    fetchApi<{ signals: RiskSignal[] }>(`/api/signals${param}`)
      .then((res) => setData(res.signals ?? []))
      .catch(() => setData([]))
      .finally(() => setLoading(false))
  }, [fundId])
  return { data, loading }
}
