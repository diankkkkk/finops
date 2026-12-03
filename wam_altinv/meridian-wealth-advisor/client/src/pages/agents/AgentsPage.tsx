import { useState, useEffect, useMemo } from 'react';
import { useAnalyticsQuery, Card, CardContent, Badge } from '@databricks/appkit-ui/react';
import { sql } from '@databricks/appkit-ui/js';
import { marked } from 'marked';
import {
  CheckCircle2,
  Circle,
  Loader2,
  ChevronDown,
  ChevronUp,
  CheckCheck,
  Pencil,
  Eye,
  FileSearch,
} from 'lucide-react';
import { useHousehold } from '../../contexts/HouseholdContext';
import { useAdvisor } from '../../contexts/AdvisorContext';
import { useRoleNav } from '../../hooks/useRoleNav';
import { buildContextualDraft } from '../opportunities/contextualDraft';
import { AgenticIcon } from '../../components/AgenticIcon';

// ── Draft viewer — renders markdown, toggles to raw edit ─────────────────────

function DraftViewer({ text, onChange }: { text: string; onChange: (v: string) => void }) {
  const [editing, setEditing] = useState(false);
  const html = useMemo(() => marked.parse(text) as string, [text]);

  return (
    <div className="space-y-2">
      {editing ? (
        <textarea
          value={text}
          onChange={(e) => onChange(e.target.value)}
          rows={12}
          autoFocus
          className="w-full text-sm border rounded-md p-3 resize-none focus:outline-none focus:ring-1 focus:ring-ring bg-background text-foreground font-mono leading-relaxed"
        />
      ) : (
        <div
          className="md-body border rounded-md p-3 bg-background min-h-[160px]"
          dangerouslySetInnerHTML={{ __html: html }}
        />
      )}
      <button
        onClick={() => setEditing((v) => !v)}
        className="flex items-center gap-1 text-xs text-primary hover:underline"
      >
        {editing ? (
          <>
            <Eye className="w-3 h-3" /> Preview
          </>
        ) : (
          <>
            <Pencil className="w-3 h-3" /> Edit draft
          </>
        )}
      </button>
    </div>
  );
}

// ── Types (mirror the cascade query result shapes) ──────────────────────────────
interface CascadeRow {
  cascade_id: string;
  household_id: string;
  trigger_text: string;
  triggered_at: string;
  output_type: string;
}
interface StepRow {
  cascade_id: string;
  step_order: number;
  agent_name: string;
  summary: string;
  detail: string;
  status: string; // 'Completed' | 'In Progress' | 'Queued'
  evidence_ref: string;
}
interface OutputRow {
  cascade_id: string;
  plain_summary: string;
  talking_points: string[];
  risk_metrics: string;
  trust_officer_note: string;
  draft_text: string;
}

type StepDisplayStatus = 'completed' | 'in_progress' | 'queued';

function normalizeStatus(status: string): StepDisplayStatus {
  const s = (status ?? '').toLowerCase();
  if (s === 'completed') return 'completed';
  if (s === 'in progress' || s === 'in_progress') return 'in_progress';
  return 'queued';
}

// ── Sub-components ────────────────────────────────────────────────────────────

type StepView = {
  order: number;
  name: string;
  summary: string;
  detail: string;
  status: StepDisplayStatus;
  evidence: string;
};

function StatusIcon({ status }: { status: StepDisplayStatus }) {
  if (status === 'completed') return <CheckCircle2 className="w-5 h-5 text-emerald-600 flex-shrink-0" />;
  if (status === 'in_progress') return <Loader2 className="w-5 h-5 text-amber-500 flex-shrink-0 animate-spin" />;
  return <Circle className="w-5 h-5 text-muted-foreground flex-shrink-0" />;
}

