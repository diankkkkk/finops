import React, { useState, useMemo } from 'react';
import { formatGBP, BREAK_TYPE_META } from '../data/mockData';
import { formatLimit } from '../data/actor';
import AIProposalCard from './AIProposalCard';
import ApplyFixCard from './ApplyFixCard';
import ApprovalAssistant from './ApprovalAssistant';

// Phases for the stepper display. States map into phase lanes.
// Full manual lifecycle — used for breaks that can't be fixed by a source-data
// correction (e.g. CRM_INELIGIBLE), which go through the apply/verify/close chain.
const PHASE_FLOW_MANUAL = [
  { key: 'Open',                 label: '1. Open' },
  { key: 'Investigating',        label: '2. Investigate' },
  { key: 'Resolution Proposed',  label: '3. Propose' },
  { key: 'Approved',             label: '4. Approve' },
  { key: 'Applied',              label: '5. Apply' },
  { key: 'Verified',             label: '6. Verify' },
  { key: 'Closed',               label: '7. Close' },
];

// Data-correction lifecycle — Approved → Apply fix → Auto-Resolved. There is no
// separate Apply/Verify/Close: the Fix-at-source card IS the apply step, and the
// re-run detection job auto-resolves the break. Terminal state = Auto-Resolved.
const PHASE_FLOW_DATA_FIX = [
  { key: 'Open',                 label: '1. Open' },
  { key: 'Investigating',        label: '2. Investigate' },
  { key: 'Resolution Proposed',  label: '3. Propose' },
  { key: 'Approved',             label: '4. Approve' },
  { key: 'Auto-Resolved (Data Corrected)', label: '5. Resolved' },
];

// External-remediation lifecycle — the fix is owned by another team. After
// approval the break is HANDED OFF to a non-terminal holding state where its
// RWA stays trapped; it only closes (releasing capital) once the team confirms.
const PHASE_FLOW_EXTERNAL = [
  { key: 'Open',                 label: '1. Open' },
  { key: 'Investigating',        label: '2. Investigate' },
  { key: 'Resolution Proposed',  label: '3. Propose' },
  { key: 'Approved',             label: '4. Approve' },
  { key: 'Pending External Remediation', label: '5. Hand off' },
  { key: 'Closed',               label: '6. Confirmed & closed' },
];

const SIDE_STATES = new Set(['On Hold', 'Escalated', 'False Positive']);
const TERMINAL_STATES = new Set(['Closed', 'False Positive', 'Auto-Resolved (Data Corrected)']);

const ACTION_META = {
  triage:         { label: 'Triage & assign',   tone: 'primary' },
  hold:           { label: 'Put on hold',       tone: 'neutral' },
  unhold:         { label: 'Resume',            tone: 'primary' },
  propose:        { label: 'Propose resolution',tone: 'primary' },
  approve:        { label: 'Approve',           tone: 'good' },
  reject:         { label: 'Reject',            tone: 'bad' },
  apply:          { label: 'Mark applied',      tone: 'primary' },
  handoff:        { label: 'Hand off to team',  tone: 'primary' },
  verify:         { label: 'Verify',            tone: 'good' },
  close:          { label: 'Close out',         tone: 'good' },
  escalate:       { label: 'Escalate',          tone: 'warn' },
  reassign:       { label: 'Reassign',          tone: 'primary' },
  false_positive: { label: 'Flag false positive', tone: 'neutral' },
};

// Break types whose fix is a source-data correction (handled by ApplyFixCard at the
// Approved state). Mirrors FIX_FIELD_MAP in api.py — all six re-sync a risk_positions
// column to the golden config value.
const DATA_FIXABLE_TYPES = new Set([
  'COLLATERAL_GAP', 'MISCLASSIFICATION', 'FX_MISMATCH', 'MATURITY_MISMATCH', 'LEI_MAPPING_GAP', 'CRM_INELIGIBLE',
]);

const STATE_BADGE_CLASS = {
  'Open':                'state-open',
  'Investigating':       'state-investigating',
  'On Hold':             'state-hold',
  'Resolution Proposed': 'state-proposed',
  'Approved':            'state-approved',
  'Applied':             'state-applied',
  'Pending External Remediation': 'state-pending-external',
  'Verified':            'state-verified',
  'Closed':              'state-closed',
  'Escalated':           'state-escalated',
  'False Positive':      'state-false',
  'Auto-Resolved (Data Corrected)': 'state-auto-resolved',
};

const ROOT_CAUSE_LABELS = {
  DATA_FEED_FAILURE:   'Data-feed failure',
  MASTER_DATA_STALE:   'Master data stale',
  CONFIG_DIVERGENCE:   'Config divergence (FX / calendar / rules)',
  MANUAL_ERROR:        'Manual entry error',
  REGULATORY_CHANGE:   'Regulatory change not propagated',
  SYSTEM_MAPPING:      'System mapping / join key',
};

