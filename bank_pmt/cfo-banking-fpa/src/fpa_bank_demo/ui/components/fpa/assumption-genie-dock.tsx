import { MessageCircle, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { SimulatedGenieBrief, type GeniePrompt } from "@/components/fpa/simulated-genie-brief";
import { LiveGenieChat } from "@/components/fpa/live-genie-chat";
import { useAppMode } from "@/lib/app-mode-context";
import { cn } from "@/lib/utils";

const ASSUMPTION_PROMPTS: GeniePrompt[] = [
  {
    id: "a1",
    text: "Which assumptions are still unlocked? List them by category and contributor team.",
    preview:
      "Portfolio (Spend per active account, Activation rate), Treasury (Deposit beta), Marketing (Total new accounts) remain unlocked.",
  },
  {
    id: "a2",
    text: "From the key assumption bridge, show every metric with its assumed vs actual value and Net Income impact.",
    preview:
      "FTP pool: assumed 4.85% / actual 4.92% / NI impact −$2.1M; Holiday spend velocity: assumed 5.0% / actual 3.1% / NI impact −$3.4M.",
  },
  {
    id: "a3",
    text: "List all Macro-category assumptions with their current value, unit, and locked status.",
    preview:
      "Unemployment 4.1% (locked), GDP growth 2.4% (locked), Fed Funds 5.25% (open), HPI +1.8% (locked), CPI 2.6% (locked).",
  },
];

/** Floating chat FAB for the Assumption Workspace — mirrors PerformanceGenieDock / ChannelGenieDock. */
export function AssumptionGenieDock() {
  const { mode } = useAppMode();
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const close = useCallback(() => setOpen(false), []);

  useEffect(() => setMounted(true), []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, close]);

  if (!mounted || typeof document === "undefined") {
    return null;
  }

  const isLive = mode === "live";

  return createPortal(
    <>
      {open && (
        <button
          type="button"
          className="fixed inset-0 z-[99998] cursor-default bg-black/35 backdrop-blur-[1px] sm:bg-black/25"
          aria-label="Dismiss chat"
          onClick={close}
        />
      )}

      <div className="pointer-events-none fixed bottom-4 right-4 z-[99999] flex flex-col items-end gap-3 sm:bottom-6 sm:right-6">
        {open && (
          <div
            id="assumption-genie-panel"
            className={cn(
              "pointer-events-auto flex max-h-[min(72vh,560px)] w-[min(100vw-2rem,26rem)] flex-col overflow-hidden rounded-2xl border border-border/90",
              "bg-background/95 shadow-2xl ring-1 ring-white/10 backdrop-blur-md dark:bg-background/98",
            )}
            role="dialog"
            aria-modal="true"
            aria-label="Committee & Genie discussion"
          >
            <div
              className={cn(
                "flex shrink-0 items-center justify-between gap-2 border-b border-border/60 px-3 py-2.5",
                isLive ? "bg-amber-500/[0.08]" : "bg-muted/40",
              )}
            >
              <div className="flex min-w-0 items-center gap-2">
                <span
                  className={cn(
                    "flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-white shadow-md ring-2 ring-background",
                    isLive
                      ? "bg-gradient-to-br from-amber-600 to-sky-600"
                      : "bg-gradient-to-br from-sky-600 to-teal-600",
                  )}
                >
                  <MessageCircle className="h-5 w-5" strokeWidth={2.25} aria-hidden />
                </span>
                <div className="min-w-0">
                  <p className="font-display text-sm font-semibold leading-tight">
                    {isLive ? "Genie · live" : "Committee & Genie discussion"}
                  </p>
                  <p className="truncate text-[10px] text-muted-foreground">Enter to send</p>
                </div>
              </div>
              <button
                type="button"
                onClick={close}
                className="shrink-0 rounded-lg p-2 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                aria-label="Close chat"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto">
              {isLive ? (
                <LiveGenieChat
                  embedded
                  title="Committee & Genie discussion"
                  prompts={ASSUMPTION_PROMPTS.map((p) => ({ id: p.id, text: p.text }))}
                />
              ) : (
                <SimulatedGenieBrief
                  embedded
                  title="Committee & Genie discussion"
                  prompts={ASSUMPTION_PROMPTS}
                />
              )}
            </div>
          </div>
        )}

        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className={cn(
            "pointer-events-auto flex h-14 w-14 shrink-0 items-center justify-center rounded-full text-white shadow-xl transition-transform hover:scale-[1.03] active:scale-[0.98]",
            isLive
              ? "bg-gradient-to-br from-amber-600 to-sky-600 hover:from-amber-500 hover:to-sky-500"
              : "bg-gradient-to-br from-sky-600 to-teal-600 hover:from-sky-500 hover:to-teal-500",
            "ring-4 ring-background ring-offset-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-400 focus-visible:ring-offset-2 focus-visible:ring-offset-background",
            "border border-white/25",
          )}
          aria-expanded={open}
          aria-controls={open ? "assumption-genie-panel" : undefined}
          aria-label={open ? "Close Committee & Genie discussion" : "Open Committee & Genie discussion"}
        >
          {open ? (
            <X className="h-7 w-7" strokeWidth={2.25} aria-hidden />
          ) : (
            <MessageCircle className="h-7 w-7" strokeWidth={2.25} aria-hidden />
          )}
        </button>
      </div>
    </>,
    document.body,
  );
}
