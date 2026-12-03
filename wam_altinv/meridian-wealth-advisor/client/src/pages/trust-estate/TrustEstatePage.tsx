import { useMemo, useState, useEffect, useRef } from 'react';
import { useNavigate, useLocation } from 'react-router';
import { useAnalyticsQuery, Card, CardContent, CardHeader, CardTitle, DonutChart } from '@databricks/appkit-ui/react';
import {
  Landmark,
  CheckCircle2,
  CalendarClock,
  Users,
  PieChart,
  Eye,
  Trash2,
  ShieldCheck,
  Baby,
  HeartHandshake,
  Receipt,
  ChevronRight,
  type LucideIcon,
} from 'lucide-react';
import { DocumentViewerModal, type ViewerDoc } from '../../components/DocumentViewerModal';
import { useHousehold } from '../../contexts/HouseholdContext';
import { fmtMoney, fmtPct, type Tone } from '../../lib/format';
import { guardianshipStatus } from './guardianship';
import {
  KpiCard,
  RestrictedBadge,
  EmptyState,
  CardSkeleton,
  TONE_CLASSES,
} from '../../components/relationship/RelationshipPrimitives';
import { EstateStepper, Tabs } from '../../components/relationship/TrustEstatePrimitives';
import {
  FamilyMapCanvas,
  ReconciliationStrip,
  EntityProfilePanel,
  resolveBeneficiaries,
  parseAlerts,
  matchTrigger,
  RELATIONSHIP_COLORS,
  type Beneficiary,
  type BeneficiaryAlert,
  type BeneficiaryEdit,
} from '../../components/relationship/FamilyMap';

const COMPLEX_COLORS = ['#6ba7c8', '#4f9fe0', '#4f8f96', '#d9bc84', '#8fa6b6', '#7d8f9c'];

interface TrustRow {
  trust_id: string;
  trust_name: string;
  trust_type: string;
  trustee: string;
  funded_value: number;
  status: string;
  next_review: string;
}
interface WorkflowRow {
  milestone: string;
  status: string;
  due_date: string;
  sort_order: number;
}
interface ComplexRow {
  asset_class: string;
  value: number;
  pct: number;
}
interface DocRow {
  document_id: string;
  doc_name: string;
  doc_type: string;
  status: string;
  uploaded_at: string;
  file_path?: string | null;
}

/** A persisted add/update/delete of a document, stored in Lakebase. */
interface DocumentEdit {
  id?: number;
  document_id: string;
  edit_type: 'add' | 'update' | 'delete';
  patch: Partial<DocRow>;
}

/** Merge persisted edits over the seeded document rows: deletes drop rows,
 *  updates patch them, adds append new rows (newest first). */
function resolveDocuments(seeded: DocRow[], edits: DocumentEdit[]): DocRow[] {
  const deleted = new Set(edits.filter((e) => e.edit_type === 'delete').map((e) => e.document_id));
  const updates = new Map(edits.filter((e) => e.edit_type === 'update').map((e) => [e.document_id, e.patch]));
  const base = seeded
    .filter((d) => !deleted.has(d.document_id))
    .map((d) => (updates.has(d.document_id) ? { ...d, ...updates.get(d.document_id) } : d));
  const added = edits
    .filter((e) => e.edit_type === 'add' && !deleted.has(e.document_id))
    .map((e) => ({
      document_id: e.document_id,
      doc_name: e.patch.doc_name ?? 'Untitled Document',
      doc_type: e.patch.doc_type ?? 'Uploaded Document',
      status: e.patch.status ?? 'Pending',
      uploaded_at: e.patch.uploaded_at ?? 'Just now',
      file_path: e.patch.file_path ?? null,
    }));
  return [...added.reverse(), ...base];
}

