import { useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import { useAnalyticsQuery, Card, CardContent } from '@databricks/appkit-ui/react';
import { sql } from '@databricks/appkit-ui/js';
import { ChevronLeft, ShieldCheck, CheckCircle2, ChevronRight, Users, FileText } from 'lucide-react';
import { AgenticIcon } from '../../components/AgenticIcon';
import { DocumentViewerModal, type ViewerDoc } from '../../components/DocumentViewerModal';
import { useHousehold } from '../../contexts/HouseholdContext';
import { EmptyState, CardSkeleton, RestrictedBadge } from '../../components/relationship/RelationshipPrimitives';
import { Tabs, ProactiveAgentsPanel } from '../../components/relationship/TrustEstatePrimitives';
import { fmtMoney, fmtPct } from '../../lib/format';
import { useAdvisor } from '../../contexts/AdvisorContext';
import {
  ClauseCard,
  RiskRow,
  RecommendationCTA,
  groupClausesByArticle,
  clauseTypeTabs,
  type ClauseItem,
} from '../../components/relationship/ClauseIntelligencePrimitives';

interface DocRow {
  document_id: string;
  doc_name: string;
  doc_type: string;
  status: string;
  uploaded_at: string;
  page_count: number;
  file_path?: string | null;
}
interface AnalysisRow {
  document_id: string;
  overall_risk: string;
  distribution_risk: string;
  creditor_exposure: string;
  investment_risk: string;
  risk_rationale: string;
  why_it_matters: string[];
  next_steps: string[];
  citations: string[];
  rec_title: string;
  rec_body: string;
  rec_impact: string;
  rec_est_time: string;
}

interface LiquidityRow {
  available: number;
  sufficiency_note: string;
  line_label: string;
  line_value: number;
  sort_order: number;
}
interface AssetCtxRow {
  net_value: number;
  as_of: string;
  alloc_label: string;
  alloc_pct: number;
  sort_order: number;
}
interface LinkedInsightRow {
  insight: string;
  source: string;
  updated: string;
  has_evidence: boolean;
  sort_order: number;
}
interface BeneRow {
  person: string;
  relationship_type: string;
}
interface AgentRow {
  name: string;
  status: string;
  scope: string;
  last_run: string;
  output_type: string;
}
interface CascadeRow {
  cascade_id: string;
  household_id: string;
}
interface OutputRow {
  cascade_id: string;
  plain_summary: string;
  talking_points: string[];
  risk_metrics: string;
  trust_officer_note: string;
  draft_text: string;
}
interface HouseholdBookRow {
  household_id: string;
  trust_officer: string;
}

// A document is "analyzed" (default-selectable) once extraction has run.
const ANALYZED_STATUSES = ['data extracted'];

export function ClauseIntelligencePage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { household, params: hhParams } = useHousehold();
  const isRestricted = household.accessTier === 'restricted';

  const { data: docsData, loading: docsLoading } = useAnalyticsQuery('trust_documents', hhParams);
  const docs = (docsData ?? []) as unknown as DocRow[];

  // Selected document: ?document= param > Trust Agreement > first analyzed doc > first doc > none
  const urlDoc = searchParams.get('document') ?? '';
  const selectedDoc = useMemo(() => {
    if (urlDoc) {
      const match = docs.find((d) => d.document_id === urlDoc);
      if (match) return match;
    }
    const trustAgreement = docs.find((d) => (d.doc_type ?? '') === 'Trust Agreement');
    const analyzed = docs.find((d) => ANALYZED_STATUSES.includes((d.status ?? '').toLowerCase()));
    return trustAgreement ?? analyzed ?? docs[0] ?? null;
  }, [docs, urlDoc]);

  const [viewerDoc, setViewerDoc] = useState<ViewerDoc | null>(null);

  const docParams = selectedDoc ? { document_id: sql.string(selectedDoc.document_id) } : undefined;
  const { data: clauseData, loading: clausesLoading } = useAnalyticsQuery('extracted_clauses', docParams);
  const { data: analysisData } = useAnalyticsQuery('clause_analysis', docParams);

  const clauses = (clauseData ?? []) as unknown as ClauseItem[];
  const analysis = ((analysisData ?? []) as unknown as AnalysisRow[])[0] ?? null;

  const { advisor, params: advisorParams } = useAdvisor();
  const { data: bookData } = useAnalyticsQuery('households', advisorParams);
  const trustOfficer =
    ((bookData ?? []) as unknown as HouseholdBookRow[]).find((h) => h.household_id === household.householdId)
      ?.trust_officer ?? '—';

  const { data: liqData, loading: liqLoading } = useAnalyticsQuery('household_liquidity', hhParams);
  const { data: assetCtxData } = useAnalyticsQuery('asset_context', hhParams);
  const { data: linkedData } = useAnalyticsQuery('linked_insights', hhParams);
  const { data: beneData } = useAnalyticsQuery('beneficiaries', hhParams);
  const { data: agentData, loading: agentLoading } = useAnalyticsQuery('proactive_agents', hhParams);
  const { data: cascadeData } = useAnalyticsQuery('agent_cascades', hhParams);

  const liquidity = (liqData ?? []) as unknown as LiquidityRow[];
  const assetCtx = (assetCtxData ?? []) as unknown as AssetCtxRow[];
  const linked = (linkedData ?? []) as unknown as LinkedInsightRow[];
  const bene = (beneData ?? []) as unknown as BeneRow[];
  const agents = (agentData ?? []) as unknown as AgentRow[];
  const cascade = ((cascadeData ?? []) as unknown as CascadeRow[])[0] ?? null;

  const cascadeParams = cascade ? { cascade_id: sql.string(cascade.cascade_id) } : undefined;
  const { data: outputData } = useAnalyticsQuery('cascade_output', cascadeParams);
  const cascadeOutput = ((outputData ?? []) as unknown as OutputRow[])[0] ?? null;

  const tabs = useMemo(() => clauseTypeTabs(clauses), [clauses]);
  const activeTab = searchParams.get('clause_tab') ?? 'All Clauses';
  const visibleClauses = activeTab === 'All Clauses' ? clauses : clauses.filter((c) => c.clause_type === activeTab);
  const grouped = useMemo(() => groupClausesByArticle(visibleClauses), [visibleClauses]);

  function selectTab(label: string) {
    const next = new URLSearchParams(searchParams);
    next.set('clause_tab', label);
    setSearchParams(next);
  }

  if (docsLoading) {
    return (
      <div className="space-y-5">
        <CardSkeleton rows={4} />
      </div>
    );
  }
  if (!selectedDoc) {
    return (
      <div className="space-y-5">
        <button
          type="button"
          onClick={() => void navigate('/trust-estate')}
          className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
        >
          <ChevronLeft className="w-3.5 h-3.5" /> Back to Trust &amp; Estate
        </button>
        <EmptyState message="No trust documents in this household's queue yet." />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Breadcrumb + title */}
      <div className="space-y-2">
        <button
          type="button"
          onClick={() => void navigate('/trust-estate')}
          className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
        >
          <ChevronLeft className="w-3.5 h-3.5" /> Back to Trust &amp; Estate
        </button>
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="flex items-center gap-2 text-2xl font-semibold text-foreground">
                <AgenticIcon size={22} className="text-primary flex-shrink-0" /> Clause Intelligence
              </h1>
              <span className="text-[10px] px-1.5 py-0.5 rounded border border-primary/30 bg-primary/5 text-primary font-medium">
                AI Powered
              </span>
              {isRestricted && <RestrictedBadge />}
            </div>
            <p className="text-sm text-muted-foreground mt-1">
              Extracted trust language, plain-English interpretation, and recommended next steps.
            </p>
            {selectedDoc && (
              <button
                type="button"
                onClick={() =>
                  setViewerDoc({
                    document_id: selectedDoc.document_id,
                    doc_name: selectedDoc.doc_name,
                    doc_type: selectedDoc.doc_type,
                    file_path: selectedDoc.file_path ?? null,
                  })
                }
                className="mt-2 inline-flex items-center gap-1 rounded border border-border px-2 py-1 text-xs font-medium text-primary hover:bg-muted"
              >
                <FileText className="w-3.5 h-3.5" /> View original document
              </button>
            )}
          </div>

          {/* Source Document card */}
          <Card className="shadow-sm">
            <CardContent className="pt-3 pb-3 min-w-[280px]">
              <p className="text-[10px] uppercase tracking-wider text-muted-foreground font-medium">Source Document</p>
              <div className="flex items-start justify-between gap-3 mt-1">
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-foreground">{selectedDoc.doc_name}</p>
                  <p className="text-[11px] text-muted-foreground mt-0.5">
                    Executed {selectedDoc.uploaded_at} • {selectedDoc.page_count} pages
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    setViewerDoc({
                      document_id: selectedDoc.document_id,
                      doc_name: selectedDoc.doc_name,
                      doc_type: selectedDoc.doc_type,
                      file_path: selectedDoc.file_path ?? null,
                    })
                  }
                  className="flex-shrink-0 text-[11px] font-medium text-primary hover:underline"
                >
                  View document
                </button>
              </div>
              {docs.length > 1 && (
                <select
                  value={selectedDoc.document_id}
                  onChange={(e) => {
                    const next = new URLSearchParams(searchParams);
                    next.set('document', e.target.value);
                    setSearchParams(next);
                  }}
                  className="mt-2 w-full text-xs rounded border border-border bg-background px-2 py-1 text-foreground"
                >
                  {docs.map((d) => (
                    <option key={d.document_id} value={d.document_id}>
                      {d.doc_name}
                    </option>
                  ))}
                </select>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Three columns */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* COLUMN_1 */}
        <Card className="shadow-sm">
          <CardContent className="pt-4 space-y-3">
            <div className="flex items-center gap-2">
              <span className="w-5 h-5 rounded-full bg-primary text-primary-foreground text-[11px] flex items-center justify-center font-semibold">
                1
              </span>
              <p className="text-sm font-semibold text-foreground">Extracted Trust Language</p>
              <span className="text-[10px] px-1.5 py-0.5 rounded border border-border bg-muted text-muted-foreground font-medium">
                {clauses.length} Clauses Detected
              </span>
            </div>
            <Tabs
              tabs={tabs.map((t) => `${t.label} ${t.count}`)}
              active={`${activeTab} ${tabs.find((t) => t.label === activeTab)?.count ?? 0}`}
              onSelect={(t) => selectTab(t.replace(/\s+\d+$/, ''))}
            />
            {clausesLoading ? (
              <CardSkeleton rows={4} />
            ) : clauses.length === 0 ? (
              <EmptyState message="No clauses extracted for this document yet." />
            ) : (
              <div className="space-y-4">
                {grouped.map((g) => (
                  <div key={g.article} className="space-y-3">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                      {g.article}
                    </p>
                    {g.clauses.map((c) => (
                      <ClauseCard
                        key={c.clause_id}
                        clause={c}
                        onViewEvidence={
                          selectedDoc
                            ? () =>
                                setViewerDoc({
                                  document_id: selectedDoc.document_id,
                                  doc_name: selectedDoc.doc_name,
                                  doc_type: selectedDoc.doc_type,
                                  file_path: selectedDoc.file_path ?? null,
                                })
                            : undefined
                        }
                      />
                    ))}
                  </div>
                ))}
                <div className="flex items-center justify-between pt-2 border-t border-border">
                  <span className="text-[11px] text-muted-foreground">{clauses.length} clauses total</span>
                  <button
                    type="button"
                    className="text-[11px] font-medium text-primary hover:underline flex items-center gap-1"
                  >
                    View full clause map <ChevronRight className="w-3 h-3" />
                  </button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* COLUMN_2 */}
        <Card className="shadow-sm">
          <CardContent className="pt-4 space-y-4">
            <div className="flex items-center gap-2">
              <span className="w-5 h-5 rounded-full bg-primary text-primary-foreground text-[11px] flex items-center justify-center font-semibold">
                2
              </span>
              <p className="text-sm font-semibold text-foreground">Plain-English Interpretation &amp; Next Steps</p>
            </div>
            {clauses.length > 0 && (
              <div className="rounded-lg bg-amber-50/60 border border-amber-100 p-3">
                <p className="text-[11px] font-semibold text-foreground mb-1">What this means</p>
                <p className="text-xs text-muted-foreground leading-relaxed">{clauses[0].plain_english}</p>
              </div>
            )}
            {analysis && (
              <>
                <div>
                  <p className="text-[11px] font-semibold text-foreground mb-1.5">Why it matters</p>
                  <ul className="space-y-1.5">
                    {(analysis.why_it_matters ?? []).map((w, i) => (
                      <li key={i} className="flex items-start gap-1.5 text-xs text-muted-foreground">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 flex-shrink-0 mt-0.5" />
                        <span>{w}</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="text-[11px] font-semibold text-foreground mb-1.5">Recommended next steps</p>
                  <ol className="space-y-1.5">
                    {(analysis.next_steps ?? []).map((s, i) => (
                      <li key={i} className="flex items-start gap-2 text-xs text-muted-foreground">
                        <span className="w-4 h-4 rounded-full bg-muted text-foreground text-[10px] flex items-center justify-center font-semibold flex-shrink-0 mt-0.5">
                          {i + 1}
                        </span>
                        <span>{s}</span>
                      </li>
                    ))}
                  </ol>
                </div>
                <div>
                  <p className="text-[11px] font-semibold text-foreground mb-1.5">Citations</p>
                  <div className="flex gap-1.5 flex-wrap">
                    {(analysis.citations ?? []).map((c) => (
                      <span
                        key={c}
                        className="text-[10px] px-2 py-0.5 rounded border border-border bg-muted text-muted-foreground font-medium"
                      >
                        {c}
                      </span>
                    ))}
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>

        {/* COLUMN_3 */}
        <Card className="shadow-sm">
          <CardContent className="pt-4 space-y-4">
            <div className="flex items-center gap-2">
              <span className="w-5 h-5 rounded-full bg-primary text-primary-foreground text-[11px] flex items-center justify-center font-semibold">
                3
              </span>
              <p className="text-sm font-semibold text-foreground">AI Risk &amp; Suitability Indicator</p>
            </div>
            {analysis && (
              <>
                <div className="flex items-center gap-2">
                  <ShieldCheck className="w-8 h-8 text-emerald-600 flex-shrink-0" />
                  <div>
                    <p className="text-base font-semibold text-foreground">{analysis.overall_risk} Risk</p>
                    <p className="text-[11px] text-muted-foreground">Overall assessment</p>
                  </div>
                </div>
                <div>
                  <RiskRow label="Distribution Risk" level={analysis.distribution_risk} />
                  <RiskRow label="Creditor Exposure" level={analysis.creditor_exposure} />
                  <RiskRow label="Investment Risk" level={analysis.investment_risk} />
                </div>
                <button
                  type="button"
                  className="text-[11px] font-medium text-primary hover:underline flex items-center gap-1"
                >
                  View risk rationale <ChevronRight className="w-3 h-3" />
                </button>
                <RecommendationCTA
                  title={analysis.rec_title}
                  body={analysis.rec_body}
                  impact={analysis.rec_impact}
                  estTime={analysis.rec_est_time}
                />
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Bottom row — four context panels */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        {/* Household Liquidity */}
        <Card className="shadow-sm">
          <CardContent className="pt-4 space-y-2">
            <div className="flex items-center gap-2">
              <p className="text-xs font-semibold text-foreground">Household Liquidity</p>
              <span className="text-[10px] px-1.5 py-0.5 rounded border border-emerald-200 bg-emerald-50 text-emerald-700 font-medium">
                Live
              </span>
            </div>
            {liqLoading ? (
              <CardSkeleton rows={2} />
            ) : liquidity.length === 0 ? (
              <EmptyState message="No liquidity data" />
            ) : (
              <>
                <p className="text-lg font-semibold text-foreground">
                  {fmtMoney(liquidity[0].available, { decimals: 1 })}
                </p>
                <p className="text-[10px] text-muted-foreground">{liquidity[0].sufficiency_note}</p>
                <div className="space-y-1 pt-1">
                  {liquidity.map((l) => (
                    <div key={l.line_label} className="flex items-center justify-between text-[11px]">
                      <span className="text-muted-foreground">{l.line_label}</span>
                      <span className="text-foreground tabular-nums">{fmtMoney(l.line_value, { decimals: 1 })}</span>
                    </div>
                  ))}
                </div>
                <button
                  type="button"
                  className="text-[11px] font-medium text-primary hover:underline flex items-center gap-1 pt-1"
                >
                  View liquidity details <ChevronRight className="w-3 h-3" />
                </button>
              </>
            )}
          </CardContent>
        </Card>

        {/* Asset Context */}
        <Card className="shadow-sm">
          <CardContent className="pt-4 space-y-2">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-foreground">Asset Context</p>
              <span className="text-[10px] text-muted-foreground">As of {assetCtx[0]?.as_of ?? '—'}</span>
            </div>
            {assetCtx.length === 0 ? (
              <EmptyState message="No asset data" />
            ) : (
              <>
                <p className="text-lg font-semibold text-foreground">
                  {fmtMoney(assetCtx[0].net_value, { decimals: 1 })}
                </p>
                <p className="text-[10px] text-muted-foreground">Trust Net Value</p>
                <div className="space-y-1 pt-1">
                  {assetCtx.map((a) => (
                    <div key={a.alloc_label} className="flex items-center justify-between text-[11px]">
                      <span className="text-muted-foreground">{a.alloc_label}</span>
                      <span className="text-foreground tabular-nums">{fmtPct(a.alloc_pct)}</span>
                    </div>
                  ))}
                </div>
                <button
                  type="button"
                  className="text-[11px] font-medium text-primary hover:underline flex items-center gap-1 pt-1"
                >
                  View trust dashboard <ChevronRight className="w-3 h-3" />
                </button>
              </>
            )}
          </CardContent>
        </Card>

        {/* Beneficiary Overview */}
        <Card className="shadow-sm">
          <CardContent className="pt-4 space-y-2">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-foreground">Beneficiary Overview</p>
              <span className="text-[10px] text-muted-foreground">{bene.length} Beneficiaries</span>
            </div>
            {bene.length === 0 ? (
              <EmptyState message="No beneficiaries" />
            ) : (
              <>
                <ul className="space-y-2 pt-1">
                  {bene.slice(0, 4).map((b) => (
                    <li key={b.person} className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 min-w-0">
                        <Users className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
                        <span className="text-[11px] text-foreground truncate">{b.person}</span>
                      </span>
                      <span className="text-[10px] text-muted-foreground flex-shrink-0">{b.relationship_type}</span>
                    </li>
                  ))}
                </ul>
                <button
                  type="button"
                  className="text-[11px] font-medium text-primary hover:underline flex items-center gap-1 pt-1"
                >
                  View all beneficiaries <ChevronRight className="w-3 h-3" />
                </button>
              </>
            )}
          </CardContent>
        </Card>

        {/* Linked Insights */}
        <Card className="shadow-sm">
          <CardContent className="pt-4 space-y-2">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-foreground">Linked Insights</p>
              <span className="text-[10px] text-muted-foreground">{linked.length} Insights</span>
            </div>
            {linked.length === 0 ? (
              <EmptyState message="No linked insights" />
            ) : (
              <>
                <ul className="space-y-2.5 pt-1">
                  {linked.map((li) => (
                    <li key={li.insight} className="space-y-0.5">
                      <div className="flex items-start gap-1.5">
                        <span className="text-[11px] font-medium text-foreground leading-snug">{li.insight}</span>
                        {li.has_evidence && (
                          <span className="text-[9px] px-1 py-0.5 rounded border border-border bg-muted text-muted-foreground font-medium flex-shrink-0">
                            Evidence
                          </span>
                        )}
                      </div>
                      <p className="text-[10px] text-muted-foreground">
                        From: {li.source} · Updated {li.updated}
                      </p>
                    </li>
                  ))}
                </ul>
                <button
                  type="button"
                  className="text-[11px] font-medium text-primary hover:underline flex items-center gap-1 pt-1"
                >
                  View all insights <ChevronRight className="w-3 h-3" />
                </button>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Proactive Agents — full-width horizontal row */}
      <Card className="shadow-sm">
        <CardContent className="pt-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <p className="text-xs font-semibold text-foreground">Proactive Agents</p>
              {agents.length > 0 && (
                <span className="text-[10px] px-1.5 py-0.5 rounded border border-emerald-200 bg-emerald-50 text-emerald-700 font-medium">
                  {agents.filter((a) => (a.status ?? '').toLowerCase().includes('complet')).length} of {agents.length}{' '}
                  Completed
                </span>
              )}
            </div>
            <button
              type="button"
              onClick={() => void navigate('/agents')}
              className="text-[11px] font-medium text-primary hover:underline flex items-center gap-1"
            >
              View all agents and activity <ChevronRight className="w-3 h-3" />
            </button>
          </div>
          <ProactiveAgentsPanel rows={agents} loading={agentLoading} horizontal />
        </CardContent>
      </Card>

      {/* Human-in-the-Loop Approval */}
      <Card className="shadow-sm">
        <CardContent className="pt-4 space-y-4">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div>
              <p className="text-sm font-semibold text-foreground">Human-in-the-Loop Approval</p>
              <p className="text-xs text-muted-foreground">
                Review and approve the recommended action and supporting analysis.
              </p>
            </div>
            <span className="text-[10px] px-1.5 py-0.5 rounded border border-amber-200 bg-amber-50 text-amber-700 font-medium">
              Workflow Status: In Review
            </span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
            {/* Advisor Review */}
            <div className="rounded-lg border border-border p-3 space-y-1.5">
              <p className="text-[11px] font-semibold text-foreground">Advisor Review</p>
              <p className="text-sm font-medium text-foreground">{advisor.name}</p>
              <p className="text-[10px] text-muted-foreground">{advisor.title}</p>
              <span className="inline-block text-[10px] px-1.5 py-0.5 rounded border border-amber-200 bg-amber-50 text-amber-700 font-medium">
                In Review
              </span>
            </div>
            {/* Trust Officer Review */}
            <div className="rounded-lg border border-border p-3 space-y-1.5">
              <p className="text-[11px] font-semibold text-foreground">Trust Officer Review</p>
              <p className="text-sm font-medium text-foreground">{trustOfficer}</p>
              <p className="text-[10px] text-muted-foreground">Trust Officer</p>
              <span className="inline-block text-[10px] px-1.5 py-0.5 rounded border border-border bg-muted text-muted-foreground font-medium">
                Pending
              </span>
            </div>
            {/* Approval Summary */}
            <div className="rounded-lg border border-border p-3 space-y-1.5">
              <p className="text-[11px] font-semibold text-foreground">Approval Summary</p>
              <p className="text-xs text-foreground">1 of 2 reviews complete</p>
              <p className="text-[10px] text-muted-foreground">All approvals required to proceed</p>
              {cascadeOutput?.trust_officer_note && (
                <p className="text-[10px] text-muted-foreground italic leading-snug pt-1">
                  {cascadeOutput.trust_officer_note}
                </p>
              )}
            </div>
            {/* Governance & Provenance */}
            <div className="rounded-lg border border-border p-3 space-y-1.5">
              <div className="flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
                <p className="text-[11px] font-semibold text-foreground">Governance &amp; Provenance</p>
              </div>
              <div className="grid grid-cols-2 gap-1 text-[10px]">
                <span className="text-muted-foreground">Data Governance</span>
                <span className="text-emerald-700 font-medium">Compliant</span>
                <span className="text-muted-foreground">Model Version</span>
                <span className="text-foreground">v2.3.1</span>
                <span className="text-muted-foreground">Sources</span>
                <span className="text-foreground">12</span>
                <span className="text-muted-foreground">Confidentiality</span>
                <span className="text-foreground">{isRestricted ? 'Restricted' : 'Internal Use'}</span>
              </div>
            </div>
          </div>
          <p className="text-[10px] text-muted-foreground border-t border-border pt-3">
            Clause Intelligence uses AI to analyze documents and provide insights. Review all recommendations before
            acting.
          </p>
        </CardContent>
      </Card>

      <DocumentViewerModal doc={viewerDoc} onClose={() => setViewerDoc(null)} />
    </div>
  );
}
