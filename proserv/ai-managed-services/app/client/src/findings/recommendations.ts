/**
 * Recommendation derivation — pure functions that turn a Finding (+ its
 * remediation paths + the client scorecard) into the human-in-the-loop
 * decision surfaces: an AI prescription and (for a client) a breach-prevention
 * plan.
 *
 * Everything here is derived from fields already on the finding / scorecard —
 * no extra fetch — so the Briefing card, the drawer, and the Client Profile
 * all read from one source of truth.
 */
import type { Finding, ClientScorecard } from '@/shared/types';

const usd = (n: number) =>
  '$' + Number(n).toLocaleString(undefined, { maximumFractionDigits: 0 });

/** Keep client names short in dense cards: "Meridian Trust" → "Meridian". */
const abbrev = (name: string) => name.split(' ')[0];

/** Short "what to do first" line — the top path's title if we have it. */
export function primaryRecommendation(f: Finding, topPathTitle?: string): string {
  // Top evidence-ranked action, else the finding's own (pipeline-computed) action.
  return topPathTitle ?? f.recommendedAction ?? f.topAction ?? '';
}

export type AiPrescription = {
  primary: string;
  /** Computed "why" line; '' when the finding has no handoff metric. */
  why: string;
  risk: string;
  /** Benchmark line from the finding's own computed benchmark; '' if none. */
  benchmark: string;
};

/** The AI-prescription content for a finding — every clause from computed fields. */
export function aiPrescription(
  f: Finding,
  opts: { topPathTitle?: string } = {},
): AiPrescription {
  const rc = f.rootCause;
  const hpi = f.handoffsPerIncident;
  const norm = f.cohortNorm;
  let why = f.summary;
  if (hpi > 0 && norm > 0) {
    const vol =
      rc?.volumeChangePct != null
        ? `; volume ${rc.volumeChangePct > 0 ? '+' : ''}${rc.volumeChangePct}%`
        : '';
    const verdict = rc?.routingNotDemand === true ? ' — routing, not demand' : '';
    why = `Handoffs ${hpi} vs ${norm} norm${vol}${verdict}.`;
  }
  const breachName = rc?.breachClient ?? null;
  const risk =
    f.breachWindowDays != null
      ? `${breachName ? `${abbrev(breachName)} breaches` : 'SLA breach'} in ${f.breachWindowDays}d${
          f.creditsExposedUsd > 0 ? ` · ${usd(f.creditsExposedUsd)}` : ''
        }.`
      : f.creditsExposedUsd > 0
        ? `${usd(f.creditsExposedUsd)} exposure compounding.`
        : '';
  const benchmark =
    rc?.benchmarkClient && rc.benchmarkHpi != null
      ? `${abbrev(rc.benchmarkClient)} runs this at ${rc.benchmarkHpi} handoffs${
          rc.benchmarkIntakeDesign ? ` (${rc.benchmarkIntakeDesign} intake)` : ''
        }`
      : '';
  return {
    primary: primaryRecommendation(f, opts.topPathTitle),
    why,
    risk,
    benchmark,
  };
}

export type BreachPrevention = {
  daysToBreach: number | null;
  creditsExposed: string;
  intervention: string;
  escalateNow: boolean;
  deadline: string;
};

/**
 * Breach-prevention plan for a client. The escalate-now threshold is the
 * `breach_escalate_now_days` rule; the intervention is the client's own top
 * open-finding action (AI/computed), never a scripted fix.
 */
export function breachPrevention(
  client: ClientScorecard,
  opts: { escalateDays: number | null; topAction: string | null },
): BreachPrevention {
  const days = client.breachWindowDays;
  const atRisk = client.healthStatus === 'at_risk';
  const urgent = days != null && opts.escalateDays != null && days <= opts.escalateDays;
  const escalateNow = atRisk && urgent;
  const intervention = atRisk
    ? opts.topAction
      ? `${escalateNow ? 'Escalate now and ' : ''}${opts.topAction.charAt(0).toLowerCase()}${opts.topAction.slice(1)}.`
      : 'Escalate to the account owner and open a remediation plan.'
    : 'Monitor; no executive intervention needed this week.';
  const deadline = urgent ? 'This week' : atRisk ? 'This sprint' : '—';
  return {
    daysToBreach: days,
    creditsExposed: usd(client.creditsExposedUsd),
    intervention,
    escalateNow,
    deadline,
  };
}
