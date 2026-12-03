import { useEffect, useState } from 'react'
import { fetchApi } from '@/lib/api'
import { TrendingUp, TrendingDown, Minus } from 'lucide-react'

interface CurvePoint {
  currency: string
  tenor: string
  tenor_yr: number
  rate_pct: number | null
  change_1d_bp: number | null
  change_7d_bp: number | null
  change_30d_bp: number | null
}

interface FundDV01Row {
  maturity_bucket: string
  currency: string
  total_dv01: number
  n_positions: number
}

interface SnapshotResp {
  as_of: string | null
  curves: CurvePoint[]
  fund_dv01: FundDV01Row[]
}

const TENOR_ORDER = ['3M', '6M', '1Y', '2Y', '5Y', '10Y', '30Y']

function bpCell(bp: number | null) {
  if (bp == null) return <span className="text-slate-300">—</span>
  const positive = bp > 0
  const color = bp > 0 ? 'text-red-400' : bp < 0 ? 'text-emerald-400' : 'text-slate-500'
  const Icon = bp > 0 ? TrendingUp : bp < 0 ? TrendingDown : Minus
  return (
    <span className={`inline-flex items-center gap-0.5 font-mono tabular-nums ${color}`}>
      <Icon className="w-2.5 h-2.5" />
      {positive ? '+' : ''}{bp.toFixed(1)}
    </span>
  )
}

export default function YieldCurveSnapshot({ fundId }: { fundId: string }) {
  const [data, setData] = useState<SnapshotResp | null>(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    if (!fundId) return
    setLoading(true)
    fetchApi<SnapshotResp>(`/api/rates/snapshot?fund_id=${encodeURIComponent(fundId)}`)
      .then(setData)
      .catch(() => setData(null))
      .finally(() => setLoading(false))
  }, [fundId])

  // Group curves by currency, sorted by canonical tenor order
  const curvesByCcy: Record<string, CurvePoint[]> = {}
  for (const c of data?.curves ?? []) {
    if (!curvesByCcy[c.currency]) curvesByCcy[c.currency] = []
    curvesByCcy[c.currency].push(c)
  }
  for (const ccy of Object.keys(curvesByCcy)) {
    curvesByCcy[ccy].sort((a, b) => TENOR_ORDER.indexOf(a.tenor) - TENOR_ORDER.indexOf(b.tenor))
  }
  const ccyOrder = ['CAD', 'USD', 'EUR', 'GBP', 'JPY'].filter((c) => curvesByCcy[c])

  // Fund DV01 lookup
  const dv01Lookup: Record<string, number> = {}
  for (const r of data?.fund_dv01 ?? []) {
    dv01Lookup[`${r.currency}:${r.maturity_bucket}`] = r.total_dv01
  }

  return (
    <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
      <div className="flex items-center justify-between mb-3">
        <div>
          <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Yield Curve Snapshot</h3>
          <p className="text-[10px] text-slate-400 mt-0.5">
            Reference rates · book DV01 exposure shown when held
            {data?.as_of && <span className="ml-2 text-slate-300">· as of {data.as_of}</span>}
          </p>
        </div>
      </div>
      {loading ? (
        <div className="py-8 text-center text-[12px] text-slate-400">Loading curves…</div>
      ) : ccyOrder.length === 0 ? (
        <div className="py-8 text-center text-[12px] text-slate-400">No curve data</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-[11px]">
            <thead>
              <tr className="border-b border-[#1E3A5F]">
                <th className="text-left px-2 py-1.5 text-[9px] font-bold uppercase tracking-widest text-slate-400">CCY</th>
                {TENOR_ORDER.map((t) => (
                  <th key={t} className="text-right px-2 py-1.5 text-[9px] font-bold uppercase tracking-widest text-slate-400">{t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ccyOrder.map((ccy) => {
                const points = curvesByCcy[ccy] ?? []
                return (
                  <>
                    {/* Rate row */}
                    <tr key={`${ccy}-rate`} className="border-b border-[#1E3A5F]">
                      <td className="px-2 py-1.5 font-bold text-white">{ccy}</td>
                      {TENOR_ORDER.map((t) => {
                        const p = points.find((x) => x.tenor === t)
                        return (
                          <td key={t} className="text-right px-2 py-1.5 font-mono tabular-nums text-white">
                            {p?.rate_pct != null ? `${p.rate_pct.toFixed(2)}%` : '—'}
                          </td>
                        )
                      })}
                    </tr>
                    {/* 1d change */}
                    <tr className="border-b border-[#1E3A5F]">
                      <td className="px-2 py-1 text-[9px] text-slate-400 italic">1d Δ (bp)</td>
                      {TENOR_ORDER.map((t) => {
                        const p = points.find((x) => x.tenor === t)
                        return (
                          <td key={t} className="text-right px-2 py-1 text-[10px]">
                            {bpCell(p?.change_1d_bp ?? null)}
                          </td>
                        )
                      })}
                    </tr>
                    {/* 30d change */}
                    <tr className="border-b border-[#1E3A5F]">
                      <td className="px-2 py-1 text-[9px] text-slate-400 italic">30d Δ (bp)</td>
                      {TENOR_ORDER.map((t) => {
                        const p = points.find((x) => x.tenor === t)
                        return (
                          <td key={t} className="text-right px-2 py-1 text-[10px]">
                            {bpCell(p?.change_30d_bp ?? null)}
                          </td>
                        )
                      })}
                    </tr>
                    {/* Fund DV01 exposure (only if any maturity bucket lights up) */}
                    {(() => {
                      const hasExposure = TENOR_ORDER.some((t) => dv01Lookup[`${ccy}:${t}`])
                      if (!hasExposure) return null
                      return (
                        <tr className="border-b-2 border-[#1E3A5F] bg-blue-500/10">
                          <td className="px-2 py-1.5 text-[9px] font-bold uppercase tracking-widest text-databricks-red">
                            DV01 ({ccy})
                          </td>
                          {TENOR_ORDER.map((t) => {
                            const dv = dv01Lookup[`${ccy}:${t}`]
                            return (
                              <td key={t} className="text-right px-2 py-1.5 font-mono tabular-nums text-barra-navy text-[10px]">
                                {dv ? `$${(dv / 1000).toFixed(0)}K` : '—'}
                              </td>
                            )
                          })}
                        </tr>
                      )
                    })()}
                  </>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
