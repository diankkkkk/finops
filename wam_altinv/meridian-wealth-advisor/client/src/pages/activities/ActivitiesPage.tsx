import { useMemo, useState } from 'react';
import { useAnalyticsQuery, Card, CardContent } from '@databricks/appkit-ui/react';
import { Mail, CheckCircle2, Activity, ChevronRight } from 'lucide-react';
import { useAdvisor } from '../../contexts/AdvisorContext';
import { useHousehold } from '../../contexts/HouseholdContext';
import { fmtDate, type Tone } from '../../lib/format';
import { KpiCard, EmptyState, CardSkeleton, TONE_CLASSES } from '../../components/relationship/RelationshipPrimitives';

// Row shape mirrors config/queries/advisor_activity.sql + appKitTypes.d.ts.
export interface ActivityRow {
  client_id: string;
  client_name: string;
  advisor_id: string;
  signal_id: string;
  signal_type: string;
  symbol: string;
  status: string;
  generated_at: string;
}

interface AdvisorLite {
  advisor_id: string;
  name: string;
}

/** Group activity rows by owning advisor, newest-active advisor first, so the
 *  leader can expand each FA to review how they are managing their book. */
export function groupByAdvisor(
  rows: ActivityRow[],
  advisorName: (id: string) => string
): Array<{ advisorId: string; advisorName: string; rows: ActivityRow[] }> {
  const groups = new Map<string, ActivityRow[]>();
  for (const r of rows) {
    const key = r.advisor_id || 'unknown';
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(r);
  }
  return [...groups.entries()]
    .map(([advisorId, gr]) => ({ advisorId, advisorName: advisorName(advisorId), rows: gr }))
    .sort((a, b) => a.advisorName.localeCompare(b.advisorName));
}

export function statusTone(status: string): Tone {
  const s = (status ?? '').toLowerCase();
  if (s === 'success') return 'positive';
  if (s === 'failed' || s === 'error') return 'critical';
  return 'neutral';
}

export function activitySummary(rows: ActivityRow[]) {
  return {
    total: rows.length,
    success: rows.filter((r) => (r.status ?? '').toLowerCase() === 'success').length,
  };
}

/** A single activity list item — shared by the flat and FA-grouped views. */
function ActivityItem({ r }: { r: ActivityRow }) {
  const badge = TONE_CLASSES[statusTone(r.status)].badge;
  return (
    <li className="flex items-start gap-3 border-b border-border last:border-0 pb-3 last:pb-0">
      <span className="w-7 h-7 rounded-full bg-muted flex items-center justify-center text-muted-foreground flex-shrink-0">
        <Mail size={14} strokeWidth={1.75} />
      </span>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <p className="text-sm text-foreground font-medium">{r.client_name}</p>
          <span className={`text-[10px] px-2 py-0.5 rounded border font-medium ${badge}`}>{r.status}</span>
        </div>
        <p className="text-xs text-muted-foreground mt-0.5">
          {r.signal_type}
          {r.symbol && r.symbol !== 'IPS' ? ` · ${r.symbol}` : ''} · {fmtDate(r.generated_at)}
        </p>
      </div>
    </li>
  );
}

/** Collapsible per-advisor group for the leader's book-oversight view. */
function AdvisorActivityGroup({
  advisorName,
  rows,
  defaultOpen,
}: {
  advisorName: string;
  rows: ActivityRow[];
  defaultOpen: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const success = rows.filter((r) => (r.status ?? '').toLowerCase() === 'success').length;
  return (
    <div className="border border-border rounded-lg overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center gap-3 px-4 py-3 text-left hover:bg-muted/50 transition-colors"
      >
        <ChevronRight size={16} className={`text-muted-foreground transition-transform ${open ? 'rotate-90' : ''}`} />
        <span className="text-sm font-semibold text-foreground flex-1">{advisorName}</span>
        <span className="text-xs text-muted-foreground">
          {rows.length} {rows.length === 1 ? 'action' : 'actions'} · {success} successful
        </span>
      </button>
      {open && (
        <div className="px-4 pb-3 pt-1 border-t border-border">
          <ul className="space-y-3">
            {rows.map((r) => (
              <ActivityItem key={`${r.client_id}-${r.signal_id}`} r={r} />
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function ActivitiesPage() {
  const { params: advisorParams, advisor } = useAdvisor();
  const { effectiveHouseholdId, isAll, household } = useHousehold();
  const { data, loading } = useAnalyticsQuery('advisor_activity', advisorParams);
  const { data: advisorsData } = useAnalyticsQuery('advisors');

  const isLeader = advisor.role === 'leader';
  const allRows = (data ?? []) as unknown as ActivityRow[];
  // "All Households" (default) shows the whole book; a specific family narrows to
  // its own outreach rows (activity rows key on client_id === household_id).
  // Use effectiveHouseholdId (resolves stale/ALL to a concrete family) so a
  // persona switch never flashes an empty log for a render before the reset.
  const rows = allRows.filter((r) => isAll || r.client_id === effectiveHouseholdId);
  const summary = activitySummary(rows);

  // Leader gets an FA-grouped, collapsed-by-default view so they can see how each
  // Financial Advisor is managing their book. Only meaningful in firm-wide scope.
  const advisorName = useMemo(() => {
    const map = new Map(((advisorsData ?? []) as unknown as AdvisorLite[]).map((a) => [a.advisor_id, a.name]));
    return (id: string) => map.get(id) ?? id;
  }, [advisorsData]);
  const grouped = useMemo(
    () => (isLeader && isAll ? groupByAdvisor(rows, advisorName) : []),
    [isLeader, isAll, rows, advisorName]
  );

  const subtitle =
    isLeader && isAll
      ? 'Advisor action log grouped by Financial Advisor — expand an advisor to review their book activity.'
      : isAll
        ? 'Advisor action log — AI-drafted client outreach.'
        : `Advisor action log for ${household.name} — AI-drafted client outreach.`;

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-foreground">Activities</h2>
        <p className="text-sm text-muted-foreground mt-0.5">{subtitle}</p>
      </div>

      <div className="grid gap-4 grid-cols-2 lg:grid-cols-3">
        <KpiCard label="Total actions" value={String(summary.total)} icon={Activity} loading={loading} />
        <KpiCard
          label="Successful"
          value={String(summary.success)}
          tone="positive"
          icon={CheckCircle2}
          loading={loading}
        />
        <KpiCard
          label={isLeader && isAll ? 'Advisors active' : 'Clients touched'}
          value={String(isLeader && isAll ? grouped.length : new Set(rows.map((r) => r.client_id)).size)}
          icon={Mail}
          loading={loading}
        />
      </div>

      {isLeader && isAll ? (
        loading ? (
          <CardSkeleton rows={5} />
        ) : grouped.length === 0 ? (
          <Card className="shadow-sm">
            <CardContent className="py-4">
              <EmptyState message="No advisor activity yet." />
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-3">
            {grouped.map((g) => (
              <AdvisorActivityGroup key={g.advisorId} advisorName={g.advisorName} rows={g.rows} defaultOpen={false} />
            ))}
          </div>
        )
      ) : (
        <Card className="shadow-sm">
          <CardContent className="py-4">
            {loading ? (
              <CardSkeleton rows={5} />
            ) : rows.length === 0 ? (
              <EmptyState message="No advisor activity yet." />
            ) : (
              <ul className="space-y-3">
                {rows.map((r) => (
                  <ActivityItem key={`${r.client_id}-${r.signal_id}`} r={r} />
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
