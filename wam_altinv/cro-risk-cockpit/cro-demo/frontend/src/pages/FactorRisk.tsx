import { useFund } from '@/context/FundContext'
import { useFactorRisk } from '@/hooks/useAnalytics'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell,
} from 'recharts'

// Dark-theme palette — Databricks red as primary, cool blues/grays for ranks
const FACTOR_COLORS: Record<string, string> = {
  Market:   '#FF3621',  // Databricks red — dominant systematic factor
  Style:    '#FF6B4A',
  Sector:   '#3B82F6',
  Country:  '#60A5FA',
  Currency: '#93C5FD',
  Specific: '#64748B',
}

function expColor(active: number) {
  if (active > 0.15) return 'text-emerald-400'
  if (active < -0.15) return 'text-red-400'
  return 'text-slate-300'
}

function Bar2({ value, max }: { value: number; max: number }) {
  const pct = (Math.abs(value) / max) * 100
  const pos = value >= 0
  return (
    <div className="flex items-center gap-2">
      <div className="w-1/2 flex justify-end">
        {!pos && (
          <div className="h-3.5 rounded-sm bg-red-500/80" style={{ width: `${pct}%` }} />
        )}
      </div>
      <div className="w-12 text-center text-[10px] font-bold tabular-nums text-slate-200">{value.toFixed(2)}</div>
      <div className="w-1/2">
        {pos && (
          <div className="h-3.5 rounded-sm bg-emerald-500/80" style={{ width: `${pct}%` }} />
        )}
      </div>
    </div>
  )
}

// Custom tooltip styled for dark theme
function DarkTooltip({ active, payload, formatter }: any) {
  if (!active || !payload || !payload.length) return null
  return (
    <div className="bg-[#0B1220] border border-[#1E3A5F] rounded px-2.5 py-1.5 shadow-xl">
      <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-0.5">{payload[0].payload.name}</p>
      {payload.map((p: any, i: number) => (
        <p key={i} className="text-[11px] tabular-nums text-white">
          <span className="text-slate-400">{p.name}: </span>
          {formatter ? formatter(p.value) : p.value}
        </p>
      ))}
    </div>
  )
}

