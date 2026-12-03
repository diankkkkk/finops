/**
 * Investigations — findings someone has actually picked up.
 *
 * Grouped by stage:
 *   Investigating   asked about in Ask Genie or acted on, no plan approved yet
 *   In remediation  a remediation plan has been approved
 *   Concluded       closed out
 * Untouched new findings live on the Briefing only. Each card shows the last
 * activity (when, who, what), remediation task progress, escalation status,
 * "Open investigation →" and "Resume chat" for the user's linked Ask Genie
 * conversations. Read-only over /api/investigations; refreshes on dataMutated.
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { TaskControls, TaskStatusPill } from '@/tasks/TaskControls';
import { ArrowRight, MessageSquare, ListChecks, Siren, Clock } from 'lucide-react';
import { fetchInvestigations, fetchTasks } from '@/lib/findings';
import { dataMutated } from '@/lib/events';
import { dockController } from '@/chat/dockController';
import { SeverityBadge } from '@/shared/badges';
import type { Investigation, InvestigationStage, TaskBoardRow } from '@/shared/types';
import { titleCase } from '@/lib/titleCase';

const STAGES: Array<{ key: InvestigationStage; label: string; hint: string }> = [
  { key: 'investigating', label: 'Investigating', hint: 'Asked about or acted on — no plan approved yet' },
  { key: 'in_remediation', label: 'In remediation', hint: 'Plan approved — tasks and escalations in flight' },
  { key: 'concluded', label: 'Concluded', hint: 'Closed out' },
];

function ago(iso: string | null): string {
  if (!iso) return '—';
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

function who(by: string | null): string {
  if (!by) return '';
  return by.includes('@') ? by.split('@')[0].replace(/[._]/g, ' ') : by;
}

const ORDER = { in_progress: 0, created: 1, done: 2 } as const;

const usd = (n: number) =>
  n >= 1_000_000 ? `$${(n / 1_000_000).toFixed(1)}M` : n >= 1000 ? `$${Math.round(n / 1000)}K` : `$${n}`;

export function InvestigationsView() {
  const navigate = useNavigate();
  const [rows, setRows] = useState<Investigation[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [tasks, setTasks] = useState<TaskBoardRow[]>([]);
  const load = useCallback(() => {
    fetchInvestigations()
      .then(setRows)
      .catch((e) => setError(String(e?.message ?? e)));
    fetchTasks().then(setTasks).catch(() => {});
  }, []);
  const tasksByFinding = useMemo(() => {
    const m = new Map<string, TaskBoardRow[]>();
    tasks.forEach((t) => m.set(t.findingId, [...(m.get(t.findingId) ?? []), t]));
    return m;
  }, [tasks]);
  useEffect(() => load(), [load]);
  useEffect(() => dataMutated.subscribe(load), [load]);

  const grouped = useMemo(() => {
    const g: Record<InvestigationStage, Investigation[]> = {
      investigating: [], in_remediation: [], concluded: [],
    };
    (rows ?? []).forEach((r) => g[r.stage]?.push(r));
    return g;
  }, [rows]);

  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-6 sm:py-10">
        <div className="mb-6">
          <h1 className="display text-4xl font-semibold tracking-tight text-foreground">
            Investigations
          </h1>
          <p className="text-sm text-muted-foreground mt-1 max-w-3xl">
            Findings your team has picked up — asked Genie about, acted on, or
            put into remediation. New findings from the overnight scan stay on
            the <Link to="/" className="underline hover:text-foreground">Briefing</Link> until
            someone starts on them.
          </p>
        </div>

        {error && (
          <div className="rounded-lg border border-destructive/40 bg-destructive/5 px-4 py-3 text-sm text-destructive mb-4">
            {error}
          </div>
        )}

        {rows && rows.length === 0 && !error && (
          <div className="rounded-xl border border-border bg-card px-4 py-12 text-center">
            <div className="text-sm font-medium text-foreground mb-1">
              No investigations in flight
            </div>
            <div className="text-sm text-muted-foreground mb-4">
              Start one from the Briefing, or ask Genie about a finding.
            </div>
            <button
              onClick={() => navigate('/')}
              className="px-4 py-1.5 rounded-lg bg-[var(--severity-danger)] text-white text-sm font-semibold hover:opacity-90"
            >
              Go to the Briefing
            </button>
          </div>
        )}

        {rows && rows.length > 0 && (
          <div className="space-y-8">
            {STAGES.map((st) => (
              <section key={st.key}>
                <div className="flex items-baseline gap-3 mb-3">
                  <h2 className="text-sm font-semibold uppercase tracking-[0.14em] text-foreground">
                    {st.label}
                  </h2>
                  <span className="text-xs font-semibold text-muted-foreground tabular-nums">
                    {grouped[st.key].length}
                  </span>
                  <span className="text-xs text-muted-foreground">· {st.hint}</span>
                </div>
                {grouped[st.key].length === 0 ? (
                  <div className="rounded-xl border border-dashed border-border px-4 py-4 text-xs text-muted-foreground">
                    Nothing here.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {grouped[st.key].map((r) => (
                      <InvestigationCard
                        key={r.findingId}
                        inv={r}
                        tasks={tasksByFinding.get(r.findingId) ?? []}
                        onOpen={() => navigate(`/investigations/${encodeURIComponent(r.findingId)}`)}
                      />
                    ))}
                  </div>
                )}
              </section>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function InvestigationCard({
  inv,
  tasks,
  onOpen,
}: {
  inv: Investigation;
  tasks: TaskBoardRow[];
  onOpen: () => void;
}) {
  const accent =
    inv.stage === 'concluded'
      ? 'border-l-[var(--muted-foreground)]'
      : inv.stage === 'in_remediation'
        ? 'border-l-[var(--success-subtle-foreground)]'
        : 'border-l-[var(--severity-danger)]';
  const pct = inv.tasks.total ? Math.round((inv.tasks.done / inv.tasks.total) * 100) : 0;
  return (
    <div className={`rounded-xl border border-border bg-card p-4 sm:p-5 border-l-[3px] ${accent}`}>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap mb-1.5">
            <SeverityBadge severity={inv.severity} />
            {inv.clientsAffected.slice(0, 4).map((c) => (
              <span key={c} className="px-2 py-0.5 rounded border border-border text-[11px] text-foreground bg-background">
                {c}
              </span>
            ))}
            {inv.clientsAffected.length > 4 && (
              <span className="text-[11px] text-muted-foreground">+{inv.clientsAffected.length - 4}</span>
            )}
          </div>
          <h3 className="text-base font-semibold text-foreground">{titleCase(inv.title)}</h3>
        </div>
        <div className="text-right shrink-0">
          {inv.creditsExposedUsd > 0 && (
            <div className="text-sm font-semibold text-foreground tabular-nums">
              {usd(inv.creditsExposedUsd)} <span className="text-xs font-normal text-muted-foreground">credits</span>
            </div>
          )}
          {inv.breachWindowDays != null && inv.stage !== 'concluded' && (
            <div className="text-xs text-[var(--severity-danger)] font-medium">
              breach in ~{inv.breachWindowDays}d
            </div>
          )}
        </div>
      </div>

      <div className="mt-3 grid gap-2 sm:grid-cols-3 text-xs">
        <div className="flex items-start gap-1.5 text-muted-foreground min-w-0">
          <Clock className="size-3.5 mt-0.5 shrink-0" />
          <span className="min-w-0">
            <span className="text-foreground font-medium">{ago(inv.lastActivityAt)}</span>
            {inv.lastActivityBy && <> · {who(inv.lastActivityBy)}</>}
            {inv.lastAction && <div className="truncate" title={inv.lastAction}>{inv.lastAction}</div>}
          </span>
        </div>
        <div className="flex items-start gap-1.5 text-muted-foreground">
          <ListChecks className="size-3.5 mt-0.5 shrink-0" />
          {inv.tasks.total ? (
            <span className="flex-1">
              <span className="text-foreground font-medium">
                {inv.tasks.done}/{inv.tasks.total} tasks done
              </span>
              {inv.tasks.inProgress > 0 && <> · {inv.tasks.inProgress} in progress</>}
              <div className="mt-1 w-32 h-1.5 rounded-full bg-muted overflow-hidden">
                <div className="h-full rounded-full bg-[var(--success-subtle-foreground)]" style={{ width: `${pct}%` }} />
              </div>
            </span>
          ) : (
            <span>No remediation tasks yet</span>
          )}
        </div>
        <div className="flex items-start gap-1.5 text-muted-foreground">
          <Siren className="size-3.5 mt-0.5 shrink-0" />
          {inv.escalation ? (
            <span>
              <span className="text-foreground font-medium">{inv.escalation.priority} escalation</span>
              {' '}· {inv.escalation.clientName} · {inv.escalation.status}
            </span>
          ) : (
            <span>No escalation</span>
          )}
        </div>
      </div>

      {/* The finding's remediation tasks — worked right here. */}
      {tasks.length > 0 && (
        <div className="mt-4">
          <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground mb-1.5">
            Remediation tasks
          </div>
          <ul className="rounded-lg border border-border divide-y divide-border">
            {[...tasks]
              .sort((a, b) => ORDER[a.status] - ORDER[b.status])
              .map((t) => (
                <li key={t.id} className="px-3 py-2 flex items-center gap-3 flex-wrap text-sm">
                  <span className={`flex-1 min-w-[180px] ${t.status === 'done' ? 'text-muted-foreground line-through' : 'text-foreground'}`}>
                    {t.title}
                  </span>
                  <TaskStatusPill status={t.status} />
                  <TaskControls task={t} compact />
                </li>
              ))}
          </ul>
        </div>
      )}

      <div className="mt-4 flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2 flex-wrap">
          {inv.chats.slice(0, 3).map((c) => (
            <button
              key={c.id}
              onClick={() => dockController.openConversation(c.id)}
              title={`Resume “${c.title}”`}
              className="inline-flex items-center gap-1.5 max-w-[260px] px-2.5 py-1 rounded-lg border border-border text-xs text-foreground hover:border-foreground/40"
            >
              <MessageSquare className="size-3.5 shrink-0" />
              <span className="truncate">Resume: {c.title}</span>
            </button>
          ))}
          {inv.chats.length === 0 && inv.chatCountAllUsers > 0 && (
            <span className="text-xs text-muted-foreground">
              {inv.chatCountAllUsers} Genie chat{inv.chatCountAllUsers > 1 ? 's' : ''} by teammates
            </span>
          )}
        </div>
        <button
          onClick={onOpen}
          className="inline-flex items-center gap-1 text-sm font-semibold text-[var(--severity-danger)] shrink-0 hover:opacity-80"
        >
          Open investigation <ArrowRight className="size-4" />
        </button>
      </div>
    </div>
  );
}
