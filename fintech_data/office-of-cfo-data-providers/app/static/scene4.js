// Scene 4 — Client Profitability & Renewal (dark mode).
Chart.defaults.color = 'rgba(238,237,233,0.6)';
Chart.defaults.borderColor = 'rgba(238,237,233,0.08)';
Chart.defaults.maintainAspectRatio = false;

const fmtUsd = (n) => {
  if (n == null) return "—";
  const x = Number(n);
  if (Math.abs(x) >= 1e9) return "$" + (x/1e9).toFixed(2) + "B";
  if (Math.abs(x) >= 1e6) return "$" + (x/1e6).toFixed(1) + "M";
  if (Math.abs(x) >= 1e3) return "$" + (x/1e3).toFixed(0) + "K";
  return "$" + Number(x).toFixed(0);
};
const fmtPct = (n, d=1) => (n == null ? "—" : (Number(n)*100).toFixed(d) + "%");
const fmtNum = (n) => (n == null ? "—" : Number(n).toLocaleString());

function kpiCard({ label, value, sub, tone }) {
  return `<div class="kpi-card ${tone} rounded-lg p-4">
    <div class="text-[10px] uppercase tracking-widest text-db-text-muted">${label}</div>
    <div class="text-2xl font-black mt-2">${value}</div>
    <div class="mt-2 text-[11px] text-db-text-muted">${sub}</div>
  </div>`;
}

async function loadKpis() {
  const r = await fetch("/api/client_kpis").then(r => r.json());
  document.getElementById("as-of").textContent = "Portfolio";
  document.getElementById("kpi-grid").innerHTML = [
    { label: "Active clients",       value: fmtNum(r.total_clients), sub: "Portfolio size", tone: "info" },
    { label: "Revenue (TTM)",        value: fmtUsd(r.revenue_ttm_usd), sub: "Across portfolio", tone: "good" },
    { label: "Avg net margin",       value: fmtPct(r.avg_net_margin_pct), sub: "Across all clients",
      tone: r.avg_net_margin_pct > 0.3 ? "good" : r.avg_net_margin_pct > 0.1 ? "warn" : "bad" },
    { label: "High / critical risk", value: fmtNum(r.high_risk_clients), sub: "ML-predicted churn risk",
      tone: r.high_risk_clients > 50 ? "bad" : r.high_risk_clients > 20 ? "warn" : "good" },
    { label: "Unprofitable",         value: fmtNum(r.unprofitable_clients), sub: "Negative net margin",
      tone: r.unprofitable_clients > 30 ? "bad" : "warn" },
  ].map(kpiCard).join("");
}

async function loadMarginChart() {
  const rows = await fetch("/api/margin_distribution").then(r => r.json());
  const colors = rows.map(r => r.bucket === "Negative" ? "#ef4444" : r.bucket === "0–20%" ? "#f59e0b" : r.bucket === "80%+" ? "#c8a951" : "#3b82f6");
  new Chart(document.getElementById("margin-chart"), {
    type: "bar",
    data: { labels: rows.map(r => r.bucket), datasets: [{ data: rows.map(r => Number(r.n)), backgroundColor: colors }] },
    options: { plugins: { legend: { display: false } } },
  });
}

async function loadRiskChart() {
  const rows = await fetch("/api/risk_band_breakdown").then(r => r.json());
  const colorMap = { "Low": "#10b981", "Moderate": "#f59e0b", "High": "#ef4444", "Critical": "#7c2d12" };
  new Chart(document.getElementById("risk-chart"), {
    type: "bar",
    data: { labels: rows.map(r => r.risk_band),
            datasets: [{ label: "Clients", data: rows.map(r => Number(r.n)),
                         backgroundColor: rows.map(r => colorMap[r.risk_band] || "#64748b") }] },
    options: { plugins: { legend: { display: false } } },
  });
}

