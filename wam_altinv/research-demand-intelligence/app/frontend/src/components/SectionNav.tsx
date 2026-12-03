export type Section = 'demand' | 'opportunities' | 'coverage' | 'governance' | 'briefs'

interface Props {
  active: Section
  onChange: (s: Section) => void
}

// Governance is intentionally NOT a user-facing tab — it's a platform/CDO concern,
// invisible-by-design to the analyst. The view + route stay in code for the
// "how it works" / technical-stakeholder moment, just not surfaced as tooling.
const SECTIONS: { key: Section; label: string; note: string }[] = [
  { key: 'demand', label: 'Demand intelligence', note: 'Market & demand' },
  { key: 'opportunities', label: 'Opportunities', note: 'Cross-sell payoff' },
  { key: 'coverage', label: 'Coverage & filings', note: 'External augmentation' },
]

/** Section nav leading the Intelligence view: Demand Intelligence first,
 *  Opportunities second, Coverage & Filings third. Brief Studio is a distinct,
 *  right-aligned accent action that opens its own segment (governed briefs). */
export function SectionNav({ active, onChange }: Props) {
  return (
    <nav className="section-nav" aria-label="Workspace sections">
      {SECTIONS.map((s) => (
        <button
          key={s.key}
          className={`sn-tab ${active === s.key ? 'active' : ''}`}
          onClick={() => onChange(s.key)}
          aria-current={active === s.key}
        >
          <span className="sn-label">{s.label}</span>
          <span className="sn-note">{s.note}</span>
        </button>
      ))}

      <button
        className={`sn-studio ${active === 'briefs' ? 'active' : ''}`}
        onClick={() => onChange('briefs')}
        aria-current={active === 'briefs'}
      >
        <svg className="sn-studio-glyph" viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
          <path d="M3 2h7l3 3v9H3z" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
          <path d="M9.5 2v3.5H13" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
          <path d="M5.5 8.5h5M5.5 11h5" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
        </svg>
        <span className="sn-studio-label">Brief Studio</span>
      </button>
    </nav>
  )
}