export default function BreakDetail({ brk, fsm, capital, actor, actorRole, actorLimit, users = [], onBack, onTransition, onReload, onCounterpartyClick }) {
  const [activeAction, setActiveAction] = useState(null);
  const [form, setForm] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const meta = BREAK_TYPE_META[brk.break_type];
  const state = brk.state || brk.status || 'Open';

  const roleCode = useMemo(() => {
    const r = (actorRole || '').toLowerCase();
    // Two personas: analyst and lead (Lead Controller).
    if (r === 'lead' || r.includes('lead') || r.includes('controller')) return 'lead';
    return 'analyst';
  }, [actorRole]);

  // Break TYPE supports a source-data correction. Whether THIS break is actually
  // resolved that way depends on the chosen resolution_type once proposed.
  const typeFixable = DATA_FIXABLE_TYPES.has((brk.break_type || '').toUpperCase());
  const resolutionType = brk.resolution_type || null;   // 'data_fix' | 'external' | null (not yet proposed)
  const isExternal = resolutionType === 'external';
  // On the data-fix path if the type supports it AND the analyst didn't route it
  // externally. Before a resolution is chosen we assume the data-fix lane.
  const onDataFixPath = typeFixable && !isExternal;

  const availableActions = useMemo(() => {
    if (!fsm) return [];
    let list = fsm.transitions_by_state[state] || [];
    if (state === 'Approved') {
      if (onDataFixPath) {
        // Fix-at-source card handles Approved→resolve; hide manual "apply" AND the
        // direct external "close" so there's one clear path.
        list = list.filter(a => a.action !== 'apply' && a.action !== 'close');
      } else if (isExternal) {
        // External remediation: hide the data-fix "apply"; the path is close-out.
        list = list.filter(a => a.action !== 'apply');
      }
    }
    const actionRoles = fsm.action_roles || {};
    return list.map(a => {
      const allowed = actionRoles[a.action] || ['analyst', 'lead'];
      const permitted = allowed.includes(roleCode);
      return { ...a, ...ACTION_META[a.action], key: a.action, allowed, permitted };
    });
  }, [fsm, state, roleCode, onDataFixPath, isExternal]);

  const PHASE_FLOW = onDataFixPath ? PHASE_FLOW_DATA_FIX
    : isExternal ? PHASE_FLOW_EXTERNAL
    : PHASE_FLOW_MANUAL;
  const isTerminal = TERMINAL_STATES.has(state);
  const phaseIdx = PHASE_FLOW.findIndex(p => p.key === state);
  const isSideState = SIDE_STATES.has(state);

  const openForm = (action) => {
    setActiveAction(action);
    setError(null);
    // Pre-fill sensible defaults
    const defaults = {};
    if (action === 'triage')  defaults.assignee = brk.assignee || '';
    if (action === 'propose') defaults.expected_rwa_change_gbp = brk.rwa_excess;
    if (action === 'close')   defaults.rwa_released_gbp = brk.rwa_excess;
    if (action === 'approve') defaults.reviewer = '';
    setForm(defaults);
  };

  const closeForm = () => { setActiveAction(null); setForm({}); setError(null); };

  // Client-side validation before hitting the API — gives users a clear inline message
  const validateBeforeSubmit = () => {
    if (activeAction === 'propose') {
      if (!form.root_cause)     return 'Root cause is required.';
      if (!form.proposed_action || form.proposed_action.trim() === '')
                                return 'Proposed action is required.';
      if (form.resolution_type === 'external' && (!form.owner_team || !form.owner_team.trim()))
                                return 'Owning team is required for an external remediation.';
    }
    if (activeAction === 'approve') {
      if (!form.reviewer)       return 'Reviewer is required (different from assignee).';
      if (!form.rationale || form.rationale.trim() === '')
                                return 'Rationale is required.';
    }
    if (activeAction === 'reject' && !form.rejection_reason) return 'Rejection reason is required.';
    if (activeAction === 'apply' && !form.external_ticket_ref) return 'External ticket reference is required.';
    if (activeAction === 'close' && !form.closure_note) return 'Closure note is required.';
    if (activeAction === 'escalate' && !form.reason) return 'Escalation reason is required.';
    return null;
  };

  const submit = async () => {
    const validationError = validateBeforeSubmit();
    if (validationError) { setError(validationError); return; }
    setSubmitting(true);
    setError(null);
    try {
      // The FSM only allows `propose` from `Investigating`. The AI-Accept flow
      // can fire from `Open` though — so auto-triage to the current actor
      // first, then propose. This keeps the demo path "AI suggests → accept →
      // done" without forcing the user to click Triage manually.
      if (activeAction === 'propose' && (brk.state === 'Open' || brk.status === 'Open')) {
        await onTransition(brk.break_id, {
          action: 'triage',
          assignee: actor,
          severity: brk.severity,
        });
      }
      await onTransition(brk.break_id, { action: activeAction, ...form });
      closeForm();
    } catch (e) {
      setError(e.message);
    } finally {
      setSubmitting(false);
    }
  };

  const updateForm = (k, v) => setForm(prev => ({ ...prev, [k]: v }));

  return (
    <div className="detail-panel">
      <button className="back-btn" onClick={onBack}>&larr; Back to list</button>

      <div className="detail-header">
        <div>
          <h2 className="detail-title">{brk.break_id} &mdash; {brk.asset_id}</h2>
          <p className="detail-counterparty">
            <button className="cp-link" onClick={() => onCounterpartyClick && onCounterpartyClick(brk.counterparty)}>
              {brk.counterparty}
            </button>
            {' '}&middot; {brk.asset_type} &middot; {brk.currency} &middot; {brk.booking_entity} &middot; {brk.book} book
          </p>
        </div>
        <div className="detail-badges">
          <span className="type-badge" style={{ background: `${meta.color}22`, color: meta.color }}>{meta.label}</span>
          <span className={`severity-badge ${brk.severity.toLowerCase()}`}>{brk.severity}</span>
          <span className={`state-badge ${STATE_BADGE_CLASS[state]}`}>{state}</span>
          {brk.sla_breached && <span className="aging-pill breach">SLA breached &middot; {brk.days_outstanding}d</span>}
        </div>
      </div>

      {/* AI assistant: proposal generator (open / investigating) + approval advisor (when proposed) */}
      {(state === 'Open' || state === 'Investigating') && (
        <AIProposalCard
          breakId={brk.break_id}
          actor={actor}
          onAccept={(payload) => {
            setActiveAction('propose');
            setForm(prev => ({ ...prev, ...payload }));
          }}
        />
      )}
      {/* Fix-at-source: only relevant when the resolution is a source-data
          correction. It appears from the APPROVAL stage onward — once a
          resolution has been proposed (so the data-fix vs external path is
          actually chosen) and while it's approved — never at Investigating,
          where the analyst is still generating the AI proposal. Read-only
          preview at Resolution Proposed; the actual write is gated to Approved. */}
      {onDataFixPath && ['Resolution Proposed', 'Approved'].includes(state) && (
        <ApplyFixCard
          breakId={brk.break_id}
          actor={actor}
          state={state}
          canApply={state === 'Approved'}
          onResolved={() => { if (onReload) onReload(); }}
        />
      )}
      {/* External remediation: this break was handed to another team. Make it
          explicit that Fix-at-source does not apply here, and that capital is
          NOT released until the team confirms the fix. */}
      {isExternal && ['Resolution Proposed', 'Approved', 'Pending External Remediation'].includes(state) && (
        <div className="fix-card external-remediation">
          <div className="fix-card-header">
            <span className="fix-badge external">EXTERNAL REMEDIATION</span>
            <h4 className="fix-card-title">
              {state === 'Pending External Remediation' ? 'Awaiting the owning team' : 'Handled outside this tool'}
            </h4>
          </div>
          <p className="muted">
            The analyst routed this break to <strong>{brk.owner_team || 'another team'}</strong> for
            remediation, so there is no automated source-data correction to apply here. The fix is
            tracked externally{brk.external_ticket_ref ? <> under <code>{brk.external_ticket_ref}</code></> : ''}.
            {brk.resolution_note && <><br /><span className="muted">Rationale: {brk.resolution_note}</span></>}
          </p>
          {state === 'Approved' && (
            <p className="muted">
              On <strong>Hand off to team</strong> the break moves to <strong>Pending External Remediation</strong>.
              Its RWA stays inflated (capital is <strong>not</strong> released) until the team confirms the fix.
            </p>
          )}
          {state === 'Pending External Remediation' && (
            <div className="ext-pending-note">
              <span className="ext-pending-lock">⏳</span>
              <span>
                Capital remains trapped — the <strong>£{Math.round((brk.rwa_excess || 0) / 1e6).toLocaleString()}m</strong> RWA
                excess is still counted as inflated. Only <strong>Close out</strong> this break once {brk.owner_team || 'the owning team'} has
                confirmed the underlying data is corrected. Closing releases the capital.
              </span>
            </div>
          )}
        </div>
      )}
      {state === 'Resolution Proposed' && (
        <ApprovalAssistant breakId={brk.break_id} />
      )}

      {/* Stepper */}
      <div className="stepper">
        {PHASE_FLOW.map((p, i) => {
          const isLast = i === PHASE_FLOW.length - 1;
          const done = phaseIdx > i || (isLast && p.key === state) || (isLast && state === 'Closed');
          const active = p.key === state;
          return (
            <React.Fragment key={p.key}>
              <div className={`step ${done ? 'done' : ''} ${active ? 'active' : ''}`}>
                <div className="step-circle">{done ? '✓' : i + 1}</div>
                <div className="step-label">{p.label.split('. ')[1]}</div>
              </div>
              {i < PHASE_FLOW.length - 1 && <div className={`step-bar ${done ? 'done' : ''}`} />}
            </React.Fragment>
          );
        })}
        {isSideState && (
          <div className={`step side ${STATE_BADGE_CLASS[state]}`}>
            <div className="step-circle">!</div>
            <div className="step-label">{state}</div>
          </div>
        )}
      </div>

      <div className="detail-grid">
        {/* Impact */}
        <div className="detail-card impact-card">
          <h3>RWA Impact</h3>
          <div className="impact-row">
            <div className="impact-item">
              <span className="impact-label">Current RWA</span>
              <span className="impact-value bad">{formatGBP(brk.rwa_current)}</span>
            </div>
            <div className="impact-arrow">&rarr;</div>
            <div className="impact-item">
              <span className="impact-label">Correct RWA</span>
              <span className="impact-value good">{formatGBP(brk.rwa_correct)}</span>
            </div>
            <div className="impact-equals">=</div>
            <div className="impact-item">
              <span className="impact-label">Excess RWA</span>
              <span className="impact-value excess">{formatGBP(brk.rwa_excess)}</span>
            </div>
          </div>
          <div className="impact-bar-container">
            <div className="impact-bar">
              <div className="impact-bar-correct" style={{ width: `${(brk.rwa_correct / brk.rwa_current) * 100}%` }}></div>
              <div className="impact-bar-excess"></div>
            </div>
            <div className="impact-bar-labels">
              <span>Correct: {Math.round((brk.rwa_correct / brk.rwa_current) * 100)}%</span>
              <span>Excess: {Math.round((brk.rwa_excess / brk.rwa_current) * 100)}%</span>
            </div>
          </div>
        </div>

        {/* GL vs Risk */}
        <div className="detail-card comparison-card">
          <h3>GL vs Risk Comparison</h3>
          <table className="comparison-table">
            <thead><tr><th></th><th>General Ledger</th><th>Risk System</th></tr></thead>
            <tbody>
              <tr><td className="comp-label">Risk Category</td>
                <td className="comp-gl">{brk.gl_risk_category}</td>
                <td className={`comp-risk ${brk.gl_risk_category !== brk.risk_risk_category ? 'mismatch' : ''}`}>{brk.risk_risk_category}</td></tr>
              <tr><td className="comp-label">Risk Weight</td>
                <td className="comp-gl">{brk.gl_risk_weight}%</td>
                <td className={`comp-risk ${brk.gl_risk_weight !== brk.risk_risk_weight ? 'mismatch' : ''}`}>{brk.risk_risk_weight}%</td></tr>
              <tr><td className="comp-label">Notional (GBP)</td>
                <td className="comp-gl">{formatGBP(brk.notional_gbp)}</td>
                <td className={`comp-risk ${brk.risk_notional_gbp && brk.risk_notional_gbp !== brk.notional_gbp ? 'mismatch' : ''}`}>
                  {brk.risk_notional_gbp ? formatGBP(brk.risk_notional_gbp) : formatGBP(brk.notional_gbp)}</td></tr>
              <tr><td className="comp-label">LEI</td>
                <td className="comp-gl mono">{brk.lei || '—'}</td>
                <td className="comp-risk mono">{brk.lei || '—'}</td></tr>
              <tr><td className="comp-label">Break Value</td>
                <td className="comp-gl">{brk.gl_value}</td>
                <td className="comp-risk mismatch">{brk.risk_value}</td></tr>
            </tbody>
          </table>
        </div>

        {/* Description */}
        <div className="detail-card">
          <h3>Break Description</h3>
          <p className="detail-description">{brk.description}</p>
          {brk.resolution_path && (
            <>
              <h4 style={{ marginTop: 16 }}>Suggested resolution path</h4>
              <p className="detail-description">{brk.resolution_path}</p>
            </>
          )}
        </div>

        {/* Workflow state */}
        <div className="detail-card workflow-state-card">
          <h3>Workflow State</h3>
          <dl className="kv-grid">
            <dt>Current state</dt>             <dd><span className={`state-badge ${STATE_BADGE_CLASS[state]}`}>{state}</span></dd>
            <dt>Assignee</dt>                  <dd>{brk.assignee || <span className="unassigned">—</span>}</dd>
            <dt>Approved by</dt>               <dd>{brk.reviewer || brk.approver || <span className="unassigned">—</span>}</dd>
            <dt>Target resolution</dt>         <dd>{brk.target_resolution_date || <span className="unassigned">—</span>}</dd>
            <dt>Root cause</dt>                <dd>{brk.root_cause ? ROOT_CAUSE_LABELS[brk.root_cause] : <span className="unassigned">—</span>}</dd>
            {brk.resolution_type && (
              <>
                <dt>Resolution</dt>
                <dd>
                  {brk.resolution_type === 'external'
                    ? <>External remediation{brk.owner_team ? <> · <strong>{brk.owner_team}</strong></> : ''}</>
                    : 'Correct at source'}
                </dd>
              </>
            )}
            <dt>Proposed action</dt>           <dd>{brk.proposed_action || <span className="unassigned">—</span>}</dd>
            <dt>Expected RWA change</dt>       <dd>{brk.expected_rwa_change_gbp ? formatGBP(brk.expected_rwa_change_gbp) : <span className="unassigned">—</span>}</dd>
            <dt>External ticket</dt>           <dd className="mono">{brk.external_ticket_ref || <span className="unassigned">—</span>}</dd>
            <dt>SLA</dt>                       <dd>{brk.days_outstanding}d / {brk.sla_days}d target</dd>
            {brk.hold_reason && <><dt>Hold reason</dt><dd>{brk.hold_reason}</dd></>}
            {brk.closure_note && <><dt>Closure note</dt><dd>{brk.closure_note}</dd></>}
            {brk.rwa_released_gbp ? <><dt>RWA released</dt><dd>{formatGBP(brk.rwa_released_gbp)}</dd></> : null}
          </dl>
        </div>

        {/* Actions */}
        <div className="detail-card actions-card">
          <h3>Next actions</h3>
          {isTerminal ? (
            <div className={`terminal-banner ${STATE_BADGE_CLASS[state]}`}>
              <span className="terminal-icon">✓</span>
              <div>
                <strong>
                  {state === 'Auto-Resolved (Data Corrected)' ? 'Resolved — source data corrected'
                    : state === 'Closed' ? 'Closed'
                    : 'Flagged false positive'}
                </strong>
                <p className="muted">
                  {state === 'Auto-Resolved (Data Corrected)'
                    ? 'The underlying risk_positions record was corrected and the detection job confirmed the break no longer exists. No further action needed.'
                    : 'This break is in a terminal state — no further actions.'}
                  {brk.rwa_released_gbp ? <> RWA released: <strong>{formatGBP(brk.rwa_released_gbp)}</strong>.</> : null}
                </p>
              </div>
            </div>
          ) : availableActions.length === 0 ? (
            <p className="empty-note">No further actions available from the current state.</p>
          ) : (
            <>
              <p className="empty-note">
                Acting as <strong>{actor}</strong>{' '}
                <span className={`role-chip role-${roleCode}`}>
                  {roleCode === 'lead' ? 'Lead Controller' : 'Analyst'}
                </span>
              </p>
              <div className="action-buttons">
                {availableActions.map(a => (
                  <button
                    key={a.key}
                    className={`action-btn action-${a.tone} ${a.permitted ? '' : 'action-disabled'}`}
                    onClick={() => a.permitted && openForm(a.action)}
                    disabled={!a.permitted}
                    title={a.permitted
                      ? `Move break to ${a.to_state}`
                      : `${actor} (${roleCode}) cannot ${a.action}. Allowed roles: ${a.allowed.join(', ')}. Switch the "Acting As" dropdown.`}
                  >
                    {a.label} <span className="muted">→ {a.to_state}</span>
                    {!a.permitted && <span className="lock-icon" aria-hidden="true">🔒</span>}
                  </button>
                ))}
              </div>
              {availableActions.some(a => !a.permitted) && (
                <p className="role-hint">
                  Locked actions need a different role. Switch the <em>Acting As</em> dropdown in the header.
                </p>
              )}
            </>
          )}
        </div>

      </div>

      {/* Transition history — collapsible to keep the page tidy */}
      <TransitionHistory transitions={brk.transitions} />

      {/* Action modal */}
      {activeAction && (
        <ActionModal
          action={activeAction}
          form={form}
          setField={updateForm}
          brk={brk}
          actor={actor}
          users={users}
          submitting={submitting}
          error={error}
          onSubmit={submit}
          onClose={closeForm}
        />
      )}
    </div>
  );
}

