/** Pure helper: derive "Suggested Talking Points" for an opportunity from the
 *  household's real signals (recent relationship activity + opportunity fields)
 *  instead of fixed literals. No React, no DOM — node/vitest-testable. */

import { fmtMoney, fmtPct } from '../../lib/format';

export interface TalkingPointActivity {
  activity_date?: string;
  event?: string;
  actor?: string;
  icon_type?: string;
}

export interface TalkingPointOpp {
  title?: string;
  conversion_prob?: number;
  responsiveness?: string;
  held_away_value?: number;
  managed_value?: number;
  total_potential?: number;
  engagement_score?: number;
}

export interface TalkingPointSignals {
  liquidity_signal?: string;
  nextgen_signal?: string;
  philanthropic_signal?: string;
}

/**
 * Build 3–5 talking points that reference concrete signals. Prefers recent
 * activity events; always folds in opportunity context (title, conversion
 * probability / responsiveness, held-away vs. total potential). Falls back to
 * derived defaults built from the opportunity when activity is sparse — never
 * returns an empty array.
 */
export function deriveTalkingPoints(
  activity: TalkingPointActivity[] | null | undefined,
  opp: TalkingPointOpp | null | undefined,
  signals?: TalkingPointSignals | null
): string[] {
  const rows = (activity ?? []).filter((a) => a && (a.event ?? '').trim().length > 0);
  const points: string[] = [];

  const title = (opp?.title ?? '').trim() || 'this relationship expansion opportunity';

  // 1) Reference the most recent activity events / actors when present.
  for (const a of rows.slice(0, 2)) {
    const actor = (a.actor ?? '').trim();
    const event = (a.event ?? '').trim();
    if (actor) {
      points.push(`Follow up on ${actor}'s note: "${event}".`);
    } else {
      points.push(`Reference recent activity: "${event}".`);
    }
  }

  // 2) Anchor on the opportunity itself.
  points.push(`Frame the conversation around ${title}.`);

  // 3) Cite conversion probability / responsiveness if we have them.
  const prob = opp?.conversion_prob;
  const responsiveness = (opp?.responsiveness ?? '').trim();
  if (typeof prob === 'number' && !Number.isNaN(prob) && prob > 0) {
    const respLabel = responsiveness ? `${responsiveness.toLowerCase()} responsiveness` : 'strong momentum';
    points.push(`Lead with the ${fmtPct(prob)} conversion probability and ${respLabel} to prioritize outreach.`);
  } else if (responsiveness) {
    points.push(`Acknowledge the household's ${responsiveness.toLowerCase()} responsiveness when scheduling.`);
  }

  // 4) Held-away / total-potential capture angle.
  const heldAway = Number(opp?.held_away_value ?? 0);
  const totalPotential = Number(opp?.total_potential ?? 0);
  if (heldAway > 0) {
    const potentialClause =
      totalPotential > 0 ? ` toward the ${fmtMoney(totalPotential, { decimals: 1 })} total potential` : '';
    points.push(
      `Discuss consolidating the ${fmtMoney(heldAway, { decimals: 1 })} in held-away assets${potentialClause}.`
    );
  }

  // 5) Fold in family-specific signals (liquidity / next-gen / philanthropy)
  //    when present — these stay coaching-style advisor guidance for the page.
  if (signals) {
    if ((signals.liquidity_signal ?? '').trim()) {
      points.push(`Raise the liquidity signal: ${signals.liquidity_signal!.trim()}.`);
    }
    if ((signals.nextgen_signal ?? '').trim()) {
      points.push(`Raise the next-generation angle: ${signals.nextgen_signal!.trim()}.`);
    }
    if ((signals.philanthropic_signal ?? '').trim()) {
      points.push(`Raise the philanthropic opportunity: ${signals.philanthropic_signal!.trim()}.`);
    }
  }

  // Fallback so the section is never empty / too thin and never regresses to
  // the old fixed literals — top up with sensible derived defaults built from
  // the opportunity until we have at least 3 points.
  const derivedDefaults = [
    'Highlight integrated trust and estate solutions for multi-generational planning.',
    'Explore centralizing governance and reporting across the family entities.',
    `Reinforce the value of consolidating advisory relationships around ${title}.`,
  ];
  for (const d of derivedDefaults) {
    if (points.length >= 3) break;
    if (!points.includes(d)) points.push(d);
  }

  // Keep it to 3–5 points.
  return points.slice(0, 5);
}
