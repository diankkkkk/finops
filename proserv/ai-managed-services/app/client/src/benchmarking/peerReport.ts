/**
 * "Learn from a peer" comparison report — pure builder.
 *
 * Instead of "move FCR toward the median", the report names ONE comparable
 * client (same practice, same ITSM tool where possible, best first-contact
 * resolution), shows the operating choices where that peer does measurably
 * better, pulls the diagnosed causes from the focus client's own open findings,
 * and sizes the gap per month at current volume. Every number is read from
 * gold_client_scorecard / gold_client_ops_profile / gold_finding_root_causes —
 * nothing is modelled here beyond gap × volume arithmetic.
 */
import type { ClientScorecard, Finding, PeerCause, PeerDiff, PeerOps, PeerReport } from '@/shared/types';

/** Minimum gap for an operating difference to count (below this it's noise). */
const MIN_GAP = { kbPts: 5, autoPts: 5, queues: 0.1 };

type Row = Record<string, unknown>;
const num = (v: unknown): number | null => (v == null || v === '' ? null : Number.isFinite(Number(v)) ? Number(v) : null);
const str = (v: unknown): string | null => (v == null || v === '' ? null : String(v));
const pct = (n: number) => `${n.toFixed(1)}%`;

function opsFor(sc: ClientScorecard, ops: Row | undefined): PeerOps {
  return {
    client: sc.clientName,
    intake: str(ops?.intake_design),
    tool: str(ops?.itsm_tool),
    kbPct: num(ops?.kb_usage_pct),
    autoResolvePct: num(ops?.auto_resolve_pct),
    queuesPerIncident: num(ops?.avg_queues_per_incident),
    handoffs: sc.handoffsPerIncident,
    fcr: sc.fcrPct,
    costPerTicket: sc.costPerTicketUsd,
    backlog: sc.openBacklog,
    incidents30d: num(ops?.incidents_30d),
  };
}

/** Best same-practice peer for a client: same ITSM tool first, then highest FCR; must beat it on FCR. */
function bestPeer(c: PeerOps, practice: string | null, pool: PeerOps[], practiceOf: Map<string, string | null>): PeerOps | null {
  const cands = pool.filter((p) => p.client !== c.client && practiceOf.get(p.client) === practice && p.fcr > c.fcr);
  if (!cands.length) return null;
  cands.sort((a, b) => Number(b.tool === c.tool) - Number(a.tool === c.tool) || b.fcr - a.fcr);
  return cands[0];
}

function diffsFor(f: PeerOps, p: PeerOps): PeerDiff[] {
  const out: PeerDiff[] = [];
  if (f.intake && p.intake && f.intake !== p.intake && p.intake === 'two-stage')
    out.push({
      key: 'intake',
      label: 'Intake design',
      focus: f.intake,
      peer: p.intake,
      change: `Move to a two-stage intake — triage first, then route straight to the right specialist queue (how ${p.client} runs).`,
    });
  if (f.kbPct != null && p.kbPct != null && p.kbPct - f.kbPct >= MIN_GAP.kbPts)
    out.push({
      key: 'kb',
      label: 'Knowledge-article use',
      focus: pct(f.kbPct),
      peer: pct(p.kbPct),
      change: `Make knowledge articles part of first contact — used on ${pct(f.kbPct)} of incidents vs ${pct(p.kbPct)} at ${p.client}.`,
    });
  if (f.autoResolvePct != null && p.autoResolvePct != null && p.autoResolvePct - f.autoResolvePct >= MIN_GAP.autoPts)
    out.push({
      key: 'auto',
      label: 'Auto-resolved',
      focus: pct(f.autoResolvePct),
      peer: pct(p.autoResolvePct),
      change: `Widen auto-resolution for repeat request types — ${pct(f.autoResolvePct)} of incidents vs ${pct(p.autoResolvePct)} at ${p.client}.`,
    });
  if (f.queuesPerIncident != null && p.queuesPerIncident != null && f.queuesPerIncident - p.queuesPerIncident >= MIN_GAP.queues)
    out.push({
      key: 'queues',
      label: 'Queues touched per incident',
      focus: f.queuesPerIncident.toFixed(2),
      peer: p.queuesPerIncident.toFixed(2),
      change: `Cut routing hops — incidents pass through ${f.queuesPerIncident.toFixed(2)} queues on average vs ${p.queuesPerIncident.toFixed(2)} at ${p.client}.`,
    });
  return out;
}

