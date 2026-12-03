import * as Dialog from "@radix-ui/react-dialog";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, Plus, ShieldCheck, Sparkles, Unlock } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { ApprovalPipelineBar } from "@/components/fpa/approval-pipeline-bar";
import { CfoOutreachPanel } from "@/components/fpa/cfo-outreach-panel";
import { ForecastOutputPanel } from "@/components/fpa/forecast-output-panel";
import { AffectedForecastsInline } from "@/components/fpa/affected-forecasts-inline";
import { kpisForAssumption } from "@/lib/model-routing";
import { AssumptionGenieDock } from "@/components/fpa/assumption-genie-dock";
import { AssetPillStrip } from "@/components/fpa/asset-pill";
import { useAppMode } from "@/lib/app-mode-context";
import { FpaShell } from "@/components/fpa/fpa-shell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  type Assumption,
  type AssumptionCategory,
  type AssumptionCreate,
  type ContributorTeam,
  fpaApi,
} from "@/lib/fpa-api";
import { formatAssumptionValue } from "@/lib/fpa-format";
import { usePersona } from "@/lib/persona-context";
import { PERSONA_BY_ID } from "@/lib/persona-types";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/assumptions")({
  component: AssumptionsPage,
});

const LOBS = [
  "All",
  "Credit Card",
  "Retail Banking",
  "Wholesale / Treasury",
] as const;

const TEAMS: ContributorTeam[] = [
  "Marketing",
  "Treasury",
  "Product",
  "FP&A",
  "Risk",
];

const CATEGORY_FILTERS: (AssumptionCategory | "All")[] = [
  "All",
  "Macro",
  "Treasury",
  "Portfolio",
  "Marketing",
  "Loss",
];

