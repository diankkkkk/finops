/**
 * Pick the next scripted step to suggest, based on the conversation so far.
 *
 * Rules:
 *   - A step is "sent" if its prompt appears as a user message.
 *   - The first step (no triggers) is always available.
 *   - A step unlocks once the last assistant message contains ANY substring
 *     in its `triggerAfter` list (synonyms, not all-required — models phrase
 *     things different ways and we shouldn't gate the demo on exact words).
 *   - Only the next step in the chain is returned (not the whole tail) —
 *     callers render it as a single "Suggested next" chip.
 */
import type { ScriptStep } from '@/lib/api';

export type ScriptMsg = {
  role: 'user' | 'assistant' | 'system';
  content: string;
};

export function pickNextStep(
  script: ScriptStep[],
  messages: ScriptMsg[],
): ScriptStep | null {
  if (script.length === 0) return null;
  const sent = new Set(
    messages
      .filter((m) => m.role === 'user')
      .map((m) => m.content.trim().toLowerCase()),
  );
  const lastAssistant =
    [...messages].reverse().find((m) => m.role === 'assistant')?.content?.toLowerCase() ?? '';

  for (const step of script) {
    if (sent.has(step.prompt.trim().toLowerCase())) continue;
    const triggers = step.triggerAfter ?? [];
    if (triggers.length === 0) return step;
    if (triggers.some((t) => lastAssistant.includes(t.toLowerCase())))
      return step;
    return null;
  }
  return null;
}

// ---------------------------------------------------------------------------
// Agent-generated follow-ups. The agent ends each reply with
//   <followups>["question 1", "question 2"]</followups>
// The block is hidden from the rendered message and shown as chips instead.

/** Internal record ids must never reach the user — drop any chip carrying one. */
const INTERNAL_ID_RE = /\b(FND|VPF|PATH|ENG|CLT|MSA)-[A-Z0-9]+/i;
const FOLLOWUPS_RE = /<followups>([\s\S]*?)(<\/followups>|$)/i;

/** Strip the follow-ups block (complete or still streaming) from a reply. */
export function splitFollowups(content: string): { text: string; followups: string[] } {
  const m = content.match(FOLLOWUPS_RE);
  if (!m) {
    // Hide a partially streamed opening tag ("<follo…") at the very end.
    return { text: content.replace(/<f[a-z]*$/i, '').trimEnd(), followups: [] };
  }
  const text = content.slice(0, m.index).trimEnd();
  let followups: string[] = [];
  if (m[2]) {
    try {
      const parsed = JSON.parse(m[1].trim());
      if (Array.isArray(parsed)) {
        followups = parsed
          .filter((q): q is string => typeof q === 'string')
          .map((q) => q.trim())
          .filter((q) => q.length > 0 && q.length <= 160 && !INTERNAL_ID_RE.test(q));
      }
    } catch {
      /* malformed block — just hide it */
    }
  }
  return { text, followups };
}

/**
 * Chips to show under the conversation: the scripted demo-rail step first
 * (only when `demoRail` is on), then the agent's follow-ups from the last
 * reply. Deduped, max 3.
 */
export function pickSuggestions(opts: {
  script: ScriptStep[];
  demoRail: boolean;
  messages: ScriptMsg[];
}): Array<{ label: string; prompt: string; scripted: boolean }> {
  const out: Array<{ label: string; prompt: string; scripted: boolean }> = [];
  if (opts.demoRail) {
    const step = pickNextStep(opts.script, opts.messages);
    if (step) out.push({ label: step.label ?? step.prompt, prompt: step.prompt, scripted: true });
  }
  const last = [...opts.messages].reverse().find((m) => m.role === 'assistant');
  for (const q of last ? splitFollowups(last.content).followups : []) {
    if (out.some((o) => o.prompt.toLowerCase() === q.toLowerCase())) continue;
    out.push({ label: q, prompt: q, scripted: false });
  }
  return out.slice(0, 3);
}

/** Empty-chat starter chips: the demo-rail first step when the rail is on,
 * otherwise the per-persona starters from config (`assistantStarters`). */
export function pickStarters(opts: {
  script: ScriptStep[];
  demoRail: boolean;
  starters?: { dm?: string[]; vp?: string[] } | null;
  persona: 'dm' | 'vp';
}): Array<{ label: string; prompt: string }> {
  if (opts.demoRail && opts.script[0]) {
    const s = opts.script[0];
    return [{ label: s.label ?? s.prompt, prompt: s.prompt }];
  }
  return (opts.starters?.[opts.persona] ?? []).slice(0, 3).map((q) => ({ label: q, prompt: q }));
}
