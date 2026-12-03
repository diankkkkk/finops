const $ = (selector) => document.querySelector(selector);
const esc = (value) => String(value).replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#039;"}[char]));

if (document.body.classList.contains("embedded")) {
  const reportHeight = () => parent.postMessage({type:"afc-monitoring-height",height:document.documentElement.scrollHeight}, location.origin);
  new ResizeObserver(reportHeight).observe(document.documentElement);
  window.addEventListener("load", reportHeight);
  reportHeight();
}

const ME = "M. Schaefer";
const OTHER_ANALYSTS = ["J. Patel", "R. Okonkwo", "L. Fenwick", "D. Alvarez"];
const SCENARIOS = [
  "Micro-deposit aggregation","Rapid movement of funds","Dormant account activation",
  "High-risk corridor activity","Funnel-account behaviour","Unusual payment velocity",
  "Potential mule activity","Structuring below CTR","Third-party account funding",
  "Cross-border wire spike","Cash-intensive deposits","Sanctions nexus review",
  "PEP activity change","Trade-based value transfer","Nested correspondent flow",
];
const STATUS_LABELS = {
  new:"New", assigned:"Assigned", in_review:"In Review", pending_rfi:"Pending RFI",
  pending_qa:"Pending QA", escalated:"Escalated", reopened:"Reopened", closed:"Closed",
};
const ASSIGNED_STATUSES = ["assigned","in_review","pending_rfi","pending_qa","escalated","reopened","closed"];

// Risk is a composite band; urgent = high or critical. The case screen decomposes it.
function riskBand(score){return score>=85?"critical":score>=65?"high":score>=40?"medium":"low";}
function isUrgent(a){return a.risk>=65;}
// Queue order weighs risk together with the SAR clock: a near-breach deadline is a hard regulatory
// obligation, so it lifts an alert up the queue even at a lower risk band.
function urgencyScore(a){return a.risk + (a.sarDay>=25?50:a.sarDay>=18?20:0);}

// Deterministic PRNG so the queue is identical on every load (no random churn in a demo).
function seeded(seed){return function(){seed=(seed*1103515245+12345)&0x7fffffff;return seed/0x7fffffff;};}

function buildAlerts(){
  // The hero alert has a fully built case screen and always tops the risk-sorted queue.
  const list=[{number:"MON-2026-24176",scenario:"Related-party circular funds movement",risk:99,status:"in_review",assigned:ME,sarDay:4,hero:true}];
  const rand=seeded(24176);
  let n=8400;
  for(let i=0;i<46;i+=1){
    n+=3+Math.floor(rand()*40);
    const risk=Math.floor(rand()*100);
    const roll=rand();
    const assigned=roll<0.55?"Unassigned":roll<0.72?ME:OTHER_ANALYSTS[Math.floor(rand()*OTHER_ANALYSTS.length)];
    const status=assigned==="Unassigned"
      ? (rand()<0.85?"new":"reopened")
      : ASSIGNED_STATUSES[Math.floor(rand()*ASSIGNED_STATUSES.length)];
    list.push({
      number:`MON-2026-${String(n).padStart(5,"0")}`,
      scenario:SCENARIOS[Math.floor(rand()*SCENARIOS.length)],
      risk, status, assigned, sarDay:1+Math.floor(rand()*30),
    });
  }
  return list;
}
const ALERTS = buildAlerts();
// An analyst only sees what they can action: the unassigned pool plus their own cases.
const VISIBLE = ALERTS.filter((a)=>a.assigned==="Unassigned"||a.assigned===ME);
const PAGE_SIZE = 9;
let queuePage = 0;

