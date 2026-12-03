/**
 * VP finding tiles: severity, one big number, a one-line finding, the fix →
 * estimated impact, the computed evidence strength (evidence_pct + what it
 * measures) and an Open link into the investigation.
 */
import type { ReactNode } from 'react';
import { ArrowRight } from 'lucide-react';
import { dockController } from '@/chat/dockController';
import type { VpFinding } from './vpData';


const SEV_LABEL: Record<string, string> = {
  'MARGIN EROSION': 'Margin Erosion',
  'DELIVERY-RISK CONCENTRATION': 'Delivery Risk',
  'GROWTH OPPORTUNITY': 'Growth Opportunity',
};
const SEV_COLOR: Record<string, string> = {
  'MARGIN EROSION': 'var(--severity-danger)',
  'DELIVERY-RISK CONCENTRATION': 'var(--warning-subtle-foreground)',
  'GROWTH OPPORTUNITY': 'var(--success-subtle-foreground)',
};


const open = (f: VpFinding) => dockController.newAndSend(`Open the investigation: ${f.title}`);

function Sev({ f }: { f: VpFinding }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.12em]" style={{ color: SEV_COLOR[f.severity] }}>
      <span className="size-2 rounded-full" style={{ background: SEV_COLOR[f.severity] }} />
      {SEV_LABEL[f.severity]}
    </span>
  );
}

function Evidence({ f }: { f: VpFinding }) {
  if (f.evidencePct == null) return null;
  const pct = Math.round(f.evidencePct);
  return (
    <div>
      <div className="flex items-center gap-2">
        <div className="flex-1 h-1.5 rounded-full bg-muted overflow-hidden">
          <div className="h-full rounded-full" style={{ width: `${pct}%`, background: SEV_COLOR[f.severity] }} />
        </div>
        <span className="text-[11px] font-semibold text-muted-foreground tabular-nums">{pct}%</span>
      </div>
      {f.evidenceLabel && (
        <div className="text-[11px] text-muted-foreground mt-0.5">Evidence: {pct}% {f.evidenceLabel}</div>
      )}
    </div>
  );
}

function OpenLink({ f, children = 'Open' }: { f: VpFinding; children?: ReactNode }) {
  return (
    <button onClick={() => open(f)} className="inline-flex items-center gap-1 text-xs font-semibold hover:opacity-80" style={{ color: SEV_COLOR[f.severity] }}>
      {children} <ArrowRight className="size-3.5" />
    </button>
  );
}

export function ImpactCards({ items }: { items: VpFinding[] }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {items.map((f) => (
        <div key={f.id} className="rounded-xl border border-border bg-card p-4 flex flex-col gap-3 border-t-[3px]" style={{ borderTopColor: SEV_COLOR[f.severity] }}>
          <Sev f={f} />
          <div>
            <div className="text-3xl font-semibold tracking-tight tabular-nums" style={{ color: SEV_COLOR[f.severity] }}>{f.metric}</div>
            <div className="text-xs text-muted-foreground">{f.metricLabel}</div>
          </div>
          <div className="text-sm font-medium text-foreground flex-1">{f.short}</div>
          <div className="text-xs">
            <span className="text-muted-foreground">Fix → </span>
            <span className="font-semibold text-[var(--success-subtle-foreground)]">{f.impact}</span>
          </div>
          <Evidence f={f} />
          <div><OpenLink f={f} /></div>
        </div>
      ))}
    </div>
  );
}

