import { useState } from 'react'

/**
 * Reusable collapsible wrapper. Every major box on the page can collapse to a
 * compact title bar and re-expand — so a viewer can hide the charts and get
 * straight to the blotter, or clear the KPI strip out of the way. The chevron
 * + title bar is always visible; the body slides shut.
 *
 * Controlled OR uncontrolled: pass `open`/`onToggle` to hoist the state (used
 * by the sticky-header condense logic), or omit them for local state.
 */
export default function CollapsiblePanel({
  title,
  subtitle,
  right,             // optional node rendered at the right of the title bar (e.g. a count)
  children,
  defaultOpen = true,
  open: controlledOpen,
  onToggle,
  className = '',
  bodyClassName = '',
  style,
  bare = false,      // bare = no glass surface (caller supplies its own, e.g. blotter)
}) {
  const [localOpen, setLocalOpen] = useState(defaultOpen)
  const isControlled = controlledOpen !== undefined
  const open = isControlled ? controlledOpen : localOpen

  const toggle = () => {
    if (isControlled) onToggle && onToggle(!open)
    else setLocalOpen(v => !v)
  }

  return (
    <section className={`cpanel ${open ? 'is-open' : 'is-collapsed'} ${bare ? 'cpanel-bare' : 'glass'} ${className}`} style={style}>
      <button
        type="button"
        className="cpanel-bar"
        onClick={toggle}
        aria-expanded={open}
        title={open ? 'Collapse' : 'Expand'}
      >
        <span className={`cpanel-chevron ${open ? 'open' : ''}`} aria-hidden="true">▸</span>
        <span className="cpanel-titles">
          <span className="cpanel-title">{title}</span>
          {subtitle && <span className="cpanel-subtitle">{subtitle}</span>}
        </span>
        {right && <span className="cpanel-right" onClick={(e) => e.stopPropagation()}>{right}</span>}
      </button>
      <div className={`cpanel-body ${bodyClassName}`} hidden={!open}>
        {children}
      </div>
    </section>
  )
}
