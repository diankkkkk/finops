/**
 * Workbench result export — CSV only.
 *
 * The Excel (xlsx) path used to live here; it was dropped to slim the
 * production install (xlsx + transitive deps were ~7MB). For the demo,
 * CSV covers the actual export need; Excel users can open the CSV in
 * Excel and re-save. If a future demo really wants .xlsx, prefer a
 * server-side generation step over shipping xlsx to the browser.
 */

import Papa from "papaparse";

interface Column {
  name: string;
  type_name: string;
  type_text: string;
  position: number;
}

export function exportToCSV(
  columns: Column[],
  data: unknown[][],
  filename: string = "export",
): void {
  const headers = columns.map((col) => col.name);
  const csv = Papa.unparse([headers, ...data]);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  downloadBlob(blob, `${filename}.csv`);
}

/** Alias kept so existing call sites (Excel button) don't break — emits
 *  a CSV under a .csv name regardless of what the caller asked for. */
export function exportToExcel(
  columns: Column[],
  data: unknown[][],
  filename: string = "export",
): void {
  exportToCSV(columns, data, filename);
}

function downloadBlob(blob: Blob, filename: string): void {
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  window.URL.revokeObjectURL(url);
}
