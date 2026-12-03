import { useState, useEffect, useRef, useCallback } from 'react'
import { fetchApi } from '@/lib/api'

export interface LivePrice {
  ticker: string
  price: number | null
  prev_close: number | null
  change: number
  change_pct: number
  volume: number | null
  market_cap: number | null
  fifty_two_week_high: number | null
  fifty_two_week_low: number | null
  fetched_at: number
}

export const TICKER_STRIP = [
  // Equities
  'AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META', 'TSLA',
  'JPM', 'GS', 'MS', 'BAC', 'XOM',
  // Broad market / futures
  'SPY', 'QQQ', 'GC=F', 'CL=F',
  // Fixed Income — synthetic FI tickers map to proxy ETFs server-side
  'UST10Y',    // US Treasury 10Y → IEF
  'UST30Y',    // US Treasury 30Y → TLT
  'FNMA30_55', // Agency MBS → MBB
  'MSFT33',    // IG Corporate → LQD
  'F30HY',     // HY Corporate → HYG
  'BRAZIL33',  // EM Sovereign → EMB
  'DB_AT1',    // AT1 CoCo preferred → PFF
  'BKLN',      // Bank loans ETF (direct)
]

const REFRESH_MS = 30_000  // 30s

export function useLivePrices(
  tickers: string[] = TICKER_STRIP,
  refreshMs = REFRESH_MS,
) {
  const [prices, setPrices]   = useState<Record<string, LivePrice>>({})
  const [loading, setLoading] = useState(true)
  const [updatedAt, setAt]    = useState<Date | null>(null)
  const timerRef              = useRef<ReturnType<typeof setInterval> | null>(null)
  const tickerKey             = tickers.join(',')

  const doFetch = useCallback(() => {
    fetchApi<LivePrice[]>(`/api/prices/live?tickers=${tickerKey}`)
      .then(list => {
        const map: Record<string, LivePrice> = {}
        list.forEach(p => { map[p.ticker] = p })
        setPrices(map)
        setAt(new Date())
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [tickerKey])

  useEffect(() => {
    doFetch()
    timerRef.current = setInterval(doFetch, refreshMs)
    return () => { if (timerRef.current) clearInterval(timerRef.current) }
  }, [doFetch, refreshMs])

  return { prices, loading, updatedAt }
}
