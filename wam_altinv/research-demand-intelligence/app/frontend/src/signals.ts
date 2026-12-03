// Classification of AI-derived coverage signals into the established design
// language: the single RED accent is reserved for risk. Everything else reads
// as quiet/neutral. Keeping the rules here means the covered grid badges and
// the deep-dive AI block stay perfectly consistent.

/** True when a management-tone value should read as risk (red). */
export function toneIsRisk(tone: string | null | undefined): boolean {
  const t = (tone || '').toLowerCase()
  return t === 'cautious' || t === 'negative'
}

/** True when a filing-sentiment value should read as risk (red). */
export function sentimentIsRisk(sentiment: string | null | undefined): boolean {
  return (sentiment || '').toLowerCase() === 'negative'
}

/** True when a guidance-direction value should read as risk (red). */
export function guidanceIsRisk(direction: string | null | undefined): boolean {
  return (direction || '').toLowerCase() === 'lowered'
}

/** Title-case a lowercase signal token (e.g. "neutral" -> "Neutral"). */
export function titleCase(s: string | null | undefined): string {
  if (!s) return '—'
  return s.charAt(0).toUpperCase() + s.slice(1).toLowerCase()
}
