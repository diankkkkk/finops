"use strict";
// Scene 5 UI — the approval swimlane is a real state machine rendered from reporting_demo.approval_steps.
// The committee click advances 6+7 via a real UPDATE, streamed back over SSE so the lanes animate.
// SAR is validated against the real FinCEN schema server-side; the share panel is a live read.

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const state = { steps: [], awaitingSeq: null, source: null };

// lane layout: y-band per lane name (matches the mockup's four bands)
const LANE_Y = {
  "Line 1 — Operations": 55, "Line 2 — BSA / AML": 122, "Governance": 195,
  "Line 3 — Internal audit": 271,
};
// x position per step seq (the mockup's left-to-right flow); step 8 is the full-width audit bar
const STEP_X = { 1: 150, 2: 268, 3: 386, 4: 504, 5: 622, 6: 740, 7: 858 };

async function boot() {
  const [c, be] = await Promise.all([
    fetch("/api/case").then((r) => r.ok ? r.json() : null).catch(() => null),
    fetch("/api/backend").then((r) => r.ok ? r.json() : null).catch(() => null),
  ]);
  if (be) renderBackend(be);
  $("committee-btn").onclick = recordCommittee;
  await Promise.all([loadApproval(), loadSar(), loadShare()]);
  connect(0);
}

async function loadApproval() {
  const a = await fetch("/api/approval").then((r) => r.ok ? r.json() : null).catch(() => null);
  if (!a) return;
  state.steps = a.steps;
  state.awaitingSeq = a.awaiting_seq;
  renderSwimlane(a);
  renderClock(a.fincen_clock);
  syncChainStatus();
}

function renderClock(clk) {
  if (!clk) return;
  $("clock-label").textContent = `day ${clk.day_of} of ${clk.deadline_days}`;
  $("clock-fill").style.width = clk.pct + "%";
  $("c-clock").textContent = `Day ${clk.day_of} / ${clk.deadline_days}`;
}

function syncChainStatus() {
  const awaiting = state.steps.find((s) => s.step_state === "awaiting");
  const st = $("chain-status");
  if (awaiting) { st.textContent = "AWAITING SAR COMMITTEE"; st.className = "pill r"; }
  else { st.textContent = "SAR FILED · EXIT SEQUENCED"; st.className = "pill g";
    $("stg-file").className = "stg done"; $("stg-exit").className = "stg done"; }
}

