/* Operator Console front end.
 *
 * Replays a pre-enriched call at wall-clock speed and reveals the transcript,
 * NBA cards, sentiment and flags as the "call" progresses. The pipeline has
 * already written the enrichment to Unity Catalog, so what the console shows is
 * exactly what the agents produced -- we control only the reveal clock. */

const state = {
  calls: [],
  call: null,
  seq: 0,
  maxSeq: 0,
  playing: false,
  timer: null,
  startedAt: null,
  shownCards: new Set(),
  transcriptRows: [],
  askHistory: [],
  profile: null,
  revealSeq: 0,
  revealed: false,
  tourIdx: 0,
  coachSeen: new Set(),
  sentimentSeries: [],
  warnedSeen: false,
  actionedCards: {},
};

// Cards visible in the panel at once. Older actioned cards remain in the audit
// trail and supervisor view; this only limits what competes for attention.
const VISIBLE_CARDS = 4;

// The specialist agents, shown as a live activity strip so the audience sees the
// system working per turn rather than a card appearing from nowhere.
const AGENTS = [
  { key: 'intent', label: 'Intent' },
  { key: 'sentiment', label: 'Sentiment' },
  { key: 'risk', label: 'Risk' },
  { key: 'coverage', label: 'Coverage' },
  { key: 'nba', label: 'NBA' },
];

// Persona Lens (Phase C). "View as" a stakeholder: the console dims except the
// panels that serve them, and a banner states their challenge, the KPIs they
// care about, and how this solution answers it. Each `points` entry names a
// panel id to spotlight and the one-line reason.
const PERSONAS = [
  {
    key: 'lily', name: 'Lily', role: 'Call Handler',
    question: '“I’m overwhelmed and need better tools.”',
    kpis: ['After-call work', 'First-contact resolution', 'CSAT'],
    points: [
      ['panel-nba', 'Live next-best-action + auto-drafted wrap cut after-call work'],
      ['panel-c360', 'Full context on arrival — she never asks the customer to repeat'],
      ['panel-ask', 'Ask-the-assistant answers coverage questions instantly, cited'],
    ],
  },
  {
    key: 'michael', name: 'Michael', role: 'Call Centre Manager',
    question: '“How do I coach and scale my team?”',
    kpis: ['First-contact resolution', 'Average handle time', 'Agent retention'],
    points: [],
    action: 'management',
    note: 'Opening the Management view — Overview, Compliance and Manager tabs.',
  },
  {
    key: 'priya', name: 'Priya', role: 'Customer Insights & CX',
    question: '“Connect sentiment, product issues and outcomes — fast.”',
    kpis: ['Cross-sell / upsell', 'Retention / churn', 'Sentiment'],
    points: [
      ['panel-transcript', 'Live sentiment trend across the call'],
      ['panel-nba', 'Eligibility-ranked product recommendations, grounded in C360'],
    ],
  },
  {
    key: 'james', name: 'James', role: 'Chief Data Officer',
    question: '“How do I manage AI at scale, securely?”',
    kpis: ['Time-to-insight', 'Data quality', 'Governance'],
    points: [
      ['panel-c360', 'One governed platform: Lakehouse → Lakebase serving, Unity Catalog lineage'],
    ],
    action: 'architecture',
    note: 'The whole solution on one governed foundation — opening the architecture view; click any component to open it in the workspace.',
  },
  {
    key: 'liam', name: 'Liam', role: 'Data / ML Engineer',
    question: '“How do I build faster without reinventing everything?”',
    kpis: ['Deploy velocity', 'Pipeline reliability', 'Platform efficiency'],
    points: [
      ['panel-nba', 'Prebuilt AI agents, provisionless inference — the trace shows the pipeline'],
      ['panel-transcript', 'ai_transcribe turns the call audio into this timestamped transcript — in SQL'],
    ],
    action: 'aifns',
    note: 'From audio to insight in plain SQL: ai_transcribe → ai_classify → ai_analyze_sentiment → ai_mask. Opening the showcase.',
  },
];

const $ = (id) => document.getElementById(id);
const api = async (path, opts) => {
  const res = await fetch(path, opts);
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json();
};

const CHANNEL_ICON = {
  call: '☎', chat: '\u{1F4AC}', email: '✉',
  portal: '\u{1F5A5}', claim_event: '\u{1F4CB}',
};

// ---------------------------------------------------------------- bootstrap

async function init() {
  try {
    state.calls = await api('/api/calls');
  } catch (e) {
    $('transcript').innerHTML = `<div class="empty">Could not load calls: ${e.message}</div>`;
    return;
  }

  const sel = $('callSelect');
  sel.innerHTML = state.calls
    .map((c) => `<option value="${c.call_id}">Scenario ${c.scenario} — ${c.title}</option>`)
    .join('');
  sel.addEventListener('change', () => selectCall(sel.value));

  $('playBtn').addEventListener('click', play);
  $('pauseBtn').addEventListener('click', pause);
  $('resetBtn').addEventListener('click', () => selectCall(state.call.call_id));
  $('analyticsBtn').addEventListener('click', showManagement);
  $('archBtn').addEventListener('click', showArchitecture);
  $('askBtn').addEventListener('click', doAsk);
  $('askInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) doAsk();
  });
  $('timelineSearch').addEventListener('input', debounce(loadTimeline, 280));
  $('timelineChannel').addEventListener('change', loadTimeline);
  $('tourBtn').addEventListener('click', startTour);
  $('tourNext').addEventListener('click', tourNext);
  $('tourBack').addEventListener('click', tourBack);
  $('tourSkip').addEventListener('click', endTour);
  $('coachResume').addEventListener('click', resumeFromCoach);

  // Persona Lens dropdown.
  const ps = $('personaSelect');
  ps.innerHTML = '<option value="">Live console</option>' +
    PERSONAS.map((p) => `<option value="${p.key}">${p.name} — ${p.role}</option>`).join('');
  ps.addEventListener('change', (e) => applyPersona(e.target.value));
  document.querySelectorAll('[data-close]').forEach((b) =>
    b.addEventListener('click', () => $(b.dataset.close).classList.add('hidden')));

  if (state.calls.length) selectCall(state.calls[0].call_id);
}

function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

// ---------------------------------------------------------------- call setup

async function selectCall(callId) {
  pause();
  state.call = state.calls.find((c) => c.call_id === callId);
  state.seq = 0;
  state.shownCards.clear();
  state.askHistory = [];
  $('askResults').innerHTML = '';
  $('transcript').innerHTML =
    '<div class="empty">Press <strong>Start call</strong> to begin the replay.</div>';
  $('cards').innerHTML =
    '<div class="empty">Suggestions appear here as the customer speaks.</div>';
  $('flags').innerHTML = '';
  $('clock').textContent = '00:00';
  setSentiment(0);
  $('cardCount').textContent = '';

  state.revealSeq = state.call.reveal_seq || 0;
  state.revealed = false;
  state.profile = null;
  state.coachSeen.clear();
  state.sentimentSeries = [];
  state.warnedSeen = false;
  state.summaryOpen = false;
  state.actionedCards = {};
  $('coach').classList.add('hidden');
  $('coachResume').textContent = 'Resume ▸';
  renderAgentStrip();
  $('reasonBanner').classList.add('hidden');
  if ($('sparkLine')) $('sparkLine').setAttribute('points', '');
  setSentiment(0);

  state.transcriptRows = await api(`/api/transcript/${callId}`);
  state.maxSeq = state.transcriptRows.length;

  // Start unverified. The C360 populates only once the handler has confirmed
  // name, postcode and address -- that reveal is the demo moment.
  if (state.revealSeq > 0) {
    renderUnverified();
  } else {
    await Promise.all([loadC360(), loadTimeline()]);
    state.revealed = true;
  }
}

