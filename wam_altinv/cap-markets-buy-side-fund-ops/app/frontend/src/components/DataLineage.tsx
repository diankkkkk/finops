import { useEffect, useMemo, useState } from 'react';
import { useApi, formatCurrency } from '../hooks/useApi';
import { fetchConfig, WorkspaceConfig } from '../hooks/useConfig';
import { ReactFlow, Background, Controls, Node, Edge, MarkerType, Position } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { GitBranch, ExternalLink, ShieldCheck, ArrowRight, Database } from 'lucide-react';
import LoadingSpinner from './LoadingSpinner';

interface LNode { id: string; layer: number; kind: string; label: string; detail: string }
interface LEdge { from: string; to: string }
interface ComponentSource { source_kind: string; source_name: string; component_name: string; total_usd: number }
interface Lineage { nodes: LNode[]; edges: LEdge[]; component_sources: ComponentSource[]; governance: string }

interface FundRow { fund_id: string; fund_name: string; nav_usd: number; custodian_nav_usd: number; nav_diff_bps: number }
interface Dashboard { funds: FundRow[] }
interface WorkedComponent { component_name: string; component_type: string; value_usd: number; source_name: string; source_kind: string; source_timestamp: string }
interface WorkedLineage { components: WorkedComponent[]; total: number }

const KIND_COLOR: Record<string, string> = {
  source: '#d4a017',    // gold — external sources
  ingest: '#0d9488',    // teal — Lakeflow
  delta: '#7c3aed',     // violet — Delta tables
  view: '#a78bfa',      // light violet — views
  output: '#16a34a',    // green — displayed NAV
};

