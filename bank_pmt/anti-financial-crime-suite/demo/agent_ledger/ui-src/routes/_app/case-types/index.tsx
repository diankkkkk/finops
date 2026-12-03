import { createFileRoute, Link } from "@tanstack/react-router";
import { Suspense, useMemo, useState } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import {
  ChevronRight,
  AlertTriangle,
  RefreshCw,
  Trash2,
  CheckCircle,
  Search,
} from "lucide-react";
import {
  useListCasesSuspense,
  useListReviewCasesSuspense,
  useDeleteReviewCase,
  useExtendReviewCase,
  useCompleteReviewCase,
  countReviewCasesKey,
  type CaseOut,
} from "@/lib/api";
import { useQueryClient } from "@tanstack/react-query";
import selector from "@/lib/selector";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app/case-types/")({
  component: CasesListPage,
});

function formatTs(iso: string | null | undefined) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function tsMs(iso: string | null | undefined): number {
  if (!iso) return Number.NEGATIVE_INFINITY;
  const t = new Date(iso).getTime();
  return Number.isNaN(t) ? Number.NEGATIVE_INFINITY : t;
}

function sortCasesByExtractedThenAgentRunDesc(items: CaseOut[]): CaseOut[] {
  return [...items].sort((a, b) => {
    const byExtracted = tsMs(b.created_at) - tsMs(a.created_at);
    if (byExtracted !== 0) return byExtracted;
    return tsMs(b.agent_run_timestamp) - tsMs(a.agent_run_timestamp);
  });
}

function displayValue(value: string | null | undefined, fallback = "Not recorded") {
  return value?.trim() || fallback;
}

function humanReviewLabel(state: string | undefined) {
  if (state === "awaiting_human") return "Awaiting human";
  if (state === "resolved") return "Human resolved";
  return "Not requested";
}

type QuarantineActions = {
  onDelete: (sessionId: string) => void;
  onExtend: (sessionId: string) => void;
  onComplete: (sessionId: string) => void;
  isDeletePending: boolean;
  isExtendPending: boolean;
  isCompletePending: boolean;
};

