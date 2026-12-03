// Same-origin API layer. FastAPI serves the SPA and exposes /api/*.
export async function apiGet<T = any>(path: string): Promise<T> {
  const r = await fetch(`/api${path}`);
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
}

export async function apiPost<T = any>(path: string, body?: any): Promise<T> {
  const r = await fetch(`/api${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
}

// ---- formatting helpers ----
export const fmtUSD = (n: number, opts: Intl.NumberFormatOptions = {}) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
    ...opts,
  }).format(n ?? 0);

export const fmtBig = (n: number) => {
  n = n ?? 0;
  if (n >= 1e9) return `$${(n / 1e9).toFixed(2)}B`;
  if (n >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
  if (n >= 1e3) return `$${(n / 1e3).toFixed(0)}K`;
  return `$${n.toFixed(0)}`;
};

export const fmtNum = (n: number) =>
  new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(n ?? 0);

// Truncate a long on-chain hash for display (keeps the head and tail, like a block explorer).
export const shortHash = (h?: string, head = 10, tail = 8) =>
  h && h.length > head + tail + 1 ? `${h.slice(0, head)}…${h.slice(-tail)}` : h ?? "";
