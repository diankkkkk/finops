/**
 * REST helpers for saved comparison reports (the Reports tab).
 */
import { okOrThrow } from './api';
import type { ReportPayload, SavedReport } from '@/shared/types';

export async function fetchReports(): Promise<SavedReport[]> {
  const res = await okOrThrow(await fetch('/api/reports'), '/api/reports');
  return res.json();
}

export async function saveReport(args: {
  title: string;
  focusClient: string;
  benchName: string;
  payload: ReportPayload;
}): Promise<SavedReport> {
  const res = await okOrThrow(
    await fetch('/api/reports', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args),
    }),
    'POST /api/reports',
  );
  return res.json();
}

export async function shareReport(
  id: string,
  sharedTo: string,
): Promise<SavedReport> {
  const res = await okOrThrow(
    await fetch(`/api/reports/${encodeURIComponent(id)}/share`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sharedTo }),
    }),
    `POST /api/reports/${id}/share`,
  );
  return res.json();
}
