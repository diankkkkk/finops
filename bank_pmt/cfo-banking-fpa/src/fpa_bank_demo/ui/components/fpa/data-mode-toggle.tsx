import { Database, FlaskConical } from "lucide-react";
import { useAppMode } from "@/lib/app-mode-context";
import { cn } from "@/lib/utils";

/**
 * Demo / Live UC toggle (Fix #32).
 * - DEMO  = backend forced to in-memory fixtures (fast, deterministic, AI canned)
 * - LIVE  = backend reads from Unity Catalog `fpa_demo_v2.gold.*` + FMAPI
 *
 * Persisted to localStorage. Sent on every API call as `X-FPA-Mode` header.
 */
export function DataModeToggle() {
  const { mode, setMode } = useAppMode();
  return (
    <div
      className="inline-flex items-center rounded-lg border border-input bg-background/80 p-0.5 shadow-sm"
      role="tablist"
      aria-label="Data source mode"
    >
      <button
        type="button"
        onClick={() => setMode("demo")}
        role="tab"
        aria-selected={mode === "demo"}
        className={cn(
          "flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors",
          mode === "demo"
            ? "bg-amber-500/15 text-amber-700 dark:text-amber-300 ring-1 ring-amber-500/30"
            : "text-muted-foreground hover:text-foreground",
        )}
        title="DEMO — in-memory fixtures, instant load, scripted AI"
      >
        <FlaskConical className="h-3.5 w-3.5" />
        Demo
      </button>
      <button
        type="button"
        onClick={() => setMode("live")}
        role="tab"
        aria-selected={mode === "live"}
        className={cn(
          "flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors",
          mode === "live"
            ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 ring-1 ring-emerald-500/30"
            : "text-muted-foreground hover:text-foreground",
        )}
        title="LIVE — reads fpa_demo_v2 from Unity Catalog + FMAPI claude-sonnet-4-5"
      >
        <Database className="h-3.5 w-3.5" />
        Live UC
      </button>
    </div>
  );
}
