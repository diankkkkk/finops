import useSWR from "swr"

export interface LcrData {
  as_of: string
  lcr: {
    current_pct: number
    prior_day_pct: number
    change_pct: number
    total_hqla_b: number
    net_cash_outflow_b: number
    forecast_30d: number[]
    forecast_30d_labels: string[]
    limit_board_pct: number
    limit_alco_pct: number
    limit_treasury_pct: number
  }
  nsfr: {
    current_pct: number
    asf_b: number
    rsf_b: number
    surplus_b: number
  }
  ilst: {
    horizons: Array<{
      horizon: string
      buffer_b: number
      requirement_b: number
      surplus_b: number
      status: "pass" | "warning" | "fail"
    }>
  }
  deposit_concentration: {
    top_20: Array<{
      rank: number
      name: string
      type: string
      balance_m: number
      pct_total: number
      insured: boolean
      risk_score: number
    }>
    by_type: Array<{
      type: string
      balance_b: number
      pct: number
      count: number
      risk: "low" | "medium" | "high"
    }>
    uninsured_total_b: number
    uninsured_pct: number
  }
  nii_sensitivity: {
    scenarios: Array<{
      label: string
      nii_impact_m: number
      nii_pct_change: number
    }>
    monthly_impact_100bps: number[]
    monthly_impact_200bps: number[]
    month_labels: string[]
  }
  deposit_runoff: {
    months: number[]
    contractual: number[]
    behavioral: number[]
    stress_mild: number[]
    stress_moderate: number[]
    stress_severe: number[]
  }
}

async function fetchLcrData(): Promise<LcrData> {
  const res = await fetch("/api/lcr")
  if (!res.ok) throw new Error("Failed to fetch LCR data")
  return res.json()
}

export function useLcrData() {
  const { data, error, isLoading, isValidating, mutate } = useSWR(
    "lcr-data",
    fetchLcrData,
    { revalidateOnFocus: false, dedupingInterval: 30000 }
  )

  return {
    data,
    error,
    isLoading,
    isValidating,
    refresh: () => mutate(),
  }
}
