import React, { useState, useEffect } from 'react';
import { aiAdvice } from '../data/api';

const REC_STYLES = {
  approve: { color: '#10b981', label: 'APPROVE', bg: '#d1fae5' },
  hold:    { color: '#f59e0b', label: 'HOLD',    bg: '#fef3c7' },
  reject:  { color: '#ef4444', label: 'REJECT',  bg: '#fee2e2' },
  'n/a':   { color: '#6b7280', label: 'N/A',     bg: '#f3f4f6' },
};

export default function ApprovalAssistant({ breakId }) {
  const [advice, setAdvice] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const data = await aiAdvice(breakId);
        if (alive) setAdvice(data);
      } catch (e) {
        if (alive) setError(e.message);
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => { alive = false; };
  }, [breakId]);

  if (loading) return <div className="ai-card ai-card-compact"><span className="ai-badge">AI</span><p className="muted">AI advisor investigating — checking payments, counterparty status, GL &amp; collateral evidence…</p></div>;
  if (error)   return <div className="ai-card ai-card-compact"><span className="ai-badge">AI</span><p className="error-text">AI advisor unavailable: {error}</p></div>;
  if (!advice || advice.recommendation === 'n/a') {
    return <div className="ai-card ai-card-compact"><span className="ai-badge">AI</span><p className="muted">No proposed action to review yet.</p></div>;
  }

  const style = REC_STYLES[advice.recommendation] || REC_STYLES['n/a'];
  return (
    <div className="ai-card ai-card-compact">
      <div className="ai-card-header">
        <span className="ai-badge">AI</span>
        <h4 className="ai-card-title">AI Approval Advisor</h4>
        <span className="ai-rec-pill" style={{ background: style.bg, color: style.color }}>
          {style.label} {advice.confidence != null && `· ${Math.round(advice.confidence * 100)}%`}
        </span>
      </div>
      {(advice.investigation_trail?.length > 0 || advice.evidence_checked?.length > 0) && (
        <div className="ai-evidence">
          <span className="ai-label">Investigation — evidence checked</span>
          <ul className="ai-evidence-list">
            {(advice.evidence_checked && advice.evidence_checked.length
              ? advice.evidence_checked
              : (advice.investigation_trail || []).map(t => `${t.tool}: ${t.summary}`)
            ).map((e, i) => (
              <li key={i}><span className="ai-evidence-check">✓</span> {e}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="ai-text"><strong>Reasoning:</strong> {advice.reasoning}</p>
      {advice.risks && <p className="ai-text"><strong>Risks:</strong> {advice.risks}</p>}
      <div className="ai-meta">
        Investigated {advice.tools_used ?? 0} evidence source{advice.tools_used === 1 ? '' : 's'} ·
        grounded on {advice.similar_resolved} similar resolved breaks · <code>{advice.model}</code> · {advice.latency_ms}ms
      </div>
      <p className="ai-disclaimer">AI provides a recommendation only — final approval is always the Lead Controller's decision.</p>
    </div>
  );
}