export function buildPeerReport(args: {
  focus: ClientScorecard;
  scorecards: ClientScorecard[];
  opsRows: Row[];
  /** The focus client's own open findings. */
  findings: Finding[];
  rootCauseRows: Row[];
  /** Exactly one client picked in "Compare with" → use it as the peer. */
  selectedPeer: string | null;
}): PeerReport {
  const { focus: fsc, scorecards, opsRows, findings, rootCauseRows, selectedPeer } = args;
  const opsBy = new Map(opsRows.map((r) => [String(r.client_name), r]));
  const pool = scorecards.map((s) => opsFor(s, opsBy.get(s.clientName)));
  const practiceOf = new Map(scorecards.map((s) => [s.clientName, s.practice]));
  const focus = pool.find((p) => p.client === fsc.clientName) ?? opsFor(fsc, undefined);
  const practice = fsc.practice;

  const picked = selectedPeer ? pool.find((p) => p.client === selectedPeer) ?? null : null;
  const peer = picked ?? bestPeer(focus, practice, pool, practiceOf);
  const matchReason = picked
    ? `Chosen in "Compare with"`
    : peer
      ? [
          `Same practice (${practice ?? '—'})`,
          peer.tool && peer.tool === focus.tool ? `same ITSM tool (${peer.tool})` : null,
          `highest first-contact resolution in that group`,
        ]
          .filter(Boolean)
          .join(', ')
      : `${focus.client} has the highest first-contact resolution in ${practice ?? 'its practice'}`;

  const diffs = peer ? diffsFor(focus, peer) : [];

  // Diagnosed causes from the client's own open findings (kind = 'cause').
  const causes: PeerCause[] = [];
  for (const f of findings) {
    const rows = rootCauseRows
      .filter((r) => r.finding_id === f.findingId && r.kind === 'cause')
      .sort((a, b) => Number(a.rank) - Number(b.rank));
    rows.forEach((r, i) =>
      causes.push({
        findingId: f.findingId,
        findingTitle: f.title,
        statement: String(r.statement ?? ''),
        action: i === 0 ? (f.topAction ?? f.recommendedAction ?? null) : null,
        impact: i === 0 ? f.expectedImpact || null : null,
      }),
    );
  }

  const n = focus.incidents30d;
  const prize = peer && n
    ? {
        handoffs: focus.handoffs > peer.handoffs ? Math.round((focus.handoffs - peer.handoffs) * n) : null,
        firstContact: peer.fcr > focus.fcr ? Math.round(((peer.fcr - focus.fcr) / 100) * n) : null,
        costMonthUsd: focus.costPerTicket > peer.costPerTicket ? Math.round((focus.costPerTicket - peer.costPerTicket) * n) : null,
      }
    : { handoffs: null, firstContact: null, costMonthUsd: null };

  const changes: PeerReport['changes'] = [
    ...causes
      .filter((c) => c.action)
      .map((c) => ({ title: c.action as string, why: c.statement, source: 'finding' as const, findingId: c.findingId, impact: c.impact })),
    ...diffs.map((d) => ({
      title: d.change.split(' — ')[0],
      why: d.change.includes(' — ') ? d.change.split(' — ').slice(1).join(' — ') : d.change,
      source: 'peer' as const,
    })),
  ];

  // Client-safe talking points: the peer is never named.
  const talkingPoints: string[] = [];
  if (peer) {
    const tool = peer.tool && peer.tool === focus.tool ? ` on the same ${peer.tool} platform` : '';
    talkingPoints.push(
      `A comparable ${practice ?? ''} client${tool} resolves ${pct(peer.fcr)} of incidents at first contact; you are at ${pct(focus.fcr)}.`.replace('  ', ' '),
    );
    if (diffs.length)
      talkingPoints.push(`The difference is how work is handled, not volume: ${diffs.map((d) => d.label.toLowerCase()).join(', ')}.`);
    if (prize.handoffs)
      talkingPoints.push(`At your current volume that is about ${prize.handoffs.toLocaleString()} avoidable handoffs a month.`);
    if (changes.length)
      talkingPoints.push(`We propose ${changes.length} change${changes.length === 1 ? '' : 's'}, starting with: ${changes[0].title.replace(/\.$/, '')}.`);
  } else {
    talkingPoints.push(`You have the highest first-contact resolution in the ${practice ?? ''} practice (${pct(focus.fcr)}).`.replace('  ', ' '));
  }

  const learners = peer
    ? []
    : pool
        .filter((p) => p.client !== focus.client && practiceOf.get(p.client) === practice)
        .filter((p) => bestPeer(p, practice, pool, practiceOf)?.client === focus.client)
        .map((p) => p.client);

  return { practice, matchReason, focus, peer, diffs, causes, prize, changes, talkingPoints, learners };
}

export const fmtUsd0 = (n: number) => `$${Math.round(n).toLocaleString()}`;
