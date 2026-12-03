import { useState } from 'react';
import { useNavigate } from 'react-router';
import { useAnalyticsQuery, Card, CardContent } from '@databricks/appkit-ui/react';
import { FileText, LayoutDashboard, Plus } from 'lucide-react';
import { useAdvisor } from '../../contexts/AdvisorContext';
import { fmtDate, type Tone } from '../../lib/format';
import { EmptyState, CardSkeleton, TONE_CLASSES } from '../../components/relationship/RelationshipPrimitives';

// Row shape mirrors config/queries/saved_reports.sql + appKitTypes.d.ts.
export interface ReportRow {
  report_id: string;
  title: string;
  report_type: string;
  scope_label: string;
  updated_at: string;
  format: string;
}

export function reportBadgeTone(reportType: string): Tone {
  const t = (reportType ?? '').toLowerCase();
  if (t.includes('compliance')) return 'critical';
  if (t.includes('trust')) return 'warning';
  if (t.includes('analytics')) return 'positive';
  return 'neutral';
}

export function ReportsPage() {
  const navigate = useNavigate();
  const { params: advisorParams } = useAdvisor();
  const { data, loading } = useAnalyticsQuery('saved_reports', advisorParams);
  const rows = (data ?? []) as unknown as ReportRow[];
  const [showComingSoon, setShowComingSoon] = useState(false);

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-foreground">Reports</h2>
          <p className="text-sm text-muted-foreground mt-0.5">Saved reports and analytics for your book.</p>
        </div>
        <button
          type="button"
          onClick={() => setShowComingSoon((v) => !v)}
          className="flex items-center gap-2 text-sm rounded-lg border border-border px-3 py-1.5 text-foreground hover:bg-muted transition-colors"
        >
          <Plus size={15} strokeWidth={1.75} />
          Generate report
        </button>
      </div>

      {showComingSoon && (
        <div className="rounded-lg border border-border bg-muted/50 px-4 py-3 text-sm text-muted-foreground">
          Report generation is coming soon — saved reports below are refreshed automatically for your book.
        </div>
      )}

      {loading ? (
        <CardSkeleton rows={4} />
      ) : rows.length === 0 ? (
        <Card className="shadow-sm">
          <CardContent className="py-8">
            <EmptyState message="No saved reports for this advisor." />
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {rows.map((r) => {
            const badge = TONE_CLASSES[reportBadgeTone(r.report_type)].badge;
            const isDashboard = (r.format ?? '').toLowerCase() === 'dashboard';
            const Icon = isDashboard ? LayoutDashboard : FileText;
            return (
              <button
                key={r.report_id}
                type="button"
                onClick={() => void navigate('/reports/' + r.report_id)}
                className="text-left h-full cursor-pointer rounded-xl focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/50"
              >
                <Card className="shadow-sm hover:shadow transition-shadow h-full">
                  <CardContent className="pt-5 pb-4 flex flex-col h-full">
                    <div className="flex items-start justify-between gap-2">
                      <div className="w-9 h-9 rounded-lg bg-primary/10 flex items-center justify-center text-primary flex-shrink-0">
                        <Icon size={18} strokeWidth={1.75} />
                      </div>
                      <span className={`text-[10px] px-2 py-0.5 rounded border font-medium ${badge}`}>
                        {r.report_type}
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-foreground leading-snug mt-3">{r.title}</p>
                    <p className="text-xs text-muted-foreground mt-1 flex-1">{r.scope_label}</p>
                    <div className="border-t border-border mt-3 pt-3 flex items-center justify-between">
                      <span className="text-xs text-muted-foreground">Updated {fmtDate(r.updated_at)}</span>
                      <span className="text-[10px] px-2 py-0.5 rounded border font-medium bg-muted text-muted-foreground border-border">
                        {r.format}
                      </span>
                    </div>
                  </CardContent>
                </Card>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
