// Scene 5 — Pricing approval workflow (Lakebase Postgres).
const fmtUsd = (n) => {
  if (n == null) return "—";
  const x = Number(n);
  if (Math.abs(x) >= 1e9) return "$" + (x/1e9).toFixed(2) + "B";
  if (Math.abs(x) >= 1e6) return "$" + (x/1e6).toFixed(2) + "M";
  if (Math.abs(x) >= 1e3) return "$" + (x/1e3).toFixed(0) + "K";
  return "$" + Number(x).toFixed(0);
};
const fmtPct = (n, d=1) => (n == null ? "—" : (Number(n)*100).toFixed(d) + "%");
const fmtNum = (n) => (n == null ? "—" : Number(n).toLocaleString());

const ACTION_LABEL = {
  right_size:        { label: "Right-size",        color: "warn", desc: "Downgrade to defend the relationship" },
  activation_push:   { label: "Activation push",   color: "info", desc: "Invest in CS + onboarding" },
  overage_credit:    { label: "Overage credit",    color: "warn", desc: "Credit + uplift at renewal" },
  renew_at_list:     { label: "Renew at list",     color: "good", desc: "Healthy renewal, no intervention" },
  churn_acceptance:  { label: "Accept churn",      color: "bad",  desc: "Walk away; book forecast reduction" },
};

function kpiCard({ label, value, sub, tone }) {
  return `<div class="kpi-card ${tone} rounded-lg p-4">
    <div class="text-[10px] uppercase tracking-widest text-db-text-muted">${label}</div>
    <div class="text-2xl font-black mt-2">${value}</div>
    <div class="mt-2 text-[11px] text-db-text-muted">${sub}</div>
  </div>`;
}

function renderKpis(rows) {
  const pending = rows.filter(r => r.decision === "pending");
  const totalRisk = pending.reduce((s, r) => s + Number(r.revenue_at_risk_usd || 0), 0);
  const approved = rows.filter(r => r.decision === "approved").length;
  const denied   = rows.filter(r => r.decision === "denied").length;
  document.getElementById("as-of").textContent = "Lakebase live";
  document.getElementById("kpi-grid").innerHTML = [
    { label: "Pending decisions",   value: fmtNum(pending.length), sub: "Awaiting CFO / Controller", tone: pending.length ? "warn" : "good" },
    { label: "Revenue at risk",     value: fmtUsd(totalRisk),       sub: "Across pending queue", tone: totalRisk > 0 ? "bad" : "good" },
    { label: "Approved (cycle)",    value: fmtNum(approved),        sub: "Federated UC join updates", tone: "good" },
    { label: "Denied (cycle)",      value: fmtNum(denied),          sub: "Logged for audit", tone: "info" },
  ].map(kpiCard).join("");
}

function renderPending(rows) {
  const pending = rows.filter(r => r.decision === "pending");
  const list = document.getElementById("pending-list");
  if (!pending.length) { list.innerHTML = `<div class="text-center text-db-text-muted py-8">No pending approvals. Queue is clean.</div>`; return; }
  list.innerHTML = pending.map(r => {
    const a = ACTION_LABEL[r.proposed_action] || { label: r.proposed_action, color: "info", desc: "" };
    return `<div class="bg-db-navy/40 border border-db-border rounded-lg p-4">
      <div class="flex items-start justify-between gap-4 mb-3">
        <div>
          <div class="text-base font-bold">${r.client_name} · <span class="text-beacon-gold">${r.product_name || '—'}</span></div>
          <div class="text-[11px] text-db-text-muted mt-0.5 font-mono">${r.client_id} · contract action: <span class="pill pill-${a.color}">${a.label}</span></div>
        </div>
        <div class="text-right">
          <div class="text-[10px] uppercase tracking-widest text-db-text-muted">Revenue at risk</div>
          <div class="text-lg font-black ${Number(r.revenue_at_risk_usd) > 0 ? 'text-red-300' : 'text-emerald-300'}">${fmtUsd(r.revenue_at_risk_usd)}</div>
        </div>
      </div>
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-3 text-xs">
        <div><div class="text-db-text-muted">Current ACV</div><div class="font-bold">${fmtUsd(r.current_acv_usd)}</div></div>
        <div><div class="text-db-text-muted">Proposed ACV</div><div class="font-bold">${fmtUsd(r.proposed_acv_usd)}</div></div>
        <div><div class="text-db-text-muted">Churn probability</div><div class="font-bold">${fmtPct(r.churn_probability, 1)}</div></div>
        <div><div class="text-db-text-muted">Requested by</div><div class="font-bold">${r.requested_by}</div></div>
      </div>
      <details class="mb-3">
        <summary class="text-xs text-db-text-muted cursor-pointer">Rationale</summary>
        <div class="mt-2 text-sm bg-db-navy-deep/50 p-3 rounded text-db-text-muted">${r.rationale || '—'}</div>
      </details>
      <div class="flex gap-2 items-center">
        <input type="text" placeholder="Optional note for the audit log…" class="decision-note flex-1 bg-db-navy border border-db-border rounded px-3 py-2 text-xs" />
        <button data-id="${r.approval_id}" data-decision="approved" class="decide-btn px-4 py-2 rounded text-xs font-bold bg-emerald-700 hover:bg-emerald-600">Approve</button>
        <button data-id="${r.approval_id}" data-decision="denied"   class="decide-btn px-4 py-2 rounded text-xs font-bold bg-red-700 hover:bg-red-600">Deny</button>
      </div>
    </div>`;
  }).join("");
  list.querySelectorAll(".decide-btn").forEach(btn => btn.addEventListener("click", onDecide));
}

