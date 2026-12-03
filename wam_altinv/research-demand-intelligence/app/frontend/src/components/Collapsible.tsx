import type { ReactNode } from 'react'

interface Props {
  open: boolean
  onToggle: () => void
  /** The clickable header content (rendered inside the toggle row). */
  header: ReactNode
  /** Optional right-aligned content in the header that is NOT part of the toggle. */
  aside?: ReactNode
  children: ReactNode
  className?: string
}

/**
 * Small reusable collapsible section. The header row is a button that toggles
 * the body; a chevron indicates state. Body is unmounted when closed so
 * collapsing genuinely hides its content (and stops any work it does).
 */
export function Collapsible({ open, onToggle, header, aside, children, className }: Props) {
  return (
    <div className={`collapsible ${open ? 'open' : 'closed'} ${className || ''}`}>
      <div className="collapsible-bar">
        <button
          type="button"
          className="collapsible-toggle"
          aria-expanded={open}
          onClick={onToggle}
        >
          <Chevron open={open} />
          <span className="collapsible-header">{header}</span>
        </button>
        {aside && <div className="collapsible-aside">{aside}</div>}
      </div>
      {open && <div className="collapsible-body">{children}</div>}
    </div>
  )
}

function Chevron({ open }: { open: boolean }) {
  return (
    <svg
      className={`collapsible-chev ${open ? 'open' : ''}`}
      viewBox="0 0 12 12"
      width="12"
      height="12"
      aria-hidden="true"
    >
      <path
        d="M4 2.5 7.5 6 4 9.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