// ── the swimlane SVG, rendered from real step state ───────────────────────────────────────────────
function renderSwimlane(a) {
  const W = 1000, H = 322;
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Approval swimlane, four lanes eight steps">`;
  // lane bands
  const bands = [[28, 54], [95, 54], [168, 54], [248, 48]];
  const bandFill = ["#F4F2EE", "#EEEDE9", "#F4F2EE", "#EEEDE9"];
  bands.forEach((b, i) => { svg += `<rect x="0" y="${b[0]}" width="${W}" height="${b[1]}" fill="${bandFill[i]}"/>`; });
  // lane labels
  const labels = [["LINE 1", "Operations", 52], ["LINE 2", "BSA / AML", 119],
                  ["GOVERNANCE", "Committee", 192], ["LINE 3", "Internal audit", 270]];
  svg += `<g font-family="JetBrains Mono, monospace" font-size="9.5" fill="#6B7B80">`;
  labels.forEach((l) => { svg += `<text x="10" y="${l[2]}">${l[0]}</text><text x="10" y="${l[2] + 12}">${l[1]}</text>`; });
  svg += `</g><line x1="138" y1="10" x2="138" y2="300" stroke="#DEDCD6"/>`;
  // arrow markers
  svg += `<defs><marker id="a5" markerWidth="8" markerHeight="8" refX="6.5" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#1B3139"/></marker>`;
  svg += `<marker id="a5d" markerWidth="8" markerHeight="8" refX="6.5" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#9FB2B8"/></marker></defs>`;
  // connectors (main flow 1→2→3→4→5→6→7)
  svg += `<g fill="none" stroke="#1B3139" stroke-width="1.4" marker-end="url(#a5)">`;
  svg += `<path d="M250 55 H259 V122 H264"/><path d="M368 122 H382"/><path d="M486 122 H500"/>`;
  svg += `<path d="M604 122 H613 V195 H618"/><path d="M722 195 H736"/><path d="M840 195 H849 V55 H854"/></g>`;
  // branch: return for evidence (drawn, not taken)
  svg += `<path d="M554 105 C 554 74, 318 74, 318 101" fill="none" stroke="#9FB2B8" stroke-width="1.3" stroke-dasharray="4 3" marker-end="url(#a5d)"/>`;
  svg += `<text x="380" y="70" font-family="JetBrains Mono, monospace" font-size="9" fill="#9FB2B8">return for evidence</text>`;
  // branch: close without filing (drawn, not taken)
  svg += `<path d="M672 212 V226" fill="none" stroke="#9FB2B8" stroke-width="1.3" stroke-dasharray="4 3" marker-end="url(#a5d)"/>`;
  svg += `<rect x="614" y="228" width="116" height="24" rx="5" fill="none" stroke="#9FB2B8" stroke-width="1.2" stroke-dasharray="4 3"/>`;
  svg += `<text x="672" y="243" text-anchor="middle" font-family="DM Sans, sans-serif" font-size="9.5" fill="#9FB2B8">Close without filing</text>`;
  // step boxes 1-7, from real state
  svg += `<g font-family="DM Sans, sans-serif">`;
  a.steps.filter((s) => s.step_seq <= 7).forEach((s) => { svg += stepBox(s); });
  // step 8: the continuous audit bar
  const audit = a.steps.find((s) => s.step_seq === 8);
  svg += `<rect x="150" y="256" width="808" height="30" rx="6" fill="#fff" stroke="#C9D3D6" stroke-width="1.2" stroke-dasharray="5 4"/>`;
  svg += `<text x="164" y="275" font-size="10.5" font-weight="700" fill="#6B7B80">Continuous assurance sample — read-only access to every step, the evidence and the full ledger</text>`;
  svg += `</g></svg>`;
  $("swimlane").innerHTML = svg;
}

function stepBox(s) {
  const x = STEP_X[s.step_seq], y = LANE_Y[s.lane] - 17;
  const done = s.step_state === "complete", awaiting = s.step_state === "awaiting";
  const fill = done ? "#E2F5EE" : awaiting ? "#FFEAE6" : "#fff";
  const stroke = done ? "#00A972" : awaiting ? "#FF3621" : "#C9D3D6";
  const sw = awaiting ? 2 : done ? 1.4 : 1.3;
  const dash = (done || awaiting) ? "" : ` stroke-dasharray="4 3"`;
  const titleFill = (done || awaiting) ? "#1B3139" : "#6B7B80";
  const roleFill = done ? "#00694A" : awaiting ? "#C4290F" : "#9FB2B8";
  let g = `<rect class="step-box" x="${x}" y="${y}" width="100" height="34" rx="6" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"${dash}/>`;
  g += `<text x="${x + 50}" y="${y + 15}" text-anchor="middle" font-size="10.5" font-weight="700" fill="${titleFill}">${esc(s.step_name.length > 18 ? s.step_name.slice(0, 17) + "…" : s.step_name)}</text>`;
  g += `<text x="${x + 50}" y="${y + 27}" text-anchor="middle" font-size="9" fill="${roleFill}">${esc(roleShort(s.role))}</text>`;
  if (awaiting) g += `<text x="${x + 50}" y="${y - 7}" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="8.5" fill="#FF3621">AWAITING</text>`;
  else if (done && s.business_ts) g += `<text x="${x + 50}" y="${y + 45}" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="8.5" fill="#6B7B80">${esc((s.business_ts || "").slice(0, 10))}</text>`;
  return g;
}

const roleShort = (r) => r.replace(" (3 members)", " · 3 members");

async function recordCommittee() {
  if (state.awaitingSeq == null) return;
  $("committee-btn").disabled = true; $("committee-btn").textContent = "Recording…";
  const r = await fetch(`/api/approval/step/${state.awaitingSeq}`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision: "approve", actor: "SAR Review Committee" }) });
  if (!r.ok) { alert("could not record: " + r.status); $("committee-btn").disabled = false;
    $("committee-btn").textContent = "Record committee decision"; return; }
  // the SSE stream will animate the advances; reload state after a beat
  setTimeout(() => loadApproval(), 400);
}

