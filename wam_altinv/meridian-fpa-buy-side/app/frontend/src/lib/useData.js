import { useState, useEffect } from 'react'
import { fetchJson } from './api.js'

// Module-level cache shared across the whole app, keyed by request path. The backend data
// is static between reloads, so once a path has been fetched, revisiting a tab (P&L ->
// Balance Sheet -> Cash Flow and back) is instant instead of re-hitting the warehouse.
const _cache = new Map()      // path -> { rows, sql }
const _inflight = new Map()   // path -> Promise (dedupes concurrent fetches of the same path)

// Fetch a {rows, sql} path through the shared cache (deduped, memoized). Exported as
// loadCached for views that fetch imperatively (not via the useData hook).
export function loadCached(path) {
  if (_cache.has(path)) return Promise.resolve(_cache.get(path))
  if (_inflight.has(path)) return _inflight.get(path)
  const p = fetchJson(path)
    .then((r) => { _cache.set(path, r); _inflight.delete(path); return r })
    .catch((e) => { _inflight.delete(path); throw e })
  _inflight.set(path, p)
  return p
}
const load = loadCached

// Warm the cache for a path without rendering it — used to prefetch sibling tabs so they're
// ready before the user clicks. Failures are swallowed (prefetch is best-effort).
export function prefetch(paths) {
  for (const path of [].concat(paths)) load(path).catch(() => {})
}

// Drop cached results (all, or a specific path) — call after a write-back so the next read
// reflects the change.
export function invalidate(path) {
  if (path) { _cache.delete(path); _inflight.delete(path) }
  else { _cache.clear(); _inflight.clear() }
}

// Fetch a {rows, sql} endpoint; returns {data, sql, loading, error}. Served instantly from
// the module cache on repeat visits.
export function useData(path) {
  const cached = _cache.get(path)
  const [state, setState] = useState(
    cached
      ? { data: cached.rows, sql: cached.sql, loading: false, error: null }
      : { data: null, sql: null, loading: true, error: null }
  )
  useEffect(() => {
    let alive = true
    const hit = _cache.get(path)
    if (hit) {
      setState({ data: hit.rows, sql: hit.sql, loading: false, error: null })
      return
    }
    setState((s) => ({ ...s, loading: true, error: null }))
    load(path)
      .then((r) => alive && setState({ data: r.rows, sql: r.sql, loading: false, error: null }))
      .catch((e) => alive && setState({ data: null, sql: null, loading: false, error: e.message }))
    return () => { alive = false }
  }, [path])
  return state
}
