import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { fetchApi, postApi } from '@/lib/api'
import { formatCurrency } from '@/lib/formatters'
import { ChevronRight, AlertTriangle, ShieldAlert, Activity, Droplets, Coins, FileWarning, Bug, Sparkles, Loader2, Bot } from 'lucide-react'

type SummaryResp = { capital: any; liquidity: any; irrbb: any; ccar: any; market: any; op: any; signals_by_category: any[] }
type SignalsResp = { signals: any[] }
type RecsResp    = { recommendations: any[] }
type AgentResp   = { recommendation?: any; tool_calls?: any[]; turns?: number; model?: string; error?: string; raw?: string }

const SEVERITY_BADGE: Record<string, string> = {
  critical: 'bg-red-500/15 text-red-300 border-red-500/40',
  warning:  'bg-amber-500/15 text-amber-300 border-amber-500/40',
  info:     'bg-blue-500/15 text-blue-300 border-blue-500/40',
}

const CAT_META: Record<string, { color: string; icon: any; path: string; label: string }> = {
  Market:    { color: '#3B82F6', icon: Activity,    path: '/',         label: 'Market' },
  Liquidity: { color: '#10B981', icon: Droplets,    path: '/liquidity',label: 'Liquidity' },
  IRRBB:     { color: '#F59E0B', icon: Activity,    path: '/irrbb',    label: 'IRRBB' },
  Capital:   { color: '#8B5CF6', icon: Coins,       path: '/capital',  label: 'Capital' },
  'Op Risk': { color: '#EC4899', icon: Bug,         path: '/op-risk',  label: 'Op Risk' },
  Compliance:{ color: '#EF4444', icon: FileWarning, path: '/regulatory', label: 'Compliance' },
}

