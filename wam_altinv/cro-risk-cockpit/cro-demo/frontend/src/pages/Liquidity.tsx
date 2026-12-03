import { useEffect, useState } from 'react'
import { fetchApi } from '@/lib/api'
import { LoadingPill, SkelCardGrid } from '@/components/Skeleton'
import { formatCurrency } from '@/lib/formatters'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, LineChart, Line, Legend, PieChart, Pie, Cell } from 'recharts'
import { Workflow, Database, CheckCircle2 } from 'lucide-react'

type Snapshot = {
  latest: any
  history: any[]
}
type Funding = { sources: any[] }
type Ladder = { buckets: any[] }
type Intraday = { observations: any[] }
type PipelineSnap = { latest: any; history: any[]; layers: any[]; pipeline_name: string; pipeline_id: string }

const HQLA_COLORS = ['#10B981', '#3B82F6', '#F59E0B']

export default function Liquidity() {
  const [snap, setSnap] = useState<Snapshot>({ latest: {}, history: [] })
  const [funding, setFunding] = useState<Funding>({ sources: [] })
  const [ladder, setLadder] = useState<Ladder>({ buckets: [] })
  const [intraday, setIntraday] = useState<Intraday>({ observations: [] })
  const [pipeSnap, setPipeSnap] = useState<PipelineSnap>({ latest: {}, history: [], layers: [], pipeline_name: '', pipeline_id: '' })
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      fetchApi<Snapshot>('/api/liquidity/snapshot?days=90'),
      fetchApi<Funding>('/api/liquidity/funding'),
      fetchApi<Ladder>('/api/liquidity/ladder'),
      fetchApi<Intraday>('/api/liquidity/intraday?days=7'),
      fetchApi<PipelineSnap>('/api/liquidity/pipeline-snapshot'),
    ]).then(([s, f, l, i, p]) => {
      setSnap(s); setFunding(f); setLadder(l); setIntraday(i); setPipeSnap(p)
    }).finally(() => setLoading(false))
  }, [])

  const latest = snap.latest || {}
  const lcr = Number(latest.lcr ?? 0)
  const nsfr = Number(latest.nsfr ?? 0)
  const totalHqla = Number(latest.total_hqla ?? 0)
  const netOutflows = Number(latest.net_outflows_30d ?? 0)

  const hqlaPie = [
    { name: 'Level 1',  value: Number(latest.hqla_level1  ?? 0) },
    { name: 'Level 2A', value: Number(latest.hqla_level2a ?? 0) },
    { name: 'Level 2B', value: Number(latest.hqla_level2b ?? 0) },
  ]

  // Intraday: aggregate peak per day for trend
  const intradayByDay: Record<string, number> = {}
  for (const o of intraday.observations) {
    const d = String(o.obs_date)
    intradayByDay[d] = Math.max(intradayByDay[d] ?? 0, Number(o.peak_gap_usd ?? 0))
  }
  const intradayDaily = Object.entries(intradayByDay)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, peak]) => ({ date: date.slice(5), peak }))

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Liquidity</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-widest text-databricks-red bg-blue-500/10 border border-blue-500/40 px-2 py-0.5 rounded mr-2">Consolidated Bank View</span>
            LCR · NSFR · HQLA · Funding · Intraday
          </p>
        </div>
        <div className="flex items-center gap-3 text-[10px] text-slate-500">
          {loading && <LoadingPill />}
          {latest.calc_date && <>as of {String(latest.calc_date).slice(0,10)}</>}
        </div>
      </div>

      {/* KPI Cards */}
      {loading ? <SkelCardGrid cols={4} count={4} /> : (
        <div className="grid grid-cols-4 gap-3">
          <KPICard label="LCR" value={`${lcr.toFixed(1)}%`} sub="vs 100% Basel min" color={lcr >= 100 ? 'text-emerald-400' : 'text-red-400'} />
          <KPICard label="NSFR" value={`${nsfr.toFixed(1)}%`} sub="vs 100% Basel min" color={nsfr >= 100 ? 'text-emerald-400' : 'text-red-400'} />
          <KPICard label="Total HQLA" value={formatCurrency(totalHqla, true)} sub={`L1+L2A+L2B`} color="text-white" />
          <KPICard label="Net 30d Outflows" value={formatCurrency(netOutflows, true)} sub="Stress outflows projection" color="text-amber-400" />
        </div>
      )}

      {/* Lakeflow Live Pipeline panel — bronze → silver → gold */}
      <div data-tour="liquidity-pipeline-panel">
        <PipelinePanel snap={pipeSnap} />
      </div>

      {/* LCR / NSFR Trend */}
      <Panel title="LCR & NSFR Trend (90d)">
        {loading ? <Loading /> : (
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={snap.history.map(h => ({ date: String(h.calc_date).slice(5), lcr: Number(h.lcr), nsfr: Number(h.nsfr) }))}>
              <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
              <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} domain={['dataMin - 5', 'dataMax + 5']} />
              <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} />
              <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
              <Line type="monotone" dataKey="lcr"  stroke="#10B981" dot={false} strokeWidth={2} name="LCR %" />
              <Line type="monotone" dataKey="nsfr" stroke="#3B82F6" dot={false} strokeWidth={2} name="NSFR %" />
            </LineChart>
          </ResponsiveContainer>
        )}
      </Panel>

      <div className="grid grid-cols-2 gap-4">
        {/* HQLA Composition */}
        <Panel title="HQLA Composition">
          <ResponsiveContainer width="100%" height={240}>
            <PieChart>
              <Pie data={hqlaPie} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={75} innerRadius={45} label={(entry) => `${entry.name}: ${formatCurrency(entry.value, true)}`} labelLine={false} fontSize={10}>
                {hqlaPie.map((_, i) => <Cell key={i} fill={HQLA_COLORS[i]} />)}
              </Pie>
              <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => formatCurrency(Number(v), true)} />
            </PieChart>
          </ResponsiveContainer>
          <div className="text-[10px] text-slate-500 mt-2 px-2">
            L1: sovereigns + central bank reserves (no haircut). L2A: agency MBS (15% haircut). L2B: corp IG (50% haircut).
          </div>
        </Panel>

        {/* Cash Flow Ladder */}
        <Panel title="Cash Flow Ladder">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={ladder.buckets.map(b => ({
              bucket: b.maturity_bucket,
              inflows: Number(b.inflows_usd) / 1e9,
              outflows: -Number(b.outflows_usd) / 1e9,
              net: Number(b.net_usd) / 1e9,
            }))}>
              <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
              <XAxis dataKey="bucket" tick={{ fill: '#94a3b8', fontSize: 9 }} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `$${v.toFixed(0)}B`} />
              <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => `$${Number(v).toFixed(2)}B`} />
              <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
              <Bar dataKey="inflows"  fill="#10B981" name="Inflows" stackId="cf" />
              <Bar dataKey="outflows" fill="#EF4444" name="Outflows" stackId="cf" />
            </BarChart>
          </ResponsiveContainer>
        </Panel>
      </div>

      {/* Funding Mix Table */}
      <Panel title="Funding Mix">
        <div className="overflow-x-auto">
          <table className="w-full text-[11px]">
            <thead>
              <tr className="border-b border-[#1E3A5F] text-left text-slate-400 uppercase text-[9px] tracking-wider">
                <th className="px-3 py-2">Source</th>
                <th className="px-3 py-2">Category</th>
                <th className="px-3 py-2 text-right">Notional</th>
                <th className="px-3 py-2">Maturity</th>
                <th className="px-3 py-2 text-right">Cost (bps)</th>
                <th className="px-3 py-2 text-right">Stable Share</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {funding.sources.map((s: any, i: number) => (
                <tr key={i} className="hover:bg-white/[0.02]">
                  <td className="px-3 py-2 text-white font-medium">{s.source_name}</td>
                  <td className="px-3 py-2 text-slate-300">{s.source_category}</td>
                  <td className="px-3 py-2 text-right font-mono text-white font-semibold">{formatCurrency(Number(s.notional_usd), true)}</td>
                  <td className="px-3 py-2 text-slate-300">{s.maturity_bucket}</td>
                  <td className="px-3 py-2 text-right font-mono text-slate-200">{Number(s.cost_bps).toFixed(0)}</td>
                  <td className="px-3 py-2 text-right font-mono text-slate-200">{(Number(s.stable_share_pct) * 100).toFixed(0)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {/* Intraday Liquidity */}
      <Panel title="Intraday Peak Liquidity Gap (last 7 days, daily peak)">
        <ResponsiveContainer width="100%" height={180}>
          <BarChart data={intradayDaily}>
            <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
            <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} />
            <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `$${(v/1e6).toFixed(0)}M`} />
            <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => formatCurrency(Number(v), true)} />
            <Bar dataKey="peak" fill="#F59E0B" name="Daily peak gap" />
          </BarChart>
        </ResponsiveContainer>
        <div className="text-[10px] text-slate-500 mt-2 px-2">
          Peak intraday gap drives intraday liquidity buffer sizing. Typical peaks: 9-10am ACH window, 1-2pm Fedwire/CHIPS.
        </div>
      </Panel>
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

function Loading() {
  return <div className="text-center text-slate-500 text-xs py-8">Loading…</div>
}

function PipelinePanel({ snap }: { snap: PipelineSnap }) {
  const latest = snap.latest || {}
  const lcrLive = Number(latest.lcr_pct ?? 0)
  const nsfrLive = Number(latest.nsfr_pct ?? 0)
  const hqlaLive = Number(latest.total_hqla_usd ?? 0)
  const outLive = Number(latest.est_30d_outflows_usd ?? 0)
  const pipelineTs = latest._pipeline_ts ? new Date(latest._pipeline_ts).toLocaleString() : '—'

  const tiers: Record<string, any[]> = { bronze: [], silver: [], gold: [] }
  for (const l of snap.layers || []) (tiers[l.tier] ||= []).push(l)

  const workspaceUrl = `https://fevm-serverless-stable-suresh.cloud.databricks.com/pipelines/${snap.pipeline_id}`

  return (
    <div className="bg-[#0B1220] border border-databricks-red/40 rounded">
      <div className="px-4 py-2.5 border-b border-[#1E3A5F] flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Workflow className="w-3.5 h-3.5 text-databricks-red" />
          <h3 className="text-[11px] font-bold uppercase tracking-widest text-databricks-red">
            Live Lakeflow Pipeline · grc-liquidity-pipeline
          </h3>
        </div>
        <a href={workspaceUrl} target="_blank" rel="noreferrer"
           className="text-[10px] text-slate-400 hover:text-databricks-red font-mono">
          Open in workspace →
        </a>
      </div>
      <div className="p-3 grid grid-cols-[1fr_auto_1fr] gap-4 items-center">
        {/* Left: source drops */}
        <div>
          <p className="text-[9px] font-bold uppercase tracking-widest text-slate-500 mb-1.5">Source-system drops</p>
          <div className="space-y-1 text-[10px]">
            <SourceRow label="Treasury mainframe" file="treasury_holdings_*.csv" format="CSV" />
            <SourceRow label="ALM platform"        file="funding_sources_*.csv"   format="CSV" />
            <SourceRow label="Payments (Fedwire/CHIPS/ACH/SWIFT)" file="intraday_*.jsonl" format="JSON Lines" />
          </div>
          <p className="text-[9px] text-slate-500 mt-2 leading-relaxed">
            Auto Loader picks these up from <code className="font-mono">/Volumes/.../liquidity_raw/</code> with schema-evolution + rescued-data handling.
          </p>
        </div>

        {/* Middle: DAG */}
        <div className="flex items-center gap-2 mx-2">
          {(['bronze', 'silver', 'gold'] as const).map((t, i) => (
            <>
              <div key={t} className={`rounded p-2 border min-w-[88px] text-center ${
                t === 'bronze' ? 'bg-amber-900/20 border-amber-700/40' :
                t === 'silver' ? 'bg-slate-600/20 border-slate-500/40' :
                                 'bg-emerald-900/20 border-emerald-600/40'
              }`}>
                <p className={`text-[9px] font-bold uppercase tracking-widest ${
                  t === 'bronze' ? 'text-amber-300' : t === 'silver' ? 'text-slate-300' : 'text-emerald-300'
                }`}>{t}</p>
                <p className="text-[11px] font-mono font-semibold text-white mt-0.5">
                  {tiers[t]?.reduce((a, l) => a + Number(l.rows || 0), 0).toLocaleString() || 0}
                </p>
                <p className="text-[9px] text-slate-500">rows</p>
                <p className="text-[9px] text-slate-400 mt-1">{tiers[t]?.length || 0} tables</p>
              </div>
              {i < 2 && <span className="text-slate-600 text-[14px]">→</span>}
            </>
          ))}
        </div>

        {/* Right: gold metrics */}
        <div>
          <p className="text-[9px] font-bold uppercase tracking-widest text-slate-500 mb-1.5">Live gold output (LCR pipeline)</p>
          <div className="grid grid-cols-2 gap-2">
            <GoldStat label="LCR (live)"   value={`${lcrLive.toFixed(1)}%`}  color={lcrLive >= 100 ? 'text-emerald-400' : 'text-red-400'} />
            <GoldStat label="NSFR (live)"  value={`${nsfrLive.toFixed(1)}%`} color={nsfrLive >= 100 ? 'text-emerald-400' : 'text-red-400'} />
            <GoldStat label="HQLA"          value={formatCurrency(hqlaLive, true)} color="text-white" />
            <GoldStat label="Net Outflows" value={formatCurrency(outLive, true)}   color="text-amber-400" />
          </div>
          <p className="text-[9px] text-slate-500 mt-2 leading-relaxed">
            Computed live from source drops by the SDP pipeline · last run: <span className="text-emerald-400 font-mono">{pipelineTs}</span>
          </p>
        </div>
      </div>
      <div className="px-4 py-2 border-t border-[#1E3A5F] flex items-center gap-4 text-[9px] text-slate-500">
        <span className="flex items-center gap-1 text-emerald-400">
          <CheckCircle2 className="w-3 h-3" /> 5 @dlt.expect declarations passing
        </span>
        <span className="flex items-center gap-1">
          <Database className="w-3 h-3" /> Trigger: <code className="font-mono text-slate-300">TRIGGERED</code>
          <span className="text-slate-600">·</span>
          flip to <code className="font-mono text-slate-300">CONTINUOUS</code> for sub-minute refresh
        </span>
      </div>
    </div>
  )
}

function SourceRow({ label, file, format }: { label: string; file: string; format: string }) {
  return (
    <div className="flex items-center gap-2">
      <Database className="w-3 h-3 text-slate-500 flex-shrink-0" />
      <span className="text-slate-300">{label}</span>
      <code className="text-[9px] text-slate-500 font-mono">{file}</code>
      <span className="text-[9px] text-slate-600">·</span>
      <span className="text-[9px] text-slate-500">{format}</span>
    </div>
  )
}

function GoldStat({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <div className="bg-[#020817] border border-[#1E3A5F] rounded p-2">
      <p className="text-[9px] font-bold uppercase tracking-widest text-slate-500">{label}</p>
      <p className={`text-[14px] font-mono font-semibold mt-0.5 ${color}`}>{value}</p>
    </div>
  )
}
