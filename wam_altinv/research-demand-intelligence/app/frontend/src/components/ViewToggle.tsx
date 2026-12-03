export type View = 'terminal' | 'intelligence'

interface Props {
  view: View
  onChange: (v: View) => void
}

/** Top-bar segmented control switching between the Terminal and Intelligence
 *  presentations. Same data + AI backend underneath; only the skin changes. */
export function ViewToggle({ view, onChange }: Props) {
  return (
    <div className="view-toggle" role="tablist" aria-label="Workspace view">
      <button
        role="tab"
        aria-selected={view === 'terminal'}
        className={`vt-seg ${view === 'terminal' ? 'active' : ''}`}
        onClick={() => onChange('terminal')}
      >
        <TerminalGlyph />
        Terminal
      </button>
      <button
        role="tab"
        aria-selected={view === 'intelligence'}
        className={`vt-seg ${view === 'intelligence' ? 'active' : ''}`}
        onClick={() => onChange('intelligence')}
      >
        <SparkGlyph />
        Intelligence
      </button>
    </div>
  )
}

function TerminalGlyph() {
  return (
    <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true">
      <rect x="1.5" y="2.5" width="13" height="11" rx="1.5" fill="none" stroke="currentColor" strokeWidth="1.2" />
      <path d="M4 6l2.2 2L4 10M8.4 10.2H11.5" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function SparkGlyph() {
  return (
    <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true">
      <path d="M8 1.6l1.5 4 4 1.5-4 1.5-1.5 4-1.5-4-4-1.5 4-1.5z" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinejoin="round" />
    </svg>
  )
}