const FLOWS = [
  {id:"business-shell",from:"BUS-2207",to:"BUS-0417",amount:"$13,548/wk",purpose:"Consulting and management fees",count:38,total:"$189,672",payments:[["23 Aug 2026 · 14:18 MDT","$9,742","ACH","Management fee · AUG-23"],["20 Aug 2026 · 09:42 MDT","$4,806","ACH","Consulting services · 0820"],["16 Aug 2026 · 16:07 MDT","$9,681","ACH","Management fee · AUG-16"],["13 Aug 2026 · 11:26 MDT","$3,994","Wire","Operations advisory · 813"],["09 Aug 2026 · 15:51 MDT","$9,714","ACH","Management fee · AUG-09"],["06 Aug 2026 · 10:03 MDT","$4,221","ACH","Consulting services · 0806"],["02 Aug 2026 · 13:37 MDT","$9,638","ACH","Management fee · AUG-02"],["30 Jul 2026 · 08:49 MDT","$4,137","Wire","Operations advisory · 730"]]},
  {id:"shell-personal",from:"BUS-0417",to:"PERS-8841",amount:"$7,217/wk",purpose:"Expense reimbursement",count:27,total:"$101,038",payments:[["24 Aug 2026 · 07:36 MDT","$9,681","ACH","Expense reimbursement · 824"],["21 Aug 2026 · 12:08 MDT","$2,460","ACH","Travel reimbursement · 821"],["17 Aug 2026 · 08:14 MDT","$9,577","ACH","Expense reimbursement · 817"],["14 Aug 2026 · 15:22 MDT","$2,794","Internal","Owner expenses · 814"],["10 Aug 2026 · 09:47 MDT","$9,603","ACH","Expense reimbursement · 810"],["07 Aug 2026 · 13:19 MDT","$2,341","ACH","Travel reimbursement · 807"],["03 Aug 2026 · 10:31 MDT","$9,491","ACH","Expense reimbursement · 803"],["31 Jul 2026 · 16:02 MDT","$2,688","Internal","Owner expenses · 731"]]},
  {id:"personal-business",from:"PERS-8841",to:"BUS-2207",amount:"$5,076/wk",purpose:"Owner contribution",count:31,total:"$71,064",payments:[["24 Aug 2026 · 19:54 MDT","$9,594","Internal","Capital contribution · 824"],["22 Aug 2026 · 08:43 MDT","$1,227","Internal","Owner contribution · 822"],["18 Aug 2026 · 20:16 MDT","$9,488","Internal","Capital contribution · 818"],["15 Aug 2026 · 09:11 MDT","$1,084","Internal","Owner contribution · 815"],["11 Aug 2026 · 18:39 MDT","$9,517","Internal","Capital contribution · 811"],["08 Aug 2026 · 07:58 MDT","$1,346","Internal","Owner contribution · 808"],["04 Aug 2026 · 21:03 MDT","$9,402","Internal","Capital contribution · 804"],["01 Aug 2026 · 10:27 MDT","$1,193","Internal","Owner contribution · 801"]]},
];

// Stat cards double as filter chips (click "Urgent" → filter to urgent, etc.).
function queueStat(value,label,filter,hot=false){return `<button class="queue-stat${hot?" hot":""}" data-stat-filter="${filter}"><b>${value}</b><span>${esc(label)}</span></button>`;}

function filteredAlerts(filter,query){
  const q=query.toLowerCase();
  return VISIBLE
    .filter((a)=>(filter!=="new"||a.status==="new")
      &&(filter!=="urgent"||isUrgent(a))
      &&(filter!=="mine"||a.assigned===ME)
      &&(filter!=="unassigned"||a.assigned==="Unassigned")
      &&(!q||`${a.number} ${a.scenario}`.toLowerCase().includes(q)))
    .sort((a,b)=>(a.hero!==b.hero ? (a.hero?-1:1) : urgencyScore(b)-urgencyScore(a)));
}
function currentFilter(){return $("#queue-filters button.active").dataset.filter;}