export default function DataLineage() {
  const { data } = useApi<Lineage>('/api/catalog/lineage');
  const { data: dash } = useApi<Dashboard>('/api/fund-ops/dashboard');
  const [config, setConfig] = useState<WorkspaceConfig | null>(null);
  const [exampleFund, setExampleFund] = useState<string | null>(null);
  useEffect(() => { fetchConfig().then(setConfig).catch(() => {}); }, []);

  const funds = dash?.funds || [];
  const fundId = exampleFund || funds[0]?.fund_id || null;
  const fund = funds.find((f) => f.fund_id === fundId) || null;
  const { data: worked } = useApi<WorkedLineage>(fundId ? `/api/fund-ops/nav-lineage/${fundId}` : null, [fundId]);

  const { nodes, edges } = useMemo(() => {
    if (!data) return { nodes: [] as Node[], edges: [] as Edge[] };
    // Position nodes by layer (x) and stack within a layer (y).
    const byLayer: Record<number, LNode[]> = {};
    data.nodes.forEach((n) => { (byLayer[n.layer] ||= []).push(n); });
    const nodes: Node[] = data.nodes.map((n) => {
      const peers = byLayer[n.layer];
      const idx = peers.indexOf(n);
      const color = KIND_COLOR[n.kind] || '#8b5cf6';
      return {
        id: n.id,
        position: { x: n.layer * 240, y: idx * 110 - (peers.length - 1) * 55 + 260 },
        data: { label: (
          <div style={{ textAlign: 'left' }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: '#111827' }}>{n.label}</div>
            <div style={{ fontSize: 9, color: '#64748b', marginTop: 2 }}>{n.detail}</div>
          </div>
        ) },
        style: {
          background: '#ffffff', border: `1px solid ${color}`, borderLeft: `3px solid ${color}`,
          borderRadius: 8, padding: '8px 10px', width: 190, color: '#111827',
          boxShadow: '0 1px 2px rgba(16,24,40,0.06)',
        },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
      };
    });
    const edges: Edge[] = data.edges.map((e, i) => ({
      id: `e${i}`, source: e.from, target: e.to, animated: true,
      style: { stroke: '#94a3b8' }, markerEnd: { type: MarkerType.ArrowClosed, color: '#94a3b8' },
    }));
    return { nodes, edges };
  }, [data]);

  if (!data) return <LoadingSpinner />;

  const openLineage = () => {
    if (!config?.workspaceUrl) return;
    window.open(`${config.workspaceUrl.replace(/\/$/, '')}/explore/data/${config.catalog}/${config.schema}/nav_daily`, '_blank', 'noopener');
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-sm text-gray-400">
          <GitBranch size={15} className="text-acorn-500" />
          Source systems → Lakeflow → Delta tables → governed views → displayed NAV
        </div>
        {config && (
          <button onClick={openLineage}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-hairline text-gray-600 rounded-lg text-xs hover:text-gray-900 hover:bg-black/5">
            <ExternalLink size={13} /> Open in Databricks lineage
          </button>
        )}
      </div>

      {/* Interactive lineage DAG */}
      <div className="card overflow-hidden" style={{ height: 520 }} data-tour="lineage">
        <ReactFlow nodes={nodes} edges={edges} fitView proOptions={{ hideAttribution: true }}
          nodesDraggable={false} nodesConnectable={false} elementsSelectable={false}>
          <Background color="#e5e7eb" gap={20} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      {/* Legend */}
      <div className="flex flex-wrap items-center gap-4 text-xs text-gray-400">
        {Object.entries({ source: 'Source system', ingest: 'Lakeflow ingest', delta: 'Delta table', view: 'Governed view', output: 'Displayed NAV' }).map(([k, label]) => (
          <span key={k} className="inline-flex items-center gap-1.5"><span className="w-3 h-3 rounded" style={{ background: KIND_COLOR[k] }} /> {label}</span>
        ))}
      </div>

      {/* NAV component → source breakdown */}
      <div className="card overflow-hidden">
        <div className="px-4 py-3 border-b border-hairline">
          <h3 className="text-sm font-semibold text-gray-700">NAV Component Lineage — source-of-record (latest day, all funds)</h3>
        </div>
        <table className="w-full">
          <thead><tr>
            <th className="table-header">Component</th>
            <th className="table-header">Source system</th>
            <th className="table-header">Source kind</th>
            <th className="table-header text-right">Value</th>
          </tr></thead>
          <tbody>
            {data.component_sources.map((c, i) => (
              <tr key={i}>
                <td className="table-cell font-medium text-gray-700">{c.component_name}</td>
                <td className="table-cell text-gray-600">{c.source_name}</td>
                <td className="table-cell text-gray-400 text-xs">{c.source_kind}</td>
                <td className="table-cell-num">{formatCurrency(c.total_usd)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Worked example — real values flowing through the lineage for one fund */}
      <div className="card overflow-hidden">
        <div className="px-4 py-3 border-b border-hairline flex items-center justify-between flex-wrap gap-2">
          <h3 className="text-sm font-semibold text-gray-700 flex items-center gap-1.5">
            <Database size={14} className="text-acorn-500" /> Worked example — real values traced to displayed NAV
          </h3>
          {funds.length > 0 && (
            <select value={fundId || ''} onChange={(e) => setExampleFund(e.target.value)}
              className="text-xs bg-surface border border-hairline text-gray-700 rounded-lg px-2 py-1 focus:outline-none focus:ring-2 focus:ring-acorn-500">
              {funds.map((f) => <option key={f.fund_id} value={f.fund_id}>{f.fund_name}</option>)}
            </select>
          )}
        </div>
        {!worked || !fund ? (
          <div className="p-6"><LoadingSpinner /></div>
        ) : (
          <div className="p-4 space-y-4">
            <p className="text-xs text-gray-400">
              Each NAV component below is sourced from a specific system, ingested via Lakeflow, and summed into the governed NAV — every figure is the real value from <span className="text-gray-700 font-medium">{fund.fund_name}</span>'s latest close.
            </p>
            <div className="space-y-2">
              {worked.components.map((c, i) => (
                <div key={i} className="flex items-center gap-2 text-xs flex-wrap">
                  <span className="inline-flex items-center px-2 py-1 rounded bg-gold-500/15 text-gold-600 border border-gold-500/30 min-w-[130px]">{c.source_name}</span>
                  <ArrowRight size={12} className="text-gray-500" />
                  <span className="inline-flex items-center px-2 py-1 rounded bg-violet-500/15 text-violet-300 border border-violet-500/30">{c.source_kind}</span>
                  <ArrowRight size={12} className="text-gray-500" />
                  <span className="text-gray-700 font-medium min-w-[120px]">{c.component_name}</span>
                  <span className="font-mono text-gray-900 ml-auto">{formatCurrency(c.value_usd)}</span>
                </div>
              ))}
            </div>
            <div className="flex items-center gap-2 pt-3 border-t border-hairline text-sm">
              <span className="inline-flex items-center px-2.5 py-1 rounded bg-green-500/15 text-green-600 border border-green-500/30 font-medium">Displayed NAV</span>
              <ArrowRight size={12} className="text-gray-500" />
              <span className="text-gray-700">Internal {formatCurrency(fund.nav_usd)}</span>
              <span className="text-gray-500">vs custodian {formatCurrency(fund.custodian_nav_usd)}</span>
              <span className={`ml-auto font-mono font-semibold ${Math.abs(fund.nav_diff_bps) >= 35 ? 'text-amber-600' : 'text-green-600'}`}>
                {fund.nav_diff_bps >= 0 ? '+' : ''}{fund.nav_diff_bps.toFixed(1)} bps
              </span>
            </div>
          </div>
        )}
      </div>

      <div className="rounded-lg border border-hairline bg-acorn-500/10 px-4 py-2.5 text-xs text-gray-600 flex items-center gap-2">
        <ShieldCheck size={14} className="text-green-600" /> {data.governance}
      </div>
    </div>
  );
}
