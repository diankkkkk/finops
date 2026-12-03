import { Card, CardContent, Skeleton } from '@databricks/appkit-ui/react';
import {
  ShieldCheck,
  ChevronRight,
  TrendingUp,
  TrendingDown,
  CalendarCheck,
  FileText,
  Cpu,
  HeartHandshake,
  Activity as ActivityIcon,
  type LucideIcon,
} from 'lucide-react';
import type { Tone } from '../../lib/format';
import { AgenticIcon } from '../AgenticIcon';

// Palette defined once; every colored element in the relationship screens reads
// from here so tones stay consistent and theme-safe.
export const TONE_CLASSES: Record<Tone, { icon: string; text: string; border: string; bg: string; badge: string }> = {
  critical: {
    icon: 'text-red-500',
    text: 'text-red-600',
    border: 'border-red-200',
    bg: 'bg-red-50/60',
    badge: 'bg-red-50 text-red-700 border-red-200',
  },
  warning: {
    icon: 'text-amber-500',
    text: 'text-amber-700',
    border: 'border-amber-200',
    bg: 'bg-amber-50/60',
    badge: 'bg-amber-50 text-amber-700 border-amber-200',
  },
  positive: {
    icon: 'text-emerald-500',
    text: 'text-emerald-700',
    border: 'border-emerald-200',
    bg: 'bg-emerald-50/60',
    badge: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  },
  neutral: {
    icon: 'text-muted-foreground',
    text: 'text-muted-foreground',
    border: 'border-border',
    bg: 'bg-muted/40',
    badge: 'bg-muted text-muted-foreground border-border',
  },
};

export function KpiCard({
  label,
  value,
  sub,
  tone = 'neutral',
  icon: Icon,
  loading,
  ai,
  onClick,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: Tone;
  icon?: LucideIcon;
  loading?: boolean;
  ai?: boolean;
  /** When supplied (and not loading), the whole card becomes a keyboard-accessible
   *  button that drills into a detail page. Absent → renders static as before. */
  onClick?: () => void;
}) {
  const c = TONE_CLASSES[tone];
  const body = (
    <>
      <div className="flex items-center justify-between">
        <p className="text-xs text-muted-foreground uppercase tracking-wider mb-1 flex items-center gap-1">
          {ai && <AgenticIcon size={12} className="text-primary" />}
          {label}
        </p>
        {Icon && <Icon size={15} strokeWidth={1.75} className={c.icon} />}
      </div>
      <p className={`text-2xl font-semibold ${tone === 'critical' ? c.text : 'text-foreground'}`}>{value}</p>
      {sub && <p className="text-xs text-muted-foreground mt-1">{sub}</p>}
    </>
  );
  const clickable = Boolean(onClick) && !loading;
  return (
    <Card
      className={`shadow-sm ${clickable ? 'cursor-pointer transition-colors hover:border-primary/50 hover:shadow-md' : ''}`}
    >
      <CardContent className="p-0">
        {loading ? (
          <div className="space-y-2 pt-5 pb-4 px-6">
            <Skeleton className="h-3 w-24" />
            <Skeleton className="h-7 w-20" />
            <Skeleton className="h-3 w-28" />
          </div>
        ) : clickable ? (
          <button type="button" onClick={onClick} className="w-full text-left pt-5 pb-4 px-6">
            {body}
          </button>
        ) : (
          <div className="pt-5 pb-4 px-6">{body}</div>
        )}
      </CardContent>
    </Card>
  );
}

export type ConfidenceLevel = 'High' | 'Medium' | 'Low';

// Confidence maps to a tone, a filled-segment count for the mini meter, and an
// explicit (static, non-purgeable) fill class for the filled segments.
const CONFIDENCE_META: Record<ConfidenceLevel, { tone: Tone; filled: number; fill: string }> = {
  High: { tone: 'positive', filled: 3, fill: 'bg-emerald-500' },
  Medium: { tone: 'warning', filled: 2, fill: 'bg-amber-500' },
  Low: { tone: 'neutral', filled: 1, fill: 'bg-muted-foreground' },
};

function ConfidenceMeter({ level }: { level: ConfidenceLevel }) {
  const { tone, filled, fill } = CONFIDENCE_META[level];
  const c = TONE_CLASSES[tone];
  return (
    <span
      className={`inline-flex items-center gap-1.5 text-[10px] px-2 py-0.5 rounded border font-medium ${c.badge}`}
      title={`AI confidence: ${level}`}
    >
      <span className="flex items-end gap-0.5" aria-hidden="true">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className={`w-1 rounded-sm ${i < filled ? fill : 'bg-border'}`}
            style={{ height: `${4 + i * 3}px` }}
          />
        ))}
      </span>
      Confidence: {level}
    </span>
  );
}

