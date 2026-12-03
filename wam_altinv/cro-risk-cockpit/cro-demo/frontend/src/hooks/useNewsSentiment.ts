import { useState, useEffect, useRef, useCallback } from 'react'
import { fetchApi } from '@/lib/api'

const REFRESH_MS = 120_000  // re-poll every 2 min

export function useNewsSentiment(category?: string, limit = 30) {
  const [data, setData]           = useState<any[]>([])
  const [loading, setLoading]     = useState(true)
  const [lastUpdated, setUpdated] = useState<Date | null>(null)
  const [isLive, setIsLive]       = useState(false)
  const timerRef                  = useRef<ReturnType<typeof setInterval> | null>(null)

  const doFetch = useCallback(() => {
    const params = new URLSearchParams({ limit: String(limit) })
    if (category) params.set('category', category)
    fetchApi<any[]>(`/api/news/sentiment?${params}`)
      .then(items => {
        setData(items)
        setUpdated(new Date())
        setIsLive(items.some((i: any) => i.source && i.source !== 'mock'))
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [category, limit])

  useEffect(() => {
    setLoading(true)
    doFetch()
    timerRef.current = setInterval(doFetch, REFRESH_MS)
    return () => { if (timerRef.current) clearInterval(timerRef.current) }
  }, [doFetch])

  return { data, loading, lastUpdated, isLive }
}

export function useSentimentSummary() {
  const [data, setData]       = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const timerRef              = useRef<ReturnType<typeof setInterval> | null>(null)

  const doFetch = () => {
    fetchApi<any>('/api/news/sentiment-summary')
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    doFetch()
    timerRef.current = setInterval(doFetch, REFRESH_MS)
    return () => { if (timerRef.current) clearInterval(timerRef.current) }
  }, [])

  return { data, loading }
}