// ---------------------------- Transition history (collapsible) ----------------------------
function TransitionHistory({ transitions }) {
  const [open, setOpen] = React.useState(false);
  const [modalOpen, setModalOpen] = React.useState(false);
  const list = (transitions || []).slice().reverse();
  const count = list.length;
  const preview = list.slice(0, 3);

  const renderEntry = (t, i) => (
    <li key={i} className="audit-entry">
      <div className="audit-dot" />
      <div className="audit-body">
        <div className="audit-action">
          {t.from_state ? <><strong>{t.from_state}</strong> → </> : null}
          <strong>{t.to_state}</strong>
          <span className="muted"> · {t.action}</span>
        </div>
        {t.payload && Object.keys(t.payload).length > 0 && (
          <div className="audit-payload">
            {Object.entries(t.payload).map(([k, v]) => (
              <span key={k} className="audit-kv">
                <b>{k}:</b> {typeof v === 'number' ? v.toLocaleString() : (v == null ? '—' : String(v))}
              </span>
            ))}
          </div>
        )}
        <div className="audit-meta">
          <span className="audit-ts mono">{t.ts}</span>
          <span className="audit-actor">{t.actor}</span>
        </div>
      </div>
    </li>
  );

  return (
    <div className="detail-card audit-card">
      <div className="audit-header">
        <h3>Transition history{count > 0 && <span className="audit-count">{count}</span>}</h3>
        {count > 0 && (
          <div className="audit-header-actions">
            <button className="btn-link" onClick={() => setOpen(o => !o)}>
              {open ? 'Collapse' : 'Show recent'}
            </button>
            <button className="btn-link" onClick={() => setModalOpen(true)}>
              View all ({count})
            </button>
          </div>
        )}
      </div>

      {count === 0 && (
        <p className="empty-note">No transitions recorded yet. Actions will appear here as the break moves through its lifecycle.</p>
      )}

      {count > 0 && !open && (
        <p className="audit-summary muted">
          Latest: <strong>{list[0].action}</strong> · {list[0].to_state}
          {list[0].actor && <> · by {list[0].actor}</>}
        </p>
      )}

      {count > 0 && open && (
        <ol className="audit-trail">{preview.map(renderEntry)}</ol>
      )}

      {count > preview.length && open && (
        <p className="muted" style={{ marginTop: 8, fontSize: 12 }}>
          {count - preview.length} more — click "View all" for full history.
        </p>
      )}

      {modalOpen && (
        <div className="modal-backdrop" onClick={() => setModalOpen(false)}>
          <div className="modal modal-wide" onClick={e => e.stopPropagation()}>
            <div className="modal-head">
              <h3>Transition history ({count})</h3>
              <button className="modal-close" onClick={() => setModalOpen(false)}>×</button>
            </div>
            <div className="modal-body modal-body-scroll">
              <ol className="audit-trail">{list.map(renderEntry)}</ol>
            </div>
            <div className="modal-footer">
              <span className="muted">Append-only · auditable</span>
              <button className="secondary-btn" onClick={() => setModalOpen(false)}>Close</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// ---------------------------- Action modal ----------------------------
function ActionModal({ action, form, setField, brk, actor, users = [], submitting, error, onSubmit, onClose }) {
  const meta = ACTION_META[action];
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={e => e.stopPropagation()}>
        <div className="modal-head">
          <h3>{meta.label}</h3>
          <button className="modal-close" onClick={onClose}>×</button>
        </div>
        <div className="modal-body">
          {error && <div className="modal-error">{error}</div>}
          {action === 'triage' && <TriageForm form={form} setField={setField} brk={brk} users={users} />}
          {action === 'hold'   && <HoldForm form={form} setField={setField} />}
          {action === 'unhold' && <ReadOnlyForm text="Resume the break and return it to Investigating." />}
          {action === 'propose' && (
            <>
              {(brk.state === 'Open' || brk.status === 'Open') && (
                <div className="modal-info">
                  This break is still <strong>Open</strong>. Submitting will first triage it to <strong>{actor}</strong> (you), then post the proposal — two transitions in one click.
                </div>
              )}
              <ProposeForm form={form} setField={setField} brk={brk} />
            </>
          )}
          {action === 'approve' && <ApproveForm form={form} setField={setField} brk={brk} users={users} />}
          {action === 'reject'  && <RejectForm form={form} setField={setField} brk={brk} users={users} />}
          {action === 'apply'   && <ApplyForm form={form} setField={setField} />}
          {action === 'verify'  && <ReadOnlyForm text="Confirm that the next reconciliation batch no longer flags this break. This normally happens T+1 after Apply." />}
          {action === 'close'   && <CloseForm form={form} setField={setField} brk={brk} />}
          {action === 'escalate' && <ReasonForm field="reason" form={form} setField={setField} placeholder="Why are you escalating? (e.g. SLA breach, cross-team dependency, regulatory deadline)" />}
          {action === 'reassign' && <ReassignForm form={form} setField={setField} users={users} />}
          {action === 'false_positive' && <FalsePositiveForm form={form} setField={setField} brk={brk} users={users} />}
        </div>
        <div className="modal-footer">
          <span className="muted">You will act as <strong>{actor}</strong></span>
          <div>
            <button className="secondary-btn" onClick={onClose} disabled={submitting}>Cancel</button>
            <button className={`action-btn action-${meta.tone}`} onClick={onSubmit} disabled={submitting}>
              {submitting ? 'Saving…' : meta.label}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children, hint }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

function TriageForm({ form, setField, brk, users = [] }) {
  return (
    <>
      <Field label="Assignee">
        <select value={form.assignee || ''} onChange={e => setField('assignee', e.target.value)}>
          <option value="">— choose analyst —</option>
          {(users || []).filter(u => u.role === 'analyst').map(u => (
            <option key={u.email} value={u.display_name}>{u.display_name} — {u.team || 'Analyst'}</option>
          ))}
        </select>
      </Field>
      <Field label="Confirmed severity">
        <select value={form.severity || brk.severity} onChange={e => setField('severity', e.target.value)}>
          <option>Critical</option><option>High</option><option>Medium</option>
        </select>
      </Field>
      <Field label="Target resolution date" hint="Defaults to SLA target from severity.">
        <input type="date" value={form.target_resolution_date || ''} onChange={e => setField('target_resolution_date', e.target.value)} />
      </Field>
    </>
  );
}

function HoldForm({ form, setField }) {
  return (
    <>
      <Field label="Hold reason">
        <textarea rows={3} value={form.hold_reason || ''} onChange={e => setField('hold_reason', e.target.value)}
          placeholder="e.g. awaiting counterparty LEI confirmation from GLEIF; blocked on CMS data refresh." />
      </Field>
      <Field label="Expected unblock date">
        <input type="date" value={form.unblock_date || ''} onChange={e => setField('unblock_date', e.target.value)} />
      </Field>
    </>
  );
}

const DATA_FIXABLE_TYPES_FORM = new Set([
  'COLLATERAL_GAP', 'MISCLASSIFICATION', 'FX_MISMATCH', 'MATURITY_MISMATCH', 'LEI_MAPPING_GAP', 'CRM_INELIGIBLE',
]);

function ProposeForm({ form, setField, brk }) {
  const rootCauseMissing = !form.root_cause;
  const actionMissing = !form.proposed_action || form.proposed_action.trim() === '';
  const typeFixable = DATA_FIXABLE_TYPES_FORM.has((brk.break_type || '').toUpperCase());
  // Default the resolution type to a source-data correction when the break type
  // supports it; otherwise external. The chooser lets the analyst override.
  const rtype = form.resolution_type || (typeFixable ? 'data_fix' : 'external');
  if (!form.resolution_type) setField('resolution_type', rtype);
  const isExternal = rtype === 'external';
  const ownerMissing = isExternal && (!form.owner_team || !form.owner_team.trim());
  return (
    <>
      <Field label="How will this be resolved? *" hint="Choose whether the fix is a source-data correction handled here, or a remediation owned by another team.">
        <div className="resolution-choice">
          <label className={`resolution-opt ${rtype === 'data_fix' ? 'sel' : ''} ${!typeFixable ? 'disabled' : ''}`}>
            <input type="radio" name="rtype" value="data_fix" checked={rtype === 'data_fix'}
              disabled={!typeFixable}
              onChange={() => { setField('resolution_type', 'data_fix'); setField('owner_team', ''); }} />
            <span><strong>Correct at source</strong><br /><span className="muted">Realign the risk position to the golden value (Fix-at-source), auto-resolves.</span></span>
          </label>
          <label className={`resolution-opt ${isExternal ? 'sel' : ''}`}>
            <input type="radio" name="rtype" value="external" checked={isExternal}
              onChange={() => setField('resolution_type', 'external')} />
            <span><strong>External remediation</strong><br /><span className="muted">Hand off to another team (e.g. Data Engineering upstream feed fix). Closes without a source write.</span></span>
          </label>
        </div>
      </Field>
      {isExternal && (
        <>
          <Field label="Owning team *" hint={ownerMissing ? 'Required — who owns the remediation?' : null} required>
            <select
              value={form.owner_team || ''}
              onChange={e => setField('owner_team', e.target.value)}
              className={ownerMissing ? 'field-missing' : ''}
            >
              <option value="">— choose —</option>
              {['Data Engineering', 'Source System Owner', 'Treasury / Market Data', 'KYC / Reference Data',
                'Reg Policy', 'Collateral Management', 'Front Office'].map(t => <option key={t} value={t}>{t}</option>)}
            </select>
          </Field>
          <Field label="External ticket ref" hint="Optional — the tracking ticket in the owning team's system.">
            <input type="text" value={form.external_ticket_ref || ''}
              onChange={e => setField('external_ticket_ref', e.target.value)}
              placeholder="e.g. DE-4821, JIRA-1234" />
          </Field>
        </>
      )}
      <Field label="Root cause *" hint={rootCauseMissing ? 'Required — pick the closest match.' : null} required>
        <select
          value={form.root_cause || ''}
          onChange={e => setField('root_cause', e.target.value)}
          className={rootCauseMissing ? 'field-missing' : ''}
        >
          <option value="">— choose —</option>
          {Object.entries({
            DATA_FEED_FAILURE: 'Data-feed failure',
            MASTER_DATA_STALE: 'Master data stale',
            CONFIG_DIVERGENCE: 'Config divergence (FX / calendar / rules)',
            MANUAL_ERROR: 'Manual entry error',
            REGULATORY_CHANGE: 'Regulatory change not propagated',
            SYSTEM_MAPPING: 'System mapping / join key',
          }).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </Field>
      <Field label="Proposed action *" hint={actionMissing ? 'Required — what system and what change?' : 'What system and what change?'} required>
        <textarea
          rows={4}
          value={form.proposed_action || ''}
          onChange={e => setField('proposed_action', e.target.value)}
          className={actionMissing ? 'field-missing' : ''}
          placeholder={brk.resolution_path || 'e.g. Update counterparty master data in risk system to match GL; refresh overnight feed.'}
        />
      </Field>
      <Field label="Expected RWA change (£)" hint={`Default is the current excess of ${Math.round((brk.rwa_excess || 0) / 1e6).toLocaleString()} £m.`}>
        <input type="number" step="1000000"
          value={form.expected_rwa_change_gbp ?? brk.rwa_excess ?? 0}
          onChange={e => setField('expected_rwa_change_gbp', Number(e.target.value))} />
      </Field>
      {form.regulatory_reference && (
        <Field label="Regulatory reference (from AI proposal)">
          <input type="text" value={form.regulatory_reference} readOnly className="readonly-input" />
        </Field>
      )}
    </>
  );
}

function ApproveForm({ form, setField, brk, users = [] }) {
  // Lead Controllers sign off. Maker-checker: the approver must differ from the
  // analyst who worked the break. No approval-limit tiers — leads approve any size.
  const leads = users.filter(u => u.role === 'lead');
  const rwa = brk.rwa_excess || 0;

  return (
    <>
      <div className="approve-rwa-banner">
        <strong>RWA excess on this break:</strong>{' '}
        <span className="money">{formatLimit(rwa)}</span>
      </div>
      <Field label="Approving Lead Controller" hint="Must differ from the person who worked the break (maker-checker).">
        <select value={form.reviewer || ''} onChange={e => setField('reviewer', e.target.value)}>
          <option value="">— choose Lead Controller —</option>
          {leads.map(u => {
            const isAssignee = u.display_name === brk.assignee;
            return (
              <option key={u.email} value={u.display_name} disabled={isAssignee}>
                {u.display_name} — Lead Controller{isAssignee ? ' (worked this break, blocked)' : ''}
              </option>
            );
          })}
        </select>
      </Field>

      <Field label="Approval rationale">
        <textarea rows={3} value={form.rationale || ''} onChange={e => setField('rationale', e.target.value)}
          placeholder="Why is the proposed fix correct? Reference policy / CRR article if applicable." />
      </Field>
    </>
  );
}

function RejectForm({ form, setField, brk, users = [] }) {
  return (
    <>
      <Field label="Lead Controller">
        <select value={form.reviewer || ''} onChange={e => setField('reviewer', e.target.value)}>
          <option value="">— choose Lead Controller —</option>
          {users.filter(u => u.role === 'lead').map(u => (
            <option key={u.email} value={u.display_name} disabled={u.display_name === brk.assignee}>
              {u.display_name} — Lead Controller
            </option>
          ))}
        </select>
      </Field>
      <Field label="Rejection reason">
        <textarea rows={4} value={form.rejection_reason || ''} onChange={e => setField('rejection_reason', e.target.value)}
          placeholder="What is missing or wrong in the proposal? Break returns to Investigating." />
      </Field>
    </>
  );
}

function ApplyForm({ form, setField }) {
  return (
    <Field label="External ticket reference" hint="JIRA / ServiceNow / CMS ticket where the correction was applied.">
      <input type="text" value={form.external_ticket_ref || ''} onChange={e => setField('external_ticket_ref', e.target.value)}
        placeholder="e.g. ES-48213" />
    </Field>
  );
}

function CloseForm({ form, setField, brk }) {
  return (
    <>
      <Field label="RWA released (£)" hint="Defaults to the original excess; edit if the next recon shows a different amount.">
        <input type="number" step="1000000"
          value={form.rwa_released_gbp ?? brk.rwa_excess ?? 0}
          onChange={e => setField('rwa_released_gbp', Number(e.target.value))} />
      </Field>
      <Field label="Closure note">
        <textarea rows={3} value={form.closure_note || ''} onChange={e => setField('closure_note', e.target.value)}
          placeholder="Final summary for audit trail." />
      </Field>
      <Field
        label="Lessons learned — feeds the AI for future breaks"
        hint="Free-text. What was the real root cause once you investigated? What detection signal would have caught this sooner? Anything tricky? This gets embedded into Vector Search so a similar break next month surfaces this exact note in the AI proposal."
      >
        <textarea
          rows={4}
          value={form.lessons_learned || ''}
          onChange={e => setField('lessons_learned', e.target.value)}
          placeholder="e.g. The collateral feed silently dropped this asset because the source LEI changed during a Q1 reorganisation. The fix worked, but we should add a daily 'feed-row-count delta > 1%' alert on the CMS source — that would have caught this 2 days earlier."
        />
      </Field>
    </>
  );
}

function ReasonForm({ field, form, setField, placeholder }) {
  return (
    <Field label="Reason">
      <textarea rows={4} value={form[field] || ''} onChange={e => setField(field, e.target.value)} placeholder={placeholder} />
    </Field>
  );
}

function ReassignForm({ form, setField, users = [] }) {
  return (
    <Field label="New assignee">
      <select value={form.assignee || ''} onChange={e => setField('assignee', e.target.value)}>
        <option value="">— choose —</option>
        {users.filter(u => u.role === 'analyst').map(u => (
          <option key={u.email} value={u.display_name}>{u.display_name} — {u.team || 'Analyst'}</option>
        ))}
      </select>
    </Field>
  );
}

function FalsePositiveForm({ form, setField, brk, users = [] }) {
  return (
    <>
      <Field label="Lead Controller" hint="Must differ from assignee.">
        <select value={form.reviewer || ''} onChange={e => setField('reviewer', e.target.value)}>
          <option value="">— choose Lead Controller —</option>
          {users.filter(u => u.role === 'lead').map(u => (
            <option key={u.email} value={u.display_name} disabled={u.display_name === brk.assignee}>
              {u.display_name} — Lead Controller
            </option>
          ))}
        </select>
      </Field>
      <Field label="Justification">
        <textarea rows={4} value={form.justification || ''} onChange={e => setField('justification', e.target.value)}
          placeholder="Why is this not a real break? (e.g. identified as a reconciliation timing issue, known permitted variance, etc.)" />
      </Field>
    </>
  );
}

function ReadOnlyForm({ text }) {
  return <p className="empty-note">{text}</p>;
}
