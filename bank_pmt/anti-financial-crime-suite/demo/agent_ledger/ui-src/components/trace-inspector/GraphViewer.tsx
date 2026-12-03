import dagre from "dagre";
import {
  Background,
  BackgroundVariant,
  Handle,
  MarkerType,
  Panel,
  Position,
  ReactFlow,
  applyEdgeChanges,
  applyNodeChanges,
  useNodeId,
  useReactFlow,
  useStore,
  type Edge,
  type Node,
  type OnEdgesChange,
  type OnNodesChange,
} from "reactflow";
import { useCallback, useEffect, useMemo, useState, type ReactElement } from "react";
import {
  CheckCircle2,
  FileText,
  Lightbulb,
  Shield,
  UserRound,
  Workflow,
  Rows3,
  Columns3,
} from "lucide-react";

import "reactflow/dist/style.css";

export type NodeKind =
  | "trigger"
  | "reasoning"
  | "tool"
  | "guardrail"
  | "human_review"
  | "decision";
export type DecisionStatus = "success" | "warning" | "failure" | "referred";

export interface EvidenceLink {
  label: string;
  url: string;
}

export interface EvidenceQuoteData {
  span_id: string;
  trace_id: string;
  span_name: string;
  text: string;
  field: string;
}

export interface AuditNodeData {
  title: string;
  detail?: string;
  type: NodeKind;
  input?: string;
  output?: string;
  keyFacts?: string;
  reasoning?: string;
  status?: DecisionStatus;
  meta: { latency: string; timestamp: string };
  nodeId: string;
  sessionId?: string;
  dataSources?: string[];
  modelName?: string;
  evidenceLinks?: EvidenceLink[];
  evidenceQuotes?: EvidenceQuoteData[];
}

type Props = {
  nodes: Node<AuditNodeData>[];
  edges: Edge[];
  selectedNodeId: string | null;
  onNodeSelect: (id: string | null) => void;
};

const typeStyles: Record<
  string,
  { bg: string; border: string; badge: string; text: string; icon: ReactElement; shape?: string }
> = {
  trigger: {
    bg: "bg-emerald-50",
    border: "border-emerald-500",
    badge: "text-emerald-700 bg-emerald-100",
    text: "text-emerald-900",
    icon: <Workflow className="h-4 w-4 text-emerald-700" />,
    shape: "rounded-full",
  },
  reasoning: {
    bg: "bg-blue-50",
    border: "border-blue-500",
    badge: "text-blue-700 bg-blue-100",
    text: "text-blue-900",
    icon: <Lightbulb className="h-4 w-4 text-blue-700" />,
    shape: "rounded-lg",
  },
  tool: {
    bg: "bg-amber-50",
    border: "border-amber-500",
    badge: "text-amber-800 bg-amber-100",
    text: "text-amber-900",
    icon: <FileText className="h-4 w-4 text-amber-700" />,
    shape: "rounded-xl",
  },
  guardrail: {
    bg: "bg-violet-50",
    border: "border-violet-500",
    badge: "text-violet-800 bg-violet-100",
    text: "text-violet-900",
    icon: <Shield className="h-4 w-4 text-violet-700" />,
    shape: "rounded-xl",
  },
  human_review: {
    bg: "bg-sky-50",
    border: "border-sky-500",
    badge: "text-sky-800 bg-sky-100",
    text: "text-sky-950",
    icon: <UserRound className="h-4 w-4 text-sky-700" />,
    shape: "rounded-xl",
  },
  decision: {
    bg: "bg-slate-50",
    border: "border-emerald-600",
    badge: "text-emerald-800 bg-emerald-100",
    text: "text-slate-900",
    icon: <CheckCircle2 className="h-4 w-4 text-emerald-700" />,
    shape: "rounded-xl",
  },
};

