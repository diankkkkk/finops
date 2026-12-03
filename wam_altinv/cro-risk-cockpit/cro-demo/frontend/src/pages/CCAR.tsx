import { useEffect, useState } from 'react'
import { fetchApi, postApi } from '@/lib/api'
import { formatCurrency } from '@/lib/formatters'
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, ReferenceLine, Legend, BarChart, Bar, Cell } from 'recharts'
import { RefreshCw, ExternalLink, Loader2 } from 'lucide-react'
import { LoadingPill, SkelCardGrid } from '@/components/Skeleton'

type RerunResp = {
  run_id?: string
  run_url?: string
  mlflow_logged?: boolean
  started_at?: string
  elapsed_ms?: number
  rows_projected?: number
  summary?: Record<string, { trough_cet1_ratio: number; trough_quarter: string; breach_any: boolean; total_credit_losses: number; total_market_losses: number; total_op_losses: number; total_ppnr: number }>
  model_registered_as?: string
  error?: string
}

type ScenarioRow = { scenario_id: string; scenario_name: string; q_index: number; q_label: string; real_gdp_growth_pct: number; unemployment_pct: number; equity_index_pct_change: number; treasury_10y_pct: number; bbb_corp_spread_bp: number; vix_level: number; house_price_pct_change: number; commercial_re_pct_change: number; description?: string }

type ScenariosResp = { scenarios: ScenarioRow[] }
type ProjResp = { bank_level: any[]; by_business_line: any[] }
type CAResp = { actions: any[] }
type HistResp = { submissions: any[] }

const SCEN_COLOR: Record<string, string> = {
  BASELINE: '#10B981',
  ADVERSE: '#F59E0B',
  SEVERELY_ADVERSE: '#EF4444',
}

const SCEN_ORDER = ['BASELINE', 'ADVERSE', 'SEVERELY_ADVERSE']

