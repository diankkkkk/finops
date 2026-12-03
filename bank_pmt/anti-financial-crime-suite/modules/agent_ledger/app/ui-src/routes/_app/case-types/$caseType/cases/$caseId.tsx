import { createFileRoute, Link } from "@tanstack/react-router";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ReactFlowProvider } from "reactflow";
import type { Edge, Node } from "reactflow";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ArrowLeft, Activity, FileText, Calendar, Info, Zap, Target, Cpu, Hash, Timer } from "lucide-react";
import GraphViewer, {
  type AuditNodeData,
  type NodeKind,
} from "@/components/trace-inspector/GraphViewer";
import Inspector from "@/components/trace-inspector/Inspector";
import type { TraceGraphOut, AgentSummaryOut, DecisionEventOut } from "@/lib/api";
import { useGetTraceSummarySuspense, useGetTraceGraphSuspense, useGetTraceDecisionsSuspense } from "@/lib/api";
import selector from "@/lib/selector";

export const Route = createFileRoute(
  "/_app/case-types/$caseType/cases/$caseId",
)({
  component: TraceDetailPage,
});

// -- helpers ----------------------------------------------------------------

const baseEdge: Partial<Edge> = {
  type: "bezier",
  animated: true,
  style: {
    strokeWidth: 2.5,
    stroke: "#7dd3fc",
    opacity: 0.95,
    filter: "drop-shadow(0 0 6px rgba(56,189,248,0.55))",
  },
};

const VALID_NODE_KINDS = new Set<NodeKind>([
  "trigger",
  "reasoning",
  "tool",
  "guardrail",
  "human_review",
  "decision",
]);

function resolveNodeKind(stepType: string | null | undefined, stepName: string): NodeKind {
  if (stepType && VALID_NODE_KINDS.has(stepType as NodeKind)) return stepType as NodeKind;
  const lower = stepName.toLowerCase();
  if (lower.includes("trigger") || lower.includes("start")) return "trigger";
  if (
    lower.includes("human review") ||
    lower.includes("human_review") ||
    lower.includes("hitl") ||
    (lower.includes("human") && lower.includes("review"))
  )
    return "human_review";
  if (lower.includes("reason") || lower.includes("think") || lower.includes("analy"))
    return "reasoning";
  if (lower.includes("guard") || lower.includes("check") || lower.includes("valid"))
    return "guardrail";
  if (lower.includes("decision") || lower.includes("final") || lower.includes("conclud"))
    return "decision";
  return "tool";
}

// -- Summary tab ------------------------------------------------------------

const SECTION_META = [
  { label: "Context", icon: Info },
  { label: "Key Actions", icon: Zap },
  { label: "Outcome", icon: Target },
] as const;

