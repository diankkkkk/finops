import { Check, Lock, RefreshCw } from "lucide-react";
import { usePersona } from "@/lib/persona-context";
import { APPROVAL_STAGE_IDS, PERSONA_BY_ID } from "@/lib/persona-types";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function ApprovalPipelineBar() {
  const {
    persona,
    completedStages,
    nextRequiredStage,
    canActAsCurrentApprover,
    skipGates,
    setSkipGates,
    signOffNextStage,
    resetPipeline,
  } = usePersona();

  const cycleComplete = nextRequiredStage === null && completedStages.length >= APPROVAL_STAGE_IDS.length;

  return (
    <div className="rounded-lg border border-border/70 bg-muted/20 px-3 py-3 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[10px] uppercase tracking-wider text-muted-foreground">
          Interactive approval path
        </span>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1.5 text-[11px] text-muted-foreground cursor-pointer select-none">
            <input
              type="checkbox"
              checked={skipGates}
              onChange={(e) => setSkipGates(e.target.checked)}
              className="rounded border-border"
            />
            Skip order (free navigate)
          </label>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-7 text-[11px] gap-1 text-muted-foreground"
            onClick={resetPipeline}
          >
            <RefreshCw className="h-3 w-3" />
            Reset path
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5 items-center">
        {APPROVAL_STAGE_IDS.map((id, i) => {
          const done = completedStages.includes(id);
          const isCurrent = nextRequiredStage === id && !cycleComplete;
          const label = PERSONA_BY_ID[id].label;
          return (
            <span key={id} className="flex items-center gap-1">
              {i > 0 && (
                <span className="text-muted-foreground/50 text-[10px] px-0.5" aria-hidden>
                  →
                </span>
              )}
              <span
                className={cn(
                  "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium transition-colors",
                  done && "bg-emerald-500/20 text-emerald-800 dark:text-emerald-200",
                  !done && isCurrent && "bg-sky-500/20 text-sky-800 dark:text-sky-200 ring-1 ring-sky-400/40",
                  !done && !isCurrent && "bg-secondary text-muted-foreground",
                )}
              >
                {done && <Check className="h-3 w-3 shrink-0" strokeWidth={2.5} />}
                {label}
              </span>
            </span>
          );
        })}
      </div>

      {cycleComplete && (
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pt-0.5 border-t border-border/50">
          <p className="text-xs text-emerald-800 dark:text-emerald-200/90 flex flex-wrap items-center gap-2">
            <Check className="h-4 w-4 shrink-0" />
            All stages signed off — ready to lock for close.
          </p>
          <Button
            type="button"
            size="sm"
            onClick={resetPipeline}
            className="shrink-0 gap-1.5 bg-gradient-to-r from-brass to-amber-500 text-brass-foreground hover:from-brass/90 hover:to-amber-500/90"
          >
            <Lock className="h-3.5 w-3.5" />
            Lock cycle for close
          </Button>
        </div>
      )}

      {!cycleComplete && nextRequiredStage && (
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pt-0.5 border-t border-border/50">
          <p className="text-xs text-muted-foreground">
            {skipGates ? (
              <>Strict order is off — switch personas freely.</>
            ) : canActAsCurrentApprover && persona.id === nextRequiredStage ? (
              <>
                You are <strong className="text-foreground">{PERSONA_BY_ID[nextRequiredStage].label}</strong> —
                review the filtered drivers, then hand off.
              </>
            ) : (
              <>
                Waiting for{" "}
                <strong className="text-foreground">
                  {PERSONA_BY_ID[nextRequiredStage].label}
                </strong>{" "}
                ({PERSONA_BY_ID[nextRequiredStage].displayName}) or enable <em>Skip order</em>.
              </>
            )}
          </p>
          <Button
            type="button"
            size="sm"
            disabled={!skipGates && (!canActAsCurrentApprover || persona.id !== nextRequiredStage)}
            onClick={signOffNextStage}
            className="shrink-0 bg-gradient-to-r from-sky-600/90 to-teal-600/85 text-white hover:from-sky-500 hover:to-teal-500"
          >
            Sign off {PERSONA_BY_ID[nextRequiredStage].label} &amp; advance
          </Button>
        </div>
      )}
    </div>
  );
}
