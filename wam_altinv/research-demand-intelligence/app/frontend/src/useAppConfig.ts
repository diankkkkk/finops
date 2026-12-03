import { useEffect, useState } from 'react'
import { api, type AppConfig } from './api'

// Environment-derived config (brand, catalog, workspace, volume path) served by
// /api/config so nothing is baked into the build. Fetched once and cached at the
// module level, so any number of components can call useAppConfig() cheaply.
let cache: AppConfig | null = null
let inflight: Promise<AppConfig> | null = null

function load(): Promise<AppConfig> {
  if (cache) return Promise.resolve(cache)
  if (!inflight) inflight = api.config().then((c) => (cache = c))
  return inflight
}

export function useAppConfig(): AppConfig | null {
  const [cfg, setCfg] = useState<AppConfig | null>(cache)
  useEffect(() => {
    load().then(setCfg).catch(console.error)
  }, [])
  return cfg
}

// Neutral fallback so the UI never flashes an empty brand while config loads.
export function useBrand(): string {
  return useAppConfig()?.brand_name || 'Research'
}

export const brandSlug = (brand: string) =>
  brand.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'research'
