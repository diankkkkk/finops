/** Agentic-insight derivation for the Managed Assets drill-down. Pure + node-testable
 *  — no React, no DOM. These replace the screenshot's "Active Alerts" panel with
 *  four data-grounded, deterministic insights (no LLM). Each is derived from data
 *  the page already queries, so numbers always agree with the cards above.
 *
 *  Meridian Partners GFO framing: consolidated view of assets in and out of custody,
 *  held-away aggregation, non-liquid asset management, and manager oversight. */

import { fmtMoney, fmtPct, type Tone } from '../../lib/format';

export type InsightKind = 'consolidation' | 'concentration' | 'liquidity' | 'oversight';

export interface AssetInsight {
  kind: InsightKind;
  eyebrow: string;
  title: string;
  body: string;
  chipLabel: string;
  chipValue: string;
  tone: Tone;
}

/** Minimal row shapes the helpers read — deliberately structural so callers can
 *  pass raw query rows (whose numerics may arrive as strings from the warehouse). */
export interface AssetCategoryRow {
  category: string;
  managed_value: number | string;
  held_away_value: number | string;
}
export interface ComplexAssetRow {
  asset_class: string;
  value: number | string;
  pct: number | string;
}
export interface LiquidityRow {
  available: number | string;
  sufficiency_note?: string;
}
export interface HoldingRow {
  name: string;
  risk_flag?: string;
}

const num = (v: number | string | undefined | null): number => {
  const n = Number(v);
  return Number.isFinite(n) ? n : 0;
};

/** Held-away consolidation: outside assets vs. what Meridian manages today. Frames the
 *  wallet-share gap as a consolidation opportunity (Meridian held-away aggregation). */
export function consolidationInsight(categories: AssetCategoryRow[]): AssetInsight | null {
  const managed = categories.reduce((s, c) => s + num(c.managed_value), 0);
  const heldAway = categories.reduce((s, c) => s + num(c.held_away_value), 0);
  if (heldAway <= 0) return null;
  const total = managed + heldAway;
  const heldAwayPct = total > 0 ? Math.round((heldAway / total) * 100) : 0;
  return {
    kind: 'consolidation',
    eyebrow: 'Held-Away Consolidation',
    title: `${fmtMoney(heldAway, { decimals: 1 })} sits outside Meridian Partners`,
    body: `An estimated ${fmtMoney(heldAway, {
      decimals: 1,
    })} (${heldAwayPct}% of total assets) is held away with competitive firms. Consolidating it under a single book of record deepens the relationship and unlocks coordinated oversight, reporting, and lending.`,
    chipLabel: 'Held-away',
    chipValue: fmtMoney(heldAway, { decimals: 1 }),
    tone: 'warning',
  };
}

/** Concentration risk: largest complex/illiquid slice at or above a threshold
 *  (single-stock, brand equity, closely-held business). */
export function concentrationInsight(complex: ComplexAssetRow[], thresholdPct = 40): AssetInsight | null {
  if (!complex.length) return null;
  const top = complex.reduce((best, c) => (num(c.pct) > num(best.pct) ? c : best));
  const pct = num(top.pct);
  if (pct < thresholdPct) return null;
  return {
    kind: 'concentration',
    eyebrow: 'Concentration Risk',
    title: `${top.asset_class} is ${fmtPct(pct)} of complex assets`,
    body: `A single position — ${top.asset_class} at ${fmtMoney(num(top.value), {
      decimals: 1,
    })} — drives ${fmtPct(pct)} of the illiquid book. Diversification, hedging, or a staged monetization plan warrants a review with the family.`,
    chipLabel: top.asset_class,
    chipValue: fmtPct(pct),
    tone: pct >= 60 ? 'critical' : 'warning',
  };
}

/** Illiquidity vs. available liquidity: illiquid complex assets against on-hand
 *  liquidity. Meridian angle: monetize / borrow against illiquid assets without disrupting
 *  the investment strategy. */
export function liquidityInsight(complex: ComplexAssetRow[], liquidity: LiquidityRow[]): AssetInsight | null {
  const illiquid = complex.reduce((s, c) => s + num(c.value), 0);
  if (illiquid <= 0) return null;
  const available = liquidity.reduce((s, l) => s + num(l.available), 0);
  const note = liquidity.find((l) => l.sufficiency_note)?.sufficiency_note ?? '';
  return {
    kind: 'liquidity',
    eyebrow: 'Illiquidity & Liquidity',
    title: `${fmtMoney(illiquid, { decimals: 1 })} illiquid vs. ${fmtMoney(available, { decimals: 1 })} liquid`,
    body: `${fmtMoney(illiquid, {
      decimals: 1,
    })} is held in illiquid complex assets against ${fmtMoney(available, {
      decimals: 1,
    })} of readily available liquidity.${note ? ` ${note}.` : ''} Credit secured by these assets can fund planning actions without forcing a sale.`,
    chipLabel: 'Available',
    chipValue: fmtMoney(available, { decimals: 1 }),
    tone: 'neutral',
  };
}

/** Alt-manager oversight: holdings flagged alert/watch for manager due diligence. */
export function oversightInsight(holdings: HoldingRow[]): AssetInsight | null {
  const flagged = holdings.filter((h) => h.risk_flag === 'alert' || h.risk_flag === 'watch');
  if (!flagged.length) return null;
  const alerts = flagged.filter((h) => h.risk_flag === 'alert');
  const lead = (alerts[0] ?? flagged[0]).name;
  return {
    kind: 'oversight',
    eyebrow: 'Alt-Manager Oversight',
    title: `${flagged.length} position${flagged.length > 1 ? 's' : ''} flagged for manager review`,
    body: `${flagged.length} alternative position${flagged.length > 1 ? 's need' : ' needs'} due-diligence review — led by ${lead}. Covenant, NAV, and non-accrual signals from the documents feed suggest a check-in with the manager.`,
    chipLabel: alerts.length ? 'Alerts' : 'Watch',
    chipValue: String(flagged.length),
    tone: alerts.length ? 'critical' : 'warning',
  };
}

/** Assemble the ordered list of insights that apply to this household (nulls
 *  dropped). Order: consolidation → concentration → liquidity → oversight. */
export function buildAssetInsights(input: {
  categories: AssetCategoryRow[];
  complex: ComplexAssetRow[];
  liquidity: LiquidityRow[];
  holdings: HoldingRow[];
}): AssetInsight[] {
  return [
    consolidationInsight(input.categories),
    concentrationInsight(input.complex),
    liquidityInsight(input.complex, input.liquidity),
    oversightInsight(input.holdings),
  ].filter((i): i is AssetInsight => i !== null);
}