function UseCaseGroup({
  name,
  path,
  cases,
  open,
  onToggle,
  quarantineActions,
  showExtraction,
}: {
  name: string;
  path: string[];
  cases: CaseOut[];
  open: boolean;
  onToggle: () => void;
  quarantineActions: QuarantineActions;
  showExtraction: boolean;
}) {
  const quarantinedCount = cases.filter((c) => c.status === "QUARANTINED").length;

  return (
    <section className="rounded-xl border bg-card overflow-hidden">
      <button
        type="button"
        onClick={onToggle}
        className="w-full flex items-center gap-4 px-6 py-5 text-left hover:bg-[var(--bg-subtle)]/40 transition-colors"
      >
        <ChevronRight
          className={cn(
            "h-3.5 w-3.5 text-muted-foreground transition-transform",
            open && "rotate-90",
          )}
        />
        <div className="flex-1 min-w-0">
          {path.length > 1 && (
            <div className="eyebrow-muted mb-1">{path.slice(0, -1).join(" → ")}</div>
          )}
          <div className="flex items-baseline gap-3">
            <h3 className="text-[20px] font-medium tracking-[-0.01em] truncate">{path.at(-1) || name}</h3>
            <span className="font-mono text-[11.5px] text-muted-foreground">
              {cases.length.toLocaleString()} {cases.length === 1 ? "run" : "runs"}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-3.5 shrink-0">
          {quarantinedCount > 0 && (
            <Tooltip>
              <TooltipTrigger asChild>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--yellow-100)] text-[var(--yellow-700)] px-2.5 py-1 text-[11.5px] font-mono">
                  <AlertTriangle className="h-3 w-3" /> {quarantinedCount} quarantined
                </span>
              </TooltipTrigger>
              <TooltipContent side="top">
                {quarantinedCount === 1 ? "1 case" : `${quarantinedCount} cases`} could not be confirmed complete after repeated extraction attempts.
              </TooltipContent>
            </Tooltip>
          )}
        </div>
      </button>

      {open && (
        <div className="border-t overflow-x-auto">
          <table className={cn("w-full table-fixed text-[13.5px]", showExtraction ? "min-w-[1380px]" : "min-w-[1080px]")}>
            <thead>
              <tr className="text-left text-[11px] font-medium tracking-[0.08em] text-muted-foreground">
                <th className="w-[18%] pl-14 py-2.5 pr-5">PROCESS</th>
                <th className="w-[15%] py-2.5 pr-5" title="The producer's configured application, case, or transaction identifier">REFERENCE</th>
                <th className="w-[13%] py-2.5 pr-5">AGENT DECISION</th>
                <th className="w-[13%] py-2.5 pr-5">FINAL DECISION</th>
                <th className="w-[13%] py-2.5 pr-5">HUMAN REVIEW</th>
                <th className="w-[13%] py-2.5 pr-5">RUN STARTED</th>
                <th className="w-[13%] py-2.5 pr-5">DECIDED AT</th>
                {showExtraction && <th className="w-[15%] py-2.5 pr-6">EXTRACTION ISSUE</th>}
              </tr>
            </thead>
            <tbody>
              {cases.map((c) => {
                const isQuarantined = c.status === "QUARANTINED";
                const isSeed = c.session_id.startsWith("DEMO-SEED-");
                return (
                  <tr key={c.session_id} className={cn("group border-t hover:bg-[var(--bg-subtle)]/40", isQuarantined && "bg-amber-50/40")}>
                    <td className="pl-14 py-2.5 pr-5">
                      {isSeed ? (
                        <span
                          className="font-medium text-muted-foreground cursor-default"
                          title="Illustrative record"
                        >
                          {displayValue(c.display_name, c.use_case_name || "Uncategorized")}
                        </span>
                      ) : (
                        <Link
                          to="/case-types/$caseType/cases/$caseId"
                          params={{ caseType: name, caseId: c.session_id }}
                          className="font-medium text-foreground group-hover:text-[var(--lava-700)] transition-colors"
                        >
                          {displayValue(c.display_name, c.use_case_name || "Uncategorized")}
                        </Link>
                      )}
                    </td>
                    <td className="py-2.5 pr-5 font-mono text-[12.5px]">{displayValue(c.business_key)}</td>
                    <td className="py-2.5 pr-5">{displayValue(c.initial_outcome, "No decision recorded")}</td>
                    <td className="py-2.5 pr-5 font-medium">{displayValue(c.current_outcome, "No decision recorded")}</td>
                    <td className="py-2.5 pr-5">{humanReviewLabel(c.human_review_state)}</td>
                    <td className="py-2.5 pr-5 whitespace-nowrap text-muted-foreground text-[12.5px]">{formatTs(c.agent_run_timestamp)}</td>
                    <td className="py-2.5 pr-5 whitespace-nowrap text-muted-foreground text-[12.5px]">{formatTs(c.decided_at)}</td>
                    {showExtraction && <td className="py-2.5 pr-6 whitespace-nowrap">
                      <div className="flex items-center gap-2">
                        {isQuarantined ? (
                          <>
                            <Tooltip>
                              <TooltipTrigger asChild>
                                <AlertTriangle className="h-3.5 w-3.5 text-[var(--yellow-600)] shrink-0 cursor-default" />
                              </TooltipTrigger>
                              <TooltipContent side="right">
                                Extraction remained incomplete after {c.retry_count ?? 5} attempts.
                              </TooltipContent>
                            </Tooltip>
                            <span>Quarantined</span>
                            {!isSeed && (
                            <div className="flex items-center gap-1 ml-auto">
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-6 px-2 text-xs gap-1 text-[var(--green-700)] hover:text-[var(--green-700)]"
                            disabled={quarantineActions.isCompletePending}
                            onClick={() => quarantineActions.onComplete(c.session_id)}
                          >
                            <CheckCircle className="h-3 w-3" />
                            Mark complete
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-6 px-2 text-xs gap-1"
                            disabled={quarantineActions.isExtendPending}
                            onClick={() => quarantineActions.onExtend(c.session_id)}
                          >
                            <RefreshCw className="h-3 w-3" />
                            Give more time
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-6 px-2 text-xs gap-1 text-destructive hover:text-destructive"
                            disabled={quarantineActions.isDeletePending}
                            onClick={() => quarantineActions.onDelete(c.session_id)}
                          >
                            <Trash2 className="h-3 w-3" />
                            Delete
                          </Button>
                            </div>
                            )}
                          </>
                        ) : null}
                      </div>
                    </td>}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

type ProcessGroup = {
  name: string;
  path: string[];
  cases: CaseOut[];
};

type ProcessNode = {
  key: string;
  label: string;
  cases: number;
  children: ProcessNode[];
  group?: ProcessGroup;
};

function buildProcessTree(groups: ProcessGroup[]): ProcessNode[] {
  type MutableNode = Omit<ProcessNode, "children"> & { children: Map<string, MutableNode> };
  const roots = new Map<string, MutableNode>();
  for (const group of groups) {
    let level = roots;
    group.path.forEach((label, index) => {
      const key = group.path.slice(0, index + 1).join(" → ");
      let node = level.get(label);
      if (!node) {
        node = { key, label, cases: 0, children: new Map() };
        level.set(label, node);
      }
      node.cases += group.cases.length;
      if (index === group.path.length - 1) node.group = group;
      level = node.children;
    });
  }
  const freeze = (nodes: Map<string, MutableNode>): ProcessNode[] =>
    [...nodes.values()].map((node) => ({
      key: node.key,
      label: node.label,
      cases: node.cases,
      group: node.group,
      children: freeze(node.children),
    }));
  return freeze(roots);
}

function HierarchyBranch({
  node,
  depth,
  openLeaves,
  setOpenLeaves,
  quarantineActions,
  showExtraction,
}: {
  node: ProcessNode;
  depth: number;
  openLeaves: Record<string, boolean>;
  setOpenLeaves: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
  quarantineActions: QuarantineActions;
  showExtraction: boolean;
}) {
  const [expanded, setExpanded] = useState(true);
  const isLeaf = !!node.group && node.children.length === 0;
  if (isLeaf && node.group) {
    return (
      <UseCaseGroup
        name={node.group.name}
        path={[node.label]}
        cases={node.group.cases}
        open={!!openLeaves[node.group.name]}
        onToggle={() => setOpenLeaves((state) => ({ ...state, [node.group!.name]: !state[node.group!.name] }))}
        quarantineActions={quarantineActions}
        showExtraction={showExtraction}
      />
    );
  }
  return (
    <section className={cn(depth === 0 ? "rounded-xl border bg-card overflow-hidden" : "border-l ml-6 pl-5")}>
      <button
        type="button"
        onClick={() => setExpanded((value) => !value)}
        className={cn("w-full flex items-center gap-3 text-left hover:bg-[var(--bg-subtle)]/40", depth === 0 ? "px-6 py-5" : "px-3 py-3")}
      >
        <ChevronRight className={cn("h-4 w-4 text-muted-foreground transition-transform", expanded && "rotate-90")} />
        <span className={cn("font-medium", depth === 0 ? "text-[22px]" : "text-[17px]")}>{node.label}</span>
        <span className="font-mono text-[11.5px] text-muted-foreground">
          {node.cases.toLocaleString()} {node.cases === 1 ? "run" : "runs"}
        </span>
      </button>
      {expanded && (
        <div className={cn("space-y-3", depth === 0 ? "border-t p-4" : "pb-3")}>
          {node.children.map((child) => (
            <HierarchyBranch
              key={child.key}
              node={child}
              depth={depth + 1}
              openLeaves={openLeaves}
              setOpenLeaves={setOpenLeaves}
              quarantineActions={quarantineActions}
              showExtraction={showExtraction}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-stretch gap-4">
      <div className="w-[3px] bg-[var(--lava-600)] rounded-sm" />
      <div>
        <div className="eyebrow-muted mb-1.5">{label}</div>
        <div
          style={{ fontFamily: "var(--font-serif)" }}
          className="text-[36px] leading-none tracking-[-0.015em]"
        >
          {value}
        </div>
      </div>
    </div>
  );
}

function CasesTree() {
  const { data: cases } = useListCasesSuspense({ params: { limit: 200 }, ...selector() });
  const { data: reviewCases } = useListReviewCasesSuspense({ params: { limit: 200 }, ...selector() });

  const queryClient = useQueryClient();
  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["/api/review"] });
    queryClient.invalidateQueries({ queryKey: countReviewCasesKey() });
    queryClient.invalidateQueries({ queryKey: ["/api/cases"] });
  };
  const deleteMutation = useDeleteReviewCase({ mutation: { onSuccess: invalidate } });
  const extendMutation = useExtendReviewCase({ mutation: { onSuccess: invalidate } });
  const completeMutation = useCompleteReviewCase({ mutation: { onSuccess: invalidate } });

  const quarantineActions: QuarantineActions = {
    onDelete: (sessionId) => deleteMutation.mutate({ params: { session_id: sessionId } }),
    onExtend: (sessionId) => extendMutation.mutate({ params: { session_id: sessionId } }),
    onComplete: (sessionId) => completeMutation.mutate({ params: { session_id: sessionId } }),
    isDeletePending: deleteMutation.isPending,
    isExtendPending: extendMutation.isPending,
    isCompletePending: completeMutation.isPending,
  };

  const [filter, setFilter] = useState<"all" | "quarantined">("all");
  const visibleCases = filter === "quarantined" ? reviewCases : cases;

  const grouped = useMemo(() => {
    const map = new Map<string, { path: string[]; cases: CaseOut[] }>();
    for (const c of visibleCases) {
      const path = c.process_path?.length ? c.process_path : [c.use_case_name || "Uncategorized"];
      const key = path.join(" → ");
      const group = map.get(key);
      if (group) group.cases.push(c);
      else map.set(key, { path, cases: [c] });
    }
    return [...map.entries()].map(
      ([name, group]) => ({
        name,
        path: group.path,
        cases: sortCasesByExtractedThenAgentRunDesc(group.cases),
      }),
    );
  }, [visibleCases]);

  const totalRuns = cases.length;

  const [open, setOpen] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(grouped.map((group) => [group.name, true])),
  );
  const [search, setSearch] = useState("");

  const filteredGrouped = useMemo(() => {
    const q = search.trim().toLowerCase();
    return grouped
      .map((group) => {
        let kept = group.cases;
        if (q) kept = kept.filter((c) =>
          (c.business_key || "").toLowerCase().includes(q)
          || (c.current_outcome || "").toLowerCase().includes(q)
          || (c.display_name || "").toLowerCase().includes(q)
          || group.name.toLowerCase().includes(q),
        );
        return { ...group, cases: kept };
      })
      .filter((group) => group.cases.length > 0);
  }, [grouped, filter, search]);
  const hierarchy = useMemo(() => buildProcessTree(filteredGrouped), [filteredGrouped]);

  return (
    <div className="flex flex-col gap-8">
      <header className="grid grid-cols-1 md:grid-cols-[1fr_auto] items-end gap-12">
        <div>
          <div className="eyebrow mb-3">DECISION LEDGER · {totalRuns.toLocaleString()} RUNS LOGGED</div>
        </div>
        <div className="flex gap-8 pb-1">
          <Stat label="DECISIONS LOGGED" value={totalRuns.toLocaleString()} />
        </div>
      </header>

      <div className="flex items-center gap-4 flex-wrap">
        <div className="eyebrow-muted">FILTER</div>
        <button className={cn("chip", filter === "all" && "chip-active")} onClick={() => setFilter("all")}>All cases</button>
        <button className={cn("chip", filter === "quarantined" && "chip-active")} onClick={() => setFilter("quarantined")}>Quarantined cases</button>
        <div className="ml-auto">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search process, business key, or outcome…"
              className="pl-9 h-9 w-[320px] rounded-md border bg-card text-[13px] outline-none focus:ring-2 focus:ring-[var(--lava-600)]/40"
            />
          </div>
        </div>
      </div>

      {filteredGrouped.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-16 text-center text-muted-foreground">
          <p className="text-sm">No cases match. Try a different filter or run an extraction.</p>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          {hierarchy.map((node) => (
            <HierarchyBranch
              key={node.key}
              node={node}
              depth={0}
              openLeaves={open}
              setOpenLeaves={setOpen}
              quarantineActions={quarantineActions}
              showExtraction={filter === "quarantined"}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function TreeSkeleton() {
  return (
    <div className="flex flex-col gap-8">
      <Skeleton className="h-12 w-[480px]" />
      <Skeleton className="h-4 w-[640px]" />
      <div className="flex flex-col gap-3">
        {Array.from({ length: 3 }).map((_, i) => (
          <Skeleton key={i} className="h-20 rounded-xl" />
        ))}
      </div>
    </div>
  );
}

function CasesListPage() {
  return (
    <TooltipProvider delayDuration={300}>
      <Suspense fallback={<TreeSkeleton />}>
        <CasesTree />
      </Suspense>
    </TooltipProvider>
  );
}