export function InsightCard({
  eyebrow,
  title,
  body,
  footLabel,
  footValue,
  tone,
  icon: Icon,
  ctaLabel,
  onClick,
  confidence,
}: {
  eyebrow: string;
  title: string;
  body: string;
  footLabel: string;
  footValue: string;
  tone: Tone;
  icon: LucideIcon;
  ctaLabel: string;
  onClick?: () => void;
  confidence?: ConfidenceLevel;
}) {
  const c = TONE_CLASSES[tone];
  return (
    <Card className={`shadow-sm border ${c.border}`}>
      <CardContent className="pt-5 pb-4 flex flex-col h-full">
        <div className={`w-9 h-9 rounded-full ${c.bg} flex items-center justify-center ${c.icon} mb-3`}>
          <Icon size={18} strokeWidth={1.75} />
        </div>
        <p className={`text-[10px] font-semibold uppercase tracking-wider ${c.text}`}>{eyebrow}</p>
        <p className="text-base font-semibold text-foreground leading-snug mt-0.5">{title}</p>
        <p className="text-sm text-muted-foreground mt-2 leading-snug flex-1">{body}</p>
        <div className="border-t border-border mt-3 pt-3">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="text-xs text-muted-foreground">{footLabel}</p>
              <p className={`text-lg font-semibold ${tone === 'critical' ? c.text : 'text-foreground'}`}>{footValue}</p>
            </div>
            {confidence && (
              <div className="flex-shrink-0 pt-0.5">
                <ConfidenceMeter level={confidence} />
              </div>
            )}
          </div>
        </div>
        <button
          onClick={onClick}
          className="text-xs font-medium text-primary hover:underline flex items-center gap-1 mt-3 cursor-pointer"
        >
          {ctaLabel}
          <ChevronRight size={13} />
        </button>
      </CardContent>
    </Card>
  );
}

const ACTIVITY_ICONS: Record<string, LucideIcon> = {
  meeting: CalendarCheck,
  document: FileText,
  system: Cpu,
  philanthropy: HeartHandshake,
};

export function ActivityTimeline({
  rows,
  loading,
}: {
  rows: Array<{ activity_date: string; event: string; actor: string; icon_type: string }>;
  loading?: boolean;
}) {
  if (loading) return <CardSkeleton rows={4} />;
  if (!rows.length) return <EmptyState message="No recent activity" />;
  return (
    <ul className="space-y-3">
      {rows.map((r, i) => {
        const Icon = ACTIVITY_ICONS[r.icon_type] ?? ActivityIcon;
        return (
          <li key={i} className="flex items-start gap-3">
            <span className="w-7 h-7 rounded-full bg-muted flex items-center justify-center text-muted-foreground flex-shrink-0">
              <Icon size={14} strokeWidth={1.75} />
            </span>
            <div className="flex-1 min-w-0">
              <p className="text-sm text-foreground leading-snug">{r.event}</p>
              <p className="text-xs text-muted-foreground">
                {r.activity_date} · {r.actor}
              </p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function NextBestActionRow({
  title,
  body,
  priority,
  onClick,
}: {
  title: string;
  body: string;
  priority: string;
  onClick?: () => void;
}) {
  // priorityTone imported by caller; keep this component tone-agnostic by mapping here.
  const p = priority.toLowerCase();
  const badge =
    p === 'high'
      ? TONE_CLASSES.critical.badge
      : p === 'medium'
        ? TONE_CLASSES.warning.badge
        : TONE_CLASSES.positive.badge;
  return (
    <button
      onClick={onClick}
      className="w-full text-left flex items-start gap-3 py-3 border-b border-border last:border-0 hover:bg-muted/40 transition-colors cursor-pointer"
    >
      <div className="flex-1 min-w-0">
        <p className="text-sm font-medium text-foreground">{title}</p>
        <p className="text-xs text-muted-foreground mt-0.5 leading-snug">{body}</p>
      </div>
      <span className={`text-[10px] px-2 py-0.5 rounded border font-medium flex-shrink-0 ${badge}`}>
        {priority} Priority
      </span>
    </button>
  );
}

export function RestrictedBadge() {
  return (
    <span className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded border font-medium bg-amber-50 text-amber-700 border-amber-200">
      <ShieldCheck size={11} />
      Restricted
    </span>
  );
}

export function EmptyState({ message }: { message: string }) {
  return <p className="text-sm text-muted-foreground text-center py-6">{message}</p>;
}

export function CardSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-2">
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-10 w-full" />
      ))}
    </div>
  );
}

// Re-export for callers that render a trend glyph next to a KPI.
export { TrendingUp, TrendingDown };
