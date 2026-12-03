import useSWR from "swr"
import type { Timeframe, DashboardData } from "../lib/types/dashboard"
import { adaptFlaskToDashboard, type FlaskDashboardResponse } from "../lib/api"

async function fetcher(timeframe: Timeframe): Promise<{ data: DashboardData | undefined; raw: FlaskDashboardResponse }> {
  const res = await fetch(`/api/dashboard?timeframe=${timeframe}`)
  if (!res.ok) throw new Error("Failed to fetch dashboard")
  const raw: FlaskDashboardResponse = await res.json()
  // The legacy adapter only feeds the header/Genie context; never let it block
  // the new tab sections (which read `raw` directly).
  let data: DashboardData | undefined
  try {
    data = adaptFlaskToDashboard(raw)
  } catch {
    data = undefined
  }
  return { data, raw }
}

export interface UseDashboardDataReturn {
  data: DashboardData | undefined
  raw: FlaskDashboardResponse | undefined
  isLoading: boolean
  isValidating: boolean
  error: Error | undefined
  refresh: () => Promise<{ data: DashboardData | undefined; raw: FlaskDashboardResponse } | undefined>
}

export function useDashboardData(timeframe: Timeframe): UseDashboardDataReturn {
  const { data: result, error, isLoading, isValidating, mutate } = useSWR(
    ["dashboard", timeframe],
    () => fetcher(timeframe),
    { revalidateOnFocus: false, dedupingInterval: 30000 }
  )

  return {
    data: result?.data,
    raw: result?.raw,
    isLoading,
    isValidating,
    error,
    refresh: () => mutate(),
  }
}
