import React, { useEffect } from 'react'

// Self-serve guided tour. Each step names a tab to switch to + a title/body; the tour drives
// navigation as it advances so a customer can walk the whole app hands-free. Rendered as a
// bottom-left card (like the reference) with progress dots and Back / Skip / Next.
// `target` is a [data-tour="..."] anchor the tour highlights (spotlight + scroll-into-view).
export const TOUR_STEPS = [
  { tab: 'home', target: 'health-score', title: 'Your morning Command Center',
    body: "This is where the CFO lands each morning. The Financial Health Score rolls four governed pillars into one grade — click it to see exactly how it's built and ask about it." },
  { tab: 'home', target: 'kpi-row', title: 'Ask any number, get an answer',
    body: "Every KPI tile opens a detail view with a trend and an “Ask about this metric” chat — grounded in the governed data, so the number is always traceable." },
  { tab: 'home', target: 'digest', title: 'What needs you today',
    body: "The Morning Digest surfaces the items that actually need attention — the biggest variance, assumptions pending sign-off, agent proposals — each deep-linking to where you act on it." },
  { tab: 'pnl', target: 'financials-tabs', title: 'The financials — three statements',
    body: "P&L, Balance Sheet and Cash Flow in one place. The monthly P&L expands any line to show why it moved, with AI suggestions to improve it; the balance sheet tells the capital-light story; cash flow ties to capital return." },
  { tab: 'reforecast', target: 'reforecast-chips', title: 'Living forecast + firm scenarios',
    body: "ai_forecast() projects every metric that matters — AUM, flows, fees, comp, margin — and you flex the drivers live. Toggle to Firm Scenarios to stress-test Base / Downside / Upside, then let the agent draft the board brief." },
  { tab: 'investorday', target: 'investorday-agent', title: 'Investor Day, prepared by an agent',
    body: "A Mosaic AI supervisor orchestrates the whole Investor Day package — reconcile, model, stress-test, narrate, assemble — on governed data in seconds. The board-ready document builds live; the CFO signs off." },
  { tab: 'ask', target: 'ask-box', title: 'Ask Meridian in plain English',
    body: "Natural-language questions over the governed data via AI/BI Genie — with the generated SQL always shown, so every answer is auditable. Great for the off-script board question." },
  { tab: 'agent', target: 'agent-queue', title: 'Autonomous Finance',
    body: "The FP&A agent proposes cost and revenue actions with quantified impact and evidence. The human approves — every decision writes back to a governed table with reviewer and timestamp. Level 5, with the CFO in command." },
]

export default function Tour({ step, onNavigate, onStep, onClose }) {
  const s = TOUR_STEPS[step]
  const total = TOUR_STEPS.length

  // Drive navigation to the step's tab, then spotlight the target element on that tab.
  useEffect(() => {
    if (!s) return
    onNavigate(s.tab)
    let tries = 0
    let last = null
    const clear = () => { if (last) { last.classList.remove('tour-spotlight'); last = null } }
    // Poll briefly for the target to mount after the tab switches, then highlight it.
    const id = setInterval(() => {
      tries += 1
      const el = s.target && document.querySelector(`[data-tour="${s.target}"]`)
      if (el) {
        clear()
        el.classList.add('tour-spotlight')
        last = el
        el.scrollIntoView({ behavior: 'smooth', block: 'center' })
        clearInterval(id)
      } else if (tries > 20) {
        clearInterval(id)
      }
    }, 80)
    return () => { clearInterval(id); clear() }
  }, [step])
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') onClose()
      else if (e.key === 'ArrowRight') next()
      else if (e.key === 'ArrowLeft') back()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })
  if (!s) return null

  const back = () => step > 0 && onStep(step - 1)
  const next = () => step < total - 1 ? onStep(step + 1) : onClose()

  return (
    <div className="fixed bottom-6 left-6 z-50 w-[380px] rounded-card bg-surface shadow-2xl border border-brand-200 animate-[popIn_.18s_ease]">
      <div className="p-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5 eyebrow text-brand-700">
            <span>✦</span> Guided tour
          </div>
          <button onClick={onClose} className="text-ink-400 hover:text-ink text-lg leading-none">✕</button>
        </div>
        <h3 className="text-base font-bold text-ink mt-2">{s.title}</h3>
        <p className="text-sm text-ink-600 leading-relaxed mt-1.5">{s.body}</p>

        <div className="flex items-center justify-between mt-4">
          {/* progress dots */}
          <div className="flex items-center gap-1.5">
            {TOUR_STEPS.map((_, i) => (
              <span key={i} className={`h-1.5 rounded-full transition-all ${i === step ? 'w-4 bg-brand' : 'w-1.5 bg-ink-200'}`} />
            ))}
            <span className="num text-[11px] text-ink-400 ml-1.5">{step + 1}/{total}</span>
          </div>
          <div className="flex items-center gap-1.5">
            {step > 0 && <button onClick={back} className="btn-chip">← Back</button>}
            <button onClick={onClose} className="text-xs text-ink-400 hover:text-ink px-2">Skip</button>
            <button onClick={next} className="btn-primary">{step === total - 1 ? 'Finish' : 'Next →'}</button>
          </div>
        </div>
      </div>
    </div>
  )
}
