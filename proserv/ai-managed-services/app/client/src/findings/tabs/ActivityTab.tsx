/**
 * "Activity" tab — merged timeline of decisions, escalations and task
 * creations on this finding, newest first. Updates live on agent write.
 */
import { useMemo } from 'react';
import { CheckCircle2, ListChecks, ShieldAlert } from 'lucide-react';
import type { FindingDetail } from '@/shared/types';

type Item = {
  at: string;
  by: string;
  title: string;
  notes: string | null;
  kind: 'decision' | 'escalation' | 'task';
};

export function ActivityTab({ detail }: { detail: FindingDetail }) {
  const items: Item[] = useMemo(() => {
    const decisions: Item[] = detail.decisionLog.map((d) => ({
      at: d.at,
      by: d.by,
      title: d.action,
      notes: d.notes ?? null,
      kind: 'decision',
    }));
    const escs: Item[] = detail.escalations.map((e) => ({
      at: e.createdAt,
      by: e.raisedBy,
      title: `Escalation raised to ${e.clientName} — ${e.priority}, ${e.slaCount} SLAs`,
      notes: e.breachWindowDays !== null ? `${e.breachWindowDays}-day breach window` : null,
      kind: 'escalation',
    }));
    const tasks: Item[] = detail.tasks.map((t) => ({
      at: t.createdAt,
      by: t.createdBy,
      title: `Remediation task: ${t.title}`,
      notes: `${t.owner} · ${t.effort}`,
      kind: 'task',
    }));
    return [...decisions, ...escs, ...tasks].sort((a, b) =>
      (b.at ?? '').localeCompare(a.at ?? ''),
    );
  }, [detail]);

  if (items.length === 0) {
    return (
      <div className="text-sm text-muted-foreground max-w-md">
        Nothing's happened on this finding yet. Once you approve a remediation,
        the decision, escalation and tasks the assistant writes will show up
        here — stamped with your identity.
      </div>
    );
  }

  return (
    <ol className="space-y-3 max-w-2xl">
      {items.map((item, i) => (
        <li key={i} className="rounded-md border border-border bg-card px-4 py-2.5 flex items-start gap-3">
          <Icon kind={item.kind} />
          <div className="flex-1 min-w-0">
            <div className="text-sm">
              <span className="font-medium">{item.title}</span>
              {item.notes && (
                <span className="text-muted-foreground"> · {item.notes}</span>
              )}
            </div>
            <div className="text-xs text-muted-foreground mt-0.5">
              as: {item.by || '—'}
            </div>
          </div>
          <div className="text-xs text-muted-foreground shrink-0">{fmt(item.at)}</div>
        </li>
      ))}
    </ol>
  );
}

function Icon({ kind }: { kind: Item['kind'] }) {
  const map = {
    decision: {
      Icon: CheckCircle2,
      cls: 'bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]',
    },
    escalation: {
      Icon: ShieldAlert,
      cls: 'bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]',
    },
    task: {
      Icon: ListChecks,
      cls: 'bg-[var(--info-subtle)] text-[var(--info-subtle-foreground)]',
    },
  }[kind];
  const I = map.Icon;
  return (
    <div className={`size-6 rounded-full flex items-center justify-center shrink-0 mt-0.5 ${map.cls}`}>
      <I className="size-3.5" />
    </div>
  );
}

function fmt(iso: string): string {
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}
