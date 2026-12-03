"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Briefcase,
  Clock,
  Compass,
  Database,
  Gauge,
  Globe,
  Leaf,
  Lock,
  Newspaper,
  Sparkles,
  Star,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import {
  KpiTile,
  ModulePage,
  SectionCard,
  MiniSparkline,
} from "@/components/helix/module-page";
import { usePersona } from "@/components/helix/persona-context";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import {
  homeContentFor,
  homeGreetingFor,
  type HomeSignalKind,
} from "@/lib/home-persona-content";

export default function HomePage() {
  const { persona } = usePersona();
  const content = homeContentFor(persona.id);
  // Compute the time-of-day greeting client-side after hydration. SSR uses
  // the safe fallback ("Hello, <name>") and useEffect upgrades it once the
  // client mounts — avoids the SSR/CSR text mismatch that React surfaces as
  // a hydration error.
  const [greeting, setGreeting] = useState(`Hello, ${persona.firstName}`);
  useEffect(() => {
    setGreeting(homeGreetingFor(persona.firstName));
  }, [persona.firstName]);

  return (
      <ModulePage
        breadcrumb={[{ label: "Home" }]}
        title={greeting}
        blurb={content.blurb}
        toolbar={<WhyDatabricks sectionId="home" />}
      >
        {/* KPI row */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
          {content.kpis.map((k) => (
            <KpiTile key={k.label} {...k} deltaTone={k.tone} />
          ))}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 space-y-5">
            {/* SIGNALS — real-time inbox tailored to this persona */}
            <SectionCard
              title="Today's signals"
              action={
                <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                  <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
                  live · {content.signals.length} new
                </span>
              }
            >
              <ul className="divide-y divide-slate-100 -mx-3">
                {content.signals.map((s, i) => (
                  <li key={i}>
                    <Link
                      href={s.href}
                      className="group flex items-start gap-3 px-3 py-2.5 hover:bg-slate-50 rounded"
                    >
                      <SignalIcon kind={s.kind} />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-start justify-between gap-3">
                          <div className="text-[13px] font-medium text-slate-900 group-hover:text-[color:var(--brand-topbar)] leading-snug">
                            {s.headline}
                          </div>
                          <span className="shrink-0 text-[10.5px] text-slate-500 mt-0.5 whitespace-nowrap">
                            {s.when}
                          </span>
                        </div>
                        {s.detail && (
                          <div className="mt-0.5 text-[11.5px] text-slate-600 leading-snug">
                            {s.detail}
                          </div>
                        )}
                        <div className="mt-1 text-[11px] text-[color:var(--brand-topbar)] inline-flex items-center gap-0.5 group-hover:translate-x-0.5 transition-transform">
                          {s.action ?? "Investigate"}
                          <ArrowUpRight className="h-3 w-3" />
                        </div>
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
            </SectionCard>

            {/* WORKFLOWS — AI-curated tiles, deep-linked to consumption surfaces */}
            <SectionCard
              title="Worth your time"
              action={
                <span className="text-[10.5px] uppercase tracking-wide text-slate-500 font-semibold inline-flex items-center gap-1">
                  <Sparkles className="h-3 w-3 text-[color:var(--brand-topbar)]" />
                  AI-curated
                </span>
              }
            >
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-stretch">
                {content.workflows.map((w) => (
                  <Link
                    key={w.title}
                    href={w.href}
                    className={`group border rounded p-3 transition-all relative flex flex-col ${
                      w.preview
                        ? "bg-amber-50/40 border-amber-200 hover:border-amber-300"
                        : "bg-slate-50 border-slate-200 hover:border-[color:var(--brand-topbar)] hover:bg-white"
                    }`}
                  >
                    {w.preview && (
                      <span className="absolute top-2 right-2 inline-flex items-center gap-0.5 text-[9px] uppercase tracking-wide font-semibold text-amber-700 bg-amber-100 px-1.5 py-[1px] rounded">
                        <Lock className="h-2.5 w-2.5" /> Preview
                      </span>
                    )}
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      {w.category}
                    </div>
                    <div className="mt-1 text-[14px] font-semibold text-slate-900">
                      {w.title}
                    </div>
                    <div className="mt-1 text-[11.5px] text-slate-600 leading-snug">
                      {w.blurb}
                    </div>
                    {/* Spacer pushes the sparkline to the bottom of the card
                        so all three sparklines align on a single baseline
                        regardless of how many lines the blurb wraps to. */}
                    <div className="flex-1" />
                    <MiniSparkline points={w.spark} tone={w.sparkTone} />
                  </Link>
                ))}
              </div>
            </SectionCard>
          </div>

          <div className="space-y-5">
            {/* WATCHLIST — names this persona is following */}
            <SectionCard
              title="Watchlist"
              action={
                <Link
                  href="/companies"
                  className="text-[11px] text-[color:var(--brand-topbar)] hover:underline inline-flex items-center gap-0.5"
                >
                  All companies <ArrowRight className="h-3 w-3" />
                </Link>
              }
            >
              <ul className="divide-y divide-slate-100">
                {content.watchlist.map((w) => (
                  <li key={w.ticker}>
                    <Link
                      href={`/companies/${w.ticker}`}
                      className="group flex items-center gap-3 py-2 hover:bg-slate-50 -mx-3 px-3 rounded"
                    >
                      <div className="flex-1 min-w-0">
                        <div className="text-[12.5px] font-semibold text-slate-900 group-hover:text-[color:var(--brand-topbar)] truncate">
                          {w.ticker}
                        </div>
                        <div className="text-[10.5px] text-slate-500 truncate">
                          {w.name}
                        </div>
                      </div>
                      <div
                        className={`shrink-0 text-[12px] font-mono tabular-nums ${
                          w.tone === "up"
                            ? "text-emerald-700"
                            : w.tone === "down"
                              ? "text-rose-700"
                              : "text-slate-600"
                        }`}
                      >
                        {w.change}
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
            </SectionCard>

            <SectionCard title="What's new">
              <ul className="space-y-3 text-[12.5px] text-slate-700">
                {content.whatsNew.map((n, i) => (
                  <li key={i}>
                    <span
                      className={`text-[10px] font-semibold uppercase tracking-wide ${n.toneClass} px-1.5 py-0.5 rounded mr-2`}
                    >
                      {n.tag}
                    </span>
                    {n.body}
                  </li>
                ))}
              </ul>
            </SectionCard>
          </div>
        </div>
      </ModulePage>
  );
}

// Signal icon palette — monochrome. All icons share the same slate family;
// the icon SHAPE carries the semantic, not the color. Two exceptions:
// earnings (emerald) and spread (rose) keep their semantic up/down tone
// because that IS the signal — direction of motion.
const SIGNAL_ICON_MAP: Record<HomeSignalKind, { icon: LucideIcon; color: string }> = {
  earnings:  { icon: TrendingUp,   color: "#047857" }, // semantic up — muted emerald
  spread:    { icon: TrendingDown, color: "#9F1239" }, // semantic down — restrained rose
  sector:    { icon: Briefcase,    color: "#334155" }, // slate-700
  research:  { icon: BookOpen,     color: "#1E293B" }, // slate-900
  factor:    { icon: Gauge,        color: "#334155" }, // slate-700
  esg:       { icon: Leaf,         color: "#475569" }, // slate-600
  vol:       { icon: Activity,     color: "#0F172A" }, // slate-950
  macro:     { icon: Globe,        color: "#334155" }, // slate-700
  data:      { icon: Database,     color: "#475569" }, // slate-600
  trial:     { icon: Sparkles,     color: "#1E293B" }, // slate-900
  ontology:  { icon: Compass,      color: "#334155" }, // slate-700
  watchlist: { icon: Star,         color: "#475569" }, // slate-600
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
