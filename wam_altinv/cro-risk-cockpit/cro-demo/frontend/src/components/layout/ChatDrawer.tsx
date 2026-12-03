import { useState, useEffect } from 'react'
import { X, ExternalLink } from 'lucide-react'

// Embedded Databricks AI/BI Genie spaces — the "GRC ·" family.
// The drawer renders the native Genie iframe for whichever space is
// selected. Space IDs live in the suresh workspace (org 7474655815024512).
const WORKSPACE_HOST = 'https://fevm-serverless-stable-suresh.cloud.databricks.com'
const WORKSPACE_ORG_ID = '7474655815024512'

interface GenieSpace {
  id: string
  label: string        // short tab label
  title: string        // full space title
  description: string
}

const GRC_SPACES: GenieSpace[] = [
  { id: '01f14f8d05ab1f2fb405362070b67de6', label: 'Market Risk',    title: 'GRC · Market Risk',          description: 'VaR, factor risk, positions, ETFs, news signals' },
  { id: '01f14f8d065b14a686e98e23c133f31e', label: 'Liquidity & ALM', title: 'GRC · Liquidity & ALM',      description: 'LCR, NSFR, HQLA, IRRBB, FR 2052a' },
  { id: '01f14f8d0711145f85b21349e9d69de2', label: 'Capital & CCAR',  title: 'GRC · Capital & CCAR',       description: 'CET1, RWA, CCAR scenarios & projections' },
  { id: '01f14f8d07b51f579aead924bc977317', label: 'Op Risk',         title: 'GRC · Op Risk & Compliance', description: 'Basel loss events, KRIs, SMA capital' },
  { id: '01f138c1028b17b2bd4291fab85f7580', label: 'Wide',            title: 'GRC · Wide (fallback)',      description: 'Cross-domain risk intelligence — spans all pillars' },
]

interface Props {
  open: boolean
  onClose: () => void
}

const WIDTH_STORAGE_KEY = 'grc.chat.width'
const SPACE_STORAGE_KEY = 'grc.genie.space'
const MIN_WIDTH = 420
const MAX_WIDTH_RATIO = 0.7  // cap at 70% of viewport so main content stays visible