function AgentStep({ step, visible, isLast }: { step: StepView; visible: boolean; isLast: boolean }) {
  const [expanded, setExpanded] = useState(false);
  const connectorColor = step.status === 'completed' ? 'bg-emerald-200' : 'bg-border';
  const labelTone =
    step.status === 'in_progress'
      ? 'text-amber-700'
      : step.status === 'queued'
        ? 'text-muted-foreground'
        : 'text-foreground';

  return (
    <div className={`transition-all duration-500 ${visible ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-2'}`}>
      <div className="flex gap-3">
        <div className="flex flex-col items-center">
          <StatusIcon status={step.status} />
          {!isLast && <div className={`w-px flex-1 ${connectorColor} mt-1 mb-1`} />}
        </div>
        <div className="pb-4 flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <p className={`text-sm font-semibold ${labelTone}`}>
              Agent {step.order}: {step.name}
            </p>
            {step.status === 'in_progress' && (
              <Badge variant="outline" className="text-[10px] py-0 border-amber-300 text-amber-700">
                In Progress
              </Badge>
            )}
            {step.status === 'queued' && (
              <Badge variant="outline" className="text-[10px] py-0 text-muted-foreground">
                Queued
              </Badge>
            )}
          </div>
          <p className="text-sm text-muted-foreground mt-0.5">{step.summary}</p>
          <div className="flex items-center gap-3 mt-1">
            <button
              type="button"
              onClick={() => setExpanded((v) => !v)}
              className="flex items-center gap-1 text-xs text-primary hover:underline"
            >
              {expanded ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
              {expanded ? 'Hide detail' : 'View detail'}
            </button>
            {step.evidence && (
              <span className="inline-flex items-center gap-1 text-[10px] text-muted-foreground">
                <FileSearch className="w-3 h-3" /> {step.evidence}
              </span>
            )}
          </div>
          {expanded && (
            <p className="mt-2 text-xs text-muted-foreground leading-relaxed bg-muted/50 rounded p-3 border">
              {step.detail}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

export function AgentsPage() {
  const navigate = useRoleNav();
  const { household, params: hhParams } = useHousehold();
  const { advisor } = useAdvisor();

  const { data: cascadeData, loading: cascadeLoading } = useAnalyticsQuery('agent_cascades', hhParams);
  const cascade = ((cascadeData as CascadeRow[] | null) ?? [])[0] ?? null;
  const cascadeId = cascade?.cascade_id ?? '';

  const stepParams = cascadeId ? { cascade_id: sql.string(cascadeId) } : undefined;
  const { data: stepsData, loading: stepsLoading } = useAnalyticsQuery('cascade_steps', stepParams);
  const { data: outputData } = useAnalyticsQuery('cascade_output', stepParams);

  const steps: StepView[] = useMemo(
    () =>
      ((stepsData as StepRow[] | null) ?? []).map((r) => ({
        order: Number(r.step_order),
        name: r.agent_name,
        summary: r.summary,
        detail: r.detail,
        status: normalizeStatus(r.status),
        evidence: r.evidence_ref,
      })),
    [stepsData]
  );
  const output = ((outputData as OutputRow[] | null) ?? [])[0] ?? null;
  const isRestricted = household.accessTier === 'restricted';

  const [visibleSteps, setVisibleSteps] = useState<number[]>([]);
  const [draftText, setDraftText] = useState('');
  const [draftLoading, setDraftLoading] = useState(false);
  const [approved, setApproved] = useState(false);

  // Stagger the step reveal; replay whenever the loaded cascade changes.
  useEffect(() => {
    setVisibleSteps([]);
    setApproved(false);
    const timers = steps.map((s, i) => setTimeout(() => setVisibleSteps((v) => [...v, s.order]), i * 400));
    return () => timers.forEach(clearTimeout);
  }, [cascadeId, steps.length]); // eslint-disable-line react-hooks/exhaustive-deps

  // Compose a deterministic fallback draft tied to THIS family's cascade.
  // Used when the LLM endpoint is unavailable or returns an error.
  const composedDraft = useMemo(
    () =>
      buildContextualDraft(output?.draft_text || output?.plain_summary || '', output?.talking_points, null, {
        name: advisor.name,
        title: advisor.title,
      }),
    [output?.draft_text, output?.plain_summary, output?.talking_points, advisor.name, advisor.title]
  );

  // Fetch an LLM-generated outreach draft (at-most-once-per-day-per-household,
  // cached in Lakebase). Falls back to the deterministic composedDraft on error.
  // Keyed on householdId + output so it re-runs when the family or cascade changes.
  useEffect(() => {
    const hhId = household.householdId;
    if (!hhId || !output) return;
    let ignore = false;
    const body = {
      household_id: hhId,
      household_name: household.name,
      plain_summary: output.plain_summary,
      talking_points: output.talking_points,
      advisor_name: advisor.name,
      advisor_title: advisor.title,
    };
    const run = async () => {
      setDraftLoading(true);
      try {
        const res = await fetch(`/api/outreach-draft?household_id=${encodeURIComponent(hhId)}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        });
        if (ignore) return;
        if (res.ok) {
          const data = (await res.json()) as { draft_text: string };
          if (!ignore) setDraftText(data.draft_text);
        } else {
          setDraftText(composedDraft);
        }
      } catch {
        if (!ignore) setDraftText(composedDraft);
      } finally {
        if (!ignore) setDraftLoading(false);
      }
    };
    void run();
    return () => {
      ignore = true;
    };
  }, [household.householdId, output]); // eslint-disable-line react-hooks/exhaustive-deps

  // After approval, the In-Progress step completes and the Queued step advances.
  const displaySteps: StepView[] = useMemo(
    () =>
      approved
        ? steps.map((s) =>
            s.status === 'in_progress'
              ? { ...s, status: 'completed' }
              : s.status === 'queued'
                ? { ...s, status: 'in_progress' }
                : s
          )
        : steps,
    [steps, approved]
  );

  if (cascadeLoading) {
    return <div className="text-sm text-muted-foreground py-10 text-center">Loading cascade…</div>;
  }
  if (!cascade) {
    return (
      <div className="max-w-[1400px]">
        <div className="rounded-lg border border-border bg-muted/30 p-8 text-center">
          <p className="text-sm font-medium text-foreground">No active cascade for this household</p>
          <p className="text-xs text-muted-foreground mt-1">
            Proactive agents have not raised a cascade for {household.name}.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5 max-w-[1400px]">
      {/* Trigger banner */}
      <div
        className={`rounded-lg border p-4 ${isRestricted ? 'border-amber-200 bg-amber-50' : 'border-border bg-muted/40'}`}
      >
        <div className="flex items-start gap-4">
          <div className="relative flex-shrink-0 mt-0.5">
            <span className="relative inline-flex h-3 w-3 rounded-full bg-emerald-500" />
          </div>
          <div>
            <p className="text-sm font-semibold text-foreground">Agent Cascade — {household.name}</p>
            <p className="text-sm text-muted-foreground mt-0.5">{cascade.trigger_text}</p>
            <p className="text-xs text-muted-foreground mt-1">Triggered {cascade.triggered_at}</p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-5 items-start">
        {/* ── Left: agent cascade timeline ── */}
        <Card className="shadow-sm">
          <CardContent className="pt-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-4">Agent Cascade</p>
            {stepsLoading ? (
              <div className="text-sm text-muted-foreground py-4">Loading steps…</div>
            ) : (
              <div>
                {displaySteps.map((step, i) => (
                  <AgentStep
                    key={step.order}
                    step={step}
                    visible={visibleSteps.includes(step.order)}
                    isLast={i === displaySteps.length - 1}
                  />
                ))}
              </div>
            )}
            <div className="mt-5 pt-4 border-t text-xs text-muted-foreground">
              {displaySteps.length} agents · Last run {cascade.triggered_at} ·{' '}
              <span className="text-primary underline underline-offset-2">View history</span>
            </div>
          </CardContent>
        </Card>

        {/* ── Right: recommendation output + human-in-the-loop ── */}
        <div className="space-y-4">
          {output && (
            <Card className="shadow-sm">
              <CardContent className="pt-5 space-y-3">
                <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  <AgenticIcon size={13} className="text-primary flex-shrink-0" /> Recommendation
                </p>
                <p className="text-sm text-foreground">{output.plain_summary}</p>
                {output.talking_points.length > 0 && (
                  <ul className="space-y-1.5">
                    {output.talking_points.map((tp, i) => (
                      <li key={i} className="flex gap-2 text-sm text-muted-foreground">
                        <span className="text-primary">•</span>
                        <span>{tp}</span>
                      </li>
                    ))}
                  </ul>
                )}
                <div className="flex flex-wrap gap-2 pt-1">
                  <span className="text-[10px] px-2 py-0.5 rounded border border-border bg-muted text-muted-foreground font-medium">
                    {output.risk_metrics}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground italic border-t pt-3">
                  Trust Officer note: {output.trust_officer_note}
                </p>
              </CardContent>
            </Card>
          )}

          <Card className="shadow-sm">
            <CardContent className="pt-5 space-y-3">
              <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                <AgenticIcon size={13} className="text-primary flex-shrink-0" /> Draft Communication
              </p>
              {approved ? (
                <div className="flex flex-col items-center justify-center gap-2 py-6 text-emerald-600">
                  <CheckCheck className="w-8 h-8" />
                  <p className="text-sm font-semibold">Communication approved &amp; queued</p>
                  <p className="text-xs text-muted-foreground">Audit record saved</p>
                </div>
              ) : (
                <>
                  {draftLoading ? (
                    <div className="flex items-center gap-2 text-sm text-muted-foreground py-6 justify-center">
                      <Loader2 className="w-4 h-4 animate-spin" />
                      Drafting…
                    </div>
                  ) : (
                    <DraftViewer text={draftText} onChange={setDraftText} />
                  )}
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setApproved(true)}
                      disabled={draftLoading}
                      className="flex-1 bg-primary text-primary-foreground text-sm font-medium py-2 px-4 rounded-md hover:bg-primary/90 transition-colors disabled:opacity-50"
                    >
                      Approve &amp; Send
                    </button>
                    <button
                      type="button"
                      onClick={() => void navigate('/')}
                      className="flex-1 border text-sm font-medium py-2 px-4 rounded-md hover:bg-muted transition-colors text-foreground"
                    >
                      Dismiss
                    </button>
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
