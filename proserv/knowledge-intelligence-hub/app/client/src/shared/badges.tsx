/**
 * Shared display atoms: tier badge, lifecycle status, source label, entity
 * colors. One place so Sanitize, Discover, sign-off, and the document viewer
 * stay visually consistent.
 */
import type { LifecycleState } from './types';

export const ENTITY_COLOR: Record<string, string> = {
  client_name: '#e11d48',
  financials: '#7c3aed',
  person_pii: '#0891b2',
  project_codename: '#d97706',
  // The live sanitize engine also emits these three types.
  number: '#0d9488',
  date: '#ca8a04',
  competitor: '#db2777',
  // Visual regions detected in the page image (charts, figures, tables) — the
  // sanitizer redacts these too, not just text spans.
  chart: '#2563eb',
};

export function entityColor(t: string): string {
  return ENTITY_COLOR[t] ?? '#64748b';
}

export function entityLabel(t: string): string {
  return (
    {
      client_name: 'Client name',
      financials: 'Financials',
      person_pii: 'Personal data',
      project_codename: 'Project codename',
      number: 'Number',
      date: 'Date',
      competitor: 'Company',
      chart: 'Chart / figure',
    }[t] ?? t.replace(/_/g, ' ')
  );
}

/**
 * A short generic placeholder token for the *sanitized* (published) view — the
 * sensitive value is replaced with a neutral token (e.g. "[Client]") rather than
 * blacked out. This is what a governed, reusable asset looks like after
 * sanitization, as opposed to a raw redaction bar.
 */
export function sanitizedToken(t: string): string {
  return (
    {
      client_name: '[Client]',
      financials: '[Figure]',
      person_pii: '[Name]',
      project_codename: '[Project]',
      number: '[Number]',
      date: '[Date]',
      competitor: '[Company]',
      chart: '[Chart]',
    }[t] ?? '[Redacted]'
  );
}

const TIER_LABELS = ['Public', 'Internal', 'Confidential', 'Restricted'];
const TIER_COLORS = ['#64748b', '#0891b2', '#d97706', '#e11d48'];

export function TierBadge({ tier, full }: { tier: number | null; full?: boolean }) {
  if (tier == null) return null;
  const c = TIER_COLORS[tier] ?? '#64748b';
  return (
    <span
      className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium"
      style={{ background: `${c}1a`, color: c }}
    >
      <span className="inline-block size-1.5 rounded-full" style={{ background: c }} />
      {full ? `Tier ${tier} · ${TIER_LABELS[tier]}` : TIER_LABELS[tier]}
    </span>
  );
}

const STATUS_META: Record<LifecycleState, { label: string; color: string }> = {
  in_sanitization: { label: 'In review', color: '#d97706' },
  pending_signoff: { label: 'Awaiting sign-off', color: '#7c3aed' },
  cleared: { label: 'Published', color: '#16a34a' },
  stale: { label: 'Stale', color: '#64748b' },
  retired: { label: 'Retired', color: '#64748b' },
};

export function StatusBadge({ status }: { status: LifecycleState }) {
  const m = STATUS_META[status] ?? { label: status, color: '#64748b' };
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium"
      style={{ background: `${m.color}1a`, color: m.color }}
    >
      <span className="inline-block size-1.5 rounded-full" style={{ background: m.color }} />
      {m.label}
    </span>
  );
}

export function prettySource(s: string | null): string {
  if (!s) return '';
  return (
    {
      meridian_know: 'Meridian KNOW',
      sharepoint_online: 'SharePoint',
      box: 'Box',
      google_workspace: 'Google Workspace',
      imanage_work: 'iManage',
      netdocuments: 'NetDocuments',
    }[s] ?? s
  );
}
