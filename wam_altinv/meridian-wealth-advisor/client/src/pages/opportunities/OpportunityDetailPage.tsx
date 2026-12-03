import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router';
import { useAnalyticsQuery, Card, CardContent, CardHeader, CardTitle, DonutChart } from '@databricks/appkit-ui/react';
import {
  Sparkles,
  ChevronRight,
  ChevronLeft,
  CheckCircle2,
  MapPin,
  Users,
  FileText,
  Download,
  Eye,
  Circle,
} from 'lucide-react';
import { useHousehold } from '../../contexts/HouseholdContext';
import { useAdvisor } from '../../contexts/AdvisorContext';
import { fmtMoney, fmtPct } from '../../lib/format';
import {
  RestrictedBadge,
  EmptyState,
  CardSkeleton,
  TONE_CLASSES,
} from '../../components/relationship/RelationshipPrimitives';
import { PriorityGauge, Tabs, ManagedVsHeldBar, scoreTone } from '../../components/relationship/TrustEstatePrimitives';
import { DocumentViewerModal, type ViewerDoc } from '../../components/DocumentViewerModal';
import { deriveTalkingPoints } from './talkingPoints';

interface OppRow {
  opportunity_id: string;
  household_id: string;
  title: string;
  est_value: number;
  annual_revenue: number;
  conversion_prob: number;
  priority_score: number;
  managed_value: number;
  held_away_value: number;
  total_potential: number;
  responsiveness: string;
  engagement_score: number;
}
interface HouseholdRow {
  household_id: string;
  name: string;
  location: string;
  family_members: number;
  wallet_share: number;
  trust_entities: number;
  access_tier: string;
}
interface RecRow {
  rec_id: string;
  title: string;
}
interface ActivityRow {
  activity_date: string;
  event: string;
  actor: string;
  icon_type: string;
}
interface WalletRow {
  opportunity_area: string;
  opportunity_value: number;
}
interface DocRow {
  document_id: string;
  doc_name: string;
  uploaded_at: string;
  doc_type?: string;
  file_path?: string | null;
}
interface HouseholdSignalsRow {
  household_id: string;
  responsiveness_narrative: string;
  engagement_score: string;
  financial_complexity: string;
  propensity_to_expand: string;
  liquidity_signal: string;
  nextgen_signal: string;
  philanthropic_signal: string;
}