function renderQueue(filter="all",query=""){
  const mine=VISIBLE.filter((a)=>a.assigned===ME).length;
  $("#queue-strip").innerHTML=
    queueStat(VISIBLE.length,"In queue","all")
    +queueStat(mine,"Assigned to me","mine")
    +queueStat(VISIBLE.filter(isUrgent).length,"Urgent","urgent",true)
    +queueStat(VISIBLE.filter((a)=>a.status==="new").length,"New","new");
  document.querySelectorAll("[data-stat-filter]").forEach((c)=>c.classList.toggle("selected",c.dataset.statFilter===filter));

  const rows=filteredAlerts(filter,query);
  const pages=Math.max(1,Math.ceil(rows.length/PAGE_SIZE));
  if(queuePage>=pages)queuePage=0;
  const pageRows=rows.slice(queuePage*PAGE_SIZE,queuePage*PAGE_SIZE+PAGE_SIZE);
  $("#queue-rows").innerHTML=pageRows.map((a)=>{
    const sar=a.sarDay>=25?"breach":a.sarDay>=18?"warn":"ok";
    return `<tr class="${a.hero?"active-case":""}"><td><span class="queue-case">${a.number}</span></td><td>${esc(a.scenario)}</td><td><span class="queue-risk ${riskBand(a.risk)}">${riskBand(a.risk)} · ${a.risk}</span></td><td><span class="queue-status ${a.status}">${STATUS_LABELS[a.status]}</span></td><td><span class="queue-sar ${sar}">Day ${a.sarDay} / 30</span></td><td><span class="queue-assigned ${a.assigned==="Unassigned"?"unassigned":""}">${a.assigned}</span></td><td><span class="queue-open">${a.hero?"open →":"queued"}</span></td></tr>`;
  }).join("");
  $("#queue-rows tr.active-case")?.addEventListener("click",openCase);

  const start=rows.length?queuePage*PAGE_SIZE+1:0;
  const end=Math.min(rows.length,(queuePage+1)*PAGE_SIZE);
  $("#queue-pager").innerHTML=`<span>Showing ${start}–${end} of ${rows.length}</span><div class="pager-btns"><button ${queuePage<=0?"disabled":""} data-page="prev">← Prev</button><button ${queuePage>=pages-1?"disabled":""} data-page="next">Next →</button></div>`;
  $("#queue-pager [data-page=prev]").onclick=()=>{if(queuePage>0){queuePage-=1;renderQueue(filter,query);}};
  $("#queue-pager [data-page=next]").onclick=()=>{if(queuePage<pages-1){queuePage+=1;renderQueue(filter,query);}};
}

function applyFilter(filter){
  document.querySelectorAll("#queue-filters button").forEach((b)=>b.classList.toggle("active",b.dataset.filter===filter));
  queuePage=0;
  renderQueue(filter,$("#queue-search").value.trim());
}

function openCase(){ $("#monitoring-queue").classList.add("hidden"); $("#monitoring-case").classList.remove("hidden"); window.scrollTo({top:0,behavior:"instant"}); }
$("#back-to-queue").onclick=()=>{ $("#monitoring-case").classList.add("hidden"); $("#monitoring-queue").classList.remove("hidden"); window.scrollTo({top:0,behavior:"instant"}); };
document.querySelectorAll("#queue-filters button").forEach((button)=>button.onclick=()=>applyFilter(button.dataset.filter));
// Stat cards are re-rendered each pass, so delegate their clicks; each drives the matching filter.
document.addEventListener("click",(e)=>{const card=e.target.closest("[data-stat-filter]");if(card)applyFilter(card.dataset.statFilter);});
$("#queue-search").oninput=()=>{queuePage=0;renderQueue(currentFilter(),$("#queue-search").value.trim());};
// "Take next" works the top of the risk-sorted queue — the first alert in view.
$("#take-next").onclick=()=>{ if(filteredAlerts(currentFilter(),$("#queue-search").value.trim())[0]) openCase(); };

$("#counters").innerHTML=[
  [VISIBLE.length,"Alerts in queue"],
  [VISIBLE.filter((a)=>a.assigned===ME).length,"Assigned to me"],
  [VISIBLE.filter(isUrgent).length,"Urgent"],
  [new Set(VISIBLE.map((a)=>a.scenario)).size,"Scenarios live"],
].map(([v,l])=>`<div class="counter"><b>${v}</b><span>${l}</span></div>`).join("");
// RAG the account score by proximity to the threshold, matching the Risk model's convention:
// clear (green) well below, near (amber) within 10% of the line, breach (red) at/over.
const ACCT_THRESHOLD=0.78;
function acctRag(score){const ratio=score/ACCT_THRESHOLD;return ratio>=1?["breach","BREACH"]:ratio>=0.9?["near","NEAR THRESHOLD"]:["clear","BELOW THRESHOLD"];}
$("#accounts").innerHTML=[
  ["PERS-8841 · PERSONAL","Walter White","14 Mar 2009",0.34],
  ["BUS-2207 · BUSINESS","A1A Car Wash","05 Feb 2026",0.71],
  ["NPO-0417 · CHARITY","Blue Sky Trust","26 May 2026",0.42],
].map(([id,name,opened,score])=>{const [rag,label]=acctRag(score);return `<article class="card account rag-${rag}"><small>${id}</small><h2>${name}</h2><dl class="account-meta"><dt>Opened</dt><dd>${opened}</dd></dl><div class="account-result"><div><b>0</b><small>OPEN ALERTS</small></div><div><b>${score.toFixed(2)} <i>/ ${ACCT_THRESHOLD}</i></b><small>HIGHEST SCORE / THRESHOLD</small></div><strong class="rag-label ${rag}">${label}</strong></div><p class="account-history">No account-level scenario breach since opening</p></article>`;}).join("");

