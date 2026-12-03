import { useEffect, useState } from 'react'
import { fetchApi } from '@/lib/api'
import { LoadingPill, SkelCardGrid } from '@/components/Skeleton'
import { formatCurrency } from '@/lib/formatters'
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, BarChart, Bar, Legend, ReferenceLine, Cell } from 'recharts'

type SnapResp   = { latest: any; history: any[] }
type RWAResp    = { by_business_line: any[] }
type StressResp = { impacts: any[] }

const SCEN_COLOR: Record<string, string> = {
  BASELINE: '#10B981',
  ADVERSE: '#F59E0B',
  SEVERELY_ADVERSE: '#EF4444',
}

export default function Capital() {
  const [snap,   setSnap]   = useState<SnapResp>({ latest: {}, history: [] })
  const [rwa,    setRwa]    = useState<RWAResp>({ by_business_line: [] })
  const [stress, setStress] = useState<StressResp>({ impacts: [] })
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      fetchApi<SnapResp>('/api/capital/snapshot?days=90'),
      fetchApi<RWAResp>('/api/capital/rwa'),
      fetchApi<StressResp>('/api/capital/stress'),
    ])
      .then(([s, r, st]) => { setSnap(s); setRwa(r); setStress(st) })
      .finally(() => setLoading(false))
  }, [])

  const l = snap.latest || {}
  const cet1Ratio = Number(l.cet1_ratio ?? 0)
  const req = Number(l.cet1_total_requirement ?? 7)
  const headroom = Number(l.cet1_buffer_headroom ?? 0)

  const trend = snap.history.map(h => ({
    date: String(h.calc_date).slice(5),
    cet1: Number(h.cet1_ratio),
    t1:   Number(h.tier1_ratio),
    tc:   Number(h.total_capital_ratio),
    lev:  Number(h.leverage_ratio),
  }))

  const rwaChart = rwa.by_business_line.map(b => ({
    bl: b.business_line,
    credit: Number(b.credit_rwa_usd) / 1e9,
    market: Number(b.market_rwa_usd) / 1e9,
    op:     Number(b.op_rwa_usd) / 1e9,
    cva:    Number(b.cva_rwa_usd) / 1e9,
  }))

  const totalRWA = rwa.by_business_line.reduce((a, b) => a + Number(b.total_rwa_usd), 0)
  const totalCredit = rwa.by_business_line.reduce((a, b) => a + Number(b.credit_rwa_usd), 0)
  const totalMarket = rwa.by_business_line.reduce((a, b) => a + Number(b.market_rwa_usd), 0)
  const totalOp = rwa.by_business_line.reduce((a, b) => a + Number(b.op_rwa_usd), 0)
  const totalCVA = rwa.by_business_line.reduce((a, b) => a + Number(b.cva_rwa_usd), 0)

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Capital Adequacy</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-widest text-purple-300 bg-purple-500/10 border border-purple-500/40 px-2 py-0.5 rounded mr-2">Bank · Capital</span>
            CET1 · Tier 1 · Total Capital · Leverage · RWA · Buffers
          </p>
        </div>
        <div className="flex items-center gap-3 text-[10px] text-slate-500">
          {loading && <LoadingPill />}
          {l.calc_date && <>as of {String(l.calc_date).slice(0,10)}</>}
        </div>
      </div>

      {/* KPI cards */}
      {loading ? <SkelCardGrid cols={4} count={5} /> : (
        <div className="grid grid-cols-5 gap-3">
          <KPICard label="CET1 Ratio" value={`${cet1Ratio.toFixed(2)}%`} sub={`vs ${req.toFixed(1)}% reqd`} color={headroom > 2.5 ? 'text-emerald-400' : headroom > 0 ? 'text-amber-400' : 'text-red-400'} />
          <KPICard label="Tier 1 Ratio" value={`${Number(l.tier1_ratio ?? 0).toFixed(2)}%`} sub="vs 8.5% min+CCB" color="text-emerald-400" />
          <KPICard label="Total Capital" value={`${Number(l.total_capital_ratio ?? 0).toFixed(2)}%`} sub="vs 10.5% min+CCB" color="text-emerald-400" />
          <KPICard label="Leverage Ratio" value={`${Number(l.leverage_ratio ?? 0).toFixed(2)}%`} sub="vs 3% Basel min" color="text-emerald-400" />
          <KPICard label="Buffer Headroom" value={`${headroom.toFixed(2)}%`} sub={`${formatCurrency(headroom * Number(l.total_rwa_usd ?? 0) / 100, true)} cushion`} color={headroom > 2.5 ? 'text-emerald-400' : 'text-amber-400'} />
        </div>
      )}

      {/* Capital ratio trend */}
      <Panel title="Capital Ratio Trend (90d) — All Major Ratios">
        <ResponsiveContainer width="100%" height={250}>
          <LineChart data={trend}>
            <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
            <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} />
            <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `${v.toFixed(0)}%`} />
            <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => `${Number(v).toFixed(2)}%`} />
            <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
            <ReferenceLine y={7} stroke="#EF4444" strokeDasharray="3 3" label={{ value: 'CET1 reqd 7%', fill: '#EF4444', fontSize: 9 }} />
            <Line type="monotone" dataKey="cet1" stroke="#10B981" dot={false} strokeWidth={2} name="CET1 Ratio" />
            <Line type="monotone" dataKey="t1"   stroke="#3B82F6" dot={false} strokeWidth={2} name="Tier 1 Ratio" />
            <Line type="monotone" dataKey="tc"   stroke="#8B5CF6" dot={false} strokeWidth={2} name="Total Capital" />
            <Line type="monotone" dataKey="lev"  stroke="#F59E0B" dot={false} strokeWidth={2} name="Leverage Ratio" />
          </LineChart>
        </ResponsiveContainer>
      </Panel>

      <div className="grid grid-cols-2 gap-4">
        {/* RWA waterfall by business line */}
        <Panel title="RWA Decomposition by Business Line">
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={rwaChart} layout="vertical" margin={{ left: 100 }}>
              <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
              <XAxis type="number" tickFormatter={(v) => `$${v.toFixed(0)}B`} tick={{ fill: '#94a3b8', fontSize: 10 }} />
              <YAxis type="category" dataKey="bl" tick={{ fill: '#cbd5e1', fontSize: 10 }} width={120} />
              <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => `$${Number(v).toFixed(2)}B`} />
              <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
              <Bar dataKey="credit" stackId="rwa" fill="#3B82F6" name="Credit" />
              <Bar dataKey="market" stackId="rwa" fill="#EF4444" name="Market" />
              <Bar dataKey="op"     stackId="rwa" fill="#F59E0B" name="Op" />
              <Bar dataKey="cva"    stackId="rwa" fill="#8B5CF6" name="CVA" />
            </BarChart>
          </ResponsiveContainer>
          <div className="grid grid-cols-4 gap-2 mt-3 pt-3 border-t border-[#1E3A5F]">
            <RWATotal label="Credit" value={totalCredit} pct={totalCredit / totalRWA * 100} color="text-blue-400" />
            <RWATotal label="Market" value={totalMarket} pct={totalMarket / totalRWA * 100} color="text-red-400" />
            <RWATotal label="Op" value={totalOp} pct={totalOp / totalRWA * 100} color="text-amber-400" />
            <RWATotal label="CVA" value={totalCVA} pct={totalCVA / totalRWA * 100} color="text-purple-400" />
          </div>
        </Panel>

        {/* Stress capital bridge */}
        <Panel title="Stress Capital Bridge (Single-Shot Impact)">
          <div className="space-y-3 p-2">
            {stress.impacts.map((s: any) => (
              <div key={s.scenario_id} className={`p-3 rounded border ${
                s.flagged_for_capital_action ? 'bg-red-500/10 border-red-500/40' :
                Number(s.cet1_decline_pct) > 5 ? 'bg-amber-500/10 border-amber-500/40' :
                'bg-emerald-500/10 border-emerald-500/40'
              }`}>
                <div className="flex justify-between items-center mb-2">
                  <span className="text-[12px] font-semibold text-white" style={{ color: SCEN_COLOR[s.scenario_id] }}>{s.scenario_id.replace('_', ' ')}</span>
                  {s.flagged_for_capital_action && (
                    <span className="text-[9px] font-bold uppercase tracking-widest text-red-300 bg-red-500/20 px-2 py-0.5 rounded border border-red-500/40">Capital Action Required</span>
                  )}
                </div>
                <div className="grid grid-cols-3 gap-3 text-[10px]">
                  <BridgeStat label="RWA Increase" value={`+${Number(s.rwa_increase_pct).toFixed(0)}%`} />
                  <BridgeStat label="CET1 Decline" value={`-${Number(s.cet1_decline_pct).toFixed(1)}%`} />
                  <BridgeStat label="Post-Stress CET1" value={`${Number(s.post_stress_cet1_ratio).toFixed(2)}%`} />
                </div>
                <div className="text-[10px] text-slate-400 mt-1">
                  Headroom shifts {Number(s.headroom_change_pct) >= 0 ? '+' : ''}{Number(s.headroom_change_pct).toFixed(1)} pp
                </div>
              </div>
            ))}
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

function RWATotal({ label, value, pct, color }: { label: string; value: number; pct: number; color: string }) {
  return (
    <div className="text-center">
      <p className={`text-[10px] font-bold uppercase tracking-widest ${color}`}>{label}</p>
      <p className="text-[13px] font-mono text-white mt-1">{formatCurrency(value, true)}</p>
      <p className="text-[9px] text-slate-500">{pct.toFixed(1)}%</p>
    </div>
  )
}

function BridgeStat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-[9px] font-bold uppercase tracking-widest text-slate-400">{label}</p>
      <p className="text-[12px] font-mono text-white">{value}</p>
    </div>
  )
}