function AuditNode({ data, selected }: { data: AuditNodeData; selected: boolean }) {
  const nodeId = useNodeId();
  const node = useStore((s) => (nodeId ? s.nodeInternals.get(nodeId) : undefined));
  const sourcePosition = node?.sourcePosition ?? Position.Bottom;
  const targetPosition = node?.targetPosition ?? Position.Top;

  const style = typeStyles[data.type] ?? typeStyles.tool;
  const statusColor =
    data.type === "decision" && data.status === "failure"
      ? "border-rose-600 shadow-rose-200/60"
      : data.type === "decision" && data.status === "referred"
        ? "border-amber-500 shadow-amber-200/60"
        : data.type === "decision" && data.status === "warning"
          ? "border-orange-500 shadow-orange-200/60"
          : data.type === "decision"
            ? "border-emerald-600 shadow-emerald-200/60"
            : data.type === "guardrail"
              ? "shadow-violet-200/60"
              : data.type === "human_review"
                ? "shadow-sky-200/60"
                : "shadow-slate-200/50";

  return (
    <div
      className={`relative border-2 ${style.border} ${style.bg} ${style.shape ?? "rounded-lg"} ${style.text} shadow-lg ${statusColor} ${
        selected
          ? "ring-2 ring-blue-500 ring-offset-2 ring-offset-slate-50 min-w-[300px] max-w-md scale-110 z-10"
          : "min-w-[200px] max-w-xs"
      } transition-all duration-200`}
    >
      <Handle type="target" position={targetPosition} className="!w-4 !h-4 !border-none !bg-transparent" />
      <Handle type="source" position={sourcePosition} className="!w-4 !h-4 !border-none !bg-transparent" />
      <div className="flex items-center gap-2 px-4 pt-3 text-xs font-semibold uppercase tracking-wide">
        <span className={`flex items-center gap-1 rounded-full px-2 py-1 ${style.badge}`}>
          {style.icon}
          {data.type === "human_review" ? "HITL" : data.type}
        </span>
        {data.status && data.type === "decision" && (
            <span
              className={`rounded-full px-2 py-1 text-[11px] font-bold uppercase ${
                data.status === "failure"
                  ? "bg-rose-100 text-rose-700"
                  : data.status === "referred"
                    ? "bg-orange-100 text-orange-700"
                    : data.status === "warning"
                      ? "bg-orange-100 text-orange-700"
                      : "bg-emerald-100 text-emerald-700"
              }`}
            >
              {data.status}
            </span>
        )}
      </div>
      <div className={`px-4 pb-4 pt-2 ${selected ? "" : "text-center"}`}>
        <div className={`font-semibold leading-tight text-balance ${selected ? "text-base" : "text-sm"}`}>{data.title}</div>
      </div>
    </div>
  );
}

const nodeTypes = { auditNode: AuditNode };