export default function ChatDrawer({ open, onClose }: Props) {
  // Which GRC space the embedded iframe is showing. Persisted so the user's
  // last-used space survives reloads.
  const [activeId, setActiveId] = useState<string>(() => {
    if (typeof window === 'undefined') return GRC_SPACES[0].id
    const stored = window.localStorage.getItem(SPACE_STORAGE_KEY)
    return stored && GRC_SPACES.some((s) => s.id === stored) ? stored : GRC_SPACES[0].id
  })
  const active = GRC_SPACES.find((s) => s.id === activeId) ?? GRC_SPACES[0]

  const selectSpace = (id: string) => {
    setActiveId(id)
    window.localStorage.setItem(SPACE_STORAGE_KEY, id)
  }

  const embedUrl = `${WORKSPACE_HOST}/embed/genie/rooms/${active.id}?o=${WORKSPACE_ORG_ID}`
  const workspaceUrl = `${WORKSPACE_HOST}/genie/rooms/${active.id}?o=${WORKSPACE_ORG_ID}`

  // Drag-to-resize: track the user-chosen panel width, persisted in
  // localStorage so it survives reloads. Min 420px (the Genie iframe needs
  // room); max 70% of viewport so the dashboard stays visible.
  const [panelWidth, setPanelWidth] = useState<number>(() => {
    if (typeof window === 'undefined') return MIN_WIDTH
    const stored = parseInt(window.localStorage.getItem(WIDTH_STORAGE_KEY) || '', 10)
    return Number.isFinite(stored) && stored >= MIN_WIDTH ? stored : MIN_WIDTH
  })
  const [isResizing, setIsResizing] = useState(false)

  useEffect(() => {
    if (!isResizing) return
    const onMove = (e: MouseEvent) => {
      // Dragging the handle (on the LEFT edge of a right-docked panel) —
      // moving the cursor left should make the panel wider.
      const next = window.innerWidth - e.clientX
      const max = window.innerWidth * MAX_WIDTH_RATIO
      const clamped = Math.min(Math.max(next, MIN_WIDTH), max)
      setPanelWidth(clamped)
    }
    const onUp = () => {
      setIsResizing(false)
      window.localStorage.setItem(WIDTH_STORAGE_KEY, String(panelWidth))
    }
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
    return () => {
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', onUp)
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
    }
  }, [isResizing, panelWidth])

  useEffect(() => {
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', h)
    return () => document.removeEventListener('keydown', h)
  }, [onClose])

  return (
    /**
     * Inline panel — NOT fixed. Width transitions from 0 → panelWidth so the
     * main content area reflows naturally without any overlay.
     */
    <div
      className={`relative flex-shrink-0 overflow-hidden bg-white h-full border-l border-[#1E3A5F] ${
        isResizing ? '' : 'transition-[width] duration-300 ease-out'
      }`}
      style={{ width: open ? `${panelWidth}px` : '0px' }}
    >
      {/* Drag handle — narrow vertical strip on the left edge. */}
      {open && (
        <div
          onMouseDown={(e) => { e.preventDefault(); setIsResizing(true) }}
          className="absolute top-0 left-0 h-full w-1.5 cursor-col-resize z-20 hover:bg-databricks-red/30 transition-colors group"
          title="Drag to resize"
        >
          <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-0.5 h-12 bg-slate-400/40 group-hover:bg-databricks-red rounded-full transition-colors" />
        </div>
      )}

      {/* Inner wrapper — fills the resizable panel width. */}
      <div className="w-full h-full flex flex-col overflow-hidden" style={{ minWidth: `${MIN_WIDTH}px` }}>
        {/* Panel header */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-[#1E3A5F] bg-gradient-to-r from-[#1B1B2F] to-[#2E2E56] flex-shrink-0">
          <div className="flex items-center gap-2.5">
            <GenieIcon className="w-7 h-7" />
            <div>
              <p className="text-[13px] font-semibold text-white leading-tight">Risk Genie</p>
              <p className="text-[10px] text-slate-400 leading-tight">{active.title} · Databricks Genie</p>
            </div>
          </div>
          <div className="flex items-center gap-1">
            <a
              href={workspaceUrl}
              target="_blank"
              rel="noopener noreferrer"
              title="Open this space in Databricks"
              className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition-colors"
            >
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
            <button onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition-colors">
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Space selector — scrollable tab row */}
        <div className="flex gap-1 overflow-x-auto px-3 py-2 border-b border-[#1E3A5F] bg-[#0B1220] flex-shrink-0">
          {GRC_SPACES.map((s) => (
            <button
              key={s.id}
              onClick={() => selectSpace(s.id)}
              title={s.description}
              className={`px-2.5 py-1 text-[11px] font-medium rounded-md whitespace-nowrap transition-colors ${
                s.id === activeId
                  ? 'bg-brand-primary text-white'
                  : 'bg-[#143460]/40 text-slate-300 hover:text-white hover:bg-[#143460] border border-[#1E3A5F]'
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>

        {/* Embedded Genie iframe — keyed by space id so switching reloads it */}
        <div className="flex-1 min-h-0 bg-white">
          <iframe
            key={active.id}
            src={embedUrl}
            title={active.title}
            className="w-full h-full border-0 bg-white"
            allow="clipboard-write; fullscreen"
          />
        </div>
      </div>
    </div>
  )
}

export function GenieIcon({ className = 'w-6 h-6' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" className={className} aria-hidden>
      <path d="M12 2.5L21.5 12L12 21.5L2.5 12Z" fill="url(#genieGrad)" opacity="0.18" />
      <path d="M12 4L13.6 10.4L20 12L13.6 13.6L12 20L10.4 13.6L4 12L10.4 10.4Z" fill="url(#genieGrad)" />
      <circle cx="18.5" cy="5.5" r="1.5" fill="#A78BFA" opacity="0.8" />
      <defs>
        <linearGradient id="genieGrad" x1="4" y1="4" x2="20" y2="20" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#818CF8" />
          <stop offset="100%" stopColor="#6366F1" />
        </linearGradient>
      </defs>
    </svg>
  )
}
