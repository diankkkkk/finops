import { ChevronDown, UserCircle2 } from "lucide-react";
import { usePersona } from "@/lib/persona-context";
import { PERSONA_BY_ID, PERSONAS } from "@/lib/persona-types";
import { cn } from "@/lib/utils";

/**
 * Top-bar persona switcher for guided demo walkthroughs (not Databricks account identity).
 */
export function PersonaToggle({ className }: { className?: string }) {
  const { persona, setPersonaId, nextRequiredStage, skipGates } = usePersona();

  return (
    <div className={cn("flex items-center gap-2 shrink-0", className)}>
      <label className="hidden sm:flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-muted-foreground">
        <UserCircle2 className="h-3.5 w-3.5 opacity-70" aria-hidden />
        View as
      </label>
      <div className="relative">
        <select
          aria-label="Select demo persona"
          value={persona.id}
          onChange={(e) => setPersonaId(e.target.value as typeof persona.id)}
          className={cn(
            "appearance-none rounded-lg border border-border/80 bg-muted/40 py-1.5 pl-2.5 pr-8 text-xs font-medium",
            "text-foreground hover:bg-muted/70 focus:outline-none focus:ring-2 focus:ring-sky-500/30 max-w-[11rem] sm:max-w-[14rem] truncate",
          )}
        >
          {PERSONAS.map((p) => (
            <option key={p.id} value={p.id}>
              {p.label} · {p.displayName.split(" ")[0]}
            </option>
          ))}
        </select>
        <ChevronDown
          className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground"
          aria-hidden
        />
      </div>
      {!skipGates && nextRequiredStage && (
        <span
          className="hidden lg:inline text-[10px] text-muted-foreground max-w-[9rem] truncate"
          title="Strict approval order for this session"
        >
          Next:{" "}
          <span className="text-foreground/90">{PERSONA_BY_ID[nextRequiredStage].label}</span>
        </span>
      )}
    </div>
  );
}
