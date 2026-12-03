import { useEffect, useState } from 'react'
import { X, Database, Shield, GitBranch, Activity, RefreshCw } from 'lucide-react'
import { fetchApi } from '@/lib/api'

export interface LineageNode {
  label: string
  sub: string
  kind: 'partner' | 'bronze' | 'silver' | 'gold' | 'app' | 'output' | 'mlflow' | 'serving'
}

interface Props {
  open: boolean
  onClose: () => void
  title?: string
  subtitle?: string
  intro?: string
  flow?: LineageNode[]
  /** When set, the modal fetches real UC lineage from this endpoint
   *  instead of rendering the static `flow` prop. */
  endpoint?: string
}

interface RealLineageNode {
  full_name: string
  name?: string
  schema?: string
  catalog?: string
  table_type?: string
  kind?: LineageNode['kind']
  lineage_at?: string | null
  version?: number
}
interface RealLineageResp {
  chain?: RealLineageNode[]
  source?: string
  error?: string
  n_nodes?: number
}

/** Map a real UC lineage node into the modal's display format. */
function mapRealNode(n: RealLineageNode): LineageNode {
  const kind = (n.kind ?? 'silver') as LineageNode['kind']
  const tt   = n.table_type ?? ''
  const ttBadge = tt === 'MATERIALIZED_VIEW' ? 'Materialized View · '
                : tt === 'VIEW'              ? 'View · '
                : tt === 'STREAMING_TABLE'   ? 'Streaming Table · '
                : tt === 'MLFLOW_MODEL'      ? 'UC Registered Model · '
                : tt === 'SERVING_ENDPOINT'  ? 'Model Serving Endpoint · '
                : tt === 'OUTPUT'            ? ''
                : tt === 'TABLE'             ? 'Delta · '
                : ''
  return {
    label: n.full_name?.split('.').slice(-1)[0] || n.full_name || 'unknown',
    sub: ttBadge + (n.full_name || ''),
    kind,
  }
}

const DEFAULT_FLOW: LineageNode[] = [
  { label: 'FactSet · MSCI · LSEG · Moody\'s', sub: 'Partner feeds (REST + SFTP)',                kind: 'partner' },
  { label: 'Lakeflow Connect',                  sub: 'Managed connectors · streaming ingest',    kind: 'app'     },
  { label: 'positions_bronze',                  sub: 'Delta · raw partner rows',                  kind: 'bronze'  },
  { label: 'positions',                         sub: 'Delta · enriched + DV01/CS01/issuer_type', kind: 'silver'  },
  { label: 'fund_metrics · var_history',        sub: 'Delta · gold aggregations',                 kind: 'gold'    },
  { label: 'Risk Cockpit App + Risk Genie',     sub: 'FastAPI · DBSQL · Llama 3.3',              kind: 'app'     },
  { label: 'CRO · Trader · Quant · Compliance', sub: 'Dashboard · NL chat · audit log',           kind: 'output'  },
]

const KIND_STYLE: Record<LineageNode['kind'], { bg: string; border: string; text: string; icon: any }> = {
  partner: { bg: 'bg-blue-500/10',    border: 'border-blue-500/40',    text: 'text-blue-300',    icon: Database },
  bronze:  { bg: 'bg-orange-500/10',  border: 'border-orange-500/40',  text: 'text-orange-300',  icon: Database },
  silver:  { bg: 'bg-slate-500/10',   border: 'border-slate-400/40',   text: 'text-slate-200',   icon: Database },
  gold:    { bg: 'bg-amber-500/10',   border: 'border-amber-500/40',   text: 'text-amber-300',   icon: Database },
  mlflow:  { bg: 'bg-rose-500/10',    border: 'border-rose-500/40',    text: 'text-rose-300',    icon: GitBranch },
  serving: { bg: 'bg-violet-500/10',  border: 'border-violet-500/40',  text: 'text-violet-300',  icon: Activity },
  app:     { bg: 'bg-indigo-500/10',  border: 'border-indigo-500/40',  text: 'text-indigo-300',  icon: Activity },
  output:  { bg: 'bg-emerald-500/10', border: 'border-emerald-500/40', text: 'text-emerald-300', icon: GitBranch },
}

