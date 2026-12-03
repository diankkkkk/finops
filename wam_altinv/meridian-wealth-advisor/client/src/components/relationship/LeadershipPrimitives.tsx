import { useEffect, useRef, useState } from 'react';
import { Card, CardContent, DonutChart } from '@databricks/appkit-ui/react';
import { Info, Sparkles, TrendingUp, TrendingDown, X, type LucideIcon } from 'lucide-react';
import { TONE_CLASSES } from './RelationshipPrimitives';
import { fmtSignedPct, type Tone } from '../../lib/format';

// ── Types ───────────────────────────────────────────────────────────────────

export interface KpiRow {
  advisor_id: string;
  metric: string;
  value: string;
  delta: string;
  vs_target: string;
  period: string;
}

export interface LegendDatum {
  label: string;
  value: string;
  color: string;
}

// ── Pure helpers (unit-tested) ──────────────────────────────────────────────

export function pivotKpis(rows: KpiRow[]): Record<string, KpiRow> {
  const map: Record<string, KpiRow> = {};
  for (const r of rows) map[r.metric] = r;
  return map;
}

export function donutData<T extends Record<string, unknown>>(
  rows: T[],
  colorFor: (row: T, index: number) => string
): Array<T & { itemStyle: { color: string; borderWidth: number; borderColor: string } }> {
  return rows.map((row, i) => ({
    ...row,
    itemStyle: { color: colorFor(row, i), borderWidth: 2, borderColor: 'var(--card)' },
  }));
}

export function toneForOutlook(status: string): Tone {
  const s = (status ?? '').toLowerCase();
  if (s === 'strong' || s === 'healthy' || s === 'stable') return 'positive';
  if (s === 'improving') return 'neutral';
  return 'neutral';
}

export function latestRow<T>(rows: T[], key: keyof T): T | undefined {
  if (!rows.length) return undefined;
  return rows.reduce((best, r) => (Number(r[key]) > Number(best[key]) ? r : best));
}

// ── Components ──────────────────────────────────────────────────────────────

/** image5 KPI card: label + info dot, big value, green ↑delta line, footer row.
 *  When `onClick` is supplied the whole card becomes a button (cursor-pointer +
 *  hover ring) that drills into a detail page; otherwise it renders static. */
