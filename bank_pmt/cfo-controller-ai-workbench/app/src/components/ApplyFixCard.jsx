import React, { useState, useEffect } from 'react';
import { fixPreview, applyFix } from '../data/api';

// Render a scalar value for the before/after diff.
function val(v) {
  if (v === null || v === undefined || v === '') return <span className="muted">∅ empty</span>;
  if (typeof v === 'number') return <span className="mono">{v.toLocaleString()}</span>;
  return <span className="mono">{String(v)}</span>;
}

/**
 * "Fix at source" — the close-the-loop card. Shows the concrete before/after
 * patch the AI proposal implies (derived from the authoritative GL row), lets a
 * human confirm, then MERGEs the correction into risk_positions and re-runs the
 * detection job so the break auto-resolves for good. Surfaces the job run that
 * did it.
 */
export default function ApplyFixCard({ breakId, actor, canApply = false, state, onResolved }) {
  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [applying, setApplying] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let alive = true;
    setLoading(true); setError(null); setResult(null); setConfirmOpen(false);
    fixPreview(breakId)
      .then(p => { if (alive) setPreview(p); })
      .catch(e => { if (alive) setError(e.message); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [breakId]);

  const handleApply = async () => {
    setApplying(true); setError(null);
    try {
      const r = await applyFix(breakId, actor);
      setResult(r);
      setConfirmOpen(false);
      if (r.auto_resolved && onResolved) onResolved(r);
    } catch (e) {
      setError(e.message);
    } finally {
      setApplying(false);
    }
  };

  const changed = (preview?.diff || []).filter(d => d.changed);

  return (
    <div className="fix-card">
      <div className="fix-card-header">
        <span className="fix-badge">FIX AT SOURCE</span>
        <h4 className="fix-card-title">Correct the data &amp; auto-resolve</h4>
      </div>

      {loading && <p className="muted">Computing the corrective patch…</p>}
      {error && <p className="error-text">⚠ {error}</p>}

      {!loading && preview && !preview.fixable && (
        <p className="muted">{preview.reason}</p>
      )}

      {!loading && preview?.fixable && !result && (
        <>
          <p className="muted">
            {canApply
              ? 'Applying the approved fix writes the correction to the canonical '
              : 'When approved, applying the fix will write the correction to the canonical '}
            <code>risk_positions</code> row (aligning it to the authoritative <code>gl_positions</code>{' '}
            record), then re-run the detection job. Once the GL↔Risk discrepancy is gone the break is
            auto-resolved and won&rsquo;t reappear on the next run.
          </p>

          <table className="fix-diff-table">
            <thead>
              <tr><th>Field</th><th>Risk (current)</th><th></th><th>Corrected to (GL)</th></tr>
            </thead>
            <tbody>
              {(preview.diff || []).map(d => (
                <tr key={d.field} className={d.changed ? 'row-changed' : 'row-same'}>
                  <td className="mono">{d.field}</td>
                  <td className="diff-before">{val(d.current_risk)}</td>
                  <td className="diff-arrow">{d.changed ? '→' : '='}</td>
                  <td className="diff-after">{val(d.corrected_to)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          {changed.length === 0 ? (
            <p className="muted">No field differences remain — the data may already be corrected. Re-run detection from the Uploads tab.</p>
          ) : !canApply ? (
            <div className="fix-gate">
              <span className="fix-gate-lock">🔒</span>
              <span>
                Preview only. The source-data correction can be executed once this break is
                <strong> Approved</strong> — route it through <strong>triage → propose → approve</strong> first.
                {state && <> Current state: <strong>{state}</strong>.</>}
              </span>
            </div>
          ) : !confirmOpen ? (
            <div className="fix-actions">
              <button className="btn btn-primary" onClick={() => setConfirmOpen(true)}>
                Apply approved fix to source
              </button>
              <span className="muted">{changed.length} field{changed.length > 1 ? 's' : ''} will be updated in <code>risk_positions</code></span>
            </div>
          ) : (
            <div className="fix-confirm">
              <p className="fix-confirm-text">
                <strong>Confirm:</strong> update {changed.length} field{changed.length > 1 ? 's' : ''} on
                asset <code>{preview.asset_id}</code> in <code>risk_positions</code>, then re-run reconciliation?
                This writes to Unity Catalog.
              </p>
              <div className="fix-actions">
                <button className="btn btn-success" onClick={handleApply} disabled={applying}>
                  {applying ? 'Applying + re-running detection…' : 'Yes, apply & re-run'}
                </button>
                <button className="btn btn-secondary" onClick={() => setConfirmOpen(false)} disabled={applying}>
                  Cancel
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {result && (
        <div className={`fix-result ${result.auto_resolved ? 'ok' : 'warn'}`}>
          <p className="fix-result-head">
            {result.auto_resolved
              ? `✓ Data corrected and break auto-resolved — final state: ${result.final_state}`
              : `Data corrected, but break is still in state "${result.final_state}". Detection may still be catching a residual discrepancy.`}
          </p>
          {result.detection_run && (
            <div className="fix-run">
              <span className="fix-run-title">Resolved by detection run</span>
              <table className="fix-run-table">
                <tbody>
                  <tr><td>Run ID</td><td className="mono">{result.detection_run.run_id}</td></tr>
                  <tr><td>Triggered by</td><td className="mono">{result.detection_run.triggered_by}</td></tr>
                  <tr><td>Status</td><td>{result.detection_run.status}</td></tr>
                  <tr><td>Started</td><td>{result.detection_run.started_at ? new Date(result.detection_run.started_at).toLocaleString() : '—'}</td></tr>
                  <tr><td>Finished</td><td>{result.detection_run.finished_at ? new Date(result.detection_run.finished_at).toLocaleString() : '—'}</td></tr>
                  <tr><td>Breaks detected</td><td className="mono">{result.detection_run.breaks_detected}</td></tr>
                  <tr><td>Breaks resolved this run</td><td className="mono">{result.detection_run.breaks_resolved}</td></tr>
                  <tr><td>Total open excess after run</td><td className="mono">£{((result.detection_run.total_rwa_excess_gbp || 0) / 1e6).toFixed(1)}m</td></tr>
                  <tr><td>Latency</td><td className="mono">{result.detection_run.latency_ms}ms</td></tr>
                </tbody>
              </table>
              <p className="muted fix-run-foot">
                Full history in <strong>Uploads → Recent detection runs</strong>.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