function renderAgentStrip() {
  $('agentStrip').innerHTML = AGENTS.map((a) =>
    `<span class="agent-chip" data-agent="${a.key}">${a.label}</span>`).join('');
}

// Pulse a single agent chip once -- used sparingly, only when that agent does
// something material (Risk flags a signal, or Coverage/NBA produces a card).
// The strip is otherwise static: constant flashing on every turn was noise.
function pulseAgent(key, isFlag) {
  const chip = document.querySelector(`.agent-chip[data-agent="${key}"]`);
  if (!chip) return;
  chip.classList.remove('flash', 'flag');
  void chip.offsetWidth;                 // restart the animation
  chip.classList.add(isFlag ? 'flag' : 'flash');
  setTimeout(() => chip.classList.remove('flash', 'flag'), 1200);
}

function renderUnverified() {
  // Before ID checks pass, the handler knows only what the inbound call carries.
  // Instead of a static wait, we render an identity-capture form whose fields
  // fill as the customer speaks each detail (driven by updateCapture()).
  $('c360Source').textContent = 'verifying';
  const fields = (state.call.capture || []).map((c) => `
    <div class="cap-field" data-field="${c.field}">
      <div class="cap-label">${c.field}</div>
      <div class="cap-input">
        <span class="cap-value"></span>
        <span class="cap-status cap-waiting">awaiting</span>
      </div>
    </div>`).join('');

  $('c360').innerHTML = `
    <div class="verifying">
      <div class="verifying-head">
        <span class="pulse-dot"></span>
        <span>Verifying caller</span>
      </div>
      <div class="verifying-sub">Capturing identity from the call…</div>
      <div class="cap-form">${fields}</div>
      <div class="cap-progress"><div id="capBar" class="cap-bar"></div></div>
      <div class="c360-section" style="margin-top:14px">
        <h3>Known from the call</h3>
        <div class="kv"><span>Channel</span><span>Inbound voice</span></div>
        <div class="kv"><span>Line</span><span>Claims — home</span></div>
      </div>
    </div>`;
  $('timeline').innerHTML =
    '<div class="empty">History unavailable until the caller is verified.</div>';
  $('timelineCount').textContent = '';
}

// Reveal captured fields as playback passes each field's turn. Each field flips
// to a brief "searching" flourish, then snaps to the captured value.
function updateCapture() {
  const cap = state.call.capture || [];
  const total = cap.length || 1;
  let filled = 0;

  cap.forEach((c) => {
    const el = document.querySelector(`.cap-field[data-field="${c.field}"]`);
    if (!el) return;
    const done = el.dataset.done === '1';

    if (state.seq >= c.seq) {
      filled += 1;
      if (!done) {
        el.dataset.done = '1';
        const status = el.querySelector('.cap-status');
        const value = el.querySelector('.cap-value');
        // brief "searching" state, then the captured value
        status.textContent = 'searching…';
        status.className = 'cap-status cap-searching';
        setTimeout(() => {
          value.textContent = c.value;
          status.textContent = '✓';
          status.className = 'cap-status cap-ok';
          el.classList.add('cap-filled');
        }, 550);
      }
    }
  });

  const bar = $('capBar');
  if (bar) bar.style.width = `${(filled / total) * 100}%`;
}

async function loadC360() {
  const p = await api(`/api/c360/${state.call.customer_id}`);
  $('c360Source').textContent = p.profile_source || '';
  state.profile = p;

  const chips = [];
  if (p.vulnerability_flag) chips.push('<span class="chip chip-warn">vulnerability flagged</span>');
  if (p.multi_policy) chips.push('<span class="chip chip-good">multi-policy</span>');
  if (p.arrears) chips.push('<span class="chip chip-warn">arrears</span>');
  chips.push(`<span class="chip">${(p.segment || '').replace(/_/g, ' ')}</span>`);

  const policies = (p.policies || []).map((pol) => `
    <div class="kv"><span>${pol.policy_type} · ${pol.cover_level}</span>
    <span class="num">${pol.policy_number}</span></div>`).join('');

  const claims = (p.claims || []).map((c) => `
    <div class="claim-card ${String(c.sla_breach).toLowerCase() === 'true' ? 'breach' : ''}">
      <div class="claim-ref">${c.claim_reference}</div>
      <div class="claim-desc">${c.description || c.claim_type}</div>
      <div class="claim-status">${(c.status || '').replace(/_/g, ' ')}${
        String(c.sla_breach).toLowerCase() === 'true'
          ? ` · SLA breach ${c.sla_breach_days}d` : ''}</div>
    </div>`).join('');

  $('c360').innerHTML = `
    <div class="c360-name">${p.name}</div>
    <div class="c360-meta">${p.address_line1}, ${p.city} ${p.postcode}</div>
    <div class="c360-chips">${chips.join('')}</div>
    <div class="c360-section">
      <h3>Cover</h3>${policies}
      <div class="kv"><span>Tenure</span><span class="num">${p.tenure_years} yrs</span></div>
      <div class="kv"><span>Sentiment trend</span><span>${p.sentiment_trend}</span></div>
    </div>
    <div class="c360-section">
      <h3>Claims (${(p.claims || []).length})</h3>${claims || '<div class="kv"><span>none</span><span></span></div>'}
    </div>`;
}

async function revealC360() {
  // A short "matching records" beat between the last captured field and the
  // profile appearing -- makes the lookup feel like a lookup.
  const form = document.querySelector('.verifying');
  if (form) {
    const sub = form.querySelector('.verifying-sub');
    if (sub) sub.textContent = 'Identity confirmed — matching records…';
    form.classList.add('matching');
    await new Promise((r) => setTimeout(r, 900));
  }

  await Promise.all([loadC360(), loadTimeline()]);
  const panel = $('c360').closest('.panel');
  if (panel) {
    panel.classList.add('flash');
    setTimeout(() => panel.classList.remove('flash'), 1600);
  }
  const p = state.profile || {};
  toastPlain('Caller verified',
    `${p.name || 'Customer'} — ${p.policy_count || 0} polic${
      (p.policy_count === 1) ? 'y' : 'ies'}, ${
      (p.claims || []).length} claim(s), full history loaded.`);
}

async function loadTimeline() {
  if (!state.call) return;
  // Nothing to search until the caller is verified.
  if (state.revealSeq > 0 && !state.revealed) return;
  const q = encodeURIComponent($('timelineSearch').value || '');
  const ch = encodeURIComponent($('timelineChannel').value || '');
  const rows = await api(
    `/api/timeline/${state.call.customer_id}?q=${q}&channel=${ch}`);
  $('timelineCount').textContent = `${rows.length} entries`;

  // C1 — journey stitching. Touchpoints sharing the current claim's journey_id
  // are one linked journey; show a banner and tag them so the audience sees the
  // call is a continuation, not an isolated contact.
  const claimRef = state.call.claim_reference;
  const linked = rows.filter((r) => r.journey_id === claimRef);
  const banner = (claimRef && linked.length > 1) ? `
    <div class="journey-banner">
      <span class="journey-icon">⛓</span>
      This call continues one journey — <strong>${claimRef}</strong>:
      ${linked.length} linked touchpoints across
      ${[...new Set(linked.map((r) => r.channel))].length} channels.
    </div>` : '';

  const items = rows.map((r) => {
    const cls = r.sentiment === 'negative' ? 'tl-neg'
      : r.sentiment === 'positive' ? 'tl-pos' : '';
    const isLinked = r.journey_id === claimRef && linked.length > 1;
    const d = new Date(r.ts);
    return `
      <div class="tl-item ${isLinked ? 'tl-linked' : ''}">
        <div class="tl-icon">${CHANNEL_ICON[r.channel] || '•'}</div>
        <div class="tl-body">
          <div class="tl-top">
            <span class="tl-channel ${cls}">${r.channel.replace(/_/g, ' ')}</span>
            <span class="tl-date">${d.toLocaleDateString('en-GB',
              { day: '2-digit', month: 'short', year: '2-digit' })}</span>
          </div>
          <div class="tl-summary">${r.summary}</div>
          ${isLinked ? '<span class="tl-journey-tag">↳ same journey</span>' : ''}
        </div>
      </div>`;
  }).join('');

  $('timeline').innerHTML = rows.length ? banner + items
    : '<div class="empty">No matching interactions.</div>';
}

