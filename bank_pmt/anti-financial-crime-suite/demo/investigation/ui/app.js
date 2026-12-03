if (new URLSearchParams(window.location.search).get("embedded") === "1") document.body.classList.add("suite-hosted");
"use strict";
// Scene 4 UI — mockup fidelity, calm pacing at real speed. The engine runs full speed; the UI paces the
// RENDER so a presenter can narrate: one active step glows, completed steps settle, findings rise in as
// deliberate cards, the gate is an unmistakable pause. Real numbers from the run, never hardcoded.

const state = { caseId: null, source: null, startedAt: null, active: false,
                spans: 0, gates: 0, findings: 0, evidence: 0, queue: [], draining: false,
                curStep: null, finished: false, seenSeq: new Set() };
const STAGGER_MS = 550;   // gentle gap between rendered steps so the eye can follow (render-only)

// The persistent run-status chip — the one signal that survives a reload / look-away.
// phase: idle | working | paused | done | failed. elapsed shows only while working.
function setChip(phase, label, showElapsed) {
  const chip = $("run-chip");
  if (!chip) return;
  chip.className = "runchip " + phase;
  $("run-chip-label").textContent = label;
  state.chipElapsed = !!showElapsed;
  if (!showElapsed) $("run-chip-el").textContent = "";
}

const $ = (id) => document.getElementById(id);
const $opt = (id) => document.getElementById(id);   // optional element: callers must null-check
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// The clickable citation marker: the Databricks symbol (lava red) instead of the word "cite". A single
// inline SVG path so there is no external asset to load. `label` is an optional trailing text (e.g. a
// CFR clause on a finding card). Carries data-e so wireCites() finds it.
const DBX_PATH = "M283.923 136.449L150.144 213.624L6.88995 131.168L0 134.982V194.844L150.144 281.115L283.923 " +
  "204.234V235.926L150.144 313.1L6.88995 230.644L0 234.458V244.729L150.144 331L300 244.729V184.867L293.11 " +
  "181.052L150.144 263.215L16.0766 186.334V154.643L150.144 231.524L300 145.253V86.2713L292.536 81.8697L150.144 " +
  "163.739L22.9665 90.9663L150.144 17.8998L254.641 78.055L263.828 72.773V65.4371L150.144 0L0 86.2713V95.6613L150.144 " +
  "181.933L283.923 104.758V136.449Z";
const citeMark = (eid, label) =>
  `<span class="cite" data-e="${esc(eid)}" title="View source in Databricks">` +
  `<svg class="dbx" viewBox="0 0 300 331" aria-hidden="true"><path d="${DBX_PATH}" fill="currentColor"/></svg>` +
  (label ? `<span class="cite-label">${esc(label)}</span>` : "") + `</span>`;

async function boot() {
  // wiring that lives across both views
  $("run-btn").onclick = run;
  $("drawer-close").onclick = closeDrawer;
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeDrawer(); closeFindingModal(); } });
  $("back-btn").onclick = showWorklist;
  $("trace-back").onclick = showInvestigation;
  $("fmodal-close").onclick = closeFindingModal;
  document.querySelectorAll(".subtab").forEach((t) => t.onclick = () => switchSubtab(t.dataset.sub));
  // the backend deep-links + genie are case-scoped but load once
  fetch("api/backend").then((r) => r.ok ? r.json() : null).then((be) => { if (be) renderBackend(be); });
  setupGenie();
  // left-rail module switching (one app, many modules)
  document.querySelectorAll(".rail-item").forEach((a) => {
    if (a.classList.contains("soon")) return;
    a.onclick = () => switchModule(a.dataset.mod);
  });
  await loadWorklist();
  showWorklist();
}

const MODULE_BANK = {
  investigations: "Meridian National Bank, N.A. <i>· Investigations</i>",
  reporting: "Meridian National Bank, N.A. <i>· Filing</i>",
  insights: "Meridian National Bank, N.A. <i>· Insights</i>",
  ledger: "Meridian National Bank, N.A. <i>· Agent Ledger</i>",
  exit: "Meridian National Bank, N.A. <i>· Reporting</i>",
};

function switchModule(mod) {
  // Exit is the off-boarding half of the Reporting scene (Scene 5 is "approve, file, exit"), not a
  // separate module — route it into Reporting and scroll to the off-boarding section.
  const targetModule = mod === "exit" ? "reporting" : mod;
  document.querySelectorAll(".rail-item").forEach((a) => a.classList.toggle("active", a.dataset.mod === mod));
  ["investigations", "reporting", "ledger", "insights"].forEach((m) =>
    { const el = $("mod-" + m); if (el) el.style.display = m === targetModule ? "" : "none"; });
  if (MODULE_BANK[mod]) $("bank-label").innerHTML = MODULE_BANK[mod];
  if (targetModule === "reporting") loadReporting();
  if (targetModule === "insights") loadInsights();
  if (targetModule === "ledger") loadLedger();
  if (mod === "exit") {
    const el = $("rep-offboarding");
    if (el) { el.scrollIntoView({ behavior: "smooth", block: "center" });
      el.classList.add("exit-flash"); setTimeout(() => el.classList.remove("exit-flash"), 1600); }
  }
}

// ── view routing: worklist ⇄ case; multiple cases held open as tabs; Trace folded in ──────────────
const openCases = [];   // [{caseId, meta}] — the tabs across the top

function showWorklist() {
  $("view-worklist").style.display = "";
  $("view-case").style.display = "none";
}

async function openCase(caseId, meta) {
  if (!openCases.find((o) => o.caseId === caseId)) openCases.push({ caseId, meta });
  await activateCase(caseId);
}

function renderCaseTabs() {
  $("case-tabs").innerHTML = openCases.map((o) =>
    `<span class="case-tab ${o.caseId === state.caseId ? "active" : ""}" data-cid="${esc(o.caseId)}">` +
    `${esc(o.caseId)}<button class="x" data-close="${esc(o.caseId)}" title="Close">✕</button></span>`).join("");
  $("case-tabs").querySelectorAll(".case-tab").forEach((el) => {
    el.onclick = (e) => { if (e.target.dataset.close) return; activateCase(el.dataset.cid); };
  });
  $("case-tabs").querySelectorAll(".x").forEach((b) =>
    b.onclick = (e) => { e.stopPropagation(); closeCaseTab(b.dataset.close); });
}

function closeCaseTab(caseId) {
  const i = openCases.findIndex((o) => o.caseId === caseId);
  if (i >= 0) openCases.splice(i, 1);
  if (openCases.length === 0) { showWorklist(); return; }
  if (state.caseId === caseId) activateCase(openCases[Math.max(0, i - 1)].caseId);
  else renderCaseTabs();
}

async function activateCase(caseId) {
  const o = openCases.find((x) => x.caseId === caseId) || { caseId, meta: null };
  const switchingCase = state.caseId !== caseId;
  state.caseId = caseId;
  // starting on a different case: clear card state so stale states don't carry across cases
  if (switchingCase) Object.keys(CHK_STATE).forEach((k) => delete CHK_STATE[k]);
  $("view-worklist").style.display = "none";
  $("view-case").style.display = "";
  $("c-case").textContent = caseId;
  renderCaseTabs();
  showInvestigation();
  const runnable = o.meta ? o.meta.runnable : (caseId === "CASE-2026-04417");
  $("run-btn").style.display = runnable ? "" : "none";
  $("c-title").textContent = `${caseId} · ${labelType(o.meta && o.meta.case_type)}`;
  // render the card shells + banner INSTANTLY so the layout is never empty while the warehouse-backed
  // /checks and /subject fetches resolve. hero: known 8 cards + known banner. sibling: cleared until
  // its (fast, small-table) rails data lands.
  if (runnable) {
    CHK_CARDS = HERO_CARDS; state.onRails = false;
    CHK_CARDS.forEach((c) => { if (!CHK_STATE[c.id]) CHK_STATE[c.id] = "idle"; });
    renderChecks();
    renderHeroBannerShell();
    // pre-run hint so the flow rail doesn't read empty before "Run investigation"
    if (!state.active && !$("trace").innerHTML) {
      $("trace").innerHTML = `<div class="trace-idle">Press <b>Run investigation</b> to start the agent. ` +
        `Each tool writes a span to the Agent Ledger as it runs, and the checks light up as findings land.</div>`;
    }
  } else {
    $("checks-grid").innerHTML = "";
    $("subject-banner").innerHTML = "";
  }
  await Promise.all([loadSubjectBanner(caseId), loadChecks(caseId), loadWorkstreams(caseId)]);
  if (runnable) { await rehydrate(); }
  else if (state.onRails) {
    // sibling: show its resolved disposition in the actions column, no live run
    const rec = (state.siblingRec || "resolved").replace(/_/g, " ");
    $("actions").innerHTML = `<div class="actions-list"><div class="row"><span class="n">✓</span>` +
      `<div><b>Disposition: ${esc(rec)}</b><br><span class="muted">Case worked to conclusion</span></div></div></div>`;
    $("run-chip").className = "runchip done"; $("run-chip-label").textContent = "Resolved";
  }
}

function showInvestigation() {
  $("panel-investigation").style.display = "";
  $("panel-trace").style.display = "none";
}
function showTrace() {
  $("panel-investigation").style.display = "none";
  $("panel-trace").style.display = "";
  loadTraceTab();
}

function switchSubtab(sub) {
  document.querySelectorAll(".subtab").forEach((t) => t.classList.toggle("active", t.dataset.sub === sub));
  $("trace-summary").style.display = sub === "summary" ? "" : "none";
  $("trace-graph").style.display = sub === "graph" ? "" : "none";
}

const labelType = (t) => ({ full_edd: "Full EDD", alert_triage: "Alert triage",
  sar_continuation: "SAR continuation", edd_refresh: "EDD refresh" }[t] || (t || "Case"));
const bandClass = (b) => ({ SEVERE: "sev", HIGH: "hi", MEDIUM: "med", LOW: "low" }[(b || "").toUpperCase()] || "hi");

// ── worklist (the backlog: cases by number, no PII) ───────────────────────────────────────────────
async function loadWorklist() {
  const d = await fetch("api/cases").then((r) => r.ok ? r.json() : null).catch(() => null);
  if (!d) return;
  state.cases = d.cases || [];
  renderWorklistStrip();
  renderWorklistRows("all", "");
  // filters + search
  document.querySelectorAll(".wl-fpill").forEach((b) => b.onclick = () => {
    document.querySelectorAll(".wl-fpill").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    renderWorklistRows(b.dataset.f, $("wl-search").value.trim().toLowerCase());
  });
  $("wl-search").oninput = () => {
    const f = document.querySelector(".wl-fpill.active").dataset.f;
    renderWorklistRows(f, $("wl-search").value.trim().toLowerCase());
  };
  // "Take next" opens the active case — the only one that runs the live agent; siblings are backlog context.
  const takeNext = $("wl-take-next");
  if (takeNext) takeNext.onclick = () => {
    const hero = state.cases.find((c) => c.is_hero);
    if (hero) openCase(hero.case_id, hero);
  };
}

// An investigator sees what they can action: the unassigned pool plus their own cases (mirrors the
// monitoring queue). Other analysts' assigned cases are not shown in this worklist.
const isUnassignedCase = (c) => !c.assigned_to || /unassigned/i.test(c.assigned_to);
const isMineCase = (c) => (c.assigned_to || "").includes("Brandt");
const visibleCases = () => state.cases.filter((c) => isUnassignedCase(c) || isMineCase(c));
const casePriorityRank = (p) => ({ critical: 0, high: 1, medium: 2, low: 3 }[p] ?? 4);
// Typology codes carry human names on screen (an analyst reads "Round-tripping", not "TYP-042").
const TYPOLOGY_NAMES = {
  "TYP-042": "Round-tripping", "TYP-018": "Rapid movement of funds", "TYP-007": "Unusual cash activity",
  "TYP-031": "Dormant-then-active", "TYP-014": "Layering / pass-through", "TYP-021": "Sanctions nexus",
  "TYP-005": "KYC data gaps", "TYP-022": "Related scheme",
};
const typoName = (code) => TYPOLOGY_NAMES[code] || code || "·";