export default function CCAR() {
  const [scenarios, setScenarios] = useState<ScenariosResp>({ scenarios: [] })
  const [proj,      setProj]      = useState<ProjResp>({ bank_level: [], by_business_line: [] })
  const [actions,   setActions]   = useState<CAResp>({ actions: [] })
  const [hist,      setHist]      = useState<HistResp>({ submissions: [] })
  const [selectedScen, setSelectedScen] = useState<string>('SEVERELY_ADVERSE')

  const [rerun, setRerun] = useState<RerunResp | null>(null)
  const [rerunBusy, setRerunBusy] = useState(false)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      fetchApi<ScenariosResp>('/api/ccar/scenarios'),
      fetchApi<ProjResp>('/api/ccar/projections'),
      fetchApi<CAResp>('/api/ccar/capital-actions'),
      fetchApi<HistResp>('/api/ccar/history'),
    ])
      .then(([s, p, a, h]) => { setScenarios(s); setProj(p); setActions(a); setHist(h) })
      .finally(() => setLoading(false))
  }, [])

  async function runRerun() {
    setRerunBusy(true)
    setRerun(null)
    try {
      const res = await postApi<RerunResp>('/api/ccar/rerun', {
        initial_cet1_usd: 9_800_000_000,
        total_rwa_usd:    54_800_000_000,
        cycle_year:       2026,
        log_to_mlflow:    true,
      })
      setRerun(res)
    } catch (e) {
      setRerun({ error: String(e) })
    } finally {
      setRerunBusy(false)
    }
  }

  const scenMeta = scenarios.scenarios.find(s => s.scenario_id === selectedScen && s.q_index === 1)

  // Build CET1 trajectory (9 quarters) per scenario for the comparison chart
  const cet1Chart = Array.from({ length: 9 }, (_, i) => {
    const q = i + 1
    const row: any = { q: `Q${q}` }
    for (const sid of SCEN_ORDER) {
      const found = proj.bank_level.find(p => p.scenario_id === sid && Number(p.q_index) === q)
      if (found) row[sid] = Number(found.cet1_ratio)
    }
    return row
  })

  // Trough analysis
  const troughs: Record<string, { trough: number; q: string; breach: boolean }> = {}
  for (const sid of SCEN_ORDER) {
    const sceProj = proj.bank_level.filter(p => p.scenario_id === sid)
    if (!sceProj.length) continue
    const min = sceProj.reduce((a, b) => Number(a.cet1_ratio) < Number(b.cet1_ratio) ? a : b, sceProj[0])
    troughs[sid] = {
      trough: Number(min.cet1_ratio),
      q: min.q_label,
      breach: sceProj.some(p => !!p.breach_min),
    }
  }

  // Selected scenario detail: PPNR vs losses
  const selectedProj = proj.bank_level.filter(p => p.scenario_id === selectedScen)
  const ppnrLossChart = selectedProj.map(p => ({
    q: p.q_label,
    ppnr: Number(p.ppnr_usd) / 1e9,
    creditLoss: -Number(p.credit_losses_usd) / 1e9,
    marketLoss: -Number(p.market_losses_usd) / 1e9,
    opLoss:     -Number(p.op_losses_usd) / 1e9,
    ptni:        Number(p.pre_tax_net_income_usd) / 1e9,
  }))

  // Macro path chart for selected scenario
  const macroPath = scenarios.scenarios
    .filter(s => s.scenario_id === selectedScen)
    .sort((a, b) => a.q_index - b.q_index)
    .map(s => ({
      q: s.q_label,
      gdp: Number(s.real_gdp_growth_pct),
      unemp: Number(s.unemployment_pct),
      equity: Number(s.equity_index_pct_change),
      ust10: Number(s.treasury_10y_pct),
    }))

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">CCAR Capital Plan</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-widest text-purple-300 bg-purple-500/10 border border-purple-500/40 px-2 py-0.5 rounded mr-2">Bank · Capital</span>
            Fed CCAR / OSFI ICAAP · 9-Quarter Forward Projections · 2026 Cycle
          </p>
        </div>
        <button
          data-tour="ccar-rerun-button"
          onClick={runRerun}
          disabled={rerunBusy}
          className="inline-flex items-center gap-2 text-[11px] font-semibold px-3 py-2 bg-databricks-red text-white rounded hover:bg-databricks-red/90 transition-colors disabled:opacity-50"
          title="Run the MLflow-tracked CCAR projection model — registers a fresh experiment run for SR 11-7 audit"
        >
          {rerunBusy
            ? <><Loader2 className="w-3.5 h-3.5 animate-spin" /> Running MLflow-tracked CCAR…</>
            : <><RefreshCw className="w-3.5 h-3.5" /> Re-run CCAR (MLflow-tracked)</>}
        </button>
      </div>

      {rerun && <RerunResultPanel rerun={rerun} />}

      {loading && <div className="flex justify-end -mt-2"><LoadingPill /></div>}

      {/* Trough summary cards */}
      {loading ? <SkelCardGrid cols={3} count={3} /> : (
        <div className="grid grid-cols-3 gap-3">
          {SCEN_ORDER.map(sid => {
            const t = troughs[sid]
            if (!t) return null
            return (
              <div key={sid} className={`bg-[#0B1220] border rounded p-4 ${t.breach ? 'border-red-500/60' : 'border-[#1E3A5F]'}`}>
                <div className="flex items-center justify-between mb-2">
                  <p className="text-[10px] font-bold uppercase tracking-widest" style={{ color: SCEN_COLOR[sid] }}>
                    {sid.replace('_', ' ')}
                  </p>
                  <span className={`text-[9px] font-bold uppercase tracking-widest px-1.5 py-0.5 rounded border ${
                    t.breach ? 'bg-red-500/10 text-red-300 border-red-500/40'
                             : t.trough < 7 ? 'bg-amber-500/10 text-amber-300 border-amber-500/40'
                                            : 'bg-emerald-500/10 text-emerald-300 border-emerald-500/40'
                  }`}>
                    {t.breach ? 'BREACH' : t.trough < 7 ? 'BUFFER HIT' : 'PASS'}
                  </span>
                </div>
                <p className="text-2xl font-bold text-white">{t.trough.toFixed(2)}%</p>
                <p className="text-[10px] text-slate-500 mt-1">Trough CET1 at {t.q} · min 4.5% / buffer 7.0%</p>
              </div>
            )
          })}
        </div>
      )}

      {/* CET1 trajectory comparison */}
      <Panel title="CET1 Ratio Trajectory — All 3 Scenarios (9-Quarter Forward)">
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={cet1Chart}>
            <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
            <XAxis dataKey="q" tick={{ fill: '#94a3b8', fontSize: 10 }} />
            <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `${v.toFixed(0)}%`} />
            <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => `${Number(v).toFixed(2)}%`} />
            <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
            <ReferenceLine y={4.5} stroke="#EF4444" strokeDasharray="3 3" label={{ value: '4.5% min', fill: '#EF4444', fontSize: 9 }} />
            <ReferenceLine y={7}   stroke="#F59E0B" strokeDasharray="3 3" label={{ value: '7.0% min+CCB', fill: '#F59E0B', fontSize: 9 }} />
            {SCEN_ORDER.map(sid => (
              <Line key={sid} type="monotone" dataKey={sid} stroke={SCEN_COLOR[sid]} dot={true} strokeWidth={2} name={sid.replace('_', ' ')} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </Panel>

      {/* Scenario picker + drill-down */}
      <div className="flex items-center gap-2">
        <span className="text-[11px] uppercase tracking-widest text-slate-400">Scenario Drill-Down:</span>
        {SCEN_ORDER.map(sid => (
          <button key={sid}
            onClick={() => setSelectedScen(sid)}
            className={`px-3 py-1.5 text-[11px] font-semibold rounded border transition-colors ${
              selectedScen === sid ? `bg-white text-slate-900 border-white` : 'bg-[#0B1220] text-slate-300 border-[#1E3A5F] hover:bg-white/[0.05]'
            }`}>
            {sid.replace('_', ' ')}
          </button>
        ))}
      </div>

      {scenMeta && (
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-3">
          <p className="text-[11px] text-slate-300">{scenMeta.description}</p>
        </div>
      )}

      <div className="grid grid-cols-2 gap-4">
        {/* PPNR vs losses */}
        <Panel title={`PPNR vs Losses — ${selectedScen.replace('_', ' ')} (9 Quarters)`}>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={ppnrLossChart}>
              <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
              <XAxis dataKey="q" tick={{ fill: '#94a3b8', fontSize: 10 }} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `$${v.toFixed(1)}B`} />
              <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => `$${Number(v).toFixed(2)}B`} />
              <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
              <ReferenceLine y={0} stroke="#64748B" />
              <Bar dataKey="ppnr"       stackId="s" fill="#10B981" name="PPNR" />
              <Bar dataKey="creditLoss" stackId="s" fill="#EF4444" name="Credit Loss" />
              <Bar dataKey="marketLoss" stackId="s" fill="#F59E0B" name="Market Loss" />
              <Bar dataKey="opLoss"     stackId="s" fill="#8B5CF6" name="Op Loss" />
            </BarChart>
          </ResponsiveContainer>
        </Panel>

        {/* Macro path */}
        <Panel title={`Macro Path — ${selectedScen.replace('_', ' ')}`}>
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={macroPath}>
              <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
              <XAxis dataKey="q" tick={{ fill: '#94a3b8', fontSize: 10 }} />
              <YAxis yAxisId="L" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `${v.toFixed(0)}%`} />
              <YAxis yAxisId="R" orientation="right" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `${v.toFixed(0)}%`} />
              <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => `${Number(v).toFixed(2)}%`} />
              <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
              <Line yAxisId="L" type="monotone" dataKey="gdp"    stroke="#10B981" dot={false} name="GDP Growth %" />
              <Line yAxisId="L" type="monotone" dataKey="unemp"  stroke="#3B82F6" dot={false} name="Unemployment %" />
              <Line yAxisId="L" type="monotone" dataKey="equity" stroke="#EF4444" dot={false} name="Equity %" />
              <Line yAxisId="R" type="monotone" dataKey="ust10"  stroke="#F59E0B" dot={false} name="UST 10Y %" />
            </LineChart>
          </ResponsiveContainer>
        </Panel>
      </div>

      {/* Submission history */}
      <Panel title="CCAR Submission History (Past 5 Cycles)">
        <div className="overflow-x-auto">
          <table className="w-full text-[11px]">
            <thead>
              <tr className="border-b border-[#1E3A5F] text-left text-slate-400 uppercase text-[9px] tracking-wider">
                <th className="px-3 py-2">Cycle</th>
                <th className="px-3 py-2">Submission</th>
                <th className="px-3 py-2">Result</th>
                <th className="px-3 py-2 text-right">CET1 Trough</th>
                <th className="px-3 py-2">Trough Qtr</th>
                <th className="px-3 py-2">Findings</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {hist.submissions.map((s: any) => (
                <tr key={s.cycle_year} className="hover:bg-white/[0.02]">
                  <td className="px-3 py-2 text-white font-semibold">{s.cycle_year}</td>
                  <td className="px-3 py-2 text-slate-300">{String(s.submission_date).slice(0,10)}</td>
                  <td className="px-3 py-2">
                    <span className={`text-[10px] font-bold uppercase px-1.5 py-0.5 rounded border ${
                      s.result === 'Pass' ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/40' :
                      s.result === 'Conditional Pass' ? 'bg-amber-500/10 text-amber-300 border-amber-500/40' :
                      'bg-red-500/10 text-red-300 border-red-500/40'
                    }`}>{s.result}</span>
                  </td>
                  <td className="px-3 py-2 text-right font-mono text-white font-semibold">{Number(s.cet1_trough_pct).toFixed(2)}%</td>
                  <td className="px-3 py-2 text-slate-300">{s.trough_quarter}</td>
                  <td className="px-3 py-2 text-slate-300 max-w-[400px] truncate" title={s.conditional_findings}>{s.conditional_findings}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {/* Capital actions */}
      <Panel title={`Proposed Capital Actions — ${selectedScen.replace('_', ' ')}`}>
        <div className="overflow-x-auto">
          <table className="w-full text-[11px]">
            <thead>
              <tr className="border-b border-[#1E3A5F] text-left text-slate-400 uppercase text-[9px] tracking-wider">
                <th className="px-3 py-2">Quarter</th>
                <th className="px-3 py-2 text-right">Dividends</th>
                <th className="px-3 py-2 text-right">Buybacks</th>
                <th className="px-3 py-2 text-right">Preferred</th>
                <th className="px-3 py-2 text-right">Issuances</th>
                <th className="px-3 py-2 text-right">Net Distribution</th>
                <th className="px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {actions.actions.filter((a: any) => a.scenario_id === selectedScen).map((a: any) => (
                <tr key={a.q_index} className="hover:bg-white/[0.02]">
                  <td className="px-3 py-2 text-white font-semibold">{a.q_label}</td>
                  <td className="px-3 py-2 text-right font-mono text-slate-200">{formatCurrency(Number(a.common_dividends_usd), true)}</td>
                  <td className="px-3 py-2 text-right font-mono text-slate-200">{formatCurrency(Number(a.share_buybacks_usd), true)}</td>
                  <td className="px-3 py-2 text-right font-mono text-slate-300">{formatCurrency(Number(a.preferred_dividends_usd), true)}</td>
                  <td className="px-3 py-2 text-right font-mono text-emerald-400">{Number(a.issuances_usd) > 0 ? `+${formatCurrency(Number(a.issuances_usd), true)}` : '—'}</td>
                  <td className="px-3 py-2 text-right font-mono text-white font-semibold">{formatCurrency(Number(a.net_capital_distribution_usd), true)}</td>
                  <td className="px-3 py-2 text-[10px] text-slate-300">{a.proposed_or_approved}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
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

function RerunResultPanel({ rerun }: { rerun: RerunResp }) {
  if (rerun.error) {
    return (
      <div className="bg-red-500/5 border border-red-500/40 rounded p-4">
        <p className="text-[10px] font-bold uppercase tracking-widest text-red-300 mb-1">CCAR Re-run Failed</p>
        <p className="text-[11px] font-mono text-red-200">{rerun.error}</p>
      </div>
    )
  }

  const summary = rerun.summary || {}
  const troughs = Object.entries(summary)
  const worst = troughs.length
    ? troughs.reduce((a, b) => (a[1].trough_cet1_ratio < b[1].trough_cet1_ratio ? a : b))[1]
    : null

  return (
    <div data-tour="ccar-rerun-result" className="bg-gradient-to-br from-databricks-red/5 to-purple-500/5 border border-databricks-red/40 rounded">
      <div className="px-4 py-2.5 border-b border-databricks-red/30 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-widest text-databricks-red bg-databricks-red/10 border border-databricks-red/40 px-2 py-0.5 rounded">MLflow</span>
          <h3 className="text-[11px] font-bold uppercase tracking-widest text-white">SR 11-7 Governed Re-run · Just Logged</h3>
        </div>
        {rerun.run_url && (
          <a href={rerun.run_url} target="_blank" rel="noopener noreferrer"
             data-tour="ccar-mlflow-link"
             className="inline-flex items-center gap-1 text-[11px] font-semibold text-databricks-red hover:text-databricks-red/80">
            View MLflow run <ExternalLink className="w-3 h-3" />
          </a>
        )}
      </div>
      <div className="p-4 space-y-4">
        <div className="grid grid-cols-4 gap-3">
          <Metric label="Run ID" value={rerun.run_id ? rerun.run_id.slice(0, 12) + '…' : '—'} mono />
          <Metric label="Rows Projected" value={String(rerun.rows_projected ?? '—')} sub="3 scen × 9 qtr × 6 BL" />
          <Metric label="Elapsed" value={rerun.elapsed_ms != null ? `${rerun.elapsed_ms} ms` : '—'} />
          <Metric label="MLflow Logged" value={rerun.mlflow_logged ? 'YES' : 'NO'}
                  valueClass={rerun.mlflow_logged ? 'text-emerald-300' : 'text-amber-300'} />
        </div>

        <div className="grid grid-cols-3 gap-3">
          {SCEN_ORDER.map(sid => {
            const s = summary[sid]
            if (!s) return null
            return (
              <div key={sid} className="bg-[#0B1220]/80 border border-[#1E3A5F] rounded p-3">
                <div className="flex items-center justify-between mb-1.5">
                  <p className="text-[10px] font-bold uppercase tracking-widest" style={{ color: SCEN_COLOR[sid] }}>
                    {sid.replace('_', ' ')}
                  </p>
                  {s.breach_any && (
                    <span className="text-[9px] font-bold uppercase tracking-widest px-1.5 py-0.5 rounded border bg-red-500/10 text-red-300 border-red-500/40">BREACH</span>
                  )}
                </div>
                <p className="text-xl font-bold text-white font-mono">{s.trough_cet1_ratio.toFixed(2)}%</p>
                <p className="text-[10px] text-slate-500 mt-0.5">Trough at {s.trough_quarter} · Credit loss ${(s.total_credit_losses/1e9).toFixed(1)}B</p>
              </div>
            )
          })}
        </div>

        {worst && (
          <div className="text-[11px] text-slate-300 bg-[#0B1220]/50 border border-[#1E3A5F] rounded p-2.5">
            <span className="text-slate-500">Worst-case trough across all scenarios: </span>
            <span className="font-bold text-white font-mono">{worst.trough_cet1_ratio.toFixed(2)}%</span>
            <span className="text-slate-500"> at {worst.trough_quarter}</span>
          </div>
        )}

        {rerun.model_registered_as && (
          <p className="text-[10px] font-mono text-slate-500 break-all">
            <span className="text-slate-400">UC Model: </span>{rerun.model_registered_as}
          </p>
        )}
      </div>
    </div>
  )
}

function Metric({ label, value, sub, mono, valueClass }: { label: string; value: string; sub?: string; mono?: boolean; valueClass?: string }) {
  return (
    <div className="bg-[#0B1220]/60 border border-[#1E3A5F] rounded p-2.5">
      <p className="text-[9px] font-bold uppercase tracking-widest text-slate-500 mb-0.5">{label}</p>
      <p className={`text-sm font-semibold ${valueClass || 'text-white'} ${mono ? 'font-mono' : ''}`}>{value}</p>
      {sub && <p className="text-[9px] text-slate-500 mt-0.5">{sub}</p>}
    </div>
  )
}
