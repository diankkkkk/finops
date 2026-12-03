import { useMemo } from 'react';
import { useNavigate } from 'react-router';
import { useAnalyticsQuery, Card, CardContent, CardHeader, CardTitle } from '@databricks/appkit-ui/react';
import { ChevronLeft, Sparkles, CheckCircle2, MessageSquareQuote } from 'lucide-react';
import { useHousehold } from '../../contexts/HouseholdContext';
import { EmptyState, CardSkeleton } from '../../components/relationship/RelationshipPrimitives';
import { deriveTalkingPoints } from './talkingPoints';

interface OppRow {
  opportunity_id: string;
  household_id: string;
  title: string;
  conversion_prob: number;
  responsiveness: string;
  held_away_value: number;
  managed_value: number;
  total_potential: number;
  engagement_score: number;
}
interface ActivityRow {
  activity_date: string;
  event: string;
  actor: string;
  icon_type: string;
}
interface HouseholdSignalsRow {
  household_id: string;
  liquidity_signal: string;
  nextgen_signal: string;
  philanthropic_signal: string;
}

/** A short supporting rationale keyed off the shape of the derived point, so
 *  each card reads as an evidenced recommendation rather than a bare bullet. */
function rationaleFor(point: string): string {
  const p = point.toLowerCase();
  if (p.startsWith('follow up on') || p.startsWith('reference recent activity')) {
    return 'Grounded in the most recent logged relationship activity — keeps the outreach specific and timely.';
  }
  if (p.startsWith('frame the conversation')) {
    return 'Anchors the discussion on the active opportunity so the meeting has a clear purpose.';
  }
  if (p.includes('conversion probability') || p.includes('responsiveness')) {
    return 'Leads with the engagement signals that make this household a priority for outreach right now.';
  }
  if (p.includes('held-away')) {
    return 'Surfaces the consolidation angle — the clearest path to growing share of wallet.';
  }
  if (p.includes('trust and estate') || p.includes('governance') || p.includes('entities')) {
    return 'Connects the conversation to multi-generational planning and complex-entity needs.';
  }
  return 'Reinforces the value of consolidating the advisory relationship around this opportunity.';
}

export function TalkingPointsPage() {
  const navigate = useNavigate();
  const { household, params: hhParams } = useHousehold();

  const { data: oppData, loading: oppLoading } = useAnalyticsQuery('opportunities', hhParams);
  const { data: activityData } = useAnalyticsQuery('relationship_activity', hhParams);
  const { data: signalsData } = useAnalyticsQuery('household_signals', hhParams);

  const opp = ((oppData ?? []) as unknown as OppRow[])[0];
  const activity = (activityData ?? []) as unknown as ActivityRow[];
  const signals = ((signalsData ?? []) as unknown as HouseholdSignalsRow[])[0];

  const talkingPoints = useMemo(() => deriveTalkingPoints(activity, opp, signals), [activity, opp, signals]);

  return (
    <div className="space-y-5">
      {/* Breadcrumb */}
      <button
        onClick={() => void navigate('/opportunities')}
        className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground cursor-pointer"
        type="button"
      >
        <ChevronLeft size={13} /> Back to opportunity
      </button>

      {/* Title */}
      <div>
        <div className="flex items-center gap-2">
          <Sparkles size={18} className="text-primary" />
          <h2 className="text-3xl font-semibold tracking-tight text-foreground">Suggested Talking Points</h2>
          <span className="text-[10px] px-2 py-0.5 rounded border border-primary/30 bg-primary/10 text-primary font-medium">
            AI Synthesized
          </span>
        </div>
        <p className="text-sm text-muted-foreground mt-1">
          {opp?.title ?? 'Relationship expansion opportunity'} · {household.name}
        </p>
      </div>

      {oppLoading ? (
        <CardSkeleton rows={4} />
      ) : talkingPoints.length === 0 ? (
        <EmptyState message="No talking points for this household" />
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {talkingPoints.map((point, i) => (
            <Card key={i} className="shadow-sm">
              <CardHeader className="pb-2">
                <div className="flex items-start gap-2">
                  <CheckCircle2 size={16} className="text-emerald-500 mt-0.5 flex-shrink-0" />
                  <CardTitle className="text-sm font-semibold leading-snug">{point}</CardTitle>
                </div>
              </CardHeader>
              <CardContent>
                <p className="flex items-start gap-1.5 text-xs text-muted-foreground leading-snug">
                  <MessageSquareQuote size={13} className="mt-0.5 flex-shrink-0 text-primary/70" />
                  {rationaleFor(point)}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
