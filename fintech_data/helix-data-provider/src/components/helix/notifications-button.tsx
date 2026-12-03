"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowUpRight,
  Bell,
  BookOpen,
  Briefcase,
  Compass,
  Database,
  Gauge,
  Globe,
  Leaf,
  Newspaper,
  Sparkles,
  Star,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { usePersona } from "@/components/helix/persona-context";
import { homeContentFor, type HomeSignalKind } from "@/lib/home-persona-content";

/**
 * Topbar bell — opens a dropdown showing the active persona's real-time
 * signals. Reuses the per-persona signals feed authored for Home, so the
 * notifications inbox is always exactly what the user would see on the
 * landing page. Per-persona, per-tier, deep-linked to consumption surfaces.
 */
export function NotificationsButton() {
  const { persona } = usePersona();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  const signals = useMemo(() => homeContentFor(persona.id).signals, [persona.id]);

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

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={`Notifications (${signals.length} new)`}
        aria-haspopup="menu"
        aria-expanded={open}
        className="relative h-9 w-9 inline-flex items-center justify-center rounded-full hover:bg-white/10 transition-colors"
      >
        <Bell className="h-5 w-5" />
        {signals.length > 0 && (
          <span
            className="absolute top-1.5 right-1.5 h-4 min-w-4 px-1 rounded-full bg-rose-500 text-white text-[9px] font-semibold inline-flex items-center justify-center"
            aria-hidden
          >
            {signals.length}
          </span>
        )}
      </button>

      {open && (
        <div
          role="menu"
          className="absolute right-0 top-full mt-2 w-[22rem] bg-white border border-slate-200 rounded-md shadow-lg z-30 overflow-hidden text-slate-900"
        >
          <div className="px-4 pt-3 pb-2 border-b border-slate-100 flex items-center justify-between">
            <div>
              <div className="text-[13px] font-semibold text-slate-900">Notifications</div>
              <div className="text-[10.5px] text-slate-500">
                For {persona.firstName} · {signals.length} new
              </div>
            </div>
            <span className="inline-flex items-center gap-1 text-[10.5px] text-slate-500">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
              live
            </span>
          </div>

          <ul className="max-h-[70vh] overflow-y-auto divide-y divide-slate-100">
            {signals.length === 0 && (
              <li className="px-4 py-6 text-[12px] text-slate-500 text-center italic">
                You&apos;re all caught up.
              </li>
            )}
            {signals.map((s, i) => (
              <li key={i}>
                <Link
                  href={s.href}
                  onClick={() => setOpen(false)}
                  className="group flex items-start gap-3 px-3 py-2.5 hover:bg-slate-50"
                >
                  <SignalIcon kind={s.kind} />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-start justify-between gap-3">
                      <div className="text-[12.5px] font-medium text-slate-900 group-hover:text-[color:var(--brand-topbar)] leading-snug">
                        {s.headline}
                      </div>
                      <span className="shrink-0 text-[10px] text-slate-500 whitespace-nowrap mt-0.5">
                        {s.when}
                      </span>
                    </div>
                    {s.detail && (
                      <div className="mt-0.5 text-[11px] text-slate-600 leading-snug line-clamp-2">
                        {s.detail}
                      </div>
                    )}
                    <div className="mt-1 text-[10.5px] text-[color:var(--brand-topbar)] inline-flex items-center gap-0.5 group-hover:translate-x-0.5 transition-transform">
                      {s.action ?? "Investigate"}
                      <ArrowUpRight className="h-3 w-3" />
                    </div>
                  </div>
                </Link>
              </li>
            ))}
          </ul>

          <div className="border-t border-slate-100 px-3 py-1.5 text-[10.5px] text-slate-500 flex items-center justify-between">
            <span>Same feed as your Home signals</span>
            <Link
              href="/"
              onClick={() => setOpen(false)}
              className="text-[color:var(--brand-topbar)] hover:underline"
            >
              Open Home →
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}

const SIGNAL_ICON_MAP: Record<HomeSignalKind, { icon: LucideIcon; color: string }> = {
  earnings:  { icon: TrendingUp,   color: "#047857" },
  spread:    { icon: TrendingDown, color: "#9F1239" },
  sector:    { icon: Briefcase,    color: "#334155" },
  research:  { icon: BookOpen,     color: "#1E293B" },
  factor:    { icon: Gauge,        color: "#334155" },
  esg:       { icon: Leaf,         color: "#475569" },
  vol:       { icon: Activity,     color: "#0F172A" },
  macro:     { icon: Globe,        color: "#334155" },
  data:      { icon: Database,     color: "#475569" },
  trial:     { icon: Sparkles,     color: "#1E293B" },
  ontology:  { icon: Compass,      color: "#334155" },
  watchlist: { icon: Star,         color: "#475569" },
};

function SignalIcon({ kind }: { kind: HomeSignalKind }) {
  const { icon: Icon, color } = SIGNAL_ICON_MAP[kind] ?? { icon: Newspaper, color: "#64748B" };
  return (
    <div
      className="h-7 w-7 rounded inline-flex items-center justify-center text-white shrink-0 mt-0.5"
      style={{ background: color }}
    >
      <Icon className="h-3.5 w-3.5" />
    </div>
  );
}
