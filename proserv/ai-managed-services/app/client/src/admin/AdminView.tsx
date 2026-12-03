/**
 * Admin — demo-operator functions kept out of the main demo UI:
 *   - Reset the demo with Lakebase branching
 *   - Observability: Ask Genie trace experiment, workspace link
 *   - "See how it's working with Databricks" (→ /platform)
 *   - Show technical details in chat (View trace links, agent steps)
 * Add more operator tools here.
 */
import { useCallback, useEffect, useState } from 'react';
import { NavLink, useNavigate } from 'react-router';
import { Spinner } from '@databricks/appkit-ui/react';
import { AlertTriangle, ArrowUpRight, CheckCircle2, FlaskConical, GitBranch, Layers, RefreshCw, RotateCcw, Settings, Wrench } from 'lucide-react';
import { fetchDemoState, resetDemoState, useSession, type DemoStateCheck } from '@/lib/api';
import { conversationStore } from '@/lib/conversations';
import { dataMutated } from '@/lib/events';
import { usePersona } from '@/lib/persona';
import { setShowTechDetails, useShowTechDetails } from '@/lib/adminPrefs';
import { useAppMode } from '@/lib/live';
import { LivePanel } from './LivePanel';

export function AdminView() {
  const { me, config } = useSession();
  const { persona } = usePersona();
  const navigate = useNavigate();
  const showTech = useShowTechDetails();
  const modeInfo = useAppMode();
  const live = modeInfo?.mode === 'live';
  const [confirm, setConfirm] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [resetError, setResetError] = useState<string | null>(null);
  const [resetDone, setResetDone] = useState(false);
  const [state, setState] = useState<DemoStateCheck | null>(null);
  const [stateError, setStateError] = useState<string | null>(null);

  const loadState = useCallback(() => {
    setStateError(null);
    fetchDemoState().then(setState).catch((e: Error) => setStateError(e.message));
  }, []);
  useEffect(() => loadState(), [loadState]);

  async function handleReset() {
    setResetting(true);
    setResetError(null);
    try {
      const after = await resetDemoState();
      if (after) setState(after); else loadState();
      conversationStore.clear();
      try { window.localStorage.removeItem('app:dock:active-conversation-id'); } catch { /* no-op */ }
      dataMutated.emit();
      setConfirm(false);
      setResetDone(true);
    } catch (e) {
      setResetError((e as Error).message);
    } finally {
      setResetting(false);
    }
  }

  const base = me?.workspaceUrl?.replace(/\/$/, '') ?? null;
  const agentUrl = base && config?.agentMlflowExperimentId ? `${base}/ml/experiments/${config.agentMlflowExperimentId}` : null;

  return (
    <div className="mx-auto max-w-4xl px-4 sm:px-6 py-6 space-y-5">
      <div>
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">
          <Settings className="size-3.5" /> Admin
        </div>
        <h1 className="text-2xl font-semibold mt-1">{live ? 'Live operator tools' : 'Demo operator tools'}</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Functions for running and explaining the demo, kept out of the main experience.
        </p>
      </div>

      {live && modeInfo && <LivePanel mode={modeInfo} />}

      {/* Reset (demo only — live has "Reset live to day 0") */}
      {!live && <section className="rounded-xl border border-border bg-card p-5 space-y-4">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold flex items-center gap-2">
              <RotateCcw className="size-4" /> Reset the demo with Lakebase Branching
            </h2>
            <p className="text-sm text-muted-foreground mt-1">
              Remediation tasks, escalations, decisions and chats were written to Lakebase.
              Roll back to a clean slate to run the demo again from the top.
            </p>
          </div>
          {!confirm && (
            <button
              onClick={() => { setConfirm(true); setResetDone(false); }}
              className="shrink-0 inline-flex items-center gap-1.5 rounded-full bg-[var(--accent)] text-white px-3 py-1.5 text-xs font-medium hover:brightness-95 shadow-sm"
            >
              <RotateCcw className="size-3.5" /> Reset demo
            </button>
          )}
        </div>
        {/* Lakebase branching pitch — the reset IS the branching story.
            We sell the pattern (fork main, work on a side branch, throw it away)
            and frame the click as exactly that. */}
        <div className="rounded-lg border border-border bg-muted/40 p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <GitBranch className="size-4 text-[var(--accent)]" />
            Branch the database, not just the code
          </div>

          <BranchDiagram />

          <p className="text-xs text-muted-foreground leading-relaxed">
            <strong>Lakebase</strong> is Databricks-native serverless Postgres with
            <strong> copy-on-write branches</strong> — fork
            <code className="mx-1 rounded bg-background px-1 py-0.5 font-mono text-[11px] text-foreground border border-border">production</code>
            into a side branch instantly, with zero data copy. Try a schema
            migration, replay a customer scenario, ship a release candidate —
            throw the branch away when you're done. Same workflow your engineers
            already use on Git for code, now applied to the OLTP database
            powering this app.
          </p>

          <pre className="rounded bg-background border border-border p-2 text-[11px] font-mono text-foreground overflow-x-auto">
{`$ databricks postgres create-branch dev-reset \\
    --source-branch projects/<id>/branches/production`}
          </pre>
        </div>
        <ZeroStateCheck state={state} error={stateError} onRefresh={loadState} />
        {resetDone && (
          <div className="rounded-md border border-[var(--severity-success,#16a34a)]/40 bg-[var(--severity-success,#16a34a)]/5 px-3 py-2 text-sm flex items-center justify-between gap-3">
            <span>Demo state restored.</span>
            <button onClick={() => navigate(persona === 'vp' ? '/vp' : '/')} className="text-xs font-medium underline">
              Go to the start
            </button>
          </div>
        )}
        {resetError && (
          <div className="rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm text-destructive">{resetError}</div>
        )}
        {confirm && (
          <div className="flex items-center justify-end gap-2">
            <button
              onClick={() => setConfirm(false)}
              disabled={resetting}
              className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-muted disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              onClick={() => void handleReset()}
              disabled={resetting}
              className="rounded-md bg-[var(--accent)] text-white px-3 py-1.5 text-sm font-medium hover:brightness-95 disabled:opacity-70"
            >
              {resetting ? (
                <span className="inline-flex items-center gap-2"><Spinner /> Branching and restoring…</span>
              ) : (
                <span className="inline-flex items-center gap-1.5"><GitBranch className="size-4" /> Branch &amp; restore the demo state</span>
              )}
            </button>
          </div>
        )}
      </section>}

      {/* How it works */}
      <section className="rounded-xl border border-border bg-card p-5 flex items-start justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold flex items-center gap-2">
            <Layers className="size-4" /> See how it&apos;s working with Databricks
          </h2>
          <p className="text-sm text-muted-foreground mt-1">
            The Data + AI architecture behind the app: pipelines, Unity Catalog, Genie, agents and Lakebase.
          </p>
        </div>
        <NavLink
          to="/platform"
          className="shrink-0 inline-flex items-center gap-1.5 rounded-full border border-border px-3 py-1.5 text-xs font-medium hover:border-foreground/40"
        >
          Open <ArrowUpRight className="size-3" />
        </NavLink>
      </section>

      {/* Observability */}
      <section className="rounded-xl border border-border bg-card p-5 space-y-3">
        <h2 className="text-base font-semibold flex items-center gap-2">
          <FlaskConical className="size-4" /> Agent traces &amp; observability
        </h2>
        <p className="text-sm text-muted-foreground">
          Every assistant turn is traced in MLflow (agent run, tool calls and Genie spans), with thumbs-up/down attached as assessments.
        </p>
        <div className="flex flex-wrap gap-2">
          {agentUrl && <ExtLink href={agentUrl} label="Ask Genie traces" />}
          {me?.workspaceUrl && <ExtLink href={me.workspaceUrl} label="Open workspace" />}
          {!agentUrl && <span className="text-xs text-muted-foreground">Trace experiments not configured.</span>}
        </div>
        <label className="flex items-center justify-between gap-4 rounded-lg border border-border bg-muted/30 px-3 py-2.5 cursor-pointer">
          <span>
            <span className="text-sm font-medium flex items-center gap-1.5"><Wrench className="size-3.5" /> Show technical details in chat</span>
            <span className="block text-xs text-muted-foreground mt-0.5">
              Adds &ldquo;View trace&rdquo; links to answers and the &ldquo;Show agent steps&rdquo; button to Ask Genie.
            </span>
          </span>
          <input
            type="checkbox"
            checked={showTech}
            onChange={(e) => setShowTechDetails(e.target.checked)}
            className="size-4 accent-[var(--primary)]"
          />
        </label>
      </section>
    </div>
  );
}