async function loadPropensity() {
  const rows = await fetch("/api/client_propensity").then(r => r.json());
  const body = document.getElementById("propensity-body");
  if (rows.error) { body.innerHTML = `<tr><td colspan="9" class="p-3 text-red-300 text-xs"><strong>API error (${rows.type||'error'}):</strong> ${rows.error}</td></tr>`; return; }
  if (!rows.length) { body.innerHTML = `<tr><td colspan="9" class="p-3 text-center text-db-text-muted">No propensity data.</td></tr>`; return; }
  body.innerHTML = rows.map(r => {
    const churn = Number(r.churn_probability || 0);
    const tone = churn > 0.8 ? "bad" : churn > 0.5 ? "bad" : churn > 0.2 ? "warn" : "good";
    const band = r.risk_band || "—";
    const bandTone = band === "Critical" ? "bad" : band === "High" ? "bad" : band === "Moderate" ? "warn" : "good";
    return `<tr title="MLflow run: ${r.model_run_id || '—'}">
      <td class="p-2 font-bold">${r.client_name}</td>
      <td class="p-2 text-db-text-muted">${r.segment} · ${r.tier}</td>
      <td class="p-2 text-db-text-muted">${r.account_manager || '—'}</td>
      <td class="p-2 text-right">${fmtUsd(r.revenue_ttm_usd)}</td>
      <td class="p-2 text-right">${fmtPct(r.net_margin_pct, 1)}</td>
      <td class="p-2 text-right"><span class="pill pill-${tone}">${fmtPct(churn, 1)}</span></td>
      <td class="p-2"><span class="pill pill-${bandTone}">${band}</span></td>
      <td class="p-2 text-[12px]" id="rec-${r.client_id}" data-fallback="${(r.recommended_action || '—').replace(/"/g,'&quot;')}">
        <span class="inline-flex items-center gap-1.5 text-db-text-muted/70"><span class="skeleton inline-block w-24 h-3"></span></span>
      </td>
      <td class="p-2 text-right">
        <button class="propose-btn px-2.5 py-1 rounded text-[11px] font-bold border border-beacon-gold/50 text-beacon-gold hover:bg-beacon-gold/10"
          data-cid="${r.client_id || ''}"
          data-cname="${(r.client_name || '').replace(/"/g,'&quot;')}"
          data-seg="${(r.segment || '').replace(/"/g,'&quot;')} · ${(r.tier || '').replace(/"/g,'&quot;')}"
          data-rev="${r.revenue_ttm_usd ?? ''}"
          data-churn="${churn || ''}">Propose</button>
      </td>
    </tr>`;
  }).join("");
  body.querySelectorAll(".propose-btn").forEach(b => b.addEventListener("click", openPropose));
}

// Live AI recommendation per client (ai_query), grounded in consumption/margin/churn. Fills each
// row's recommended-action cell in place after the table renders; on error the rule-based text
// generated by the propensity model stays as a fallback.
async function loadClientRecommendations() {
  const recCells = () => document.querySelectorAll('[id^="rec-"]');
  // Only used on error or when a client has no AI text: revert the spinner to the rule-based value.
  const fillFallback = () => recCells().forEach(td => { td.innerHTML = td.dataset.fallback || "—"; });
  try {
    const rows = await fetch("/api/client_recommendations").then(r => r.json());
    if (!Array.isArray(rows)) { fillFallback(); return; }  // error object or restricted persona
    const filled = new Set();
    rows.forEach(r => {
      const td = document.getElementById(`rec-${r.client_id}`);
      if (td && r.ai_action && r.ai_action.trim()) {
        td.innerHTML = `<span class="text-beacon-gold-soft">${r.ai_action.trim()}</span>`;
        filled.add(td.id);
      }
    });
    // Any spinner the model didn't cover → show the rule-based fallback instead of spinning forever.
    recCells().forEach(td => { if (!filled.has(td.id)) td.innerHTML = td.dataset.fallback || "—"; });
  } catch (e) {
    console.warn("client_recommendations failed:", e);
    fillFallback();
  }
}

