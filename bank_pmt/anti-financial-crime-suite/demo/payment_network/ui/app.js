// Scene 2 — Payment Network. Landing = live tile map + canvas particle storm + transaction list;
// click a state to filter; "/" to search; Relationship => 1:M customer→account hierarchy.

if (new URLSearchParams(window.location.search).get("embedded") === "1") {
  document.body.classList.add("suite-hosted");
}

const TILES = {
  AK:[8,26],ME:[348,26],VT:[314,60],NH:[348,60],
  WA:[8,94],ID:[42,94],MT:[76,94],ND:[110,94],MN:[144,94],IL:[178,94],WI:[212,94],MI:[246,94],NY:[280,94],RI:[314,94],MA:[348,94],
  OR:[8,128],NV:[42,128],WY:[76,128],SD:[110,128],IA:[144,128],IN:[178,128],OH:[212,128],PA:[246,128],NJ:[280,128],CT:[314,128],
  CA:[8,162],UT:[42,162],CO:[76,162],NE:[110,162],MO:[144,162],KY:[178,162],WV:[212,162],MD:[246,162],DE:[280,162],
  AZ:[42,196],NM:[76,196],KS:[110,196],AR:[144,196],TN:[178,196],VA:[212,196],NC:[246,196],DC:[280,196],
  OK:[110,230],LA:[144,230],MS:[178,230],AL:[212,230],SC:[246,230],
  HI:[8,264],TX:[110,264],GA:[212,264],FL:[246,264],
};
const RAMP = ["#DDE5E7", "#C4D2D5", "#A9BCC1", "#8CA6AD", "#6E9099"];
const BLUE = "#2272B4", VIOLET = "#6A5ACD";     // high-value / low-value particle colours
const center = (s) => [TILES[s][0] + 15, TILES[s][1] + 15];
const SVGNS = "http://www.w3.org/2000/svg";

let FILTERS = new Set(["high_value", "low_value", "aml", "sanctions"]);
let view = "network";
let activeState = null;
let weighted = [];          // states weighted by live volume (for the storm + shading)
let volMax = 1;
let mapBuilt = false;

// ---------------- map ----------------
function buildMap() {
  const svg = document.getElementById("map");
  const el = (t, a) => { const n = document.createElementNS(SVGNS, t); for (const k in a) n.setAttribute(k, a[k]); return n; };
  for (const [st, [x, y]] of Object.entries(TILES)) {
    const isNM = st === "NM";
    const r = el("rect", { id: `t-${st}`, "data-st": st, x, y, width: 30, height: 30, rx: 4,
      fill: "#DDE5E7", stroke: "#FF3621", "stroke-width": 2, "stroke-opacity": 0,
      style: "transition:stroke-opacity .8s ease-out,fill .5s linear" });
    r.addEventListener("click", () => selectState(st === activeState ? null : st));
    svg.appendChild(r);
    const lbl = el("text", { x: x + 15, y: y + 19, "text-anchor": "middle", "font-family": "var(--f-m)",
      "font-size": 9, fill: "#41595F", "pointer-events": "none" });
    lbl.textContent = st; svg.appendChild(lbl);
  }
  mapBuilt = true;
}
function updateMap(rows, flagged) {
  if (!mapBuilt) buildMap();
  const vol = {}; volMax = 1;
  for (const r of rows) { vol[r.state] = r.n; if (r.n > volMax) volMax = r.n; }
  weighted = rows.flatMap((r) => Array(Math.max(1, Math.round(r.n / volMax * 8))).fill(r.state));
  const fset = new Set(flagged || []);
  for (const st of Object.keys(TILES)) {
    const rect = document.getElementById(`t-${st}`); if (!rect) continue;
    const n = vol[st] || 0;
    const b = volMax ? Math.min(4, Math.floor(n / volMax * 5)) : 0;
    rect.setAttribute("fill", st === activeState ? "#1B3139" : RAMP[b]);
    if (st === activeState) { rect.setAttribute("stroke", "#1B3139"); rect.setAttribute("stroke-width", 2.5); rect.setAttribute("stroke-opacity", 1); }
    else if (fset.has(st)) { rect.setAttribute("stroke", "#8A1538"); rect.setAttribute("stroke-width", 2.5); rect.setAttribute("stroke-opacity", 1); }
    else { rect.setAttribute("stroke-opacity", 0); }
  }
}