export default function GraphViewer({ nodes: inputNodes, edges: inputEdges, selectedNodeId, onNodeSelect }: Props) {
  const { fitView, zoomIn, zoomOut } = useReactFlow();
  const [nodes, setNodes] = useState<Node<AuditNodeData>[]>([]);
  const [edges, setEdges] = useState<Edge[]>([]);
  const [layoutDir, setLayoutDir] = useState<"TB" | "LR">("TB");

  const layoutScenario = useCallback(
    (direction: "TB" | "LR", selectedId: string | null) => {
      const dagreGraph = new dagre.graphlib.Graph();
      dagreGraph.setDefaultEdgeLabel(() => ({}));
      dagreGraph.setGraph({ rankdir: direction, nodesep: 80, ranksep: 120 });
      const isHorizontal = direction === "LR";

      inputNodes.forEach((node) => {
        dagreGraph.setNode(node.id, { width: 320, height: 100 });
      });
      inputEdges.forEach((edge) => {
        dagreGraph.setEdge(edge.source, edge.target);
      });

      dagre.layout(dagreGraph);

      const layoutedNodes: Node<AuditNodeData>[] = inputNodes.map((node) => {
        const { x, y } = dagreGraph.node(node.id);
        return {
          ...node,
          position: { x, y },
          draggable: true,
          className: "cursor-grab",
          selected: node.id === selectedId,
          targetPosition: isHorizontal ? Position.Left : Position.Top,
          sourcePosition: isHorizontal ? Position.Right : Position.Bottom,
        };
      });

      setNodes(layoutedNodes);
      setEdges(inputEdges);

      requestAnimationFrame(() =>
        fitView({ padding: 0.5, duration: 400, minZoom: 0.02 }),
      );
    },
    [inputNodes, inputEdges, fitView],
  );

  useEffect(() => {
    layoutScenario(layoutDir, selectedNodeId);
  }, [layoutDir, layoutScenario]);

  useEffect(() => {
    if (!selectedNodeId) return;
    setNodes((nds) => nds.map((n) => ({ ...n, selected: n.id === selectedNodeId })));
    const node = nodes.find((n) => n.id === selectedNodeId);
    if (node) {
      requestAnimationFrame(() => {
        fitView({
          nodes: [{ id: selectedNodeId }],
          padding: 0.8,
          duration: 300,
          minZoom: 0.5,
          maxZoom: 1.5,
        });
      });
    }
  }, [selectedNodeId, fitView]);

  const defaultEdgeOptions = useMemo(
    () => ({
      animated: true,
      style: { strokeWidth: 2.5, stroke: "#5f6368", opacity: 0.7 },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: "#5f6368",
        width: 8,
        height: 8,
      },
      type: "bezier" as const,
    }),
    [],
  );

  const onNodesChange: OnNodesChange = (changes) => {
    setNodes((nds) => applyNodeChanges(changes, nds));
  };

  const onEdgesChange: OnEdgesChange = (changes) => {
    setEdges((eds) => applyEdgeChanges(changes, eds));
  };

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      nodeTypes={nodeTypes}
      defaultEdgeOptions={defaultEdgeOptions}
      fitView
      fitViewOptions={{ minZoom: 0.02 }}
      proOptions={{ hideAttribution: true }}
      minZoom={0.02}
      maxZoom={4}
      onNodeClick={(_, node) => onNodeSelect(node.id)}
      onPaneClick={() => onNodeSelect(null)}
      nodesDraggable
      onNodesChange={onNodesChange}
      onEdgesChange={onEdgesChange}
      className="bg-slate-50"
    >
      <Panel position="top-right" className="flex flex-wrap gap-2 rounded-lg border border-border bg-card/90 backdrop-blur-sm px-3 py-2 text-xs text-foreground shadow-md">
        <button
          title="Arrange vertical (top to bottom)"
          className="rounded-md border border-border bg-background p-2 hover:border-primary hover:text-primary transition-colors"
          onClick={() => setLayoutDir("TB")}
        >
          <Rows3 className="h-4 w-4" />
        </button>
        <button
          title="Arrange horizontal (left to right)"
          className="rounded-md border border-border bg-background p-2 hover:border-primary hover:text-primary transition-colors"
          onClick={() => setLayoutDir("LR")}
        >
          <Columns3 className="h-4 w-4" />
        </button>
        <button
          title="Zoom in"
          className="rounded-md border border-border bg-background p-2 hover:border-primary hover:text-primary transition-colors"
          onClick={() => zoomIn({ duration: 120 })}
        >
          +
        </button>
        <button
          title="Zoom out"
          className="rounded-md border border-border bg-background p-2 hover:border-primary hover:text-primary transition-colors"
          onClick={() => zoomOut({ duration: 120 })}
        >
          –
        </button>
        <button
          title="Show all (fit view)"
          className="rounded-md border border-border bg-background p-2 hover:border-primary hover:text-primary transition-colors"
          onClick={() => fitView({ padding: 0.35, minZoom: 0.02, duration: 220 })}
        >
          ⤢
        </button>
      </Panel>
      <Background variant={BackgroundVariant.Lines} gap={24} size={1} color="#e2e8f0" />
    </ReactFlow>
  );
}
