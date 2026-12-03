/**
 * Home. One clear objective line, then the four modules left to right in
 * lifecycle order (Intake → Sanitize → Manage & Measure → Discover); each card
 * names who it is for. (Admin activity lives in
 * Manage & Measure → Activity Log.)
 */
import { Fragment, useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import { ArrowRight, BarChart3, FileSearch, Inbox, ShieldCheck, UserRound } from 'lucide-react';
import { useSession } from '@/lib/api';
import { fetchQueueSummary } from '@/lib/returns';
import type { QueueSummary } from '@/shared/types';
import { dataMutated } from '@/lib/events';
import { ChevronHeader } from '@/shell/ChevronHeader';

const STEPS: Array<{ label: string; to: string; icon: React.ReactNode; summary: string; personas: string[] }> = [
  {
    label: 'Intake',
    to: '/intake',
    icon: <Inbox className="size-5" />,
    summary: 'Connect sources and upload work into the governed lifecycle.',
    personas: ['Knowledge admin'],
  },
  {
    label: 'Sanitize',
    to: '/operations',
    icon: <ShieldCheck className="size-5" />,
    summary: 'Review sensitive fields and clear engagement work for safe reuse.',
    personas: ['Knowledge admin'],
  },
  {
    label: 'Manage & Measure',
    to: '/measure',
    icon: <BarChart3 className="size-5" />,
    summary: 'Own the taxonomy and search ontology, keep content fresh and audit every change.',
    personas: ['Knowledge Hub owner'],
  },
  {
    label: 'Discover',
    to: '/analytics',
    icon: <FileSearch className="size-5" />,
    summary: 'Find prior decks and models you are entitled to see, instantly.',
    personas: ['Consultant', 'Auditor'],
  },
];

export function HomeView() {
  const { config } = useSession();
  const [summary, setSummary] = useState<QueueSummary | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    const reload = () => {
      void fetchQueueSummary().then(setSummary).catch(() => {});
    };
    reload();
    return dataMutated.subscribe(reload);
  }, []);

  if (!config) return <div className="p-12 text-muted-foreground">Loading…</div>;

  return (
    <div className="h-full overflow-y-auto">
      <ChevronHeader active={null} />
      <div className="max-w-6xl mx-auto px-6 sm:px-10 py-16 sm:py-24">
        {/* Objective */}
        <div className="space-y-5 mb-14">
          <div className="text-xs text-muted-foreground uppercase tracking-wider">
            Meridian Advisory
          </div>
          <h1 className="display text-4xl sm:text-5xl font-semibold leading-tight tracking-tight">
            Govern your firm knowledge end to end.
          </h1>
          <p className="text-lg sm:text-xl text-muted-foreground leading-snug lg:whitespace-nowrap">
            One platform to manage your firm knowledge and IP across its life cycle,
            and keep the corpus up to date.
          </p>
        </div>

        {/* The lifecycle, left to right: Intake → Sanitize → Manage & Measure → Discover. */}
        <div className="flex flex-col lg:flex-row lg:items-stretch gap-3">
          {STEPS.map((st, i) => (
            <Fragment key={st.label}>
              {i > 0 && (
                <div aria-hidden className="flex items-center justify-center text-muted-foreground shrink-0">
                  <ArrowRight className="size-4 rotate-90 lg:rotate-0" />
                </div>
              )}
              <div className="flex-1 min-w-0">
                <ModuleCard
                  icon={st.icon}
                  label={st.label}
                  summary={st.summary}
                  personas={st.personas}
                  sub={st.label === 'Sanitize' && summary ? `${summary.in_sanitization} in review` : undefined}
                  onClick={() => navigate(st.to)}
                />
              </div>
            </Fragment>
          ))}
        </div>
      </div>
    </div>
  );
}

function ModuleCard({
  icon,
  label,
  summary,
  personas,
  eyebrow,
  sub,
  wide,
  onClick,
}: {
  icon: React.ReactNode;
  label: string;
  summary: string;
  personas: string[];
  eyebrow?: string;
  sub?: string;
  wide?: boolean;
  onClick: () => void;
}) {
  const iconTile = (
    <span
      className="inline-flex items-center justify-center size-10 rounded-xl shrink-0"
      style={{ background: 'color-mix(in oklch, var(--primary) 12%, var(--card))', color: 'var(--primary)' }}
    >
      {icon}
    </span>
  );
  const body = (
    <div className="flex-1 min-w-0">
      {eyebrow && <div className="text-[11px] uppercase tracking-wider text-muted-foreground mb-1">{eyebrow}</div>}
      <div className="text-lg font-semibold">{label}</div>
      <div className="text-sm text-muted-foreground mt-1 leading-relaxed">{summary}</div>
    </div>
  );
  return (
    <button
      onClick={onClick}
      className={`text-left rounded-2xl border border-border/70 bg-card p-5 hover:border-foreground/20 hover:shadow-md transition-all group flex gap-3 w-full ${
        wide ? 'flex-col sm:flex-row sm:items-center sm:gap-5' : 'flex-col min-h-[200px] h-full'
      }`}
      style={wide ? { background: 'color-mix(in oklch, var(--primary) 4%, var(--card))' } : undefined}
    >
      {wide ? (
        <>
          {iconTile}
          {body}
          <div className="flex items-center gap-3 shrink-0">
            <Personas names={personas} />
            <ArrowRight className="size-4 text-muted-foreground opacity-0 group-hover:opacity-100 group-hover:translate-x-0.5 transition-all" />
          </div>
        </>
      ) : (
        <>
          <div className="flex items-center justify-between text-foreground">
            {iconTile}
            <ArrowRight className="size-4 text-muted-foreground opacity-0 group-hover:opacity-100 group-hover:translate-x-0.5 transition-all" />
          </div>
          {body}
          <div className="flex items-center justify-between gap-2 pt-3 border-t border-border/50">
            <Personas names={personas} />
            {sub && <span className="text-xs font-medium text-[var(--primary)]">{sub}</span>}
          </div>
        </>
      )}
    </button>
  );
}

// "Designed for" — who the module serves, as quiet person chips.
function Personas({ names }: { names: string[] }) {
  return (
    <div className="flex items-center gap-1.5 flex-wrap">
      <span className="text-[11px] text-muted-foreground mr-0.5">For</span>
      {names.map((n) => (
        <span
          key={n}
          className="inline-flex items-center gap-1 rounded-full border border-border/70 px-2 py-0.5 text-[11px] font-medium text-foreground/80"
        >
          <UserRound className="size-3 text-muted-foreground" />
          {n}
        </span>
      ))}
    </div>
  );
}
