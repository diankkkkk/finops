/**
 * Latest market date in the lakehouse (MAX(date) of equity_prices_daily).
 *
 * Saved AI tiles (see agent-fixtures.ts) are stamped with this date when
 * they are generated. After `scripts/refresh-data.sh` loads newer prices,
 * the date moves on and every older tile is treated as a miss, so the
 * page never shows a brief written against last month's numbers.
 *
 * One query per page load, shared by every tile. Resolves to null if the
 * query fails or is slow; callers then keep their saved tiles as-is.
 */

const TIMEOUT_MS = 5_000;

let pending: Promise<string | null> | null = null;

async function query(): Promise<string | null> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const res = await fetch("/api/sql/execute/", {
      method: "POST",
      signal: controller.signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        sql: "SELECT CAST(MAX(date) AS STRING) AS as_of FROM equity_prices_daily",
      }),
    });
    if (!res.ok) return null;
    const data = (await res.json()) as { rows?: unknown[][] };
    const v = data.rows?.[0]?.[0];
    return typeof v === "string" && v ? v : null;
  } catch {
    return null;
  } finally {
    window.clearTimeout(timer);
  }
}

export function getDataAsOf(): Promise<string | null> {
  if (typeof window === "undefined") return Promise.resolve(null);
  pending ??= query();
  return pending;
}
