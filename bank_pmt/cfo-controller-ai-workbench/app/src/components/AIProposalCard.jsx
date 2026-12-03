import React, { useState, useEffect } from 'react';
import { aiPropose, listAIProposals, aiDecide } from '../data/api';
import { formatGBP } from '../data/mockData';

const ROOT_CAUSE_LABELS = {
  DATA_FEED_FAILURE:   'Data-feed failure',
  MASTER_DATA_STALE:   'Master data stale',
  CONFIG_DIVERGENCE:   'Config divergence',
  MANUAL_ERROR:        'Manual entry error',
  REGULATORY_CHANGE:   'Regulatory change',
  SYSTEM_MAPPING:      'System mapping / join key',
};

export default function AIProposalCard({ breakId, actor, onAccept }) {
  const [proposals, setProposals] = useState([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState(null);
  // Matched semantic examples are only included in the live POST response,
  // not persisted in the proposals table. Stash by proposal_id so we can
  // render them for the most-recent generation.
  const [matchesByProposal, setMatchesByProposal] = useState({});

  const reload = async () => {
    setLoading(true);
    try {
      const data = await listAIProposals(breakId);
      setProposals(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { reload(); setMatchesByProposal({}); }, [breakId]);

  const handleGenerate = async () => {
    setGenerating(true); setError(null);
    try {
      const result = await aiPropose(breakId, actor);
      if (result?.proposal_id && Array.isArray(result?.matched_examples)) {
        setMatchesByProposal(prev => ({
          ...prev,
          [result.proposal_id]: {
            matches: result.matched_examples, retrieval: result.retrieval,
            evidence_checked: result.evidence_checked,
            investigation_trail: result.investigation_trail,
          },
        }));
      }
      await reload();
    } catch (e) {
      setError(e.message);
    } finally {
      setGenerating(false);
    }
  };

  const handleDecide = async (proposalId, decision) => {
    try {
      const result = await aiDecide(breakId, proposalId, actor, decision);
      await reload();
      if (decision === 'accept' && onAccept) {
        // Surface the proposed action to the parent so it can pre-fill the human "propose" form
        onAccept({
          proposed_action: result.proposed_action,
          expected_rwa_change_gbp: result.expected_rwa_recovery_gbp,
          regulatory_reference: result.regulatory_reference,
          root_cause: result.suggested_root_cause || latest?.suggested_root_cause,
        });
      }
    } catch (e) {
      setError(e.message);
    }
  };

  const latest = proposals[0];

  return (
    <div className="ai-card">
      <div className="ai-card-header">
        <span className="ai-badge">AI</span>
        <h4 className="ai-card-title">AI Reconciliation Assistant</h4>
        <button className="btn btn-secondary btn-sm" onClick={handleGenerate} disabled={generating}>
          {generating ? 'Investigating…' : latest ? 'Re-generate' : 'Generate proposal'}
        </button>
      </div>

      {loading && <p className="muted">Loading proposals…</p>}
      {error && <p className="error-text">⚠ {error}</p>}

      {!loading && !latest && !generating && (
        <p className="muted">No AI proposal yet. Click "Generate proposal" — the AI agent will investigate the evidence (payments, counterparty, collateral, FX, GL) then draft an evidence-backed fix.</p>
      )}

      {latest && (
        <div className="ai-proposal">
          {/* Primary recommendation — one line, with the root cause as a chip */}
          <div className="ai-proposal-main">
            <p className="ai-action-text">{latest.proposed_action}</p>
            {latest.suggested_root_cause && (
              <span className="ai-rc-chip" title="Root cause the AI selected from the standard taxonomy">
                {ROOT_CAUSE_LABELS[latest.suggested_root_cause] || latest.suggested_root_cause}
              </span>
            )}
          </div>

          {/* Compact metric strip */}
          <div className="ai-metrics">
            <div className="ai-metric">
              <span className="ai-metric-label">RWA recovery</span>
              <span className="ai-metric-value mono">{formatGBP(latest.expected_rwa_recovery_gbp || 0)}</span>
            </div>
            <div className="ai-metric">
              <span className="ai-metric-label">Confidence</span>
              <span className="ai-metric-value">{latest.confidence != null ? Math.round(latest.confidence * 100) + '%' : '—'}</span>
            </div>
            <div className="ai-metric">
              <span className="ai-metric-label">Reg. reference</span>
              <span className="ai-metric-value mono">{latest.regulatory_reference || '—'}</span>
            </div>
          </div>

          {(() => {
            const live = matchesByProposal[latest.id];
            const evidence = (live && live.evidence_checked) || latest.evidence_checked
              || (latest.retrieval && latest.retrieval.evidence_checked) || [];
            if (!evidence.length) return null;
            return (
              <div className="ai-evidence">
                <span className="ai-label">Investigation — evidence checked</span>
                <ul className="ai-evidence-list">
                  {evidence.map((e, i) => <li key={i}><span className="ai-evidence-check">✓</span> {e}</li>)}
                </ul>
              </div>
            );
          })()}

          {/* Full investigation trace — which tools were called, with what, and
              what each returned. Collapsed so the card stays skimmable. */}
          {(() => {
            const live = matchesByProposal[latest.id];
            const trail = (live && live.investigation_trail) || latest.investigation_trail || [];
            if (!trail.length) return null;
            const TOOL_LABELS = {
              get_payment_history:   'Payment history',
              get_counterparty_status:'Counterparty & KYC status',
              get_gl_entries:        'GL journal entries',
              get_facility_terms:    'Facility agreement terms',
              get_collateral:        'Collateral register',
              get_golden_fx:         'Treasury golden FX rate',
            };
            return (
              <details className="ai-details ai-trace">
                <summary>
                  How this was investigated
                  <span className="ai-count-pill">{trail.length}</span>
                </summary>
                <ol className="ai-trace-list">
                  {trail.map((t, i) => (
                    <li key={i} className="ai-trace-step">
                      <div className="ai-trace-head">
                        <span className="ai-trace-tool">{TOOL_LABELS[t.tool] || t.tool}</span>
                        {t.args && Object.keys(t.args).length > 0 && (
                          <code className="ai-trace-args">
                            {Object.entries(t.args).map(([k, v]) => `${k}=${v}`).join(', ')}
                          </code>
                        )}
                      </div>
                      <p className="ai-trace-result">{t.summary}</p>
                    </li>
                  ))}
                </ol>
              </details>
            );
          })()}

          {latest.reasoning && <p className="ai-reasoning">{latest.reasoning}</p>}

          {latest.status === 'pending' && (
            <div className="ai-actions">
              <button className="btn btn-success" onClick={() => handleDecide(latest.id, 'accept')}>
                Accept & propose for approval
              </button>
              <button className="btn btn-secondary" onClick={() => handleDecide(latest.id, 'reject')}>
                Reject
              </button>
            </div>
          )}

          {/* Everything secondary is collapsed so the card stays skimmable */}
          {(() => {
            const live = matchesByProposal[latest.id];
            const retrieval = live?.retrieval || latest.retrieval;
            const matches   = live?.matches   || latest.matched_examples || [];
            const groundCount = (retrieval?.semantic_count ?? 0) + (retrieval?.lakebase_count ?? 0);
            if (!retrieval && matches.length === 0) return null;
            return (
              <details className="ai-details">
                <summary>
                  How this was grounded
                  {groundCount > 0 && <span className="ai-count-pill">{groundCount}</span>}
                </summary>
                {retrieval && (
                  <ul className="ai-grounding-list">
                    <li><strong>{retrieval.semantic_count ?? 0}</strong> semantically-matched past resolutions{retrieval.index_name && <> from <code>{retrieval.index_name.split('.').pop()}</code></>}</li>
                    <li><strong>{retrieval.lakebase_count ?? 0}</strong> live transition rows from <code>rwa_recon.break_transitions</code></li>
                  </ul>
                )}
                {matches.length > 0 && (
                  <div className="ai-match-list">
                    {matches.map((m, i) => (
                      <div className="ai-match" key={i}>
                        <div className="ai-match-head">
                          <span className={`ai-match-source src-${m.source || 'curated'}`}>{m.source === 'live_lakebase' ? 'Live history' : 'Curated playbook'}</span>
                          <span className="ai-match-type">{m.break_type}</span>
                          <span className="ai-match-meta">{m.asset_type} · {m.counterparty}</span>
                          {m.score != null && (
                            <span className="ai-match-score" title="Cosine similarity (1 = identical, 0 = unrelated)">score {Number(m.score).toFixed(3)}</span>
                          )}
                        </div>
                        <p className="ai-match-summary">{m.summary}</p>
                        <p className="ai-match-action"><strong>Action taken:</strong> {m.proposed_action}</p>
                        <div className="ai-match-foot">
                          {m.root_cause && <span>root cause: <code>{m.root_cause}</code></span>}
                          {m.rwa_recovered_gbp != null && <span>RWA recovered: <strong>{formatGBP(m.rwa_recovered_gbp)}</strong></span>}
                          {m.regulatory_reference && <span className="muted">· {m.regulatory_reference}</span>}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </details>
            );
          })()}

          <div className="ai-meta">
            <code>{latest.model}</code> · {latest.latency_ms}ms · {latest.status}
            {latest.decided_by && <> · by {latest.decided_by}</>}
          </div>
        </div>
      )}

      {proposals.length > 1 && (
        <details className="ai-history">
          <summary>Previous proposals ({proposals.length - 1})</summary>
          <ul>
            {proposals.slice(1).map(p => (
              <li key={p.id}>
                <span className="ai-meta">{new Date(p.created_at).toLocaleString()} · {p.status}</span> — {p.proposed_action}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
