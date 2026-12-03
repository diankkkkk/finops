import { useMemo, useState } from 'react';
import { useAnalyticsQuery, Card, CardContent, CardHeader, CardTitle } from '@databricks/appkit-ui/react';
import {
  Wallet,
  PiggyBank,
  PieChart,
  Landmark,
  TrendingDown,
  AlertTriangle,
  ShieldAlert,
  Database,
  FileStack,
  Sparkles,
  ChevronRight,
  Star,
  Users,
  CreditCard,
  Building2,
  FileText,
  PenLine,
  type LucideIcon,
} from 'lucide-react';
import { useAdvisor } from '../../contexts/AdvisorContext';
import { useHousehold } from '../../contexts/HouseholdContext';
import { AgenticIcon, GovernedAgenticIcon } from '../../components/AgenticIcon';
import { useRoleNav } from '../../hooks/useRoleNav';
import { fmtMoney, fmtPct, riskTone } from '../../lib/format';
import {
  KpiCard,
  InsightCard,
  ActivityTimeline,
  NextBestActionRow,
  RestrictedBadge,
  EmptyState,
  CardSkeleton,
  TONE_CLASSES,
  type ConfidenceLevel,
} from '../../components/relationship/RelationshipPrimitives';
import {
  PropensityScore,
  EvidenceStat,
  toSparkArray,
  type ScoresRow,
  type LiabilityRow,
} from '../../components/relationship/RelationshipCards';

/** Map an attrition risk level to AI confidence in the attrition insight.
 *  A clearer signal (High/Elevated or Low risk) reads as higher confidence than an
 *  ambiguous "Moderate"; unknown/empty falls back to Medium. */
export function attritionConfidence(riskLevel: string): ConfidenceLevel {
  const l = (riskLevel ?? '').toLowerCase();
  if (l === 'high' || l === 'elevated' || l === 'low') return 'High';
  if (l === 'moderate') return 'Medium';
  return 'Medium';
}

/** Map a wallet-share opportunity's dollar magnitude to AI confidence.
 *  Large, well-evidenced opportunities read as higher confidence. */
export function opportunityConfidence(value: number): ConfidenceLevel {
  const v = Number(value);
  if (!Number.isFinite(v) || v <= 0) return 'Low';
  if (v >= 25_000_000) return 'High';
  if (v >= 5_000_000) return 'Medium';
  return 'Low';
}

interface HouseholdRow {
  household_id: string;
  name: string;
  location: string;
  family_members: number;
  relationship_since: number;
  next_review: string;
  managed_assets: number;
  held_away_assets: number;
  wallet_share: number;
  attrition_level: string;
  trust_entities: number;
  access_tier: string;
}
interface AssetRow {
  category: string;
  managed_value: number;
  held_away_value: number;
}
interface WalletRow {
  opportunity_area: string;
  current_value: number;
  opportunity_value: number;
  conversion_prob: number;
}
interface AttritionRow {
  risk_level: string;
  score: number;
  risk_factors: string[];
  evidence_tags: string[];
}
interface TrustRow {
  trust_id: string;
  trust_name: string;
  trustee: string;
  status: string;
  next_review: string;
  market_value: number;
}
interface ActivityRow {
  activity_date: string;
  event: string;
  actor: string;
  icon_type: string;
}
interface NbaRow {
  title: string;
  body: string;
  priority: string;
}