function AssumptionsPage() {
  const { mode: appMode } = useAppMode();
  const {
    persona,
    listCategory,
    canActAsCurrentApprover,
    skipGates,
    nextRequiredStage,
  } = usePersona();
  const [lob, setLob] = useState<string>("All");
  const [catFilter, setCatFilter] = useState<AssumptionCategory | "All">("All");
  const [lockFilter, setLockFilter] = useState<"all" | "open" | "locked">("all");
  const [dialogOpen, setDialogOpen] = useState(false);
  const qc = useQueryClient();

  // Slider-driven scenario state: assumption_id -> override value.
  const [overrides, setOverrides] = useState<Record<string, number>>({});
  // Live highlight state for the Forecast Output Panel:
  //  - `hoveredMetric` : metric_name of the assumption currently under the cursor (preview)
  //  - `activeMetric`  : metric_name of the card the user is actively interacting with — set
  //                       when a slider is moved, cleared when the user clicks outside the card.
  const [hoveredMetric, setHoveredMetric] = useState<string | null>(null);
  const [activeMetric, setActiveMetric] = useState<string | null>(null);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const recomputeMut = useMutation({
    mutationFn: (over: Record<string, number>) => fpaApi.recomputeForecast(over),
    onSuccess: (data) => {
      qc.setQueryData(["fpa", "forecast_outputs_scenario"], data);
    },
    onError: (e: Error) => toast.error(`Recompute failed: ${e.message}`),
  });

  const scheduleRecompute = useCallback(
    (next: Record<string, number>) => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
      debounceRef.current = setTimeout(() => {
        if (Object.keys(next).length === 0) {
          qc.removeQueries({ queryKey: ["fpa", "forecast_outputs_scenario"] });
          return;
        }
        recomputeMut.mutate(next);
      }, 300);
    },
    [qc, recomputeMut],
  );

  const handleSliderChange = useCallback(
    (id: string, value: number, baseline: number, metricName?: string) => {
      setOverrides((prev) => {
        const next = { ...prev };
        // If user dragged back to (near) baseline, drop the override entry.
        if (Math.abs(value - baseline) < Math.max(Math.abs(baseline) * 0.001, 1e-6)) {
          delete next[id];
        } else {
          next[id] = value;
        }
        scheduleRecompute(next);
        return next;
      });
      // Moving a slider marks this card as the active driver — its KPIs stay
      // highlighted (and its inline panel stays visible) until the user clicks
      // outside the card.
      if (metricName) setActiveMetric(metricName);
    },
    [scheduleRecompute],
  );

  const resetScenario = useCallback(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    setOverrides({});
    setActiveMetric(null);
    qc.removeQueries({ queryKey: ["fpa", "forecast_outputs_scenario"] });
  }, [qc]);

  useEffect(() => {
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, []);

  const scenarioActive = Object.keys(overrides).length > 0;

  useEffect(() => {
    if (listCategory === undefined) {
      setCatFilter("All");
    } else {
      setCatFilter(listCategory);
    }
  }, [persona.id, listCategory]);

  const listParams = useMemo(() => {
    const locked =
      lockFilter === "all" ? undefined : lockFilter === "locked" ? true : false;
    const base = lob === "All" ? {} : { lob };
    return {
      ...base,
      locked,
      category:
        catFilter === "All"
          ? undefined
          : (catFilter as AssumptionCategory),
    };
  }, [lob, lockFilter, catFilter]);

  const assumptions = useQuery({
    queryKey: ["fpa", "assumptions", listParams],
    queryFn: () => fpaApi.listAssumptions(listParams),
  });

  const lockMut = useMutation({
    mutationFn: ({ id, actor }: { id: string; actor: string }) =>
      fpaApi.lockAssumption(id, actor),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["fpa"] });
      toast.success("Assumption locked for reporting.");
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const unlockMut = useMutation({
    mutationFn: (id: string) => fpaApi.unlockAssumption(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["fpa"] });
      toast.success("Lock removed — assumption can be revised.");
    },
    onError: (e: Error) => toast.error(e.message),
  });

  return (
    <FpaShell active="assumptions">
      <div className="space-y-6">
        <header className="space-y-3 max-w-3xl">
          <h1 className="font-display text-3xl font-semibold tracking-tight">
            Assumption workspace
          </h1>
          <p className="text-sm text-muted-foreground">
            Review drivers by category (Macro → Treasury; Portfolio; <strong className="text-foreground font-medium">Marketing</strong> roll-up;
            Loss). Channel-level marketing detail lives on{" "}
            <Link to="/channels" className="text-brass-mid hover:underline font-medium">
              Channels
            </Link>
            . <strong className="text-foreground font-medium">Forecast outputs</strong> refresh as assumptions change.
          </p>
          <p className="text-xs text-muted-foreground">
            Viewing as <strong className="text-foreground font-medium">{persona.displayName}</strong> —{" "}
            {persona.title}. {persona.role}.
          </p>
          <ApprovalPipelineBar />
        </header>

        {!skipGates && !canActAsCurrentApprover && nextRequiredStage && (
          <div
            className="rounded-lg border border-amber-500/35 bg-amber-500/10 px-3 py-2 text-sm text-amber-800 dark:text-amber-100/95"
            role="status"
          >
            <span className="font-medium">Read-only for this persona right now.</span> The active approver is{" "}
            <strong>{PERSONA_BY_ID[nextRequiredStage].label}</strong> (
            {PERSONA_BY_ID[nextRequiredStage].displayName}) — or enable <em>Skip order</em> on the path above.
          </div>
        )}

        <div className="flex flex-wrap gap-2 justify-between items-start">
          <div className="flex flex-wrap gap-2 items-center">
            <span className="text-xs text-muted-foreground">Category</span>
            <div className="flex flex-wrap gap-1 rounded-lg border border-input p-0.5">
              {CATEGORY_FILTERS.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setCatFilter(c)}
                  className={cn(
                    "rounded-md px-2.5 py-1 text-xs font-medium",
                    catFilter === c
                      ? "bg-secondary text-secondary-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>
          <Button
            onClick={() => setDialogOpen(true)}
            disabled={!canActAsCurrentApprover}
            className="bg-brass text-brass-foreground hover:bg-brass/90"
            title={!canActAsCurrentApprover ? "Enable Skip order or become the active approver" : undefined}
          >
            <Plus className="h-4 w-4" />
            New assumption
          </Button>
        </div>

        <div className="flex flex-wrap gap-3 items-center">
          <select
            className="h-9 rounded-md border border-input bg-background px-2 text-sm"
            value={lob}
            onChange={(e) => setLob(e.target.value)}
          >
            {LOBS.map((x) => (
              <option key={x} value={x}>
                {x === "All" ? "All lines of business" : x}
              </option>
            ))}
          </select>
          <div className="flex rounded-lg border border-input p-0.5">
            {(["all", "open", "locked"] as const).map((k) => (
              <button
                key={k}
                type="button"
                onClick={() => setLockFilter(k)}
                className={cn(
                  "rounded-md px-3 py-1.5 text-xs font-medium capitalize",
                  lockFilter === k
                    ? "bg-secondary text-secondary-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {k}
              </button>
            ))}
          </div>
        </div>

        <div className="grid gap-8 xl:grid-cols-[minmax(280px,340px)_1fr] xl:gap-10 items-stretch">
          <div className="space-y-4">
            <AssetPillStrip section="assumptions.forecast_outputs" />
            <ForecastOutputPanel
              scenarioActive={scenarioActive}
              overrideCount={Object.keys(overrides).length}
              onResetScenario={resetScenario}
              hoveredKpis={kpisForAssumption(hoveredMetric)}
              activeKpis={kpisForAssumption(activeMetric)}
            />
          </div>

          <div className="space-y-4 min-w-0">
            {persona.id === "cfo" && <CfoOutreachPanel />}
            {assumptions.isLoading && (
              <p className="text-muted-foreground">Loading assumptions…</p>
            )}
            {assumptions.isError && (
              <p className="text-destructive">Failed to load assumptions.</p>
            )}
            <ul className="grid gap-4">
              {assumptions.data?.map((a) => (
                <AssumptionCard
                  key={a.id}
                  a={a}
                  onLock={(actor) => lockMut.mutate({ id: a.id, actor })}
                  onUnlock={() => unlockMut.mutate(a.id)}
                  locking={lockMut.isPending}
                  overrideValue={overrides[a.id]}
                  onHoverChange={setHoveredMetric}
                  isActiveCard={activeMetric === a.metric_name}
                  onCardActivate={() => setActiveMetric(a.metric_name)}
                  onCardDeactivate={() => setActiveMetric((cur) => (cur === a.metric_name ? null : cur))}
                  onSliderChange={handleSliderChange}
                />
              ))}
            </ul>
          </div>
        </div>

        <CreateDialog open={dialogOpen} onOpenChange={setDialogOpen} />
      </div>
      <AssumptionGenieDock />
    </FpaShell>
  );
}

type AiRec = {
  why_vs_plan?: string;
  action: string;
  urgency?: "low" | "medium" | "high";
  reasoning?: string;
  model?: string;
  latency_ms?: number;
  source?: "fmapi" | "fmapi_raw" | "fallback";
};

function AssumptionCard({
  a,
  onLock,
  onUnlock,
  locking,
  overrideValue,
  onSliderChange,
  onHoverChange,
  isActiveCard = false,
  onCardActivate,
  onCardDeactivate,
}: {
  a: Assumption;
  onLock: (actor: string) => void;
  onUnlock: () => void;
  locking: boolean;
  overrideValue: number | undefined;
  onSliderChange: (id: string, value: number, baseline: number, metricName?: string) => void;
  onHoverChange?: (metricName: string | null) => void;
  /** True when this card is the active driver — its inline forecast panel is visible. */
  isActiveCard?: boolean;
  /** Called when the user starts interacting with this card (e.g. moves its slider). */
  onCardActivate?: () => void;
  /** Called when the user clicks outside this card. */
  onCardDeactivate?: () => void;
}) {
  const { persona, canActAsCurrentApprover } = usePersona();
  const { mode: appMode } = useAppMode();
  const [actor, setActor] = useState(persona.defaultActor);
  const cardRef = useRef<HTMLLIElement | null>(null);

  // Click-outside: once this card is active, listening for mousedowns elsewhere
  // collapses it. Clicks inside the card (including its inline forecast panel)
  // do not deactivate.
  useEffect(() => {
    if (!isActiveCard) return;
    const onMouseDown = (e: MouseEvent) => {
      const el = cardRef.current;
      if (el && e.target instanceof Node && !el.contains(e.target)) {
        onCardDeactivate?.();
      }
    };
    document.addEventListener("mousedown", onMouseDown);
    return () => document.removeEventListener("mousedown", onMouseDown);
  }, [isActiveCard, onCardDeactivate]);

  // Live UC: fire FMAPI recommend-action endpoint per assumption (cached per-id).
  // Result carries both why_vs_plan and action so we can overlay both card slots
  // with LLM-generated text. Falls back silently to the seed strings on failure.
  const aiRec = useQuery<AiRec>({
    queryKey: ["fpa", "ai", "recommend-action", a.id],
    queryFn: async () => {
      const res = await fetch(`/api/fpa/ai/recommend-action/${a.id}`, {
        method: "POST",
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return (await res.json()) as AiRec;
    },
    enabled: appMode === "live",
    staleTime: 10 * 60 * 1000,
    refetchOnWindowFocus: false,
  });
  const llmWhy = aiRec.data?.source === "fmapi" || aiRec.data?.source === "fmapi_raw"
    ? aiRec.data?.why_vs_plan?.trim()
    : "";
  const llmAction = aiRec.data?.source === "fmapi" || aiRec.data?.source === "fmapi_raw"
    ? aiRec.data?.action?.trim()
    : "";
  const llmLoading = appMode === "live" && aiRec.isLoading;

  useEffect(() => {
    setActor(persona.defaultActor);
  }, [persona.id, persona.defaultActor]);

  const actionsLocked = !canActAsCurrentApprover;
  const lockCta =
    persona.id === "cfo" ? "Lock for close" : "Certify driver";

  // Slider bounds: ±30% around baseline. Step picked from baseline magnitude.
  const baseline = a.value_num;
  const sliderMin = baseline >= 0 ? baseline * 0.7 : baseline * 1.3;
  const sliderMax = baseline >= 0 ? baseline * 1.3 : baseline * 0.7;
  const sliderStep = (() => {
    const range = Math.abs(sliderMax - sliderMin);
    if (range >= 1_000_000) return Math.max(range / 200, 1);
    if (range >= 1_000) return Math.max(range / 200, 1);
    if (range >= 10) return 0.05;
    return 0.01;
  })();
  const currentValue = overrideValue !== undefined ? overrideValue : baseline;
  const overrideActive = overrideValue !== undefined;

  const showCompare =
    a.plan_value_num !== null && a.plan_value_num !== undefined;

  return (
    <li
      ref={cardRef}
      className={cn(
        "rounded-xl border bg-card/50 p-5 shadow-md ring-1 transition-colors",
        isActiveCard
          ? "border-sky-500/60 ring-sky-500/30 bg-sky-500/[0.04]"
          : "border-border/90 ring-white/[0.04] dark:ring-white/[0.06]",
      )}
      onMouseEnter={() => onHoverChange?.(a.metric_name)}
      onMouseLeave={() => onHoverChange?.(null)}
    >
      <div className="flex flex-col gap-4 lg:flex-row lg:justify-between">
        <div className="space-y-3 max-w-3xl min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium">{a.lob}</span>
            <span className="rounded-full border border-brass/40 bg-brass/10 px-2 py-0.5 text-[11px] font-medium text-brass-mid">
              {a.category}
            </span>
            <span className="text-xs text-muted-foreground">{a.period_label}</span>
            {a.locked ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-brass/40 bg-brass/10 px-2 py-0.5 text-xs font-medium text-brass-mid">
                <Lock className="h-3 w-3" /> Locked
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-dashed border-muted-foreground/40 px-2 py-0.5 text-xs text-muted-foreground">
                <Unlock className="h-3 w-3" /> Open
              </span>
            )}
            {overrideActive && (
              <span className="inline-flex items-center gap-1 rounded-full border border-sky-500/40 bg-sky-500/10 px-2 py-0.5 text-[11px] font-medium text-sky-700 dark:text-sky-200">
                Scenario override
              </span>
            )}
          </div>
          <h2 className="font-display text-lg font-semibold leading-snug">{a.metric_name}</h2>
          <p className="font-display text-2xl font-semibold tabular-nums text-brass-mid">
            {formatAssumptionValue(currentValue, a.unit)}
            {overrideActive && (
              <span className="ml-2 text-xs font-normal text-muted-foreground">
                (baseline {formatAssumptionValue(baseline, a.unit)})
              </span>
            )}
          </p>

          {/* Inline scenario slider — drives /fpa/forecast/recompute */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-[11px] text-muted-foreground">
              <span>Scenario slider (±30% of baseline)</span>
              {overrideActive && (
                <button
                  type="button"
                  onClick={() => onSliderChange(a.id, baseline, baseline, a.metric_name)}
                  className="text-sky-700 dark:text-sky-300 hover:underline"
                >
                  Reset this driver
                </button>
              )}
            </div>
            <input
              type="range"
              min={sliderMin}
              max={sliderMax}
              step={sliderStep}
              value={currentValue}
              onChange={(e) => {
                onCardActivate?.();
                onSliderChange(a.id, parseFloat(e.target.value), baseline, a.metric_name);
              }}
              className="w-full h-2 appearance-none rounded-full bg-muted accent-sky-400 cursor-pointer disabled:opacity-50"
              disabled={a.locked}
              aria-label={`Adjust ${a.metric_name}`}
            />
            <div className="flex justify-between text-[10px] text-muted-foreground tabular-nums">
              <span>{formatAssumptionValue(sliderMin, a.unit)}</span>
              <span>{formatAssumptionValue(sliderMax, a.unit)}</span>
            </div>
          </div>

          {showCompare && (
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] tabular-nums text-muted-foreground border-l-2 border-border/60 pl-3">
              <span>
                <span className="text-muted-foreground/70">Plan:</span>{" "}
                <span className="text-foreground/90">
                  {formatAssumptionValue(a.plan_value_num as number, a.unit)}
                </span>
              </span>
              {a.forecast_value_num !== null && a.forecast_value_num !== undefined && (
                <span>
                  <span className="text-muted-foreground/70">Fcst:</span>{" "}
                  <span className="text-sky-800 dark:text-sky-200/90">
                    {formatAssumptionValue(a.forecast_value_num, a.unit)}
                  </span>
                </span>
              )}
              <span>
                <span className="text-muted-foreground/70">Now:</span>{" "}
                <span className="text-brass-mid">
                  {formatAssumptionValue(currentValue, a.unit)}
                </span>
              </span>
            </div>
          )}

          <div className="space-y-1 text-sm">
            <p>
              <span className="text-muted-foreground">Submitted by </span>
              <span className="font-medium">{a.submitted_by}</span>
              <span className="text-muted-foreground"> · {a.contributor_team}</span>
            </p>
            <p className="text-muted-foreground leading-relaxed">{a.rationale}</p>
            {(llmWhy || a.variance_why_plan) && (
              <p className="text-[11px] text-sky-800 dark:text-sky-200/85 leading-relaxed border-l-2 border-sky-500/40 pl-2">
                <span className="font-medium uppercase tracking-wide text-sky-700 dark:text-sky-300/90 mr-1">Why vs plan:</span>
                {llmWhy || a.variance_why_plan}
                {appMode === "live" && llmWhy && (
                  <span className="ml-1 inline-flex items-center rounded-sm border border-fuchsia-500/30 bg-fuchsia-500/[0.08] px-1 text-[9px] font-mono text-fuchsia-700 dark:text-fuchsia-300" title="LLM-generated via FMAPI claude-sonnet-4-5">
                    via FMAPI
                  </span>
                )}
                {appMode === "live" && llmLoading && (
                  <span className="ml-1 text-[9px] italic text-muted-foreground">(generating…)</span>
                )}
              </p>
            )}
          </div>
          {(llmAction || a.ai_recommended_action) && (
            <div className="rounded-lg border border-brass/30 bg-brass/10 px-3 py-2.5 flex items-start gap-2">
              <Sparkles className="h-4 w-4 mt-0.5 shrink-0 text-brass-mid" />
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-brass-mid">
                    AI recommended action
                  </p>
                  {appMode === "live" && llmAction && (
                    <span className="inline-flex items-center rounded-sm border border-fuchsia-500/30 bg-fuchsia-500/[0.08] px-1 text-[9px] font-mono text-fuchsia-700 dark:text-fuchsia-300" title={`LLM-generated via FMAPI ${aiRec.data?.model ?? ""} (${aiRec.data?.latency_ms ?? 0}ms)`}>
                      via FMAPI
                    </span>
                  )}
                  {appMode === "live" && llmLoading && (
                    <span className="text-[9px] italic text-muted-foreground">(generating…)</span>
                  )}
                </div>
                <p className="mt-1 text-sm text-foreground/90 leading-relaxed">
                  {llmAction || a.ai_recommended_action}
                </p>
              </div>
            </div>
          )}
          {a.locked && a.locked_at && (
            <p className="text-xs text-muted-foreground">
              Locked{" "}
              {new Date(a.locked_at).toLocaleString("en-US", {
                month: "short",
                day: "numeric",
                year: "numeric",
                hour: "2-digit",
                minute: "2-digit",
                timeZone: "UTC",
              })}{" "}
              UTC
              {a.locked_by ? ` · ${a.locked_by}` : ""}
            </p>
          )}
          <p className="text-xs text-muted-foreground">
            Logged{" "}
            {new Date(a.submitted_at).toLocaleString("en-US", {
              month: "short",
              day: "numeric",
              year: "numeric",
              hour: "2-digit",
              minute: "2-digit",
              timeZone: "UTC",
            })}{" "}
            UTC
          </p>
        </div>

        <div className="flex flex-col gap-3 lg:w-72 shrink-0">
          {actionsLocked && (
            <p className="text-[11px] text-amber-800 dark:text-amber-200/85 rounded-md border border-amber-500/25 bg-amber-500/10 px-2 py-1.5">
              Approval path is with another role — enable <strong className="font-medium">Skip order</strong> to act here.
            </p>
          )}
          {!a.locked ? (
            <>
              <Label htmlFor={`actor-${a.id}`} className="text-xs text-muted-foreground">
                Sign as
              </Label>
              <Input
                id={`actor-${a.id}`}
                value={actor}
                onChange={(e) => setActor(e.target.value)}
                disabled={actionsLocked}
              />
              <Button
                type="button"
                variant="secondary"
                disabled={locking || actionsLocked}
                onClick={() => onLock(actor)}
                className="gap-2"
              >
                <ShieldCheck className="h-4 w-4" />
                {lockCta}
              </Button>
            </>
          ) : (
            <Button
              type="button"
              variant="outline"
              onClick={onUnlock}
              disabled={actionsLocked}
            >
              <Unlock className="h-4 w-4" />
              Unlock for revision
            </Button>
          )}
        </div>
      </div>
      {isActiveCard && (
        <div className="mt-4 pt-4 border-t border-border/60">
          <AffectedForecastsInline metricName={a.metric_name} scenarioActive={overrideActive} />
        </div>
      )}
    </li>
  );
}

function CreateDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
}) {
  const qc = useQueryClient();
  const [form, setForm] = useState<AssumptionCreate>({
    lob: "Credit Card",
    metric_name: "",
    category: "Portfolio",
    period_label: "FY2026 Q4",
    value_num: 0,
    unit: "USD",
    rationale: "",
    submitted_by: "",
    contributor_team: "FP&A",
  });

  const mut = useMutation({
    mutationFn: () => fpaApi.createAssumption(form),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["fpa"] });
      toast.success("Assumption recorded.");
      onOpenChange(false);
      setForm((f) => ({
        ...f,
        metric_name: "",
        rationale: "",
        value_num: 0,
      }));
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const cats: AssumptionCategory[] = ["Macro", "Treasury", "Portfolio", "Marketing", "Loss"];

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 data-[state=open]:animate-in fade-in-0" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[calc(100%-2rem)] max-w-lg max-h-[90vh] overflow-y-auto -translate-x-1/2 -translate-y-1/2 rounded-xl border border-border bg-background p-6 shadow-lg duration-200 data-[state=open]:animate-in fade-in-0 zoom-in-95">
          <Dialog.Title className="font-display text-lg font-semibold">
            Log a forecast assumption
          </Dialog.Title>
          <Dialog.Description className="mt-1 text-sm text-muted-foreground">
            Choose category (Macro, Treasury, Portfolio, Marketing, Loss), line of business, and values.
          </Dialog.Description>
          <div className="mt-6 grid gap-4">
            <div className="grid gap-2">
              <Label>Category</Label>
              <select
                className="h-9 rounded-md border border-input bg-background px-2 text-sm"
                value={form.category}
                onChange={(e) =>
                  setForm({ ...form, category: e.target.value as AssumptionCategory })
                }
              >
                {cats.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid gap-2">
              <Label>Line of business</Label>
              <select
                className="h-9 rounded-md border border-input bg-background px-2 text-sm"
                value={form.lob}
                onChange={(e) => setForm({ ...form, lob: e.target.value })}
              >
                {LOBS.filter((x) => x !== "All").map((x) => (
                  <option key={x} value={x}>
                    {x}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid gap-2">
              <Label htmlFor="metric">Metric</Label>
              <Input
                id="metric"
                value={form.metric_name}
                onChange={(e) => setForm({ ...form, metric_name: e.target.value })}
                placeholder="e.g. FTP pool rate"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="grid gap-2">
                <Label htmlFor="period">Period</Label>
                <Input
                  id="period"
                  value={form.period_label}
                  onChange={(e) => setForm({ ...form, period_label: e.target.value })}
                />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="unit">Unit</Label>
                <Input
                  id="unit"
                  value={form.unit}
                  onChange={(e) => setForm({ ...form, unit: e.target.value })}
                  placeholder="USD, %, beta…"
                />
              </div>
            </div>
            <div className="grid gap-2">
              <Label htmlFor="value">Value</Label>
              <Input
                id="value"
                type="number"
                step="any"
                value={form.value_num || ""}
                onChange={(e) =>
                  setForm({ ...form, value_num: parseFloat(e.target.value) || 0 })
                }
              />
            </div>
            <div className="grid gap-2">
              <Label>Contributor team</Label>
              <select
                className="h-9 rounded-md border border-input bg-background px-2 text-sm"
                value={form.contributor_team}
                onChange={(e) =>
                  setForm({
                    ...form,
                    contributor_team: e.target.value as ContributorTeam,
                  })
                }
              >
                {TEAMS.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid gap-2">
              <Label htmlFor="author">Your name & title</Label>
              <Input
                id="author"
                value={form.submitted_by}
                onChange={(e) => setForm({ ...form, submitted_by: e.target.value })}
                placeholder="Alex Morgan — Director, FP&A"
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="why">Rationale</Label>
              <Textarea
                id="why"
                value={form.rationale}
                onChange={(e) => setForm({ ...form, rationale: e.target.value })}
                placeholder="Why this number for the plan…"
              />
            </div>
          </div>
          <div className="mt-6 flex justify-end gap-2">
            <Button variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button
              className="bg-brass text-brass-foreground hover:bg-brass/90"
              disabled={
                mut.isPending ||
                !form.metric_name.trim() ||
                !form.submitted_by.trim() ||
                !form.rationale.trim()
              }
              onClick={() => mut.mutate()}
            >
              Save assumption
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
