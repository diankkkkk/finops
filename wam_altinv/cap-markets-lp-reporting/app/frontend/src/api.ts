export async function get<T>(path: string): Promise<T> {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path} -> ${r.status}`);
  return r.json();
}
export async function post<T>(path: string): Promise<T> {
  const r = await fetch(path, { method: "POST" });
  if (!r.ok) throw new Error(`${path} -> ${r.status}`);
  return r.json();
}
export const money = (v: any, dp = 1) => {
  const n = Number(v ?? 0);
  if (Math.abs(n) >= 1e9) return `$${(n / 1e9).toFixed(dp)}B`;
  if (Math.abs(n) >= 1e6) return `$${(n / 1e6).toFixed(dp)}M`;
  if (Math.abs(n) >= 1e3) return `$${(n / 1e3).toFixed(0)}K`;
  return `$${n.toFixed(0)}`;
};
export const pct = (v: any, dp = 2) => (v === null || v === undefined ? "—" : `${Number(v).toFixed(dp)}%`);
export const num = (v: any, dp = 2) => (v === null || v === undefined ? "—" : Number(v).toFixed(dp));