export function LeadershipKpiCard({
  label,
  value,
  delta,
  vsTarget,
  icon: Icon,
  onClick,
}: {
  label: string;
  value: string;
  delta: string;
  vsTarget: string;
  icon?: LucideIcon;
  onClick?: () => void;
}) {
  // vsTarget is a pre-formatted display string ("vs Plan 105%"); split the
  // trailing token as the right-aligned emphasis, rest as the left label.
  const parts = vsTarget.split(' ');
  const emphasis = parts.length > 1 ? parts[parts.length - 1] : '';
  const caption = parts.length > 1 ? parts.slice(0, -1).join(' ') : vsTarget;
  const down = delta.trim().startsWith('-') || delta.trim().startsWith('↓');
  const clickable = Boolean(onClick);
  return (
    <Card
      className={`shadow-sm ${clickable ? 'cursor-pointer transition-colors hover:border-primary/50 hover:shadow-md' : ''}`}
    >
      <CardContent className="p-0 h-full">
        {clickable ? (
          <button type="button" onClick={onClick} className="w-full h-full text-left pt-5 pb-4 px-6">
            <LeadershipKpiBody
              Icon={Icon}
              label={label}
              value={value}
              delta={delta}
              down={down}
              caption={caption}
              emphasis={emphasis}
              clickable
            />
          </button>
        ) : (
          <div className="pt-5 pb-4 px-6">
            <LeadershipKpiBody
              Icon={Icon}
              label={label}
              value={value}
              delta={delta}
              down={down}
              caption={caption}
              emphasis={emphasis}
              clickable={false}
            />
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/** Shared inner layout for LeadershipKpiCard (static + clickable variants). */
function LeadershipKpiBody({
  Icon,
  label,
  value,
  delta,
  down,
  caption,
  emphasis,
  clickable,
}: {
  Icon?: LucideIcon;
  label: string;
  value: string;
  delta: string;
  down: boolean;
  caption: string;
  emphasis: string;
  clickable: boolean;
}) {
  return (
    <>
      <div className="flex items-center gap-1.5 mb-1">
        {Icon && <Icon size={15} strokeWidth={1.75} className="text-muted-foreground" />}
        <p className="text-xs text-muted-foreground font-medium">{label}</p>
        <Info size={12} className="text-muted-foreground/50" />
      </div>
      <p className="text-2xl font-semibold text-foreground">{value}</p>
      <p
        className={`text-xs mt-1 flex items-center gap-1 ${down ? TONE_CLASSES.critical.text : TONE_CLASSES.positive.text}`}
      >
        {down ? <TrendingDown size={12} /> : <TrendingUp size={12} />}
        {delta}
      </p>
      <div className="flex items-center justify-between border-t border-border mt-3 pt-2">
        <span className="text-[11px] text-muted-foreground">{caption}</span>
        <span className="text-[11px] font-semibold text-foreground">
          {emphasis}
          {clickable && <span className="ml-1 text-primary">→</span>}
        </span>
      </div>
    </>
  );
}

/** Headline metric with a decorative inline sparkline (trend-shape only). */
export function MetricSpark({
  label,
  value,
  delta,
  spark,
}: {
  label: string;
  value: string;
  delta: number;
  spark: number[];
}) {
  const w = 64;
  const h = 20;
  const max = Math.max(...spark);
  const min = Math.min(...spark);
  const span = max - min || 1;
  const pts = spark.map((v, i) => `${(i / (spark.length - 1)) * w},${h - ((v - min) / span) * h}`).join(' ');
  return (
    <div className="flex-1 min-w-0">
      {/* Reserve two lines with tight leading so a wrapping label (e.g. "Next Best
          Actions") keeps "Actions" directly under "Next Best" and every column's
          value + sparkline stay in horizontal alignment across the row. */}
      <p className="text-[11px] text-muted-foreground leading-tight min-h-[1.75rem]">{label}</p>
      <div className="flex items-baseline gap-1.5">
        <span className="text-lg font-semibold text-foreground">{value}</span>
        <span className="text-[11px] text-emerald-600 font-medium">{fmtSignedPct(delta)}</span>
      </div>
      {/* decorative sparkline — trend shape only, no axis or data binding */}
      <svg viewBox={`0 0 ${w} ${h}`} className="w-16 h-5 mt-0.5" preserveAspectRatio="none">
        <polyline
          points={pts}
          fill="none"
          stroke="var(--primary)"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
    </div>
  );
}

/** Donut with a right-side legend and a centered total + caption overlay. */
export function DonutWithLegend({
  data,
  centerValue,
  centerCaption,
  legend,
}: {
  data: Array<Record<string, unknown>>;
  centerValue: string;
  centerCaption: string;
  legend: LegendDatum[];
}) {
  // AppKit's DonutChart discards per-datum itemStyle and colors slices from its
  // own palette in data order. Pass the slice colors explicitly (in the same
  // order as `data`) so the ring matches the legend exactly. Prefer the color
  // embedded on each datum, falling back to the legend by position.
  const sliceColors = data.map(
    (d, i) =>
      // Literal hex fallback — ECharts cannot resolve CSS `var()` tokens.
      (d.itemStyle as { color?: string } | undefined)?.color ?? legend[i]?.color ?? '#22c7d6'
  );
  return (
    <div className="flex items-center gap-4">
      <div className="relative w-[140px] h-[140px] flex-shrink-0">
        {/* AppKit hardcodes the pie series center at ["60%","50%"] (it reserves
            left space for a legend we don't render), so the ring always draws
            at 60% horizontal / 50% vertical of the chart box. Rather than shift
            the ring, we position the overlay to match that hardcoded center. */}
        <DonutChart
          data={data}
          colors={sliceColors}
          showLegend={false}
          showLabels={false}
          innerRadius={55}
          height={140}
        />
        <div className="absolute left-[60%] top-1/2 -translate-x-1/2 -translate-y-1/2 flex flex-col items-center text-center pointer-events-none">
          <span className="text-base font-semibold text-foreground">{centerValue}</span>
          <span className="text-[10px] text-muted-foreground">{centerCaption}</span>
        </div>
      </div>
      <ul className="flex-1 space-y-1.5">
        {legend.map((d) => (
          <li key={d.label} className="flex items-center justify-between text-xs">
            <span className="flex items-center gap-1.5 text-muted-foreground">
              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: d.color }} />
              {d.label}
            </span>
            <span className="font-medium text-foreground">{d.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Labeled 0–100 horizontal progress bar. */
export function CoverageBar({ label, pct }: { label: string; pct: number }) {
  const clamped = Math.max(0, Math.min(100, pct));
  return (
    <div>
      <div className="flex items-center justify-between text-xs mb-1">
        <span className="text-muted-foreground">{label}</span>
        <span className="font-semibold text-foreground">{clamped}%</span>
      </div>
      <div className="h-2 rounded-full bg-muted overflow-hidden">
        <div className="h-full rounded-full bg-primary" style={{ width: `${clamped}%` }} />
      </div>
      <div className="flex justify-between text-[10px] text-muted-foreground mt-0.5">
        <span>0%</span>
        <span>100%</span>
      </div>
    </div>
  );
}

/** A single line of evidence backing an AI insight. */
export interface EvidenceItem {
  /** Short metric / signal name (e.g. "Meetings Held"). */
  label: string;
  /** The value or observation that supports the insight. */
  detail: string;
  /** Where the signal comes from (e.g. "leadership_activity_metrics"). */
  source: string;
}

/** "✨ AI Insight … [Evidence]" footer. When `evidence` is supplied the Evidence
 *  button opens a populated slide-over/modal; otherwise it stays inert. */
export function AiInsightFooter({
  text,
  evidence,
  title,
}: {
  text: string;
  evidence?: EvidenceItem[];
  title?: string;
}) {
  const [open, setOpen] = useState(false);
  const hasEvidence = Boolean(evidence && evidence.length);
  return (
    <div className="border-t border-border mt-3 pt-3">
      <div className="flex items-center justify-between mb-1">
        <span className="flex items-center gap-1 text-[11px] font-semibold text-primary">
          <Sparkles size={12} /> AI Insight
        </span>
        <button
          type="button"
          onClick={hasEvidence ? () => setOpen(true) : undefined}
          className={`text-[10px] px-1.5 py-0.5 rounded border border-border font-medium ${
            hasEvidence
              ? 'bg-muted text-foreground hover:bg-muted/70 hover:border-primary/50 cursor-pointer'
              : 'bg-muted text-muted-foreground'
          }`}
        >
          Evidence
        </button>
      </div>
      <p className="text-[11px] text-muted-foreground leading-snug">{text}</p>
      {hasEvidence && open && (
        <EvidencePopout
          title={title ?? 'AI Insight'}
          insight={text}
          evidence={evidence as EvidenceItem[]}
          onClose={() => setOpen(false)}
        />
      )}
    </div>
  );
}

/** Slide-over panel showing the evidence behind an AI insight. Closes on Escape
 *  and on outside-click (click on the backdrop). Fixed-position overlay so it
 *  escapes the card's overflow/stacking context. */
export function EvidencePopout({
  title,
  insight,
  evidence,
  onClose,
}: {
  title: string;
  insight: string;
  evidence: EvidenceItem[];
  onClose: () => void;
}) {
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/40"
      role="dialog"
      aria-modal="true"
      aria-label={`Evidence for ${title}`}
      onMouseDown={(e) => {
        // Backdrop click (outside the panel) closes.
        if (!panelRef.current?.contains(e.target as Node)) onClose();
      }}
    >
      <div
        ref={panelRef}
        className="h-full w-full max-w-md bg-card border-l border-border shadow-xl flex flex-col animate-in slide-in-from-right"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div>
            <div className="flex items-center gap-1.5 text-primary">
              <Sparkles size={14} />
              <span className="text-xs font-semibold uppercase tracking-wider">Evidence</span>
            </div>
            <h3 className="text-base font-semibold text-foreground mt-1">{title}</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close evidence panel"
            className="text-muted-foreground hover:text-foreground rounded p-1 hover:bg-muted"
          >
            <X size={16} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
          <div className="rounded-lg bg-primary/5 border border-primary/20 p-3">
            <p className="text-[11px] font-semibold text-primary mb-1">AI Insight</p>
            <p className="text-sm text-foreground leading-snug">{insight}</p>
          </div>

          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground mb-2">
              Supporting signals
            </p>
            <ul className="space-y-2.5">
              {evidence.map((ev, i) => (
                <li key={i} className="rounded-lg border border-border p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-foreground">{ev.label}</span>
                    <span className="text-[10px] font-mono text-muted-foreground bg-muted rounded px-1.5 py-0.5">
                      Firm Book Analytics
                    </span>
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-snug mt-1">{ev.detail}</p>
                </li>
              ))}
            </ul>
          </div>

          <p className="text-[10px] text-muted-foreground leading-snug border-t border-border pt-3">
            Evidence is derived from live book analytics and agentic signal aggregation. Figures are representative demo
            values.
          </p>
        </div>
      </div>
    </div>
  );
}

/** Key Outlook Indicators: label → tone-colored status. */
export function OutlookIndicatorList({ rows }: { rows: Array<{ indicator: string; status: string }> }) {
  return (
    <ul className="space-y-2">
      {rows.map((r) => (
        <li
          key={r.indicator}
          className="flex items-center justify-between text-xs border-b border-border last:border-0 pb-2 last:pb-0"
        >
          <span className="text-muted-foreground">{r.indicator}</span>
          <span className={`font-semibold ${TONE_CLASSES[toneForOutlook(r.status)].text}`}>{r.status}</span>
        </li>
      ))}
    </ul>
  );
}