// ---------------------------------------------------------------- playback

function play() {
  if (state.playing || !state.call) return;
  state.playing = true;
  state.startedAt = state.startedAt || Date.now();
  $('playBtn').disabled = true;
  $('pauseBtn').disabled = false;
  $('liveBadge').textContent = 'live';
  $('liveBadge').className = 'badge badge-live on';
  if ($('transcript').querySelector('.empty')) $('transcript').innerHTML = '';
  tick();
}

function pause() {
  state.playing = false;
  clearTimeout(state.timer);
  $('playBtn').disabled = false;
  $('pauseBtn').disabled = true;
  $('liveBadge').textContent = state.seq ? 'paused' : 'idle';
  $('liveBadge').className = `badge badge-live${state.seq ? ' paused' : ''}`;
}

async function tick() {
  if (!state.playing) return;
  if (state.seq >= state.maxSeq) {
    pause();
    $('liveBadge').textContent = 'ended';
    showSummary();
    return;
  }

  const row = state.transcriptRows[state.seq];
  state.seq += 1;
  renderTurn(row);
  updateClock();

  // Fill the identity-capture fields as each detail is spoken.
  if (!state.revealed && state.revealSeq > 0) {
    updateCapture();
    if (state.seq >= state.revealSeq) {
      state.revealed = true;
      revealC360();
    }
  }

  // Refresh cards/state after each customer turn -- that's when the NBA fires.
  if (row.speaker === 'customer') {
    refreshReason();
    const hadCardBefore = state.shownCards.size;
    // Flash Risk only when this turn actually carries a signal -- not every turn.
    const flagged = String(row.vulnerability_signal).toLowerCase() === 'true'
      || String(row.fraud_signal).toLowerCase() === 'true';
    if (flagged) pulseAgent('risk', true);
    // Coverage/NBA flash only if a genuinely new card was produced this turn.
    refreshCards().then(() => {
      if (state.shownCards.size > hadCardBefore) {
        pulseAgent('coverage', false);
        pulseAgent('nba', false);
      }
    });
    refreshState();
  }

  // Replay at a compressed but plausible pace.
  const delay = Math.min(Math.max((row.duration_seconds || 3) * 380, 700), 2600);
  state.timer = setTimeout(tick, delay);
}

function updateClock() {
  const row = state.transcriptRows[Math.max(state.seq - 1, 0)];
  let secs = 0;
  for (let i = 0; i < state.seq; i++) {
    secs += state.transcriptRows[i].duration_seconds || 0;
  }
  const m = String(Math.floor(secs / 60)).padStart(2, '0');
  const s = String(Math.floor(secs % 60)).padStart(2, '0');
  $('clock').textContent = `${m}:${s}`;
}

function renderTurn(row) {
  const marks = [];
  if (String(row.is_question).toLowerCase() === 'true') marks.push('<span class="mark mark-q">question</span>');
  if (row.intent && row.intent !== 'operator_turn' && row.intent !== 'other') {
    marks.push(`<span class="mark">${row.intent.replace(/_/g, ' ')}</span>`);
  }
  if (String(row.vulnerability_signal).toLowerCase() === 'true') marks.push('<span class="mark mark-vuln">vulnerability</span>');
  if (String(row.fraud_signal).toLowerCase() === 'true') marks.push('<span class="mark mark-fraud">fraud signal</span>');

  const el = document.createElement('div');
  el.className = `turn ${row.speaker}`;
  el.innerHTML = `
    <div class="turn-avatar">${row.speaker === 'customer' ? 'C' : 'OP'}</div>
    <div class="turn-bubble">
      <div>${row.text}</div>
      ${marks.length ? `<div class="turn-marks">${marks.join('')}</div>` : ''}
    </div>`;
  const t = $('transcript');
  t.appendChild(el);
  t.scrollTop = t.scrollHeight;
}

// ---------------------------------------------------------------- cards

async function refreshCards() {
  let cards;
  try {
    cards = await api(`/api/cards/${state.call.call_id}?upto=${state.seq}`);
  } catch { return; }

  const container = $('cards');
  if (!cards.length) return;
  if (container.querySelector('.empty')) container.innerHTML = '';

  // Append ONLY genuinely new cards, newest on top. Existing cards are never
  // re-rendered, so nothing that's already on screen re-animates or changes
  // opacity as the call continues -- a card appears once and stays put.
  const fresh = cards.filter((c) => !state.shownCards.has(c.rec_id));
  // API returns newest-first; insert oldest-of-the-new first so order is right.
  fresh.reverse().forEach((c) => {
    state.shownCards.add(c.rec_id);
    const wrap = document.createElement('div');
    wrap.innerHTML = renderCard(c);
    const node = wrap.firstElementChild;
    container.insertBefore(node, container.firstChild);
    node.querySelectorAll('[data-action]').forEach((btn) => {
      btn.addEventListener('click', () => onCardAction(btn));
    });
  });

  // Cap what's on screen without re-rendering: drop the oldest nodes past the
  // limit (they remain in the audit trail and supervisor view).
  while (container.children.length > VISIBLE_CARDS + 2) {
    container.removeChild(container.lastChild);
  }
  $('cardCount').textContent = `${state.shownCards.size} shown`;
}

function renderCard(c) {
  const warned = String(c.warning_flag).toLowerCase() === 'true';
  // Actioned is SESSION-LOCAL only. The server keeps a permanent status for the
  // audit trail, but a demo replay must always start with fresh, actionable
  // cards -- otherwise a card clicked in a previous run shows as accepted for
  // ever and the Accept/Dismiss choice is gone.
  const localAction = state.actionedCards[c.rec_id];
  const actioned = !!localAction;
  const conf = Number(c.confidence || 0).toFixed(2);

  return `
    <div class="card card-${c.rec_type} ${warned ? 'warned' : ''} ${actioned ? 'actioned' : ''}" data-card="${c.rec_id}">
      <div class="card-top">
        <span class="card-type">${c.rec_type}</span>
        <span class="card-conf">confidence ${conf}</span>
      </div>
      <div class="card-text">${c.action_text}</div>
      ${warned ? `
        <div class="card-warning">
          <span>⚠</span>
          <div><strong>Advisory.</strong> ${c.warning_reason || ''}</div>
        </div>` : ''}
      <div class="card-source">
        <span>${c.source_clause || ''}</span>
        <span>${(c.source_doc || '').slice(0, 40)}</span>
      </div>
      ${actioned ? `
        <div class="card-outcome outcome-${localAction}">${localAction}</div>
      ` : `
        <div class="card-actions">
          <button class="card-btn accept"  data-action="accepted"  data-rec="${c.rec_id}">Accept</button>
          <button class="card-btn dismiss" data-action="dismissed" data-rec="${c.rec_id}">Dismiss</button>
          <button class="card-btn trace"   data-action="trace"     data-rec="${c.rec_id}">Why?</button>
        </div>`}
    </div>`;
}