function edgeLabel(x,y,width,flow){return `<g class="flow-hit" data-flow="${flow.id}" transform="translate(${x} ${y})" tabindex="0" role="button"><rect class="flow-label-bg" width="${width}" height="30" rx="5"/><text x="8" y="19" class="flow-label">${flow.amount} · ${flow.count} txns →</text></g>`;}
$("#graph").innerHTML=`<svg class="flow-svg" viewBox="0 0 620 390" role="img" aria-label="Three related accounts moving money in a closed loop"><defs><marker id="flow-arrow" markerUnits="userSpaceOnUse" markerWidth="15" markerHeight="15" refX="1.5" refY="7.5" orient="auto"><path d="M0 0L15 7.5L0 15Z" fill="#ff3621"/></marker><marker id="cash-arrow" markerUnits="userSpaceOnUse" markerWidth="12" markerHeight="12" refX="9" refY="6" orient="auto"><path d="M0 0L12 6L0 12Z" fill="#78919a"/></marker></defs><path class="flow-cash" marker-end="url(#cash-arrow)" d="M22 35C48 47 68 61 90 78"/><text x="20" y="23" class="flow-label">$2,701/day cash</text><path class="flow-edge" data-flow="${FLOWS[0].id}" stroke-width="9" marker-end="url(#flow-arrow)" d="M183 92C275 44 397 55 438 94"/><path class="flow-edge" data-flow="${FLOWS[1].id}" stroke-width="9" marker-end="url(#flow-arrow)" d="M478 171C455 250 382 308 347 306"/><path class="flow-edge" data-flow="${FLOWS[2].id}" stroke-width="9" marker-end="url(#flow-arrow)" d="M244 293C148 268 91 188 102 164"/>${edgeLabel(252,50,194,FLOWS[0])}${edgeLabel(392,239,182,FLOWS[1])}${edgeLabel(45,223,180,FLOWS[2])}${[["BUS-2207","A1A Car Wash",135,114],["BUS-0417","Ice Station Zebra",485,135],["PERS-8841","Walter personal",285,306]].map((n)=>`<g class="flow-node-group"><circle class="flow-node" cx="${n[2]}" cy="${n[3]}" r="54"/><text class="flow-id" x="${n[2]}" y="${n[3]-3}" text-anchor="middle">${n[0]}</text><text class="flow-name" x="${n[2]}" y="${n[3]+15}" text-anchor="middle">${n[1]}</text></g>`).join("")}</svg>`;
function allPayments(flow){
  if(flow.payments.length>=flow.count)return flow.payments;
  const total=Number(flow.total.replace(/[^0-9]/g,""));
  let remaining=total-flow.payments.reduce((sum,p)=>sum+Number(p[1].replace(/[^0-9]/g,"")),0);
  const missing=flow.count-flow.payments.length;
  const rails=["ACH","Internal","Wire","ACH"];
  const references=["Management services","Expense settlement","Operating transfer","Account funding"];
  for(let i=0;i<missing;i+=1){
    const left=missing-i;
    const offset=((i*137)%901)-450;
    const amount=i===missing-1?remaining:Math.max(1000,Math.round(remaining/left+offset));
    remaining-=amount;
    const date=new Date(Date.UTC(2026,6,28-(i*2)));
    const stamp=`${String(date.getUTCDate()).padStart(2,"0")} ${date.toLocaleString("en-GB",{month:"short",timeZone:"UTC"})} 2026 · ${String(8+(i*3)%12).padStart(2,"0")}:${String((i*17)%60).padStart(2,"0")} MDT`;
    flow.payments.push([stamp,`$${amount.toLocaleString("en-US")}`,rails[i%rails.length],`${references[i%references.length]} · ${String(i+1).padStart(3,"0")}`]);
  }
  return flow.payments;
}
function showFlow(id){const f=FLOWS.find((item)=>item.id===id),payments=allPayments(f);document.querySelectorAll(".flow-hit,.flow-edge[data-flow]").forEach((item)=>item.classList.toggle("selected",item.dataset.flow===id));$("#flow-detail").innerHTML=`<div class="flow-detail-head"><div><small>SELECTED FLOW</small><b>${f.from} → ${f.to}</b><span>${f.count} payments · ${f.total} review-period total</span></div><strong>${f.amount}</strong></div><div class="payment-scroll"><table><thead><tr><th>Timestamp</th><th>Amount</th><th>Rail</th><th>Payment reference</th></tr></thead><tbody>${payments.map((p)=>`<tr><td>${p[0]}</td><td>${p[1]}</td><td>${p[2]}</td><td>${p[3]}</td></tr>`).join("")}</tbody></table></div><p>All ${f.count} payments in this flow.</p>`;}
document.querySelectorAll(".flow-hit,.flow-edge[data-flow]").forEach((item)=>{item.onclick=()=>showFlow(item.dataset.flow);item.onkeydown=(e)=>{if(e.key==="Enter"||e.key===" ")showFlow(item.dataset.flow);};});