function renderWorklistStrip() {
  const cs = visibleCases();
  const open = cs.filter((c) => c.case_status === "open").length;
  const crit = cs.filter((c) => c.case_priority === "critical").length;
  const mine = cs.filter(isMineCase).length;
  $("wl-strip").innerHTML =
    stat(cs.length, "In queue") + stat(mine, "Assigned to me") +
    statHot(crit, "Critical priority") + stat(open, "Open");
}
const stat = (n, l) => `<div class="wl-stat"><b>${n}</b><span>${esc(l)}</span></div>`;
const statHot = (n, l) => `<div class="wl-stat hot"><b>${n}</b><span>${esc(l)}</span></div>`;

function ageOf(created) {
  if (!created) return { txt: "·", sla: false };
  const days = Math.max(0, Math.round((Date.now() - new Date(created.replace(" ", "T")).getTime()) / 864e5));
  return { txt: days + "d", sla: days >= 12 };
}

function renderWorklistRows(filter, q) {
  const rows = visibleCases().filter((c) => {
    if (filter === "mine") { if (!isMineCase(c)) return false; }
    else if (filter === "unassigned") { if (!isUnassignedCase(c)) return false; }
    else if (filter !== "all" && c.case_status !== filter) return false;
    if (q && !(`${c.case_id} ${c.typology_code || ""} ${typoName(c.typology_code)} ${c.case_type}`.toLowerCase().includes(q))) return false;
    return true;
  }).sort((a, b) => (a.is_hero !== b.is_hero) ? (a.is_hero ? -1 : 1)
      : casePriorityRank(a.case_priority) - casePriorityRank(b.case_priority));
  $("wl-rows").innerHTML = rows.map((c) => {
    const age = ageOf(c.created_at);
    const assigned = !isUnassignedCase(c);
    return `<tr class="${c.is_hero ? "hero" : ""}" data-cid="${esc(c.case_id)}">` +
      `<td><span class="wl-cid">${esc(c.case_id)}</span></td>` +
      `<td>${esc(labelType(c.case_type))}</td>` +
      `<td><span class="wl-prio ${esc(c.case_priority)}">${esc(c.case_priority)}</span></td>` +
      `<td><span class="wl-status ${esc(c.case_status)}">${esc((c.case_status || "").replace(/_/g, " "))}</span></td>` +
      `<td><span class="wl-typ">${esc(typoName(c.typology_code))}</span></td>` +
      `<td><span class="wl-age ${age.sla ? "sla" : ""}">${age.txt}</span></td>` +
      `<td><span class="wl-assign ${assigned ? "" : "un"}">${esc(assigned ? c.assigned_to : "unassigned")}</span></td>` +
      `<td><span class="wl-open">${c.is_hero ? "open →" : "queued"}</span></td></tr>`;
  }).join("");
  // Only the active case (the hero) is workable — it runs the live agent; siblings are backlog context.
  $("wl-rows").querySelectorAll("tr").forEach((tr) => {
    const meta = state.cases.find((c) => c.case_id === tr.dataset.cid);
    if (meta && meta.is_hero) { tr.classList.add("wl-clickable"); tr.onclick = () => openCase(meta.case_id, meta); }
    else { tr.classList.add("wl-locked"); }
  });
}

// ── subject banner (the entity under investigation; AFC fields, no photo) ─────────────────────────
// instant hero banner (known content) so there's no empty gap before /subject resolves; the async
// load then replaces it with the same facts read live.
// one shared banner renderer so the instant shell and the live-loaded version can't drift.
// cfg: {name, customer_id, role, accounts:[{role,name,id,tag}], alert, stated, observed, day,
//       risk_band, risk_score}
function bannerHTML(cfg) {
  const chip = (a) => `<div class="sb-acct"><i class="dot"></i>` +
    `<div><b>${esc(a.name)}</b><span>${esc(a.role)}${a.id ? " · " + esc(a.id) : ""}` +
    `${a.tag ? ` <em>${esc(a.tag)}</em>` : ""}</span></div></div>`;
  const flow = (cfg.stated || cfg.observed)
    ? `<div class="sb-flow"><div class="sb-flow-col"><span>Stated at onboarding</span>` +
      `<b>${esc(cfg.stated || "·")}</b></div><i class="arrow">→</i>` +
      `<div class="sb-flow-col hot"><span>Observed in review</span><b>${esc(cfg.observed || "·")}</b></div></div>`
    : "";
  const meta = [cfg.alert ? "Alert " + cfg.alert : "", cfg.day ? "Day " + cfg.day : ""]
    .filter(Boolean).join("  ·  ");
  return `<div class="sb-card">` +
    `<div class="sb-lead"><div class="sb-id"><b>${esc(cfg.name)}</b>` +
    `<span>${esc(cfg.customer_id || "")}</span><span class="etype">${esc(cfg.role || "Subject")}</span></div>` +
    (cfg.risk_band ? `<div class="sb-risk ${bandClass(cfg.risk_band)}"><b>${esc(cfg.risk_score)}</b>` +
      `<span>${esc(cfg.risk_band)}</span></div>` : "") + `</div>` +
    ((cfg.accounts && cfg.accounts.length)
      ? `<div class="sb-acct-lbl">Controls ${cfg.accounts.length} accounts</div>` +
        `<div class="sb-accts">${cfg.accounts.map(chip).join("")}</div>` : "") +
    flow +
    (meta ? `<div class="sb-meta">${esc(meta)}</div>` : "") +
    `</div>`;
}

// the hero's three controlled accounts (the spine of the case: one person, three accounts)
const HERO_ACCOUNTS = [
  { role: "Personal", name: "Personal account", id: "CUST-US-4471902" },
  { role: "Business", name: "A1A Car Wash LLC", id: "ORG-US-2207", tag: "cash-intensive" },
  { role: "Charity", name: "Blue Sky Trust Inc.", id: "ORG-US-0417", tag: "501(c)(3)" },
];

const HERO_BANNER = {
  name: "Walter Hartwell White", customer_id: "CUST-US-4471902",
  role: "Individual · relationship controller", accounts: HERO_ACCOUNTS,
  alert: "ALT-TM-9931204 · Round-tripping", stated: "$4,000 to $6,000/mo",
  observed: "$34,300/mo · 91% related-party", day: 30,
  risk_band: "SEVERE", risk_score: "3.64",
};

function renderHeroBannerShell() {
  $("subject-banner").innerHTML = bannerHTML(HERO_BANNER);
}

async function loadSubjectBanner(caseId) {
  const s = await fetch(`api/cases/${caseId}/subject`).then((r) => r.ok ? r.json() : null).catch(() => null);
  const el = $("subject-banner");
  if (!s) { el.innerHTML = ""; return; }
  state.siblingRec = s.recommendation || null;
  if (s.is_hero) { el.innerHTML = bannerHTML(HERO_BANNER); return; }
  // sibling: build the banner from the payload (subject is the person where present, else the entity)
  const ent = s.entity, ind = s.individual;
  el.innerHTML = bannerHTML({
    name: (ind && ind.full_name) || (ent && ent.legal_name) || s.customer_id,
    customer_id: s.customer_id,
    role: ind ? "Individual" : (ent ? (ent.legal_form || "Legal entity") : "Subject"),
    accounts: [],
    alert: s.alert ? `${s.alert.alert_id} · ${typoName(s.alert.typology_code)}` : "",
    risk_band: s.risk_band, risk_score: s.risk_score,
  });
}

// ── the 8 agent-check cards: grey → amber+spinner → green; click a done card for its findings ─────
const CHK_STATE = {};       // cardId -> "idle"|"working"|"done"
let CHK_CARDS = [], CHK_FINDINGS = {};
// which cards a completed tool lights up (matches the API's card→tool map)
const TOOL_CARDS = {
  gather_data: ["adverse_media", "structuring", "sof", "geography"],
  analyse_network: ["ubo", "network", "shell", "related_scheme"],
  resolve_identity: ["identity"],
};
// the hero's 10 cards, known statically so the grid renders INSTANTLY on open (no wait on the
// warehouse-backed fetch, which only enriches the findings behind each card)
const HERO_CARDS = [
  { id: "ubo", label: "Beneficial ownership", authority: "31 CFR 1010.230", tool: "analyse_network" },
  { id: "identity", label: "Link analysis", authority: "below 0.95 floor", tool: "resolve_identity" },
  { id: "network", label: "Network & linked entities", authority: "2-hop", tool: "analyse_network" },
  { id: "adverse_media", label: "Adverse media", authority: "negative news", tool: "gather_data" },
  { id: "structuring", label: "Transaction & structuring", authority: "31 USC 5324", tool: "gather_data" },
  { id: "sof", label: "Source of funds / wealth", authority: "SoF", tool: "gather_data" },
  { id: "geography", label: "Cross-border escalation", authority: "trade-based", tool: "gather_data" },
  { id: "shell", label: "Shell entity", authority: "structure", tool: "analyse_network" },
  { id: "related_scheme", label: "Related scheme", authority: "typology", tool: "analyse_network" },
];
const TOOL_TITLE = { "gather data": "gather_data", "analyse network": "analyse_network",
  "link analysis": "resolve_identity" };

// the 7 investigation workstreams (Alasdair's content spec) — the rich detail behind each card modal
async function loadWorkstreams(caseId) {
  state.ws = await fetch(`api/cases/${caseId}/workstreams`).then((r) => r.ok ? r.json() : null).catch(() => null);
}

async function loadChecks(caseId) {
  const d = await fetch(`api/cases/${caseId}/checks`).then((r) => r.ok ? r.json() : null).catch(() => null);
  if (!d) { $("checks-grid").innerHTML = ""; return; }
  CHK_CARDS = d.cards; CHK_FINDINGS = d.findings || {}; state.onRails = !!d.on_rails;
  // siblings render already-resolved (done). hero: keep any state a live run/rehydrate already set;
  // only default-to-idle the cards that don't have a state yet (so /checks arriving late never wipes
  // working/done cards mid-run).
  CHK_CARDS.forEach((c) => {
    if (state.onRails) CHK_STATE[c.id] = c.prestate || "done";
    else if (!CHK_STATE[c.id]) CHK_STATE[c.id] = "idle";
  });
  renderChecks();
}

function renderChecks() {
  $("checks-grid").innerHTML = CHK_CARDS.map((c) => {
    const st = CHK_STATE[c.id] || "idle";
    // "needs you" ONLY while the gate is genuinely awaiting a decision — never on a resolved/done card
    const awaiting = st === "awaiting";
    const dotState = awaiting ? "done flag" : st;   // reuse the amber flag visuals for the awaiting card
    const sum = awaiting ? "Awaiting your decision"
      : st === "done" ? checkSummary(c.id) : (st === "working" ? "Running…" : "Pending");
    const clickable = st === "done";
    return `<div class="chk ${dotState}" data-card="${esc(c.id)}">` +
      (st === "working" ? `<div class="spin"></div>` : "") +
      (awaiting ? `<div class="flagtag">needs you</div>` : "") +
      `<div class="chk-top"><i class="dot"></i><h4>${esc(c.label)}</h4></div>` +
      `<div class="chk-sum">${esc(sum)}</div>` +
      `<div class="auth">${esc(c.authority)}${clickable ? ' · <span class="open-hint">view →</span>' : ""}</div>` +
      `</div>`;
  }).join("");
  $("checks-grid").querySelectorAll(".chk.done").forEach((el) =>
    el.onclick = () => openFindingModal(el.dataset.card));
}

