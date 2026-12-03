/**
 * Number guard for agent-drafted escalation / customer-briefing text — the
 * chat-side twin of the pipeline guard in gold_insights / gold_findings.
 *
 * Rule: every number in text that is SAVED (commit_remediation) must trace to
 * a governed figure — the finding, its remediation paths, or the SLA breach
 * window rows for its affected clients. The allowed set is rebuilt
 * SERVER-SIDE at commit time from Lakebase + gold (never trusted from the
 * model). Rejected text is not written; the agent gets the offending numbers
 * and redrafts.
 *
 * The escalation also carries a deterministic FACTS LINE (escalationFactsLine)
 * — the figures an account team acts on, always identical and exact. It is
 * prepended server-side if the model dropped or altered it.
 */

const NUM_RE = /\d+(?:\.\d+)?/g;

/** Numbers appearing in a text (thousands separators removed). */
export function numbersIn(text: string | null | undefined): string[] {
  if (!text) return [];
  return (text.replace(/(\d),(?=\d{3}\b)/g, '$1').match(NUM_RE) ?? []);
}

const key = (n: number) => (Math.round(n * 100) / 100).toString();

/**
 * Build the allowed set from source values (numbers or texts containing
 * numbers). Each figure also allows its common display forms: rounded to
 * 0/1 decimals and scaled to K / M (e.g. 1240000 → 1.24, 1.2, 1 for "$1.2M").
 * Integers 0–12 are always allowed (list markers, "3-5 sentences", months).
 */
export function allowedNumbers(sources: unknown[]): Set<string> {
  const out = new Set<string>();
  for (let i = 0; i <= 12; i++) out.add(String(i));
  const add = (n: number) => {
    if (!Number.isFinite(n)) return;
    const a = Math.abs(n);
    for (const v of [a, Math.round(a), Math.round(a * 10) / 10]) out.add(key(v));
    for (const s of [1e3, 1e6]) {
      if (a >= s) for (const d of [1, 10, 100]) out.add(key(Math.round((a / s) * d) / d));
    }
  };
  const walk = (v: unknown) => {
    if (v == null) return;
    if (typeof v === 'number') return add(v);
    if (typeof v === 'string') return numbersIn(v).forEach((s) => add(Number(s)));
    if (Array.isArray(v)) return v.forEach(walk);
    if (typeof v === 'object') return Object.values(v as Record<string, unknown>).forEach(walk);
  };
  sources.forEach(walk);
  return out;
}

/** Numbers in `text` that are not in `allowed`. */
export function rejectedNumbers(text: string | null | undefined, allowed: Set<string>): string[] {
  return [...new Set(numbersIn(text).filter((s) => !allowed.has(key(Number(s)))))];
}

type BreachRow = Record<string, unknown>;
const fmt = (v: unknown) => (v == null || v === '' ? null : String(v));

/** Deterministic one-line facts header for an escalation (null if no target). */
export function escalationFactsLine(t: BreachRow | null | undefined): string | null {
  if (!t) return null;
  const client = fmt(t.client_name);
  if (!client) return null;
  const pri = fmt(t.sla_priority) ?? 'SLA';
  const parts = [client];
  const att = fmt(t.p2_attainment_pct), tgt = fmt(t.sla_target_pct), floor = fmt(t.sla_critical_floor_pct);
  if (att) parts.push(`${pri} attainment ${att}%${tgt ? ` vs ${tgt}% target` : ''}${floor ? `, ${floor}% contractual floor` : ''}`);
  const left = fmt(t.breaches_remaining_before_floor);
  if (left) parts.push(`${left} breach${left === '1' ? '' : 'es'} left before the floor`);
  const days = fmt(t.breach_window_days);
  if (days) parts.push(`~${days} days to the floor at the current trend`);
  return parts.join(' · ');
}
