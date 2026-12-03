import React, { useState, useEffect } from 'react'
import CommandCenter from './CommandCenter.jsx'
import BalanceSheet from './BalanceSheet.jsx'
import CashFlow from './CashFlow.jsx'
import { prefetch } from '../lib/useData.js'

// The Balance Sheet + Cash Flow endpoints, warmed as soon as the Financials tab opens so
// switching the segment control is instant (P&L is already loading on mount).
const SIBLING_ENDPOINTS = [
  '/api/financials/balance-sheet', '/api/financials/balance-sheet/trend',
  '/api/financials/cash-flow', '/api/financials/cash-flow/trend',
]

// The Financials section: the three financial statements under one tab, switched by a segment
// control (P&L default). P&L keeps everything it had; Balance Sheet + Cash Flow are the new
// capital-light / capital-return views.
const TABS = [
  { id: 'pnl', label: 'P&L', el: CommandCenter },
  { id: 'balance', label: 'Balance Sheet', el: BalanceSheet },
  { id: 'cash', label: 'Cash Flow', el: CashFlow },
]

export default function Financials({ onNavigate }) {
  const [tab, setTab] = useState('pnl')
  const View = TABS.find((t) => t.id === tab).el
  useEffect(() => { prefetch(SIBLING_ENDPOINTS) }, [])
  return (
    <div className="space-y-5">
      {/* Statement segment control */}
      <div data-tour="financials-tabs" className="inline-flex rounded-ctl border border-hair bg-surface p-0.5">
        {TABS.map((t) => (
          <button key={t.id} onClick={() => setTab(t.id)}
                  className={`rounded-[6px] px-4 py-1.5 text-xs font-semibold transition ${
                    tab === t.id ? 'bg-brand text-white shadow-sm' : 'text-ink-500 hover:text-ink'}`}>
            {t.label}
          </button>
        ))}
      </div>
      <View onNavigate={onNavigate} />
    </div>
  )
}
