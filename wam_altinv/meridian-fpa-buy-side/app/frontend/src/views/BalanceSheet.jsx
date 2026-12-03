import React, { useState } from 'react'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend } from 'recharts'
import { Card, Loading, ErrorBox } from '../components/ui.jsx'
import { FinancialTile, FinancialModal, StatementTable } from '../components/FinancialMetric.jsx'
import { useData } from '../lib/useData.js'

const MONTHS = ['2026-01', '2026-02', '2026-03', '2026-04', '2026-05', '2026-06']
const b$ = (v) => (v == null ? '—' : `$${(Number(v) / 1000).toFixed(2)}B`)
const m$ = (v) => (v == null ? '—' : `$${Number(v).toFixed(0)}M`)
const BRAND = '#7C3AED', TAN = '#8B6F47'

// The balance-sheet identity as a stacked composition: what the firm owns (Assets) vs how
// it's funded (Liabilities + Equity). Segments bucketed to a legible few; the two bars are
// equal length by construction — that's the point (it balances), and it shows the mix.
const COMPOSITION = [
  { key: 'equity',   label: "Shareholders' equity", color: '#16A34A', side: 'fund',
    match: (li) => li.includes('shareholders') },
  { key: 'debt',     label: 'Long-term debt',       color: '#B45309', side: 'fund',
    match: (li) => li.startsWith('long-term debt') },
  { key: 'otherliab',label: 'Other liabilities',    color: '#94A3B8', side: 'fund',
    match: (li) => li.includes('accrued comp') || li.includes('accounts payable') || li.includes('deferred revenue') || li.includes('deferred tax & other liab') },
  { key: 'seed',     label: 'Seed & co-investments', color: TAN, side: 'own',
    match: (li) => li.startsWith('investments') },
  { key: 'cash',     label: 'Cash & equivalents',   color: BRAND, side: 'own',
    match: (li) => li.startsWith('cash') },
  { key: 'fees',     label: 'Fees receivable',      color: '#A78BFA', side: 'own',
    match: (li) => li.includes('receivable') },
  { key: 'otherasset',label: 'Goodwill, PP&E & other', color: '#CBD5E1', side: 'own',
    match: (li) => li.includes('goodwill') || li.includes('property') || li.includes('deferred tax & other asset') },
]

