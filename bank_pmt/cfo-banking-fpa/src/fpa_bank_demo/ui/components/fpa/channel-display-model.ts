/**
 * Display helpers for Channel Performance funnel grid
 * (Act / Plan / Var per stage). API rows omit plan volumes; we derive **plan** from **actual**
 * using mock variance shapes so Act/Plan/Var columns read clearly.
 */
import type { ChannelFunnelRow } from "@/lib/fpa-api";

export type RagTone = "green" | "amber" | "red" | "neutral";

export type MetricVariances = {
  applications: number;
  booked_accounts: number;
  active_accounts: number;
  spend: number;
};

/** Target variance (actual vs plan) ≈ v means plan = actual / (1 + v). */
export const MOCK_VARIANCE_BY_SLUG: Record<string, MetricVariances> = {
  digital: {
    applications: -0.1204,
    booked_accounts: -0.12,
    active_accounts: -0.09,
    spend: -0.03,
  },
  direct_mail: {
    applications: 0.03,
    booked_accounts: 0.05,
    active_accounts: 0.07,
    spend: 0.09,
  },
  paid_media: {
    applications: -0.08,
    booked_accounts: -0.08,
    active_accounts: -0.05,
    spend: 0,
  },
  affiliate: {
    applications: -0.18,
    booked_accounts: -0.17,
    active_accounts: -0.21,
    spend: -0.24,
  },
  branch: {
    applications: -0.27,
    booked_accounts: -0.35,
    active_accounts: -0.05,
    spend: 1.5,
  },
};

const DEFAULT_VAR: MetricVariances = {
  applications: 0,
  booked_accounts: 0,
  active_accounts: 0,
  spend: 0,
};

export function slugFromChannelName(name: string): string {
  const n = name.toLowerCase();
  if (n.includes("digital")) return "digital";
  if (n.includes("direct mail")) return "direct_mail";
  if (n.includes("paid")) return "paid_media";
  if (n.includes("affiliate")) return "affiliate";
  if (n.includes("branch")) return "branch";
  return "other";
}

export function varianceShapeForSlug(slug: string): MetricVariances {
  return MOCK_VARIANCE_BY_SLUG[slug] ?? DEFAULT_VAR;
}

export type DerivedPlans = {
  applications_plan: number;
  booked_plan: number;
  active_plan: number;
  spend_plan_usd: number;
};

export function derivePlans(row: ChannelFunnelRow, slug: string): DerivedPlans {
  const v = varianceShapeForSlug(slug);
  const safe = (actual: number, frac: number) => {
    const den = 1 + frac;
    if (Math.abs(den) < 1e-6) return Math.round(actual);
    return Math.max(0, Math.round(actual / den));
  };
  return {
    applications_plan: safe(row.applications, v.applications),
    booked_plan: safe(row.booked_accounts, v.booked_accounts),
    active_plan: safe(row.active_accounts, v.active_accounts),
    spend_plan_usd: safe(row.new_account_spend_usd, v.spend),
  };
}

export function variancePct(actual: number, plan: number): number {
  if (plan === 0) return 0;
  return ((actual - plan) / plan) * 100;
}

/** Volume metrics: higher actual vs plan is better (green). Spend: same (more acquisition spend vs plan = green in mock). */
export function ragForVolumeVariance(pct: number): RagTone {
  if (pct > 0.5) return "green";
  if (pct < -0.5) return "red";
  return "amber";
}

/** CPA: lower actual vs plan is better */
export function ragForCpaVariance(actualCpa: number, planCpa: number): RagTone {
  if (actualCpa <= planCpa * 1.02) return "green";
  if (actualCpa <= planCpa * 1.08) return "amber";
  return "red";
}

export function formatCompactCount(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 10_000) return `${(n / 1_000).toFixed(1)}K`;
  return n.toLocaleString();
}

export function formatSpendUsd(usd: number): string {
  if (usd >= 1_000_000_000) return `$${(usd / 1_000_000_000).toFixed(2)}B`;
  if (usd >= 1_000_000) return `$${Math.round(usd / 1_000_000)}M`;
  if (usd >= 10_000) return `$${Math.round(usd / 1_000)}K`;
  return `$${usd.toFixed(0)}`;
}

/** Dot / bar accent colors — aligned with mock channel hues */
export function channelAccentClass(slug: string): string {
  switch (slug) {
    case "digital":
      return "bg-indigo-500";
    case "direct_mail":
      return "bg-emerald-500";
    case "paid_media":
      return "bg-amber-500";
    case "affiliate":
      return "bg-violet-400";
    case "branch":
      return "bg-sky-400";
    default:
      return "bg-muted-foreground";
  }
}

export type FunnelStageTotals = {
  applications: number;
  booked_accounts: number;
  active_accounts: number;
  spend_usd: number;
};

export function funnelTotals(rows: ChannelFunnelRow[]): {
  actual: FunnelStageTotals;
  plan: FunnelStageTotals;
} {
  let aApps = 0,
    aBook = 0,
    aAct = 0,
    aSpend = 0;
  let pApps = 0,
    pBook = 0,
    pAct = 0,
    pSpend = 0;

  for (const r of rows) {
    const slug = slugFromChannelName(r.channel);
    const d = derivePlans(r, slug);
    aApps += r.applications;
    aBook += r.booked_accounts;
    aAct += r.active_accounts;
    aSpend += r.new_account_spend_usd;
    pApps += d.applications_plan;
    pBook += d.booked_plan;
    pAct += d.active_plan;
    pSpend += d.spend_plan_usd;
  }

  return {
    actual: {
      applications: aApps,
      booked_accounts: aBook,
      active_accounts: aAct,
      spend_usd: aSpend,
    },
    plan: {
      applications: pApps,
      booked_accounts: pBook,
      active_accounts: pAct,
      spend_usd: pSpend,
    },
  };
}
