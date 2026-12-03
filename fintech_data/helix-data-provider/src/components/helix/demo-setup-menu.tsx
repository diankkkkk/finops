"use client";

import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { Check, Settings, RotateCcw, Palette, Sparkles } from "lucide-react";
import { usePersona } from "@/components/helix/persona-context";
import { useBrand } from "@/components/helix/brand-context";
import { PERSONAS, personaInitials, DEFAULT_PERSONA_ID } from "@/lib/personas";
import { BRAND_PRESETS, presetForAccent } from "@/lib/brand";
import {
  firePrebake,
  fixtureCount,
  refreshAllCanonical,
} from "@/lib/agent-fixtures";

/**
 * Topbar gear — *presenter* controls. Lets the person running the demo:
 * - switch which fake subscriber is "logged in" (drives Account avatar + filters across the app)
 * - reset demo state (placeholder for future)
 *
 * Deliberately separate from the Account avatar so the demo narrative stays
 * clean: this menu represents knobs the presenter twiddles; the Account menu
 * represents what the persona actually sees.
 */
export function DemoSetupMenu() {
  const { persona, setPersonaId } = usePersona();
  const { brand, update: updateBrand, reset: resetBrand } = useBrand();
  const pathname = usePathname() ?? "/";
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  /** Live count of cached AI agent responses — refreshed each time the
   *  menu opens, and during/after a refresh action. */
  const [cachedCount, setCachedCount] = useState(0);
  /** Which refresh is currently in flight: "page" (current route only),
   *  "all" (canonical matrix), or null (idle). */
  const [refreshing, setRefreshing] = useState<null | "page" | "all">(null);
  /** Progress label during "Refresh all" — e.g. "3 of 7 — /markets". */
  const [progress, setProgress] = useState<string>("");

  const activePreset = presetForAccent(brand.accent);

  useEffect(() => {
    if (open) setCachedCount(fixtureCount());
  }, [open]);

  // Refresh JUST the current route. Every mounted AppAgentCard catches
  // the prebake event, force-regenerates, and writes back to the cache.
  // Latency: roughly N tiles × ~3s, since the cards stagger their fetches.
  const handleRefreshPage = () => {
    setRefreshing("page");
    // Fire UNSCOPED — the only mounted AppAgentCards are on the current page,
    // so every live tile force-regenerates and visibly re-streams (same as the
    // per-card refresh button). Passing a pathname here risked the card guard
    // (detail.pathname !== card prop) silently skipping everything when
    // usePathname() didn't match the card's pathname prop exactly.
    firePrebake();
    window.setTimeout(() => {
      setCachedCount(fixtureCount());
      setRefreshing(null);
    }, 22_000);
  };

  // Refresh the canonical demo matrix — walks every meaningful page in
  // a hidden iframe, fires prebake into each, captures the results.
  // Takes ~3 minutes end-to-end (7 pages × ~30s each). Reports
  // progress through the menu UI so the demoer knows where it is.
  const handleRefreshAll = async () => {
    setRefreshing("all");
    setProgress("Starting…");
    try {
      await refreshAllCanonical((i, total, path) => {
        if (i >= total) {
          setProgress("Done");
        } else {
          setProgress(`${i + 1} of ${total} — ${path}`);
        }
        setCachedCount(fixtureCount());
      });
    } finally {
      setCachedCount(fixtureCount());
      setRefreshing(null);
      // Clear the progress label after a short beat so the menu reads clean.
      window.setTimeout(() => setProgress(""), 1500);
    }
  };

  const pickPreset = (presetId: string) => {
    const preset = BRAND_PRESETS.find((p) => p.id === presetId);
    if (!preset) return;
    updateBrand({ accent: preset.accent, deep: preset.deep });
  };

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("mousedown", onDown);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", onDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const handlePick = (id: string) => {
    setPersonaId(id);
    setOpen(false);
  };

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label="Demo setup"
        aria-haspopup="menu"
        aria-expanded={open}
        className="h-9 w-9 inline-flex items-center justify-center rounded-full hover:bg-white/10 transition-colors"
        title="Demo setup — presenter controls"
      >
        <Settings className="h-5 w-5" />
      </button>

      {open && (
        <div
          role="menu"
          className="absolute right-0 top-full mt-2 w-[22rem] bg-white border border-slate-200 rounded-md shadow-lg z-30 overflow-hidden text-slate-900 max-h-[80vh] overflow-y-auto"
        >
          <div className="px-4 pt-3 pb-2 border-b border-slate-100">
            <div className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-slate-500">
              Demo Setup
            </div>
            <div className="text-[11.5px] text-slate-500 mt-0.5 leading-relaxed">
              Presenter-only controls. Reskin the app for the room you&apos;re in, configure agents, and reset state. Persona switching lives under the avatar menu in the topbar.
            </div>
          </div>

          {/* Brand — name + accent color. Live updates the topbar + wordmark. */}
          <div className="px-3 py-2">
            <div className="flex items-center justify-between mb-1.5 px-1">
              <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 inline-flex items-center gap-1.5">
                <Palette className="h-3 w-3" /> Brand
              </div>
              <button
                type="button"
                onClick={resetBrand}
                className="text-[10.5px] text-slate-500 hover:text-slate-800 underline-offset-2 hover:underline"
                title="Restore Helix defaults"
              >
                Reset
              </button>
            </div>

            <label className="block px-1 mb-2">
              <span className="block text-[10.5px] text-slate-500 mb-1">App name</span>
              <input
                type="text"
                value={brand.name}
                onChange={(e) => updateBrand({ name: e.target.value.slice(0, 32) })}
                placeholder="Helix"
                className="w-full h-8 px-2.5 text-[12.5px] rounded border border-slate-300 focus:border-[color:var(--brand-topbar)] focus:ring-1 focus:ring-[color:var(--brand-topbar)] focus:outline-none"
              />
            </label>

            <div className="px-1">
              <span className="block text-[10.5px] text-slate-500 mb-1.5">Accent color</span>
              <div className="grid grid-cols-6 gap-1.5 mb-2">
                {BRAND_PRESETS.map((p) => {
                  const active = activePreset?.id === p.id;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => pickPreset(p.id)}
                      title={p.label}
                      aria-label={`Set accent to ${p.label}`}
                      aria-pressed={active}
                      className={`h-8 rounded border transition ${
                        active
                          ? "border-slate-900 ring-2 ring-offset-1 ring-slate-300"
                          : "border-slate-200 hover:border-slate-400"
                      }`}
                      style={{ background: p.accent }}
                    >
                      {active && (
                        <Check className="h-3.5 w-3.5 text-white mx-auto" />
                      )}
                    </button>
                  );
                })}
              </div>

              <div className="flex items-center gap-2">
                <label className="text-[10.5px] text-slate-500 shrink-0">Custom</label>
                <input
                  type="color"
                  value={brand.accent}
                  onChange={(e) => updateBrand({ accent: e.target.value, deep: e.target.value })}
                  className="h-7 w-9 p-0 border border-slate-300 rounded cursor-pointer"
                  title="Pick a custom accent color"
                />
                <input
                  type="text"
                  value={brand.accent}
                  onChange={(e) => {
                    const v = e.target.value;
                    if (/^#[0-9A-Fa-f]{6}$/.test(v)) updateBrand({ accent: v, deep: v });
                    else updateBrand({ accent: v });
                  }}
                  className="flex-1 h-7 px-2 text-[11.5px] font-mono rounded border border-slate-300 focus:border-[color:var(--brand-topbar)] focus:ring-1 focus:ring-[color:var(--brand-topbar)] focus:outline-none"
                />
              </div>
            </div>
          </div>

          {/* AI fixtures — pre-bake every inline tile on the current page so
              they render instantly for the rest of the demo. Each tile shows
              "Updated Nh ago" in its footer so the presenter knows when the
              cache was last refreshed. */}
          {/* AI Agents — refresh the cached responses so demo pages render
              instantly. Each inline tile shows its last-updated time in
              the footer; the count below is the running total across
              every page. Refresh overwrites the previous response, so
              there's no separate clear action. */}
          <div className="px-3 py-2 border-t border-slate-100">
            <div className="flex items-center justify-between mb-1.5 px-1">
              <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 inline-flex items-center gap-1.5">
                <Sparkles className="h-3 w-3 text-[color:var(--brand-topbar)]" />
                AI Agents
              </div>
              <span className="text-[10.5px] text-slate-500 font-mono tabular-nums">
                {cachedCount} cached
              </span>
            </div>
            <p className="px-1 text-[11px] text-slate-500 leading-snug mb-2">
              Pre-bake inline AI tiles so pages render instantly. <strong>Page</strong> = current route · <strong>All</strong> = every canonical surface (~3 min).
            </p>
            <div className="px-1 flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleRefreshPage}
                disabled={refreshing !== null}
                className="flex-1 inline-flex items-center justify-center gap-1.5 h-8 rounded text-[11.5px] font-medium text-white disabled:opacity-50"
                style={{ background: "var(--brand-topbar)" }}
                title={`Force-regenerate every AI agent on ${pathname}`}
              >
                <Sparkles className={`h-3.5 w-3.5 ${refreshing === "page" ? "animate-pulse" : ""}`} />
                {refreshing === "page" ? "Refreshing…" : "Refresh Page"}
              </button>
              <button
                type="button"
                onClick={handleRefreshAll}
                disabled={refreshing !== null}
                className="flex-1 inline-flex items-center justify-center gap-1.5 h-8 rounded text-[11.5px] font-medium border border-slate-300 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                title="Walk every canonical demo page and refresh its AI agents"
              >
                <RotateCcw className={`h-3.5 w-3.5 ${refreshing === "all" ? "animate-spin" : ""}`} />
                {refreshing === "all" ? "Refreshing All…" : "Refresh All"}
              </button>
            </div>
            {refreshing === "all" && progress && (
              <div className="px-1 mt-2 text-[10.5px] text-slate-500 font-mono truncate">
                {progress}
              </div>
            )}
          </div>

          <div className="border-t border-slate-100 py-1">
            <button
              type="button"
              onClick={() => {
                resetBrand();
                setPersonaId(DEFAULT_PERSONA_ID);
                setOpen(false);
              }}
              role="menuitem"
              className="w-full flex items-center gap-2.5 px-3 py-2 text-[12px] text-slate-600 hover:bg-slate-50"
              title="Restore default brand + persona"
            >
              <RotateCcw className="h-3.5 w-3.5 text-slate-500" />
              Reset demo state
              <span className="ml-auto text-[10.5px] text-slate-400">brand + persona</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
