/** Pure helper: compose an advisor-voice outreach draft from the opportunity's
 *  themes. It reads as a first-person note the advisor could send verbatim —
 *  it NEVER echoes the internal coaching phrasing of the on-page talking points
 *  (e.g. "Frame the…", "Lead with…", "Discuss consolidating…"). No React, no
 *  DOM — node/vitest-testable.
 *
 *  Shared by the Opportunity Detail page (B1) and the Agent Orchestration page
 *  (B2) so the draft the advisor sends is grounded in the same derived themes,
 *  translated into client-facing prose. */

export interface ContextualDraftOpp {
  title?: string;
  responsiveness?: string;
}

const CLOSING = 'Would you have 30 minutes in the next week or two to connect?';
const SIGNOFF = 'Warm regards,';

/**
 * Translate an internal talking point into an advisor-voice, client-facing
 * sentence by recognizing the theme via keywords. Returns null for points that
 * are internal-only (conversion/responsiveness/momentum coaching) or that don't
 * map to a client-facing topic — those are never echoed into the draft.
 */
export function topicFromPoint(point: string): string | null {
  const p = (point ?? '').toLowerCase();
  if (!p.trim()) return null;

  // Internal-only signals — never surfaced to the client.
  if (p.includes('conversion') || p.includes('responsiveness') || p.includes('momentum')) {
    return null;
  }
  if (p.includes('held-away') || p.includes('held away') || p.includes('consolidat')) {
    return "I'd also like to talk through consolidating the assets you hold elsewhere so we can manage the full picture together.";
  }
  if (p.includes('trust') || p.includes('estate') || p.includes('qtip')) {
    return "I've been reviewing your trust and estate structure and have a few thoughts I'd like to share.";
  }
  if (p.includes('liquidity')) {
    return "With the recent liquidity in your plan, I think it's worth revisiting how those funds are positioned.";
  }
  if (p.includes('next-gen') || p.includes('next gen') || p.includes('next generation')) {
    return "I'd love to include the next generation in our planning conversations when the time is right.";
  }
  if (p.includes('philanthrop') || p.includes('gift') || p.includes('foundation')) {
    return 'If charitable giving is on your mind, I can share some structures that may fit your goals.';
  }
  // Entity-administration governance (distinct from next-gen family governance):
  // centralizing reporting/oversight across the family's entities.
  if (p.includes('governance') || p.includes('entities') || p.includes('reporting')) {
    return 'I can also walk you through options for centralizing oversight and reporting across your family entities.';
  }
  return null;
}

/** Map talking points → deduped advisor-voice topic sentences (skipping nulls). */
function topicSentences(talkingPoints: string[] | null | undefined): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of talkingPoints ?? []) {
    const s = topicFromPoint(raw ?? '');
    if (!s) continue;
    if (seen.has(s)) continue;
    seen.add(s);
    out.push(s);
    if (out.length >= 3) break;
  }
  return out;
}

/**
 * Compose an advisor-voice contextual draft entirely from the opportunity title
 * + mapped topic themes. Deterministic and idempotent: recomposing with the
 * same inputs (or feeding a prior output back in) yields the identical string.
 * `baseDraft` is used only as a fallback opening line when no topics map — its
 * coaching content is never appended verbatim.
 *
 * Signature kept as `buildContextualDraft(baseDraft, talkingPoints, opp)` for
 * compatibility with existing callers.
 */
export function buildContextualDraft(
  _baseDraft: string | null | undefined,
  talkingPoints: string[] | null | undefined,
  opp?: ContextualDraftOpp | null,
  advisor?: { name: string; title: string }
): string {
  const title = (opp?.title ?? '').trim() || 'expanding our relationship';
  const responsiveness = (opp?.responsiveness ?? '').trim();
  const topics = topicSentences(talkingPoints);
  const advisorName = advisor?.name ?? 'Alex Smith';
  const advisorTitle = advisor?.title ?? 'Financial Advisor, Meridian Partners';

  const opening = `I've been reviewing your relationship with Meridian Partners and see a meaningful opportunity around ${title}.`;
  const respLine = responsiveness
    ? `Given the ${responsiveness.toLowerCase()} engagement we've seen recently, I wanted to reach out personally.`
    : 'I wanted to reach out personally to see how we can build on it together.';

  const lines: string[] = ['Hi,', '', `${opening} ${respLine}`];

  if (topics.length > 0) {
    lines.push('');
    for (const t of topics) lines.push(t);
  }

  lines.push('', CLOSING, '', SIGNOFF, advisorName, advisorTitle);
  return lines.join('\n');
}
