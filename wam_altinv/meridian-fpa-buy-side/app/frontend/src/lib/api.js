// API client + formatters shared across views.

export async function fetchJson(path) {
  const res = await fetch(path)
  if (!res.ok) {
    let detail
    try { detail = (await res.json()).detail } catch { detail = res.statusText }
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return res.json()  // { rows, sql }
}

// --- formatters ----------------------------------------------------------------------
export const usd = (v, opts = {}) => {
  if (v == null) return '—'
  const n = Number(v)
  const abs = Math.abs(n)
  if (opts.compact) {
    if (abs >= 1e9) return `$${(n / 1e9).toFixed(2)}B`
    if (abs >= 1e6) return `$${(n / 1e6).toFixed(1)}M`
    if (abs >= 1e3) return `$${(n / 1e3).toFixed(0)}K`
  }
  return n.toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })
}

export const bps = (v) => (v == null ? '—' : `${Number(v).toFixed(1)} bps`)
export const pct = (v) => (v == null ? '—' : `${Number(v).toFixed(1)}%`)
export const signed = (v, fmt) => {
  const n = Number(v)
  const s = fmt ? fmt(Math.abs(n)) : Math.abs(n)
  return `${n >= 0 ? '+' : '−'}${s}`
}
