// Client for the Lakebase-backed escalation maker-checker workflow.
export type EscalationStatus = 'DRAFT' | 'PENDING_CHECKER' | 'APPROVED';

export interface Approval {
  role: 'maker' | 'checker';
  approver: string;
  created_at: string;
}

export interface EscalationState {
  memo_id: string;
  status: EscalationStatus;
  approvals: Approval[];
}

export async function getEscalation(memoId: string): Promise<EscalationState> {
  const res = await fetch(`/api/escalations/${encodeURIComponent(memoId)}`);
  if (!res.ok) throw new Error(`status ${res.status}`);
  return res.json();
}

export async function approveEscalation(
  memoId: string,
  role: 'maker' | 'checker',
  approver: string,
): Promise<EscalationState> {
  const res = await fetch(`/api/escalations/${encodeURIComponent(memoId)}/approve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ role, approver }),
  });
  if (!res.ok) throw new Error(`status ${res.status}`);
  return res.json();
}