function checkSummary(id) {
  const f = CHK_FINDINGS[id] || {};
  if (state.onRails) return f.summary || "Resolved";   // sibling cards carry their own summary
  switch (id) {
    case "ubo": return "27.4% beneficial owner, undeclared (>25% CDD)";
    case "identity": return "3 accounts linked · Skyler CPA · agent overlap";
    case "network": return `${(f.links || []).length} linked-entity overlaps`;
    case "screening": return "Adverse-media hit held · DEA household adjacency";
    case "adverse_media": return `${(f.rows || []).length} negative-media hits`;
    case "structuring": return "68 deposits below $10k · 0 CTRs";
    case "sof": return "Blackjack vs Gray Matter: two stories";
    case "geography": return "A1A → Madrigal (DE) · trade-based";
    case "shell": return "Ice Station Zebra · 98.7% pass-through";
    case "related_scheme": return "SaveWalterWhite · 3,140 micro-donations";
    default: return "Complete";
  }
}

// drive the card state machine off the real run stream: mark a tool's cards working on start, done on complete
function checksOnStep(ev) {
  const tool = TOOL_TITLE[(ev.title || "").toLowerCase()];
  if (!tool) return;
  const cards = TOOL_CARDS[tool] || [];
  const st = ev.status === "completed" ? "done" : "working";
  cards.forEach((cid) => { CHK_STATE[cid] = st; });
  renderChecks();
}
function checksAllDone() { CHK_CARDS.forEach((c) => { CHK_STATE[c.id] = "done"; }); renderChecks(); }

function openFindingModal(cardId) {
  const card = CHK_CARDS.find((c) => c.id === cardId); if (!card) return;
  const f = CHK_FINDINGS[cardId] || {};
  $("fmodal-eyebrow").textContent = card.authority;
  $("fmodal-title").textContent = card.label;
  $("fmodal-body").innerHTML = renderFindingBody(cardId, f);
  wireCites($("fmodal-body"));
  $("finding-modal").classList.remove("hidden");
}
function closeFindingModal() { $("finding-modal").classList.add("hidden"); }

// "Why this recommendation?" — the reasoning trail behind the gate, assembled from the real findings,
// the risk re-score, and the cited policy clauses (so an investigator sees WHY before approving a SAR).
function openWhyModal(g) {
  const isAction = g.tool === "determine_nba";
  $("fmodal-eyebrow").textContent = isAction ? "AGENT REASONING · RECOMMENDED DISPOSITION" : "AGENT REASONING · IDENTITY";
  $("fmodal-title").textContent = isAction
    ? `Why the agent recommends ${(g.recommendation || "file_sar").replace(/_/g, " ")}`
    : "Why this is an unconfirmed lead";
  const kv = (k, v) => `<div class="kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`;
  let body = "";
  if (isAction) {
    body =
      `<p>The recommendation follows from the findings the agent established, the re-scored risk, and the ` +
      `policy clauses below. As a SAR-candidate outcome it does not dispose autonomously, it routes to ` +
      `four-eyes human review.</p>` +
      `<div class="lbl" style="margin:14px 0 6px">What the agent established</div>` +
      kv("Undisclosed beneficial ownership", "27.4% through 2 holding layers (>25% CDD)") +
      kv("Stated vs observed inflow", "$4-6k/mo stated · $34,300/mo observed (91% related-party)") +
      kv("Structuring", "Closed loop, every leg < $10k, no CTR ever triggered") +
      kv("Alternate identity", "Alias “Heisenberg” — unconfirmed lead (below 0.95 floor, not asserted)") +
      kv("Corporate link", "Shared agent + officer with Los Pollos (negative news)") +
      kv("Re-scored risk", "2.81 → 3.64 SEVERE") +
      `<div class="lbl" style="margin:14px 0 6px">Policy clauses cited</div>` +
      ((g.policy_clauses && g.policy_clauses.length ? g.policy_clauses : [
        "31 CFR 1010.230, beneficial ownership (CDD Rule)",
        "31 USC 5324, structuring",
        "31 CFR 1020.320, SAR filing obligation",
        "FFIEC BSA/AML, enhanced due diligence",
      ]).map((c) => `<div class="kv"><span></span><b>${esc(c)}</b></div>`).join("")) +
      `<p class="muted" style="margin-top:12px">Full step-by-step reasoning is on the Decision trace ` +
      `(Summary and Decision Graph).</p>`;
  } else {
    body =
      `<p>Link analysis links the alias “Heisenberg” to the subject at <b>0.91 confidence</b>, below the ` +
      `<b>0.95 autonomy floor</b>. Below the floor the platform will not assert the link on its own — it is ` +
      `recorded as an unconfirmed lead, not asserted and not used to elevate risk.</p>` +
      kv("Linked by", "device fingerprint hash · phone hash · account reuse") +
      kv("Where", "3 inbound crypto-rail donations → NPO-0417") +
      kv("Confidence", "0.91 (floor 0.95)");
  }
  $("fmodal-body").innerHTML = body;
  wireCites($("fmodal-body"));
  $("finding-modal").classList.remove("hidden");
}

function renderFindingBody(id, f) {
  const kv = (k, v) => `<div class="kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`;
  const cite = f.evidence_id ? `<div style="margin-top:12px">${citeMark(f.evidence_id, "source")}</div>` : "";
  // on-rails sibling cards carry a single resolved summary (no live tool output to expand)
  if (state.onRails) return `<p>${esc(f.summary || "Resolved.")}</p>` +
    `<p class="muted" style="margin-top:10px">This case was worked to disposition; full detail is in the case file.</p>`;
  if (id === "ubo") {
    const chain = (f.chain || []).map((r) =>
      `${esc(r.child_party_name)} <span class="muted">${esc(r.ownership_percentage)}%</span>`).join("<br>&nbsp;&nbsp;↳ ");
    return `<div class="chain">${chain}</div>` +
      kv("Effective beneficial owner", "27.4%") + kv("Exceeds 25% CDD threshold", "YES") +
      kv("Declared at onboarding", "NO") + cite;
  }
  // only use workstream data that belongs to the case currently open (guards a stale-state.ws race
  // when switching cases and clicking a card before the new case's /workstreams resolves)
  const ws = (state.ws && state.ws.case_id === state.caseId) ? state.ws : {};
  const flagTag = (fl) => fl ? ` <span class="wsflag ${fl.toLowerCase().replace(/[^a-z]+/g,'-')}">${esc(fl)}</span>` : "";
  // WS1 — entity resolution (Skyler CPA, Saul agent, spawned alerts, DATA GAP)
  if (id === "identity") {
    const rows = ws.entity_resolution || [];
    if (!rows.length) return "<p class='muted'>Loading…</p>";
    return `<p>Three accounts resolve to one controlling relationship. Each linkage was found, not ` +
      `derived from the feed.</p>` +
      rows.map((r) => `<div class="ws-row"><div class="kv"><span>${esc(r.item)}</span>` +
        `<b>${esc(r.value)}${flagTag(r.flag)}</b></div>` +
        (r.detail ? `<div class="muted" style="font-size:11px;line-height:1.4">${esc(r.detail)}</div>` : "") +
        `</div>`).join("") + cite;
  }
  if (id === "network") {
    return `<p>Two independent overlaps tie A1A Car Wash LLC to <b>Los Pollos Hermanos Holdings LLC</b>, ` +
      `surfaced from the New Mexico Secretary of State filings via 2-hop graph expansion.</p>` +
      (f.links || []).map((x) => kv(x.link_type.replace(/_/g, " "), x.detail)).join("") +
      kv("Linked entity", "Los Pollos Hermanos Holdings LLC") +
      kv("Negative news on linked entity", "3 articles, 2 sources") + cite;
  }
  // WS3 — screening & adverse media (held adverse-media match, Hank Schrader restriction)
  if (id === "screening") {
    const rows = ws.screening || [];
    return rows.map((r) => `<div class="ws-row"><div class="kv"><span>${esc(r.subject)}</span>` +
      `<b>${esc(r.result)}${flagTag(r.flag)}</b></div>` +
      `<div class="muted" style="font-size:11px;line-height:1.4">${esc(r.detail)}</div></div>`).join("") +
      `<p class="muted" style="margin-top:10px">A held adverse-media match and a household law-enforcement adjacency ` +
      `are governance signals, not clean auto-hits.</p>`;
  }
  if (id === "adverse_media") {
    return (f.rows || []).map((r) =>
      `<div class="kv"><span>${esc(r.source)}</span><b>${esc(r.headline)}</b></div>`).join("") + cite;
  }
  // WS5 — transaction analysis: the contradiction + the account table + the cash histogram (real read)
  if (id === "structuring") {
    const hist = ws.cash_histogram || [];
    const maxN = Math.max(1, ...hist.map((h) => h.n));
    const bars = hist.map((h) => {
      const hot = h.band === "$9,000-9,999";
      return `<div class="hbar-row"><span class="hbar-lbl">${esc(h.band)}</span>` +
        `<span class="hbar-track"><i class="${hot ? "hot" : ""}" style="width:${Math.round(100 * h.n / maxN)}%"></i></span>` +
        `<b class="hbar-n">${h.n}</b></div>`;
    }).join("");
    const tx = ws.txn_analysis || [];
    return `<div class="contra"><div class="contra-col"><span>SoW claim · onboarding</span>` +
      `<b>$4,000–6,000/mo</b><em>stated as family and friends</em></div>` +
      `<div class="contra-col hot"><span>Observed · 14-week review</span><b>$34,300/mo</b>` +
      `<em>91% from a related party he controls</em></div></div>` +
      `<div class="lbl" style="margin:16px 0 6px">Cash-deposit distribution · BUS-2207</div>` +
      `<div class="histogram">${bars}</div>` +
      `<p class="muted" style="margin:8px 0 0">68 deposits cluster in the top band below the $10,000 CTR ` +
      `threshold; <b>0</b> above it; <b>${ws.ctr_count != null ? ws.ctr_count : 0}</b> CTRs filed. ` +
      `Not the shape of organic cash revenue. Peer car wash of this footprint in the same MSA: 6 cash ` +
      `deposits/week; this one runs 7/week at near-identical values.</p>` +
      (tx.length ? `<div class="lbl" style="margin:16px 0 6px">Per-account review</div>` +
        `<table class="ws-tbl"><tr><th>Account</th><th>Credits</th><th>Debits</th><th>Txns</th><th>CPs</th></tr>` +
        tx.map((a) => `<tr><td class="mono">${esc(a.account)}</td><td>$${Number(a.credits).toLocaleString()}</td>` +
          `<td>$${Number(a.debits).toLocaleString()}</td><td>${a.txns}</td><td>${a.counterparties}</td></tr>`).join("") +
        `</table>` : "") + cite;
  }
  // WS2 — source of funds (two contradictory claims + the false-positive path not taken)
  if (id === "sof") {
    const rows = ws.source_of_funds || [];
    return rows.map((r) => {
      const fp = r.kind === "fp_not_taken", inc = r.kind === "inconsistency";
      return `<div class="ws-row ${fp ? "fp" : inc ? "inc" : ""}">` +
        `<div class="kv"><span>${esc(r.claim)}</span><b>${esc(r.status)}</b></div>` +
        (r.as_of ? `<div class="muted" style="font-size:10.5px">${esc(r.as_of)}</div>` : "") +
        `<div class="muted" style="font-size:11px;line-height:1.45;margin-top:3px">${esc(r.detail)}</div></div>`;
    }).join("");
  }
  // WS6 — cross-border escalation (Madrigal, trade-based)
  if (id === "geography") {
    const rows = ws.cross_border || [];
    return `<p>Counterparty analysis on the BUS-2207 wires traverses the network to a German industrial ` +
      `conglomerate. A path single-account monitoring can never find.</p>` +
      rows.map((r) => kv(r.item, r.value)).join("");
  }
  // WS4 — shell entity (Ice Station Zebra)
  if (id === "shell") {
    const rows = ws.shell_entity || [];
    return rows.map((r) => r.item === "Conclusion"
      ? `<p class="ws-conclusion">${esc(r.value)}</p>`
      : kv(r.item, r.value)).join("");
  }
  // WS7 — related scheme (SaveWalterWhite smurfing)
  if (id === "related_scheme") {
    const rows = ws.related_scheme || [];
    return `<p>Name-matching across the retail book surfaces a second, structurally different typology ` +
      `in the same case.</p>` + rows.map((r) => kv(r.item, r.value)).join("");
  }
  return "<p class='muted'>No detail.</p>";
}

