// Shared synthetic price seeds so the Terminal watchlist and the Market Pulse
// tape read consistently. These are deliberate, demo-stable reference levels;
// the Terminal derives a deterministic per-ticker change% from them.

export const SEED_PRICES: Record<string, number> = {
  HON: 142.18, EMR: 98.2, ROK: 268.4, MMM: 102.6, GE: 168.3,
  ETN: 312.7, PH: 615.2, ITW: 251.1, CAT: 348.9, DE: 402.5,
}

/** Deterministic fallback price for a ticker not in the seed table, derived
 *  from the ticker string so it stays stable across renders. */
export function priceFor(ticker: string): number {
  if (SEED_PRICES[ticker] != null) return SEED_PRICES[ticker]
  let h = 0
  for (let i = 0; i < ticker.length; i++) h = (h * 31 + ticker.charCodeAt(i)) % 100000
  return 40 + (h % 36000) / 100 // 40.00 – 400.00
}

/** Deterministic intraday change% for a ticker (stable, ±2.4%). Used by the
 *  conventional green-up/red-down LAST/CHG% columns in the Terminal. */
export function changeFor(ticker: string): number {
  let h = 7
  for (let i = 0; i < ticker.length; i++) h = (h * 17 + ticker.charCodeAt(i) * 13) % 100000
  return ((h % 480) / 100) - 2.4 // -2.40% .. +2.39%
}
