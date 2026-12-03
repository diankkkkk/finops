import React from 'react'

// A simple line-icon per demo (stroke SVG, brand-tinted) so cards aren't text-only.
const ICONS = {
  1: <path d="M3 3v18h18 M7 15l4-4 3 3 5-6" />,                 // fund ops — trend/attribution
  2: <path d="M4 4h16v12H4z M4 8h16 M8 20h8 M12 16v4" />,       // LP reporting — document/report
  3: <path d="M4 20V10 M10 20V4 M16 20v-7 M22 20H2" />,          // FP&A — bar chart
}

export default function ModuleCard({ demo }) {
  const live = demo.status === 'live' && !!demo.app_url
  const icon = ICONS[demo.card_no] || ICONS[1]

  const inner = (
    <>
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3">
          <span className="module-num">{String(demo.card_no).padStart(2, '0')}</span>
          <span className="w-9 h-9 rounded-ctl bg-brand-50 text-brand-700 flex items-center justify-center shrink-0">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                 strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{icon}</svg>
          </span>
        </div>
        {live ? <span className="pill pill-pos"><span className="w-1.5 h-1.5 rounded-full bg-pos" />Live</span>
              : <span className="pill pill-warn">Coming soon</span>}
      </div>

      <h3 className="text-base font-semibold text-ink mt-3 leading-snug">{demo.title}</h3>
      {demo.persona && <div className="text-[11px] text-ink-400 mt-0.5">{demo.persona}</div>}
      {demo.tagline && <p className="text-xs text-brand-700 font-medium mt-1.5">{demo.tagline}</p>}
      <p className="text-xs text-ink-600 mt-2 leading-relaxed flex-1">{demo.description}</p>

      {demo.powered_by?.length > 0 && (
        <div className="mt-3">
          <div className="eyebrow text-ink-400 mb-1.5">Built with</div>
          <div className="flex flex-wrap gap-1.5">
            {demo.powered_by.map((p) => <span key={p} className="chip">{p}</span>)}
          </div>
        </div>
      )}

      <div className="mt-4 pt-3 border-t border-hair flex items-center justify-between">
        {live ? <span className="launch">Launch demo <span aria-hidden>→</span></span>
              : <span className="text-xs text-ink-400">Link coming soon</span>}
        {live && <span className="text-[11px] text-ink-300 group-hover:text-brand-500 transition-colors" aria-hidden>↗</span>}
      </div>
    </>
  )

  return live ? (
    <a href={demo.app_url} target="_blank" rel="noreferrer" className="module-card group">{inner}</a>
  ) : (
    <div className="module-card opacity-90">{inner}</div>
  )
}