function appendAudit(action){const row=document.createElement("div");row.className="audit-entry new";row.innerHTML=`<b>28 Aug · 11:45 MDT</b><span>${esc(action)} · M. Schaefer</span>`;$("#audit-log").append(row);}
function requireNote(){const note=$("#analyst-note").value.trim();if(!note){$("#decision-status").textContent="Analyst rationale is required before disposition.";$("#analyst-note").focus();return false;}return true;}
// The 23 sub-threshold cash deposits behind the R-3 aggregate — the "smoking gun" made visible to
// the analyst (each just under $10,000, none reported on a CTR). Deterministic like the flows.
function buildCashDeposits(){
  const rand=seeded(184470);
  const rows=[];
  for(let i=0;i<23;i+=1){
    const amount=9600+Math.floor(rand()*385);          // within 4% below the $10,000 line
    const d=new Date(Date.UTC(2026,4,20+Math.floor(rand()*96)));  // 20 May – 24 Aug 2026
    const stamp=`${String(d.getUTCDate()).padStart(2,"0")} ${d.toLocaleString("en-GB",{month:"short",timeZone:"UTC"})} 2026`;
    rows.push({t:d.getTime(),stamp,amount,branch:["ABQ Central","ABQ North","ABQ Uptown"][Math.floor(rand()*3)]});
  }
  return rows.sort((a,b)=>b.t-a.t);
}
$("#cash-txns").innerHTML=`<table><thead><tr><th>Date</th><th>Account</th><th>Amount</th><th>Branch</th><th>CTR</th></tr></thead><tbody>${buildCashDeposits().map((r)=>`<tr><td>${r.stamp}</td><td>BUS-2207</td><td>$${r.amount.toLocaleString("en-US")}</td><td>${r.branch}</td><td class="no-ctr">Not filed</td></tr>`).join("")}</tbody></table>`;

const DECISION_LABELS={escalate:"Escalated to L2 Investigation / EDD",rfi:"Information requested from relationship manager","314b":"314(b) information-sharing request opened",extend:"Review period extended"};
document.querySelectorAll("[data-decision]").forEach((button)=>button.onclick=()=>{if(!requireNote())return;const decision=button.dataset.decision,label=DECISION_LABELS[decision];$("#decision-status").textContent=label;appendAudit(label);if(decision==="escalate")$("#investigation-handoff").classList.remove("hidden");});
$("#open-investigation").onclick=()=>parent.postMessage({type:"afc-open-investigation",caseId:"CASE-2026-04417",alertId:"MON-2026-24176"},location.origin);
$("#false-positive").onclick=()=>$("#fp-menu").classList.toggle("hidden");
document.querySelectorAll("[data-fp]").forEach((button)=>button.onclick=()=>{if(!requireNote())return;const label=`Alert closed as false positive · ${button.dataset.fp}`;$("#decision-status").textContent=label;appendAudit(label);$("#fp-menu").classList.add("hidden");});

renderQueue();
