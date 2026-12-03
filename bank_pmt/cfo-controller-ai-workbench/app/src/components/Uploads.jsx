import React, { useState, useEffect, useRef } from 'react';
import {
  uploadExcel, listUploads, commitUpload, detectBreaks, listDetectionRuns, fetchBreaks,
  fetchConfigTables,
} from '../data/api';

// Feed type (auto-detected from the file's columns) -> the golden config table it maintains.
const FEED_META = {
  fx_rates:            { label: 'FX Rates',            owner: 'Treasury / Market Data', fixes: 'FX Mismatch breaks' },
  counterparty_master: { label: 'Counterparty Master', owner: 'KYC / GLEIF',            fixes: 'LEI Mapping Gap breaks' },
  risk_weight_config:  { label: 'Risk-Weight Config',  owner: 'Reg Policy',             fixes: 'Misclassification breaks' },
  collateral_register: { label: 'Collateral Register', owner: 'Collateral Mgmt (CMS)',  fixes: 'Collateral Gap / CRM Ineligible breaks' },
  gl:                  { label: 'GL Positions',        owner: 'Finance',                fixes: 'position data' },
  risk:                { label: 'Risk Positions',      owner: 'Risk Engine',            fixes: 'position data' },
  unknown:             { label: 'Unrecognised file',   owner: '—',                      fixes: '—' },
};

