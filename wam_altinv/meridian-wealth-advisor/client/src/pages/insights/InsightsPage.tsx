import { useState } from 'react';
import { useAnalyticsQuery, Card, CardContent } from '@databricks/appkit-ui/react';
import { AlertTriangle, TrendingDown, Activity, ShieldAlert } from 'lucide-react';
import { useAdvisor } from '../../contexts/AdvisorContext';
import { useHousehold } from '../../contexts/HouseholdContext';
import type { Tone } from '../../lib/format';
import { KpiCard, EmptyState, CardSkeleton, TONE_CLASSES } from '../../components/relationship/RelationshipPrimitives';
import { AgenticIcon } from '../../components/AgenticIcon';

// Row shape mirrors config/queries/agent_insights.sql + appKitTypes.d.ts.
export interface InsightRow {
  signal_id: string;
  household_id: string;
  symbol: string;
  company_name: string;
  signal_date: string;
  source_type: string;
  source_description: string;
  sentiment: string;
  severity_score: number;
  advisor_action_needed: boolean;
  signal_type: string;
  signal: string;
  signal_value: number;
  total_exposure: number;
  rationale: string;
}

export function severityTone(score: number): Tone {
  if (score >= 0.8) return 'critical';
  if (score >= 0.5) return 'warning';
  return 'neutral';
}

export function insightsSummary(rows: InsightRow[]) {
  return {
    total: rows.length,
    actionNeeded: rows.filter((r) => r.advisor_action_needed).length,
    highSeverity: rows.filter((r) => r.severity_score >= 0.8).length,
    negative: rows.filter((r) => (r.sentiment ?? '').toLowerCase() === 'negative').length,
  };
}

// Explicit tone→bg map avoids fragile .replace('text-','bg-') on TONE_CLASSES.icon.
// Hues copied from TONE_CLASSES in RelationshipPrimitives.tsx (neutral.icon is
// 'text-muted-foreground', not a colour class, so we use bg-slate-400 instead).
const DOT_BG: Record<Tone, string> = {
  critical: 'bg-red-500',
  warning: 'bg-amber-500',
  positive: 'bg-emerald-500',
  neutral: 'bg-slate-400',
};

type Filter = 'all' | 'action' | 'high';

function sentimentTone(sentiment: string): Tone {
  const s = (sentiment ?? '').toLowerCase();
  if (s === 'negative') return 'critical';
  if (s === 'positive') return 'positive';
  return 'neutral';
}

export function InsightsPage() {
  const { params: advisorParams } = useAdvisor();
  const { effectiveHouseholdId, isAll, household } = useHousehold();
  const { data, loading } = useAnalyticsQuery('agent_insights', advisorParams);
  const [filter, setFilter] = useState<Filter>('all');

  const allRows = (data ?? []) as unknown as InsightRow[];
  // "All Households" (default) shows the whole book; a specific family narrows to
  // its own signals (household_id added to agent_insights in the SQL layer).
  // Use effectiveHouseholdId (resolves stale/ALL to a concrete family) so a
  // persona switch never flashes an empty feed for a render before the reset.
  const rows = allRows.filter((r) => isAll || r.household_id === effectiveHouseholdId);
  const summary = insightsSummary(rows);
  const filtered = rows.filter((r) =>
    filter === 'action' ? r.advisor_action_needed : filter === 'high' ? r.severity_score >= 0.8 : true
  );

  const subtitle = isAll
    ? 'Proactive agent-insight feed across your book.'
    : `Proactive agent-insight feed for ${household.name}.`;

  const chips: Array<{ key: Filter; label: string }> = [
    { key: 'all', label: 'All' },
    { key: 'action', label: 'Action needed' },
    { key: 'high', label: 'High severity' },
  ];

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-foreground">Insights</h2>
        <p className="text-sm text-muted-foreground mt-0.5">{subtitle}</p>
      </div>

      <div className="grid gap-4 grid-cols-2 lg:grid-cols-4">
        <KpiCard label="Total signals" value={String(summary.total)} icon={Activity} loading={loading} />
        <KpiCard
          label="Action needed"
          value={String(summary.actionNeeded)}
          tone="critical"
          icon={ShieldAlert}
          loading={loading}
        />
        <KpiCard
          label="High severity"
          value={String(summary.highSeverity)}
          tone="warning"
          icon={AlertTriangle}
          loading={loading}
        />
        <KpiCard
          label="Negative sentiment"
          value={String(summary.negative)}
          tone="critical"
          icon={TrendingDown}
          loading={loading}
        />
      </div>

      <div className="flex items-center gap-2">
        {chips.map((c) => (
          <button
            key={c.key}
            type="button"
            onClick={() => setFilter(c.key)}
            className={`text-xs px-3 py-1.5 rounded-full border transition-colors ${
              filter === c.key
                ? 'bg-primary text-primary-foreground border-primary'
                : 'border-border text-muted-foreground hover:bg-muted'
            }`}
          >
            {c.label}
          </button>
        ))}
      </div>

      {loading ? (
        <CardSkeleton rows={5} />
      ) : filtered.length === 0 ? (
        <Card className="shadow-sm">
          <CardContent className="py-8">
            <EmptyState
              message={rows.length === 0 ? 'No signals for this advisor.' : 'No signals match the current filters.'}
            />
          </CardContent>
        </Card>
      ) : (
        <ul className="space-y-3">
          {filtered.map((r) => {
            const tone = severityTone(r.severity_score);
            const c = TONE_CLASSES[tone];
            const sc = TONE_CLASSES[sentimentTone(r.sentiment)];
            return (
              <li key={r.signal_id}>
                <Card className={`shadow-sm border ${c.border}`}>
                  <CardContent className="py-4">
                    <div className="flex items-start gap-3">
                      <span className={`mt-1 w-2 h-2 rounded-full flex-shrink-0 ${DOT_BG[tone]}`} />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <p className="text-sm font-semibold text-foreground flex items-center gap-1.5">
                            <AgenticIcon size={13} className="text-primary flex-shrink-0" />
                            {r.company_name}
                            {r.symbol ? <span className="text-muted-foreground font-normal"> · {r.symbol}</span> : null}
                          </p>
                          <span className={`text-[10px] px-2 py-0.5 rounded border font-medium ${sc.badge}`}>
                            {r.sentiment}
                          </span>
                          {r.advisor_action_needed && (
                            <span
                              className={`text-[10px] px-2 py-0.5 rounded border font-medium ${TONE_CLASSES.critical.badge}`}
                            >
                              Action needed
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-muted-foreground mt-0.5">
                          {r.signal_type} · {r.signal_date}
                        </p>
                        <p className="text-sm text-muted-foreground mt-2 leading-snug">{r.rationale}</p>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
