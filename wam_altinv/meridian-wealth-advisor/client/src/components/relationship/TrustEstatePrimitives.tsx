import { Skeleton } from '@databricks/appkit-ui/react';
import { Check, CircleDot, Circle, type LucideIcon } from 'lucide-react';
import type { Tone } from '../../lib/format';
import { TONE_CLASSES, EmptyState } from './RelationshipPrimitives';

// ---- Pure helpers (unit-tested) -------------------------------------------

export function scoreTone(score: number): Tone {
  const n = Number(score);
  if (n >= 80) return 'positive';
  if (n >= 60) return 'warning';
  if (n > 0) return 'critical';
  return 'neutral';
}

export interface BeneficiaryNode {
  person: string;
  role: string;
  relationship_type: string;
  children: BeneficiaryNode[];
}

export function buildBeneficiaryTree(
  rows: Array<{ person: string; role: string; parent_id: string | null; relationship_type: string }>
): BeneficiaryNode[] {
  const byPerson = new Map<string, BeneficiaryNode>();
  for (const r of rows) {
    byPerson.set(r.person, { person: r.person, role: r.role, relationship_type: r.relationship_type, children: [] });
  }
  const roots: BeneficiaryNode[] = [];
  for (const r of rows) {
    const node = byPerson.get(r.person)!;
    const parent = r.parent_id != null ? byPerson.get(r.parent_id) : undefined;
    if (parent) parent.children.push(node);
    else roots.push(node); // root, or defensive fallback for an unknown parent_id
  }
  return roots;
}

// ---- Presentational primitives --------------------------------------------

export function PriorityGauge({ score, max = 100 }: { score: number; max?: number }) {
  const tone = scoreTone(score);
  const pct = Math.max(0, Math.min(1, Number(score) / max));
  const R = 52;
  const C = 2 * Math.PI * R;
  const stroke =
    tone === 'positive' ? '#4f8f96' : tone === 'warning' ? '#c9a06a' : tone === 'critical' ? '#dc2626' : '#8b7fa8';
  return (
    <div className="flex items-center justify-center py-2">
      <div className="relative w-32 h-32">
        <svg viewBox="0 0 120 120" className="w-full h-full -rotate-90">
          <circle cx="60" cy="60" r={R} fill="none" stroke="var(--muted)" strokeWidth="10" />
          <circle
            cx="60"
            cy="60"
            r={R}
            fill="none"
            stroke={stroke}
            strokeWidth="10"
            strokeLinecap="round"
            strokeDasharray={C}
            strokeDashoffset={C * (1 - pct)}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-3xl font-semibold text-foreground tabular-nums">{score}</span>
          <span className="text-xs text-muted-foreground">/{max}</span>
        </div>
      </div>
    </div>
  );
}

export function Tabs({ tabs, active, onSelect }: { tabs: string[]; active: string; onSelect: (t: string) => void }) {
  return (
    <div className="flex items-center gap-4 border-b border-border">
      {tabs.map((t) => (
        <button
          key={t}
          type="button"
          onClick={() => onSelect(t)}
          className={`text-sm pb-2 -mb-px border-b-2 cursor-pointer transition-colors ${
            t === active
              ? 'border-primary text-foreground font-medium'
              : 'border-transparent text-muted-foreground hover:text-foreground'
          }`}
        >
          {t}
        </button>
      ))}
    </div>
  );
}

export function ManagedVsHeldBar({ managed, heldAway }: { managed: number; heldAway: number }) {
  const total = Math.max(1, Number(managed) + Number(heldAway));
  const mPct = (Number(managed) / total) * 100;
  const hPct = 100 - mPct;
  return (
    <div className="space-y-2">
      <div className="flex h-2.5 rounded-full overflow-hidden bg-muted">
        <div className="h-full bg-brand-navy" style={{ width: `${mPct}%` }} />
        <div className="h-full bg-muted-foreground/40" style={{ width: `${hPct}%` }} />
      </div>
      <div className="flex items-center justify-between text-xs">
        <span className="flex items-center gap-1.5 text-muted-foreground">
          <span className="w-2 h-2 rounded-full bg-brand-navy inline-block" /> Managed{' '}
          <span className="text-foreground">({mPct.toFixed(0)}%)</span>
        </span>
        <span className="flex items-center gap-1.5 text-muted-foreground">
          <span className="w-2 h-2 rounded-full bg-muted-foreground/40 inline-block" /> Held-Away{' '}
          <span className="text-foreground">({hPct.toFixed(0)}%)</span>
        </span>
      </div>
    </div>
  );
}

