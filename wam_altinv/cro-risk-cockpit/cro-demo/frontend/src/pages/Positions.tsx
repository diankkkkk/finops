import { useState } from 'react'
import { useFund } from '@/context/FundContext'
import { usePositions, useAssetBreakdown } from '@/hooks/usePortfolio'
import { formatCurrency, formatPct, formatNumber } from '@/lib/formatters'
import { ArrowUpDown, Download } from 'lucide-react'

export default function Positions() {
  const { selectedFund } = useFund()
  const [assetFilter, setAssetFilter] = useState('')
  const [sectorFilter, setSectorFilter] = useState('')
  const [sortCol, setSortCol] = useState('market_value')
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc')

  const { data: positions, loading } = usePositions(selectedFund, assetFilter || undefined, sectorFilter || undefined)
  const { data: breakdown } = useAssetBreakdown(selectedFund)
  // Unfiltered fund positions — used only to populate the dropdown options
  // so the user can switch between asset classes/sectors without first clearing the filter.
  const { data: allFundPositions } = usePositions(selectedFund)

  const sorted = [...positions].sort((a, b) => {
    const av = a[sortCol], bv = b[sortCol]
    if (typeof av === 'number') return sortDir === 'asc' ? av - bv : bv - av
    return sortDir === 'asc' ? String(av).localeCompare(String(bv)) : String(bv).localeCompare(String(av))
  })

  const toggleSort = (col: string) => {
    if (sortCol === col) setSortDir(d => d === 'asc' ? 'desc' : 'asc')
    else { setSortCol(col); setSortDir('desc') }
  }

  const assetClasses = [...new Set(allFundPositions.map((p: any) => p.asset_class))].sort()
  const sectors = [...new Set(
    allFundPositions
      .filter((p: any) => !assetFilter || p.asset_class === assetFilter)
      .map((p: any) => p.sector)
      .filter(Boolean)
  )].sort()

  // Conditional columns: only show DV01 / CS01 when the loaded book has fixed-income sensitivities
  const hasDv01 = positions.some((p: any) => p.dv01 !== null && p.dv01 !== undefined)
  const hasCs01 = positions.some((p: any) => p.cs01 !== null && p.cs01 !== undefined)
  const fmtBp = (v: number | null | undefined) =>
    v === null || v === undefined ? '—' : `$${(v).toLocaleString(undefined, { maximumFractionDigits: 0 })}`

  // Footer totals across the currently-filtered set
  const sumNum = (key: string) =>
    sorted.reduce((acc: number, p: any) => acc + (typeof p[key] === 'number' ? p[key] : 0), 0)
  const totals = {
    quantity:         sumNum('quantity'),
    market_value:     sumNum('market_value'),
    weight_pct:       sumNum('weight_pct'),
    daily_pnl:        sumNum('daily_pnl'),
    unrealized_pnl:   sumNum('unrealized_pnl'),
    var_contribution: sumNum('var_contribution'),
    dv01:             sumNum('dv01'),
    cs01:             sumNum('cs01'),
  }

  return (
    <div className="space-y-4">
      {/* Asset Class Summary Cards */}
      <div className="grid grid-cols-5 gap-3">
        {breakdown.map((b: any) => (
          <div key={b.asset_class} className="bg-[#0B1220] rounded-lg p-4  border border-[#1E3A5F]">
            <p className="text-xs text-slate-400 font-medium">{b.asset_class}</p>
            <p className="text-lg font-bold text-white mt-1">{formatCurrency(b.total_value, true)}</p>
            <p className={`text-xs mt-1 font-medium ${b.total_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
              {formatCurrency(b.total_pnl, true)} today
            </p>
            <p className="text-[11px] text-slate-500 mt-0.5">{b.count} positions</p>
          </div>
        ))}
      </div>

      {/* Filters + Table */}
      <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F]">
        <div className="p-4 border-b border-[#1E3A5F] flex items-center justify-between">
          <div className="flex items-center gap-3">
            <select value={assetFilter} onChange={e => setAssetFilter(e.target.value)}
              className="text-sm border border-[#1E3A5F] rounded-md px-2.5 py-1.5 bg-[#0B1220] text-slate-200 focus:outline-none focus:ring-1 focus:ring-databricks-red focus:border-databricks-red cursor-pointer hover:border-[#2A4A78]">
              <option value="" className="bg-[#0B1220] text-slate-200">All Asset Classes</option>
              {assetClasses.map(a => <option key={a} value={a} className="bg-[#0B1220] text-slate-200">{a}</option>)}
            </select>
            <select value={sectorFilter} onChange={e => setSectorFilter(e.target.value)}
              className="text-sm border border-[#1E3A5F] rounded-md px-2.5 py-1.5 bg-[#0B1220] text-slate-200 focus:outline-none focus:ring-1 focus:ring-databricks-red focus:border-databricks-red cursor-pointer hover:border-[#2A4A78]">
              <option value="" className="bg-[#0B1220] text-slate-200">All Sectors</option>
              {sectors.map(s => <option key={s} value={s} className="bg-[#0B1220] text-slate-200">{s}</option>)}
            </select>
            <span className="text-sm text-slate-400">{sorted.length} positions</span>
          </div>
          <button className="flex items-center gap-1.5 text-sm text-slate-300 hover:text-white px-3 py-1.5 rounded-md hover:bg-white/[0.03]">
            <Download className="w-4 h-4" /> Export
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[#1E3A5F] bg-white/[0.02]">
                {[
                  { key: 'ticker', label: 'Ticker' },
                  { key: 'asset_name', label: 'Name' },
                  { key: 'asset_class', label: 'Class' },
                  { key: 'sector', label: 'Sector' },
                  { key: 'region', label: 'Region' },
                  { key: 'quantity', label: 'Qty' },
                  { key: 'market_value', label: 'Mkt Value' },
                  { key: 'weight_pct', label: 'Weight' },
                  { key: 'daily_pnl', label: 'Daily P&L' },
                  { key: 'unrealized_pnl', label: 'Unreal. P&L' },
                  { key: 'var_contribution', label: 'VaR Contrib' },
                  ...(hasDv01 ? [{ key: 'dv01', label: 'DV01 (per +1bp)' }] : []),
                  ...(hasCs01 ? [{ key: 'cs01', label: 'CS01 (per +1bp)' }] : []),
                ].map(({ key, label }) => (
                  <th key={key}
                    onClick={() => toggleSort(key)}
                    className="px-3 py-2.5 text-left text-xs font-semibold text-slate-400 uppercase tracking-wide cursor-pointer hover:text-slate-200">
                    <span className="flex items-center gap-1">
                      {label}
                      {sortCol === key && <ArrowUpDown className="w-3 h-3" />}
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {loading ? (
                <tr><td colSpan={11 + (hasDv01 ? 1 : 0) + (hasCs01 ? 1 : 0)} className="px-3 py-8 text-center text-slate-500">Loading...</td></tr>
              ) : sorted.map((p: any) => (
                <tr key={p.id} className="hover:bg-white/[0.02] transition-colors">
                  <td className="px-3 py-2.5 font-medium text-databricks-red">{p.ticker}</td>
                  <td className="px-3 py-2.5 text-slate-200 max-w-[160px] truncate">{p.asset_name}</td>
                  <td className="px-3 py-2.5 text-slate-300">{p.asset_class}</td>
                  <td className="px-3 py-2.5 text-slate-300">{p.sector}</td>
                  <td className="px-3 py-2.5">
                    <span className="text-xs px-1.5 py-0.5 rounded bg-[#143460] text-slate-300">{p.region}</span>
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-slate-200">
                    {p.quantity == null || Number.isNaN(p.quantity) ? '—' : formatNumber(p.quantity)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono font-semibold text-white">{formatCurrency(p.market_value, true)}</td>
                  <td className="px-3 py-2.5 text-right font-mono text-slate-300">{p.weight_pct == null ? '—' : `${p.weight_pct.toFixed(1)}%`}</td>
                  <td className={`px-3 py-2.5 text-right font-mono font-medium ${p.daily_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {formatCurrency(p.daily_pnl, true)}
                  </td>
                  <td className={`px-3 py-2.5 text-right font-mono ${p.unrealized_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {formatCurrency(p.unrealized_pnl, true)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-slate-300">{formatCurrency(p.var_contribution, true)}</td>
                  {hasDv01 && (
                    <td className={`px-3 py-2.5 text-right font-mono ${p.dv01 == null ? 'text-slate-500' : (p.dv01 < 0 ? 'text-red-400' : 'text-slate-200')}`}>
                      {fmtBp(p.dv01)}
                    </td>
                  )}
                  {hasCs01 && (
                    <td className={`px-3 py-2.5 text-right font-mono ${p.cs01 == null ? 'text-slate-500' : (p.cs01 < 0 ? 'text-red-400' : 'text-slate-200')}`}>
                      {fmtBp(p.cs01)}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
            {!loading && sorted.length > 0 && (
              <tfoot>
                <tr className="border-t-2 border-[#1E3A5F] bg-white/[0.03] font-semibold">
                  <td className="px-3 py-2.5 text-white">TOTAL</td>
                  <td className="px-3 py-2.5 text-slate-400 text-xs">{sorted.length} positions</td>
                  <td className="px-3 py-2.5" />
                  <td className="px-3 py-2.5" />
                  <td className="px-3 py-2.5" />
                  <td className="px-3 py-2.5 text-right font-mono text-slate-200">{formatNumber(totals.quantity)}</td>
                  <td className="px-3 py-2.5 text-right font-mono font-semibold text-white">{formatCurrency(totals.market_value, true)}</td>
                  <td className="px-3 py-2.5 text-right font-mono text-slate-200">{totals.weight_pct.toFixed(1)}%</td>
                  <td className={`px-3 py-2.5 text-right font-mono font-semibold ${totals.daily_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {formatCurrency(totals.daily_pnl, true)}
                  </td>
                  <td className={`px-3 py-2.5 text-right font-mono font-semibold ${totals.unrealized_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {formatCurrency(totals.unrealized_pnl, true)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-slate-200">{formatCurrency(totals.var_contribution, true)}</td>
                  {hasDv01 && (
                    <td className={`px-3 py-2.5 text-right font-mono ${totals.dv01 < 0 ? 'text-red-400' : 'text-slate-200'}`}>
                      {fmtBp(totals.dv01)}
                    </td>
                  )}
                  {hasCs01 && (
                    <td className={`px-3 py-2.5 text-right font-mono ${totals.cs01 < 0 ? 'text-red-400' : 'text-slate-200'}`}>
                      {fmtBp(totals.cs01)}
                    </td>
                  )}
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      </div>
    </div>
  )
}
