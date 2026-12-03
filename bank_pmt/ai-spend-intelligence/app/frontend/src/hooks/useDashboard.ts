import useSWR from "swr"
import { fetchDashboard } from "../lib/api"
import type { Dashboard } from "../lib/types"

export function useDashboard() {
  const { data, error, isLoading, isValidating, mutate } = useSWR<Dashboard>(
    "dashboard", fetchDashboard,
    { revalidateOnFocus: false, dedupingInterval: 30000 }
  )
  return { data, error, isLoading, isValidating, refresh: () => mutate() }
}