// ---------------- canvas particle storm ----------------
const cv = document.getElementById("storm"), cx = cv.getContext("2d");
let particles = [];
function spawn() {
  if (!weighted.length) return null;
  const pick = () => weighted[(Math.random() * weighted.length) | 0];
  let from = pick(), to = pick();
  if (activeState) { if (Math.random() < 0.5) from = activeState; else to = activeState; }
  if (from === to) to = pick();
  const highOn = FILTERS.has("high_value"), lowOn = FILTERS.has("low_value");
  const high = highOn && (!lowOn || Math.random() < 0.32);
  // sz: skewed toward small — most payments are low-value, a few are large
  const sz = Math.pow(Math.random(), 1.6);   // 0 = tiny, 1 = large
  return {
    a: center(from), b: center(to),
    t: 0,
    sp: 0.006 + (1 - sz) * 0.016,   // large = slow and purposeful, small = quick
    col: high ? BLUE : VIOLET,
    sz,
  };
}
function storm() {
  const mapEl = document.getElementById("map");
  const r = mapEl.getBoundingClientRect();
  const nw = Math.round(r.width), nh = Math.round(r.height);
  if (cv.width !== nw || cv.height !== nh) { cv.width = nw; cv.height = nh; }
  const sx = nw / 392, sy = nh / 316;

  cx.clearRect(0, 0, nw, nh);
  const target = activeState ? 35 : 90;   // far fewer — corridors readable
  while (particles.length < target) { const p = spawn(); if (!p) break; particles.push(p); }

  cx.lineCap = "round";
  for (const p of particles) {
    const e  = p.t * (2 - p.t);                           // ease in-out
    const pt = Math.max(0, p.t - p.sp * 5);               // tail position
    const pe = pt * (2 - pt);

    const x  = (p.a[0] + (p.b[0] - p.a[0]) * e)  * sx;
    const y  = (p.a[1] + (p.b[1] - p.a[1]) * e)  * sy;
    const tx = (p.a[0] + (p.b[0] - p.a[0]) * pe) * sx;
    const ty = (p.a[1] + (p.b[1] - p.a[1]) * pe) * sy;

    const fade  = p.t < 0.1 ? p.t / 0.1 : (p.t > 0.9 ? (1 - p.t) / 0.1 : 1);
    const lw    = 0.6 + p.sz * 3.4;   // 0.6 px (tiny) → 4 px (large)
    const alpha = fade * (0.3 + p.sz * 0.7);

    // streak line from tail to head
    cx.globalAlpha = alpha;
    cx.strokeStyle = p.col;
    cx.lineWidth   = lw;
    cx.beginPath(); cx.moveTo(tx, ty); cx.lineTo(x, y); cx.stroke();

    // dot cap at head for medium+ transactions
    if (p.sz > 0.4) {
      cx.globalAlpha = fade * (0.5 + p.sz * 0.5);
      cx.fillStyle   = p.col;
      cx.beginPath(); cx.arc(x, y, lw * 0.65, 0, 6.28); cx.fill();
    }

    p.t += p.sp;
  }
  cx.globalAlpha = 1;
  particles = particles.filter(p => p.t < 1);
  requestAnimationFrame(storm);
}

// ---------------- transaction list ----------------
const shownIds = {};   // per-list set of payment ids, to highlight genuinely new rows
function renderTxns(elId, txns) {
  const prev = shownIds[elId] || new Set();
  const party = (t) => t.subject_side === "creditor"
    ? `${t.originator || "—"}<span class="arr">→</span><b>${t.counterparty || "—"}</b>`
    : `<b>${t.originator || "—"}</b><span class="arr">→</span>${t.counterparty || "—"}`;
  const seg = (t) => t.party_type ? `<span class="seg seg-${t.party_type.toLowerCase()}">${t.party_type}</span>` : "";
  document.getElementById(elId).innerHTML = txns.map((t) =>
    `<div class="txn ${t.level}${prev.has(t.id) ? "" : " new"}" onclick="openDrawer('${t.id}')" style="cursor:pointer"><span class="dot2"></span><span class="rail">${t.rail}</span>${seg(t)}<span class="party">${party(t)}</span><span class="amt">$${Math.round(t.amount).toLocaleString()}<span class="flow">${t.from_state}→${t.to_state}</span></span></div>`
  ).join("");
  shownIds[elId] = new Set(txns.map((t) => t.id));
}
async function loadList(elId, params) {
  const r = await fetch("api/pn/transactions?" + new URLSearchParams(params));
  const d = await r.json();
  let txns = d.transactions;
  // Shuffle account-filtered lists so incoming/outgoing appear interleaved naturally
  if (params.account_ids) {
    for (let i = txns.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [txns[i], txns[j]] = [txns[j], txns[i]];
    }
  }
  renderTxns(elId, txns);
  return txns.length;
}