async function onCardAction(btn) {
  const recId = btn.dataset.rec;
  const action = btn.dataset.action;

  if (action === 'trace') {
    const cards = await api(`/api/cards/${state.call.call_id}?upto=${state.seq}`);
    const card = cards.find((c) => c.rec_id === recId);
    showTrace(card);
    return;
  }

  // Update the UI IMMEDIATELY (optimistic) -- the server write is a warehouse
  // insert that can take a second, and the operator shouldn't wait for it.
  state.actionedCards[recId] = action;
  const node = document.querySelector(`.card[data-card="${recId}"]`);
  if (node) {
    node.classList.add('actioned');
    const actions = node.querySelector('.card-actions');
    if (actions) {
      const el = document.createElement('div');
      el.className = `card-outcome outcome-${action}`;
      el.textContent = action;
      actions.replaceWith(el);
    }
  }

  // Persist in the background for the supervisor audit trail. Fire-and-forget:
  // a slow or failed write must not hold up the UI.
  api('/api/feedback', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ rec_id: recId, call_id: state.call.call_id, action }),
  }).catch(() => { /* audit write failed; UI already reflects the choice */ });
}

function showTrace(card) {
  const t = card && card.trace;
  if (!t) {
    $('traceBody').innerHTML = '<div class="empty">No trace recorded for this card.</div>';
  } else {
    const cands = (t.candidates || []).map((c) => `
      <div class="cand">
        <span class="cand-verdict v-${c.verdict}">${c.verdict}</span>
        <div class="cand-body">
          <div>${c.action_text}</div>
          <div class="cand-meta">
            ${c.agent} · ${c.rec_type} · confidence ${Number(c.confidence).toFixed(2)}
            · rank ${Number(c.rank_score).toFixed(3)}
            ${c.guardrail_reason ? `<br>guardrail: ${c.guardrail_reason}` : ''}
          </div>
        </div>
      </div>`).join('');

    $('traceBody').innerHTML = `
      <div class="trace-block">
        <h4>Decision</h4>
        <div class="trace-reasoning">${t.reasoning}</div>
      </div>
      <div class="trace-block">
        <h4>Candidates evaluated (${(t.candidates || []).length})</h4>
        ${cands || '<div class="empty">none</div>'}
      </div>
      <div class="trace-block">
        <h4>Guardrails fired</h4>
        <div class="trace-reasoning">${
          (t.guardrails_fired || []).length ? t.guardrails_fired.join(', ') : 'none'}</div>
      </div>
      <div class="trace-block">
        <h4>Latency</h4>
        <div class="trace-reasoning num">${t.latency_ms} ms</div>
      </div>`;
  }
  $('traceModal').classList.remove('hidden');
}

function toastPlain(title, body, kind = '') {
  const el = document.createElement('div');
  el.className = `toast ${kind}`;
  el.innerHTML = `<div class="toast-title">${title}</div><div>${body}</div>`;
  const tray = $('toasts');
  while (tray.children.length >= 2) tray.firstChild.remove();
  tray.appendChild(el);
  setTimeout(() => el.remove(), 6000);
}

function toast(card) {
  const warned = String(card.warning_flag).toLowerCase() === 'true';
  const el = document.createElement('div');
  el.className = `toast ${warned ? 'warn' : card.rec_type === 'risk' ? 'risk' : ''}`;
  el.innerHTML = `
    <div class="toast-title">${warned ? '⚠ ' : ''}${card.rec_type} suggestion</div>
    <div>${card.action_text.slice(0, 130)}${card.action_text.length > 130 ? '…' : ''}</div>`;
  const tray = $('toasts');
  // Never stack more than two toasts -- beyond that they scroll off unread.
  while (tray.children.length >= 2) tray.firstChild.remove();
  tray.appendChild(el);
  setTimeout(() => el.remove(), 5500);
}

// ---------------------------------------------------------------- reason + routing (C2)

async function refreshReason() {
  let r;
  try {
    r = await api(`/api/reason/${state.call.call_id}?upto=${state.seq}`);
  } catch { return; }
  const el = $('reasonBanner');
  if (!r || !r.reason) { el.classList.add('hidden'); return; }

  const ok = r.routed_correctly;
  el.className = `reason-banner ${ok ? 'route-ok' : 'route-warn'}`;
  el.innerHTML = `
    <span class="reason-tag">Call reason</span>
    <span class="reason-val">${r.reason}</span>
    <span class="route-sep">→</span>
    <span class="route-val">${ok ? 'Routed to ' + r.routed_to + ' ✓'
      : 'Belongs in ' + r.routed_to + ' — re-route?'}</span>`;
}

// ---------------------------------------------------------------- live state

async function refreshState() {
  let s;
  try {
    s = await api(`/api/state/${state.call.call_id}?upto=${state.seq}`);
  } catch { return; }

  setSentiment(s.current_sentiment);

  const flags = [];
  if (s.vulnerability_flag) {
    flags.push(`<div class="flag flag-vuln">⚠ Vulnerability indicator${
      s.vulnerability_reasons.length ? ` — ${s.vulnerability_reasons[0].slice(0, 70)}` : ''}</div>`);
  }
  if (s.fraud_signal_count > 0) {
    flags.push(`<div class="flag flag-fraud">⚠ ${s.fraud_signal_count} fraud indicator${
      s.fraud_signal_count > 1 ? 's' : ''} (internal)</div>`);
  }
  $('flags').innerHTML = flags.join('');
}

function setSentiment(v) {
  v = Number(v);
  state.sentimentSeries.push(v);
  const pts = state.sentimentSeries.slice(-40);   // keep the strip readable

  // Map each point into the 120x24 viewBox: x spreads across, y inverts so
  // positive sentiment sits high.
  const n = pts.length;
  const coords = pts.map((val, i) => {
    const x = n === 1 ? 0 : (i / (n - 1)) * 120;
    const y = 12 - Math.max(-1, Math.min(1, val)) * 10;
    return [x, y];
  });
  const line = $('sparkLine');
  const dot = $('sparkDot');
  if (line) line.setAttribute('points', coords.map((c) => c.join(',')).join(' '));
  if (dot && coords.length) {
    const [lx, ly] = coords[coords.length - 1];
    dot.setAttribute('cx', lx);
    dot.setAttribute('cy', ly);
    dot.style.fill = v < -0.25 ? 'var(--neg)' : v > 0.25 ? 'var(--pos)' : 'var(--accent)';
  }

  $('sentimentVal').textContent = v.toFixed(2);
  $('sentimentVal').style.color =
    v < -0.25 ? 'var(--neg)' : v > 0.25 ? 'var(--pos)' : 'var(--text-dim)';
}

// ---------------------------------------------------------------- persona lens (Phase C)

function applyPersona(key) {
  // Clear any prior lens state.
  document.body.classList.remove('lens');
  document.querySelectorAll('.lens-target').forEach((el) =>
    el.classList.remove('lens-target'));
  document.querySelectorAll('.lens-tag').forEach((el) => el.remove());

  const p = PERSONAS.find((x) => x.key === key);
  if (!p) {                       // "Live console" — no lens
    $('personaBanner').classList.add('hidden');
    return;
  }

  document.body.classList.add('lens');

  // Banner: who they are, their question, their KPIs.
  const kpis = p.kpis.map((k) => `<span class="pb-kpi">${k}</span>`).join('');
  $('personaBanner').className = 'persona-banner';
  $('personaBanner').innerHTML = `
    <div class="pb-left">
      <span class="pb-who"><strong>${p.name}</strong> · ${p.role}</span>
      <span class="pb-q">${p.question}</span>
    </div>
    <div class="pb-kpis"><span class="pb-kpi-label">Cares about</span>${kpis}</div>
    ${p.note ? `<div class="pb-note">${p.note}</div>` : ''}`;

  // Spotlight the panels that serve this persona, each with a callout tag.
  p.points.forEach(([panelId, reason]) => {
    const el = $(panelId);
    if (!el) return;
    el.classList.add('lens-target');
    const tag = document.createElement('div');
    tag.className = 'lens-tag';
    tag.textContent = reason;
    el.appendChild(tag);
  });

  // Some personas' primary surface is a view, not a panel.
  if (p.action === 'management') showManagement();
  if (p.action === 'aifns') showAiFunctions();
  if (p.action === 'architecture') showArchitecture();
}