export function HomePage() {
  const navigate = useRoleNav();
  const { params: advisorParams, advisor } = useAdvisor();
  const { household, params: hhParams } = useHousehold();

  const { data: householdsData, loading: householdsLoading } = useAnalyticsQuery('households', advisorParams);
  const { data: assetsData } = useAnalyticsQuery('household_assets', hhParams);
  const { data: walletData } = useAnalyticsQuery('wallet_share', hhParams);
  const { data: attritionData } = useAnalyticsQuery('attrition_risk', hhParams);
  const { data: trustsData } = useAnalyticsQuery('trusts', hhParams);
  const { data: activityData } = useAnalyticsQuery('relationship_activity', hhParams);
  const { data: nbaData } = useAnalyticsQuery('next_best_actions', hhParams);
  const { data: scoresData } = useAnalyticsQuery('relationship_scores', hhParams);
  const { data: liabilitiesData } = useAnalyticsQuery('liabilities', hhParams);

  const [teamOpen, setTeamOpen] = useState(false);

  // `household` already resolves to a concrete family (first family when a
  // supervisory persona is scoped firm-wide); Home always renders one family.
  const row = useMemo(
    () => ((householdsData ?? []) as unknown as HouseholdRow[]).find((h) => h.household_id === household.householdId),
    [householdsData, household.householdId]
  );

  const assets = (assetsData ?? []) as unknown as AssetRow[];
  const wallet = useMemo(() => (walletData ?? []) as unknown as WalletRow[], [walletData]);
  const attrition = ((attritionData ?? []) as unknown as AttritionRow[])[0];
  const trusts = (trustsData ?? []) as unknown as TrustRow[];
  const activity = (activityData ?? []) as unknown as ActivityRow[];
  const nbas = (nbaData ?? []) as unknown as NbaRow[];

  const scores = ((scoresData ?? []) as unknown as ScoresRow[])[0];
  const liabilities = (liabilitiesData ?? []) as unknown as LiabilityRow[];

  const topOpportunity = useMemo(() => {
    const rows = wallet.slice();
    rows.sort((a, b) => Number(b.opportunity_value) - Number(a.opportunity_value));
    return rows[0];
  }, [wallet]);

  const keyEntities = useMemo(() => {
    const rows = trusts.slice();
    rows.sort((a, b) => Number(b.market_value) - Number(a.market_value));
    return rows.slice(0, 4);
  }, [trusts]);

  const isRestricted = household.accessTier === 'restricted';
  const aTone = riskTone(attrition?.risk_level ?? '');

  // Advisory team roster — the lead advisor is data-driven; the two support
  // roles are a seeded roster (no team table exists yet).
  const team = useMemo(
    () => [
      { initials: advisor.initials, name: advisor.name, role: advisor.title || 'Lead Advisor' },
      { initials: 'DK', name: 'Diane Kessler', role: 'Trust Officer' },
      { initials: 'MR', name: 'Marcus Reyes', role: 'Wealth Strategist' },
    ],
    [advisor.initials, advisor.name, advisor.title]
  );
  const AVATARS_SHOWN = 3;

  const totalLiabilities = useMemo(() => liabilities.reduce((s, l) => s + Number(l.balance), 0), [liabilities]);
  const netWorth = Number(row?.managed_assets ?? 0) + Number(row?.held_away_assets ?? 0) - totalLiabilities;

  if (!row) {
    return (
      <div className="space-y-4">
        <h2 className="text-2xl font-semibold tracking-tight text-foreground">Home</h2>
        {householdsLoading ? (
          <CardSkeleton rows={5} />
        ) : (
          <EmptyState message="Select a household to see the full relationship picture" />
        )}
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Family header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-2xl font-semibold tracking-tight text-foreground">{row.name}</h2>
            {isRestricted ? (
              <RestrictedBadge />
            ) : (
              <span className="text-[10px] px-2 py-0.5 rounded border border-border bg-muted text-muted-foreground font-medium">
                Primary Household
              </span>
            )}
            <Star size={16} className="text-muted-foreground" />
          </div>
          <div className="flex items-center gap-1 mt-1.5">
            {team.slice(0, AVATARS_SHOWN).map((m) => (
              <span
                key={m.name}
                title={`${m.name} · ${m.role}`}
                className="w-7 h-7 rounded-full bg-muted text-muted-foreground text-[10px] flex items-center justify-center border border-border font-medium"
              >
                {m.initials}
              </span>
            ))}
            {team.length > AVATARS_SHOWN && (
              <span className="w-7 h-7 rounded-full bg-muted text-muted-foreground text-[10px] flex items-center justify-center border border-border font-medium">
                +{team.length - AVATARS_SHOWN}
              </span>
            )}
            <button
              type="button"
              onClick={() => setTeamOpen((o) => !o)}
              aria-expanded={teamOpen}
              className="ml-1 inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline cursor-pointer"
            >
              <Users size={12} /> View team
            </button>
          </div>
          {teamOpen && (
            <ul className="mt-2 w-64 rounded-md border border-border bg-card p-2 shadow-sm space-y-1.5">
              {team.map((m) => (
                <li key={m.name} className="flex items-center gap-2">
                  <span className="w-6 h-6 rounded-full bg-muted text-muted-foreground text-[9px] flex items-center justify-center border border-border font-medium flex-shrink-0">
                    {m.initials}
                  </span>
                  <div className="min-w-0">
                    <p className="text-xs font-medium text-foreground truncate">{m.name}</p>
                    <p className="text-[10px] text-muted-foreground truncate">{m.role}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
          <p className="text-sm text-muted-foreground mt-0.5">
            {row.location} · {row.family_members} Family Members · {team.length}-person advisory team
          </p>
        </div>
        <div className="flex items-center gap-6 text-right">
          <div>
            <p className="text-xs text-muted-foreground uppercase tracking-wider">Relationship Since</p>
            <p className="text-sm font-semibold text-foreground">{row.relationship_since}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground uppercase tracking-wider">Next Review</p>
            <p className="text-sm font-semibold text-foreground">{row.next_review}</p>
          </div>
        </div>
      </div>

      {/* 5 KPI cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <KpiCard
          label="Total Managed Assets"
          value={fmtMoney(row.managed_assets, { decimals: 1 })}
          sub="as of last review"
          icon={Wallet}
          onClick={() => navigate('/managed-assets')}
        />
        <KpiCard
          label="Est. Held-Away Assets"
          value={fmtMoney(row.held_away_assets, { decimals: 1 })}
          sub="with competitive firms"
          icon={PiggyBank}
        />
        <KpiCard label="Wallet Share" value={fmtPct(row.wallet_share)} sub="vs. estimated potential" icon={PieChart} />
        <KpiCard
          label="Active Relationships"
          value={String(row.trust_entities)}
          sub="accounts & mandates"
          icon={Landmark}
        />
        <KpiCard
          label="Attrition Risk"
          value={row.attrition_level}
          sub="90-day outlook"
          tone={riskTone(row.attrition_level)}
          icon={TrendingDown}
          ai
        />
      </div>

      {/* Top Insights + Why this Surfaced */}
      <div className="space-y-4">
        {/* Section header spans the full width so "View all insights" sits at the
            far right of the section (above the rail), not over the Risk card. */}
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-semibold text-foreground">Top Insights</h3>
          <button
            onClick={() => navigate('/insights')}
            className="text-xs font-medium text-primary hover:underline flex items-center gap-1 cursor-pointer"
          >
            View all insights <ChevronRight size={13} />
          </button>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-[1fr_320px] gap-5">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 min-w-0">
            <InsightCard
              eyebrow="Growth Opportunity"
              title="Wallet Share Expansion Opportunity"
              body={`${household.name} holds significant external exposure that aligns with our capabilities.`}
              footLabel="Estimated potential"
              footValue={topOpportunity ? `${fmtMoney(topOpportunity.opportunity_value, { decimals: 1 })} AUM` : '—'}
              tone="positive"
              icon={PieChart}
              confidence={opportunityConfidence(topOpportunity?.opportunity_value ?? 0)}
              ctaLabel="View opportunity"
              onClick={() => navigate('/opportunities')}
            />
            <InsightCard
              eyebrow="Trust & Estate Alert"
              title="Irrevocable Trust Review Recommended"
              body="A trust in this household has not been reviewed recently and beneficiary circumstances have changed."
              footLabel="Recommended action"
              footValue="Review trust"
              tone="warning"
              icon={ShieldAlert}
              confidence="Medium"
              ctaLabel="Review trust details"
              onClick={() => navigate('/trust-estate')}
            />
            <InsightCard
              eyebrow="Risk Signal"
              title="Attrition Risk Elevated"
              body="Reduced engagement and recent inactivity indicate increasing risk of attrition."
              footLabel="Risk level"
              footValue={attrition?.risk_level ?? '—'}
              tone={riskTone(attrition?.risk_level ?? '')}
              icon={TrendingDown}
              confidence={attritionConfidence(attrition?.risk_level ?? '')}
              ctaLabel="View risk factors"
              onClick={() => navigate('/agents')}
            />
          </div>

          {/* Right rail — Why this Surfaced. Grid stretches it to the cards'
              height; flex-1 makes the card fill that height so tops and bottoms
              align with the insight cards. */}
          <aside className="flex flex-col">
            <Card className="shadow-sm flex-1">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold">Why this Surfaced</CardTitle>
                <p className="text-xs text-muted-foreground">Context behind these insights</p>
              </CardHeader>
              <CardContent className="space-y-4">
                <EvidenceGroup
                  icon={Building2}
                  title="Household Data"
                  bullets={(attrition?.evidence_tags ?? []).slice(0, 3)}
                  linkLabel="View details"
                  onClick={() => navigate('/trust-estate')}
                />
                <EvidenceGroup
                  icon={FileText}
                  title="Trust Documents"
                  bullets={keyEntities.slice(0, 3).map((t) => t.trust_name)}
                  linkLabel="View documents"
                  onClick={() => navigate('/documents')}
                />
                <EvidenceGroup
                  icon={PenLine}
                  title="Advisor Notes"
                  bullets={(attrition?.risk_factors ?? []).slice(0, 2)}
                  linkLabel="View notes"
                  onClick={() => navigate('/activities')}
                />
              </CardContent>
            </Card>
          </aside>
        </div>
      </div>

      {/* AI/ML propensity scores + net worth */}
      <div className="grid grid-cols-1 xl:grid-cols-4 gap-4">
        {/* AI/ML Propensity Scores */}
        <Card className="shadow-sm xl:col-span-2">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between">
              <CardTitle className="text-sm font-semibold flex items-center gap-1.5">
                <AgenticIcon size={14} /> AI/ML Propensity Scores
              </CardTitle>
              <span className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded border border-primary/30 bg-primary/10 text-primary font-medium">
                <Sparkles size={11} /> Model-scored
              </span>
            </div>
          </CardHeader>
          <CardContent>
            {!scores ? (
              <EmptyState message="No propensity scores for this household" />
            ) : (
              <div className="grid grid-cols-2 gap-4">
                <PropensityScore
                  label="Trust-Referral Likelihood"
                  score={Number(scores.trust_referral_likelihood)}
                  spark={toSparkArray(scores.referral_spark)}
                />
                <PropensityScore
                  label="Expansion Propensity"
                  score={Number(scores.expansion_propensity)}
                  spark={toSparkArray(scores.expansion_spark)}
                  caption="Aligns with wallet-share conversion probability"
                />
              </div>
            )}
          </CardContent>
        </Card>

        {/* Liabilities & Net Worth */}
        <Card className="shadow-sm xl:col-span-2">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between">
              <CardTitle className="text-sm font-semibold">Liabilities &amp; Net Worth</CardTitle>
              {netWorth > 0 && (
                <span className="text-[10px] text-muted-foreground">
                  Net worth {fmtMoney(netWorth, { decimals: 1 })}
                </span>
              )}
            </div>
          </CardHeader>
          <CardContent>
            {liabilities.length === 0 ? (
              <EmptyState message="No liabilities on record" />
            ) : (
              <>
                <ul className="space-y-2">
                  {liabilities.map((l, i) => (
                    <li key={i} className="flex items-center justify-between text-sm">
                      <span className="flex items-center gap-2 min-w-0">
                        <CreditCard size={14} className="text-muted-foreground flex-shrink-0" />
                        <span className="min-w-0">
                          <span className="text-foreground truncate">{l.liability_type}</span>
                          <span className="block text-[11px] text-muted-foreground truncate">
                            {l.lender} · {fmtPct(Number(l.rate), 2)} APR
                          </span>
                        </span>
                      </span>
                      <span className="text-xs text-muted-foreground tabular-nums flex-shrink-0">
                        {fmtMoney(Number(l.balance), { decimals: 1 })}
                      </span>
                    </li>
                  ))}
                </ul>
                <div className="flex items-center justify-between border-t border-border mt-3 pt-2 text-sm">
                  <span className="text-muted-foreground">Total liabilities</span>
                  <span className="font-semibold text-foreground tabular-nums">
                    {fmtMoney(totalLiabilities, { decimals: 1 })}
                  </span>
                </div>
                <p className="text-[10px] text-muted-foreground mt-1">Net worth = managed + held-away − liabilities</p>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Bento row 1 */}
      <div className="grid grid-cols-1 xl:grid-cols-4 gap-4">
        {/* Relationship Map */}
        <Card className="shadow-sm xl:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Relationship Map</CardTitle>
          </CardHeader>
          <CardContent>
            {assets.length === 0 ? (
              <EmptyState message="No asset categories" />
            ) : (
              <div className="space-y-2">
                <div className="text-center py-2">
                  <div className="inline-flex flex-col items-center">
                    <div className="w-16 h-16 rounded-full bg-brand-navy text-white flex items-center justify-center text-xs font-semibold text-center leading-tight px-1">
                      {row.name.replace(/^The\s+/, '')}
                    </div>
                  </div>
                </div>
                <ul className="space-y-1.5">
                  {assets.map((a, i) => {
                    const v = Number(a.managed_value);
                    return (
                      <li key={i} className="flex items-center justify-between text-sm">
                        <span className="text-foreground">{a.category}</span>
                        <span className="text-xs text-muted-foreground tabular-nums">
                          {fmtMoney(v, { decimals: 1 })}
                        </span>
                      </li>
                    );
                  })}
                </ul>
                <button
                  type="button"
                  onClick={() => navigate('/trust-estate?focus=family-map')}
                  className="text-xs font-medium text-primary hover:underline flex items-center gap-1 mt-3 cursor-pointer"
                >
                  View full map <ChevronRight size={13} />
                </button>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Insights */}
        <Card className="shadow-sm xl:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Insights</CardTitle>
          </CardHeader>
          <CardContent>
            {(() => {
              const insightCount = nbas.length || 3;
              const homeInsights = nbas.length
                ? nbas.slice(0, 3).map((n) => n.title)
                : [
                    'Held-away balances flagged for a consolidation conversation',
                    'Trust review recommended based on recent beneficiary changes',
                    'Engagement trend suggests a proactive check-in',
                  ];
              return (
                <>
                  <p className="text-sm text-muted-foreground mb-2">
                    {insightCount} insight{insightCount !== 1 ? 's' : ''} need{insightCount === 1 ? 's' : ''} action
                  </p>
                  <ul className="space-y-1 mb-3">
                    {homeInsights.map((insight, i) => (
                      <li key={i} className="flex items-start gap-1.5 text-xs text-foreground">
                        <AlertTriangle size={12} className={`${TONE_CLASSES[aTone].icon} mt-0.5 flex-shrink-0`} />
                        {insight}
                      </li>
                    ))}
                  </ul>
                  <button
                    onClick={() => navigate('/insights')}
                    className="text-xs font-medium text-primary hover:underline flex items-center gap-1 mt-3 cursor-pointer"
                  >
                    View Insights <ChevronRight size={13} />
                  </button>
                </>
              );
            })()}
          </CardContent>
        </Card>
      </div>

      {/* Bento row 2 */}
      <div className="grid grid-cols-1 xl:grid-cols-4 gap-4">
        {/* Trust & Estate Services */}
        <Card className="shadow-sm xl:col-span-1">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between">
              <CardTitle className="text-sm font-semibold">Trust & Estate Services</CardTitle>
              <button
                onClick={() => navigate('/trust-estate')}
                className="text-[10px] text-primary hover:underline cursor-pointer"
              >
                View all entities ({trusts.length})
              </button>
            </div>
          </CardHeader>
          <CardContent>
            {trusts.length === 0 ? (
              <EmptyState message="No trust entities" />
            ) : (
              <ul className="space-y-3">
                {trusts.slice(0, 3).map((t) => (
                  <li key={t.trust_id} className="border-b border-border last:border-0 pb-3 last:pb-0">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-medium text-foreground flex items-center gap-1.5">
                        <Landmark size={14} className="text-muted-foreground" />
                        {t.trust_name}
                      </span>
                      <span className="text-xs text-muted-foreground tabular-nums">
                        {fmtMoney(t.market_value, { decimals: 1 })}
                      </span>
                    </div>
                    <p className="text-xs text-muted-foreground mt-0.5 pl-5">
                      Trustee: {t.trustee} · {t.status}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        {/* Evidence & Governance */}
        <Card className="shadow-sm xl:col-span-1">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between">
              <CardTitle className="text-sm font-semibold">Evidence &amp; Governance</CardTitle>
              <span className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded border border-emerald-200 bg-emerald-50 text-emerald-700 font-medium">
                <GovernedAgenticIcon size={13} className="text-emerald-700" strokeWidth={2} /> Governed
              </span>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <EvidenceStat
              icon={Database}
              label="Structured Data"
              value={`${attrition?.evidence_tags?.length ?? 0} Sources`}
            />
            <EvidenceStat icon={FileStack} label="Unstructured Data" value={`${trusts.length * 4} Documents`} />
            <EvidenceStat icon={Sparkles} label="Insights Generated by AI" value={`${nbas.length} active`} />
            <p className="text-[10px] text-muted-foreground pt-1 border-t border-border">
              All insights are grounded in governed data.
            </p>
          </CardContent>
        </Card>

        {/* Recent Activity */}
        <Card className="shadow-sm xl:col-span-1">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Recent Activity</CardTitle>
          </CardHeader>
          <CardContent>
            <ActivityTimeline rows={activity} />
          </CardContent>
        </Card>

        {/* Next Best Actions */}
        <Card className="shadow-sm xl:col-span-1">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between">
              <CardTitle className="text-sm font-semibold flex items-center gap-1.5">
                <AgenticIcon size={14} /> Next Best Actions
              </CardTitle>
              <span className="text-[10px] px-2 py-0.5 rounded border border-primary/30 bg-primary/10 text-primary font-medium">
                Generated by Agents
              </span>
            </div>
          </CardHeader>
          <CardContent>
            {nbas.length === 0 ? (
              <EmptyState message="No recommended actions" />
            ) : (
              <div>
                {nbas.slice(0, 3).map((n, i) => (
                  <NextBestActionRow
                    key={i}
                    title={n.title}
                    body={n.body}
                    priority={n.priority}
                    onClick={() =>
                      navigate(
                        n.title.startsWith('Reconcile beneficiary') ? '/trust-estate?focus=beneficiary' : '/agents'
                      )
                    }
                  />
                ))}
                <button
                  onClick={() => navigate('/agents')}
                  className="text-xs font-medium text-primary hover:underline flex items-center gap-1 mt-3 cursor-pointer"
                >
                  View all recommended actions <ChevronRight size={13} />
                </button>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function EvidenceGroup({
  icon: Icon,
  title,
  bullets,
  linkLabel,
  onClick,
}: {
  icon: LucideIcon;
  title: string;
  bullets: string[];
  linkLabel: string;
  onClick: () => void;
}) {
  return (
    <div>
      <div className="flex items-center gap-2 mb-1.5">
        <Icon size={15} className="text-primary" />
        <p className="text-sm font-medium text-foreground">{title}</p>
      </div>
      {bullets.length === 0 ? (
        <p className="text-xs text-muted-foreground pl-6">No signals</p>
      ) : (
        <ul className="pl-6 space-y-1">
          {bullets.map((b, i) => (
            <li key={i} className="text-xs text-muted-foreground leading-snug list-disc list-outside ml-3">
              {b}
            </li>
          ))}
        </ul>
      )}
      <button
        onClick={onClick}
        className="text-xs font-medium text-primary hover:underline flex items-center gap-1 mt-1.5 pl-6 cursor-pointer"
      >
        {linkLabel} <ChevronRight size={12} />
      </button>
    </div>
  );
}