export function OpportunityDetailPage() {
  const navigate = useNavigate();
  const { household, params: hhParams } = useHousehold();
  const { params: advisorParams } = useAdvisor();
  const [evidenceTab, setEvidenceTab] = useState('Advisor Notes');
  const [viewerDoc, setViewerDoc] = useState<ViewerDoc | null>(null);

  const { data: oppData, loading: oppLoading } = useAnalyticsQuery('opportunities', hhParams);
  const { data: householdsData } = useAnalyticsQuery('households', advisorParams);
  const { data: recData } = useAnalyticsQuery('recommendations', hhParams);
  const { data: activityData } = useAnalyticsQuery('relationship_activity', hhParams);
  const { data: walletData } = useAnalyticsQuery('wallet_share', hhParams);
  const { data: docData } = useAnalyticsQuery('trust_documents', hhParams);
  const { data: signalsData } = useAnalyticsQuery('household_signals', hhParams);

  const opp = ((oppData ?? []) as unknown as OppRow[])[0];

  const row = ((householdsData ?? []) as unknown as HouseholdRow[]).find(
    (h) => h.household_id === household.householdId
  );
  const recs = ((recData ?? []) as unknown as RecRow[]).slice(0, 3);
  const activity = (activityData ?? []) as unknown as ActivityRow[];
  const wallet = (walletData ?? []) as unknown as WalletRow[];
  const docs = (docData ?? []) as unknown as DocRow[];
  const signals = ((signalsData ?? []) as unknown as HouseholdSignalsRow[])[0];
  const isRestricted = household.accessTier === 'restricted';

  const talkingPoints = useMemo(() => deriveTalkingPoints(activity, opp, signals), [activity, opp, signals]);

  const topLiquidity = useMemo(() => Math.max(0, ...wallet.map((w) => Number(w.opportunity_value))), [wallet]);
  const walletShare = Number(row?.wallet_share ?? 0);
  const pTone = scoreTone(Number(opp?.priority_score ?? 0));
  const priorityLabel = pTone === 'positive' ? 'High Priority' : pTone === 'warning' ? 'Medium' : 'Low';

  if (oppLoading) {
    return (
      <div className="space-y-4">
        <h2 className="text-2xl font-semibold tracking-tight text-foreground">Opportunity Detail</h2>
        <CardSkeleton rows={4} />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Breadcrumb */}
      <button
        onClick={() => void navigate('/opportunities')}
        className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground cursor-pointer"
        type="button"
      >
        <ChevronLeft size={13} /> Opportunities <span className="text-muted-foreground/60">/</span> {household.name}
        <span className="text-muted-foreground/60">/</span> Opportunity Detail
      </button>

      {/* Title + household chips */}
      <div>
        <h2 className="text-3xl font-semibold tracking-tight text-foreground">Opportunity Detail</h2>
        <p className="text-sm text-muted-foreground mt-1">{opp?.title ?? 'Relationship expansion opportunity'}</p>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-2 text-sm text-muted-foreground">
          <span className="flex items-center gap-1.5 font-medium text-foreground">
            {household.name}
            {isRestricted && <RestrictedBadge />}
          </span>
          {row && (
            <>
              <span className="flex items-center gap-1">
                <MapPin size={13} /> {row.location}
              </span>
              <span className="flex items-center gap-1">
                <Users size={13} /> {row.family_members} Family Members
              </span>
            </>
          )}
        </div>
      </div>

      {!opp ? (
        <EmptyState message="No active opportunity for this household" />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-[1fr_320px] gap-5">
          {/* Main column */}
          <div className="space-y-5 min-w-0">
            {/* Opportunity Summary */}
            <Card className="shadow-sm">
              <CardHeader className="pb-2">
                <div className="flex items-center gap-2">
                  <Sparkles size={15} className="text-primary" />
                  <CardTitle className="text-sm font-semibold">Opportunity Summary</CardTitle>
                  <span className="text-[10px] px-2 py-0.5 rounded border border-primary/30 bg-primary/10 text-primary font-medium">
                    AI Synthesized
                  </span>
                </div>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 md:grid-cols-5 gap-5">
                  <div>
                    <p className="text-xs text-muted-foreground">Estimated Opportunity Value</p>
                    <p className="text-2xl font-semibold text-foreground">{fmtMoney(opp.est_value, { decimals: 1 })}</p>
                    <p className="text-xs text-muted-foreground mt-2">Annual Revenue Potential</p>
                    <p className="text-sm font-medium text-foreground">
                      {fmtMoney(opp.annual_revenue, { decimals: 2 })}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-muted-foreground">Conversion Probability</p>
                    <p className="text-2xl font-semibold text-foreground">{fmtPct(opp.conversion_prob)}</p>
                    <p className="text-xs font-medium text-emerald-600 mt-2">{opp.responsiveness} Probability</p>
                    <p className="text-xs text-muted-foreground">▲ 18pp vs prior 90 days</p>
                  </div>
                  <div className="flex flex-col items-center">
                    <p className="text-xs text-muted-foreground self-start">Current Wallet Share</p>
                    <div className="relative w-24 h-24 mt-1">
                      <DonutChart
                        data={[
                          { seg: 'Wallet', v: walletShare },
                          { seg: 'Remaining', v: Math.max(0, 100 - walletShare) },
                        ]}
                        // Literal colors — ECharts can't resolve CSS vars. Teal fill
                        // reads on both themes; translucent gray track works on either.
                        colors={['#3f7ea3', 'rgba(148,163,184,0.28)']}
                        showLegend={false}
                        showLabels={false}
                        innerRadius={62}
                        height={96}
                      />
                      {/* AppKit's buildPieOption hardcodes the pie center at
                          ["60%","50%"] regardless of showLegend, so instead of
                          shifting the ring we position the overlay to match that
                          center — horizontal 60%, vertical 50% of the chart box. */}
                      <div className="absolute left-[60%] top-1/2 -translate-x-1/2 -translate-y-1/2 flex flex-col items-center text-center pointer-events-none">
                        <span className="text-lg font-semibold text-foreground">{fmtPct(walletShare)}</span>
                      </div>
                    </div>
                    <p className="text-[10px] text-muted-foreground mt-1">of total potential</p>
                  </div>
                  <div>
                    <p className="text-xs text-muted-foreground mb-2">Managed vs. Held-Away</p>
                    <ManagedVsHeldBar managed={opp.managed_value} heldAway={opp.held_away_value} />
                    <div className="mt-2 space-y-0.5 text-xs">
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">Managed</span>
                        <span className="text-foreground tabular-nums">
                          {fmtMoney(opp.managed_value, { decimals: 1 })}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">Held-Away</span>
                        <span className="text-foreground tabular-nums">
                          {fmtMoney(opp.held_away_value, { decimals: 1 })}
                        </span>
                      </div>
                      <div className="flex justify-between border-t border-border pt-0.5 mt-0.5">
                        <span className="text-muted-foreground">Total Potential</span>
                        <span className="font-medium text-foreground tabular-nums">
                          {fmtMoney(opp.total_potential, { decimals: 1 })}
                        </span>
                      </div>
                    </div>
                  </div>
                  <div>
                    <p className="text-xs text-muted-foreground mb-2">Recommended Next Steps</p>
                    {recs.length === 0 ? (
                      <EmptyState message="No recommendations" />
                    ) : (
                      <ul className="space-y-2">
                        {recs.map((r) => (
                          <li key={r.rec_id} className="flex items-start gap-1.5 text-xs text-foreground">
                            <CheckCircle2 size={13} className="text-emerald-500 mt-0.5 flex-shrink-0" />
                            {r.title}
                          </li>
                        ))}
                      </ul>
                    )}
                    <button
                      onClick={() => void navigate('/agents')}
                      className="text-xs font-medium text-primary hover:underline flex items-center gap-1 mt-2 cursor-pointer"
                      type="button"
                    >
                      View all recommended actions <ChevronRight size={12} />
                    </button>
                  </div>
                </div>
              </CardContent>
            </Card>

            {/* AI Insights */}
            <Card className="shadow-sm">
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Sparkles size={15} className="text-primary" />
                    <CardTitle className="text-sm font-semibold">AI Insights</CardTitle>
                    <span className="text-[10px] px-2 py-0.5 rounded border border-border bg-muted text-muted-foreground font-medium">
                      Generated today
                    </span>
                  </div>
                  <button
                    onClick={() => void navigate('/agents')}
                    className="text-xs font-medium text-primary hover:underline flex items-center gap-1 cursor-pointer"
                    type="button"
                  >
                    Draft Outreach Email <ChevronRight size={12} />
                  </button>
                </div>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <p className="text-sm font-semibold text-foreground">Household Responsiveness</p>
                      <span
                        className={`text-[10px] px-2 py-0.5 rounded border font-medium ${TONE_CLASSES.positive.badge}`}
                      >
                        {opp.responsiveness}
                      </span>
                    </div>
                    <p className="text-sm text-muted-foreground leading-snug mb-3">
                      {signals?.responsiveness_narrative ??
                        `${household.name} has a strong engagement history and uses multiple Meridian Partners services. Recent activity suggests openness to expanding the trust and estate relationship.`}
                    </p>
                    <dl className="space-y-1.5 text-sm">
                      <StatRow
                        label="Engagement Score"
                        value={signals?.engagement_score ?? `${opp.engagement_score} / 100`}
                      />
                      <StatRow label="Financial Complexity" value={signals?.financial_complexity ?? 'High'} />
                      <StatRow label="Propensity to Expand" value={signals?.propensity_to_expand ?? 'High'} />
                    </dl>
                    <button
                      onClick={() => void navigate('/insights')}
                      className="text-xs font-medium text-primary hover:underline flex items-center gap-1 mt-3 cursor-pointer"
                      type="button"
                    >
                      View insight details <ChevronRight size={12} />
                    </button>
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-foreground mb-2">Suggested Talking Points</p>
                    <ul className="space-y-2">
                      {talkingPoints.map((t, i) => (
                        <li key={i} className="flex items-start gap-1.5 text-sm text-muted-foreground">
                          <CheckCircle2 size={14} className="text-emerald-500 mt-0.5 flex-shrink-0" />
                          {t}
                        </li>
                      ))}
                    </ul>
                    <button
                      onClick={() => void navigate('/opportunities/talking-points')}
                      className="text-xs font-medium text-primary hover:underline flex items-center gap-1 mt-3 cursor-pointer"
                      type="button"
                    >
                      View all talking points <ChevronRight size={12} />
                    </button>
                  </div>
                </div>
                {(signals?.liquidity_signal || signals?.nextgen_signal || signals?.philanthropic_signal) && (
                  <div className="mt-5 border-t border-border pt-4">
                    <p className="text-sm font-semibold text-foreground mb-2">Noteworthy Signals</p>
                    <ul className="grid grid-cols-1 md:grid-cols-3 gap-3">
                      {[signals?.liquidity_signal, signals?.nextgen_signal, signals?.philanthropic_signal]
                        .filter((s): s is string => Boolean(s))
                        .map((s, i) => (
                          <li key={i} className="flex items-start gap-1.5 text-xs text-muted-foreground leading-snug">
                            <Sparkles size={13} className="text-primary/70 mt-0.5 flex-shrink-0" />
                            {s}
                          </li>
                        ))}
                    </ul>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Source Evidence */}
            <Card className="shadow-sm">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold">Source Evidence</CardTitle>
              </CardHeader>
              <CardContent>
                <Tabs tabs={['Advisor Notes', 'Financial Data']} active={evidenceTab} onSelect={setEvidenceTab} />
                <div className="pt-3">
                  {evidenceTab === 'Advisor Notes' ? (
                    activity.length === 0 ? (
                      <EmptyState message="No advisor notes" />
                    ) : (
                      <ul className="space-y-3">
                        {activity.slice(0, 4).map((a, i) => (
                          <li key={i} className="border-b border-border last:border-0 pb-3 last:pb-0">
                            <p className="text-xs text-muted-foreground">
                              <span className="font-medium text-foreground">{a.actor}</span> · {a.activity_date}
                            </p>
                            <p className="text-sm text-foreground leading-snug mt-0.5">{a.event}</p>
                          </li>
                        ))}
                      </ul>
                    )
                  ) : (
                    <dl className="space-y-2 text-sm">
                      <StatRow label="Recent Liquidity Event" value={fmtMoney(topLiquidity, { decimals: 1 })} />
                      <StatRow label="Concentration Risk (Public Equities)" value="32%" />
                      <StatRow label="Generational Transition (Next 5 Years)" value="High" />
                      <StatRow label="Complex Entities" value={`${row?.trust_entities ?? 0} Entities`} />
                    </dl>
                  )}
                </div>
                <button
                  onClick={() => void navigate(evidenceTab === 'Advisor Notes' ? '/activities' : '/trust-estate')}
                  className="text-xs font-medium text-primary hover:underline flex items-center gap-1 mt-3 cursor-pointer"
                  type="button"
                >
                  {evidenceTab === 'Advisor Notes' ? 'View all notes' : 'View all financial data'}{' '}
                  <ChevronRight size={12} />
                </button>
              </CardContent>
            </Card>
          </div>

          {/* Right rail */}
          <aside className="space-y-4">
            {/* Priority Score */}
            <Card className="shadow-sm">
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm font-semibold">Priority Score</CardTitle>
                  <span className={`text-[10px] px-2 py-0.5 rounded border font-medium ${TONE_CLASSES[pTone].badge}`}>
                    {priorityLabel}
                  </span>
                </div>
              </CardHeader>
              <CardContent>
                <PriorityGauge score={opp.priority_score} />
                <p className="text-xs font-medium text-foreground mb-1">Drivers</p>
                <ul className="space-y-1">
                  {[
                    'High estimated value',
                    'Strong engagement',
                    'Complex estate needs',
                    'Held-away asset opportunity',
                  ].map((d, i) => (
                    <li key={i} className="flex items-center gap-1.5 text-xs text-muted-foreground">
                      <Circle size={6} className="fill-primary text-primary flex-shrink-0" /> {d}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>

            {/* Attachments */}
            <Card className="shadow-sm">
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm font-semibold">Attachments ({docs.length})</CardTitle>
                  <button
                    onClick={() => void navigate('/documents')}
                    className="text-[10px] text-primary hover:underline cursor-pointer"
                    type="button"
                  >
                    View all
                  </button>
                </div>
              </CardHeader>
              <CardContent>
                {docs.length === 0 ? (
                  <EmptyState message="No attachments" />
                ) : (
                  <ul className="space-y-2.5">
                    {docs.slice(0, 3).map((d) => (
                      <li key={d.document_id} className="flex items-center gap-2">
                        <FileText size={15} className="text-red-500 flex-shrink-0" />
                        <div className="flex-1 min-w-0">
                          <p className="text-xs font-medium text-foreground truncate">{d.doc_name}</p>
                          <p className="text-[10px] text-muted-foreground">Uploaded {d.uploaded_at}</p>
                        </div>
                        <div className="flex items-center gap-2 flex-shrink-0">
                          <button
                            type="button"
                            title="View document"
                            onClick={() =>
                              setViewerDoc({
                                document_id: d.document_id,
                                doc_name: d.doc_name,
                                doc_type: d.doc_type ?? '',
                                file_path: d.file_path ?? null,
                              })
                            }
                            className="text-muted-foreground hover:text-primary flex-shrink-0"
                          >
                            <Eye size={14} />
                          </button>
                          {d.file_path && (
                            <a
                              href={`/api/files/files/download?path=${encodeURIComponent(d.file_path)}`}
                              download
                              title="Download document"
                              className="text-muted-foreground hover:text-primary flex-shrink-0"
                            >
                              <Download size={14} />
                            </a>
                          )}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </aside>
        </div>
      )}
      <DocumentViewerModal doc={viewerDoc} onClose={() => setViewerDoc(null)} />
    </div>
  );
}

function StatRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between">
      <dt className="text-muted-foreground text-xs">{label}</dt>
      <dd className="text-foreground font-medium">{value}</dd>
    </div>
  );
}