export function TrustEstatePage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { household, params: hhParams } = useHousehold();
  const [mapTab, setMapTab] = useState('Family Map');

  const { data: trustsData, loading: trustsLoading } = useAnalyticsQuery('trusts', hhParams);
  const { data: workflowData } = useAnalyticsQuery('estate_workflow', hhParams);
  const { data: beneData } = useAnalyticsQuery('beneficiaries', hhParams);
  const { data: alertRows } = useAnalyticsQuery('beneficiary_alerts', hhParams);
  const { data: complexData } = useAnalyticsQuery('complex_assets', hhParams);
  const { data: docData } = useAnalyticsQuery('trust_documents', hhParams);

  const trusts = (trustsData ?? []) as unknown as TrustRow[];
  const workflow = (workflowData ?? []) as unknown as WorkflowRow[];
  const complex = (complexData ?? []) as unknown as ComplexRow[];
  const isRestricted = household.accessTier === 'restricted';

  // --- Document Inventory: seeded rows + Lakebase-persisted edits ---
  const seededDocs = useMemo<DocRow[]>(() => (docData ?? []) as unknown as DocRow[], [docData]);
  const [docEdits, setDocEdits] = useState<DocumentEdit[]>([]);
  const documents = useMemo(() => resolveDocuments(seededDocs, docEdits), [seededDocs, docEdits]);
  // Monotonic counter for client-generated ids on added rows.
  const addSeq = useRef(0);

  // Load persisted document edits when the household changes.
  useEffect(() => {
    setDocEdits([]);
    if (!household.householdId) return;
    fetch(`/api/lakebase/document-edits?household_id=${encodeURIComponent(household.householdId)}`)
      .then((r) => (r.ok ? r.json() : []))
      .then((rows: DocumentEdit[]) =>
        setDocEdits(
          (rows ?? []).map((r) => ({
            id: r.id,
            document_id: r.document_id,
            edit_type: r.edit_type,
            patch: r.patch ?? {},
          }))
        )
      )
      .catch(() => setDocEdits([]));
  }, [household.householdId]);

  const persistDoc = async (edit: DocumentEdit) => {
    setDocEdits((prev) => [...prev, edit]);
    try {
      await fetch('/api/lakebase/document-edits', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          household_id: household.householdId,
          document_id: edit.document_id,
          edit_type: edit.edit_type,
          patch: edit.patch,
          edited_by: 'advisor',
        }),
      });
    } catch {
      /* optimistic; demo tolerates transient */
    }
  };

  const removeDocument = (id: string) => void persistDoc({ document_id: id, edit_type: 'delete', patch: {} });

  const addDocument = () => {
    const id = `LOCAL_${(addSeq.current += 1)}_${Date.now()}`;
    void persistDoc({
      document_id: id,
      edit_type: 'add',
      patch: {
        doc_name: 'Untitled Document',
        doc_type: 'Uploaded Document',
        status: 'Pending',
        uploaded_at: 'Just now',
        file_path: null,
      },
    });
  };

  // --- Document viewer (opens the real PDF inline) ---
  const [viewerDoc, setViewerDoc] = useState<ViewerDoc | null>(null);
  const openDocById = (documentId: string) => {
    const d = documents.find((x) => x.document_id === documentId);
    if (d) {
      setViewerDoc({
        document_id: d.document_id,
        doc_name: d.doc_name,
        doc_type: d.doc_type,
        file_path: d.file_path ?? null,
      });
    } else {
      // Fallback: no matching row loaded — keep the AI clause view reachable.
      void navigate(`/documents?document=${encodeURIComponent(documentId)}`);
    }
  };

  // --- Family map state ---
  const [edits, setEdits] = useState<BeneficiaryEdit[]>([]);
  const [activeAlerts, setActiveAlerts] = useState<BeneficiaryAlert[]>([]);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [highlighted, setHighlighted] = useState<Set<string>>(new Set());

  const seededPeople = useMemo<Beneficiary[]>(() => (beneData ?? []) as unknown as Beneficiary[], [beneData]);
  const alerts = useMemo(() => parseAlerts((alertRows ?? []) as never[]), [alertRows]);

  // load persisted edits when household changes; reset family-map state first so
  // stale alerts / highlights from the previous household don't linger
  useEffect(() => {
    setEdits([]);
    setActiveAlerts([]);
    setHighlighted(new Set());
    setOpenKey(null);
    if (!household.householdId) return;
    fetch(`/api/lakebase/beneficiary-edits?household_id=${encodeURIComponent(household.householdId)}`)
      .then((r) => (r.ok ? r.json() : []))
      .then(
        (
          rows: Array<{
            person_key: string;
            edit_type: BeneficiaryEdit['edit_type'];
            patch: Partial<Beneficiary>;
            edited_at: string;
          }>
        ) =>
          setEdits(
            rows.map((r) => ({
              person_key: r.person_key,
              edit_type: r.edit_type,
              patch: r.patch ?? {},
              edited_at: r.edited_at,
            }))
          )
      )
      .catch(() => setEdits([]));
  }, [household.householdId]);

  const people = useMemo(() => resolveBeneficiaries(seededPeople, edits), [seededPeople, edits]);

  const complexTotal = useMemo(() => complex.reduce((s, c) => s + Number(c.value), 0), [complex]);
  const upcoming = workflow.filter((w) => !['complete', 'done'].includes((w.status ?? '').toLowerCase())).length;
  const estateOnTrack = !workflow.some((w) => ['blocked', 'overdue'].includes((w.status ?? '').toLowerCase()));

  // --- Guardianship: derived service-domain posture (no new backend query) ---
  const guardianship = useMemo(() => guardianshipStatus(people), [people]);
  const serviceDomains = useMemo<Array<{ label: string; icon: LucideIcon; tone: Tone; status: string }>>(
    () => [
      { label: 'Trust Administration', icon: Landmark, tone: 'neutral', status: `${trusts.length} active` },
      {
        label: 'Estate Settlement',
        icon: CalendarClock,
        tone: estateOnTrack ? 'positive' : 'warning',
        status: estateOnTrack ? 'On track' : 'Attention',
      },
      {
        label: 'Guardianship',
        icon: guardianship.hasMinors ? Baby : ShieldCheck,
        tone: guardianship.tone,
        status: guardianship.label,
      },
      {
        label: 'Investment Management',
        icon: PieChart,
        tone: 'neutral',
        status: fmtMoney(complexTotal, { decimals: 1 }),
      },
      { label: 'Philanthropic / Foundation', icon: HeartHandshake, tone: 'neutral', status: 'Advisory' },
      { label: 'Tax & Custody', icon: Receipt, tone: 'neutral', status: 'Coordinated' },
    ],
    [trusts.length, estateOnTrack, guardianship, complexTotal]
  );

  // --- Action handlers (declared before deep-link effect) ---
  const persist = async (edit: BeneficiaryEdit) => {
    setEdits((prev) => [...prev, edit]);
    try {
      await fetch('/api/lakebase/beneficiary-edits', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          household_id: household.householdId,
          person_key: edit.person_key,
          edit_type: edit.edit_type,
          patch: edit.patch,
          edited_by: 'advisor',
        }),
      });
    } catch {
      /* optimistic; demo tolerates transient */
    }
  };

  const fireAlert = (a: BeneficiaryAlert) => {
    setActiveAlerts((prev) => (prev.find((x) => x.alert_id === a.alert_id) ? prev : [...prev, a]));
    setHighlighted(new Set(a.affected_persons));
  };

  // deep-link: ?focus=beneficiary auto-fires the seeded doc_change beat
  useEffect(() => {
    if (!alerts.length) return;
    const params = new URLSearchParams(location.search);
    if (params.get('focus') === 'beneficiary') {
      const a = matchTrigger(alerts, 'doc_change:miller_amendment');
      if (a) fireAlert(a);
    }
    // fireAlert is stable within render; omitting from deps is intentional
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.search, alerts]);

  // deep-link: ?focus=family-map scrolls the Family & Beneficiary Map into view
  // (e.g. from the Relationship Hub "View full map" button)
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    if (params.get('focus') === 'family-map') {
      setMapTab('Family Map');
      // defer to next frame so the card is mounted before scrolling
      requestAnimationFrame(() => {
        document.getElementById('family-map')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
  }, [location.search]);

  const handleEdit = (key: string, patch: Partial<Beneficiary>) => {
    void persist({ person_key: key, edit_type: 'edit', patch, edited_at: new Date().toISOString() });
    // scripted beat: removing Emily's entitlement → pass-through + downstream impact
    if (key === 'emily_carter' && (patch.entitlement ?? '').trim() === '') {
      void persist({
        person_key: key,
        edit_type: 'edit',
        patch: { status: 'Pass-through' },
        edited_at: new Date().toISOString(),
      });
      const a = matchTrigger(alerts, 'edit:emily_entitlement_removed');
      if (a) fireAlert(a);
    }
  };

  const handleRemove = (key: string) => {
    const a = matchTrigger(
      alerts,
      `disharmony:${household.householdId === 'HH_WHITFIELD' ? 'whitfield_remove_remainder' : ''}`
    );
    if (a) {
      fireAlert(a);
      return;
    } // disharmony blocks the remove in the demo
    void persist({ person_key: key, edit_type: 'remove', patch: {}, edited_at: new Date().toISOString() });
    setOpenKey(null);
  };

  const handleConfirm = (key: string) => {
    void persist({
      person_key: key,
      edit_type: 'confirm',
      patch: { status: 'Confirmed' },
      edited_at: new Date().toISOString(),
    });
  };

  const confirmProposal = (a: BeneficiaryAlert) => {
    if (!a.proposed_person?.person_key) return;
    void persist({
      person_key: a.proposed_person.person_key,
      edit_type: 'add',
      patch: { ...a.proposed_person, household_id: household.householdId, status: 'Confirmed' } as Partial<Beneficiary>,
      edited_at: new Date().toISOString(),
    });
    setActiveAlerts((prev) => prev.filter((x) => x.alert_id !== a.alert_id));
  };

  const dismissAlert = (a: BeneficiaryAlert) =>
    setActiveAlerts((prev) => prev.filter((x) => x.alert_id !== a.alert_id));

  const reviewAlert = (a: BeneficiaryAlert) => {
    if (a.source_document_id) openDocById(a.source_document_id);
  };

  // --- Display people (merge proposals as dashed nodes) ---
  const displayPeople = useMemo(() => {
    const proposals = activeAlerts
      .map((a) => a.proposed_person)
      .filter((p): p is Partial<Beneficiary> => !!p?.person_key)
      .map((p) => ({ ...(p as Beneficiary), household_id: household.householdId }));
    const known = new Set(people.map((b) => b.person_key));
    return [...people, ...proposals.filter((p) => !known.has(p.person_key))];
  }, [people, activeAlerts, household.householdId]);

  const openBene = openKey ? (displayPeople.find((b) => b.person_key === openKey) ?? null) : null;
  const family = openBene
    ? {
        parents: displayPeople.filter((b) => b.person_key === openBene.parent_key),
        children: displayPeople.filter((b) => b.parent_key === openBene.person_key),
      }
    : { parents: [], children: [] };

  return (
    <div className="space-y-5">
      {/* Title */}
      <div>
        <div className="flex items-center gap-2">
          <h2 className="text-3xl font-semibold tracking-tight text-foreground">Trust &amp; Estate Services</h2>
          {isRestricted && <RestrictedBadge />}
        </div>
        <p className="text-sm text-muted-foreground mt-1">
          Integrated trust and estate oversight with proactive insights to help you navigate complexity and protect what
          matters most.
        </p>
      </div>

      {/* 5 stat cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <KpiCard
          label="Trust Entities"
          value={String(trusts.length)}
          sub={`${trusts.length} Total Active`}
          icon={Landmark}
          loading={trustsLoading}
        />
        <KpiCard
          label="Estate Status"
          value={estateOnTrack ? 'On Track' : 'Attention'}
          sub="All estates aligned to plan"
          tone={estateOnTrack ? 'positive' : 'warning'}
          icon={CheckCircle2}
        />
        <KpiCard label="Upcoming Decisions" value={String(upcoming)} sub="Next 90 days" icon={CalendarClock} />
        <KpiCard label="Beneficiaries" value={String(people.length)} sub="Across all entities" icon={Users} />
        <KpiCard
          label="Complex Assets"
          value={fmtMoney(complexTotal, { decimals: 1 })}
          sub="of total value"
          icon={PieChart}
        />
      </div>

      {/* Service Domains — Meridian Partners trust-service coverage, incl. Guardianship */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground lg:w-32 lg:flex-shrink-0">
          Service Domains
        </span>
        <div className="flex flex-wrap items-center gap-2">
          {serviceDomains.map((d) => {
            const c = TONE_CLASSES[d.tone];
            const active = d.label === 'Guardianship';
            return (
              <span
                key={d.label}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                  active ? `${c.border} ${c.bg} ${c.text}` : 'border-border bg-muted/40 text-muted-foreground'
                }`}
                title={`${d.label} — ${d.status}`}
              >
                <d.icon size={13} strokeWidth={1.75} className={active ? c.icon : 'text-muted-foreground'} />
                {d.label}
                <span className={`text-[10px] ${active ? c.text : 'text-muted-foreground/70'}`}>· {d.status}</span>
              </span>
            );
          })}
        </div>
      </div>

      {/* Row A: Guardianship (2 cols) + Estate Workflow Status (1 col) */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4 items-stretch">
        {/* Guardianship service-domain status (derived from beneficiaries) */}
        <Card className={`shadow-sm border ${TONE_CLASSES[guardianship.tone].border} xl:col-span-2 h-full`}>
          <CardContent className="flex items-start gap-3 pt-4 pb-4">
            <div
              className={`flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-full ${TONE_CLASSES[guardianship.tone].bg} ${TONE_CLASSES[guardianship.tone].icon}`}
            >
              {guardianship.hasMinors ? (
                <Baby size={18} strokeWidth={1.75} />
              ) : (
                <ShieldCheck size={18} strokeWidth={1.75} />
              )}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <p className="text-sm font-semibold text-foreground">Guardianship</p>
                <span
                  className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${TONE_CLASSES[guardianship.tone].badge}`}
                >
                  {guardianship.label}
                </span>
              </div>
              <p className="mt-1 text-sm text-muted-foreground leading-snug">{guardianship.headline}</p>
              <p className="mt-1 text-[11px] text-muted-foreground">
                Meridian Partners guardianship services coordinate protection and fiduciary oversight for minor and
                incapacitated beneficiaries.
              </p>
            </div>
          </CardContent>
        </Card>

        <Card className="shadow-sm h-full">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold">Estate Workflow Status</CardTitle>
          </CardHeader>
          <CardContent>
            <EstateStepper rows={workflow} />
          </CardContent>
        </Card>
      </div>

      {/* Row B: Document Inventory + Complex Assets Overview */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card className="shadow-sm xl:col-span-2">
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <CardTitle className="text-sm font-semibold">Document Inventory</CardTitle>
                <span className="text-[10px] px-2 py-0.5 rounded border border-border bg-muted text-muted-foreground font-medium">
                  {documents.length} Documents
                </span>
                <button
                  type="button"
                  onClick={() => void navigate('/documents')}
                  className="text-[11px] font-medium text-primary hover:underline flex items-center gap-0.5"
                >
                  Clause Review Needed <ChevronRight size={12} />
                </button>
              </div>
              <button type="button" onClick={addDocument} className="text-xs font-medium text-primary hover:underline">
                + Add Document
              </button>
            </div>
          </CardHeader>
          <CardContent>
            {trustsLoading ? (
              <CardSkeleton rows={5} />
            ) : documents.length === 0 ? (
              <EmptyState message="No documents on file" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm [&_th]:px-3 [&_td]:px-3 [&_th:first-child]:pl-0 [&_td:first-child]:pl-0 [&_th:last-child]:pr-0 [&_td:last-child]:pr-0">
                  <thead>
                    <tr className="text-left text-xs text-muted-foreground border-b border-border">
                      <th className="pb-2 font-medium">Document Name</th>
                      <th className="pb-2 font-medium">Type</th>
                      <th className="pb-2 font-medium">Status</th>
                      <th className="pb-2 font-medium">Uploaded</th>
                      <th className="pb-2 font-medium">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {documents.map((d) => (
                      <tr key={d.document_id} className="border-b border-border last:border-0">
                        <td className="py-2 font-medium text-foreground">{d.doc_name}</td>
                        <td className="py-2 text-muted-foreground">{d.doc_type}</td>
                        <td className="py-2">
                          <span className="inline-flex items-center gap-1 text-xs text-emerald-600">
                            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 inline-block" /> {d.status}
                          </span>
                        </td>
                        <td className="py-2 text-muted-foreground">{d.uploaded_at}</td>
                        <td className="py-2">
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              title="View document"
                              onClick={() => openDocById(d.document_id)}
                              className="text-muted-foreground hover:text-primary"
                            >
                              <Eye size={15} />
                            </button>
                            <button
                              type="button"
                              title="Remove document"
                              onClick={() => removeDocument(d.document_id)}
                              className="text-muted-foreground hover:text-destructive"
                            >
                              <Trash2 size={15} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="shadow-sm cursor-pointer transition-colors hover:border-primary/50 hover:shadow-md">
          <button
            type="button"
            onClick={() => void navigate('/managed-assets#complex')}
            className="w-full text-left"
            aria-label="View managed assets detail"
          >
            <CardHeader className="pb-2">
              <div className="flex items-center gap-2">
                <CardTitle className="text-sm font-semibold">Complex Assets Overview</CardTitle>
                <span className="text-[10px] px-2 py-0.5 rounded border border-border bg-muted text-muted-foreground font-medium">
                  {complex.length} Assets
                </span>
                <span className="ml-auto inline-flex items-center gap-0.5 text-[11px] text-primary font-medium">
                  View managed assets <ChevronRight size={13} />
                </span>
              </div>
            </CardHeader>
          </button>
          <CardContent>
            {complex.length === 0 ? (
              <EmptyState message="No complex assets" />
            ) : (
              <>
                <div className="relative">
                  <DonutChart
                    data={complex.map((c, i) => ({
                      asset_class: c.asset_class,
                      value: Number(c.value),
                      itemStyle: {
                        color: COMPLEX_COLORS[i % COMPLEX_COLORS.length],
                        borderWidth: 2,
                        borderColor: 'var(--card)',
                      },
                    }))}
                    colors={complex.map((_c, i) => COMPLEX_COLORS[i % COMPLEX_COLORS.length])}
                    showLegend={false}
                    showLabels={false}
                    innerRadius={52}
                    height={180}
                  />
                  <div className="absolute left-[60%] top-1/2 -translate-x-1/2 -translate-y-1/2 flex flex-col items-center text-center pointer-events-none">
                    <span className="text-lg font-semibold text-foreground">
                      {fmtMoney(complexTotal, { decimals: 1 })}
                    </span>
                    <span className="text-[10px] text-muted-foreground">Total Value</span>
                  </div>
                </div>
                <ul className="space-y-1.5 mt-2">
                  {complex.map((c, i) => (
                    <li key={i} className="flex items-center justify-between text-xs">
                      <span className="flex items-center gap-1.5 text-foreground">
                        <span
                          className="w-2 h-2 rounded-full inline-block"
                          style={{ background: COMPLEX_COLORS[i % COMPLEX_COLORS.length] }}
                        />
                        {c.asset_class}
                      </span>
                      <span className="text-muted-foreground tabular-nums">
                        {fmtMoney(c.value, { decimals: 1 })} · {fmtPct(c.pct)}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Row 2: Family & Beneficiary Map (full-width) */}
      <Card id="family-map" className="shadow-sm scroll-mt-24">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-semibold">Family &amp; Beneficiary Map</CardTitle>
        </CardHeader>
        <CardContent>
          <Tabs tabs={['Family Map', 'Entities']} active={mapTab} onSelect={setMapTab} />
          <div className="relative pt-3">
            {activeAlerts.length > 0 && (
              <div className="mb-3">
                <ReconciliationStrip
                  alerts={activeAlerts}
                  onReview={reviewAlert}
                  onConfirm={confirmProposal}
                  onDismiss={dismissAlert}
                />
              </div>
            )}
            {mapTab === 'Family Map' ? (
              <FamilyMapCanvas
                key={household.householdId}
                people={displayPeople}
                highlightedKeys={highlighted}
                onOpenPerson={setOpenKey}
              />
            ) : (
              /* Entities tab: list displayPeople */
              <ul className="grid grid-cols-1 md:grid-cols-2 gap-2">
                {displayPeople.map((b) => (
                  <li
                    key={b.person_key}
                    className="flex items-center justify-between rounded border border-border bg-muted/30 px-2.5 py-1.5"
                  >
                    <span className="text-sm text-foreground">{b.person}</span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded border border-border bg-background text-muted-foreground">
                      {b.role}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            {openBene && (
              <EntityProfilePanel
                key={openBene.person_key}
                beneficiary={openBene}
                family={family}
                onEdit={(patch) => handleEdit(openBene.person_key, patch)}
                onRemove={() => handleRemove(openBene.person_key)}
                onConfirm={() => handleConfirm(openBene.person_key)}
                onClose={() => setOpenKey(null)}
                onOpenDocument={openDocById}
              />
            )}
          </div>
          {/* Legend */}
          <div className="mt-3 flex flex-wrap items-center gap-4 text-[10px] text-muted-foreground">
            <span className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-full inline-block" style={{ background: RELATIONSHIP_COLORS.grantor }} />{' '}
              Grantor
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-full inline-block" style={{ background: RELATIONSHIP_COLORS.trustee }} />{' '}
              Trustee
            </span>
            <span className="flex items-center gap-1">
              <span
                className="w-2 h-2 rounded-full inline-block"
                style={{ background: RELATIONSHIP_COLORS.beneficiary }}
              />{' '}
              Beneficiary
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-full inline-block" style={{ background: RELATIONSHIP_COLORS.spouse }} />{' '}
              Surviving Spouse
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded border border-dashed border-primary inline-block" /> Agent-Proposed
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded border border-dashed border-muted-foreground/50 inline-block" />{' '}
              Pass-through
            </span>
          </div>
        </CardContent>
      </Card>

      <DocumentViewerModal doc={viewerDoc} onClose={() => setViewerDoc(null)} />
    </div>
  );
}