// ---------------------------------------------------------------- AI functions (CUJ6)

// Escape text before injecting via innerHTML — the AI-function SQL contains
// angle-bracket placeholders (e.g. <utterance>, <catalog>) that the browser
// would otherwise parse as tags and drop.
function escHtml(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

async function showAiFunctions() {
  $('aiBody').innerHTML = '<div class="empty">Loading…</div>';
  $('aiModal').classList.remove('hidden');
  let fns = [];
  try { fns = await api('/api/ai-functions'); } catch (e) {
    $('aiBody').innerHTML = `<div class="empty">Unavailable: ${e.message}</div>`;
    return;
  }
  $('aiBody').innerHTML = `
    <div class="ai-intro">Triage, sentiment, transcription and the rest are plain SQL
      functions on Databricks — no models to host, no endpoints to manage. Here each one
      runs on real content from these calls:</div>
    ${fns.map((f) => `
      <div class="ai-fn">
        <div class="ai-fn-head">
          <span class="ai-fn-name">${escHtml(f.function_name)}()</span>
          <span class="ai-fn-label">${escHtml(f.label)}</span>
        </div>
        <div class="ai-fn-purpose">${escHtml(f.purpose)}</div>
        <pre class="ai-fn-sql">${escHtml(f.sql)}</pre>
        <div class="ai-io">
          <div class="ai-in"><span class="ai-io-lbl">input</span>${escHtml(f.input_text)}</div>
          <div class="ai-out"><span class="ai-io-lbl">output</span><strong>${escHtml(f.output_text)}</strong></div>
        </div>
      </div>`).join('')}`;
}

// ---------------------------------------------------------------- architecture view
// Full-screen solution diagram; every component deep-links to the real workspace
// resource (URLs come from /api/architecture, built per-deployment). A presenter
// can bring this up and walk a technical audience through the design, clicking
// into each component live.

const ARCH_STAGES = [
  { n: 1, title: 'Capture', desc: 'Voice · chat · email → Bronze', nodes: [
    { label: 'raw_utterances', sub: 'Bronze · Delta', key: 'raw_utterances',
      desc: 'Every inbound utterance — voice, chat or email — lands here raw in the Bronze Delta layer. One place for every channel from the start.' },
  ]},
  { n: 2, title: 'Real-time enrichment', desc: '5 specialist agents', nodes: [
    { label: 'Haiku agents', sub: 'intent · sentiment · risk', key: 'model_fast',
      desc: 'Claude Haiku runs intent, sentiment and risk (fraud + vulnerability) detection on each utterance — fast, cheap, and run in parallel.' },
    { label: 'Coverage (Sonnet + RAG)', sub: 'grounded in policy', key: 'model_smart',
      desc: 'Claude Sonnet answers coverage questions grounded in retrieved policy clauses (RAG), so answers cite real cover rather than guessing.' },
    { label: 'enriched_utterances', sub: 'Silver · Delta', key: 'enriched',
      desc: 'The per-utterance enrichment — intent, sentiment, question and risk signals — written to the Silver Delta layer.' },
    { label: 'SQL ai_* functions', sub: 'transcribe · classify · mask', key: 'ai_functions',
      desc: 'The same capabilities as plain SQL: ai_transcribe, ai_classify, ai_analyze_sentiment, ai_extract, ai_mask, ai_summarize — no models to host.' },
  ]},
  { n: 3, title: 'NBA + guardrails', desc: 'Rules-based · 6 guardrails', nodes: [
    { label: 'recommendation_queue', sub: 'Gold', key: 'recommendation_queue',
      desc: 'The ranked next-best-action cards shown to the handler — each with a confidence score and its source policy clause.' },
    { label: 'nba_decision_trace', sub: 'reasoning trace', key: 'nba_trace',
      desc: 'The full reasoning trace for every decision: which agents contributed, their scores, and which guardrails fired. Every recommendation is explainable.' },
    { label: 'guardrail_audit', sub: 'what fired', key: 'guardrail_audit',
      desc: 'A log of every guardrail firing — the compliance evidence, e.g. a vulnerability advisory shown then dismissed by the handler.' },
  ]},
  { n: 4, title: 'Customer 360', desc: 'Golden profile + journey', nodes: [
    { label: 'c360_profile', sub: 'Gold', key: 'c360',
      desc: 'The golden customer profile — policies, claims and cover — revealed in the console only once identity is verified on the call.' },
    { label: 'interaction_history', sub: 'stitched journey', key: 'history',
      desc: 'Prior touchpoints across channels stitched into one journey by a shared reference, so the customer never repeats themselves.' },
  ]},
  { n: 5, title: 'Gold + serving', desc: 'Business tables + OLTP', nodes: [
    { label: 'Gold schema', sub: 'Unity Catalog', key: 'gold',
      desc: 'The business-ready Delta tables — the single governed source the app and analytics both read from.' },
    { label: 'Lakebase', sub: 'Postgres · ms serving', key: 'lakebase',
      desc: 'Databricks-managed Postgres (OLTP) serving the live app at millisecond latency — real-time serving and analytics on one foundation.' },
  ]},
  { n: 6, title: 'Operator console', desc: 'Databricks App', nodes: [
    { label: 'callcentre-console', sub: 'this app', key: 'app',
      desc: 'This operator console — a Databricks App (FastAPI + JS): live transcript, Customer 360, next-best-action cards, ask-the-assistant and post-call wrap.' },
  ]},
  { n: 7, title: 'Analytics', desc: 'Ask + BI', nodes: [
    { label: 'AI/BI Genie', sub: 'ask in English', key: 'genie',
      desc: 'Ask questions of the same call data in plain English — no SQL required (AI/BI Genie).' },
    { label: 'Lakeview dashboard', sub: 'supervisor / persona', key: 'dashboard',
      desc: 'The published Lakeview dashboard — Overview, Compliance Officer and Call Centre Manager views over the live Gold data.' },
  ]},
];

const ARCH_FOUNDATION = [
  { label: 'Unity Catalog', sub: 'governance · lineage · PII masking', key: 'catalog_root',
    desc: 'One governance model for every table, model and function: access control, lineage and PII masking end to end.' },
  { label: 'Foundation Model APIs', sub: 'Claude Haiku + Sonnet · GTE', key: 'serving_root',
    desc: 'Serverless Claude Haiku and Sonnet plus GTE embeddings — no infrastructure to provision or manage.' },
  { label: 'Vector Search', sub: 'policy + product indexes', key: 'vector_search',
    desc: 'Retrieval over the policy wordings and product catalog so the coverage agent’s answers are grounded and cited.' },
];

async function showArchitecture() {
  $('archBody').innerHTML = '<div class="empty">Loading…</div>';
  $('archModal').classList.remove('hidden');
  let a = {};
  try { a = await api('/api/architecture'); } catch (e) {
    $('archBody').innerHTML = `<div class="empty">Unavailable: ${e.message}</div>`;
    return;
  }
  const urls = a.urls || {};
  const node = (nd) => {
    const url = urls[nd.key];
    const dtag = nd.desc ? ` data-desc="${escHtml(nd.desc)}"` : '';
    const inner = `<span class="arch-node-label">${escHtml(nd.label)}</span>
                   <span class="arch-node-sub">${escHtml(nd.sub)}</span>`;
    return url
      ? `<a class="arch-node" href="${url}" target="_blank" rel="noopener"${dtag}>${inner}<span class="arch-open">↗</span></a>`
      : `<div class="arch-node nolink"${dtag}>${inner}<span class="arch-nolink-tag">not linked</span></div>`;
  };
  const stages = ARCH_STAGES.map((s) => `
    <div class="arch-stage">
      <div class="arch-stage-head"><span class="arch-stage-num">${s.n}</span>${escHtml(s.title)}</div>
      <div class="arch-stage-desc">${escHtml(s.desc)}</div>
      <div class="arch-nodes">${s.nodes.map(node).join('')}</div>
    </div>`).join('<div class="arch-arrow">→</div>');
  $('archBody').innerHTML = `
    <div class="arch-scope">${escHtml(a.catalog || '')} · schemas <code>${escHtml((a.schema_prefix || '') + 'bronze / silver / gold / rag')}</code>
      <span class="arch-scope-hint">— hover any component for what it does · click to open it ↗</span></div>
    <div class="arch-flow">${stages}</div>
    <div class="arch-foundation">
      <div class="arch-foundation-lbl">Governed foundation — spans every layer</div>
      <div class="arch-nodes">${ARCH_FOUNDATION.map(node).join('')}</div>
    </div>`;
  wireArchTooltips();
}

// Floating tooltip for the architecture nodes. Positioned relative to the
// viewport (fixed) so it is never clipped by the modal's scroll area.
function wireArchTooltips() {
  let tip = $('archTip');
  if (!tip) {
    tip = document.createElement('div');
    tip.id = 'archTip';
    tip.className = 'arch-tip hidden';
    document.body.appendChild(tip);
  }
  const body = $('archBody');
  const show = (el) => {
    const desc = el.getAttribute('data-desc');
    if (!desc) return;
    tip.textContent = desc;
    tip.classList.remove('hidden');
    const r = el.getBoundingClientRect();
    const tw = tip.offsetWidth;
    const th = tip.offsetHeight;
    let left = r.left + r.width / 2 - tw / 2;
    left = Math.max(10, Math.min(left, window.innerWidth - tw - 10));
    // Prefer above; flip below if there isn't room.
    let top = r.top - th - 10;
    if (top < 10) top = r.bottom + 10;
    tip.style.left = `${left}px`;
    tip.style.top = `${top}px`;
  };
  const hide = () => tip.classList.add('hidden');
  body.addEventListener('mouseover', (e) => {
    const el = e.target.closest('[data-desc]');
    if (el && body.contains(el)) show(el);
  });
  body.addEventListener('mouseout', (e) => {
    const el = e.target.closest('[data-desc]');
    if (el && !el.contains(e.relatedTarget)) hide();
  });
  // Hide when the modal closes.
  $('archModal').addEventListener('click', (e) => {
    if (e.target.id === 'archModal' || e.target.dataset.close === 'archModal') hide();
  });
}

// ---------------------------------------------------------------- guided tour
// A Reprise-style walkthrough of the cockpit: dim the screen, spotlight one
// panel at a time with an anchored callout, Back/Next to step through. The final
// step launches the call so it flows straight into the live demo.

const TOUR_STEPS = [
  { sel: '#panel-c360', side: 'right', title: 'Customer 360',
    text: 'The caller is unknown until identity is verified on the call. The instant it is, the full profile — policies, open claims, cover — loads here. The customer is never asked to repeat what we already know.' },
  { sel: '#panel-history', side: 'right', title: 'Interaction history',
    text: 'Every prior touchpoint — calls, chats, emails, portal activity — stitched into one journey by a shared reference, so the handler sees a continuous story rather than disconnected records.' },
  { sel: '#panel-transcript', side: 'left', title: 'Live transcript',
    text: 'The conversation streams in utterance by utterance, exactly as the handler hears it. A strip just above shows why they’re calling — and flags vulnerability or fraud the moment it’s detected.' },
  { sel: '.sentiment-wrap', side: 'bottom', title: 'Real-time sentiment',
    text: 'A live sentiment trend across the whole call, so the handler and their supervisor can see the mood shift as it happens — not in a report next week.' },
  { sel: '#agentStrip', side: 'left', title: 'Five specialist AI agents',
    text: 'Intent, Sentiment, Risk, Coverage and the next-best-action orchestrator run on every customer turn. A chip lights up only when its agent does something material.' },
  { sel: '#panel-nba', side: 'left', title: 'Next best action',
    text: 'Grounded, cited recommendations appear here as the customer speaks — each with a confidence score, its source policy clause and a “Why?” trace. Six guardrails decide what the handler is even allowed to see.' },
  { sel: '#panel-ask', side: 'left', title: 'Ask the assistant',
    text: 'Any coverage question answered in plain English with the exact clause cited — the handler never has to dig through policy wordings mid-call.' },
  { sel: '#analyticsBtn', side: 'bottom', title: 'Management view',
    text: 'The same live data rolls up for supervisors and compliance — call-reason mix, sentiment, guardrail audit and PII-masked evidence — and is also published as a Databricks AI/BI dashboard.' },
  { sel: '#archBtn', side: 'bottom', title: 'Solution architecture',
    text: 'The whole design on one screen — capture, enrichment, agents, guardrails, serving, console and analytics on a governed foundation. Hover any component for what it does, and click to open it live in the workspace. Ideal when a technical audience asks how it all adds up.' },
];

function startTour() {
  pause();
  state.tourIdx = 0;
  $('tour').classList.remove('hidden');
  document.addEventListener('keydown', tourKeys);
  window.addEventListener('resize', positionTour);
  showTourStep();
}

function tourNext() {
  if (state.tourIdx >= TOUR_STEPS.length - 1) { finishTour(); return; }
  state.tourIdx += 1;
  showTourStep();
}

function tourBack() {
  if (state.tourIdx === 0) return;
  state.tourIdx -= 1;
  showTourStep();
}

function tourKeys(e) {
  if (e.key === 'Escape') endTour();
  else if (e.key === 'ArrowRight' || e.key === 'Enter') tourNext();
  else if (e.key === 'ArrowLeft') tourBack();
}

function showTourStep() {
  const i = state.tourIdx;
  const step = TOUR_STEPS[i];
  $('tourStep').textContent = `Step ${i + 1} of ${TOUR_STEPS.length}`;
  $('tourTitle').textContent = step.title;
  $('tourText').textContent = step.text;
  $('tourBack').style.visibility = i === 0 ? 'hidden' : 'visible';
  $('tourNext').textContent = i === TOUR_STEPS.length - 1 ? 'Start the call ▸' : 'Next ▸';
  positionTour();
}

// Place the spotlight over the current target and the callout beside it,
// clamped to the viewport (flips to the opposite side if it won't fit).
function positionTour() {
  const step = TOUR_STEPS[state.tourIdx];
  const target = document.querySelector(step.sel);
  if (!target) return;
  const r = target.getBoundingClientRect();
  const pad = 6;
  const spot = $('tourSpot');
  spot.style.top = `${r.top - pad}px`;
  spot.style.left = `${r.left - pad}px`;
  spot.style.width = `${r.width + pad * 2}px`;
  spot.style.height = `${r.height + pad * 2}px`;

  const pop = $('tourPop');
  const pw = pop.offsetWidth || 320;
  const ph = pop.offsetHeight || 160;
  const gap = 16;
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  let side = step.side;

  // Flip if the preferred side has no room.
  if (side === 'right' && r.right + gap + pw > vw) side = 'left';
  if (side === 'left' && r.left - gap - pw < 0) side = 'right';
  if (side === 'bottom' && r.bottom + gap + ph > vh) side = 'top';
  if (side === 'top' && r.top - gap - ph < 0) side = 'bottom';

  let top;
  let left;
  if (side === 'right' || side === 'left') {
    left = side === 'right' ? r.right + gap : r.left - gap - pw;
    top = r.top + r.height / 2 - ph / 2;
  } else {
    top = side === 'bottom' ? r.bottom + gap : r.top - gap - ph;
    left = r.left + r.width / 2 - pw / 2;
  }
  // Clamp inside the viewport.
  top = Math.max(gap, Math.min(top, vh - ph - gap));
  left = Math.max(gap, Math.min(left, vw - pw - gap));
  pop.style.top = `${top}px`;
  pop.style.left = `${left}px`;
}

function endTour() {
  $('tour').classList.add('hidden');
  document.removeEventListener('keydown', tourKeys);
  window.removeEventListener('resize', positionTour);
}

// Last step: close the tour and start the call from the top.
function finishTour() {
  endTour();
  selectCall(state.call.call_id).then(play);
}

function resumeFromCoach() {
  $('coach').classList.add('hidden');
  if (state.summaryOpen) { state.summaryOpen = false; return; }   // end-of-call card
  if (state.seq < state.maxSeq) play();
}

// ---------------------------------------------------------------- summary

async function showSummary() {
  let s = {}, cards = [];
  try {
    s = await api(`/api/state/${state.call.call_id}?upto=${state.seq}`);
    cards = await api(`/api/cards/${state.call.call_id}?upto=${state.seq}`);
  } catch { /* best effort */ }

  let secs = 0;
  state.transcriptRows.forEach((r) => { secs += r.duration_seconds || 0; });
  const mins = `${Math.floor(secs / 60)}m ${String(Math.floor(secs % 60)).padStart(2, '0')}s`;
  const clauses = new Set(cards.map((c) => c.source_clause).filter(Boolean));
  const warned = cards.filter((c) => String(c.warning_flag).toLowerCase() === 'true').length;
  const p = state.profile || {};

  // C3 — auto-drafted wrap: summary + suggested disposition.
  let wrap = { summary: '', disposition: 'Resolved' };
  try { wrap = await api(`/api/wrap/${state.call.call_id}?upto=${state.seq}`); } catch {}

  const stat = (v, l) => `<div class="sum-stat"><div class="sum-val">${v}</div><div class="sum-lbl">${l}</div></div>`;
  const dispositions = ['Resolved', 'Follow-up — Customer Support referral',
    'Escalated — Counter-Fraud'];
  const dispOpts = dispositions.map((dsp) =>
    `<option ${dsp === wrap.disposition ? 'selected' : ''}>${dsp}</option>`).join('');

  $('coachText').innerHTML = `
    <div class="sum-title">Call complete — ${p.name || 'customer'}</div>
    <div class="sum-grid">
      ${stat(mins, 'call length')}
      ${stat(cards.length, 'suggestions')}
      ${stat(clauses.size, 'clauses cited')}
      ${stat(s.vulnerability_flag ? 'Yes' : 'No', 'vulnerability handled')}
      ${stat(warned, 'advisories shown')}
      ${stat(s.fraud_signal_count || 0, 'fraud signals')}
    </div>
    <div class="wrap-box">
      <div class="wrap-head">After-call wrap <span class="wrap-auto">auto-drafted</span></div>
      <div class="wrap-summary">${wrap.summary || '—'}</div>
      <div class="wrap-row">
        <label>Disposition</label>
        <select id="wrapDisp">${dispOpts}</select>
        <button id="wrapSave" class="btn btn-primary">Write back to CRM</button>
      </div>
      <div id="wrapDone" class="wrap-done"></div>
    </div>`;
  $('coachResume').textContent = 'Close';
  $('coach').classList.remove('hidden');
  state.summaryOpen = true;

  $('wrapSave').addEventListener('click', async () => {
    const disp = $('wrapDisp').value;
    try {
      await api('/api/outcome', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          call_id: state.call.call_id, customer_id: state.call.customer_id,
          disposition: disp, summary: wrap.summary,
        }),
      });
      $('wrapDone').textContent = `✓ Written back — ${disp}. Case updated.`;
      $('wrapSave').disabled = true;
    } catch (e) {
      $('wrapDone').textContent = `Error: ${e.message}`;
    }
  });
}

