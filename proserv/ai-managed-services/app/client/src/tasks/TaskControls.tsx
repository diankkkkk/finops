/**
 * Inline task controls — owner (Assign to me / edit) and status
 * (Start → Done, Reopen). Used on the Remediation tab under an approved
 * action and on Investigations → Tasks. Every change is a direct write
 * (PATCH /api/tasks/:id) logged to the finding's decision log, then
 * dataMutated refreshes every open view.
 */
import { useState } from 'react';
import { Check, Play, RotateCcw, UserRound } from 'lucide-react';
import { updateTask } from '@/lib/findings';
import { dataMutated } from '@/lib/events';
import { useSession } from '@/lib/api';
import type { TaskStatus } from '@/shared/types';

export const TASK_STATUS_LABEL: Record<TaskStatus, string> = {
  created: 'To do',
  in_progress: 'In progress',
  done: 'Done',
};

export function TaskStatusPill({ status }: { status: TaskStatus }) {
  const cls =
    status === 'done'
      ? 'bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]'
      : status === 'in_progress'
        ? 'bg-[var(--warning-subtle)] text-[var(--warning-subtle-foreground)]'
        : 'bg-muted text-foreground';
  return (
    <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium whitespace-nowrap ${cls}`}>
      {TASK_STATUS_LABEL[status] ?? status}
    </span>
  );
}

export function displayOwner(owner: string): string {
  return owner.includes('@') ? owner.split('@')[0].replace(/[._]/g, ' ') : owner;
}

export function TaskControls({
  task,
  compact = false,
}: {
  task: { id: string; owner: string; status: TaskStatus };
  compact?: boolean;
}) {
  const { me } = useSession();
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [ownerDraft, setOwnerDraft] = useState('');
  const [err, setErr] = useState<string | null>(null);

  const save = async (patch: { status?: TaskStatus; owner?: string }) => {
    setBusy(true);
    setErr(null);
    try {
      await updateTask(task.id, patch);
      dataMutated.emit();
    } catch {
      setErr("Couldn't save");
    } finally {
      setBusy(false);
    }
  };
  const unassigned = !task.owner || task.owner === 'Unassigned';
  const btn =
    'inline-flex items-center gap-1 px-2 py-0.5 rounded-md border border-border bg-card text-[11px] font-medium text-foreground hover:border-foreground/40 disabled:opacity-50';

  return (
    <div className={`flex items-center gap-1.5 flex-wrap ${compact ? 'justify-end' : ''}`}>
      {editing ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setEditing(false);
            if (ownerDraft.trim()) void save({ owner: ownerDraft.trim() });
          }}
          className="flex items-center gap-1"
        >
          <input
            autoFocus
            value={ownerDraft}
            onChange={(e) => setOwnerDraft(e.target.value)}
            onBlur={() => setEditing(false)}
            onKeyDown={(e) => e.key === 'Escape' && setEditing(false)}
            placeholder="Owner name"
            maxLength={120}
            className="w-32 px-1.5 py-0.5 rounded border border-border bg-background text-[11px]"
          />
        </form>
      ) : (
        <button
          disabled={busy}
          onClick={() => {
            setOwnerDraft(unassigned ? '' : task.owner);
            setEditing(true);
          }}
          title="Change owner"
          className={`inline-flex items-center gap-1 text-[11px] hover:underline ${unassigned ? 'text-[var(--severity-danger)]' : 'text-muted-foreground'}`}
        >
          <UserRound className="size-3" />
          {unassigned ? 'Unassigned' : displayOwner(task.owner)}
        </button>
      )}
      {unassigned && me?.userEmail && !editing && (
        <button disabled={busy} className={btn} onClick={() => save({ owner: me.userEmail! })}>
          Assign to me
        </button>
      )}
      {task.status === 'created' && (
        <button disabled={busy} className={btn} onClick={() => save({ status: 'in_progress' })}>
          <Play className="size-3" /> Start
        </button>
      )}
      {task.status === 'in_progress' && (
        <button disabled={busy} className={btn} onClick={() => save({ status: 'done' })}>
          <Check className="size-3" /> Mark done
        </button>
      )}
      {task.status === 'done' && (
        <button disabled={busy} className={btn} onClick={() => save({ status: 'in_progress' })} title="Reopen">
          <RotateCcw className="size-3" /> Reopen
        </button>
      )}
      {err && <span className="text-[11px] text-destructive">{err}</span>}
    </div>
  );
}