export default function Uploads({ actor }) {
  const [uploads, setUploads] = useState([]);
  const [runs, setRuns] = useState([]);
  const [parsed, setParsed] = useState(null);
  const [configTables, setConfigTables] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [error, setError] = useState(null);
  const [info, setInfo] = useState(null);
  const inputRef = useRef(null);

  const reload = async () => {
    try {
      const [u, r, c] = await Promise.all([listUploads(), listDetectionRuns(), fetchConfigTables()]);
      setUploads(u);
      setRuns(r);
      setConfigTables(c);
    } catch (e) { setError(e.message); }
  };

  useEffect(() => { reload(); }, []);

  const handleFile = async (file) => {
    setError(null); setInfo(null); setParsed(null); setUploading(true);
    try {
      const result = await uploadExcel(file, actor);
      setParsed(result);
      await reload();
    } catch (e) { setError(e.message); }
    finally { setUploading(false); }
  };

  const handleDrop = (e) => {
    e.preventDefault(); e.stopPropagation();
    const f = e.dataTransfer?.files?.[0];
    if (f) handleFile(f);
  };

  // One-click: MERGE the parsed rows into the auto-detected config table AND re-run
  // reconciliation, so any resolved break drops out immediately.
  const handleApply = async () => {
    if (!parsed) return;
    setCommitting(true); setError(null);
    try {
      // target_table omitted -> backend maps it from the auto-detected feed_type.
      const r = await commitUpload(parsed.batch_id, actor, undefined, [], true);
      let msg = `Applied ${r.rows_merged} rows to ${prettyTable(r.target_table)}.`;
      if (r.detection) {
        msg += ` Reconciliation re-run: ${r.detection.breaks_detected} breaks now open`;
        if (r.detection.breaks_resolved > 0) msg += `, ${r.detection.breaks_resolved} resolved by this update`;
        msg += ` (£${(r.detection.total_rwa_excess_gbp/1e6).toFixed(0)}m inflated RWA).`;
      }
      setInfo(msg);
      setParsed({ ...parsed, status: 'committed' });
      await reload();
    } catch (e) { setError(e.message); }
    finally { setCommitting(false); }
  };

  const handleDetect = async () => {
    setError(null);
    try {
      const r = await detectBreaks('manual');
      setInfo(`Reconciliation run ${r.run_id}: ${r.breaks_detected} breaks open, ${r.breaks_resolved} resolved (£${(r.total_rwa_excess_gbp/1e6).toFixed(0)}m inflated RWA).`);
      await reload();
    } catch (e) { setError(e.message); }
  };

  const feed = parsed ? (FEED_META[parsed.feed_type] || FEED_META.unknown) : null;
  const hasErrors = (parsed?.issues || []).some(i => i.severity === 'error');
  const unrecognised = parsed?.feed_type === 'unknown';

  const prettyTable = (t) => {
    const name = (t || '').split('.').pop();
    return FEED_META[name]?.label || name;
  };

  return (
    <div className="uploads-section">
      <header className="section-header">
        <div>
          <h2>Update reference data via Excel</h2>
          <p className="muted">
            The config tables are the <strong>golden source</strong> reconciliation checks positions against.
            When a rate, mapping, rule or collateral record is corrected, the owning team sends an Excel file.
            Drop it below: the file is recognised automatically, applied to the right table, and reconciliation
            re-runs so any resolved break disappears.
          </p>
        </div>
      </header>

      {/* Config tables overview — what you can update and what each one fixes */}
      {configTables.length > 0 && (
        <div className="config-grid">
          {configTables.map(ct => (
            <div key={ct.table} className="config-card">
              <div className="config-card-head">
                <strong>{ct.label}</strong>
                <span className="config-count">{ct.row_count} rows</span>
              </div>
              <div className="config-fixes">resolves <span>{ct.fixes}</span></div>
            </div>
          ))}
        </div>
      )}

      {/* Upload dropzone */}
      <div
        className={"upload-zone " + (uploading ? "uploading" : "")}
        onDragOver={(e) => { e.preventDefault(); e.stopPropagation(); }}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".xlsx,.xls"
          style={{ display: 'none' }}
          onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
        />
        {uploading ? <p>Reading file…</p> : <p>📥 Drop a reference-data .xlsx here, or click to browse</p>}
      </div>

      {error && <div className="error-banner"><strong>Error:</strong> {error}</div>}
      {info && !error && <div className="info-banner">{info}</div>}

      {/* Parsed preview + single apply action */}
      {parsed && (
        <div className="parsed-preview">
          <div className="preview-header">
            <h3>{parsed.file_name}</h3>
            <span className={`feed-badge feed-${parsed.feed_type}`}>{feed.label}</span>
          </div>

          {/* Auto-detection summary — the "what am I uploading" answer, no manual picker */}
          <div className="upload-detected">
            {unrecognised ? (
              <p className="error-text">
                This file's columns don't match any known reference table. Check it against a sample file below.
              </p>
            ) : (
              <p>
                Recognised as <strong>{feed.label}</strong> ({feed.owner}). Applying it updates that golden table
                and resolves <strong>{feed.fixes}</strong> where the corrected value clears the divergence.
                <br />
                <span className="muted">{parsed.row_count.toLocaleString()} rows · {parsed.column_count} columns · sheet "{parsed.sheet_name}"</span>
              </p>
            )}
          </div>

          {parsed.issues?.length > 0 && (
            <ul className="issues">
              {parsed.issues.map((i, idx) => (
                <li key={idx} className={`issue-${i.severity}`}>
                  {i.severity === 'error' ? '❌' : '⚠️'} {i.message}
                </li>
              ))}
            </ul>
          )}

          <div className="preview-table-wrap">
            <table className="preview-table">
              <thead>
                <tr>{parsed.columns.slice(0, 12).map(c => <th key={c}>{c}</th>)}</tr>
              </thead>
              <tbody>
                {(parsed.sample_rows || []).slice(0, 8).map((r, i) => (
                  <tr key={i}>
                    {parsed.columns.slice(0, 12).map(c => <td key={c}>{r[c] != null ? String(r[c]).slice(0, 40) : ''}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="upload-actions">
            <button
              className="btn btn-success"
              onClick={handleApply}
              disabled={committing || hasErrors || unrecognised || parsed.status === 'committed'}
              title="Update the golden table and re-run reconciliation in one step"
            >
              {parsed.status === 'committed' ? '✓ Applied' : committing ? 'Applying…' : 'Apply & re-run reconciliation'}
            </button>
            {hasErrors && <span className="error-text">Resolve errors before applying.</span>}
          </div>
        </div>
      )}

      {/* Manual reconciliation trigger (kept, secondary) */}
      <div className="detect-banner" style={{ marginTop: '1.5rem' }}>
        <div>
          <strong>Reconciliation job</strong>
          <p className="muted">
            Compares GL and Risk positions against the golden config tables and refreshes the break list.
            Runs automatically after every upload; you can also trigger it on its own.
          </p>
          {runs[0] && (
            <p className="muted">
              Last run <code>{runs[0].run_id}</code> · {runs[0].breaks_detected} breaks open · triggered by {runs[0].triggered_by}
            </p>
          )}
        </div>
        <button className="btn btn-secondary" onClick={handleDetect}>Run reconciliation now</button>
      </div>

      <h3 style={{ marginTop: '2rem' }}>Recent uploads</h3>
      <div className="upload-history">
        <table className="preview-table">
          <thead>
            <tr><th>File</th><th>Recognised as</th><th>Rows</th><th>Status</th><th>By</th><th>When</th></tr>
          </thead>
          <tbody>
            {uploads.map(u => (
              <tr key={u.batch_id}>
                <td>{u.file_name}</td>
                <td><span className={`feed-badge feed-${u.feed_type}`}>{(FEED_META[u.feed_type] || FEED_META.unknown).label}</span></td>
                <td className="mono">{u.row_count.toLocaleString()}</td>
                <td><span className={`status-badge status-${u.status}`}>{u.status}</span></td>
                <td>{u.uploaded_by}</td>
                <td>{new Date(u.uploaded_at).toLocaleString()}</td>
              </tr>
            ))}
            {uploads.length === 0 && <tr><td colSpan="6" className="muted">No uploads yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
