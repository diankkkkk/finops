/** Compact USD notional, e.g. 4265507489 -> "$4.27B". */
export function usdCompact(v: number | null | undefined): string {
  if (v == null) return '—'
  const abs = Math.abs(v)
  if (abs >= 1e9) return `$${(v / 1e9).toFixed(2)}B`
  if (abs >= 1e6) return `$${(v / 1e6).toFixed(1)}M`
  if (abs >= 1e3) return `$${(v / 1e3).toFixed(0)}K`
  return `$${v.toFixed(0)}`
}

/** Plain USD with thousands separators, e.g. "$24,316". */
export function usd(v: number | null | undefined): string {
  if (v == null) return '—'
  return `$${Math.round(v).toLocaleString('en-US')}`
}

/** Parse a JSON-encoded array<string> column into a string[]. */
export function parseArr(v: string | null | undefined): string[] {
  if (!v) return []
  try {
    const p = JSON.parse(v)
    return Array.isArray(p) ? p.map(String) : []
  } catch {
    return []
  }
}

export function intc(v: number | null | undefined): string {
  if (v == null) return '—'
  return v.toLocaleString('en-US')
}
