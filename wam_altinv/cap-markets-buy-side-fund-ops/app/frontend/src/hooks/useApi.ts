import { useState, useEffect, useCallback, useRef } from 'react';

// ---------------------------------------------------------------------------
// Global in-memory cache – survives component unmount/remount, cleared on
// page reload.  Entries expire after TTL_MS.
// ---------------------------------------------------------------------------
const TTL_MS = 5 * 60 * 1000; // 5 minutes
const cache = new Map<string, { data: unknown; ts: number }>();

// Query engine is fixed to Lakebase (SQL Warehouse remains the backend's
// automatic fallback via run_query, but there is no user-facing choice).
export const queryEngine: 'lakebase' | 'warehouse' = 'lakebase';

// Global AI model preference — persisted in localStorage, included in X-AI-Model header
export let aiModel: string =
  (typeof localStorage !== 'undefined' && localStorage.getItem('aiModel')) || 'databricks-claude-sonnet-4-6';

export function setAiModel(model: string) {
  aiModel = model;
  if (typeof localStorage !== 'undefined') localStorage.setItem('aiModel', model);
}

/** Get standard headers for AI fetch calls (includes query engine + AI model). */
export function getAIHeaders(): Record<string, string> {
  return {
    'Content-Type': 'application/json',
    'X-Query-Engine': queryEngine,
    'X-AI-Model': aiModel,
  };
}

function getCached<T>(key: string): T | undefined {
  const entry = cache.get(key);
  if (!entry) return undefined;
  if (Date.now() - entry.ts > TTL_MS) {
    cache.delete(key);
    return undefined;
  }
  return entry.data as T;
}

function setCache(key: string, data: unknown) {
  cache.set(key, { data, ts: Date.now() });
}

export function clearCache() {
  cache.clear();
}

/** Invalidate one or more cache entries by URL (exact match or prefix). */
export function clearCacheKey(prefix: string) {
  for (const key of cache.keys()) {
    if (key === prefix || key.startsWith(prefix)) cache.delete(key);
  }
}

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------
export function useApi<T>(url: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(() => {
    // Initialise from cache synchronously so remounted components render instantly
    if (url) {
      const cached = getCached<T>(url);
      if (cached !== undefined) return cached;
    }
    return null;
  });
  const [loading, setLoading] = useState(() => {
    if (url && getCached(url) !== undefined) return false;
    return !!url;
  });
  const [error, setError] = useState<string | null>(null);
  const urlRef = useRef(url);
  urlRef.current = url;

  const fetchData = useCallback(async (force = false) => {
    if (!url) return;

    if (force) {
      // Bypass and invalidate the cache so we re-query the backend.
      cache.delete(url);
    } else {
      // Use cache if available (still fresh)
      const cached = getCached<T>(url);
      if (cached !== undefined) {
        setData(cached);
        setLoading(false);
        return;
      }
    }

    setLoading(true);
    setError(null);
    // NOTE: Do NOT clear data here — keep stale data visible while re-fetching.
    // Consumers can overlay a loading indicator on existing content.
    try {
      const res = await fetch(url, { headers: { 'X-Query-Engine': queryEngine } });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}: ${res.statusText}`);
      }
      const json = await res.json();
      // Only update state if the url hasn't changed while we were fetching
      if (urlRef.current === url) {
        setCache(url, json);
        setData(json);
      }
    } catch (err: unknown) {
      if (urlRef.current === url) {
        const message = err instanceof Error ? err.message : 'Unknown error';
        setError(message);
      }
    } finally {
      if (urlRef.current === url) {
        setLoading(false);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, ...deps]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // refetch() forces a fresh network fetch (bypasses + invalidates the cache).
  const refetch = useCallback(() => fetchData(true), [fetchData]);

  return { data, loading, error, refetch };
}

export function formatCurrency(value: number | string | null | undefined, inMillions = true): string {
  if (value === null || value === undefined) return '--';
  const num = Number(value);
  if (isNaN(num)) return '--';
  if (inMillions) {
    const abs = Math.abs(num);
    if (abs >= 1_000_000_000) {
      const b = num / 1_000_000_000;
      return `$${b.toFixed(2)}B`;
    }
    const m = num / 1_000_000;
    return `$${m.toFixed(2)}M`;
  }
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(num);
}

const MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export function formatPeriod(period: string): string {
  const [year, month] = period.split('-');
  const monthIdx = parseInt(month, 10) - 1;
  if (monthIdx < 0 || monthIdx > 11 || !year) return period;
  return `${MONTH_NAMES[monthIdx]}-${year}`;
}

export function formatPct(value: number | string | null | undefined): string {
  if (value === null || value === undefined) return '--';
  const num = Number(value);
  if (isNaN(num)) return '--';
  return `${num >= 0 ? '+' : ''}${num.toFixed(1)}%`;
}
