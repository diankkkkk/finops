import type { ReactNode } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Gauge, Lock, Unlock } from "lucide-react";
import { FpaShell } from "@/components/fpa/fpa-shell";
import { AssetPillStrip } from "@/components/fpa/asset-pill";
import { fpaApi } from "@/lib/fpa-api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/")({
  component: OverviewPage,
});

function OverviewPage() {
  const q = useQuery({
    queryKey: ["fpa", "summary"],
    queryFn: () => fpaApi.summary(),
  });

  if (q.isLoading) {
    return (
      <FpaShell active="overview">
        <p className="text-muted-foreground">Loading executive view…</p>
      </FpaShell>
    );
  }
  if (q.isError || !q.data) {
    return (
      <FpaShell active="overview">
        <p className="text-destructive">Could not load summary. Is the API running?</p>
      </FpaShell>
    );
  }

  const s = q.data;

  return (
    <FpaShell active="overview">
      <div className="space-y-10">
        <div className="max-w-3xl space-y-3">
          <p className="text-xs font-medium uppercase tracking-[0.2em] text-brass">
            Executive preview
          </p>
          <h1 className="font-display text-3xl font-semibold tracking-tight sm:text-4xl">
            Forecast control for a multi-line bank
          </h1>
          <p className="text-base text-muted-foreground leading-relaxed">
            P&amp;L owners, LoB CFOs, and central FP&amp;A see who submitted each
            assumption, what is locked for month-end, and where actuals are tracking
            soft against plan — with clear downstream impact.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <AssetPillStrip section="overview.assumptions_total" />
          <AssetPillStrip section="overview.performance_status" />
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Kpi
            label="Assumptions in system"
            value={s.assumption_total}
            hint="Full audit trail: author, team, rationale"
            to="/assumptions"
            icon={<Unlock className="h-4 w-4" />}
          />
          <Kpi
            label="Open (not locked)"
            value={s.assumptions_open}
            hint="Still eligible for scenario updates"
            to="/assumptions"
            icon={<Unlock className="h-4 w-4" />}
            accent
          />
          <Kpi
            label="Locked for close"
            value={s.assumptions_locked}
            hint="Immutable for month-end reporting"
            to="/assumptions"
            icon={<Lock className="h-4 w-4" />}
          />
          <Kpi
            label="Metrics on track"
            value={s.metrics_on_track}
            hint="Actuals within tolerance vs forecast"
            to="/performance"
            icon={<Gauge className="h-4 w-4" />}
          />
          <Kpi
            label="Soft vs plan"
            value={s.metrics_soft}
            hint="Watch-list: velocity, mix, or balance build"
            to="/performance"
            icon={<Gauge className="h-4 w-4" />}
            accent
          />
          <Kpi
            label="Critical variance"
            value={s.metrics_critical}
            hint="Requires CFO / ALCO attention"
            to="/performance"
            icon={<Gauge className="h-4 w-4" />}
            variant="critical"
          />
        </div>

        <div className="grid gap-6 rounded-2xl border border-border/90 bg-gradient-to-br from-card/80 via-card/50 to-sky-500/[0.06] p-6 shadow-lg ring-1 ring-white/[0.05] md:grid-cols-3 dark:from-card/60 dark:to-teal-950/20">
          <div className="space-y-2">
            <h2 className="font-display text-lg font-semibold">Assumptions</h2>
            <p className="text-sm text-muted-foreground leading-relaxed">
              Trace every forecast driver to a named contributor and team, with clear lock
              state and timestamps.
            </p>
            <Link
              to="/assumptions"
              className="inline-flex items-center gap-1 text-sm font-medium text-brass-mid hover:underline"
            >
              Open assumption ledger <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <div className="space-y-2">
            <h2 className="font-display text-lg font-semibold">Performance</h2>
            <p className="text-sm text-muted-foreground leading-relaxed">
              Compare actuals to plan, surface variances, and see downstream impact.
            </p>
            <Link
              to="/performance"
              className="inline-flex items-center gap-1 text-sm font-medium text-brass-mid hover:underline"
            >
              Open performance cockpit <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <div className="space-y-2">
            <h2 className="font-display text-lg font-semibold">Channel acquisition</h2>
            <p className="text-sm text-muted-foreground leading-relaxed">
              Funnel metrics by channel versus plan, CPA, and alerts.
            </p>
            <Link
              to="/channels"
              className="inline-flex items-center gap-1 text-sm font-medium text-brass-mid hover:underline"
            >
              Open channel performance <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </div>
    </FpaShell>
  );
}

function Kpi({
  label,
  value,
  hint,
  to,
  icon,
  accent,
  variant,
}: {
  label: string;
  value: number;
  hint: string;
  to: "/assumptions" | "/performance";
  icon: ReactNode;
  accent?: boolean;
  variant?: "critical";
}) {
  return (
    <Link
      to={to}
      className={cn(
        "group relative overflow-hidden rounded-xl border p-5 transition-colors shadow-sm ring-1 ring-white/[0.03] dark:ring-white/[0.05]",
        "border-border/90 bg-card/55 hover:border-brass/45 hover:bg-card hover:shadow-md",
        accent && "border-sky-400/25 bg-gradient-to-br from-sky-500/[0.08] to-card/80",
        variant === "critical" && "border-destructive/40 bg-gradient-to-br from-destructive/12 to-destructive/[0.03]",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
          {label}
        </span>
        <span className="rounded-md bg-secondary/80 p-1.5 text-muted-foreground group-hover:text-foreground">
          {icon}
        </span>
      </div>
      <p className="mt-3 font-display text-4xl font-semibold tabular-nums">{value}</p>
      <p className="mt-2 text-xs text-muted-foreground leading-snug">{hint}</p>
    </Link>
  );
}