const STEP_ICON: Record<string, LucideIcon> = {
  complete: Check,
  done: Check,
  in_progress: CircleDot,
  active: CircleDot,
};

export function EstateStepper({ rows }: { rows: Array<{ milestone: string; status: string; due_date: string }> }) {
  if (!rows.length) return <EmptyState message="No estate workflow" />;
  return (
    <ul className="space-y-3">
      {rows.map((r, i) => {
        const s = (r.status ?? '').toLowerCase();
        const Icon = STEP_ICON[s] ?? Circle;
        const done = s === 'complete' || s === 'done';
        const active = s === 'in_progress' || s === 'active';
        return (
          <li key={i} className="flex items-center gap-3">
            <span
              className={`w-6 h-6 rounded-full flex items-center justify-center flex-shrink-0 ${
                done ? 'bg-emerald-500 text-white' : active ? 'text-primary' : 'text-muted-foreground'
              }`}
            >
              <Icon size={done ? 14 : 18} strokeWidth={done ? 3 : 1.75} />
            </span>
            <div className="flex-1 flex items-center justify-between min-w-0">
              <span className={`text-sm ${active ? 'font-medium text-foreground' : 'text-foreground'}`}>
                {r.milestone}
              </span>
              <span className="text-xs text-muted-foreground ml-2 flex-shrink-0">{r.due_date}</span>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function ProactiveAgentsPanel({
  rows,
  loading,
  horizontal,
}: {
  rows: Array<{ name: string; status: string; scope: string; last_run: string; output_type: string }>;
  loading?: boolean;
  /** Lay the agents out as a horizontal grid of cells (full-width card) rather than a vertical list. */
  horizontal?: boolean;
}) {
  if (loading) {
    return (
      <div className={horizontal ? 'grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3' : 'space-y-2'}>
        {Array.from({ length: horizontal ? 5 : 3 }).map((_, i) => (
          <Skeleton key={i} className="h-16 w-full" />
        ))}
      </div>
    );
  }
  if (!rows.length) return <EmptyState message="No proactive agents" />;

  if (horizontal) {
    return (
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
        {rows.map((r, i) => {
          const isRec = (r.output_type ?? '').toLowerCase().includes('recommend');
          const badge = isRec ? TONE_CLASSES.warning.badge : TONE_CLASSES.positive.badge;
          return (
            <div key={i} className="rounded-lg border border-border p-3 space-y-1">
              <div className="flex items-start justify-between gap-2">
                <p className="text-sm font-medium text-foreground leading-snug">{r.name}</p>
                <span className={`text-[10px] px-2 py-0.5 rounded border font-medium flex-shrink-0 ${badge}`}>
                  {r.output_type}
                </span>
              </div>
              <p className="text-xs text-muted-foreground">{r.scope}</p>
              <p className="text-[10px] text-muted-foreground">Updated {r.last_run}</p>
            </div>
          );
        })}
      </div>
    );
  }

  return (
    <ul className="space-y-3">
      {rows.map((r, i) => {
        const isRec = (r.output_type ?? '').toLowerCase().includes('recommend');
        const badge = isRec ? TONE_CLASSES.warning.badge : TONE_CLASSES.positive.badge;
        return (
          <li
            key={i}
            className="flex items-start justify-between gap-2 border-b border-border last:border-0 pb-3 last:pb-0"
          >
            <div className="min-w-0">
              <p className="text-sm font-medium text-foreground">{r.name}</p>
              <p className="text-xs text-muted-foreground truncate">{r.scope}</p>
              <p className="text-[10px] text-muted-foreground mt-0.5">Updated {r.last_run}</p>
            </div>
            <span className={`text-[10px] px-2 py-0.5 rounded border font-medium flex-shrink-0 ${badge}`}>
              {r.output_type}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
