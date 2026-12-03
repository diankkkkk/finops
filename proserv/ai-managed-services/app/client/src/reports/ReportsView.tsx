/**
 * Reports — the saved comparison-report history.
 *
 * Every report generated on the Benchmarking page is persisted to Lakebase
 * (app.reports) with a self-contained snapshot. The Delivery Manager comes
 * here to reopen a past report, re-download it (print → PDF), or re-share it
 * over email (mocked — records who/when, nothing actually leaves the app).
 */
import { useCallback, useEffect, useState } from 'react';
import { FileText, Download, Mail } from 'lucide-react';
import { fetchReports, shareReport } from '@/lib/reports';
import { useSession } from '@/lib/api';
import { buildReportHtml, openOrDownloadReport } from '@/benchmarking/reportDoc';
import type { SavedReport } from '@/shared/types';
import { titleCase } from '@/lib/titleCase';

export function ReportsView() {
  const { me } = useSession();
  const [reports, setReports] = useState<SavedReport[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(() => {
    fetchReports()
      .then((r) => {
        setReports(r);
        setLoaded(true);
      })
      .catch((e) => {
        setError(String(e?.message ?? e));
        setLoaded(true);
      });
  }, []);
  useEffect(() => load(), [load]);

  const userEmail = me?.userName ?? 'you@databricks.com';

  const onDownload = (r: SavedReport) => {
    const html = buildReportHtml(r.payload, r.createdBy || userEmail);
    openOrDownloadReport(html, `comparison-report-${r.focusClient}`);
  };

  const onShare = async (r: SavedReport) => {
    try {
      const updated = await shareReport(r.id, userEmail);
      setReports((prev) => prev.map((x) => (x.id === r.id ? updated : x)));
    } catch {
      /* ignore — demo */
    }
  };

  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-6 sm:py-10">
        <div className="mb-5">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--severity-danger)] mb-1">
            Saved Packs
          </div>
          <h1 className="display text-4xl font-semibold tracking-tight text-foreground">
            Reports
          </h1>
          <p className="text-muted-foreground max-w-2xl mt-2">
            Comparison reports generated from Client Benchmarking. Reopen,
            re-download, or re-share any previous pack.
          </p>
        </div>

        {error && (
          <div className="rounded-lg border border-destructive/40 bg-destructive/5 px-4 py-3 text-sm text-destructive mb-4">
            {error}
          </div>
        )}

        {loaded && reports.length === 0 && !error && (
          <div className="rounded-xl border border-border bg-card px-6 py-14 text-center">
            <FileText className="size-7 mx-auto text-muted-foreground mb-3" />
            <div className="text-sm font-medium text-foreground mb-1">
              No reports yet
            </div>
            <div className="text-sm text-muted-foreground">
              Generate one from Client Benchmarking → “Get comparison report”.
            </div>
          </div>
        )}

        <div className="space-y-3">
          {reports.map((r) => (
            <div
              key={r.id}
              className="rounded-xl border border-border bg-card p-4 sm:p-5 flex items-start gap-4"
            >
              <span className="size-10 rounded-lg flex items-center justify-center shrink-0 bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]">
                <FileText className="size-5" />
              </span>
              <div className="min-w-0 flex-1">
                <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                  Comparison report
                </div>
                <div className="text-base font-semibold text-foreground truncate">
                  {titleCase(r.title)}
                </div>
                <div className="text-xs text-muted-foreground mt-0.5">
                  {r.focusClient} vs {r.benchName} · generated {fmtDate(r.createdAt)} by{' '}
                  {r.createdBy}
                </div>
                <div className="text-xs mt-1">
                  {r.lastSharedAt ? (
                    <span className="text-[var(--success-subtle-foreground)]">
                      Shared to {r.sharedTo} · {fmtDate(r.lastSharedAt)}
                    </span>
                  ) : (
                    <span className="text-muted-foreground">Not shared yet</span>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  onClick={() => onShare(r)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[var(--severity-danger)] text-white text-xs font-semibold hover:opacity-90"
                >
                  <Mail className="size-3.5" /> Email again
                </button>
                <button
                  onClick={() => onDownload(r)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border text-xs font-medium text-foreground hover:border-foreground/40"
                >
                  <Download className="size-3.5" /> Download
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function fmtDate(iso: string): string {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}
