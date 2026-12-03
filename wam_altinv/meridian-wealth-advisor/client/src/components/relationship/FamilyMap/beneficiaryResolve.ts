export type BeneficiaryStatus = 'Confirmed' | 'Agent-Proposed' | 'Pass-through' | 'Removed';

export interface Beneficiary {
  household_id: string;
  person_key: string;
  person: string;
  role: string;
  parent_key: string | null;
  relationship_type: string;
  relationship: string;
  date_of_birth: string;
  age: number;
  status: BeneficiaryStatus;
  entitlement: string;
  entitlement_pct: number | null;
  linked_trust_id: string | null;
  source_document_id: string | null;
  source_article: string | null;
  notes: string;
}

export interface BeneficiaryEdit {
  person_key: string;
  edit_type: 'add' | 'edit' | 'remove' | 'confirm';
  patch: Partial<Beneficiary>;
  edited_at: string;
}

export interface BeneficiaryAlert {
  alert_id: string;
  household_id: string;
  trigger: string;
  severity: 'High' | 'Moderate' | 'Low';
  title: string;
  body: string;
  affected_persons: string[];
  source_document_id: string | null;
  source_article: string | null;
  proposed_person: Partial<Beneficiary> | null;
}

export interface RawAlertRow {
  alert_id: string; household_id: string; trigger: string; severity: string;
  title: string; body: string; affected_persons: string;
  source_document_id: string | null; source_article: string | null;
  proposed_person_json: string | null;
}

export function resolveBeneficiaries(seed: Beneficiary[], edits: BeneficiaryEdit[]): Beneficiary[] {
  const byKey = new Map<string, Beneficiary>();
  for (const b of seed) byKey.set(b.person_key, { ...b });

  const ordered = [...edits].sort((a, b) => a.edited_at.localeCompare(b.edited_at));
  const removed = new Set<string>();
  for (const e of ordered) {
    if (e.edit_type === 'remove') { removed.add(e.person_key); continue; }
    removed.delete(e.person_key);
    const existing = byKey.get(e.person_key);
    if (existing) byKey.set(e.person_key, { ...existing, ...e.patch });
    else if (e.patch.person_key) byKey.set(e.person_key, { ...(e.patch as Beneficiary) });
  }
  for (const k of removed) byKey.delete(k);
  return [...byKey.values()];
}

const SEVERITIES: ReadonlySet<BeneficiaryAlert['severity']> = new Set(['High', 'Moderate', 'Low']);

// Coerce an arbitrary DB string to a known severity; anything unrecognized
// falls back to 'Moderate' so downstream tone lookups never miss (avoids a
// TONE_CLASSES[undefined] crash in ReconciliationStrip).
function normalizeSeverity(raw: string): BeneficiaryAlert['severity'] {
  return SEVERITIES.has(raw as BeneficiaryAlert['severity']) ? (raw as BeneficiaryAlert['severity']) : 'Moderate';
}

export function parseAlerts(rows: RawAlertRow[]): BeneficiaryAlert[] {
  return rows.map((r) => ({
    alert_id: r.alert_id,
    household_id: r.household_id,
    trigger: r.trigger,
    severity: normalizeSeverity(r.severity),
    title: r.title,
    body: r.body,
    affected_persons: safeJson<string[]>(r.affected_persons, []) ?? [],
    source_document_id: r.source_document_id,
    source_article: r.source_article,
    proposed_person: r.proposed_person_json ? safeJson<Partial<Beneficiary>>(r.proposed_person_json, null) : null,
  }));
}

export function matchTrigger(alerts: BeneficiaryAlert[], trigger: string): BeneficiaryAlert | undefined {
  return alerts.find((a) => a.trigger === trigger);
}

export function resolveDownstreamImpact(people: Beneficiary[], personKey: string): string[] {
  const childrenOf = new Map<string, string[]>();
  for (const b of people) {
    if (b.parent_key) {
      const arr = childrenOf.get(b.parent_key) ?? [];
      arr.push(b.person_key);
      childrenOf.set(b.parent_key, arr);
    }
  }
  const out: string[] = [];
  const walk = (key: string) => {
    for (const child of childrenOf.get(key) ?? []) { out.push(child); walk(child); }
  };
  walk(personKey);
  return out;
}

function safeJson<T>(raw: string | null, fallback: T | null): T | null {
  if (!raw) return fallback;
  try { return JSON.parse(raw) as T; } catch { return fallback; }
}
