import { Link } from 'react-router';
import { ArrowRight, Sparkles, Database, FileText, SlidersHorizontal } from 'lucide-react';
import { cn } from '@databricks/appkit-ui/react';
import { SCREENS, TECH_CHIP_COLORS, DEFAULT_CHIP_COLOR, type Screen } from '../../data/screens';

export function HomePage() {
  return (
    <div className="mx-auto max-w-[1280px] px-8 py-5">
      {/* Hero */}
      <div className="mb-4">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-muted px-3 py-0.5 text-xs font-medium text-muted-foreground">
          <Sparkles className="h-3.5 w-3.5" /> Configured on Databricks
        </span>
        <h1 className="mt-2 text-2xl font-bold tracking-tight text-foreground">
          Fixed Income Research Intelligence
        </h1>
        <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
          One fixed-income desk’s morning — drift, why, forward risk, and the rebalance decision — run end-to-end on a
          single platform and one governed copy of the data.
        </p>
      </div>

      {/* Framing band — kills the "is this a packaged product / just an LLM?" misread. */}
      <FramingBand />

      {/* 2×2 use-case grid — auto-rows-fr keeps all four cards equal height */}
      <div className="grid grid-cols-1 gap-4 lg:auto-rows-fr lg:grid-cols-2">
        {SCREENS.map((s) => (
          <UseCaseCard key={s.id} screen={s} />
        ))}
      </div>
    </div>
  );
}

// The crux of the pitch in one slim strip: this is a workflow the desk *assembled*,
// running on *their* governed data and *their* context — not a packaged app, not a generic LLM.
function FramingBand() {
  const points: Array<{ icon: typeof Database; label: string }> = [
    { icon: SlidersHorizontal, label: 'A workflow you compose' },
    { icon: Database, label: 'Your governed data' },
    { icon: FileText, label: 'Your context & models' },
  ];
  return (
    <div className="mb-5 flex flex-wrap items-center gap-x-5 gap-y-2 rounded-xl border border-border bg-muted/30 px-4 py-2.5">
      <p className="text-[13px] font-medium text-foreground">A configured workflow — not a packaged product.</p>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
        {points.map((p) => (
          <span key={p.label} className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
            <p.icon className="h-3.5 w-3.5 text-primary" /> {p.label}
          </span>
        ))}
      </div>
    </div>
  );
}

function UseCaseCard({ screen }: { screen: Screen }) {
  const Icon = screen.icon;
  const isLive = screen.status === 'live';
  return (
    <Link
      to={screen.route}
      className="group flex h-full flex-col rounded-xl border border-border bg-card p-4 shadow-sm transition-all hover:border-primary/40 hover:shadow-md"
    >
      {/* Header row */}
      <div className="flex items-start justify-between">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-muted text-foreground">
          <Icon className="h-[18px] w-[18px]" />
        </div>
        <span
          className={cn(
            'rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset',
            isLive
              ? 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900'
              : 'bg-muted text-muted-foreground ring-border',
          )}
        >
          {isLive ? 'Live' : 'Coming Soon'}
        </span>
      </div>

      {/* Title + subtitle */}
      <h2 className="mt-2.5 text-base font-semibold text-foreground">{screen.title}</h2>
      <p className="mt-0.5 text-[13px] italic text-muted-foreground">{screen.subtitle}</p>

      {/* Description */}
      <p className="mt-2 line-clamp-2 text-[13px] leading-relaxed text-muted-foreground">{screen.description}</p>

      {/* Roles — just the names, as compact pills (the detail lives in the talk track) */}
      <div className="mb-4 mt-3 flex flex-wrap gap-1.5">
        {screen.roles.map((r) => (
          <span key={r.role} className="rounded-md bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
            {r.role}
          </span>
        ))}
      </div>

      {/* Footer: tech chips + arrow — mt-auto pins it to the bottom so footers align */}
      <div className="mt-auto flex items-end justify-between border-t border-border pt-3">
        <div className="flex flex-wrap gap-1.5">
          {screen.tech.map((t) => (
            <span
              key={t}
              className={cn(
                'rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset',
                TECH_CHIP_COLORS[t] ?? DEFAULT_CHIP_COLOR,
              )}
            >
              {t}
            </span>
          ))}
        </div>
        <ArrowRight className="h-5 w-5 flex-shrink-0 text-muted-foreground transition-transform group-hover:translate-x-1 group-hover:text-primary" />
      </div>
    </Link>
  );
}
