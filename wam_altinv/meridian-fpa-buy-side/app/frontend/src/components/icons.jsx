import React from 'react'

// Thin-line (Lucide-style) nav icons. 1.6px stroke, currentColor so they inherit the
// active brand color from .nav-item-active. 18px default to sit beside the label.
const S = ({ children, size = 18 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
       strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
       className="shrink-0">
    {children}
  </svg>
)

// Command Center — 4-panel grid (matches the reference "Morning View" glyph).
export const IconGrid = (p) => (
  <S {...p}><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" />
    <rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></S>
)
// Live P&L — ledger / document with lines.
export const IconLedger = (p) => (
  <S {...p}><rect x="4" y="3" width="16" height="18" rx="2" /><path d="M8 8h8M8 12h8M8 16h5" /></S>
)
// Continuous Reforecast — trend line rising.
export const IconTrend = (p) => (
  <S {...p}><path d="M3 17l5-5 4 3 8-8" /><path d="M16 4h5v5" /></S>
)
// Scenario Planner — branching paths.
export const IconScenarios = (p) => (
  <S {...p}><circle cx="6" cy="6" r="2.4" /><circle cx="18" cy="6" r="2.4" /><circle cx="12" cy="18" r="2.4" />
    <path d="M6 8.4v3a3 3 0 0 0 3 3h.5M18 8.4v3a3 3 0 0 1-3 3h-.5" /></S>
)
// Investor Day Studio — presentation board with bars.
export const IconReport = (p) => (
  <S {...p}><rect x="3" y="4" width="18" height="13" rx="1.5" /><path d="M12 17v3M9 20h6M8 13v-3M12 13V8M16 13v-5" /></S>
)
// Ask Meridian — chat bubble.
export const IconChat = (p) => (
  <S {...p}><path d="M21 12a8 8 0 0 1-8 8H5l-2 2V12a8 8 0 0 1 8-8h2a8 8 0 0 1 8 8z" /><path d="M9 11h6M9 14h4" /></S>
)
// Autonomous Finance — spark / agent.
export const IconSpark = (p) => (
  <S {...p}><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" /><path d="M18 15l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z" /></S>
)
