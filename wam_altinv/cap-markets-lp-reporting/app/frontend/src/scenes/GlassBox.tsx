import { useEffect, useState } from "react";
import { ExternalLink, Database, Info } from "lucide-react";
import {
  ReactFlow, Background, Controls, type Node, type Edge, MarkerType,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { get } from "../api";

/** GLASS BOX -- method principle 3: the app exposes its own backend as navigable
 *  links, and the lineage DAG terminates in the fund-ops tables it consumes. The
 *  NAV-provenance sentence is the one agreed in DATA_CONTRACT.md: it does NOT claim
 *  a live feed while reading a faithful local copy. */
const LAYER_X: Record<string, number> = {
  upstream: 0, generated: 230, governed: 230, semantic: 470, agent: 690, output: 900, governance: 900,
};
const LAYER_COLOR: Record<string, string> = {
  upstream: "#64748b", generated: "#0B253F", governed: "#FF3621",
  semantic: "#0f766e", agent: "#7c3aed", output: "#047857", governance: "#b45309",
};

export default function GlassBox({ hero }: { hero: string }) {
  const [g, setG] = useState<any>(null);
  const [lin, setLin] = useState<any>(null);
  useEffect(() => {
    get<any>("/api/glassbox").then(setG);
    get<any>(`/api/lineage/${hero}`).then(setLin);
  }, [hero]);

  const yByLayer: Record<string, number> = {};
  const nodes: Node[] = (lin?.nodes ?? []).map((n: any) => {
    const y = (yByLayer[n.layer] = (yByLayer[n.layer] ?? 0) + 1);
    return {
      id: n.id,
      position: { x: LAYER_X[n.layer] ?? 0, y: (y - 1) * 78 + (n.layer === "governed" ? 300 : 0) },
      data: { label: n.label },
      style: {
        background: "#fff", border: `2px solid ${LAYER_COLOR[n.layer] ?? "#94a3b8"}`,
        borderRadius: 6, fontSize: 10, padding: 6, width: 190,
        fontFamily: "DM Mono, monospace",
      },
    };
  });
  const edges: Edge[] = (lin?.edges ?? []).map((e: any, i: number) => ({
    id: `e${i}`, source: e.source, target: e.target, animated: false,
    style: { stroke: "#cbd5e1" }, markerEnd: { type: MarkerType.ArrowClosed, color: "#cbd5e1" },
  }));

  return (
    <div className="space-y-6">
      {/* the honest provenance statement */}
      {g && (
        <div className="card border-l-4 border-l-slate-400 p-4 flex items-start gap-3">
          <Info size={17} className="text-slate-400 mt-0.5 shrink-0" />
          <div>
            <div className="text-sm font-semibold text-navy">NAV provenance</div>
            <p className="text-[12px] text-slate-600 mt-1 leading-relaxed">{g.nav_provenance}</p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-3 gap-6">
        <div className="card p-4">
          <div className="text-sm font-semibold text-navy mb-3">Open the backend</div>
          {g && Object.entries(g.links).map(([k, v]: any) => (
            <a key={k} href={v} target="_blank" rel="noreferrer"
              className="flex items-center justify-between border-b border-slate-100 py-2 group">
              <span className="text-[12px] text-slate-700 group-hover:text-lava">
                {k.replace(/_/g, " ")}
              </span>
              <ExternalLink size={12} className="text-slate-400 group-hover:text-lava" />
            </a>
          ))}
        </div>

        <div className="card p-4">
          <div className="text-sm font-semibold text-navy mb-3">Governed metric functions</div>
          {g?.governed_functions?.map((f: string) => (
            <div key={f} className="mono text-[11px] text-slate-700 border-b border-slate-100 py-1.5">{f}</div>
          ))}
          <p className="text-[10px] text-slate-500 mt-2">{g?.note}</p>
        </div>

        <div className="card p-4">
          <div className="text-sm font-semibold text-navy mb-3">Scale</div>
          {g && Object.entries(g.counts).map(([k, v]: any) => (
            <div key={k} className="flex justify-between border-b border-slate-100 py-1.5">
              <span className="text-[12px] text-slate-500">{k.replace(/_/g, " ")}</span>
              <span className="mono text-[12px] text-navy font-medium">{Number(v).toLocaleString()}</span>
            </div>
          ))}
          <div className="mt-3">
            <div className="text-[11px] text-slate-500 mb-1">Semantic views</div>
            {g?.semantic_views?.slice(0, 4).map((v: string) => (
              <div key={v} className="mono text-[10px] text-slate-600">{v}</div>
            ))}
            <div className="mono text-[10px] text-slate-400">
              +{Math.max((g?.semantic_views?.length ?? 0) - 4, 0)} more
            </div>
          </div>
        </div>
      </div>

      {/* lineage DAG */}
      <div className="card" data-tour="lineage">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center gap-2">
          <Database size={15} className="text-slate-400" />
          <div>
            <div className="text-sm font-semibold text-navy">Lineage · source to investor letter</div>
            <div className="text-[11px] text-slate-500">
              Terminates in the Fund Operations tables this app consumes.
            </div>
          </div>
        </div>
        <div style={{ height: 460 }}>
          <ReactFlow nodes={nodes} edges={edges} fitView proOptions={{ hideAttribution: true }}>
            <Background color="#e2e8f0" gap={18} />
            <Controls showInteractive={false} />
          </ReactFlow>
        </div>
      </div>
    </div>
  );
}