function ExtLink({ href, label }: { href: string; label: string }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1.5 rounded-full border border-border bg-background px-3 py-1.5 text-xs font-medium hover:border-foreground/40"
    >
      {label} <ArrowUpRight className="size-3" />
    </a>
  );
}

/**
 * Tiny git-graph SVG: a `production` line running left → right with a `dev-reset`
 * branch arc forking off about 1/3 in. Two commit dots per line. Pure illustration —
 * no animation, no data. Used in the Reset dialog to sell the Lakebase branching pattern.
 */
function BranchDiagram() {
  return (
    <svg
      viewBox="0 0 480 120"
      className="w-full h-auto"
      aria-hidden
    >
      {/* production lane */}
      <line x1="20" y1="35" x2="460" y2="35" stroke="var(--primary)" strokeWidth="2.5" />
      <circle cx="60"  cy="35" r="5" fill="var(--primary)" />
      <circle cx="200" cy="35" r="5" fill="var(--primary)" />
      <circle cx="340" cy="35" r="5" fill="var(--primary)" />
      <circle cx="440" cy="35" r="6" fill="var(--primary)" stroke="var(--background)" strokeWidth="2" />
      <text x="20"  y="22" fontSize="11" fontWeight="700" fill="var(--primary)">production</text>
      <text x="440" y="22" fontSize="9"  fontWeight="600" fill="var(--muted-foreground)" textAnchor="end">HEAD · live</text>

      {/* fork arc from production at x=200 down to dev-reset lane y=80 */}
      <path
        d="M 200 35 C 220 35, 230 80, 260 80"
        fill="none"
        stroke="var(--accent)"
        strokeWidth="2.5"
      />
      {/* dev-reset lane */}
      <line x1="260" y1="80" x2="460" y2="80" stroke="var(--accent)" strokeWidth="2.5" strokeDasharray="4 3" />
      <circle cx="280" cy="80" r="5" fill="var(--accent)" />
      <circle cx="360" cy="80" r="5" fill="var(--accent)" />
      <circle cx="440" cy="80" r="6" fill="var(--accent)" stroke="var(--background)" strokeWidth="2" />
      <text x="280" y="100" fontSize="11" fontWeight="700" fill="var(--accent)">dev-reset</text>
      <text x="280" y="114" fontSize="9"  fontWeight="600" fill="var(--muted-foreground)">
        try the new schema · throw away when done
      </text>
    </svg>
  );
}

