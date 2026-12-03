// Client for the live dataset preview (/api/datasets/:id/preview).

export interface DatasetColumn {
  name: string;
  type: string;
}

export interface DatasetPreview {
  table: string;
  schema: DatasetColumn[];
  rows: unknown[][];
  rowCount: number | null;
  fetchedAt: string;
}

export async function fetchDatasetPreview(id: string): Promise<DatasetPreview> {
  const res = await fetch(`/api/datasets/${encodeURIComponent(id)}/preview`);
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(body.error ?? `status ${res.status}`);
  }
  return res.json();
}