function renderLog(rows) {
  const decided = rows.filter(r => r.decision !== "pending");
  const body = document.getElementById("log-body");
  if (!decided.length) { body.innerHTML = `<tr><td colspan="6" class="p-3 text-center text-db-text-muted">No decisions logged yet.</td></tr>`; return; }
  body.innerHTML = decided.map(r => {
    const a = ACTION_LABEL[r.proposed_action] || { label: r.proposed_action, color: "info" };
    const dTone = r.decision === "approved" ? "good" : "bad";
    return `<tr>
      <td class="p-2 font-bold">${r.client_name}</td>
      <td class="p-2"><span class="pill pill-${a.color}">${a.label}</span></td>
      <td class="p-2 text-right">${fmtUsd(r.revenue_at_risk_usd)}</td>
      <td class="p-2"><span class="pill pill-${dTone}">${r.decision}</span></td>
      <td class="p-2 text-db-text-muted">${r.decided_by || '—'}</td>
      <td class="p-2 text-db-text-muted text-xs font-mono">${r.decided_at ? r.decided_at.slice(0,16) : '—'}</td>
    </tr>`;
  }).join("");
}

async function load() {
  const rows = await fetch("/api/approvals").then(r => r.json());
  if (rows.error) {
    document.getElementById("pending-list").innerHTML = `<div class="text-red-300 p-3 bg-db-panel rounded">Lakebase error: ${rows.type||'error'} — ${rows.error}</div>`;
    return;
  }
  renderKpis(rows);
  renderPending(rows);
  renderLog(rows);
}

async function onDecide(e) {
  const btn = e.currentTarget;
  const card = btn.closest("div.bg-db-navy\\/40, div");
  const noteEl = card.querySelector(".decision-note");
  const note = noteEl ? noteEl.value.trim() : "";
  const id = btn.dataset.id;
  const decision = btn.dataset.decision;
  btn.disabled = true; btn.textContent = "Working…";
  const resp = await fetch(`/api/approvals/${id}/decide`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision, note }),
  });
  const data = await resp.json().catch(() => ({error: "non-JSON"}));
  if (data.error) { toast(`Error: ${data.error}`, "bad"); btn.disabled=false; btn.textContent = decision; return; }
  toast(`${data.decision === 'approved' ? '✓ Approved' : '✗ Denied'} · ${data.client_name} · ${data.proposed_action}`, "good");
  load();
}

function toast(msg, tone) {
  const t = document.getElementById("toast");
  t.className = `fixed bottom-6 right-6 bg-db-panel border ${tone === 'good' ? 'border-emerald-500' : 'border-red-500'} rounded-lg px-5 py-4 shadow-2xl max-w-md text-sm`;
  t.textContent = msg;
  t.classList.remove("hidden");
  setTimeout(() => t.classList.add("hidden"), 4000);
}

document.addEventListener("DOMContentLoaded", load);