// ---------------- network view refresh ----------------
async function refreshNetwork() {
  if (view !== "network") return;
  // List refreshes independently (fast, indexed) — never blocked by the counters/map query.
  const fParam = [...FILTERS].join(",");
  loadFlags();   // rolling AML/sanctions flags feed (independent, fire-and-forget)
  loadList("txn-list", activeState
    ? { state: activeState, filters: fParam, limit: 40 }
    : { filters: fParam, limit: 40 })
    .then((n) => {
      document.getElementById("list-count").textContent = n + (activeState ? ` · ${activeState}` : " live");
      document.getElementById("list-sub").textContent = activeState ? `Filtered to ${activeState}` : "Live stream";
    }).catch((e) => console.error("list", e));
  try {
    // include focus so the selected-state in/out/hits panel refreshes every poll (was click-only)
    const focusQ = activeState ? `&focus=${activeState}` : "";
    const d = await (await fetch(`api/pn/state?filters=${fParam}${focusQ}`)).json();
    document.getElementById("c-tps").textContent = d.counters.tps.toFixed(1);
    document.getElementById("c-screened").textContent = d.counters.screened_today.toLocaleString();
    document.getElementById("c-list").textContent = d.counters.list_version;
    document.getElementById("map-pill").textContent = d.map.length + " states";
    updateMap(d.map, d.flagged_states);
    if (activeState && d.focus) {
      document.getElementById("sd-in").textContent = (d.focus.inbound || 0).toLocaleString();
      document.getElementById("sd-out").textContent = (d.focus.outbound || 0).toLocaleString();
      document.getElementById("sd-hits").textContent = d.focus.hits || 0;
    }
  } catch (e) { console.error("state", e); }
}

function selectState(st) {
  activeState = st;
  const sd = document.getElementById("state-detail");
  document.getElementById("scope-pill").textContent = st ? `Filtered · ${st}` : "Whole book";
  document.getElementById("map-sub").textContent = st ? `Payments in & out of ${st}` : "Live flow · click a state to filter";
  if (st) {
    sd.hidden = false;
    document.getElementById("sd-state").textContent = st;
  } else { sd.hidden = true; }
  refreshNetwork();   // populates in/out/hits (and keeps refreshing them every poll)
}

// ---------------- search ----------------
// Book accounts — real names from the transaction stream so the demo feels cohesive.
// No customer_id → no relationship button; they enrich the search without breaking the narrative.
const BOOK_ACCOUNTS = [
  {account_id:"COMM-1142",entity_name:"Turquoise Trail Cafe",book:"Business Bank",channel:"POS + web",rails:"CARD · ACH",customer_name:"Elena Vasquez",volume:1284},
  {account_id:"COMM-2387",entity_name:"Rio Grande Logistics Inc.",book:"Business Bank",channel:"Web",rails:"ACH · Fedwire",customer_name:"Carlos Morales",volume:3107},
  {account_id:"COMM-3051",entity_name:"Pueblo Print Shop",book:"Business Bank",channel:"Mobile + POS",rails:"CARD · ACH · RTP",customer_name:"David Nguyen",volume:872},
  {account_id:"COMM-4418",entity_name:"Desert Bloom Foods LLC",book:"Business Bank",channel:"Web",rails:"ACH · RTP",customer_name:"Sandra Kim",volume:2241},
  {account_id:"COMM-5629",entity_name:"Sandia Property Mgmt",book:"Business Bank",channel:"Web + voice",rails:"ACH · Wire",customer_name:"Robert Martinez",volume:1658},
  {account_id:"COMM-6803",entity_name:"Cibola Freight Services",book:"Business Bank",channel:"Web",rails:"Fedwire · ACH",customer_name:"James Torres",volume:4390},
  {account_id:"COMM-7714",entity_name:"Four Corners Energy Corp",book:"Business Bank",channel:"Web + branch",rails:"ACH · Wire · SWIFT",customer_name:"Patricia Lee",volume:6812},
  {account_id:"COMM-8205",entity_name:"Southwest Border Trading Co",book:"Business Bank",channel:"Web",rails:"SWIFT · ACH",customer_name:"Miguel Reyes",volume:2943},
  {account_id:"COMM-9361",entity_name:"Albuquerque Medical Group",book:"Business Bank",channel:"Web + branch",rails:"ACH · RTP",customer_name:"Dr. Susan Chen",volume:1127},
  {account_id:"PERS-1094",entity_name:"Maria J. Lopez",book:"Consumer Bank",channel:"Mobile",rails:"ACH · Zelle · card",customer_name:"Maria J. Lopez",volume:314},
  {account_id:"PERS-2278",entity_name:"Robert Kim",book:"Consumer Bank",channel:"Mobile + branch",rails:"ACH · Zelle",customer_name:"Robert Kim",volume:208},
  {account_id:"PERS-3847",entity_name:"Linda Rodriguez",book:"Consumer Bank",channel:"Mobile",rails:"Zelle · card · ACH",customer_name:"Linda Rodriguez",volume:441},
  {account_id:"INST-1033",entity_name:"NM Arts & Culture Foundation",book:"Institutional",channel:"Web + voice",rails:"ACH · Wire",customer_name:"Foundation Board",volume:762},
  {account_id:"INST-2167",entity_name:"Desert Sun Community Trust",book:"Institutional",channel:"Web",rails:"ACH",customer_name:"Trust Committee",volume:389},
];