export default function LineageModal({
  open, onClose,
  title = 'End-to-End Lineage · Unity Catalog',
  subtitle = 'positions table',
  intro = 'Every row on the Positions table traces back through a governed pipeline. Unity Catalog enforces column- and row-level ACLs at every hop, with full audit history for regulator inspection.',
  flow = DEFAULT_FLOW,
  endpoint,
}: Props) {
  const [liveFlow, setLiveFlow] = useState<LineageNode[] | null>(null)
  const [loading, setLoading] = useState(false)
  const [source, setSource] = useState<string | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  useEffect(() => {
    if (!open || !endpoint) return
    setLoading(true); setErrorMsg(null)
    fetchApi<RealLineageResp>(endpoint)
      .then((res) => {
        if (res.error) {
          setErrorMsg(res.error)
          setLiveFlow(null)
        } else {
          setLiveFlow((res.chain ?? []).map(mapRealNode))
          setSource(res.source ?? 'lineage-tracking-api')
        }
      })
      .catch((e) => setErrorMsg(String(e)))
      .finally(() => setLoading(false))
  }, [open, endpoint])

  if (!open) return null
  // Use live data when an endpoint was provided AND the fetch returned something;
  // otherwise fall back to the static `flow` prop.
  const useLive = !!endpoint && !errorMsg && (liveFlow?.length ?? 0) > 0
  const renderFlow = useLive ? (liveFlow as LineageNode[]) : flow

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-sm" onClick={onClose}>
      <div
        className="bg-[#0B1220] rounded-lg shadow-2xl border border-[#1E3A5F] max-w-3xl w-full mx-4 max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-3 border-b border-[#1E3A5F] bg-gradient-to-r from-[#0B2545] to-[#143460]">
          <div className="flex items-center gap-2">
            <Shield className="w-4 h-4 text-amber-400" />
            <h2 className="text-sm font-bold text-white">{title}</h2>
            <span className="text-[10px] text-ondark-body font-mono">{subtitle}</span>
            {useLive && (
              <span className="ml-2 inline-flex items-center gap-1 text-[9px] font-bold uppercase tracking-widest text-emerald-200 bg-emerald-900/40 border border-emerald-400/30 rounded px-1.5 py-0.5">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                LIVE · UC LINEAGE
              </span>
            )}
            {!useLive && endpoint && !loading && (
              <span className="ml-2 text-[9px] font-bold uppercase tracking-widest text-amber-300">
                Illustrative · UC fetch unavailable
              </span>
            )}
          </div>
          <button onClick={onClose} className="text-slate-300 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="p-5 space-y-3">
          <p className="text-[12px] text-slate-300">{intro}</p>

          {loading && (
            <div className="flex items-center justify-center gap-2 py-6 text-[12px] text-slate-400">
              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
              Fetching live UC lineage…
            </div>
          )}

          {!loading && errorMsg && (
            <div className="bg-amber-500/10 border border-amber-500/40 rounded p-2.5 text-[10px] text-amber-300">
              <span className="font-semibold">UC lineage fetch failed:</span> {errorMsg.slice(0, 200)} — showing illustrative chain instead.
            </div>
          )}

          {/* Lineage chain */}
          {!loading && (
          <div className="space-y-1.5">
            {renderFlow.map((node, i) => {
              const sty = KIND_STYLE[node.kind]
              const Icon = sty.icon
              return (
                <div key={i}>
                  <div className={`flex items-center gap-3 px-3 py-2.5 ${sty.bg} ${sty.border} border rounded-lg`}>
                    <div className={`w-7 h-7 rounded-full ${sty.bg} border ${sty.border} flex items-center justify-center flex-shrink-0`}>
                      <Icon className={`w-3.5 h-3.5 ${sty.text}`} />
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className={`text-[12px] font-semibold ${sty.text} leading-tight`}>{node.label}</p>
                      <p className="text-[10px] text-slate-500 leading-tight">{node.sub}</p>
                    </div>
                    <span className={`text-[9px] font-bold uppercase tracking-widest ${sty.text}`}>
                      {node.kind}
                    </span>
                  </div>
                  {i < renderFlow.length - 1 && (
                    <div className="flex justify-center py-0.5">
                      <div className="w-px h-3 bg-[#1E3A5F]" />
                    </div>
                  )}
                </div>
              )
            })}
          </div>
          )}

          {/* UC features panel */}
          <div className="grid grid-cols-3 gap-2 mt-4 pt-3 border-t border-[#1E3A5F]">
            <div className="bg-white/[0.03] border border-[#1E3A5F] rounded p-2.5">
              <p className="text-[9px] font-bold uppercase tracking-widest text-slate-500">Column-level lineage</p>
              <p className="text-[10px] text-slate-300 mt-1">Every column traceable to source partner field</p>
            </div>
            <div className="bg-white/[0.03] border border-[#1E3A5F] rounded p-2.5">
              <p className="text-[9px] font-bold uppercase tracking-widest text-slate-500">Row-level ACLs</p>
              <p className="text-[10px] text-slate-300 mt-1">Per-fund, per-region access via UC tags</p>
            </div>
            <div className="bg-white/[0.03] border border-[#1E3A5F] rounded p-2.5">
              <p className="text-[9px] font-bold uppercase tracking-widest text-slate-500">Audit log</p>
              <p className="text-[10px] text-slate-300 mt-1">7-year retention · OSFI / FRTB grade</p>
            </div>
          </div>

          <p className="text-[10px] text-slate-400 italic mt-3">
            {useLive
              ? `Live lineage from /api/2.0/lineage-tracking/table-lineage · ${source} · click into the workspace UC Explorer for the interactive graph.`
              : 'Live lineage graph viewable in the Databricks workspace UC Explorer · this view is illustrative.'}
          </p>
        </div>
      </div>
    </div>
  )
}
