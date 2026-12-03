import { useEffect, useState } from 'react'
import { LoadingPill, SkelCardGrid } from '@/components/Skeleton'
import { fetchApi } from '@/lib/api'
import { formatCurrency } from '@/lib/formatters'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, LineChart, Line, Legend, Cell, ReferenceLine } from 'recharts'

type Sensitivities = { sensitivities: any[] }
type Projections   = { projections: any[] }
type Repricing     = { buckets: any[] }
type NMD           = { assumptions: any[] }

const SCENARIO_COLOR: Record<string, string> = {
  PAR_UP:    '#EF4444',
  PAR_DN:    '#10B981',
  STEEPENER: '#F59E0B',
  FLATTENER: '#8B5CF6',
  SHORT_UP:  '#EC4899',
  SHORT_DN:  '#3B82F6',
}

export default function IRRBB() {
  const [eve, setEve] = useState<Sensitivities>({ sensitivities: [] })
  const [nii, setNii] = useState<Projections>({ projections: [] })
  const [rep, setRep] = useState<Repricing>({ buckets: [] })
  const [nmd, setNmd] = useState<NMD>({ assumptions: [] })
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      fetchApi<Sensitivities>('/api/irrbb/eve'),
      fetchApi<Projections>('/api/irrbb/nii'),
      fetchApi<Repricing>('/api/irrbb/repricing'),
      fetchApi<NMD>('/api/irrbb/nmd'),
    ])
      .then(([e, n, r, m]) => { setEve(e); setNii(n); setRep(r); setNmd(m) })
      .finally(() => setLoading(false))
  }, [])

  const worst = [...eve.sensitivities].sort((a, b) =>
    Math.abs(Number(b.delta_eve_usd)) - Math.abs(Number(a.delta_eve_usd))
  )[0]
  const breachCount = eve.sensitivities.filter(s => s.breach_15pct).length

  const eveChart = eve.sensitivities.map(s => ({
    scenario: s.scenario_name,
    scenarioId: s.scenario_id,
    eve: Number(s.delta_eve_usd) / 1e9,
    pct: Number(s.delta_eve_pct_cet1),
    breach: !!s.breach_15pct,
  }))

  // NII chart: pivot months × scenarios
  const months = Array.from({ length: 12 }, (_, i) => i + 1)
  const niiByScenario: Record<string, any[]> = {}
  for (const p of nii.projections) {
    const sid = p.scenario_id
    if (!niiByScenario[sid]) niiByScenario[sid] = []
    niiByScenario[sid].push(p)
  }
  const niiChart = months.map(m => {
    const row: any = { month: `M${m}` }
    for (const sid of Object.keys(niiByScenario)) {
      const r = niiByScenario[sid].find(p => Number(p.projection_month) === m)
      if (r) row[sid] = Number(r.delta_nii_usd) / 1e6
    }
    return row
  })

  const repChart = rep.buckets.map(b => ({
    bucket: b.repricing_bucket,
    assets:      Number(b.assets_usd) / 1e9,
    liabilities: -Number(b.liabilities_usd) / 1e9,
    gap:         Number(b.gap_usd) / 1e9,
  }))

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">IRRBB</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-widest text-databricks-red bg-blue-500/10 border border-blue-500/40 px-2 py-0.5 rounded mr-2">Consolidated Bank View</span>
            Basel BCBS d368 · 6 Prescribed Scenarios · EVE & NII
          </p>
        </div>
        {loading && <LoadingPill />}
      </div>

      {/* KPI Cards */}
      {loading ? <SkelCardGrid cols={4} count={4} /> : (
        <div className="grid grid-cols-4 gap-3">
          <KPICard label="Worst ΔEVE" value={worst ? formatCurrency(Number(worst.delta_eve_usd), true) : '—'} sub={worst ? worst.scenario_name : ''} color="text-red-400" />
          <KPICard label="Worst ΔEVE % CET1" value={worst ? `${Number(worst.delta_eve_pct_cet1).toFixed(1)}%` : '—'} sub="Basel outlier test: 15%" color={worst && Number(worst.delta_eve_pct_cet1) < -15 ? 'text-red-400' : 'text-amber-400'} />
          <KPICard label="Scenarios Breaching 15%" value={String(breachCount)} sub="of 6 Basel scenarios" color={breachCount > 0 ? 'text-red-400' : 'text-emerald-400'} />
          <KPICard label="Asset Sensitivity" value="Positive" sub="Bank gains in rising-rate env" color="text-emerald-400" />
        </div>
      )}

      {/* EVE Sensitivity Chart */}
      <div data-tour="irrbb-eve-chart">
      <Panel title="ΔEVE per Basel Scenario">
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={eveChart} layout="vertical" margin={{ left: 80 }}>
            <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
            <XAxis type="number" tickFormatter={(v) => `$${v.toFixed(1)}B`} tick={{ fill: '#94a3b8', fontSize: 10 }} />
            <YAxis type="category" dataKey="scenario" tick={{ fill: '#cbd5e1', fontSize: 11 }} />
            <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => `$${Number(v).toFixed(2)}B`} />
            <ReferenceLine x={0} stroke="#64748B" />
            <Bar dataKey="eve" name="ΔEVE">
              {eveChart.map((e, i) => (
                <Cell key={i} fill={e.breach ? '#EF4444' : (e.eve < 0 ? '#F59E0B' : '#10B981')} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
        <div className="text-[10px] text-slate-500 mt-2 px-2">
          Red bars = breach Basel 15% outlier test (ΔEVE &gt; 15% of Tier 1). Amber = adverse but within limit. Green = beneficial scenario.
        </div>
      </Panel>
      </div>

      {/* NII Projection */}
      <Panel title="12-Month NII Projection (ΔNII per scenario, $M)">
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={niiChart}>
            <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
            <XAxis dataKey="month" tick={{ fill: '#94a3b8', fontSize: 10 }} />
            <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `$${v.toFixed(0)}M`} />
            <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => `$${Number(v).toFixed(1)}M`} />
            <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
            <ReferenceLine y={0} stroke="#64748B" />
            {Object.keys(niiByScenario).map(sid => (
              <Line key={sid} type="monotone" dataKey={sid} stroke={SCENARIO_COLOR[sid] || '#94a3b8'} dot={false} strokeWidth={2} name={sid} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </Panel>

      <div className="grid grid-cols-2 gap-4">
        {/* Repricing Gap */}
        <Panel title="Repricing Gap by Bucket">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={repChart}>
              <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
              <XAxis dataKey="bucket" tick={{ fill: '#94a3b8', fontSize: 9 }} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `$${v.toFixed(0)}B`} />
              <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => `$${Number(v).toFixed(2)}B`} />
              <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
              <ReferenceLine y={0} stroke="#64748B" />
              <Bar dataKey="assets" fill="#3B82F6" name="Assets" stackId="g" />
              <Bar dataKey="liabilities" fill="#EF4444" name="Liabilities" stackId="g" />
            </BarChart>
          </ResponsiveContainer>
          <div className="text-[10px] text-slate-500 mt-2 px-2">
            Positive net gap in &lt;1y buckets = asset-sensitive. Drives NII upside in rising rates.
          </div>
        </Panel>

        {/* NMD Assumptions */}
        <Panel title="Non-Maturity Deposit Assumptions">
          <div className="overflow-x-auto">
            <table className="w-full text-[11px]">
              <thead>
                <tr className="border-b border-[#1E3A5F] text-left text-slate-400 uppercase text-[9px] tracking-wider">
                  <th className="px-2 py-1.5">Product</th>
                  <th className="px-2 py-1.5 text-right">Beta</th>
                  <th className="px-2 py-1.5 text-right">Decay</th>
                  <th className="px-2 py-1.5 text-right">Core Stable</th>
                  <th className="px-2 py-1.5 text-right">Eff Dur (y)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#143460]">
                {nmd.assumptions.map((a: any, i: number) => (
                  <tr key={i} className="hover:bg-white/[0.02]">
                    <td className="px-2 py-1.5 text-white font-medium">{a.product_name}</td>
                    <td className="px-2 py-1.5 text-right font-mono text-slate-200">{(Number(a.beta_pct) * 100).toFixed(0)}%</td>
                    <td className="px-2 py-1.5 text-right font-mono text-slate-200">{(Number(a.decay_rate_annual) * 100).toFixed(0)}%</td>
                    <td className="px-2 py-1.5 text-right font-mono text-slate-200">{(Number(a.core_stable_share) * 100).toFixed(0)}%</td>
                    <td className="px-2 py-1.5 text-right font-mono text-white font-semibold">{Number(a.effective_duration).toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="text-[10px] text-slate-500 mt-2 px-2">
            Beta = % rate pass-through. Decay = annual run-off. Drives IRRBB for non-contractual liabilities.
          </div>
        </Panel>
      </div>
    </div>
  )
}

function KPICard({ label, value, sub, color }: { label: string; value: string; sub: string; color: string }) {
  return (
    <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
      <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400">{label}</p>
      <p className={`text-2xl font-bold mt-1 ${color}`}>{value}</p>
      <p className="text-[10px] text-slate-500 mt-1">{sub}</p>
    </div>
  )
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="bg-[#0B1220] border border-[#1E3A5F] rounded">
      <div className="px-4 py-2.5 border-b border-[#1E3A5F]">
        <h3 className="text-[11px] font-bold uppercase tracking-widest text-slate-300">{title}</h3>
      </div>
      <div className="p-3">{children}</div>
    </div>
  )
}