let searchTimer = null;
function renderSearch(results) {
  // merge API results (subjects, with relationship button) + book accounts (no button)
  const apiIds = new Set(results.map(r => r.account_id));
  const q = document.getElementById("search-input").value.trim().toLowerCase();
  const extra = q
    ? BOOK_ACCOUNTS.filter(a => a.entity_name.toLowerCase().includes(q) || a.account_id.toLowerCase().includes(q) || a.customer_name.toLowerCase().includes(q))
    : BOOK_ACCOUNTS.filter(a => !apiIds.has(a.account_id));
  const all = [...results, ...extra];

  document.getElementById("search-results").innerHTML = all.map((r) => `
    <div class="card rescard" data-cust="${r.customer_id || ""}" data-acct="${r.account_id}">
      <h4>${r.entity_name}</h4><p class="sub">${r.account_id} · ${r.book}</p>
      <div class="kv"><span>Customer</span><b>${r.customer_name}</b></div>
      <div class="kv"><span>Channel</span><b>${r.channel}</b></div>
      <div class="kv"><span>Rails</span><b>${r.rails}</b></div>
      <div class="kv"><span>Payments 60d</span><b>${r.volume.toLocaleString()}</b></div>
      <span class="relbtn" data-cust="${r.customer_id || ""}" data-acct="${r.account_id}">View relationship →</span>
    </div>`).join("") || `<p class="sub" style="padding:0 8px">No accounts match.</p>`;
  document.querySelectorAll("#search-results .relbtn").forEach((n) =>
    n.addEventListener("click", (e) => {
      e.stopPropagation();
      if (n.dataset.cust) showRelationship(n.dataset.cust);
      else showBookRelationship(n.dataset.acct);
    }));
}
async function doSearch(q) {
  const d = await (await fetch("api/pn/search?q=" + encodeURIComponent(q))).json();
  renderSearch(d.results);
}

// ---------------- relationship (1:M hierarchy) ----------------
const accentFor = (hits) => hits > 0 ? "#FF3621" : "#00A972";  // RAG: green = clean, red = hits
let _relVolTimer = null;
const _relVolBase = {};

function _startRelVolTick() {
  if (_relVolTimer) return;
  _relVolTimer = setInterval(() => {
    Object.keys(_relVolBase).forEach(acctId => {
      if (Math.random() < 0.65) {
        _relVolBase[acctId]++;
        const el = document.getElementById(`rel-vol-${acctId}`);
        if (el) el.textContent = _relVolBase[acctId].toLocaleString();
      }
    });
  }, 4000);
}

function _stopRelVolTick() {
  if (_relVolTimer) { clearInterval(_relVolTimer); _relVolTimer = null; }
}

function showBookRelationship(acctId) {
  const a = BOOK_ACCOUNTS.find(b => b.account_id === acctId);
  if (!a) return;
  _stopRelVolTick();
  Object.keys(_relVolBase).forEach(k => delete _relVolBase[k]);
  _relVolBase[a.account_id] = a.volume;
  document.getElementById("rel-tree").innerHTML = `<div class="tree">
    <div class="cust"><b>${a.customer_name}</b><span>${a.account_id}</span></div>
    <div class="acct">
      <div class="node" style="--accent:${accentFor(0)}">
        <h5>${a.entity_name}</h5>
        <div class="acctid">${a.account_id} · ${a.book}</div>
        <div class="meta"><span id="rel-vol-${a.account_id}">${a.volume.toLocaleString()}</span> payments 60d · 0 hits</div>
      </div>
    </div>
  </div>`;
  _startRelVolTick();
  document.getElementById("rel-txn-list").innerHTML = `<p class="sub" style="padding:8px 0;text-align:center">No subject transactions on record</p>`;
  document.getElementById("rel-list-count").textContent = "—";
  document.getElementById("rel-list-sub").textContent = a.account_id;
  showView("relationship", a.entity_name, "1:M customer → account");
}

async function showRelationship(customerId) {
  const d = await (await fetch("api/pn/relationship?customer_id=" + encodeURIComponent(customerId))).json();
  _stopRelVolTick();
  Object.keys(_relVolBase).forEach(k => delete _relVolBase[k]);
  d.accounts.forEach(a => { _relVolBase[a.account_id] = a.volume; });
  document.getElementById("rel-tree").innerHTML = `<div class="tree">
    <div class="cust"><b>${d.customer.name}</b><span>${d.customer.id} · residual ${d.customer.residual} ${d.customer.band}</span></div>
    <div class="acct">${d.accounts.map((a) => `
      <div class="node" data-acct="${a.account_id}" style="--accent:${accentFor(a.hits)};margin-bottom:6px">
        <h5>${a.entity_name}</h5><div class="acctid">${a.account_id} · ${a.book}</div>
        <div class="meta"><span id="rel-vol-${a.account_id}">${a.volume.toLocaleString()}</span> payments 60d · ${a.hits} hits</div>
      </div>`).join("")}</div></div>`;
  _startRelVolTick();
  const ids = d.accounts.map((a) => a.account_id);
  document.querySelectorAll("#rel-tree .node").forEach((node) => node.addEventListener("click", () => {
    document.querySelectorAll("#rel-tree .node").forEach((x) => x.classList.remove("on"));
    node.classList.add("on");
    loadList("rel-txn-list", { account_ids: node.dataset.acct, limit: 60 })
      .then((n) => { document.getElementById("rel-list-count").textContent = n; document.getElementById("rel-list-sub").textContent = node.dataset.acct; });
  }));
  const n = await loadList("rel-txn-list", { account_ids: ids.join(","), limit: 60 });
  document.getElementById("rel-list-count").textContent = n;
  document.getElementById("rel-list-sub").textContent = "All accounts";
  showView("relationship", d.customer.name, "1:M customer → account · transactions across all accounts");
}