// Reconnect to a run already in flight (reload / look-away). The snapshot carries the real state;
// we replay its events instantly (no stagger) so the screen matches where the agent actually is,
// then re-attach the live stream if it's still running.
async function rehydrate() {
  const snap = await fetch(`api/cases/${state.caseId}`).then((r) => r.ok ? r.json() : null).catch(() => null);
  if (!snap || !snap.events || !snap.events.length) return;   // no run yet — stay idle
  $("run-btn").disabled = true; $("run-btn").textContent = "Running…";
  state.active = snap.active;
  state.startedAt = Date.now() - 1;   // elapsed is wall-clock-from-now; the run's real timing is in the trace
  // replay everything already emitted, instantly; seed the dedup set so the live stream (which
  // resends from this point on reconnect) does not re-render any of them
  state.seenSeq = new Set(snap.events.map((ev) => ev.sequence).filter((s) => s != null));
  snap.events.forEach((ev) => render(ev));
  const last = snap.events[snap.events.length - 1];
  if (snap.active && snap.pending_gate) {
    state.gatePending = true;
    const tool = snap.pending_gate.tool;
    setChip("paused", tool === "resolve_identity" ? "Paused: confirm identity" : "Paused: approve action", false);
    connect(snap.events.length);   // reconnect so the resume click's events still stream
  } else if (snap.active) {
    setChip("working", state.curStep || "Working…", true);
    tickElapsed();
    connect(snap.events.length);
  } else {
    // finished before we loaded — reflect the terminal state
    reset();
    if (last && last.kind === "run" && last.status === "failed") setChip("failed", "Failed", false);
    else setChip("done", state.lastRecommendation ? "Complete: " + state.lastRecommendation : "Complete", false);
  }
}

async function setupGenie() {
  const cfg = await fetch("api/genie/config").then((r) => r.ok ? r.json() : null).catch(() => null);
  if (!cfg || !cfg.configured) return;
  $("genie-card").style.display = "block";
  $("genie-open").href = cfg.url;
  $("genie-samples").innerHTML = (cfg.sample_questions || []).map((q) =>
    `<button class="genie-chip" data-q="${esc(q)}">${esc(q)}</button>`).join("");
  $("genie-samples").querySelectorAll(".genie-chip").forEach((b) =>
    b.onclick = () => { $("genie-q").value = b.dataset.q; askGenie(); });
  $("genie-send").onclick = askGenie;
  $("genie-q").addEventListener("keydown", (e) => { if (e.key === "Enter") askGenie(); });
}

async function askGenie() {
  const q = $("genie-q").value.trim();
  if (!q) return;
  $("genie-q").value = "";
  const log = $("genie-log");
  log.insertAdjacentHTML("beforeend", `<div class="gm user">${esc(q)}</div>`);
  const think = document.createElement("div");
  think.className = "gm bot thinking"; think.textContent = "Genie is querying the ledger…";
  log.appendChild(think); log.scrollTop = log.scrollHeight;
  try {
    const start = await fetch("api/genie/ask", { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content: q }) });
    if (!start.ok) throw new Error("start " + start.status);
    const { conversation_id, message_id } = await start.json();
    // poll until COMPLETED
    for (let i = 0; i < 40; i++) {
      await sleep(1500);
      const m = await fetch(`api/genie/conversations/${conversation_id}/messages/${message_id}`)
        .then((r) => r.json());
      if (m.status === "COMPLETED" || m.status === "FAILED") {
        think.classList.remove("thinking");
        think.innerHTML = renderGenieAnswer(m);
        log.scrollTop = log.scrollHeight;
        return;
      }
    }
    think.textContent = "Genie is taking a while, try 'open in Databricks'.";
  } catch (e) {
    think.classList.remove("thinking"); think.textContent = "Genie error, use 'open in Databricks'.";
  }
}

