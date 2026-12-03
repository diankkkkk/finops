import React, { useState } from 'react'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend } from 'recharts'
import { Card, Loading, ErrorBox } from '../components/ui.jsx'
import { FinancialTile, FinancialModal, StatementTable } from '../components/FinancialMetric.jsx'
import { useData } from '../lib/useData.js'

const MONTHS = ['2026-01', '2026-02', '2026-03', '2026-04', '2026-05', '2026-06']
const m$ = (v) => (v == null ? '—' : `${Number(v) < 0 ? '−' : ''}$${Math.abs(Number(v)).toFixed(0)}M`)
const BRAND = '#7C3AED', TAN = '#8B6F47'

export default function CashFlow() {
  const cf = useData('/api/financials/cash-flow')
  const tr = useData('/api/financials/cash-flow/trend')
  const [active, setActive] = useState(null)

  const rows = cf.data || []
  const row = (name) => rows.find((r) => r.line_item === name)
  const series = (name) => { const r = row(name); return r ? MONTHS.map((k) => ({ m: k.slice(5), v: Number(r[k]) })) : [] }
  const ytd = (name) => Number(row(name)?.ytd ?? 0)
  const jun = (name) => Number(row(name)?.['2026-06'] ?? 0)

  const opCfYtd = ytd('Cash from operations')
  const fcfYtd = ytd('Free cash flow')
  const capReturnYtd = -(ytd('Dividends paid') + ytd('Share buybacks'))
  const payout = fcfYtd ? (capReturnYtd / fcfYtd * 100) : 0

  const tiles = [
    { key: 'opcf', label: 'Cash from operations', accent: BRAND, value: m$(opCfYtd), sub: 'H1 YTD',
      chartData: series('Cash from operations'), chartKind: 'bar',
      deltaText: `${m$(jun('Cash from operations'))} Jun`, deltaKind: 'pos',
      context: `Cash from operations H1 ${m$(opCfYtd)} (Jun ${m$(jun('Cash from operations'))}); net income plus non-cash add-backs and working-capital swings.`,
      suggest: 'What is the quality of our operating cash flow — how much is non-cash?' },
    { key: 'fcf', label: 'Free cash flow', accent: BRAND, value: m$(fcfYtd), sub: 'H1 YTD · after capex',
      chartData: series('Free cash flow'), chartKind: 'bar',
      deltaText: `${m$(jun('Free cash flow'))} Jun`, deltaKind: 'pos',
      context: `Free cash flow H1 ${m$(fcfYtd)} (operating cash flow less capex); this funds the dividend and buyback.`,
      suggest: 'How much free cash flow do we have to fund capital return?' },
    { key: 'capreturn', label: 'Capital returned', accent: TAN, value: m$(capReturnYtd), sub: 'H1 · div + buyback',
      chartData: MONTHS.map((k) => { const d = row('Dividends paid'), b = row('Share buybacks'); return { m: k.slice(5), v: -(Number(d?.[k] || 0) + Number(b?.[k] || 0)) } }), chartKind: 'bar',
      deltaText: `${payout.toFixed(0)}% of FCF`, deltaKind: payout > 100 ? 'neg' : 'pos',
      context: `Capital returned H1 ${m$(capReturnYtd)} (dividends + buybacks), ${payout.toFixed(0)}% of free cash flow — tracking the ~70-75% payout target.`,
      suggest: 'Are we on track for the 70-75% payout commitment made at Investor Day?' },
    { key: 'div', label: 'Dividends', accent: TAN, value: m$(-ytd('Dividends paid')), sub: 'H1 paid',
      chartData: MONTHS.map((k) => ({ m: k.slice(5), v: -Number(row('Dividends paid')?.[k] || 0) })), chartKind: 'bar',
      context: `Dividends paid H1 ${m$(-ytd('Dividends paid'))}, roughly 45% of free cash flow — the base return to shareholders.`,
      suggest: 'What is our dividend as a share of free cash flow?' },
    { key: 'buyback', label: 'Buybacks', accent: BRAND, value: m$(-ytd('Share buybacks')), sub: 'H1 repurchased',
      chartData: MONTHS.map((k) => ({ m: k.slice(5), v: -Number(row('Share buybacks')?.[k] || 0) })), chartKind: 'bar',
      context: `Share buybacks H1 ${m$(-ytd('Share buybacks'))}, roughly 28% of free cash flow — the flexible portion of capital return.`,
      suggest: 'How much are we returning via buybacks versus dividends?' },
  ]

  const SUBTOTALS = new Set(['Cash from operations', 'Free cash flow', 'Net change in cash'])

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-base font-semibold text-ink">Cash flow — H1 2026, month by month</h2>
        <p className="text-xs text-ink-500 mt-0.5">Operating cash flow to free cash flow to capital return. Click a headline number for its trend and to ask about it.</p>
      </div>

      {cf.loading ? <Loading /> : cf.error ? <ErrorBox error={cf.error} /> : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
            {tiles.map((t) => <FinancialTile key={t.key} tile={t} onClick={() => setActive(t)} />)}
          </div>

          {/* Full monthly statement */}
          <Card title="Statement of cash flows — monthly ($M)" subtitle="Jan–Jun 2026 · with H1 total">
            <div className="overflow-x-auto">
              <table className="w-full text-sm whitespace-nowrap">
                <thead><tr className="text-left">
                  <th className="eyebrow py-2">Line item</th>
                  {['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun'].map((l) => <th key={l} className="eyebrow py-2 text-right">{l}</th>)}
                  <th className="eyebrow py-2 text-right">H1</th>
                </tr></thead>
                <tbody>
                  {rows.map((r) => {
                    const sub = SUBTOTALS.has(r.line_item)
                    return (
                      <tr key={r.line_item} className={sub ? 'border-t-2 border-ink-200' : 'border-t border-hair'}>
                        <td className={`py-1.5 ${sub ? 'font-bold text-ink' : 'text-ink-600 pl-3'}`}>{r.line_item}</td>
                        {MONTHS.map((k) => (
                          <td key={k} className={`py-1.5 text-right num ${sub ? 'font-semibold text-ink' : Number(r[k]) < 0 ? 'text-neg' : 'text-ink-500'}`}>{m$(r[k])}</td>
                        ))}
                        <td className={`py-1.5 text-right num ${sub ? 'font-bold text-ink' : Number(r.ytd) < 0 ? 'text-neg' : 'text-ink-700'}`}>{m$(r.ytd)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          {/* Trend */}
          <Card title="Cash-flow trend" subtitle="Operating CF, free cash flow & capital return · monthly ($M)">
            {tr.loading ? <Loading /> : tr.error ? <ErrorBox error={tr.error} /> : (
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={tr.data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }} barGap={2}>
                  <CartesianGrid stroke="#F3F4F6" vertical={false} />
                  <XAxis dataKey="period" tick={{ fontSize: 10, fill: '#9CA3AF' }} />
                  <YAxis tick={{ fontSize: 10, fill: '#9CA3AF' }} width={44} tickFormatter={(v) => `$${v}M`} />
                  <Tooltip formatter={(v) => `$${Number(v).toFixed(0)}M`} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="op_cf" name="Operating CF" fill="#C4B5FD" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="fcf" name="Free cash flow" fill="#7C3AED" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="capital_return" name="Capital returned" fill="#8B6F47" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </Card>
        </>
      )}

      {active && <FinancialModal tile={active} onClose={() => setActive(null)} />}
    </div>
  )
}
