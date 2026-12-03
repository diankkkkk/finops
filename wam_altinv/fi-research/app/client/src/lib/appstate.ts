// Client for the Lakebase-backed saved experiments + audit log.

export interface SavedExperiment {
  id: number;
  run_id: string;
  universe: string | null;
  lookback_days: number | null;
  objective: string | null;
  nlp_signals: boolean | null;
  sharpe: number | null;
  turnover_pct: number | null;
  note: string | null;
  saved_by: string | null;
  created_at: string;
}

export interface AuditEntry {
  actor: string;
  action: string;
  detail: string | null;
  source_ref: string | null;
  created_at: string;
}

export async function listSavedExperiments(): Promise<SavedExperiment[]> {
  const res = await fetch('/api/saved-experiments');
  if (!res.ok) throw new Error(`status ${res.status}`);
  return res.json();
}

export async function saveExperiment(body: {
  run_id: string;
  universe?: string;
  lookback_days?: number;
  objective?: string;
  nlp_signals?: boolean;
  sharpe?: number;
  turnover_pct?: number;
  note?: string;
}): Promise<SavedExperiment[]> {
  const res = await fetch('/api/saved-experiments', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`status ${res.status}`);
  return res.json();
}

export async function listAuditLog(context: string): Promise<AuditEntry[]> {
  const res = await fetch(`/api/audit-log?context=${encodeURIComponent(context)}`);
  if (!res.ok) throw new Error(`status ${res.status}`);
  return res.json();
}