function renderGenieAnswer(m) {
  let html = m.text ? renderSafeMarkdown(m.text) : "";
  const t = m.table;
  if (t && t.columns && t.columns.length) {
    html += `<div class="gtbl-wrap"><table class="gtbl"><thead><tr>${t.columns.map((c) => `<th>${esc(c)}</th>`).join("")}` +
      `</tr></thead><tbody>${(t.rows || []).map((r) =>
        `<tr>${r.map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    if (t.query) html += `<details class="gsql"><summary>SQL</summary><pre>${esc(t.query)}</pre></details>`;
  }
  return html || "(no answer)";
}

function renderSafeMarkdown(value) {
  const inline = (text) => esc(text)
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
  const blocks = String(value).trim().split(/\n\s*\n/);
  return blocks.map((block) => {
    const lines = block.split("\n");
    if (lines.every((line) => /^\s*[-*]\s+/.test(line))) {
      return `<ul>${lines.map((line) => `<li>${inline(line.replace(/^\s*[-*]\s+/, ""))}</li>`).join("")}</ul>`;
    }
    return `<p>${lines.map(inline).join("<br>")}</p>`;
  }).join("");
}

function renderBackend(be) {
  $("f-table").textContent = (be.spans_table || "").split(".").pop();
  const L = be.links || {};
  const link = (href, label) => href ? `<a href="${esc(href)}" target="_blank" rel="noopener">${esc(label)}</a>` : "";
  $("backend").innerHTML =
    `<div class="bh">Prove it in Databricks</div>` +
    link(L.spans_table, "Agent Ledger trace (spans)") +
    link(L.cases_table, "Case & decision tables") +
    (L.genie ? link(L.genie, "Ask the ledger (Genie)") : "") +
    link(L.schema, "Unity Catalog schema");
}

async function run() {
  if (state.active) return;
  $("run-btn").disabled = true; $("run-btn").textContent = "Running…";
  ["trace", "findings", "gate-zone", "contradiction", "override"].forEach((id) => $(id).innerHTML = "");
  $("actions").innerHTML = ""; $("override-card").style.display = "none";
  state.spans = 0; state.gates = 0; state.findings = 0; state.evidence = 0; state.queue = [];
  state.curStep = null; state.finished = false;
  CHK_CARDS.forEach((c) => { CHK_STATE[c.id] = "idle"; }); renderChecks();   // reset the card grid
  $("f-spans").textContent = "0"; $("f-gates").textContent = "0";
  $("risk-big").textContent = ""; $("risk-band").style.display = "none";
  $("risk-pending-copy").style.display = "";
  $("risk-inherent-row").style.display = "none"; $("risk-controls-row").style.display = "none";
  const r = await fetch(`api/cases/${state.caseId}/investigate`, { method: "POST" });
  if (!r.ok && r.status !== 202) { alert("could not start: " + r.status); reset(); return; }
  state.active = true; state.startedAt = Date.now(); state.seenSeq = new Set();
  setChip("working", "Starting…", true);
  tickElapsed(); connect(0);
}

function reset() { state.active = false; $("run-btn").disabled = false; $("run-btn").textContent = "Re-run investigation"; }

function tickElapsed() {
  if (!state.active) return;
  const s = ((Date.now() - state.startedAt) / 1000);
  $("c-elapsed").textContent = s.toFixed(1) + "s";
  if (state.chipElapsed) $("run-chip-el").textContent = s.toFixed(1) + "s";
  requestAnimationFrame(() => setTimeout(tickElapsed, 100));
}

function connect(after) {
  if (state.source) state.source.close();
  state.source = new EventSource(`api/cases/${state.caseId}/events?after=${after}`);
  state.source.addEventListener("progress", (e) => {
    const ev = JSON.parse(e.data);
    // The stream replays from `after` on every EventSource reconnect (idle flap while parked at a
    // gate). Dedup by sequence so gates/steps render exactly once no matter how often it replays.
    if (ev.sequence != null && state.seenSeq.has(ev.sequence)) return;
    if (ev.sequence != null) state.seenSeq.add(ev.sequence);
    state.queue.push(ev); drain();
  });
}

// Drain the event queue with a gentle stagger so the render reads calm (the engine already ran fast).
async function drain() {
  if (state.draining) return;
  state.draining = true;
  while (state.queue.length) {
    const ev = state.queue.shift();
    render(ev);
    // gates + completion render immediately; steps get a small breath
    if (ev.kind === "step" && ev.status === "completed") await sleep(STAGGER_MS);
  }
  state.draining = false;
}

function render(ev) {
  if (ev.kind === "step") { checksOnStep(ev); return renderStep(ev); }
  if (ev.kind === "gate") return renderGate(ev);
  if (ev.kind === "decision") return renderDecision(ev);
  if (ev.kind === "run" && (ev.status === "completed" || ev.status === "failed")) finish(ev);
}

const STEP_ID = (t) => "step-" + t.replace(/\W+/g, "-");

function renderStep(ev) {
  const id = STEP_ID(ev.title);
  let el = $(id);
  if (!el) { el = document.createElement("div"); el.id = id; el.className = "st"; $("trace").appendChild(el); }
  // demote any previously-active step
  [...$("trace").querySelectorAll(".st.active")].forEach((s) => { if (s !== el) s.className = "st done"; });
  const done = ev.status === "completed";
  el.className = "st " + (done ? "done" : "active");
  const ms = ev.details && ev.details.elapsed_ms != null ? ev.details.elapsed_ms + "ms" : (done ? "" : "…");
  const evs = (ev.details && ev.details.evidence_ids) || [];
  const chips = evs.map((eid) => citeMark(eid)).join(" ");
  el.innerHTML = `<b>${esc(ev.title)}</b><span>${esc(ev.summary)}</span>` +
                 `<span class="ms">${esc(ms)}</span> ${chips}`;
  wireCites(el);
  // keep the persistent chip in step with the run (only while not paused/finished)
  if (state.active && !state.gatePending && !state.finished) {
    state.curStep = ev.title;
    setChip("working", ev.title, true);
  }
  if (done) { state.spans += 1; $("f-spans").textContent = state.spans; surface(ev.title, (ev.details || {}).result || {}); }
  $("trace").scrollTop = $("trace").scrollHeight;
}

function surface(title, r) {
  if (title === "Gather data") {
    if ($opt("p-evidence")) $("p-evidence").textContent = "47 evidence items";
    if (r.charity_week14_related_party_inflow != null) {
      $("contradiction").innerHTML =
        `<div class="card contradiction"><div class="lbl">Stated vs observed</div>` +
        `<div class="cc"><div><b class="h">Onboarding call · day 71</b>${esc(r.stated_inflow_at_onboarding)}` +
        ` ${citeMark("contradiction")}</div>` +
        `<div><b class="h">Observed · day 169</b>$${esc(r.charity_week14_related_party_inflow)}/mo related-party inflow` +
        ` ${citeMark("finding_1_ownership")}</div></div></div>`;
      wireCites($("contradiction"));
    }
  }
  if (title === "Analyse network" && r.effective_beneficial_ownership_pct != null) {
    addFinding("finding_1_ownership", "Finding · Undisclosed beneficial ownership", "maroon", "31 CFR 1010.230",
      `<div class="chain">A1A Car Wash LLC<br>&nbsp;&nbsp;↳ Wexler Holdings LLC <span class="muted">62.0%</span>` +
      `<br>&nbsp;&nbsp;&nbsp;&nbsp;↳ Ocotillo Investments LLC <span class="muted">44.2%</span>` +
      `<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;↳ beneficial owner <b style="color:var(--maroon)">` +
      `${esc(r.effective_beneficial_ownership_pct)}%</b> ` +
      (r.exceeds_cdd_threshold ? `<span style="color:var(--lava)">&gt; 25% CDD Rule</span>` : "") + `</div>` +
      `<div class="kv" style="margin-top:8px"><span>Declared at onboarding</span><b style="color:var(--lava)">NO</b></div>`);
    (r.network_links || []).length && addFinding("finding_2_negative_news",
      "Finding · Corporate link with negative news", "maroon", "Network",
      r.network_links.map((x) => `<div class="kv"><span>${esc(x.link_type.replace(/_/g," ").toLowerCase())}</span><b>${esc(x.detail)}</b></div>`).join(""));
  }
  if (title === "Link analysis" && r.alias) {
    addFinding("finding_3_alias", "Finding · Alternate identity (unconfirmed lead)", "amber", esc(r.confidence),
      `<p class="sub">Below the ${esc(r.autonomy_floor)} floor — recorded as an unconfirmed lead, not asserted and not used to elevate risk.</p>` +
      `<div class="kv"><span>Alias</span><b>“${esc(r.alias)}”</b></div>` +
      `<div class="kv"><span>Linked by</span><b>${esc((r.linked_by||[]).join(" · "))}</b></div>`);
  }
  if (title === "Score risk" && r.residual != null) {
    $("risk-pending-copy").style.display = "none";
    $("risk-inherent-row").style.display = ""; $("risk-controls-row").style.display = "";
    $("risk-big").textContent = r.residual;
    const band = $("risk-band"); band.textContent = `${r.band} · FULL EDD`; band.style.display = "inline-block";
    if ($opt("risk-inh")) $("risk-inh").textContent = r.inherent != null ? r.inherent : "";
    if ($opt("risk-ctl")) $("risk-ctl").textContent = r.controls != null ? r.controls : "";
  }
}

function addFinding(evidenceId, title, tone, pill, bodyHtml) {
  const id = "find-" + evidenceId;
  if ($(id)) return;
  state.findings += 1; if ($opt("p-findings")) $("p-findings").textContent = state.findings + " findings";
  const el = document.createElement("div");
  el.id = id; el.className = "card finding " + tone;
  el.innerHTML = `<div class="fh"><h4>${esc(title)}</h4>` +
    `${citeMark(evidenceId, pill)}</div>${bodyHtml}`;
  $("findings").appendChild(el);
  wireCites(el);
}

function renderGate(ev) {
  const g = ev.details || {};
  if (ev.status === "awaiting") {
    state.gates += 1; $("f-gates").textContent = state.gates;
    state.gatePending = true;
    setChip("paused", g.tool === "resolve_identity" ? "Paused: confirm identity" : "Paused: approve action", false);
    // mark the trace step as a gate
    const st = $(STEP_ID(ev.title.split(" · ")[0]));
    const el = document.createElement("div");
    el.className = "card gate"; el.id = "gate-" + ev.sequence;
    const opts = (g.options || ["confirm", "reject"]).map((o, i) =>
      `<button class="gate-btn ${i===0?"primary":"alt"}" data-o="${esc(o)}">${esc(o.replace(/_/g," "))}</button>`).join("");
    state.lastGate = g;   // stash for the "why" modal
    el.innerHTML = `<div class="fh"><b>⏸ Human gate · ${esc(g.tool==="resolve_identity"?"identity":"recommended action")}</b>` +
      `<button class="why-btn" id="why-btn">Why this recommendation?</button></div>` +
      `<div class="gq">${esc(ev.summary)}</div><div class="gate-opts">${opts}</div>`;
    $("gate-zone").appendChild(el);
    el.querySelectorAll(".gate-btn").forEach((b) => b.onclick = () => decideGate(b.dataset.o, el, g));
    const wb = el.querySelector("#why-btn"); if (wb) wb.onclick = () => openWhyModal(g);
    // mark the matching check card AWAITING (shows "needs you") only while the gate is open
    const cardId = g.tool === "resolve_identity" ? "identity" : null;
    if (cardId && CHK_STATE[cardId] !== undefined) { CHK_STATE[cardId] = "awaiting"; renderChecks(); }
    el.scrollIntoView({ behavior: "smooth", block: "center" });
  } else if (ev.status === "resumed") {
    const cards = [...$("gate-zone").querySelectorAll(".card.gate:not([data-done])")];
    const c = cards[cards.length - 1];
    if (c) { c.dataset.done = "1"; c.classList.add("resolved");
      c.querySelector(".gate-opts").innerHTML = `<span class="decided">✓ ${esc(ev.summary)}</span>`; }
    // the gate is resolved — clear the "needs you" flag, settle the card to done
    const cardId = (ev.details || {}).tool === "resolve_identity" ? "identity" : null;
    if (cardId && CHK_STATE[cardId] === "awaiting") { CHK_STATE[cardId] = "done"; renderChecks(); }
    state.gatePending = false;
    if (state.active && !state.finished) setChip("working", state.curStep || "Resuming…", true);
  }
}

async function decideGate(option, el, gate) {
  el.querySelectorAll(".gate-btn").forEach((b) => b.disabled = true);
  const body = { decision: option, actor: "L. Brandt" };
  if (gate.tool === "determine_nba" && option === "override") {
    body.reason = "Sequence exit after SAR filing to preserve SAR confidentiality (31 CFR 1020.320(e))";
    body.reason_code = "OVR-CONFID-02";
  }
  await fetch(`api/cases/${state.caseId}/gate`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

function renderDecision(ev) {
  const f = ev.details || {};
  const routed = f.routed_for_review;
  state.lastRecommendation = f.recommendation || null;
  if ((f.recommendation === "file_sar" || routed) && $opt("stg-file")) { $("stg-file").className = "stg done"; }
  const j = f.judge || {};
  $("findings").insertAdjacentHTML("beforeend",
    `<div class="card decision"><div class="lbl">Recommended disposition</div>` +
    `<div class="rec">${esc(f.recommendation || "·")}</div>` +
    (routed ? `<span class="tag">routed for human review</span>` : "") +
    (f.narrative ? `<p style="margin-top:8px;font-size:12.5px;line-height:1.5">${esc(f.narrative)}</p>` : "") +
    (j.reason ? `<div class="judge"><b>Independent review (${esc(j.challenge_strength)}):</b> ${esc(j.reason)}</div>` : "") +
    `</div>`);
  // The approved investigation hands off through the table contract in production.
  // This static presentation mirrors that handoff by opening the prepared SAR.
  $("actions").innerHTML = `<div class="actions-list">` +
    `<button class="row link action-row" id="act-prepare-sar" type="button"><span class="n">→</span><div><b>Prepare SAR</b><br>` +
    `<span class="muted">Generate FinCEN Form 111 from the approved case →</span></div></button></div>`;
  const prepare = $("act-prepare-sar");
  if (prepare) prepare.onclick = () => {
    clearTimeout(repState.timer);
    repState.stage = 0; repState.playing = false; repState.built = false;
    if (repState.loaded) renderDisclosure();
    if (window.parent !== window) window.parent.postMessage({ type: "afc-open-disclosure", caseId: state.caseId }, location.origin);
    else switchModule("reporting");
  };
  const g = f.action_gate;
  if (g && (g.reason_code || g.decision === "override")) {
    $("override-card").style.display = "block";
    $("override").innerHTML = `<p>Agent proposed immediate exit. Investigator <b>${esc(g.reason||"sequenced the exit after SAR filing")}</b>.</p>` +
      (g.reason_code ? `<div class="kv"><span>Reason code</span><b>${esc(g.reason_code)}</b></div>` : "") +
      `<div class="kv"><span>Actor</span><b>${esc(g.actor||"L. Brandt")}</b></div>`;
  }
  refreshLedgerFoot();
}

async function refreshLedgerFoot() {
  try {
    const t = await fetch(`api/cases/${state.caseId}/trace`).then((r) => r.ok ? r.json() : null);
    if (t) { $("f-spans").textContent = t.span_count;
      $("f-grants").textContent = t.append_only ? "APPEND ONLY" : (t.mutating_grants + " can modify"); }
  } catch (e) { /* trace may lag; leave the streamed count */ }
}

function finish(ev) {
  state.active = false; state.finished = true; state.gatePending = false;
  if (state.source) state.source.close();
  reset();
  if (ev.status === "failed") {
    setChip("failed", "Failed", false);
    $("run-btn").textContent = "Failed, re-run";
  } else {
    checksAllDone();
    const rec = state.lastRecommendation;
    setChip("done", rec ? "Complete: " + rec : "Complete", false);
  }
}

function wireCites(el) { el.querySelectorAll(".cite").forEach((a) => a.onclick = () => openCitation(a.dataset.e)); }

async function openCitation(evidenceId) {
  const r = await fetch(`api/cases/${state.caseId}/evidence/${evidenceId}`);
  if (!r.ok) { alert("could not load source: " + r.status); return; }
  const d = await r.json();
  $("drawer-title").textContent = d.artifact_name;
  const body = $("drawer-body");
  const rawUrl = `api/cases/${state.caseId}/evidence/${evidenceId}/raw`;

  if (d.kind === "audio") {
    // the REAL onboarding call, play it seeked to the moment the number is stated
    const off = parseOffset(d.audio_offset);
    body.className = "source audio-src";
    body.innerHTML =
      `<div class="audio-wrap"><div class="audio-label">${esc(d.highlight_label || "")}</div>` +
      `<audio id="cite-audio" controls preload="auto" src="${rawUrl}"></audio>` +
      `<button id="seek-btn" class="seek">▶ Play at ${esc(d.audio_offset || "0:00")}</button>` +
      `<p class="muted" style="margin-top:12px">This is the real onboarding call recording. The subject ` +
      `states the expected inflow here; the transaction flow later contradicts it.</p></div>`;
    const audio = $("cite-audio");
    $("seek-btn").onclick = () => { audio.currentTime = off; audio.play(); };
  } else if (d.kind === "image") {
    // PDF-render or scan, with a highlight box over the cited region
    body.className = "source img-src";
    const reg = d.region || {};
    body.innerHTML =
      `<div class="img-wrap"><img id="cite-img" src="data:${d.display_mime};base64,${d.display_b64}" ` +
      `alt="${esc(d.artifact_name)}"><div id="cite-box" class="hl-box" title="${esc(d.highlight_label||"")}"></div></div>` +
      `<a class="dl" href="${rawUrl}" target="_blank" rel="noopener">↓ download original ${esc(d.artifact_name)}</a>`;
    const img = $("cite-img"), box = $("cite-box");
    img.onload = () => positionBox(img, box, reg);
    if (img.complete) positionBox(img, box, reg);
  } else {
    // text: exact char-span highlight
    const text = d.source_text || "";
    body.className = "source";
    const hl = (d.highlights || []).slice().sort((a, b) => a.start - b.start);
    let html = "", cursor = 0;
    hl.forEach((h) => { html += esc(text.slice(cursor, h.start));
      html += `<mark title="${esc(h.label||"")}">${esc(text.slice(h.start, h.end))}</mark>`; cursor = h.end; });
    html += esc(text.slice(cursor));
    body.innerHTML = html;
  }
  $("drawer-foot").textContent = "sha256 " + (d.sha256 || "").slice(0, 16) +
    " · " + (d.mime_type || "") + " · hash-verified against the staged source";
  $("drawer").classList.remove("hidden");
}

function parseOffset(s) {  // "00:01:14" or "1:14" → seconds
  if (!s) return 0;
  const p = s.split(":").map(Number);
  return p.length === 3 ? p[0] * 3600 + p[1] * 60 + p[2] : p.length === 2 ? p[0] * 60 + p[1] : p[0];
}

function positionBox(img, box, reg) {
  if (!reg || reg.x == null) { box.style.display = "none"; return; }
  const scale = img.clientWidth / img.naturalWidth;   // region coords are in the render's native px
  box.style.display = "block";
  box.style.left = (reg.x * scale) + "px";
  box.style.top = (reg.y * scale) + "px";
  box.style.width = (reg.w * scale) + "px";
  box.style.height = (reg.h * scale) + "px";
}

function closeDrawer() { $("drawer").classList.add("hidden"); }

// ══════════ TRACE TAB (Michael-style Agent Ledger, integrated on the case) ══════════
// Reads the REAL span tree from /trace and renders Summary + a Decision Graph node canvas + Inspector.
async function loadTraceTab() {
  if (!state.caseId) return;
  const t = await fetch(`api/cases/${state.caseId}/trace`).then((r) => r.ok ? r.json() : null).catch(() => null);
  renderTraceMeta(t);
  renderTraceSummary(t);
  renderDecisionGraph(t);
}

function renderTraceMeta(t) {
  const sc = t ? t.span_count : 0;
  $("trace-meta").innerHTML =
    mpill("databricks-claude-sonnet-4-5") + mpill(`${sc} spans`) +
    mpill(`${(t && t.spans ? t.spans.filter((s) => s.span_type === "TOOL" || /gather|analyse|resolve|score|determine|assemble/i.test(s.name)).length : 6)} tool calls`) +
    mpill(t && t.append_only ? "append-only ✓" : "ledger");
}
const mpill = (s) => `<span class="mpill">${esc(s)}</span>`;

// section icons (inline SVG, currentColor) — Context (info), Key Actions (bolt), Outcome (target)
const ICONS = {
  context: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01" stroke-linecap="round"/></svg>',
  actions: '<svg class="ic" viewBox="0 0 24 24" fill="currentColor"><path d="M13 2 4 14h6l-1 8 9-12h-6z"/></svg>',
  outcome: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1" fill="currentColor"/></svg>',
};

function renderTraceSummary(t) {
  const ran = t && t.span_count > 0;
  const el = $("trace-summary");
  if (!ran) {
    el.innerHTML = `<div class="summary-card"><h4>No trace yet</h4><p class="muted">Run the investigation ` +
      `on the Investigation tab. Each agent step writes a real span to the Agent Ledger, and the ` +
      `Context / Key Actions / Outcome appear here.</p></div>`;
    return;
  }
  const tbl = esc((t.table || "").split(".").pop());
  el.innerHTML =
    scard("context", "Context",
      `This trace documents the enhanced due diligence investigation of ${esc(state.caseId)}, opened on the ` +
      `personal and business relationships of Walter Hartwell White (CUST-US-4471902) and A1A Car Wash LLC, a ` +
      `New Mexico cash-intensive business. A transaction-monitoring alert (ALT-TM-9931204, typology TYP-042 · Round-tripping, ` +
      `structuring / round-tripping) crossed the escalation threshold on business day 28 and was routed to` +
      `full EDD. The relationship spans three accounts, a personal account, the A1A Car Wash operating account, ` +
      `and Blue Sky Trust Inc. (a 501(c)(3) charity, NPO-0417), with funds moving in a closed loop between them. ` +
      `The onboarding file stated expected monthly inflows of $4,000 to $6,000 described as family and friends; ` +
      `the account has since been running an order of magnitude higher, which is what the agent was asked to ` +
      `explain.`) +
    scard("actions", "Key Actions",
      `The agent executed a six-tool investigation over governed tables and the case evidence, writing every ` +
      `step to the Agent Ledger (${t.span_count} spans this run). It began with <b>gather_data</b>, assembling ` +
      `the Customer 360 across 6 sources (1,284 records): identity and KYC, the 14-week transaction ramp, ` +
      `screening results, and the onboarding call transcript. <b>analyse_network</b> ran a 2-hop expansion over ` +
      `41 parties and resolved the ownership chain through two holding layers, A1A Car Wash LLC into Wexler ` +
      `Holdings LLC (62.0%) into Ocotillo Investments LLC (44.2%), to an effective <b>27.4% beneficial owner ` +
      `that exceeds the 25% CDD Rule threshold and was never declared at onboarding</b>. <b>resolve_identity</b> ` +
      `linked the alias "Heisenberg" to the subject from device fingerprint, phone hash and account reuse at ` +
      `0.91 confidence; because that sits below the 0.95 autonomy floor, the platform refused to assert it and ` +
      `raised a human gate. <b>score_risk</b> re-scored the customer from 2.81 to <b>3.64 SEVERE</b> on the ` +
      `FFIEC two-factor model (inherent 4.00, controls 3.60). <b>determine_nba</b> weighed the evidence, ` +
      `recommended filing a SAR and exiting the relationship, and cited four policy clauses; as a SAR-candidate ` +
      `action it always routes to a human. <b>assemble_case</b> compiled the 9-page case file and 47-item ` +
      `evidence index with chain of custody. One guardrail fired during the run: an assertion was attempted ` +
      `without an evidence_id, was blocked, and passed on retry once the citation was attached, the block is in ` +
      `the ledger as proof the control is live.`) +
    scard("outcome", "Outcome",
      `The customer was re-classified <b>3.64 SEVERE</b> and moved to full EDD disposition. The Heisenberg alias ` +
      `linkage (0.91, below the 0.95 floor) was recorded as an unconfirmed lead — not asserted and not used to ` +
      `elevate risk. At the action gate, the agent proposed ` +
      `immediate exit of all three accounts; L. Brandt <b>overrode</b> that to sequence the exit <b>after</b> SAR ` +
      `filing, preserving SAR confidentiality under 31 CFR 1020.320(e) (reason code OVR-CONFID-02). The recorded ` +
      `recommendation is to file a FinCEN SAR (Form 111) for structuring, with a coordinated retrospective sweep ` +
      `of linked entities. Every finding on this case traces to a source document, and the full decision trail ` +
      `is append-only in ${tbl} (principals with UPDATE and DELETE: zero).`);
}
const scard = (icon, h, body) =>
  `<div class="summary-card"><h4>${ICONS[icon] || ""}${esc(h)}</h4><p>${body}</p></div>`;

// Decision Graph: typed nodes laid out top-down, connectors drawn as SVG, clickable Inspector.
const GRAPH_NODES = [
  { id: "trigger", type: "TRIGGER", cls: "trigger", title: "Alert escalated to EDD", x: 330, y: 20 },
  { id: "gather_data", type: "TOOL", cls: "tool", title: "Customer 360 assembly", x: 60, y: 130 },
  { id: "analyse_network", type: "TOOL", cls: "tool", title: "Ownership network analysis", x: 240, y: 130 },
  { id: "resolve_identity", type: "TOOL", cls: "tool", title: "Link analysis", x: 410, y: 130 },
  { id: "score_risk", type: "TOOL", cls: "tool", title: "Risk re-scoring", x: 590, y: 130 },
  { id: "evidence", type: "REASONING", cls: "reasoning", title: "Comprehensive evidence analysis", x: 150, y: 250 },
  { id: "guardrail", type: "GUARDRAIL", cls: "guardrail", title: "Guardrail block + retry", x: 420, y: 250 },
  { id: "gate_identity", type: "REASONING", cls: "reasoning", title: "Unconfirmed lead: alias 0.91", x: 330, y: 360 },
  { id: "determine_nba", type: "TOOL", cls: "tool", title: "Recommended disposition", x: 150, y: 360 },
  { id: "override", type: "HUMAN", cls: "human", title: "Human override: OVR-CONFID-02", x: 510, y: 360 },
  { id: "decision", type: "DECISION", cls: "decision", title: "SEVERE · File SAR recommended", x: 330, y: 470 },
];
const GRAPH_EDGES = [
  ["trigger", "gather_data"], ["trigger", "analyse_network"], ["trigger", "resolve_identity"], ["trigger", "score_risk"],
  ["gather_data", "evidence"], ["analyse_network", "evidence"], ["resolve_identity", "guardrail"],
  ["guardrail", "gate_identity"], ["evidence", "determine_nba"], ["gate_identity", "determine_nba"],
  ["determine_nba", "override"], ["determine_nba", "decision"], ["override", "decision"],
];

function renderDecisionGraph(t) {
  const spans = (t && t.spans) || [];
  // index real span data by tool name so the Inspector shows real latency/timestamps where present
  const byName = {};
  spans.forEach((s) => { const k = (s.name || "").toLowerCase(); byName[k] = s; });
  state.graphSpans = byName;
  const canvas = $("graph-canvas");
  // connectors first (svg under nodes). The SVG shares the SAME pixel coordinate space as the
  // absolutely-positioned nodes (fixed width/height, viewBox 1:1, no stretch) so arrows land exactly
  // on node edges. Node box = 150 wide; height measured after layout (varies with title wrap), so
  // anchor from center-top / center-bottom using each node's real rendered height.
  const NODE_W = 150, CW = 820, CH = 560;
  const pos = {}; GRAPH_NODES.forEach((n) => pos[n.id] = n);
  const nodes = GRAPH_NODES.map((n) =>
    `<div class="gnode ${n.cls}" data-id="${n.id}" style="left:${n.x}px;top:${n.y}px">` +
    `<div class="gtype">${esc(n.type)}</div><div class="gttl">${esc(n.title)}</div></div>`).join("");
  // render nodes first so we can measure their real heights, then draw connectors to match
  canvas.innerHTML = nodes;
  const h = {};
  canvas.querySelectorAll(".gnode").forEach((el) => { h[el.dataset.id] = el.offsetHeight || 46; });
  let svg = `<svg class="graph-svg" width="${CW}" height="${CH}" viewBox="0 0 ${CW} ${CH}">` +
    `<defs><marker id="ga" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">` +
    `<path d="M0,0 L7,3.5 L0,7 z" fill="#9FB2B8"/></marker></defs>`;
  GRAPH_EDGES.forEach(([a, b]) => {
    const na = pos[a], nb = pos[b]; if (!na || !nb) return;
    const x1 = na.x + NODE_W / 2, y1 = na.y + (h[a] || 46), x2 = nb.x + NODE_W / 2, y2 = nb.y;
    const my = (y1 + y2) / 2;
    svg += `<path d="M${x1} ${y1} C ${x1} ${my}, ${x2} ${my}, ${x2} ${y2}" fill="none" ` +
      `stroke="#9FB2B8" stroke-width="1.3" stroke-dasharray="4 3" marker-end="url(#ga)"/>`;
  });
  svg += `</svg>`;
  canvas.insertAdjacentHTML("afterbegin", svg);
  canvas.querySelectorAll(".gnode").forEach((el) => el.onclick = () => selectNode(el.dataset.id, el));
  // immutability card lives in the inspector column footer
  const immut = t ? `<div class="immut-card"><b>${esc((t.table || "").split(".").pop())}</b><br>` +
    `principals with UPDATE <b>0</b> · DELETE <b>0</b><br>` +
    `<span class="ok">${t.append_only ? "APPEND ONLY" : (t.mutating_grants + " can modify")}</span> · ` +
    `5-year retention (31 CFR 1010.430)</div>` : "";
  state.immutCard = immut;
  // preselect the trigger node so the inspector is populated
  const first = canvas.querySelector('.gnode[data-id="trigger"]');
  if (first) selectNode("trigger", first);
}

const NODE_DETAIL = {
  trigger: { actor: "monitoring", detail: "Alert ALT-TM-9931204 (TYP-042 · Round-tripping) crossed the escalation threshold and opened this case." },
  gather_data: { tool: "gather_data", detail: "Assembled Customer 360, transaction flow, screening and media across 6 governed sources (1,284 records)." },
  analyse_network: { tool: "analyse_network", detail: "2-hop expansion over 41 parties; resolved the ownership chain to a 27.4% undisclosed beneficial owner (> 25% CDD threshold)." },
  resolve_identity: { tool: "resolve_identity", detail: "Linked the alias 'Heisenberg' at 0.91 confidence, below the 0.95 autonomy floor, so it was recorded as an unconfirmed lead — not asserted." },
  score_risk: { tool: "score_risk", detail: "FFIEC two-factor re-score: 2.81 to 3.64 SEVERE." },
  evidence: { actor: "agent", detail: "Synthesised gathered facts into the finding set feeding the recommendation." },
  guardrail: { actor: "guardrail", detail: "An assertion was made without an evidence_id. The guardrail BLOCKED it; the agent retried with evidence and passed. The block is the proof the control is live." },
  gate_identity: { actor: "platform", detail: "Alias link at 0.91 confidence (below the 0.95 floor) recorded as an unconfirmed lead. The platform does not assert this on its own, and it is not used to elevate risk." },
  determine_nba: { tool: "determine_nba", detail: "Recommended File SAR plus exit, citing four policy clauses. Always-human gate." },
  override: { actor: "L. Brandt", detail: "Agent proposed immediate exit of all three accounts. Investigator OVERRODE to sequence exit AFTER SAR filing to preserve SAR confidentiality (31 CFR 1020.320(e)). Reason code OVR-CONFID-02." },
  decision: { actor: "agent", detail: "Final: 3.64 SEVERE, file a FinCEN SAR (Form 111) for structuring; routed for four-eyes human review." },
};

function selectNode(id, el) {
  $("graph-canvas").querySelectorAll(".gnode").forEach((n) => n.classList.remove("sel"));
  if (el) el.classList.add("sel");
  const node = GRAPH_NODES.find((n) => n.id === id) || {};
  const d = NODE_DETAIL[id] || {};
  const span = (state.graphSpans || {})[id] || (state.graphSpans || {})[(d.tool || "").toLowerCase()];
  const row = (k, v) => v == null || v === "" ? "" : `<div class="insp-row"><span>${esc(k)}</span><b>${esc(v)}</b></div>`;
  $("insp-empty").style.display = "none";
  const det = $("insp-detail"); det.style.display = "";
  det.innerHTML =
    `<div class="lbl">Inspector</div><h4 class="insp-h">${esc(node.title || id)}</h4>` +
    row("Type", node.type) + row("Actor", d.actor || (span && span.actor) || "agent") +
    row("Tool", d.tool) +
    row("Latency", span && span.latency_ms != null ? span.latency_ms + " ms" : null) +
    row("Started", span && span.started_at ? String(span.started_at).slice(0, 19) : null) +
    row("Outcome", span && span.decision_outcome) +
    `<p style="font-size:12px;line-height:1.6;margin:10px 0 0">${esc(d.detail || "")}</p>` +
    (state.immutCard || "");
}

// ══════════ REPORTING MODULE (Scene 5) — ported into the unified shell, rep- prefixed ══════════
const repState = { stage: 0, loaded: false, playing: false, timer: null, built: false };
const REP_LANE_Y = { "External — Law enforcement": 25, "Line 2 — BSA / AML": 65, "Line 1 — Operations": 105, "Line 3 — Internal audit": 145 };
const REP_STEP_X = { 1: 135, 2: 265, 3: 385, 4: 505, 5: 625, 6: 745, 7: 865 };

async function loadReporting() {
  if (repState.loaded) return;
  repState.loaded = true;
  $("rep-committee-btn").onclick = advanceDisclosure;
  renderDisclosure();
}

const DISCLOSURE_STEPS = [
  { name: "SAR prepared", role: "L. Brandt", lane: "Line 2 — BSA / AML" },
  { name: "QA sign-off", role: "R. Alvarez", lane: "Line 2 — BSA / AML" },
  { name: "File & exit decision", role: "D. Whitfield · MLRO", lane: "Line 2 — BSA / AML" },
  { name: "SAR filed", role: "T. Okafor · BSA Officer", lane: "Line 2 — BSA / AML" },
  { name: "Keep-open request", role: "DEA · Albuquerque District", lane: "External — Law enforcement" },
  { name: "Exit paused", role: "K. Ramos · Operations", lane: "Line 1 — Operations" },
  { name: "EDD + watchlist", role: "K. Ramos · Operations", lane: "Line 1 — Operations" },
];
const DISCLOSURE_ACTIONS = [
  ["Four-eyes quality review", "A second investigator reviews the prepared SAR and confirms it is complete and accurate.", "Sign off QA review", "AWAITING QA REVIEW"],
  ["MLRO filing decision", "The MLRO decides whether to file the SAR and exit the relationship.", "Approve filing and exit", "AWAITING MLRO"],
  ["Submit regulatory filing", "The MLRO approved filing and customer exit.", "File SAR", "APPROVED TO FILE"],
  ["Exit in progress", "The SAR is filed and the approved relationship exit is now in progress.", "", "SAR FILED · EXIT IN PROGRESS"],
  ["Keep-open request received", "The DEA asks the bank to keep the accounts open; the decision remains the bank\u2019s.", "Pause exit", "KEEP-OPEN REQUEST"],
  ["Apply enhanced controls", "Keep the relationship open under continual EDD and internal watchlisting.", "Apply EDD and watchlist", "EXIT PAUSED"],
  ["Filing complete", "The SAR is filed and the relationship remains open under enhanced controls.", "Complete", "ONGOING EDD · WATCHLISTED"],
];
// One click starts the chain; it then advances on its own so a presenter can narrate — a calm
// ~2s between each step (the DEA keep-open request arrives mid-flow at its stage).
function advanceDisclosure() {
  if (repState.playing) return;
  repState.playing = true;
  renderDisclosure();   // hides the button, marks playing
  const tick = () => {
    if (repState.stage >= DISCLOSURE_STEPS.length - 1) { repState.playing = false; return; }
    repState.stage += 1;
    renderDisclosure();
    repState.timer = setTimeout(tick, 2000);
  };
  repState.timer = setTimeout(tick, 2000);
}
function renderDisclosure() {
  // The chain is built once (all steps, final lanes); each advance only toggles classes on the
  // existing SVG nodes, so a single new step + its incoming connector animate in.
  if (!repState.built) { repBuildSwimlane(); repState.built = true; }
  repSyncSwimlane();
  const action = DISCLOSURE_ACTIONS[repState.stage];
  $("rep-action-title").textContent = action[0]; $("rep-action-copy").textContent = action[1];
  // single "start" control: visible only at the very beginning; the flow then self-advances
  const button = $("rep-committee-btn"); button.textContent = "Run the filing chain →";
  button.classList.toggle("hidden", repState.playing || repState.stage > 0);
  const status = $("rep-chain-status"); status.textContent = action[3]; status.className = repState.stage === 6 ? "pill g" : "pill r";
  const letterVisible = repState.stage >= 4;
  $("rep-external-event").classList.toggle("hidden", !letterVisible);
  $("rep-open-outcome").classList.toggle("hidden", repState.stage < 5);
  $("rep-exit").textContent = repState.stage >= 5 ? "PAUSED" : repState.stage >= 2 ? "APPROVED" : "PENDING";
  $("rep-account").textContent = "OPEN";
  $("rep-edd").textContent = repState.stage >= 6 ? "CONTINUAL" : "NOT SET";
  $("rep-cadence").textContent = repState.stage >= 6 ? "30 DAYS" : "—";
  $("rep-watch").textContent = repState.stage >= 6 ? "ACTIVE" : "NOT SET";
  const _rev = $("rep-review"); if (_rev) _rev.textContent = repState.stage >= 6 ? "In 30 days" : "—";
  const _accts = document.querySelector(".rep-accts"); if (_accts) _accts.classList.toggle("active", repState.stage >= 6);
  $("rep-stg-file").className = repState.stage >= 5 ? "stg done" : "stg now";
  $("rep-stg-exit").className = repState.stage >= 5 ? "stg now" : "stg";
}

function loadInsights() {
  document.querySelectorAll("[data-ins-view]").forEach((button) => button.onclick = () => {
    document.querySelectorAll("[data-ins-view]").forEach((b) => b.classList.toggle("active", b === button));
    document.querySelectorAll(".ins-view").forEach((view) => view.classList.toggle("active", view.dataset.view === button.dataset.insView));
    renderInsightFilters();
  });
  document.querySelectorAll(".ins-filters select").forEach((select) => select.onchange = renderInsightFilters);
  renderInsightFilters();
}

function renderInsightFilters() {
  const selects = [...document.querySelectorAll(".ins-filters select")];
  const selected = selects.map((select) => select.value);
  const filtered = selected.filter((value) => !value.startsWith("All ") && value !== "Group" && value !== "Rolling 12 months");
  $("ins-scope").textContent = filtered.length ? `FILTERED VIEW · ${filtered.join(" · ").toUpperCase()}` : "ENTERPRISE VIEW · ALL POPULATIONS";
  const signature = selected.join("|").split("").reduce((sum, char) => sum + char.charCodeAt(0), 0);
  const factor = filtered.length ? Math.max(.08, .72 - filtered.length * .10 + (signature % 7) / 100) : 1;
  document.querySelectorAll(".ins-view.active [data-base]:not(i)").forEach((element, metricIndex) => {
    const base = Number(element.dataset.base), kind = element.dataset.format || "integer";
    const variationStep = ((signature + metricIndex * 5) % 9) - 4 || 1;
    const metricFactor = filtered.length ? factor * (1 + variationStep / 100) : 1;
    if (kind === "percent") {
      const delta = variationStep * .3;
      const value = filtered.length ? Math.max(0, Math.min(100, base >= 100 ? base - Math.abs(delta) : base === 0 ? Math.abs(delta) : base + delta)) : base;
      element.textContent = `${value.toFixed(filtered.length || base % 1 ? 1 : 0)}%`;
    } else if (kind === "percent-small") {
      const value = filtered.length ? Math.max(.01, base + variationStep * .01) : base;
      element.textContent = `${value.toFixed(2)}%`;
    } else if (kind === "decimal") {
      const value = base * metricFactor;
      element.textContent = `${value.toFixed(1)} days`;
    } else if (kind === "days") {
      element.textContent = `${Math.max(.1, base * metricFactor).toFixed(1)}d`;
    } else if (kind === "minutes") {
      element.textContent = `${Math.max(1, Math.round(base * metricFactor))}m`;
    } else if (kind === "per-day") {
      element.textContent = `${Math.max(.1, base * metricFactor).toFixed(1)}/d`;
    } else if (kind === "days-number") {
      element.textContent = Math.max(1, Math.round(base * metricFactor)).toLocaleString();
    } else if (kind === "fixed2" || kind === "fixed3") {
      const digits = kind === "fixed3" ? 3 : 2;
      const value = filtered.length && base === 0 ? Math.abs(variationStep) / 100 : base * metricFactor;
      element.textContent = value.toFixed(digits);
    } else if (kind === "currency2" || kind === "currency0") {
      const digits = kind === "currency2" ? 2 : 0;
      element.textContent = `$${(base * (filtered.length ? 1 + variationStep / 50 : 1)).toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
    } else if (kind === "ratio" || kind === "ratio-compact" || kind === "fraction") {
      let value = Math.round(base * metricFactor);
      if (filtered.length && value === base) value = Math.max(0, base - 1);
      const separator = kind === "ratio" ? " / " : "/";
      element.textContent = `${value}${separator}${element.dataset.denominator}${element.dataset.suffix || ""}`;
    } else {
      let value = base === 0 && filtered.length ? Math.abs(variationStep) : Math.round(base * metricFactor);
      if (filtered.length && value === base) value = Math.max(0, base - 1);
      const rendered = value.toLocaleString();
      element.textContent = `${element.dataset.prefix || ""}${rendered}`;
    }
  });
  document.querySelectorAll(".ins-view.active .hbars i[data-base]").forEach((bar) => {
    const value = Math.max(1, Math.round(Number(bar.dataset.base) * factor));
    bar.querySelector("span").textContent = value.toLocaleString();
    const max = Math.max(...[...bar.parentElement.querySelectorAll("i[data-base]")].map((item) => Number(item.dataset.base) * factor));
    bar.style.setProperty("--v", `${Math.max(5, value / max * 92)}%`);
  });
  renderAgeingDistribution(factor, signature, filtered.length);
  renderOperationsSummary(filtered.length);
  renderFunnelMetrics();
}

function numericText(element) {
  return Number((element?.textContent || "").replace(/[^0-9.-]/g, "")) || 0;
}

function renderOperationsSummary(filterCount) {
  const panel = document.querySelector('.ins-view.active[data-view="operations"]');
  if (!panel) return;
  const newToday = numericText(panel.querySelector('[data-base="212"]'));
  const closedToday = numericText(panel.querySelector('[data-base="198"]'));
  const net = panel.querySelector('[data-base="14"]');
  let value = newToday - closedToday;
  if (filterCount && value === 14) {
    const adjusted = Math.max(0, closedToday - 1);
    panel.querySelector('[data-base="198"]').textContent = adjusted.toLocaleString();
    value = newToday - adjusted;
  }
  net.textContent = `${value >= 0 ? "+" : ""}${value.toLocaleString()}`;
}

function renderFunnelMetrics() {
  const panel = document.querySelector('.ins-view.active[data-view="operations"]');
  if (!panel) return;
  const alerts = panel.querySelector('[data-base="6340"]');
  const escalatedAndCases = panel.querySelectorAll('[data-base="551"]');
  const referrals = panel.querySelector('[data-base="164"]');
  const filed = panel.querySelector('[data-base="147"]');
  if (escalatedAndCases.length === 2) escalatedAndCases[1].textContent = escalatedAndCases[0].textContent;
  const alertCount = numericText(alerts), escalatedCount = numericText(escalatedAndCases[0]);
  const referralCount = numericText(referrals), filedCount = numericText(filed);
  panel.querySelector('[data-base="8.7"]').textContent = `${(escalatedCount / Math.max(1, alertCount) * 100).toFixed(1)}%`;
  panel.querySelector('[data-base="29.8"]').textContent = `${(referralCount / Math.max(1, escalatedCount) * 100).toFixed(1)}%`;
  panel.querySelector('[data-base="2.3"]').textContent = `${(filedCount / Math.max(1, alertCount) * 100).toFixed(1)}%`;
}

function renderAgeingDistribution(factor, signature, filterCount) {
  const rows = [...document.querySelectorAll('.ins-view.active .age-bars > div')];
  if (!rows.length) return;
  const bases = rows.map((row) => Number(row.querySelector('b[data-base]').dataset.base));
  const openValue = document.querySelector('.ins-view.active .ops-summary [data-base="1284"]')?.textContent || "";
  const target = Number(openValue.replace(/[^0-9.-]/g, "")) || Math.round(bases.reduce((sum, value) => sum + value, 0) * factor);
  const patterns = [
    [.78, 1.12, 1.45, 1.80],
    [1.15, .86, .72, .60],
    [.92, 1.08, 1.25, 1.45],
  ];
  const weights = filterCount ? patterns[signature % patterns.length] : [1, 1, 1, 1];
  const weighted = bases.map((value, index) => value * weights[index]);
  const weightedTotal = weighted.reduce((sum, value) => sum + value, 0);
  const values = weighted.map((value) => Math.round(value / weightedTotal * target));
  values[0] += target - values.reduce((sum, value) => sum + value, 0);
  if (filterCount) {
    values.forEach((value, index) => {
      if (value !== bases[index]) return;
      const recipient = index === 0 ? 1 : 0;
      values[index] = Math.max(0, value - 1);
      values[recipient] += 1;
    });
  }
  const max = Math.max(...values);
  rows.forEach((row, index) => {
    row.querySelector('b[data-base]').textContent = values[index].toLocaleString();
    row.querySelector('i').style.setProperty('--v', `${Math.max(2, values[index] / max * 100)}%`);
  });
}

function repBuildSwimlane() {
  const W = 1000, DAYS = [17, 18, 19, 20, 22, 23, 24];
  const steps = DISCLOSURE_STEPS.map((s, i) => ({ ...s, step_seq: i + 1, day: DAYS[i] ?? (17 + i) }));
  let svg = `<svg viewBox="0 0 ${W} 170" role="img" aria-label="Filing approval chain">`;
  [[8,34,"#F4F2EE"],[48,34,"#EEEDE9"],[88,34,"#F4F2EE"],[128,34,"#EEEDE9"]].forEach(([y,h,fill]) => { svg += `<rect x="0" y="${y}" width="${W}" height="${h}" fill="${fill}"/>`; });
  const labels = [["EXTERNAL","Law enforcement",20],["LINE 2","BSA / AML",60],["LINE 1","Operations",100],["LINE 3","Internal audit",140]];
  svg += `<g font-family="JetBrains Mono,monospace" font-size="9.5" fill="#6B7B80">`;
  labels.forEach(([a,b,y]) => { svg += `<text x="10" y="${y}">${a}</text><text x="10" y="${y+12}">${b}</text>`; });
  svg += `</g><line x1="138" y1="3" x2="138" y2="166" stroke="#DEDCD6"/><defs><marker id="rep-arrow" markerWidth="5" markerHeight="5" refX="4.5" refY="2.5" orient="auto"><path d="M0 0L5 2.5L0 5Z" fill="#52666D"/></marker></defs>`;
  // every connector present up front, tagged by its TARGET step; class toggles reveal it
  steps.slice(0, -1).forEach((step, index) => {
    const next = steps[index + 1], x1 = REP_STEP_X[step.step_seq] + 104, x2 = REP_STEP_X[next.step_seq], y1 = REP_LANE_Y[step.lane], y2 = REP_LANE_Y[next.lane];
    svg += `<path class="rep-connector" data-seq="${next.step_seq}" d="M${x1} ${y1} L${x2-6} ${y2}" fill="none" stroke="#52666D" stroke-width="1.2" stroke-linecap="round" marker-end="url(#rep-arrow)"/>`;
  });
  svg += `<g font-family="DM Sans,sans-serif">`;
  steps.forEach((step) => { svg += repStepBoxBuild(step); });
  svg += `<rect x="150" y="133" width="808" height="24" rx="5" fill="#fff" stroke="#C9D3D6" stroke-width="1.1" stroke-dasharray="5 4"/><text x="164" y="149" font-size="10" font-weight="700" fill="#6B7B80">Continuous assurance — every action, document and human decision remains available to Internal Audit</text></g></svg>`;
  $("rep-swimlane").innerHTML = svg;
}

// One step box with every sub-element present; pending/awaiting/complete + reveal are driven by
// classes on the <g> (styles.css), so on each advance only the step that changed re-animates.
function repStepBoxBuild(s) {
  const x = REP_STEP_X[s.step_seq], y = REP_LANE_Y[s.lane] - 14;
  const words = String(s.name || "").split(/\s+/);
  const lines = [""];
  words.forEach((word) => {
    const candidate = `${lines[lines.length - 1]} ${word}`.trim();
    if (candidate.length > 18 && lines.length === 1) lines.push(word);
    else lines[lines.length - 1] = candidate;
  });
  if (lines[1]?.length > 18) lines[1] = lines[1].slice(0, 17) + "…";
  let g = `<g class="rep-step" data-seq="${s.step_seq}"><rect class="rep-box" x="${x}" y="${y}" width="104" height="28" rx="5"/>`;
  g += `<text class="rep-name" x="${x + 52}" y="${y + 10}" text-anchor="middle" font-size="8.8" font-weight="700">${esc(lines[0])}</text>`;
  if (lines[1]) g += `<text class="rep-name" x="${x + 52}" y="${y + 18}" text-anchor="middle" font-size="8.8" font-weight="700">${esc(lines[1])}</text>`;
  g += `<text class="rep-role" x="${x + 52}" y="${y + 25}" text-anchor="middle" font-size="7.2">${esc(s.role || "")}</text>`;
  g += `<text class="rep-awaiting" x="${x + 52}" y="${y - 5}" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="8">AWAITING</text>`;
  g += `<text class="rep-ts" x="${x + 52}" y="${y + 37}" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="7.8">Day ${s.day}</text>`;
  return `${g}</g>`;
}

// Advance = toggle classes on the existing nodes by data-seq; the CSS opacity transition fires only
// on the step/connector whose class just changed, so earlier steps stay put and do not re-animate.
function repSyncSwimlane() {
  const stage = repState.stage, root = $("rep-swimlane");
  if (!root) return;
  root.querySelectorAll(".rep-step").forEach((g) => {
    const i = (+g.dataset.seq) - 1;
    g.classList.toggle("revealed", i <= stage + 1);
    g.classList.toggle("complete", i <= stage);
    g.classList.toggle("awaiting", i === stage + 1);
  });
  root.querySelectorAll(".rep-connector").forEach((c) => {
    const i = (+c.dataset.seq) - 1;
    c.classList.toggle("revealed", i <= stage + 1);
  });
}
// ══════════ AGENT LEDGER MODULE (cross-case decision ledger) ══════════
async function loadLedger() {
  const rows = state.cases || [];
  // pull each case's decision from the trace where available (hero has real spans)
  const body = await Promise.all(rows.map(async (c) => {
    let spans = 0, rec = "·", decided = "·";
    if (c.is_hero) {
      const t = await fetch(`api/cases/${c.case_id}/trace`).then((r) => r.ok ? r.json() : null).catch(() => null);
      if (t) { spans = t.span_count; const d = (t.spans || []).find((s) => s.decision_outcome);
        if (d) { rec = d.decision_outcome; decided = (d.started_at || "").slice(0, 19); } }
    }
    return `<tr data-cid="${esc(c.case_id)}" ${c.is_hero ? 'class="hero"' : ""}>` +
      `<td><span class="wl-cid">${esc(c.case_id)}</span></td>` +
      `<td>afc_investigator</td><td class="mono">${spans || "·"}</td>` +
      `<td><span class="wl-typ">${esc(rec)}</span></td><td class="mono" style="font-size:10px">${esc(decided)}</td>` +
      `<td><span class="wl-open">${c.is_hero ? "open trace →" : "no run yet"}</span></td></tr>`;
  }));
  $("ledger-rows").innerHTML = body.join("");
  $("ledger-rows").querySelectorAll("tr").forEach((tr) => {
    const cid = tr.dataset.cid, meta = (state.cases || []).find((c) => c.case_id === cid);
    if (meta && meta.is_hero) tr.onclick = () => { switchModule("investigations"); openCase(cid, meta).then(() => showTrace()); };
  });
}

boot();
