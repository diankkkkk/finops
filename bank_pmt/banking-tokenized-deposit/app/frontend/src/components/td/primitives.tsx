import * as React from "react";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

/* ------------------------------------------------------------------ */
/* Page header — eyebrow + display title + subtitle                    */
/* ------------------------------------------------------------------ */
export function PageHeader({
  eyebrow,
  title,
  sub,
  right,
}: {
  eyebrow: string;
  title: string;
  sub?: string;
  right?: React.ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-3xl space-y-1.5">
        <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-brass">
          {eyebrow}
        </p>
        <h1 className="font-display text-3xl font-semibold tracking-tight sm:text-[2.1rem] leading-tight">
          {title}
        </h1>
        {sub && (
          <p className="text-sm text-muted-foreground leading-relaxed">{sub}</p>
        )}
      </div>
      {right && <div className="shrink-0">{right}</div>}
    </header>
  );
}

/* ------------------------------------------------------------------ */
/* Store tag — provenance pill (lakehouse / lakebase / ai)             */
/* ------------------------------------------------------------------ */
const STORE_TONE: Record<string, string> = {
  lakehouse:
    "border-sky-500/30 bg-sky-500/[0.08] text-sky-700 dark:text-sky-300",
  lakebase:
    "border-emerald-500/30 bg-emerald-500/[0.08] text-emerald-700 dark:text-emerald-300",
  ai: "border-fuchsia-500/30 bg-fuchsia-500/[0.08] text-fuchsia-700 dark:text-fuchsia-300",
  dlt: "border-orange-500/30 bg-orange-500/[0.08] text-orange-700 dark:text-orange-300",
};

export function StoreTag({
  kind,
  label,
}: {
  kind: "lakehouse" | "lakebase" | "ai" | "dlt";
  label: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded border px-2 py-0.5 font-mono text-[10.5px] leading-tight",
        STORE_TONE[kind],
      )}
    >
      {label}
    </span>
  );
}