function SummaryTab({ summary }: { summary: AgentSummaryOut }) {
  const sections = useMemo(() => {
    if (!summary.summary) return null;
    const parts = summary.summary.split(/\n-{3,}\n/).map((s) => s.trim());
    if (parts.length >= 3) return parts.slice(0, 3);
    return null;
  }, [summary.summary]);

  return (
    <div className="space-y-6">
      {sections ? (
        <div className="space-y-4">
          {sections.map((text, i) => {
            const { label, icon: Icon } = SECTION_META[i];
            return (
              <Card key={label}>
                <CardHeader className="pb-3">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Icon className="h-5 w-5" />
                    {label}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-sm leading-relaxed whitespace-pre-wrap">
                    {text}
                  </p>
                </CardContent>
              </Card>
            );
          })}
        </div>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileText className="h-5 w-5" />
              Agent Summary
            </CardTitle>
          </CardHeader>
          <CardContent>
            {summary.summary ? (
              <p className="text-sm leading-relaxed whitespace-pre-wrap">
                {summary.summary}
              </p>
            ) : (
              <p className="text-sm text-muted-foreground italic">
                No summary available for this case.
              </p>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function DecisionTimeline({ decisions }: { decisions: DecisionEventOut[] }) {
  if (!decisions.length) {
    return (
      <Card>
        <CardHeader><CardTitle className="text-base">Decision history</CardTitle></CardHeader>
        <CardContent className="text-sm text-muted-foreground">No decision recorded.</CardContent>
      </Card>
    );
  }
  const initial = decisions.find((decision) => decision.actor?.toLowerCase() === "agent");
  const requiresHuman = initial?.attributes?.requires_human?.toLowerCase() === "true";
  const humanResolved = decisions.some((decision) => decision.actor?.toLowerCase() === "human");
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base flex items-center justify-between gap-4">
          <span>Decision history</span>
          <span className="text-xs font-normal text-muted-foreground">
            {requiresHuman ? (humanResolved ? "Human review resolved" : "Awaiting human action") : "No human review requested"}
          </span>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ol className="space-y-3">
          {decisions.map((decision) => (
            <li key={decision.event_seq} className="grid grid-cols-[28px_1fr_auto] gap-3 rounded-lg border p-3">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[var(--bg-subtle)] font-mono text-xs">{decision.event_seq}</span>
              <div>
                <div className="text-xs uppercase tracking-wide text-muted-foreground">{decision.actor || "Actor not recorded"}</div>
                <div className="font-medium">{decision.outcome || "Outcome not recorded"}</div>
                {decision.supersedes != null && <div className="text-xs text-muted-foreground">Supersedes event {decision.supersedes}</div>}
              </div>
              <time className="text-xs text-muted-foreground">{decision.decided_at ? new Date(decision.decided_at).toLocaleString() : "Time not recorded"}</time>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}

// -- Trace tab (graph from agent_steps) -------------------------------------

function useAvailableHeight() {
  const ref = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState<number | undefined>(undefined);
  const measure = useCallback(() => {
    if (ref.current) {
      const top = ref.current.getBoundingClientRect().top;
      setHeight(window.innerHeight - top - 24);
    }
  }, []);
  useEffect(() => {
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [measure]);
  return { ref, height };
}

function TraceTab({ graph }: { graph: TraceGraphOut }) {
  const { ref: containerRef, height: containerHeight } = useAvailableHeight();
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const { rfNodes, rfEdges } = useMemo(() => {
    const rfNodes: Node<AuditNodeData>[] = graph.steps.map((s) => ({
      id: s.step_id,
      type: "auditNode",
      position: { x: 0, y: 0 },
      data: {
        title: s.step_name,
        detail: undefined,
        type: resolveNodeKind(s.step_type, s.step_name),
        input: s.inputs_summary ?? undefined,
        output: s.output_summary ?? undefined,
        keyFacts: s.key_facts?.join("\n") ?? undefined,
        reasoning: s.reasoning ?? undefined,
        meta: {
          latency: "—",
          timestamp: s.step_run_timestamp
            ? new Date(s.step_run_timestamp).toLocaleString()
            : "—",
        },
        nodeId: s.step_id,
        sessionId: s.session_id,
        dataSources: s.data_sources ?? [],
        modelName: s.model_name ?? undefined,
        evidenceQuotes: s.evidence_quotes ?? [],
      },
    }));

    const rfEdges: Edge[] = graph.edges.map((e, i) => ({
      id: `e-${i}`,
      source: e.source,
      target: e.target,
      ...baseEdge,
    }));

    return { rfNodes, rfEdges };
  }, [graph]);

  const selectedNode = rfNodes.find((n) => n.id === selectedNodeId);

  return (
    <div
      ref={containerRef}
      className="flex gap-4"
      style={containerHeight ? { height: containerHeight } : { height: "60vh" }}
    >
      <div className="flex-1 min-w-0 rounded-xl border bg-card overflow-hidden">
        <ReactFlowProvider>
          <GraphViewer
            nodes={rfNodes}
            edges={rfEdges}
            selectedNodeId={selectedNodeId}
            onNodeSelect={setSelectedNodeId}
          />
        </ReactFlowProvider>
      </div>
      <div className="w-[420px] flex-shrink-0 rounded-xl border bg-card overflow-hidden flex flex-col">
        <Inspector node={selectedNode?.data} />
      </div>
    </div>
  );
}

// -- Loading skeleton -------------------------------------------------------

function DetailSkeleton() {
  return (
    <div className="space-y-6">
      <Skeleton className="h-10 w-96" />
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-40 w-full" />
      </div>
    </div>
  );
}

// -- Content with data fetching ---------------------------------------------

function TraceDetailContent({ sessionId }: { sessionId: string }) {
  const [activeTab, setActiveTab] = useState("summary");
  const { data: summary } = useGetTraceSummarySuspense({
    params: { session_id: sessionId },
    ...selector(),
  });
  const { data: graph } = useGetTraceGraphSuspense({
    params: { session_id: sessionId },
    ...selector(),
  });
  const { data: decisions } = useGetTraceDecisionsSuspense({
    params: { session_id: sessionId },
    ...selector(),
  });

  const isTrace = activeTab === "trace";

  const useCaseName = summary.use_case_name || "Agent Run";

  return (
    <div className={isTrace ? "overflow-hidden" : ""}>
      <div>
        <Link
          to="/case-types"
          className="inline-flex items-center gap-1.5 text-[13px] text-muted-foreground no-underline hover:text-foreground mb-4"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Cases
        </Link>

        <div className="eyebrow mb-3">CASE · {useCaseName.toUpperCase()}</div>
        <h1 className="display-headline mb-3">Decision record</h1>
        <div className="font-mono text-[12.5px] text-muted-foreground flex items-center gap-2 flex-wrap">
          <span>{sessionId}</span>
          {summary.parent_run_id && <><span>·</span><span>Run {summary.parent_run_id}</span></>}
          {summary.agent_run_timestamp && (
            <>
              <span>·</span>
              <span className="inline-flex items-center gap-1">
                <Calendar className="h-3 w-3" />
                {new Date(summary.agent_run_timestamp).toLocaleString()}
              </span>
            </>
          )}
        </div>

        {(summary.model_name || summary.total_tokens != null) && (
          <div className="flex flex-wrap items-center gap-2 mt-4">
            {summary.model_name && (
              <span className="inline-flex items-center gap-1.5 rounded-full border bg-card px-3 py-1 text-[12.5px]">
                <Cpu className="h-3 w-3" /> {summary.model_name}
              </span>
            )}
            {summary.total_tokens != null && (
              <span className="inline-flex items-center gap-1.5 rounded-full border bg-card px-3 py-1 text-[12.5px]">
                <Hash className="h-3 w-3" />
                {summary.total_input_tokens?.toLocaleString() ?? 0} in / {summary.total_output_tokens?.toLocaleString() ?? 0} out tokens
              </span>
            )}
            {summary.llm_call_count != null && (
              <span className="inline-flex items-center gap-1.5 rounded-full border bg-card px-3 py-1 text-[12.5px]">
                <Zap className="h-3 w-3" /> {summary.llm_call_count} LLM calls
              </span>
            )}
            {summary.total_duration_ms != null && (
              <span className="inline-flex items-center gap-1.5 rounded-full border bg-card px-3 py-1 text-[12.5px]">
                <Timer className="h-3 w-3" />
                {summary.total_duration_ms < 1000
                  ? `${summary.total_duration_ms}ms`
                  : `${(summary.total_duration_ms / 1000).toFixed(1)}s`}
              </span>
            )}
          </div>
        )}
      </div>

      <Tabs value={activeTab} onValueChange={setActiveTab} className="mt-6">
        <TabsList className="bg-[var(--bg-subtle)] p-1 h-auto rounded-lg w-fit gap-1">
          <TabsTrigger value="summary" className="flex items-center gap-1.5 data-[state=active]:bg-white">
            <FileText className="h-3.5 w-3.5" />
            Summary
          </TabsTrigger>
          <TabsTrigger value="trace" className="flex items-center gap-1.5 data-[state=active]:bg-white">
            <Activity className="h-3.5 w-3.5" />
            Decision Graph
          </TabsTrigger>
        </TabsList>

        <TabsContent value="summary">
          <div className="space-y-6">
            <DecisionTimeline decisions={decisions} />
            <SummaryTab summary={summary} />
          </div>
        </TabsContent>

        <TabsContent value="trace">
          <TraceTab graph={graph} />
        </TabsContent>

      </Tabs>
    </div>
  );
}

// -- Main page --------------------------------------------------------------

function TraceDetailPage() {
  const { caseId } = Route.useParams();

  return (
    <Suspense fallback={<DetailSkeleton />}>
      <TraceDetailContent sessionId={caseId} />
    </Suspense>
  );
}
