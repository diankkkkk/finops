import { ExternalLink, Sparkles } from "lucide-react";
import { GENIE_SPACE_NAME, GENIE_SPACE_URL } from "@/lib/genie";
import { cn } from "@/lib/utils";

/**
 * Replaces in-app simulated chat when the app is in Live UC mode.
 * Sends the user directly into the real Genie space (same UC permissions).
 */
export function LiveGenieCta({
  title = "Ask Genie",
  description,
  compact = false,
  className,
}: {
  title?: string;
  description?: string;
  compact?: boolean;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-2xl border border-amber-500/30 bg-gradient-to-br from-amber-500/[0.07] to-sky-500/[0.05]",
        "shadow-sm",
        compact ? "p-3" : "p-4",
        className,
      )}
    >
      <div className="flex items-start gap-3">
        <span
          className={cn(
            "inline-flex shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-amber-500/25 to-sky-500/20 text-amber-700 ring-1 ring-amber-400/30 dark:text-amber-300",
            compact ? "h-8 w-8" : "h-10 w-10",
          )}
        >
          <Sparkles className={compact ? "h-4 w-4" : "h-5 w-5"} strokeWidth={2} />
        </span>
        <div className="min-w-0 flex-1">
          <h3
            className={cn(
              "font-display font-semibold tracking-tight text-foreground",
              compact ? "text-[13px]" : "text-sm",
            )}
          >
            {title}
          </h3>
          <p
            className={cn(
              "mt-1 text-muted-foreground leading-relaxed",
              compact ? "text-[11px]" : "text-[12px]",
            )}
          >
            {description ??
              "In Live UC mode, Genie chat is served by the real Databricks Genie space — scoped to the same gold tables, governed by Unity Catalog, with full audit lineage."}
          </p>
          <a
            href={GENIE_SPACE_URL}
            target="_blank"
            rel="noopener noreferrer"
            className={cn(
              "mt-3 inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-amber-600/80 to-sky-600/70 text-white shadow-sm hover:from-amber-500/90 hover:to-sky-500/80",
              compact ? "px-2.5 py-1 text-[11px]" : "px-3 py-1.5 text-xs font-medium",
            )}
          >
            Open {GENIE_SPACE_NAME} Genie space
            <ExternalLink className={compact ? "h-3 w-3" : "h-3.5 w-3.5"} />
          </a>
        </div>
      </div>
    </div>
  );
}
