/**
 * Hidden context for Ask Genie prompts. A section button sends a readable
 * question plus a machine block the agent needs (internal ids, persona,
 * Genie space, which tool) — appended as <ctx>…</ctx>. The block is kept in
 * the stored message (so follow-ups keep it) but never rendered or used as
 * a chat title.
 */
const RE = /\s*<ctx>[\s\S]*?<\/ctx>\s*/g;

export function withContext(text: string, context?: string | null): string {
  const t = text.trim();
  const c = context?.trim();
  return c ? `${t}\n\n<ctx>${c}</ctx>` : t;
}

export function stripContext(text: string): string {
  return text.replace(RE, ' ').trim();
}
