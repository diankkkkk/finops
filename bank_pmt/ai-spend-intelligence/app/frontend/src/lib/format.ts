// money helpers — base unit is $K/month (mirrors the wireframe)
export function fmtK(k: number): string {
  const s = k < 0 ? "-" : ""
  const a = Math.abs(k)
  if (a >= 1000) {
    const v = (a / 1000).toFixed(2).replace(/0$/, "").replace(/\.$/, "")
    return `${s}$${v}M`
  }
  return `${s}$${Math.round(a)}K`
}
export function fmtM(m: number): string {
  return m >= 100 ? `$${Math.round(m)}M` : `$${m.toFixed(1)}M`
}
export function pct(v: number, dp = 1): string {
  return `${v.toFixed(dp)}%`
}
export function compactInt(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2).replace(/0$/, "").replace(/\.$/, "")}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1).replace(/\.0$/, "")}K`
  return String(n)
}