export default function BalanceSheet() {
  const bs = useData('/api/financials/balance-sheet')
  const [active, setActive] = useState(null)

  const rows = bs.data || []
  const bySection = (s) => rows.filter((r) => r.section === s)
  const sumAt = (arr, k) => arr.reduce((s, r) => s + (Number(r[k]) || 0), 0)
  const assets = bySection('Assets'), liabs = bySection('Liabilities')
  const totAssetsLatest = sumAt(assets, 'latest')
  const equity = rows.find((r) => r.section === 'Equity')
  const equityLatest = equity ? Number(equity.latest) : 0
  const line = (pred) => rows.find(pred)
  const cash = line((r) => r.line_item.startsWith('Cash'))
  const seed = line((r) => r.line_item.startsWith('Investments'))
  const debt = line((r) => r.line_item.startsWith('Long-term debt'))

  // month series for a line (for the modal chart), and prior-month delta
  const series = (r) => r ? MONTHS.map((k) => ({ m: k.slice(5), v: Number(r[k]) })) : []
  const assetsSeries = MONTHS.map((k) => ({ m: k.slice(5), v: sumAt(assets, k) }))
  const equitySeries = MONTHS.map((k) => ({ m: k.slice(5), v: Number(equity?.[k]) }))
  const deltaOf = (r) => r ? Number(r['2026-06']) - Number(r['2026-05']) : 0

  // Two stacked bars — "What we own" (assets) and "How it's funded" (liabilities + equity) —
  // equal by construction (A = L + E). Each segment is a bucketed line, latest (Jun) values.
  const segVal = (seg) => rows.filter((r) => seg.match(r.line_item.toLowerCase()))
    .reduce((s, r) => s + (Number(r.latest) || 0), 0)
  const ownRow = { name: 'What we own' }
  const fundRow = { name: 'How it’s funded' }
  COMPOSITION.forEach((seg) => { (seg.side === 'own' ? ownRow : fundRow)[seg.key] = segVal(seg) })
  const compData = [ownRow, fundRow]

  const tiles = [
    { key: 'assets', label: 'Total assets', accent: BRAND, value: b$(totAssetsLatest), sub: "the firm's own B/S",
      chartData: assetsSeries, chartKind: 'line',
      deltaText: `${b$(Math.abs(sumAt(assets,'2026-06')-sumAt(assets,'2026-05')))} MoM`,
      deltaKind: sumAt(assets,'2026-06') >= sumAt(assets,'2026-05') ? 'pos' : 'neg',
      context: `Total assets (the firm's own balance sheet) Jun 2026 ${b$(totAssetsLatest)}; the ~$190B client AUM is managed off balance sheet. Equity ${b$(equityLatest)}.`,
      suggest: "Why is the firm's balance sheet so small relative to the $190B AUM?" },
    { key: 'equity', label: "Shareholders' equity", accent: '#16A34A', value: b$(equityLatest), sub: 'book equity',
      chartData: equitySeries, chartKind: 'line',
      deltaText: `${m$(Math.abs(deltaOf(equity)))} MoM`, deltaKind: deltaOf(equity) >= 0 ? 'pos' : 'neg',
      context: `Shareholders' equity Jun 2026 ${b$(equityLatest)}, building month over month as retained earnings accrue net of capital return.`,
      suggest: 'What is driving the change in equity through H1?' },
    { key: 'seed', label: 'Seed & co-investment', accent: TAN, value: m$(seed?.latest), sub: 'capital in our own funds',
      chartData: series(seed), chartKind: 'line',
      deltaText: `${m$(Math.abs(deltaOf(seed)))} MoM`, deltaKind: deltaOf(seed) >= 0 ? 'pos' : 'neg',
      context: `Seed & co-investment capital in our own funds Jun 2026 ${m$(seed?.latest)} — the firm's own money invested alongside clients.`,
      suggest: 'How much of our capital is seeding our own funds, and why?' },
    { key: 'cash', label: 'Cash & equivalents', accent: BRAND, value: m$(cash?.latest), sub: 'liquidity',
      chartData: series(cash), chartKind: 'line',
      deltaText: `${m$(Math.abs(deltaOf(cash)))} MoM`, deltaKind: deltaOf(cash) >= 0 ? 'pos' : 'neg',
      context: `Cash & equivalents Jun 2026 ${m$(cash?.latest)}, accreting with retained operating cash net of dividends and buybacks.`,
      suggest: 'Is our cash position building or being returned to shareholders?' },
    { key: 'debt', label: 'Long-term debt', accent: TAN, value: m$(debt?.latest), sub: 'revolver drawn',
      chartData: series(debt), chartKind: 'line',
      deltaText: `${m$(Math.abs(deltaOf(debt)))} MoM`, deltaKind: deltaOf(debt) <= 0 ? 'pos' : 'neg',
      context: `Long-term debt (revolver drawn) Jun 2026 ${m$(debt?.latest)}, paying down through H1 — a lightly levered balance sheet.`,
      suggest: 'How levered are we, and what is the debt paydown trajectory?' },
  ]

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-base font-semibold text-ink">Balance sheet — H1 2026, month by month</h2>
        <p className="text-xs text-ink-500 mt-0.5">The firm's own balance sheet — the ~$190B AUM is managed off it. Click a headline number for its trend and to ask about it.</p>
      </div>

      {bs.loading ? <Loading /> : bs.error ? <ErrorBox error={bs.error} /> : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
            {tiles.map((t) => <FinancialTile key={t.key} tile={t} onClick={() => setActive(t)} />)}
          </div>

          {/* AUM off-B/S framing */}
          <Card className="ai-card">
            <div className="flex items-center gap-6 flex-wrap">
              <div>
                <div className="num text-3xl font-bold text-brand-800 leading-none">~$190B</div>
                <div className="text-[11px] text-ink-400 mt-1">client AUM · managed, <span className="font-medium">off</span> balance sheet</div>
              </div>
              <div className="text-xl text-ink-300">vs</div>
              <div>
                <div className="num text-3xl font-bold text-ink leading-none">{b$(totAssetsLatest)}</div>
                <div className="text-[11px] text-ink-400 mt-1">the firm's own balance sheet</div>
              </div>
              <p className="text-xs text-ink-600 leading-relaxed flex-1 min-w-[240px]">
                Capital-light by design: the firm's own balance sheet runs about 2% the size of the AUM it manages —
                seed capital, fees receivable and cash — which is what lets it return most of its cash to shareholders.
              </p>
            </div>
          </Card>

          {/* Full monthly statement */}
          <Card title="Balance sheet — monthly ($M)" subtitle="Jan–Jun 2026 · point-in-time">
            <StatementTable
              rows={rows}
              sections={[{ key: 'Assets', label: 'Assets' }, { key: 'Liabilities', label: 'Liabilities' }, { key: 'Equity', label: 'Equity' }]}
              subtotals={[
                { section: 'Assets', label: 'Total assets', calc: (secRows, k) => sumAt(secRows, k) },
                { section: 'Liabilities', label: 'Total liabilities', calc: (secRows, k) => sumAt(secRows, k) },
              ]}
              lastCol="latest" lastLabel="Jun" />
          </Card>

          {/* Composition — what the firm owns vs how it's funded (the balance-sheet identity) */}
          <Card title="What we own vs. how it’s funded" subtitle="Jun 2026 · the balance sheet balances by construction — A = L + E ($M)">
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={compData} layout="vertical" margin={{ top: 4, right: 24, left: 8, bottom: 0 }}>
                <CartesianGrid stroke="#F3F4F6" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 10, fill: '#9CA3AF' }} tickFormatter={(v) => `$${(v / 1000).toFixed(1)}B`} />
                <YAxis type="category" dataKey="name" tick={{ fontSize: 12, fill: '#374151' }} width={110} />
                <Tooltip formatter={(v, n) => [`$${Number(v).toFixed(0)}M`, n]} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {COMPOSITION.map((seg, i) => (
                  <Bar key={seg.key} dataKey={seg.key} name={seg.label} stackId="bs" fill={seg.color}
                       radius={i === COMPOSITION.length - 1 ? [0, 4, 4, 0] : 0} />
                ))}
              </BarChart>
            </ResponsiveContainer>
            <p className="text-[11px] text-ink-400 mt-2 leading-relaxed">
              Both bars total {b$(totAssetsLatest)} — assets always equal liabilities plus equity. The mix is the story:
              over half the balance sheet is <span className="font-medium text-ink-600">equity</span> and
              <span className="font-medium text-ink-600"> seed capital in our own funds</span>, with only a light revolver drawn — a capital-light, well-funded firm.
            </p>
          </Card>
        </>
      )}

      {active && <FinancialModal tile={active} onClose={() => setActive(null)} />}
    </div>
  )
}