function connect(after) {
  if (state.source) state.source.close();
  state.source = new EventSource(`/api/approval/events?after=${after}`);
  state.source.addEventListener("step", (e) => {
    const ev = JSON.parse(e.data);
    // reflect the advance immediately on the swimlane
    const s = state.steps.find((x) => x.step_seq === ev.seq);
    if (s) { s.step_state = "complete"; s.actor = ev.actor; }
    renderSwimlane({ steps: state.steps });
    if (ev.seq >= 7) { $("committee-btn").textContent = "SAR filed · exit sequenced";
      syncChainStatus(); }
  });
}

// ── SAR Form 111 (real FinCEN schema validation) ─────────────────────────────────────────────────
async function loadSar() {
  const sar = await fetch("/api/sar").then((r) => r.ok ? r.json() : null).catch(() => null);
  if (!sar) return;
  const v = $("sar-valid");
  if (sar.schema_valid) { v.textContent = "SCHEMA VALID"; v.className = "pill g"; }
  else { v.textContent = "SCHEMA INVALID"; v.className = "pill r"; }
  $("sar-sub").textContent = `BSA E-Filing · ${sar.ack_state} · validated against ${sar.schema_name}`;
  // render the readable snippet with light syntax coloring
  $("sar-xml").innerHTML = colorXml(sar.display_snippet, sar);
  $("sar-facts").innerHTML =
    `<div class="kv"><span>CTRs filed on this relationship</span><b style="color:var(--lava)">${sar.ctr_count}</b></div>` +
    `<div class="kv" style="border:0"><span style="font-size:11px;line-height:1.4;color:var(--ink)">${esc(sar.ctr_narrative)}</span></div>` +
    `<div class="kv"><span>Total suspicious amount</span><b>$${Number(sar.total_suspicious_amount).toLocaleString()}</b></div>` +
    `<div class="kv"><span>Recordkeeping</span><b>${sar.retention_years} years · ${esc(sar.recordkeeping_ref)}</b></div>`;
}

function colorXml(snippet, sar) {
  return esc(snippet)
    .replace(/(&lt;\/?\w+&gt;)/g, '<span class="tag">$1</span>')
    .replace(/Structuring/g, '<span class="hot">Structuring</span>');
}

// ── Delta Share panel (live read; degrades while grant pending) ──────────────────────────────────
async function loadShare() {
  const sh = await fetch("/api/share").then((r) => r.ok ? r.json() : null).catch(() => null);
  if (!sh) return;
  $("share-name").textContent = sh.share_name;
  const live = sh.exists || sh.demo_mode;
  $("share-sub").textContent = `Recipient ${esc(sh.recipient)} · pinned to live Delta versions`;
  let rows = `<tr><th>Object</th><th>Contents</th><th>State</th></tr>`;
  sh.objects.forEach((o) => {
    const badge = o.state === "SHARED" ? `<span class="pill g">SHARED</span>` : `<span class="pill dk">STAGED</span>`;
    const ver = o.delta_version != null ? `<div class="ver">Δ v${o.delta_version}</div>` : "";
    rows += `<tr><td class="mono">${esc(o.alias)}${ver}</td><td>${esc(o.contents)}</td><td>${badge}</td></tr>`;
  });
  $("share-tbl").innerHTML = rows;
  const note = $("share-note");
  note.className = "share-note"; note.textContent = sh.note;
}

function renderBackend(be) {
  const L = be.links || {};
  const link = (href, label) => href ? `<a href="${esc(href)}" target="_blank" rel="noopener">${esc(label)}</a>` : "";
  $("backend").innerHTML =
    link(L.approval_table, "Approval chain (state machine)") +
    link(L.sar_filing, "SAR filing facts") +
    link(L.decision_trace, "Decision trace (ledger spans)") +
    link(L.share, "Delta Share to the OCC") +
    link(L.model_card, "Model card") +
    link(L.schema, "Unity Catalog schema");
}

boot();
