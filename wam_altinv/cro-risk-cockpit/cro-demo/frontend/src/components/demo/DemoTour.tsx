/**
 * In-app guided tour overlay.
 *
 * Mounts globally. When a persona is active, dims the page, highlights
 * the target element via `data-tour` selector, and renders a tooltip
 * card with the pain → Databricks → impact talk-track.
 */
import { useEffect, useState, useRef } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { ChevronLeft, ChevronRight, X, Sparkles } from 'lucide-react'
import { TourStep, PersonaTrack } from './tour-data'

interface Props {
  track: PersonaTrack
  stepIndex: number
  onNext: () => void
  onPrev: () => void
  onExit: () => void
}

interface Rect { top: number; left: number; width: number; height: number }

const SPOTLIGHT_PADDING = 10

export default function DemoTour({ track, stepIndex, onNext, onPrev, onExit }: Props) {
  const navigate = useNavigate()
  const location = useLocation()
  const step: TourStep = track.steps[stepIndex]

  const [targetRect, setTargetRect] = useState<Rect | null>(null)
  const pollRef = useRef<number | null>(null)

  // 1. When the step requires a different route, navigate.
  useEffect(() => {
    if (step.page && location.pathname !== step.page) {
      navigate(step.page)
    }
  }, [step.page, location.pathname, navigate])

  // 1b. Open / close the Genie chat drawer for steps that need it. The
  //     LayoutWrapper listens for these window events so we don't have to
  //     thread chat-open state through the whole component tree.
  useEffect(() => {
    if (step.requiresChat) {
      window.dispatchEvent(new CustomEvent('demo:open-chat'))
    } else {
      window.dispatchEvent(new CustomEvent('demo:close-chat'))
    }
  }, [step.requiresChat])

  // 2. After (re-)mount, poll for the target element until it exists, then
  //    measure its position. Re-measure on resize/scroll.
  useEffect(() => {
    setTargetRect(null)
    if (!step.selector) return
    const measure = () => {
      const el = document.querySelector(step.selector!) as HTMLElement | null
      if (!el) return false
      const r = el.getBoundingClientRect()
      setTargetRect({ top: r.top, left: r.left, width: r.width, height: r.height })
      // Best-effort scroll into view
      if (r.top < 0 || r.bottom > window.innerHeight) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
      return true
    }
    // Wait for the element — page may still be mounting.
    let tries = 0
    const tick = () => {
      if (measure() || tries++ > 40) {
        if (pollRef.current) {
          window.clearInterval(pollRef.current)
          pollRef.current = null
        }
        return
      }
    }
    pollRef.current = window.setInterval(tick, 75)
    tick()

    const onScroll = () => measure()
    window.addEventListener('resize', onScroll)
    window.addEventListener('scroll', onScroll, true)
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current)
      window.removeEventListener('resize', onScroll)
      window.removeEventListener('scroll', onScroll, true)
    }
  }, [step.selector, step.page, stepIndex])

  // 3. Keyboard nav
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight') onNext()
      else if (e.key === 'ArrowLeft') onPrev()
      else if (e.key === 'Escape') onExit()
    }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [onNext, onPrev, onExit])

  // ── Render ────────────────────────────────────────────────────────────────
  const hole = targetRect && {
    top:    targetRect.top    - SPOTLIGHT_PADDING,
    left:   targetRect.left   - SPOTLIGHT_PADDING,
    width:  targetRect.width  + SPOTLIGHT_PADDING * 2,
    height: targetRect.height + SPOTLIGHT_PADDING * 2,
  }

  // Tooltip position: try to place opposite the target; fall back to bottom-right.
  const tooltipStyle: React.CSSProperties = (() => {
    const W = 420
    const H_EST = 380
    if (!hole) {
      return { right: 24, bottom: 24, width: W }
    }
    const pos = step.position || 'auto'
    // Default: try bottom-right of target if it fits, else top-right.
    const below = hole.top + hole.height + 16
    const above = hole.top - H_EST - 16
    if (pos === 'top' || (pos === 'auto' && above > 16)) {
      return {
        top: Math.max(16, above),
        left: Math.min(window.innerWidth - W - 16, hole.left + hole.width / 2 - W / 2),
        width: W,
      }
    }
    if (pos === 'left') {
      return {
        top: Math.max(16, hole.top + hole.height / 2 - H_EST / 2),
        left: Math.max(16, hole.left - W - 16),
        width: W,
      }
    }
    if (pos === 'right') {
      return {
        top: Math.max(16, hole.top + hole.height / 2 - H_EST / 2),
        left: Math.min(window.innerWidth - W - 16, hole.left + hole.width + 16),
        width: W,
      }
    }
    // bottom (default)
    return {
      top: Math.min(window.innerHeight - H_EST - 16, below),
      left: Math.min(window.innerWidth - W - 16, hole.left + hole.width / 2 - W / 2),
      width: W,
    }
  })()

  const isFirst = stepIndex === 0
  const isLast  = stepIndex === track.steps.length - 1

  return (
    <>
      {/* Backdrop with optional spotlight cut-out */}
      <div className="fixed inset-0 z-[9000] pointer-events-none">
        {hole ? (
          // Four semi-transparent panels around the hole — leaves the target clickable + visible.
          <>
            <div className="absolute bg-black/70" style={{ top: 0, left: 0, right: 0, height: hole.top }} />
            <div className="absolute bg-black/70" style={{ top: hole.top + hole.height, left: 0, right: 0, bottom: 0 }} />
            <div className="absolute bg-black/70" style={{ top: hole.top, left: 0, width: hole.left, height: hole.height }} />
            <div className="absolute bg-black/70" style={{ top: hole.top, left: hole.left + hole.width, right: 0, height: hole.height }} />
            {/* Highlight ring around the target */}
            <div
              className="absolute border-2 border-databricks-red rounded-lg pointer-events-none animate-pulse"
              style={{ top: hole.top, left: hole.left, width: hole.width, height: hole.height, boxShadow: '0 0 0 9999px rgba(0,0,0,0)' }}
            />
          </>
        ) : (
          <div className="absolute inset-0 bg-black/60" />
        )}
      </div>

      {/* Tooltip card */}
      <div
        className="fixed z-[9001] bg-[#0B1220] border border-databricks-red/60 rounded-xl shadow-2xl text-white"
        style={tooltipStyle}
      >
        <div className="px-4 py-3 border-b border-[#1E3A5F] flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className={`w-4 h-4 ${track.color}`} />
            <span className={`text-[10px] font-bold uppercase tracking-widest ${track.color}`}>{track.name}</span>
            <span className="text-[10px] text-slate-500">· step {stepIndex + 1}/{track.steps.length}</span>
          </div>
          <button onClick={onExit} className="p-1 rounded hover:bg-white/10 text-slate-400 hover:text-white">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="px-4 py-3 space-y-3">
          <h3 className="text-[14px] font-bold text-white leading-snug">{step.title}</h3>

          <div className="space-y-2.5">
            <Section label="PAIN TODAY" tone="red">{step.pain}</Section>
            <Section label="HOW DATABRICKS SOLVES IT" tone="blue">{step.databricks}</Section>
            <Section label="IMPACT" tone="emerald">{step.impact}</Section>
          </div>
        </div>

        <div className="px-4 py-2.5 border-t border-[#1E3A5F] flex items-center justify-between">
          <button
            onClick={onPrev}
            disabled={isFirst}
            className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-300 disabled:text-slate-600 hover:text-white"
          >
            <ChevronLeft className="w-3.5 h-3.5" /> Prev
          </button>
          <div className="flex gap-1">
            {track.steps.map((_, i) => (
              <span
                key={i}
                className={`w-1.5 h-1.5 rounded-full ${i === stepIndex ? 'bg-databricks-red' : i < stepIndex ? 'bg-slate-500' : 'bg-slate-700'}`}
              />
            ))}
          </div>
          <button
            onClick={onNext}
            className="inline-flex items-center gap-1 text-[11px] font-semibold text-white bg-databricks-red px-2.5 py-1 rounded hover:bg-databricks-red/90"
          >
            {isLast ? 'Finish' : 'Next'} <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </>
  )
}

function Section({ label, tone, children }: { label: string; tone: 'red'|'blue'|'emerald'; children: React.ReactNode }) {
  const cls = tone === 'red'     ? 'text-red-300 bg-red-500/5 border-red-500/30'
            : tone === 'blue'    ? 'text-blue-300 bg-blue-500/5 border-blue-500/30'
            :                      'text-emerald-300 bg-emerald-500/5 border-emerald-500/30'
  return (
    <div className={`border-l-2 pl-2.5 py-1 ${cls}`}>
      <p className="text-[9px] font-bold uppercase tracking-widest mb-0.5 opacity-80">{label}</p>
      <p className="text-[12px] text-slate-200 leading-snug">{children}</p>
    </div>
  )
}