// ---------------------------------------------------------------- ask

async function doAsk() {
  const q = $('askInput').value.trim();
  if (!q || !state.call) return;
  $('askBtn').disabled = true;
  $('askBtn').textContent = '…';

  try {
    const res = await api('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question: q, call_id: state.call.call_id,
        customer_id: state.call.customer_id,
      }),
    });
    state.askHistory.unshift({ q, ...res });
    $('askInput').value = '';
    $('askResults').innerHTML = state.askHistory.map((a) => `
      <div class="ask-item">
        <div class="ask-q">${a.q}</div>
        <div class="ask-a">${a.answer}</div>
        <div class="ask-src">
          <span>${a.source_clause || '—'}</span>
          <span>${a.latency_ms} ms</span>
        </div>
      </div>`).join('');
  } catch (e) {
    $('askResults').innerHTML =
      `<div class="ask-item"><div class="ask-a">Error: ${e.message}</div></div>`;
  } finally {
    $('askBtn').disabled = false;
    $('askBtn').textContent = 'Ask';
  }
}

// ---------------------------------------------------------------- analytics

// Management view — three tabs mirroring the Lakeview dashboard pages
// (Overview / Compliance Officer / Call Centre Manager), with a link out to the
// real dashboard. Replaces the old single-scroll "Supervisor view".
async function showManagement() {
  $('analyticsBody').innerHTML = '<div class="empty">Loading…</div>';
  $('analyticsModal').classList.remove('hidden');

  let a = {}, comp = {}, comp2 = {}, links = {};
  try {
    [a, comp, comp2, links] = await Promise.all([
      api('/api/analytics'), api('/api/compliance'),
      api('/api/complaints'), api('/api/links').catch(() => ({})),
    ]);
  } catch (e) {
    $('analyticsBody').innerHTML = `<div class="empty">Unavailable: ${e.message}</div>`;
    return;
  }

  const link = links.supervisor_dashboard ? `
    <div class="sup-link">
      <span>In-console view. The full AI/BI dashboard lives in Databricks:</span>
      <a href="${links.supervisor_dashboard}" target="_blank" rel="noopener">Open Lakeview dashboard ↗</a>
    </div>` : '';

  const panes = {
    overview: mgmtOverview(a),
    compliance: mgmtCompliance(comp),
    manager: mgmtManager(comp2, a),
  };

  $('analyticsBody').innerHTML = `
    ${link}
    <div class="mgmt-tabs">
      <button class="mgmt-tab active" data-tab="overview">Overview</button>
      <button class="mgmt-tab" data-tab="compliance">Compliance Officer</button>
      <button class="mgmt-tab" data-tab="manager">Call Centre Manager</button>
    </div>
    <div id="mgmtPane">${panes.overview}</div>`;

  $('analyticsBody').querySelectorAll('.mgmt-tab').forEach((btn) => {
    btn.addEventListener('click', () => {
      $('analyticsBody').querySelectorAll('.mgmt-tab').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      $('mgmtPane').innerHTML = panes[btn.dataset.tab];
    });
  });
}