// ---------------- payment detail drawer ----------------
const THRESHOLDS = {high_value:0.80, low_value:0.75, aml:0.82, sanctions:0.85};

function closeDrawer() {
  const d = document.getElementById("drawer"), o = document.getElementById("drawer-overlay");
  d.classList.add("closing");
  setTimeout(() => { d.classList.remove("open","closing"); d.style.display="none"; o.classList.remove("open"); }, 200);
}

function _fmtAmt(a, cur) { return `${cur||"USD"} ${Number(a).toLocaleString("en-US",{minimumFractionDigits:2})}`; }

function _buildMessage(p) {
  const ms = (p.message_standard||"").toUpperCase();
  const dt = p.event_ts ? p.event_ts.replace("T"," ").substring(0,16) : "—";
  const e = (s) => String(s||"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
  if (ms.includes("ISO20022") || ms.includes("PACS") || ["FEDWIRE","CHIPS","RTP","FEDNOW"].includes(p.rail)) {
    return `&lt;?xml version="1.0" encoding="UTF-8"?&gt;
&lt;Document xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.008.001.10"&gt;
  &lt;FIToFICstmrCdtTrf&gt;
    &lt;GrpHdr&gt;
      &lt;MsgId&gt;${e(p.payment_id)}&lt;/MsgId&gt;
      &lt;CreDtTm&gt;${p.event_ts||dt}&lt;/CreDtTm&gt;
      &lt;NbOfTxs&gt;1&lt;/NbOfTxs&gt;
      &lt;TtlIntrBkSttlmAmt Ccy="${e(p.currency)}"&gt;${p.amount.toFixed(2)}&lt;/TtlIntrBkSttlmAmt&gt;
      &lt;SttlmInf&gt;&lt;SttlmMtd&gt;CLRG&lt;/SttlmMtd&gt;&lt;/SttlmInf&gt;
    &lt;/GrpHdr&gt;
    &lt;CdtTrfTxInf&gt;
      &lt;PmtId&gt;
        &lt;EndToEndId&gt;${e(p.end_to_end_id||p.payment_id)}&lt;/EndToEndId&gt;
        &lt;TxId&gt;${e(p.payment_id)}&lt;/TxId&gt;${p.fedwire_imad?`\n        &lt;UETR&gt;${e(p.fedwire_imad)}&lt;/UETR&gt;`:""}
      &lt;/PmtId&gt;
      &lt;IntrBkSttlmAmt Ccy="${e(p.currency)}"&gt;${p.amount.toFixed(2)}&lt;/IntrBkSttlmAmt&gt;
      &lt;InstgAgt&gt;&lt;FinInstnId&gt;&lt;BICFI&gt;${e(p.debtor?.bic)}&lt;/BICFI&gt;&lt;ClrSysMmbId&gt;&lt;MmbId&gt;${e(p.debtor?.aba)}&lt;/MmbId&gt;&lt;/ClrSysMmbId&gt;&lt;Nm&gt;${e(p.debtor?.agent)}&lt;/Nm&gt;&lt;/FinInstnId&gt;&lt;/InstgAgt&gt;
      &lt;InstdAgt&gt;&lt;FinInstnId&gt;&lt;BICFI&gt;${e(p.creditor?.bic)}&lt;/BICFI&gt;&lt;ClrSysMmbId&gt;&lt;MmbId&gt;${e(p.creditor?.aba)}&lt;/MmbId&gt;&lt;/ClrSysMmbId&gt;&lt;Nm&gt;${e(p.creditor?.agent)}&lt;/Nm&gt;&lt;/FinInstnId&gt;&lt;/InstdAgt&gt;
      &lt;Dbtr&gt;&lt;Nm&gt;${e(p.debtor?.name)}&lt;/Nm&gt;&lt;/Dbtr&gt;
      &lt;DbtrAcct&gt;&lt;Id&gt;&lt;Othr&gt;&lt;Id&gt;${e(p.debtor?.account)}&lt;/Id&gt;&lt;/Othr&gt;&lt;/Id&gt;&lt;/DbtrAcct&gt;
      &lt;DbtrAgt&gt;&lt;FinInstnId&gt;&lt;BICFI&gt;${e(p.debtor?.bic)}&lt;/BICFI&gt;&lt;/FinInstnId&gt;&lt;/DbtrAgt&gt;
      &lt;CdtrAgt&gt;&lt;FinInstnId&gt;&lt;BICFI&gt;${e(p.creditor?.bic)}&lt;/BICFI&gt;&lt;/FinInstnId&gt;&lt;/CdtrAgt&gt;
      &lt;Cdtr&gt;&lt;Nm&gt;${e(p.creditor?.name)}&lt;/Nm&gt;&lt;/Cdtr&gt;
      &lt;CdtrAcct&gt;&lt;Id&gt;&lt;Othr&gt;&lt;Id&gt;${e(p.creditor?.account)}&lt;/Id&gt;&lt;/Othr&gt;&lt;/Id&gt;&lt;/CdtrAcct&gt;${p.remittance_info?`\n      &lt;RmtInf&gt;&lt;Ustrd&gt;${e(p.remittance_info)}&lt;/Ustrd&gt;&lt;/RmtInf&gt;`:""}
    &lt;/CdtTrfTxInf&gt;
  &lt;/FIToFICstmrCdtTrf&gt;
&lt;/Document&gt;`;
  } else if (ms.includes("MT103") || p.rail === "SWIFT") {
    return `{1:F01${(p.debtor?.bic||"XXXXUS33").padEnd(12,"X")}0000000000}
{2:I103${(p.creditor?.bic||"XXXXUS33").padEnd(12,"X")}N}
{4:
:20:${(p.payment_id||"").substring(0,16)}
:23B:CRED
:32A:${dt.replace(/[-: ]/g,"").substring(0,6)}${p.currency}${p.amount.toFixed(2)}
:50A:/${p.debtor?.account||""}
${p.debtor?.bic||""}
${p.debtor?.name||""}
:52A:${p.debtor?.bic||""}
:57A:${p.creditor?.bic||""}
:59:/${p.creditor?.account||""}
${p.creditor?.name||""}
:70:${p.remittance_info||p.payment_id}
:71A:OUR
:72:/BNF/${p.end_to_end_id||""}
-}`;
  } else {
    const sec = p.ach_sec_code||"PPD";
    const pad = (s,n) => String(s||"").padEnd(n).substring(0,n);
    return `File Header (1):
  101 ${pad(p.debtor?.aba,9)} ${pad(p.creditor?.aba,9)} ${dt.replace(/[-: ]/g,"").substring(0,10)}
  Immediate Dest: ${p.creditor?.aba||""}  Origin: ${p.debtor?.aba||""}

Batch Header (5):
  5200${pad(p.debtor?.name,16)}  SEC: ${sec}
  Effective Entry Date: ${dt.substring(0,10)}
  Originating DFI: ${(p.debtor?.aba||"").substring(0,8)}

Entry Detail (6):
  622  ${pad(p.creditor?.aba,9)}  ${pad(p.creditor?.account,17)}
  Amount:  ${p.amount.toFixed(2).padStart(10,"0")}
  Name:    ${p.creditor?.name||""}
  Addenda: ${p.remittance_info||p.end_to_end_id||"—"}

Batch Control (8): Entry count: 2
File Control (9):  Block count: 1`;
  }
}

function toggleRawMsg() {
  const el = document.getElementById("drawer-msg");
  const arrow = document.getElementById("drawer-msg-arrow");
  if (el.style.display === "none") {
    el.innerHTML = `<div class="d-msg"><pre>${decodeURIComponent(el.dataset.msg)}</pre></div>`;
    el.style.display = "block";
    if (arrow) arrow.textContent = "▼";
  } else {
    el.style.display = "none";
    el.innerHTML = "";
    if (arrow) arrow.textContent = "▶";
  }
}

async function openDrawer(paymentId) {
  const drawer = document.getElementById("drawer"), overlay = document.getElementById("drawer-overlay");
  document.getElementById("drawer-title").textContent = "Loading…";
  document.getElementById("drawer-sub").textContent = paymentId;
  document.getElementById("drawer-body").innerHTML = "";
  drawer.style.display = "flex";
  overlay.classList.add("open");
  requestAnimationFrame(() => drawer.classList.add("open"));
  let p;
  try { p = await (await fetch(`api/pn/payment/${encodeURIComponent(paymentId)}`)).json(); }
  catch(e) { document.getElementById("drawer-body").innerHTML = `<p style="color:var(--lava)">Failed to load</p>`; return; }
  document.getElementById("drawer-title").textContent = `${p.debtor?.name||"—"} → ${p.creditor?.name||"—"}`;
  document.getElementById("drawer-sub").textContent = `${p.payment_id}  ·  ${p.rail}  ·  ${p.message_standard||""}`;
  const lc = (k) => (p.scores[k]||0) >= THRESHOLDS[k] ? "fail" : "pass";
  document.getElementById("drawer-body").innerHTML = `
    <div class="d-section"><h5>Summary</h5>
      <div class="d-kv"><span>Amount</span><b>${_fmtAmt(p.amount,p.currency)}</b></div>
      <div class="d-kv"><span>Rail</span><b>${p.rail||"—"}</b></div>
      <div class="d-kv"><span>Message standard</span><b>${p.message_standard||"—"}</b></div>
      ${p.party_type?`<div class="d-kv"><span>Payment type</span><b>${p.party_type}</b></div>`:""}
      <div class="d-kv"><span>Direction</span><b>${p.debtor?.state||"—"} → ${p.creditor?.state||"—"}</b></div>
      <div class="d-kv"><span>Originator</span><b>${p.debtor?.name||"—"}</b></div>
      <div class="d-kv"><span>Originator bank</span><b>${p.debtor?.agent||"—"}${p.debtor?.bic?" · "+p.debtor.bic:""}</b></div>
      ${p.debtor?.aba?`<div class="d-kv"><span>Orig. ABA routing</span><b>${p.debtor.aba}</b></div>`:""}
      <div class="d-kv"><span>Beneficiary</span><b>${p.creditor?.name||"—"}</b></div>
      <div class="d-kv"><span>Beneficiary bank</span><b>${p.creditor?.agent||"—"}${p.creditor?.bic?" · "+p.creditor.bic:""}</b></div>
      ${p.creditor?.aba?`<div class="d-kv"><span>Benef. ABA routing</span><b>${p.creditor.aba}</b></div>`:""}
      ${p.end_to_end_id?`<div class="d-kv"><span>End-to-end ID</span><b>${p.end_to_end_id}</b></div>`:""}
      ${p.fedwire_imad?`<div class="d-kv"><span>IMAD</span><b>${p.fedwire_imad}</b></div>`:""}
      ${p.ach_sec_code?`<div class="d-kv"><span>ACH SEC code</span><b>${p.ach_sec_code}</b></div>`:""}
      <div class="d-kv"><span>Verdict</span><b style="color:${p.verdict==="hold"?"var(--lava)":"var(--green)"}">${(p.verdict||"—").toUpperCase()}</b></div>
      <div class="d-kv"><span>Screened at</span><b>${p.screened_at?p.screened_at.replace("T"," ").substring(0,19)+" UTC":"—"}</b></div>
    </div>
    <div class="d-section"><h5>Screening scores</h5>
      <div class="d-scores" style="grid-template-columns:repeat(2,1fr)">${["aml","sanctions"].map(k=>`<div class="d-score ${lc(k)}"><div class="sv">${(p.scores[k]||0).toFixed(2)}</div><div class="sl">${k}</div></div>`).join("")}</div>
    </div>
    <div id="drawer-msg-wrap">
      <button id="drawer-msg-btn" class="d-link" onclick="toggleRawMsg(this)" style="width:100%;text-align:left;cursor:pointer;background:#fff">
        <span id="drawer-msg-arrow">▶</span>${p.message_standard||p.rail} · raw message
      </button>
      <div id="drawer-msg" style="display:none;margin-top:6px" data-msg="${encodeURIComponent(_buildMessage(p))}"></div>
    </div>
    <a class="d-link" href="${BACKEND_LINKS.rtm_job||'#'}" target="_blank" rel="noopener">Live stream job · payments_live (Lakebase)</a>`;
}

// ---------------- rolling screening flags (AML + sanctions) ----------------
let _flagCache = {};   // id -> flag payload, so the popup can render without a refetch
function _flagAmt(f) { return `$${Math.round(f.amount).toLocaleString()}`; }

async function loadFlags() {
  let flags;
  try { flags = (await (await fetch("api/pn/flags?limit=12")).json()).flags; }
  catch (e) { console.error("flags", e); return; }
  _flagCache = {};
  const el = document.getElementById("flags-list");
  if (!el) return;
  if (!flags.length) { el.innerHTML = `<p class="sub" style="padding:6px 2px">No AML or sanctions flags in the recent window.</p>`; return; }
  el.innerHTML = flags.map((f) => {
    _flagCache[f.id] = f;
    return `<div class="flag ${f.level}" onclick="openFlag('${f.id}')">
      <span class="flag-dot"></span>
      <span class="flag-dim">${f.dim === "sanctions" ? "SANCTIONS" : "AML"}</span>
      <span class="flag-reason">${f.reason}</span>
      <span class="flag-meta">${f.rail} · ${_flagAmt(f)} · ${f.from_state}→${f.to_state}</span>
      <span class="flag-action ${f.level}">${f.level === "red" ? "HOLD" : "PAUSED"}</span>
    </div>`;
  }).join("");
}

function openFlag(id) {
  const f = _flagCache[id];
  if (!f) return;
  const pop = document.getElementById("flag-pop"), ov = document.getElementById("flag-overlay");
  const pct = Math.round((f.score / (f.threshold || 1)) * 100);
  pop.innerHTML = `
    <div class="fp-head ${f.level}">
      <div><span class="fp-tag">${f.level === "red" ? "PAYMENT HELD" : "PAYMENT PAUSED"}</span>
        <h3>${f.dim === "sanctions" ? "Sanctions screening" : "AML screening"}</h3></div>
      <button class="fp-x" onclick="closeFlag()">✕</button>
    </div>
    <div class="fp-body">
      <p class="fp-reason">${f.reason}</p>
      <div class="fp-score">
        <div class="fp-bar"><span style="width:${Math.min(100, pct)}%"></span><em style="left:${Math.min(100, Math.round((f.threshold/(f.threshold||1))*100))}%"></em></div>
        <div class="fp-score-row"><span>${f.dim.toUpperCase()} score</span><b>${f.score.toFixed(2)}</b></div>
        <div class="fp-score-row"><span>Threshold</span><b>${f.threshold.toFixed(2)}</b></div>
      </div>
      <div class="fp-kv"><span>Action taken</span><b class="${f.level}">${f.action}</b></div>
      <div class="fp-kv"><span>Payment type</span><b>${f.party_type || "—"}</b></div>
      <div class="fp-kv"><span>Rail</span><b>${f.rail}</b></div>
      <div class="fp-kv"><span>Amount</span><b>${f.currency || "USD"} ${_flagAmt(f).replace("$","")}</b></div>
      <div class="fp-kv"><span>Originator</span><b>${f.originator || "—"}</b></div>
      <div class="fp-kv"><span>Beneficiary</span><b>${f.counterparty || "—"}</b></div>
      <div class="fp-kv"><span>Direction</span><b>${f.from_state}→${f.to_state}</b></div>
      <button class="fp-view" onclick="closeFlag();openDrawer('${f.id}')">View full payment →</button>
    </div>`;
  ov.classList.add("open");
  pop.classList.add("open");
}

function closeFlag() {
  document.getElementById("flag-pop").classList.remove("open");
  document.getElementById("flag-overlay").classList.remove("open");
}

// ---------------- view switching ----------------
function showView(name, title, sub) {
  view = name;
  for (const v of ["network", "search", "relationship"]) document.getElementById("view-" + v).hidden = (v !== name);
  document.getElementById("chips").style.display = name === "network" ? "flex" : "none";
  const titles = { network: ["Live payment flow", "Every payment across the book, screened in real time — press / to search an account"],
                   search: ["Search", "Find an account or entity — try “A1A”"] };
  const [t, s] = name === "relationship" ? [title, sub] : titles[name];
  document.getElementById("view-title").textContent = t;
  document.getElementById("view-sub").innerHTML = s;
  if (name === "network") refreshNetwork();
  if (name === "search") { si.value = ""; doSearch(""); }
  if (name !== "relationship") _stopRelVolTick();
}

// ---------------- wiring ----------------
document.querySelectorAll(".chip[data-f]").forEach((chip) => chip.addEventListener("click", () => {
  const f = chip.dataset.f;
  if (FILTERS.has(f)) { FILTERS.delete(f); chip.classList.remove("on"); } else { FILTERS.add(f); chip.classList.add("on"); }
  refreshNetwork();
}));
document.getElementById("chip-reset").addEventListener("click", () => {
  FILTERS = new Set(["high_value", "low_value", "aml", "sanctions"]); activeState = null;
  document.querySelectorAll(".chip[data-f]").forEach((c) => c.classList.toggle("on", FILTERS.has(c.dataset.f)));
  selectState(null);
});
const si = document.getElementById("search-input");
si.addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => doSearch(si.value), 180); });
document.addEventListener("keydown", (e) => {
  if (e.key === "/" && document.activeElement !== si) { e.preventDefault(); showView("search"); si.focus(); }
  else if (e.key === "Escape") {
    const fp = document.getElementById("flag-pop");
    const d = document.getElementById("drawer");
    if (fp.classList.contains("open")) closeFlag();
    else if (d.classList.contains("open")) closeDrawer();
    else if (view !== "network") showView("network");
  }
});

buildMap();
requestAnimationFrame(storm);
refreshNetwork();
setInterval(refreshNetwork, 1500);

// "Prove it in Databricks" links are built by the backend for THIS workspace (host/catalog/job/genie
// resolved at runtime); fetch and apply them, hiding any that aren't configured.
let BACKEND_LINKS = {};
(async () => {
  try {
    BACKEND_LINKS = (await (await fetch("api/pn/backend")).json()).links || {};
    const set = (id, url) => {
      const a = document.getElementById(id);
      if (!a) return;
      if (url) a.href = url; else a.style.display = "none";
    };
    set("pv-rtm", BACKEND_LINKS.rtm_job);
    set("pv-msgs", BACKEND_LINKS.payment_messages);
    set("pv-genie", BACKEND_LINKS.genie);
    set("pv-schema", BACKEND_LINKS.schema);
  } catch (e) { /* leave defaults */ }
})();