/**
 * Zero-state check — proves the reset landed on the predictable clean slate:
 * every finding open with an empty decision log, nothing the demo writes left
 * behind. Reads GET /api/admin/state (specifications/13-state-and-modes.md).
 */
function ZeroStateCheck({
  state,
  error,
  onRefresh,
}: {
  state: DemoStateCheck | null;
  error: string | null;
  onRefresh: () => void;
}) {
  if (error) {
    return (
      <div className="rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm text-destructive">
        Couldn&apos;t read demo state: {error}
      </div>
    );
  }
  if (!state) return null;
  const items: Array<[string, number]> = [
    ['Findings open', state.findingsOpen],
    ['Not open', state.findingsNotOpen],
    ['Decision-log entries', state.decisionLogEntries],
    ['Tasks', state.remediationTasks],
    ['Escalations', state.escalations],
    ['Chats', state.conversations],
    ['Reports', state.reports],
  ];
  return (
    <div
      className={`rounded-md border px-3 py-2.5 text-sm space-y-2 ${
        state.isZero
          ? 'border-[var(--success-subtle-foreground)]/30 bg-[var(--success-subtle)]'
          : 'border-[var(--warning-subtle-foreground)]/30 bg-[var(--warning-subtle)]'
      }`}
    >
      <div className="flex items-center justify-between gap-3">
        <span className="inline-flex items-center gap-2 font-medium">
          {state.isZero ? (
            <><CheckCircle2 className="size-4 text-[var(--success-subtle-foreground)]" /> Zero state: ready to demo</>
          ) : (
            <><AlertTriangle className="size-4 text-[var(--warning-subtle-foreground)]" /> Not at zero state: {state.issues.join(' · ')}</>
          )}
        </span>
        <button onClick={onRefresh} className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
          <RefreshCw className="size-3" /> Re-check
        </button>
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground tabular-nums">
        {items.map(([k, v]) => (
          <span key={k}>
            {k}: <strong className="text-foreground">{v}</strong>
            {k === 'Findings open' && <> / {state.findings}</>}
          </span>
        ))}
      </div>
    </div>
  );
}