// ---- Propose pricing action → Lakebase approval workflow ----
let PROPOSE_CTX = {};

function openPropose(e) {
  const b = e.currentTarget;
  PROPOSE_CTX = {
    client_id: b.dataset.cid,
    client_name: b.dataset.cname,
    seg: b.dataset.seg,
    churn: b.dataset.churn ? Number(b.dataset.churn) : null,
    revenue: b.dataset.rev ? Number(b.dataset.rev) : null,
  };
  document.getElementById("propose-client").textContent =
    `${PROPOSE_CTX.client_name} · ${b.dataset.seg} · ${PROPOSE_CTX.client_id}`;
  // Pre-fill ACV estimate from TTM revenue; user can adjust.
  const acv = PROPOSE_CTX.revenue ? Math.round(PROPOSE_CTX.revenue) : "";
  document.getElementById("propose-current-acv").value = acv;
  document.getElementById("propose-proposed-acv").value = acv;
  document.getElementById("propose-action").value = "right_size";
  document.getElementById("propose-rationale").value = "";
  document.getElementById("propose-error").classList.add("hidden");
  document.getElementById("propose-modal").classList.remove("hidden");
}

function closePropose() {
  document.getElementById("propose-modal").classList.add("hidden");
}

// Flatten any markdown the agent returns to plain text (the rationale field is a plain textarea).
function stripMarkdown(s) {
  return String(s || "")
    .replace(/```[\s\S]*?```/g, "")            // fenced code blocks
    .replace(/`([^`]+)`/g, "$1")               // inline code
    .replace(/\*\*([^*]+)\*\*/g, "$1")         // **bold**
    .replace(/__([^_]+)__/g, "$1")             // __bold__
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1$2") // *italic*
    .replace(/(^|[^_])_([^_\n]+)_/g, "$1$2")   // _italic_
    .replace(/~~([^~]+)~~/g, "$1")             // ~~strike~~
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")   // [text](url)
    .replace(/^\s{0,3}#{1,6}\s+/gm, "")        // # headings
    .replace(/^\s{0,3}>\s?/gm, "")             // > blockquotes
    .replace(/^\s*[-*+]\s+/gm, "")             // bullet markers
    .replace(/^\s*\d+\.\s+/gm, "")             // numbered markers
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

// Ask the Renewal Genie agent to draft the rationale from the client's data, then fill the textarea.
async function generateRationale() {
  const btn = document.getElementById("propose-ai");
  const ta = document.getElementById("propose-rationale");
  const err = document.getElementById("propose-error");
  const sel = document.getElementById("propose-action");
  const actionLabel = sel.options[sel.selectedIndex].text;
  // Reason over the actual pricing delta.
  const curAcv = Number(document.getElementById("propose-current-acv").value) || null;
  const propAcv = Number(document.getElementById("propose-proposed-acv").value) || null;
  let acvClause = "";
  if (curAcv != null && propAcv != null) {
    const pct = curAcv ? Math.round(((propAcv - curAcv) / curAcv) * 100) : null;
    const dir = propAcv < curAcv ? "a decrease" : propAcv > curAcv ? "an increase" : "no change";
    acvClause = ` The current ACV is $${curAcv.toLocaleString()} and the proposed ACV is $${propAcv.toLocaleString()}`
              + (pct != null ? ` (${dir} of ${Math.abs(pct)}%)` : "") + `; reason over this pricing change.`;
  }
  const q = `In 2-3 sentences of plain prose with no markdown or formatting, draft the business rationale for proposing this pricing action, based on the client's data. `
          + `Client: ${PROPOSE_CTX.client_name} · ${PROPOSE_CTX.seg || ''} · ${PROPOSE_CTX.client_id}. `
          + `Proposed action: "${actionLabel}".${acvClause} Explain why this action makes sense given the client's account status, `
          + `churn probability / risk band, net margin, and average utilization.`;
  const orig = btn.innerHTML;
  err.classList.add("hidden");
  btn.disabled = true;
  btn.innerHTML = `<span class="animate-spin inline-block w-3 h-3 border-2 border-beacon-gold/40 border-t-beacon-gold rounded-full"></span> Genie is drafting…`;
  ta.disabled = true; const ph = ta.placeholder; ta.placeholder = "Renewal agent is drafting a rationale from the data…";
  try {
    const resp = await fetch("/api/genie/ask", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q, space: "renewal" }),
    });
    const data = await resp.json().catch(() => ({ error: "non-JSON response" }));
    if (!resp.ok || data.error) throw new Error(data.error || `HTTP ${resp.status}`);
    let text = (data.answer_text || "").trim();
    if (!text) text = (data.attachments || []).filter(a => a.type === "text" && a.content)
                        .map(a => a.content).join("\n").trim();
    if (!text) throw new Error("Genie returned no rationale text");
    ta.value = stripMarkdown(text);
  } catch (e) {
    err.textContent = `Could not generate rationale: ${e.message}`;
    err.classList.remove("hidden");
  } finally {
    btn.disabled = false; btn.innerHTML = orig; ta.disabled = false; ta.placeholder = ph;
  }
}

