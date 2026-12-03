import { useState, useEffect } from 'react'
import { fetchApi } from '@/lib/api'

export function usePortfolioSummary(fundId: string) {
  const [data, setData] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    if (!fundId) return
    setLoading(true)
    fetchApi<any[]>(`/api/portfolio/summary?fund_id=${fundId}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [fundId])
  return { data: data[0] || null, loading }
}

export function usePositions(fundId: string, assetClass?: string, sector?: string) {
  const [data, setData] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    if (!fundId) return
    setLoading(true)
    const params = new URLSearchParams({ fund_id: fundId })
    if (assetClass) params.set('asset_class', assetClass)
    if (sector) params.set('sector', sector)
    fetchApi<any[]>(`/api/portfolio/positions?${params}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [fundId, assetClass, sector])
  return { data, loading }
}

export function useAssetBreakdown(fundId: string) {
  const [data, setData] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    if (!fundId) return
    fetchApi<any[]>(`/api/portfolio/asset-breakdown?fund_id=${fundId}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [fundId])
  return { data, loading }
}