/* ------------------------------------------------------------------ */
/* Card — titled surface with optional store tag + right slot          */
/* ------------------------------------------------------------------ */
export function Card({
  title,
  desc,
  right,
  tag,
  children,
  className,
}: {
  title?: React.ReactNode;
  desc?: React.ReactNode;
  right?: React.ReactNode;
  tag?: { kind: "lakehouse" | "lakebase" | "ai" | "dlt"; label: string };
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-xl border border-border/90 bg-card/55 p-4 shadow-sm ring-1 ring-white/[0.02] dark:ring-white/[0.04] sm:p-5",
        className,
      )}
    >
      {(title || right || tag) && (
        <div className="mb-3 flex items-start justify-between gap-3">
          <div className="min-w-0">
            {title && (
              <h3 className="font-display text-base font-semibold leading-tight text-foreground">
                {title}
              </h3>
            )}
            {desc && (
              <div className="mt-0.5 text-[12px] text-muted-foreground leading-snug">
                {desc}
              </div>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {tag && <StoreTag kind={tag.kind} label={tag.label} />}
            {right}
          </div>
        </div>
      )}
      {children}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* KPI tile                                                            */
/* ------------------------------------------------------------------ */
export function Kpi({
  label,
  value,
  foot,
  icon,
  variant,
  onClick,
}: {
  label: React.ReactNode;
  value: React.ReactNode;
  foot?: React.ReactNode;
  icon?: React.ReactNode;
  variant?: "accent" | "green" | "critical";
  onClick?: () => void;
}) {
  return (
    <div
      onClick={onClick}
      className={cn(
        "group relative overflow-hidden rounded-xl border p-4 shadow-sm ring-1 ring-white/[0.02] dark:ring-white/[0.05] transition-colors",
        "border-border/90 bg-card/55",
        onClick && "cursor-pointer hover:border-brass/45 hover:bg-card hover:shadow-md",
        variant === "accent" &&
          "border-sky-400/25 bg-gradient-to-br from-sky-500/[0.09] to-card/80",
        variant === "green" &&
          "border-emerald-400/25 bg-gradient-to-br from-emerald-500/[0.09] to-card/80",
        variant === "critical" &&
          "border-red-500/40 bg-gradient-to-br from-red-500/[0.12] to-red-500/[0.03]",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
          {label}
        </span>
        {icon && (
          <span className="rounded-md bg-secondary/70 p-1.5 text-muted-foreground group-hover:text-foreground">
            {icon}
          </span>
        )}
      </div>
      <p className="mt-2 font-display text-3xl font-semibold tabular-nums leading-none">
        {value}
      </p>
      {foot && (
        <p className="mt-2 text-[11.5px] text-muted-foreground leading-snug">
          {foot}
        </p>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Status badge — maps status tokens to tones                          */
/* ------------------------------------------------------------------ */
function toneFor(v: string): string {
  const t = (v || "").toUpperCase();
  if (["LOW", "MATCHED", "SETTLED", "CLEARED", "APPROVED", "VERIFIED", "PASS"].includes(t))
    return "border-emerald-500/40 bg-emerald-500/[0.10] text-emerald-700 dark:text-emerald-300";
  if (["MEDIUM", "TOKEN_SETTLED_CORE_PENDING", "PENDING", "IN_REVIEW", "OPEN", "P2"].includes(t))
    return "border-amber-500/40 bg-amber-500/[0.10] text-amber-700 dark:text-amber-300";
  if (["HIGH", "AMOUNT_MISMATCH", "P1"].includes(t))
    return "border-orange-500/40 bg-orange-500/[0.10] text-orange-700 dark:text-orange-300";
  if (["CRITICAL", "CORE_POSTED_TOKEN_FAILED", "FAILED", "P0", "BLOCKED", "REJECTED"].includes(t))
    return "border-red-500/45 bg-red-500/[0.12] text-red-700 dark:text-red-300";
  if (t === "TOKENIZED")
    return "border-red-500/40 bg-red-500/[0.10] text-red-700 dark:text-red-300";
  if (["SWIFT", "FEDWIRE", "ACH", "DUPLICATE_PAYMENT"].includes(t))
    return "border-sky-500/35 bg-sky-500/[0.08] text-sky-700 dark:text-sky-300";
  return "border-slate-500/35 bg-slate-500/[0.08] text-slate-700 dark:text-slate-300";
}

export function StatusBadge({ v }: { v: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded border px-2 py-0.5 text-[10.5px] font-semibold uppercase tracking-wide leading-tight",
        toneFor(v),
      )}
    >
      {v}
    </span>
  );
}

/* ------------------------------------------------------------------ */
/* Callout — inline emphasis block                                     */
/* ------------------------------------------------------------------ */
const CALLOUT_TONE: Record<string, string> = {
  navy: "border-sky-500/25 bg-sky-500/[0.06] text-foreground",
  green: "border-emerald-500/30 bg-emerald-500/[0.06] text-foreground",
  red: "border-red-500/35 bg-red-500/[0.07] text-foreground",
  brass: "border-brass/30 bg-amber-500/[0.06] text-foreground",
};

export function Callout({
  tone = "navy",
  children,
  className,
}: {
  tone?: "navy" | "green" | "red" | "brass";
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-lg border px-4 py-3 text-[13.5px] leading-relaxed",
        CALLOUT_TONE[tone],
        className,
      )}
    >
      {children}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Loading + error states                                              */
/* ------------------------------------------------------------------ */
export function Loading({ what }: { what?: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-muted-foreground">
      <Loader2 className="h-4 w-4 animate-spin" /> Loading {what || "data"}…
    </div>
  );
}

export function DataError({ what }: { what?: string }) {
  return (
    <Callout tone="red">Could not load {what || "data"}. Is the API running?</Callout>
  );
}