async function submitPropose() {
  const btn = document.getElementById("propose-submit");
  const err = document.getElementById("propose-error");
  const current = Number(document.getElementById("propose-current-acv").value) || null;
  const proposed = Number(document.getElementById("propose-proposed-acv").value) || null;
  const payload = {
    client_id: PROPOSE_CTX.client_id,
    client_name: PROPOSE_CTX.client_name,
    proposed_action: document.getElementById("propose-action").value,
    current_acv_usd: current,
    proposed_acv_usd: proposed,
    // Revenue at risk = the ACV give-up implied by the action (never negative for display).
    revenue_at_risk_usd: (current != null && proposed != null) ? Math.max(current - proposed, 0) : null,
    churn_probability: PROPOSE_CTX.churn,
    rationale: document.getElementById("propose-rationale").value.trim(),
  };
  btn.disabled = true; btn.textContent = "Submitting…";
  try {
    const resp = await fetch("/api/approvals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json().catch(() => ({ error: "non-JSON response" }));
    if (!resp.ok || data.error) { throw new Error(data.error || `HTTP ${resp.status}`); }
    closePropose();
    toast(`✓ Submitted for approval · ${data.client_name} · #${data.approval_id} · <a href="/approvals" class="underline text-beacon-gold">view queue</a>`, "good");
  } catch (e) {
    err.textContent = `Could not submit: ${e.message}`;
    err.classList.remove("hidden");
  } finally {
    btn.disabled = false; btn.textContent = "Submit for approval";
  }
}

function toast(msg, tone) {
  const t = document.getElementById("toast");
  t.className = `fixed bottom-6 right-6 bg-db-panel border ${tone === 'good' ? 'border-emerald-500' : 'border-red-500'} rounded-lg px-5 py-4 shadow-2xl max-w-md text-sm z-50`;
  t.innerHTML = msg;
  t.classList.remove("hidden");
  setTimeout(() => t.classList.add("hidden"), 5000);
}

document.addEventListener("DOMContentLoaded", () => {
  loadKpis(); loadMarginChart(); loadRiskChart();
  // Render the table first, then fill AI recommendations into the cells that now exist.
  loadPropensity().then(loadClientRecommendations);
  document.getElementById("propose-close").addEventListener("click", closePropose);
  document.getElementById("propose-cancel").addEventListener("click", closePropose);
  document.getElementById("propose-submit").addEventListener("click", submitPropose);
  document.getElementById("propose-ai").addEventListener("click", generateRationale);
  document.getElementById("propose-modal").addEventListener("click", (e) => {
    if (e.target.id === "propose-modal") closePropose();
  });
});