export default function CRO() {
  const [summary, setSummary] = useState<SummaryResp>({} as SummaryResp)
  const [signals, setSignals] = useState<SignalsResp>({ signals: [] })
  const [recs, setRecs]       = useState<RecsResp>({ recommendations: [] })
  const [loading, setLoading] = useState(true)
  const [expandedSignal, setExpandedSignal] = useState<string | null>(null)
  const [agentLoading, setAgentLoading] = useState<string | null>(null)
  const [agentResults, setAgentResults] = useState<Record<string, AgentResp>>({})
  const navigate = useNavigate()

  async function runAgent(signal_id: string) {
    setAgentLoading(signal_id)
    setAgentResults((prev) => ({ ...prev, [signal_id]: undefined as any }))
    try {
      const res = await postApi<AgentResp>('/api/cro/generate-recommendation', { signal_id })
      setAgentResults((prev) => ({ ...prev, [signal_id]: res }))
    } catch (e) {
      setAgentResults((prev) => ({ ...prev, [signal_id]: { error: String(e) } }))
    } finally {
      setAgentLoading(null)
    }
  }

  useEffect(() => {
    Promise.all([
      fetchApi<SummaryResp>('/api/cro/summary'),
      fetchApi<SignalsResp>('/api/cro/signals'),
      fetchApi<RecsResp>('/api/cro/recommendations'),
    ])
      .then(([s, sig, r]) => { setSummary(s); setSignals(sig); setRecs(r) })
      .finally(() => setLoading(false))
  }, [])

  const recsBySignal: Record<string, any[]> = {}
  for (const r of recs.recommendations) {
    if (!recsBySignal[r.signal_id]) recsBySignal[r.signal_id] = []
    recsBySignal[r.signal_id].push(r)
  }

  const critSignals    = signals.signals.filter(s => s.severity === 'critical').length
  const warningSignals = signals.signals.filter(s => s.severity === 'warning').length
  const netImpact      = signals.signals.reduce((a, s) => a + Number(s.calculated_impact_usd || 0), 0)

  const cap = summary.capital || {}
  const liq = summary.liquidity || {}
  const eve = summary.irrbb || {}
  const ccar = summary.ccar || {}
  const mkt = summary.market || {}
  const op  = summary.op || {}

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <div className="flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-databricks-red" />
            <h1 className="text-2xl font-bold text-white">CRO Risk Cockpit</h1>
          </div>
          <p className="text-sm text-slate-400 mt-0.5">
            <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-widest text-blue-300 bg-blue-500/10 border border-blue-500/40 px-2 py-0.5 rounded mr-2">Cross-Risk · Executive</span>
            Multi-Risk Top-of-House · AI Signals · Recommended Actions
          </p>
        </div>
        {loading && (
          <span className="inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-widest text-databricks-red bg-databricks-red/10 border border-databricks-red/40 px-2.5 py-1 rounded">
            <Loader2 className="w-3 h-3 animate-spin" /> Loading risk data…
          </span>
        )}
      </div>

      {/* Hero band — single source of truth */}
      <div className="grid grid-cols-3 gap-3">
        <HeroCard
          loading={loading}
          title="Today's Risk Picture"
          icon={<AlertTriangle className="w-4 h-4" />}
          subtitle={`${signals.signals.length} active signals across ${summary.signals_by_category?.length || 0} risk categories`}
          metric={`${critSignals} critical · ${warningSignals} warning`}
          metricColor={critSignals > 0 ? 'text-red-400' : 'text-amber-400'}
          aside={`Net est. impact: ${formatCurrency(netImpact, true)}`}
        />
        <HeroCard
          loading={loading}
          title="AI Recommendations"
          icon={<Sparkles className="w-4 h-4" />}
          subtitle={`${recs.recommendations.length} pre-computed remediation actions`}
          metric={`${recs.recommendations.filter(r => r.confidence_score >= 0.85).length} high-confidence`}
          metricColor="text-emerald-400"
          aside="Click any signal to drill in"
        />
        <HeroCard
          loading={loading}
          title="Regulatory Posture"
          icon={<ShieldAlert className="w-4 h-4" />}
          subtitle="CET1 · LCR · IRRBB Outlier · FR 2052a"
          metric={eve.breach_15pct ? '1 Basel Outlier Triggered' : 'All Within Limits'}
          metricColor={eve.breach_15pct ? 'text-red-400' : 'text-emerald-400'}
          aside={ccar.trough_pct ? `CCAR trough ${Number(ccar.trough_pct).toFixed(2)}%` : ''}
        />
      </div>

      {/* Per-risk KPI grid */}
      <Panel title="Risk Category Pulse">
        <div className="grid grid-cols-6 gap-3">
          <RiskTile
            loading={loading}
            title="Market"
            chip={<Activity className="w-3 h-3" />}
            primary={`$${(Number(mkt.sum_var || 0) / 1e6).toFixed(1)}M`}
            primaryLabel="Sum-of-funds VaR 95"
            secondary={`Largest fund: $${(Number(mkt.max_fund_var || 0) / 1e6).toFixed(1)}M`}
            signalCount={summary.signals_by_category?.find(c => c.risk_category === 'Market')?.total || 0}
            color="#3B82F6"
            onClick={() => navigate('/')}
          />
          <RiskTile
            loading={loading}
            title="Liquidity"
            chip={<Droplets className="w-3 h-3" />}
            primary={`${Number(liq.lcr || 0).toFixed(1)}%`}
            primaryLabel="LCR"
            secondary={`NSFR ${Number(liq.nsfr || 0).toFixed(1)}% · HQLA $${(Number(liq.total_hqla || 0) / 1e9).toFixed(1)}B`}
            signalCount={summary.signals_by_category?.find(c => c.risk_category === 'Liquidity')?.total || 0}
            color="#10B981"
            onClick={() => navigate('/liquidity')}
          />
          <RiskTile
            loading={loading}
            title="IRRBB"
            chip={<Activity className="w-3 h-3" />}
            primary={eve.delta_eve_pct_cet1 ? `${Number(eve.delta_eve_pct_cet1).toFixed(1)}%` : '—'}
            primaryLabel="Worst ΔEVE % CET1"
            secondary={eve.scenario_name || ''}
            secondaryColor={eve.breach_15pct ? 'text-red-400' : 'text-slate-300'}
            signalCount={summary.signals_by_category?.find(c => c.risk_category === 'IRRBB')?.total || 0}
            color="#F59E0B"
            onClick={() => navigate('/irrbb')}
          />
          <RiskTile
            loading={loading}
            title="Capital"
            chip={<Coins className="w-3 h-3" />}
            primary={`${Number(cap.cet1_ratio || 0).toFixed(2)}%`}
            primaryLabel="CET1 Ratio"
            secondary={`Headroom ${Number(cap.cet1_buffer_headroom || 0).toFixed(1)}pp · CCAR trough ${Number(ccar.trough_pct || 0).toFixed(2)}%`}
            signalCount={summary.signals_by_category?.find(c => c.risk_category === 'Capital')?.total || 0}
            color="#8B5CF6"
            onClick={() => navigate('/capital')}
          />
          <RiskTile
            loading={loading}
            title="Op Risk"
            chip={<Bug className="w-3 h-3" />}
            primary={`$${(Number(op.total_sma || 0) / 1e6).toFixed(0)}M`}
            primaryLabel="SMA Capital"
            secondary={`TTM losses $${(Number(op.losses_ttm || 0) / 1e6).toFixed(1)}M · ${op.red_kris || 0} red KRIs`}
            signalCount={summary.signals_by_category?.find(c => c.risk_category === 'Op Risk')?.total || 0}
            color="#EC4899"
            onClick={() => navigate('/op-risk')}
          />
          <RiskTile
            loading={loading}
            title="Compliance"
            chip={<FileWarning className="w-3 h-3" />}
            primary="On-Time"
            primaryLabel="FR 2052a Track Record"
            secondary="9/10 last 10 days"
            signalCount={summary.signals_by_category?.find(c => c.risk_category === 'Compliance')?.total || 0}
            color="#EF4444"
            onClick={() => navigate('/regulatory')}
          />
        </div>
      </Panel>

      {/* Unified cross-risk signal feed with AI Recommendations */}
      <Panel title="Cross-Risk Signal Feed · AI Recommendations">
        <div className="space-y-2" data-tour="cro-signal-feed">
          {loading && [0, 1, 2].map(i => (
            <div key={`sk-${i}`} className="border border-[#1E3A5F] bg-[#0B1220] rounded p-3 animate-pulse">
              <div className="flex items-start gap-3">
                <span className="mt-1 inline-flex w-1.5 h-1.5 rounded-full bg-slate-700 flex-shrink-0" />
                <div className="flex-1 space-y-2">
                  <div className="flex gap-2">
                    <div className="h-3 w-14 rounded bg-slate-700/60" />
                    <div className="h-3 w-20 rounded bg-slate-700/60" />
                    <div className="h-3 w-24 rounded bg-slate-700/60" />
                  </div>
                  <div className="h-3.5 w-3/5 rounded bg-slate-700/70" />
                  <div className="h-2.5 w-2/5 rounded bg-slate-800" />
                </div>
                <div className="h-4 w-16 rounded bg-slate-700/60" />
              </div>
            </div>
          ))}
          {!loading && signals.signals.map((s: any) => {
            const cat = CAT_META[s.risk_category] || CAT_META.Market
            const sigRecs = recsBySignal[s.signal_id] || []
            const isExpanded = expandedSignal === s.signal_id

            return (
              <div key={s.signal_id} className="border border-[#1E3A5F] bg-[#0B1220] rounded overflow-hidden">
                <button
                  onClick={() => setExpandedSignal(isExpanded ? null : s.signal_id)}
                  className="w-full flex items-start gap-3 p-3 hover:bg-white/[0.02] transition-colors text-left"
                >
                  <span className="mt-0.5 inline-flex w-1.5 h-1.5 rounded-full flex-shrink-0" style={{ background: cat.color }} />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1 flex-wrap">
                      <span className={`text-[9px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded border ${SEVERITY_BADGE[s.severity] || ''}`}>{s.severity}</span>
                      <span className="text-[10px] font-semibold uppercase tracking-wider" style={{ color: cat.color }}>{cat.label}</span>
                      <span className="text-[10px] text-slate-500 font-mono">{s.signal_type}</span>
                      <span className="text-[10px] text-slate-500">·</span>
                      <span className="text-[10px] text-slate-500">{s.entity || s.fund_id}</span>
                    </div>
                    <p className="text-[12px] font-medium text-white leading-snug">{s.headline}</p>
                    <p className="text-[10px] text-slate-400 mt-0.5">{s.source_event}</p>
                  </div>
                  <div className="text-right ml-3 flex-shrink-0">
                    <p className={`text-[13px] font-mono font-semibold ${Number(s.calculated_impact_usd) < 0 ? 'text-red-400' : 'text-emerald-400'}`}>
                      {Number(s.calculated_impact_usd) !== 0 ? formatCurrency(Number(s.calculated_impact_usd), true) : '—'}
                    </p>
                    <p className="text-[9px] text-slate-500 mt-0.5">
                      {sigRecs.length > 0 ? `🤖 ${sigRecs.length} recs` : 'no recs yet'}
                    </p>
                  </div>
                  <ChevronRight className={`w-4 h-4 text-slate-500 transition-transform ${isExpanded ? 'rotate-90' : ''}`} />
                </button>

                {isExpanded && (
                  <div className="px-4 pb-3 pt-1 border-t border-[#1E3A5F]/50 bg-white/[0.02] space-y-2">
                    <div className="flex items-center justify-between mt-2">
                      <p className="text-[9px] font-bold uppercase tracking-widest text-databricks-red">🤖 AI Recommendations</p>
                      <button
                        data-tour="cro-agent-button"
                        onClick={(e) => { e.stopPropagation(); runAgent(s.signal_id) }}
                        disabled={agentLoading === s.signal_id}
                        className="text-[10px] font-semibold px-2.5 py-1 bg-purple-500/20 text-purple-300 border border-purple-500/50 rounded hover:bg-purple-500/30 transition-colors disabled:opacity-50 inline-flex items-center gap-1.5"
                      >
                        {agentLoading === s.signal_id
                          ? <><Loader2 className="w-3 h-3 animate-spin" /> Agent thinking…</>
                          : <><Bot className="w-3 h-3" /> Generate fresh with Agent</>}
                      </button>
                    </div>

                    {/* Live agent result */}
                    {agentResults[s.signal_id] && (
                      <AgentResultCard
                        result={agentResults[s.signal_id]}
                        signalId={s.signal_id}
                        navigate={navigate}
                      />
                    )}

                    {/* Pre-computed recommendations (static table) */}
                    {sigRecs.length > 0 && (
                      <p className="text-[9px] text-slate-500 italic mt-3">— Pre-computed (nightly batch) —</p>
                    )}
                    {sigRecs.map((rec: any) => (
                      <div key={rec.recommendation_id} className="border border-[#1E3A5F] bg-[#0B1220] rounded p-3 hover:border-databricks-red/40 transition-colors">
                        <div className="flex items-start justify-between gap-3 mb-1.5">
                          <div className="flex-1">
                            <div className="flex items-center gap-2 mb-1">
                              <span className="text-[9px] font-bold uppercase tracking-wider text-databricks-red bg-databricks-red/10 border border-databricks-red/30 rounded px-1.5 py-0.5">{rec.recommendation_type}</span>
                              <span className="text-[9px] text-slate-500">Confidence {(Number(rec.confidence_score) * 100).toFixed(0)}%</span>
                              <span className="text-[9px] text-slate-500">· {rec.execution_complexity}</span>
                            </div>
                            <p className="text-[12px] font-semibold text-white">{rec.title}</p>
                            <p className="text-[10px] text-slate-400 mt-1 leading-relaxed">{rec.rationale}</p>
                          </div>
                          <div className="text-right">
                            <p className="text-[9px] text-slate-500 uppercase tracking-widest">Impact Recovery</p>
                            <p className="text-[13px] font-mono font-semibold text-emerald-400">
                              {Number(rec.est_impact_recovery_usd) > 0 ? formatCurrency(Number(rec.est_impact_recovery_usd), true) : '—'}
                            </p>
                            {Number(rec.est_impact_recovery_pct) > 0 && (
                              <p className="text-[9px] text-slate-500">{Number(rec.est_impact_recovery_pct).toFixed(0)}% of signal</p>
                            )}
                          </div>
                        </div>
                        {rec.trades && rec.trades !== 'null' && (
                          <div className="mt-2 flex items-center justify-between text-[10px]">
                            <code className="font-mono text-slate-400 text-[10px]">{rec.trades}</code>
                            <button
                              onClick={(e) => {
                                e.stopPropagation()
                                try {
                                  const tradeList = JSON.parse(rec.trades)
                                  sessionStorage.setItem('whatif_preset', JSON.stringify(tradeList))
                                  navigate('/whatif')
                                } catch { /* ignore */ }
                              }}
                              className="text-[10px] font-semibold px-2.5 py-1 bg-databricks-red text-white rounded hover:bg-databricks-red/90 transition-colors flex-shrink-0"
                            >
                              Send to What-If →
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </Panel>
    </div>
  )
}

function HeroCard({ title, icon, subtitle, metric, metricColor, aside, loading }: { title: string; icon: React.ReactNode; subtitle: string; metric: string; metricColor: string; aside?: string; loading?: boolean }) {
  return (
    <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
      <div className="flex items-center gap-2 mb-2">
        <span className="text-slate-400">{icon}</span>
        <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400">{title}</p>
      </div>
      {loading ? (
        <div className="space-y-2 animate-pulse">
          <div className="h-6 w-3/5 rounded bg-slate-700/70" />
          <div className="h-2.5 w-4/5 rounded bg-slate-800" />
          <div className="h-2.5 w-2/5 rounded bg-slate-800" />
        </div>
      ) : (
        <>
          <p className={`text-xl font-bold ${metricColor}`}>{metric}</p>
          <p className="text-[10px] text-slate-500 mt-1">{subtitle}</p>
          {aside && <p className="text-[10px] text-slate-300 mt-1">{aside}</p>}
        </>
      )}
    </div>
  )
}

function RiskTile({ title, chip, primary, primaryLabel, secondary, secondaryColor, signalCount, color, onClick, loading }: { title: string; chip: React.ReactNode; primary: string; primaryLabel: string; secondary: string; secondaryColor?: string; signalCount: number; color: string; onClick: () => void; loading?: boolean }) {
  return (
    <button
      onClick={onClick}
      disabled={loading}
      className="bg-[#0B1220] border border-[#1E3A5F] rounded p-3 hover:border-databricks-red/50 transition-colors text-left disabled:cursor-wait disabled:hover:border-[#1E3A5F]"
    >
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-1.5">
          <span style={{ color }}>{chip}</span>
          <p className="text-[10px] font-bold uppercase tracking-widest" style={{ color }}>{title}</p>
        </div>
        {!loading && signalCount > 0 && (
          <span className="text-[9px] font-bold text-white bg-databricks-red rounded-full px-1.5 py-0.5 leading-none">{signalCount}</span>
        )}
      </div>
      {loading ? (
        <div className="space-y-1.5 animate-pulse">
          <div className="h-5 w-2/5 rounded bg-slate-700/70" />
          <div className="h-2 w-3/5 rounded bg-slate-800" />
          <div className="h-2 w-4/5 rounded bg-slate-800 mt-2" />
        </div>
      ) : (
        <>
          <p className="text-[16px] font-bold text-white">{primary}</p>
          <p className="text-[9px] text-slate-500 mt-0.5">{primaryLabel}</p>
          <p className={`text-[10px] mt-1.5 ${secondaryColor || 'text-slate-300'}`}>{secondary}</p>
        </>
      )}
    </button>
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

function AgentResultCard({ result, signalId, navigate }: { result: AgentResp; signalId: string; navigate: (path: string) => void }) {
  if (!result) {
    return (
      <div className="border border-purple-500/40 bg-purple-500/5 rounded p-3 flex items-center gap-2">
        <Loader2 className="w-4 h-4 animate-spin text-purple-300" />
        <span className="text-[11px] text-purple-200">Agent calling tools…</span>
      </div>
    )
  }
  if (result.error) {
    return <div className="border border-red-500/40 bg-red-500/10 rounded p-3 text-[11px] text-red-300">Agent error: {result.error}</div>
  }
  const rec = result.recommendation || {}
  const tcs = result.tool_calls || []
  void signalId
  return (
    <div data-tour="cro-agent-trace" className="border-2 border-purple-500/50 bg-purple-500/5 rounded p-3 space-y-2">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Bot className="w-3.5 h-3.5 text-purple-300" />
          <span className="text-[9px] font-bold uppercase tracking-widest text-purple-300">
            🔴 LIVE · Mosaic AI Agent · {result.model} · {result.turns} turn{result.turns !== 1 ? 's' : ''} · {tcs.length} tool call{tcs.length !== 1 ? 's' : ''}
          </span>
        </div>
      </div>
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1">
          <div className="flex items-center gap-2 mb-1">
            <span className="text-[9px] font-bold uppercase tracking-wider text-purple-300 bg-purple-500/15 border border-purple-500/40 rounded px-1.5 py-0.5">{rec.recommendation_type}</span>
            <span className="text-[9px] text-slate-400">Confidence {((Number(rec.confidence_score) || 0) * 100).toFixed(0)}%</span>
            <span className="text-[9px] text-slate-500">· {rec.execution_complexity}</span>
          </div>
          <p className="text-[12px] font-semibold text-white">{rec.title}</p>
          <p className="text-[10px] text-slate-300 mt-1 leading-relaxed">{rec.rationale}</p>
        </div>
        <div className="text-right">
          <p className="text-[9px] text-slate-500 uppercase tracking-widest">Impact Recovery</p>
          <p className="text-[13px] font-mono font-semibold text-emerald-400">
            {Number(rec.est_impact_recovery_usd) > 0 ? formatCurrency(Number(rec.est_impact_recovery_usd), true) : '—'}
          </p>
          {Number(rec.est_impact_recovery_pct) > 0 && (
            <p className="text-[9px] text-slate-500">{Number(rec.est_impact_recovery_pct).toFixed(0)}% of signal</p>
          )}
        </div>
      </div>
      {rec.trades && Array.isArray(rec.trades) && rec.trades.length > 0 && (
        <div className="flex items-center justify-between text-[10px]">
          <code className="font-mono text-slate-400 text-[10px]">{JSON.stringify(rec.trades)}</code>
          <button
            onClick={(e) => {
              e.stopPropagation()
              sessionStorage.setItem('whatif_preset', JSON.stringify(rec.trades))
              navigate('/whatif')
            }}
            data-tour="cro-send-to-whatif"
            className="text-[10px] font-semibold px-2.5 py-1 bg-databricks-red text-white rounded hover:bg-databricks-red/90 transition-colors flex-shrink-0"
          >
            Send to What-If →
          </button>
        </div>
      )}
      <div className="pt-2 border-t border-purple-500/30">
        <p className="text-[9px] font-bold uppercase tracking-widest text-purple-300 mb-1">
          Agent trace · {tcs.length} tool call{tcs.length !== 1 ? 's' : ''}
        </p>
        <div className="space-y-0.5">
          {tcs.map((tc, i) => (
            <div key={i} className="text-[9px] font-mono text-slate-400 flex items-center gap-2">
              <span className="text-purple-400">▸</span>
              <span className="text-purple-300">{tc.name}</span>
              <span className="text-slate-500">({Object.keys(tc.args || {}).map(k => `${k}=${JSON.stringify(tc.args[k]).slice(0, 40)}`).join(', ')})</span>
              <span className="ml-auto text-emerald-400">{tc.elapsed_ms}ms</span>
            </div>
          ))}
        </div>
        <p className="text-[9px] text-slate-500 mt-2 leading-relaxed">
          Every tool call captured by <code className="font-mono text-purple-300">mlflow.trace</code> →
          SR 11-7 audit trail in MLflow Experiments.
          <span className="text-slate-600"> Data sources: </span>
          {Array.isArray(rec.data_sources_used) && rec.data_sources_used.map((s: string, i: number) => (
            <code key={i} className="font-mono text-slate-400 text-[9px] mr-1">{s}</code>
          ))}
        </p>
      </div>
    </div>
  )
}
