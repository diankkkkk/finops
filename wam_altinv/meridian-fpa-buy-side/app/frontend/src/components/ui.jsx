import React from 'react'
import { bps, signed } from '../lib/api.js'

export function Card({ title, subtitle, description, right, children, className = '', tipAlign = 'left' }) {
  return (
    <div className={`card p-4 ${className}`}>
      {(title || right) && (
        <div className="flex items-start justify-between mb-3">
          <div>
            {title && (
              <h2 className="text-base font-semibold text-ink flex items-center gap-1.5">
                {title}
                {description && (
                  <span className="group relative inline-flex">
                    <span className="text-brand-400 hover:text-brand-600 cursor-help text-xs font-normal"
                          aria-label="What is this?" role="img">ⓘ</span>
                    <span role="tooltip"
                          className={`pointer-events-none absolute top-5 z-30 hidden group-hover:block w-72 max-w-[min(18rem,80vw)] rounded-ctl border border-hair bg-surface p-2.5 text-[11px] font-normal leading-relaxed text-ink-600 shadow-lg ${tipAlign === 'right' ? 'right-0' : 'left-0'}`}>
                      {description}
                    </span>
                  </span>
                )}
              </h2>
            )}
            {subtitle && <p className="text-xs text-ink-500 mt-0.5">{subtitle}</p>}
          </div>
          {right}
        </div>
      )}
      {children}
    </div>
  )
}

export function Kpi({ label, value, delta, deltaKind, sub }) {
  const deltaColor = deltaKind === 'pos' ? 'text-pos' : deltaKind === 'neg' ? 'text-neg' : 'text-ink-400'
  return (
    <div className="card p-4">
      <div className="eyebrow">{label}</div>
      <div className="num text-2xl font-bold text-ink mt-1">{value}</div>
      {delta != null && (
        <div className={`text-xs font-medium mt-1 num ${deltaColor}`}>
          {deltaKind === 'pos' ? '▼ ' : deltaKind === 'neg' ? '▲ ' : ''}{delta}
        </div>
      )}
      {sub && <div className="text-xs text-ink-400 mt-1">{sub}</div>}
    </div>
  )
}

// Big-number KPI callout (JPMC-style): a large value + a small caption.
export function HeroStat({ value, caption, color = 'text-brand-800' }) {
  return (
    <div>
      <div className={`num text-3xl font-bold leading-none ${color}`}>{value}</div>
      <div className="text-[11px] text-ink-400 mt-1.5">{caption}</div>
    </div>
  )
}

// A row of HeroStats — scannable headline block.
export function HeroRow({ children }) {
  return <div className="card p-5 flex flex-wrap gap-x-10 gap-y-4">{children}</div>
}

// Glass-box: intentionally rendered as nothing. The app is CFO-facing — the raw SQL is not
// something the persona cares about — so the "show SQL" affordance is hidden everywhere. The
// prop is still accepted at every call site so the wiring stays intact if it's ever wanted back.
export function GlassBox() {
  return null
}

export function Pill({ kind, children }) {
  const cls = kind === 'pos' ? 'pill-pos' : kind === 'neg' ? 'pill-neg' : 'pill-warn'
  return <span className={`pill ${cls}`}>{children}</span>
}

export function Loading({ label = 'Loading live data…' }) {
  return <div className="text-sm text-ink-400 py-8 text-center">{label}</div>
}

export function ErrorBox({ error }) {
  return (
    <div className="card p-4 border-neg/30">
      <div className="text-sm font-semibold text-neg">Query error</div>
      <pre className="num text-[11px] mt-2 text-ink-600 whitespace-pre-wrap">{String(error)}</pre>
    </div>
  )
}