function tile(v, l) {
  return `<div class="sup-tile"><div class="sup-val">${v}</div><div class="sup-lbl">${l}</div></div>`;
}

function mgmtOverview(a) {
  const eff = (a.effectiveness || []).map((r) => `
    <tr><td>${r.rec_type}</td>
      <td class="num">${r.shown}</td><td class="num">${r.accepted}</td>
      <td class="num">${r.dismissed}</td><td class="num">${r.warned}</td>
      <td class="num">${r.avg_confidence}</td></tr>`).join('');

  const gr = (a.guardrails || []).map((r) => `
    <tr><td>${r.guardrail}</td><td class="num">${r.fired}</td>
      <td class="num">${r.then_dismissed}</td><td class="num">${r.then_accepted}</td></tr>`).join('');

  const bc = (a.by_call || []).map((r) => `
    <tr><td>${r.call_id}</td><td class="num">${r.cards}</td><td class="num">${r.warned}</td></tr>`).join('');

  // CUJ5 tiles: reason mix (bar), per-call summary, Q&A effectiveness, outcomes.
  const reasons = a.reason_mix || [];
  const maxR = Math.max(1, ...reasons.map((r) => r.n));
  const reasonBars = reasons.map((r) => `
    <div class="bar-row">
      <span class="bar-lbl">${(r.reason || '').replace(/_/g, ' ')}</span>
      <span class="bar-track"><span class="bar-fill" style="width:${(r.n / maxR) * 100}%"></span></span>
      <span class="bar-num">${r.n}</span>
    </div>`).join('');

  const pc = (a.per_call || []).map((r) => `
    <tr><td>${r.call_id}</td>
      <td class="num">${r.utterances}</td>
      <td class="num">${r.questions}</td>
      <td class="num" style="color:${r.avg_sentiment < -0.2 ? 'var(--neg)' : r.avg_sentiment > 0.2 ? 'var(--pos)' : 'inherit'}">${r.avg_sentiment}</td>
      <td class="num">${r.worst_sentiment}</td>
      <td class="num">${r.vuln}</td>
      <td class="num">${r.fraud}</td></tr>`).join('');

  const qa = a.qa || {};
  const qaRate = qa.questions_asked
    ? Math.round((qa.answered_cited / qa.questions_asked) * 100) : 0;
  const outc = (a.outcomes || []).map((r) =>
    `<tr><td>${r.disposition}</td><td class="num">${r.n}</td></tr>`).join('')
    || '<tr><td colspan="2">no wraps written back yet</td></tr>';

  const lat = a.latency || {};
  return `
    <div class="sup-row">
      ${tile((a.per_call || []).length, 'calls')}
      ${tile((a.effectiveness || []).reduce((s, r) => s + (r.shown || 0), 0), 'suggestions')}
      ${tile(qaRate + '%', 'Q&A cited')}
      ${tile((a.effectiveness || []).reduce((s, r) => s + (r.warned || 0), 0), 'advisories')}
      ${tile((lat.avg_ms || '—') + '<span class="sup-unit">ms</span>', 'avg decision')}
    </div>
    <div class="trace-block">
      <h4>Call reason mix</h4>
      <div class="bars">${reasonBars || '<div class="empty">no data</div>'}</div>
    </div>
    <div class="trace-block">
      <h4>Per call — volume, sentiment &amp; risk</h4>
      <table class="analytics">
        <tr><th>Call</th><th>Utterances</th><th>Questions</th><th>Avg sent.</th><th>Worst</th><th>Vuln</th><th>Fraud</th></tr>
        ${pc || '<tr><td colspan="7">no data</td></tr>'}
      </table>
    </div>
    <div class="trace-block">
      <h4>Suggestion effectiveness</h4>
      <table class="analytics">
        <tr><th>Type</th><th>Shown</th><th>Accepted</th><th>Dismissed</th><th>Warned</th><th>Avg conf</th></tr>
        ${eff || '<tr><td colspan="6">no data</td></tr>'}
      </table>
    </div>
    <div class="trace-block">
      <h4>NBA decision latency</h4>
      <div class="trace-reasoning num">avg ${lat.avg_ms || '—'} ms · max ${lat.max_ms || '—'} ms · ${lat.decisions || 0} decisions</div>
    </div>`;
}

