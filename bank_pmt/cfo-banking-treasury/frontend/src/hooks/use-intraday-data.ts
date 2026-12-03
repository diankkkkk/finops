import useSWR from "swr"

export interface IntradayData {
  as_of: string
  fed_account: {
    current_balance_m: number
    opening_balance_m: number
    projected_eod_m: number
    daylight_od_cap_m: number
    hourly_labels: string[]
    hourly_actual_m: (number | null)[]
    hourly_projected_m: number[]
    daylight_od_line_m: number[]
  }
  payment_rails: Array<{
    rail: string
    volume_today: number
    value_today_m: number
    avg_daily_volume: number
    avg_daily_value_m: number
    status: "normal" | "elevated" | "critical"
    peak_hour: string
  }>
  correspondent_accounts: Array<{
    bank: string
    balance_m: number
    purpose: string
    status: string
  }>
  sweep_accounts: Array<{
    name: string
    balance_m: number
    rate_pct: number
    counterparty: string
  }>
  cash_forecast_14d: {
    days: string[]
    fedwire_m: number[]
    ach_m: number[]
    card_m: number[]
    fednow_m: number[]
    outflows_m: number[]
  }
}

async function fetchIntradayData(): Promise<IntradayData> {
  const res = await fetch("/api/intraday")
  if (!res.ok) throw new Error("Failed to fetch intraday data")
  return res.json()
}

export function useIntradayData() {
  const { data, error, isLoading, isValidating, mutate } = useSWR(
    "intraday-data",
    fetchIntradayData,
    { revalidateOnFocus: false, dedupingInterval: 15000 }
  )

  return {
    data,
    error,
    isLoading,
    isValidating,
    refresh: () => mutate(),
  }
}
