import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { useFund, isScotiaFund } from '@/context/FundContext'
import { GenieIcon } from './ChatDrawer'
import { getRouteScope, chipClasses } from '@/lib/scope'

const PAGE_TITLES: Record<string, { title: string; sub: string }> = {
  '/':              { title: 'Risk Overview',       sub: 'Portfolio Risk Analytics' },
  '/factor-risk':   { title: 'Factor Risk',          sub: 'Systematic & Specific Risk Decomposition' },
  '/attribution':   { title: 'Performance Attribution', sub: 'Brinson–Hood–Beebower Analysis' },
  '/positions':     { title: 'Positions',            sub: 'Holdings & Exposure Detail' },
  '/trades':        { title: 'Trades & Orders',      sub: 'Front-Office Flow · Reconciled to Positions' },
  '/stress-tests':  { title: 'Scenario Analysis',   sub: 'Monte Carlo Stress Testing' },
  '/risk-alerts':   { title: 'Risk Alerts',          sub: 'Limit Monitoring & Breach Log' },
  '/news':          { title: 'Market Intelligence',  sub: 'News Sentiment & Event Risk' },
  '/liquidity':     { title: 'Liquidity',            sub: 'LCR · NSFR · HQLA · Funding · Intraday' },
  '/irrbb':         { title: 'IRRBB',                sub: 'Basel BCBS d368 · EVE & NII Sensitivity' },
  '/regulatory':    { title: 'Regulatory Liquidity Report', sub: 'Fed FR 2052a · OSFI LAR · Daily Schedule' },
  '/op-risk':       { title: 'Operational Risk',     sub: 'Loss Events · KRIs · BIA & SMA Capital' },
  '/capital':       { title: 'Capital Adequacy',     sub: 'CET1 · Tier 1 · RWA · Basel III Buffers' },
  '/ccar':          { title: 'CCAR Capital Plan',    sub: 'Fed CCAR / OSFI ICAAP · 9-Quarter Forward Stress' },
  '/cro':           { title: 'CRO Risk Cockpit',     sub: 'Cross-Risk · AI Signals · AI Recommendations' },
}

// Override subtitles when an FI book (Scotia) is selected, so the analytical
// framework label matches the asset class.
const FI_PAGE_SUBS: Record<string, string> = {
  '/attribution': 'Campisi Fixed-Income Attribution',
  '/factor-risk': 'Rates / Curve / Spread / FX Decomposition',
}

function initials(name: string) {
  const parts = name.trim().split(/\s+/)
  if (parts.length >= 2) return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
  return name.slice(0, 2).toUpperCase()
}

interface Props {
  onOpenChat: () => void
  chatOpen: boolean
}

export default function Header({ onOpenChat, chatOpen }: Props) {
  const location = useLocation()
  const { funds, selectedFund, setSelectedFund } = useFund()
  const basePage = PAGE_TITLES[location.pathname] || { title: 'Dashboard', sub: '' }
  const fiSub = isScotiaFund(selectedFund) ? FI_PAGE_SUBS[location.pathname] : undefined
  const page = fiSub ? { ...basePage, sub: fiSub } : basePage
  const scope = getRouteScope(location.pathname)
  const [user, setUser] = useState<{ display_name: string; email: string } | null>(null)

  useEffect(() => {
    fetch('/api/me')
      .then(r => r.json())
      .then(setUser)
      .catch(() => {})
  }, [])

  return (
    <header className="h-14 bg-white border-b border-barra-border flex items-center justify-between px-5 flex-shrink-0">
      <div className="flex items-baseline gap-3">
        <h2 className="text-[15px] font-semibold text-slate-900">{page.title}</h2>
        {page.sub && <span className="text-[11px] text-slate-400 hidden md:block">{page.sub}</span>}
      </div>

      <div className="flex items-center gap-2">
        {/* Scope chip — always visible, color-coded by route scope */}
        <span className={`text-[10px] font-bold uppercase tracking-widest px-2 py-1 rounded border ${chipClasses(scope.chipColor)}`}>
          {scope.label}
        </span>

        {scope.showFundSelector ? (
          <select
            value={selectedFund}
            onChange={(e) => setSelectedFund(e.target.value)}
            className="text-xs border border-slate-300 rounded px-2.5 py-1.5 bg-white text-slate-700 focus:outline-none focus:ring-1 focus:ring-barra-blue focus:border-barra-blue"
          >
            {funds.map((f) => (
              <option key={f.fund_id} value={f.fund_id}>{f.fund_name}</option>
            ))}
          </select>
        ) : (
          <span className="text-xs px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded text-slate-500 italic" title={scope.description}>
            (fund-selector disabled — bank-level view)
          </span>
        )}

        <button
          onClick={() => window.location.reload()}
          className="p-1.5 rounded hover:bg-slate-100 text-slate-400 transition-colors"
          title="Refresh"
        >
          <RefreshCw className="w-3.5 h-3.5" />
        </button>

        <button
          data-tour="genie-chat-trigger"
          onClick={onOpenChat}
          title={chatOpen ? 'Close Genie' : 'Open Risk Genie'}
          className={`flex items-center gap-1.5 pl-2 pr-2.5 py-1.5 rounded transition-colors ${
            chatOpen ? 'bg-[#2E2E56] ring-2 ring-indigo-400/40' : 'bg-[#0B2545] hover:bg-[#143460]'
          }`}
        >
          <GenieIcon className="w-4 h-4" />
          <span className="text-[11px] font-semibold text-white tracking-wide">Genie</span>
        </button>

        {user && (
          <div className="flex items-center gap-2 pl-2 border-l border-slate-200 ml-1">
            <div className="w-7 h-7 rounded-full bg-barra-blue flex items-center justify-center flex-shrink-0">
              <span className="text-[10px] font-bold text-white">{initials(user.display_name)}</span>
            </div>
            <span className="text-[12px] font-medium text-slate-700 hidden lg:block max-w-[140px] truncate" title={user.email}>
              {user.display_name}
            </span>
          </div>
        )}
      </div>
    </header>
  )
}
