const API = '/api';

async function fetchJSON(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) {
    const text = await r.text().catch(() => '');
    let detail = text;
    try { detail = JSON.parse(text).detail || text; } catch {}
    throw new Error(`${r.status} ${detail}`.slice(0, 300));
  }
  return r.json();
}

export const fetchBreaks    = () => fetchJSON(`${API}/breaks`);
export const fetchTrend     = () => fetchJSON(`${API}/trend`);
export const fetchCapital   = () => fetchJSON(`${API}/capital`);
export const fetchPositions = () => fetchJSON(`${API}/positions`);
export const fetchFsm       = () => fetchJSON(`${API}/fsm`);

export const transitionBreak = (breakId, payload) =>
  fetchJSON(`${API}/breaks/${breakId}/transition`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

export const listTransitions = (breakId) =>
  fetchJSON(`${API}/breaks/${breakId}/transitions`);

export const addComment = (breakId, author, body) =>
  fetchJSON(`${API}/breaks/${breakId}/comments`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ author, body }),
  });

export const listComments = (breakId) => fetchJSON(`${API}/breaks/${breakId}/comments`);

// AI assistance
export const aiPropose = (breakId, actor) =>
  fetchJSON(`${API}/breaks/${breakId}/ai-propose`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ actor }),
  });

export const listAIProposals = (breakId) => fetchJSON(`${API}/breaks/${breakId}/ai-proposals`);

export const aiDecide = (breakId, proposalId, actor, decision) =>
  fetchJSON(`${API}/breaks/${breakId}/ai-decide`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ proposal_id: proposalId, actor, decision }),
  });

export const aiAdvice = (breakId) => fetchJSON(`${API}/breaks/${breakId}/ai-advice`);

// Apply-fix-to-source: preview the concrete data patch, then apply it + re-run detection
export const fixPreview = (breakId) => fetchJSON(`${API}/breaks/${breakId}/fix-preview`);

export const applyFix = (breakId, actor) =>
  fetchJSON(`${API}/breaks/${breakId}/apply-fix`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ actor, confirm: true }),
  });

// Excel uploads
export const uploadExcel = async (file, actor) => {
  const fd = new FormData();
  fd.append('file', file);
  fd.append('actor', actor || 'anonymous');
  const r = await fetch(`${API}/uploads/excel`, { method: 'POST', body: fd });
  if (!r.ok) throw new Error(`${r.status} ${(await r.text()).slice(0, 200)}`);
  return r.json();
};

export const listUploads = () => fetchJSON(`${API}/uploads`);

export const commitUpload = (batchId, actor, targetTable, relatedBreakIds = [], runDetection = false) =>
  fetchJSON(`${API}/uploads/${batchId}/commit`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      actor,
      target_table: targetTable || null,
      related_break_ids: relatedBreakIds,
      run_detection: runDetection,
    }),
  });

export const detectBreaks = (triggeredBy) =>
  fetchJSON(`${API}/detect-breaks`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ triggered_by: triggeredBy || 'manual' }),
  });

export const listDetectionRuns = () => fetchJSON(`${API}/detection-runs`);

// Reset the whole demo to its pristine first-fire-up state (reverses all fixes,
// clears workflow state, re-runs detection so every break returns as Open).
export const resetDemo = (actor) =>
  fetchJSON(`${API}/reset-demo`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ actor: actor || 'system', confirm: true }),
  });

export const fetchConfigTables = () => fetchJSON(`${API}/config-tables`);

export const fetchUsers       = () => fetchJSON(`${API}/users`);
export const fetchPermissions = () => fetchJSON(`${API}/permissions`);