function mgmtCompliance(c) {
  const k = c.kpi || {};
  const evid = (c.evidence || []).map((r) => `
    <tr><td>${r.call_id}</td><td>${r.customer_masked || ''}</td>
      <td>${r.masked_text || ''}</td><td>${r.reason || ''}</td></tr>`).join('')
    || '<tr><td colspan="4">no vulnerability evidence</td></tr>';
  const gr = (c.guardrails || []).map((r) =>
    `<tr><td>${r.guardrail}</td><td class="num">${r.fired}</td></tr>`).join('')
    || '<tr><td colspan="2">none</td></tr>';
  return `
    <div class="sup-row">
      ${tile(k.vulnerability_flags ?? 0, 'vulnerability flags')}
      ${tile(k.calls_flagged ?? 0, 'calls flagged')}
      ${tile(k.advisories_shown ?? 0, 'advisories shown')}
      ${tile(k.pii_exposure_incidents ?? 0, 'PII exposure')}
    </div>
    <div class="trace-block">
      <h4>Vulnerability evidence — drill-down <span class="masked-note">PII masked by ai_mask</span></h4>
      <table class="analytics evidence">
        <tr><th>Call</th><th>Customer</th><th>What the customer said (PII masked)</th><th>Why flagged</th></tr>
        ${evid}
      </table>
    </div>
    <div class="trace-block">
      <h4>Guardrails that fired</h4>
      <table class="analytics"><tr><th>Guardrail</th><th>Fired</th></tr>${gr}</table>
    </div>`;
}

function mgmtManager(c, a) {
  const k = c.kpi || {};
  const comp = (c.rows || []).map((r) => `
    <tr><td>${r.call_id}</td>
      <td class="num" style="color:${r.sentiment < -0.2 ? 'var(--neg)' : 'inherit'}">${r.sentiment}</td>
      <td>${r.masked_text || ''}</td><td>${(r.intent || '').replace(/_/g, ' ')}</td></tr>`).join('')
    || '<tr><td colspan="4">no complaint flags</td></tr>';
  const pc = (a.per_call || []).map((r) => `
    <tr><td>${r.call_id}</td><td class="num">${r.utterances}</td><td class="num">${r.questions}</td>
      <td class="num">${r.avg_sentiment}</td><td class="num">${r.worst_sentiment}</td>
      <td class="num">${r.vuln}</td><td class="num">${r.fraud}</td></tr>`).join('')
    || '<tr><td colspan="7">no data</td></tr>';
  return `
    <div class="sup-row">
      ${tile(k.calls ?? 0, 'calls')}
      ${tile(k.complaint_flags ?? 0, 'complaint flags')}
      ${tile(k.avg_sentiment ?? '—', 'avg sentiment')}
      ${tile(k.escalations ?? 0, 'escalations')}
    </div>
    <div class="trace-block">
      <h4>Complaint flags — drill-down <span class="masked-note">PII masked by ai_mask</span></h4>
      <table class="analytics evidence">
        <tr><th>Call</th><th>Sentiment</th><th>What the customer said (PII masked)</th><th>Intent</th></tr>
        ${comp}
      </table>
    </div>
    <div class="trace-block">
      <h4>Team view — volume, sentiment &amp; risk by call</h4>
      <table class="analytics">
        <tr><th>Call</th><th>Utterances</th><th>Questions</th><th>Avg sent.</th><th>Worst</th><th>Vuln</th><th>Fraud</th></tr>
        ${pc}
      </table>
    </div>`;
}

init();
