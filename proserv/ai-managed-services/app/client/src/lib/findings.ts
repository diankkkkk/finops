/**
 * REST helpers for the Service Delivery Intelligence cockpit — findings,
 * the client scorecard, finding detail, and the activity feed.
 */
import { okOrThrow } from './api';
import type {
  ClientScorecard,
  Finding,
  FindingDetail,
  FindingStatus,
  FindingsSummary,
  Investigation,
} from '@/shared/types';

export async function fetchFindings(
  filters: { status?: FindingStatus; client?: string } = {},
): Promise<Finding[]> {
  const qs = new URLSearchParams();
  if (filters.status) qs.set('status', filters.status);
  if (filters.client) qs.set('client', filters.client);
  const res = await okOrThrow(await fetch(`/api/findings?${qs}`), '/api/findings');
  return res.json();
}

export async function fetchFinding(id: string): Promise<FindingDetail> {
  const res = await okOrThrow(
    await fetch(`/api/findings/${encodeURIComponent(id)}`),
    `/api/findings/${id}`,
  );
  return res.json();
}

export async function fetchFindingsSummary(): Promise<FindingsSummary> {
  const res = await okOrThrow(
    await fetch('/api/findings/summary'),
    '/api/findings/summary',
  );
  return res.json();
}

export async function fetchScorecard(): Promise<ClientScorecard[]> {
  const res = await okOrThrow(await fetch('/api/scorecard'), '/api/scorecard');
  return res.json();
}

export async function fetchInvestigations(): Promise<Investigation[]> {
  const res = await okOrThrow(await fetch('/api/investigations'), '/api/investigations');
  return res.json();
}

/** Per-action Approve: creates the remediation task for one recommended action. */
export async function approveAction(findingId: string, pathId: string): Promise<void> {
  const url = `/api/findings/${encodeURIComponent(findingId)}/paths/${encodeURIComponent(pathId)}/approve`;
  await okOrThrow(await fetch(url, { method: 'POST' }), url);
}

export async function fetchTasks(): Promise<import('@/shared/types').TaskBoardRow[]> {
  const res = await okOrThrow(await fetch('/api/tasks'), '/api/tasks');
  return res.json();
}

/** Update a task's status and/or owner (logged to the finding's decision log). */
export async function updateTask(
  id: string,
  patch: { status?: 'created' | 'in_progress' | 'done'; owner?: string },
): Promise<void> {
  const url = `/api/tasks/${encodeURIComponent(id)}`;
  await okOrThrow(
    await fetch(url, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(patch) }),
    url,
  );
}