export default function FactorRisk() {
  const { selectedFund } = useFund()
  const { data: fr, loading } = useFactorRisk(selectedFund)

  if (loading || !fr) {
    return <div className="flex items-center justify-center h-64 text-[12px] text-slate-400">Loading factor data…</div>
  }

  const maxActive = Math.max(...(fr.style_exposures ?? []).map((e: any) => Math.abs(e.active)), 0.5)

  const riskBars = (fr.factor_groups ?? []).map((f: any) => ({
    name: f.group, risk: f.risk, active: f.active_risk, systematic: f.systematic,
    color: FACTOR_COLORS[f.group] ?? '#64748B',
  }))

  const contribData = (fr.factor_groups ?? []).map((f: any) => ({
    name: f.group, contribution: f.contribution_pct,
  }))

  return (
    <div className="space-y-4">
      {/* ── Risk summary strip ── */}
      <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
        <div className="grid grid-cols-6 gap-6 divide-x divide-[#1E3A5F]">
          {[
            { label: 'Total Risk', value: `${fr.total_risk.toFixed(2)}%`, sub: 'Annualised' },
            { label: 'Active Risk (TE)', value: `${fr.active_risk.toFixed(2)}%`, sub: `vs ${fr.benchmark}` },
            { label: 'Systematic Risk', value: `${(fr.factor_groups?.filter((f: any) => f.systematic).reduce((s: number, f: any) => s + f.risk, 0) ?? 0).toFixed(2)}%`, sub: 'Factor-driven' },
            { label: 'Specific Risk', value: `${(fr.factor_groups?.find((f: any) => !f.systematic)?.risk ?? 0).toFixed(2)}%`, sub: 'Idiosyncratic' },
            { label: 'Info Ratio', value: fr.info_ratio.toFixed(2), sub: 'Active return / TE' },
            { label: 'Portfolio Beta', value: fr.beta.toFixed(2), sub: `vs ${fr.benchmark}` },
          ].map((m, i) => (
            <div key={m.label} className={i > 0 ? 'pl-6' : ''}>
              <span className="text-[9px] font-bold uppercase tracking-widest text-slate-400">{m.label}</span>
              <p className="text-2xl font-bold text-white tabular-nums mt-1">{m.value}</p>
              <p className="text-[10px] text-slate-500 mt-0.5">{m.sub}</p>
            </div>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4">
        {/* Factor Risk Bars */}
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-4">Risk by Factor Group (Ann. %)</h3>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={riskBars} layout="vertical" barSize={14} barGap={4} margin={{ left: 0, right: 16, top: 8, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E3A5F" horizontal={false} />
              <XAxis type="number" tick={{ fontSize: 10, fill: '#94A3B8' }} tickFormatter={(v) => `${v.toFixed(1)}%`} stroke="#1E3A5F" />
              <YAxis type="category" dataKey="name" tick={{ fontSize: 11, fill: '#CBD5E1' }} width={64} stroke="#1E3A5F" />
              <Tooltip content={<DarkTooltip formatter={(v: number) => `${v.toFixed(2)}%`} />} cursor={{ fill: 'rgba(255,255,255,0.04)' }} />
              <Bar dataKey="risk" name="Total" radius={2}>
                {riskBars.map((f: any, i: number) => (
                  <Cell key={i} fill={f.color} />
                ))}
              </Bar>
              <Bar dataKey="active" name="Active" radius={2} fill="#475569" opacity={0.7} />
            </BarChart>
          </ResponsiveContainer>
          <div className="flex gap-4 mt-2 text-[10px] text-slate-400">
            <span className="flex items-center gap-1.5"><span className="w-3 h-2 rounded-sm inline-block bg-databricks-red" /> Factor (systematic)</span>
            <span className="flex items-center gap-1.5"><span className="w-3 h-2 rounded-sm inline-block bg-slate-500" /> Active contribution</span>
          </div>
        </div>

        {/* Risk Contribution % */}
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-4">Risk Contribution (% of Total)</h3>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={contribData} layout="vertical" barSize={18} margin={{ left: 0, right: 16, top: 8, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E3A5F" horizontal={false} />
              <XAxis type="number" tick={{ fontSize: 10, fill: '#94A3B8' }} tickFormatter={(v) => `${v.toFixed(0)}%`} domain={[0, 55]} stroke="#1E3A5F" />
              <YAxis type="category" dataKey="name" tick={{ fontSize: 11, fill: '#CBD5E1' }} width={64} stroke="#1E3A5F" />
              <Tooltip content={<DarkTooltip formatter={(v: number) => `${v.toFixed(1)}%`} />} cursor={{ fill: 'rgba(255,255,255,0.04)' }} />
              <Bar dataKey="contribution" radius={2}>
                {contribData.map((f: any, i: number) => (
                  <Cell key={i} fill={FACTOR_COLORS[f.name] ?? '#64748B'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4">
        {/* Style Factor Exposures */}
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-3">Style Factor Exposures</h3>
          <table className="w-full">
            <thead>
              <tr className="border-b border-[#1E3A5F]">
                {['Factor', 'Portfolio', 'Benchmark', 'Active', 'Direction'].map((h) => (
                  <th key={h} className={`pb-2 text-[9px] font-bold uppercase tracking-widest text-slate-400 ${h !== 'Factor' ? 'text-right' : ''} px-2 first:pl-0`}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {(fr.style_exposures ?? []).map((e: any) => (
                <tr key={e.factor} className="hover:bg-white/[0.02]">
                  <td className="py-1.5 pl-0 px-2 text-[11px] font-medium text-slate-200">{e.factor}</td>
                  <td className="py-1.5 px-2 text-right text-[11px] tabular-nums text-slate-200">{e.portfolio.toFixed(2)}</td>
                  <td className="py-1.5 px-2 text-right text-[11px] tabular-nums text-slate-500">{e.benchmark.toFixed(2)}</td>
                  <td className={`py-1.5 px-2 text-right text-[11px] tabular-nums font-semibold ${expColor(e.active)}`}>
                    {e.active >= 0 ? '+' : ''}{e.active.toFixed(2)}
                  </td>
                  <td className="py-1.5 px-2 w-32">
                    <Bar2 value={e.active} max={maxActive} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-[10px] text-slate-500">Active exposure = Portfolio − Benchmark. <span className="text-emerald-400">Green</span> = long tilt, <span className="text-red-400">Red</span> = short/defensive tilt.</p>
        </div>

        {/* MCTR — Top Risk Contributors */}
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-3">Marginal Contribution to Risk (MCTR)</h3>
          <table className="w-full">
            <thead>
              <tr className="border-b border-[#1E3A5F]">
                {['Holding', 'Asset Class', 'MCTR', '% Risk Contrib.'].map((h) => (
                  <th key={h} className={`pb-2 text-[9px] font-bold uppercase tracking-widest text-slate-400 px-2 first:pl-0 ${h !== 'Holding' && h !== 'Asset Class' ? 'text-right' : ''}`}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {(fr.mctr ?? []).sort((a: any, b: any) => b.risk_contribution - a.risk_contribution).map((m: any, i: number) => (
                <tr key={i} className="hover:bg-white/[0.02]">
                  <td className="py-1.5 pl-0 px-2 text-[11px] font-bold text-databricks-red">{m.ticker}</td>
                  <td className="py-1.5 px-2 text-[11px] text-slate-400">{m.asset_class}</td>
                  <td className="py-1.5 px-2 text-right text-[11px] tabular-nums font-medium text-slate-200">{m.mctr.toFixed(3)}</td>
                  <td className="py-1.5 px-2">
                    <div className="flex items-center gap-2 justify-end">
                      <div className="w-20 bg-[#143460] h-1.5 rounded-full overflow-hidden">
                        <div className="h-full bg-databricks-red rounded-full" style={{ width: `${Math.min(m.risk_contribution / 6 * 100, 100)}%` }} />
                      </div>
                      <span className="text-[11px] tabular-nums text-slate-200 w-10 text-right">{m.risk_contribution.toFixed(2)}%</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-[10px] text-slate-500">MCTR = ∂σ/∂w · w. Measures risk added by marginal increase in each position.</p>
        </div>
      </div>
    </div>
  )
}
