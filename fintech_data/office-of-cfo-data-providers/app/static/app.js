// Scene 1 — Product P&L Command Center (dark mode).
Chart.defaults.color = 'rgba(238,237,233,0.6)';
Chart.defaults.borderColor = 'rgba(238,237,233,0.08)';
// Let charts fill their fixed-height container instead of scaling by aspect ratio
// (prevents wide panels from rendering giant charts).
Chart.defaults.maintainAspectRatio = false;

const fmtUsd = (n) => {
  if (n == null) return "—";
  const x = Number(n);
  if (Math.abs(x) >= 1e9) return "$" + (x/1e9).toFixed(2) + "B";
  if (Math.abs(x) >= 1e6) return "$" + (x/1e6).toFixed(1) + "M";
  if (Math.abs(x) >= 1e3) return "$" + (x/1e3).toFixed(0) + "K";
  return "$" + x.toFixed(0);
};
const fmtPct = (n, d=1) => (n == null ? "—" : (Number(n)*100).toFixed(d) + "%");
const fmtNum = (n) => (n == null ? "—" : Number(n).toLocaleString());

let tcoModalChart = null;

function kpiCard({ label, value, sub, tone, info }) {
  const infoIcon = info ? `<span class="group relative inline-flex items-center">
      <svg class="w-3 h-3 text-db-text-muted/60 hover:text-beacon-gold cursor-help" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
      <span class="pointer-events-none hidden group-hover:block absolute left-1/2 -translate-x-1/2 top-5 z-30 w-56 p-2.5 rounded-lg bg-db-navy-deep border border-db-border-strong text-[10px] text-db-text-muted normal-case tracking-normal font-normal leading-relaxed shadow-2xl">${info}</span>
    </span>` : "";
  return `<div class="kpi-card ${tone} rounded-lg p-4">
    <div class="flex items-center gap-1">
      <div class="text-[10px] uppercase tracking-widest text-db-text-muted">${label}</div>
      ${infoIcon}
    </div>
    <div class="text-2xl font-black mt-2">${value}</div>
    <div class="mt-2 text-[11px] text-db-text-muted">${sub}</div>
  </div>`;
}

async function loadKpis() {
  const r = await fetch("/api/kpis").then(r => r.json());
  document.getElementById("as-of").textContent = r.as_of_month || "—";
  document.getElementById("kpi-grid").innerHTML = [
    { label: "Revenue (TTM)",       value: fmtUsd(r.revenue_ttm_usd),
      sub: "YoY " + fmtPct(r.revenue_yoy_pct, 1),
      tone: (r.revenue_yoy_pct >= 0 ? "good" : "bad"),
      info: "Recognized product revenue over the trailing 12 months (product_pl_monthly). Sub-line is year-over-year growth: this TTM vs the prior 12-month period." },
    { label: "Gross margin",        value: fmtPct(r.gross_margin_pct),
      sub: "Content + cloud · " + fmtUsd(r.gross_margin_usd),
      tone: (r.gross_margin_pct > 0.5 ? "good" : r.gross_margin_pct > 0.35 ? "warn" : "bad"),
      info: "Revenue minus direct cost of goods — content/data feeds + cloud — over TTM. % = gross margin ÷ revenue; the $ figure is dollar gross margin. Excludes personnel and corporate opex." },
    { label: "Operating margin",    value: fmtPct(r.operating_margin_pct),
      sub: "Content + cloud + people · " + fmtUsd(r.operating_margin_usd),
      tone: (r.operating_margin_pct > 0.4 ? "good" : r.operating_margin_pct > 0.25 ? "warn" : "bad"),
      info: "Product-level operating margin: Revenue − content − cloud − personnel, TTM. % = ÷ revenue. Excludes corporate Sales & Marketing / G&A, so it is higher than the company-wide operating income on the FP&A page." },
    { label: "Active products",     value: fmtNum(r.active_products),
      sub: fmtNum(r.active_clients) + " active clients", tone: "info",
      info: "Distinct products with revenue in the current month. Sub-line counts clients whose account status is not Churned." },
    { label: "Content cost (TTM)",  value: fmtUsd(r.content_cost_ttm_usd),
      sub: fmtPct(r.content_cost_pct) + " of revenue",
      tone: (r.content_cost_pct < 0.4 ? "good" : r.content_cost_pct < 0.55 ? "warn" : "bad"),
      info: "Cost of third-party market-data / content feeds over TTM, attributed to products (vendor_margin_attribution). % is content cost as a share of revenue — the largest COGS line for a data provider." },
    { label: "Cloud cost (TTM)",    value: fmtUsd(r.cloud_cost_ttm_usd),
      sub: "AWS + Azure + GCP · " + fmtPct(r.cloud_cost_pct),
      tone: "info",
      info: "Cloud infrastructure spend over TTM across AWS + Azure + GCP (three native billing feeds). % is cloud cost as a share of revenue." },
    { label: "Personnel (TTM)",     value: fmtUsd(r.personnel_cost_ttm_usd),
      sub: fmtNum(Math.round(Number(r.personnel_fte))) + " FTE · " + fmtPct(r.personnel_cost_pct),
      tone: "info",
      info: "Fully-loaded personnel cost allocated to products over TTM (from Workday). Sub-line shows current allocated FTE and personnel as a share of revenue." },
    { label: "Revenue leakage",     value: fmtUsd(r.revenue_leakage_ttm_usd),
      sub: "Unbilled overage est.", tone: r.revenue_leakage_ttm_usd > 0 ? "warn" : "good",
      info: "Estimated unbilled overage over TTM — usage above entitlement that was never invoiced (usage_vs_entitlement). A recoverable-revenue signal, not yet booked revenue." },
  ].map(kpiCard).join("");
}

async function loadTrend() {
  const rows = await fetch("/api/revenue_trend").then(r => r.json());
  const labels = rows.map(r => r.month.slice(0,7));
  const revenue = rows.map(r => Number(r.revenue_usd));
  const margin  = rows.map(r => Number(r.margin_pct) * 100);
  const opMargin = rows.map(r => Number(r.operating_margin_pct) * 100);
  new Chart(document.getElementById("trend-chart"), {
    type: "bar",
    data: { labels, datasets: [
      { type: "bar", label: "Revenue", data: revenue, yAxisID: "y", backgroundColor: "rgba(0,38,99,0.85)", borderColor: "#3b82f6", borderWidth: 1 },
      { type: "line", label: "Gross margin %", data: margin, yAxisID: "y1", borderColor: "#c8a951", backgroundColor: "#c8a951", tension: 0.3, pointRadius: 2 },
      { type: "line", label: "Operating margin %", data: opMargin, yAxisID: "y1", borderColor: "#ef4444", backgroundColor: "#ef4444", borderDash: [4,3], tension: 0.3, pointRadius: 2 },
    ]},
    options: {
      plugins: { legend: { position: "bottom", labels: { boxWidth: 10 } } },
      scales: {
        y:  { position: "left",  ticks: { callback: v => "$" + (v/1e6).toFixed(0) + "M" } },
        y1: { position: "right", ticks: { callback: v => v.toFixed(0) + "%" }, grid: { drawOnChartArea: false } },
      }
    }
  });
}

async function loadVendors() {
  const rows = await fetch("/api/vendor_costs").then(r => r.json());
  const months = Array.from(new Set(rows.map(r => r.month.slice(0,7)))).sort();
  const totals = {};
  rows.forEach(r => totals[r.vendor_name] = (totals[r.vendor_name]||0) + Number(r.cost_usd));
  const topVendors = Object.entries(totals).sort((a,b) => b[1]-a[1]).slice(0,6).map(x=>x[0]);
  const palette = ["#c8a951","#3b82f6","#10b981","#ef4444","#8b5cf6","#f59e0b"];
  const datasets = topVendors.map((v, i) => ({
    label: v, backgroundColor: palette[i % palette.length],
    data: months.map(m => { const r = rows.find(rr => rr.month.slice(0,7)===m && rr.vendor_name===v); return r ? Number(r.cost_usd) : 0; }),
  }));
  new Chart(document.getElementById("vendor-chart"), {
    type: "bar", data: { labels: months, datasets },
    options: {
      plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } } },
      scales: { x: { stacked: true }, y: { stacked: true, ticks: { callback: v => "$" + (v/1e3).toFixed(0) + "K" } } }
    }
  });
}

async function loadTco() {
  const r = await fetch("/api/tco").then(r => r.json());

  // --- TTM waterfall: Revenue → −Content → −Cloud → −Personnel → Operating margin ---
  const revenue = Number(r.revenue_usd);
  const content = Number(r.content_cost_usd);
  const cloud = Number(r.cloud_cost_usd);
  const personnel = Number(r.personnel_cost_usd);
  const opMargin = Number(r.operating_margin_usd);
  const labels = ["Revenue", "Content", "Cloud", "Personnel", "Operating margin"];
  let run = revenue;
  const bars = [[0, revenue]];                       // revenue
  bars.push([run - content, run]); run -= content;   // content
  bars.push([run - cloud, run]);   run -= cloud;      // cloud
  bars.push([run - personnel, run]); run -= personnel;// personnel
  bars.push([0, opMargin]);                           // operating margin (== run)
  const colors = ["#3b82f6", "#ef4444", "#f59e0b", "#8b5cf6", "#10b981"];
  new Chart(document.getElementById("tco-waterfall"), {
    type: "bar",
    data: { labels, datasets: [{ data: bars, backgroundColor: colors, borderWidth: 0 }] },
    options: {
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: {
          label: ctx => { const [lo, hi] = ctx.raw; return fmtUsd(Math.abs(hi - lo)); }
        } },
      },
      scales: { y: { ticks: { callback: v => "$" + (v/1e6).toFixed(0) + "M" } } },
    },
  });

  // --- Cloud provider mix (TTM) ---
  new Chart(document.getElementById("cloud-mix-chart"), {
    type: "doughnut",
    data: {
      labels: ["AWS", "Azure", "GCP"],
      datasets: [{
        data: [Number(r.cloud_cost_aws_usd), Number(r.cloud_cost_azure_usd), Number(r.cloud_cost_gcp_usd)],
        backgroundColor: ["#ff9900", "#0078d4", "#ea4335"], borderWidth: 0,
      }],
    },
    options: {
      cutout: "58%",
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } },
        tooltip: { callbacks: { label: ctx => `${ctx.label}: ${fmtUsd(ctx.parsed)}` } },
      },
    },
  });

  // --- Headcount stat ---
  document.getElementById("fte-stat").innerHTML =
    `<div class="text-3xl font-black text-beacon-gold">${fmtNum(Math.round(Number(r.personnel_fte)))}</div>
     <div class="text-[11px] uppercase tracking-widest text-db-text-muted mt-1">allocated FTE · Workday</div>
     <div class="text-[11px] text-db-text-muted mt-1">${fmtUsd(r.personnel_cost_usd)} fully-loaded (TTM)</div>`;
}

// ---- TCO product drill-down modal ----
const CAT_COLOR = { Content: "#ef4444", Cloud: "#f59e0b", Personnel: "#8b5cf6", "Operating margin": "#10b981" };

function closeTcoModal() {
  const m = document.getElementById("tco-modal");
  m.classList.add("hidden"); m.classList.remove("flex");
  if (tcoModalChart) { tcoModalChart.destroy(); tcoModalChart = null; }
}

async function openTcoModal(pid) {
  const modal = document.getElementById("tco-modal");
  const body = document.getElementById("tco-modal-body");
  body.innerHTML = `<div class="skeleton h-40"></div>`;
  modal.classList.remove("hidden"); modal.classList.add("flex");

  let d;
  try { d = await fetch(`/api/product_tco/${encodeURIComponent(pid)}`).then(r => r.json()); }
  catch (e) { body.innerHTML = `<div class="text-red-300 p-4">Failed to load: ${e}</div>`; return; }

  const t = d.totals || {};
  const tco = Number(t.total_tco_ttm_usd) || 0;
  const comps = d.components || [];

  const stat = (label, val) => `<div class="rounded-lg p-3 bg-white/5">
    <div class="text-[10px] uppercase tracking-widest text-db-text-muted">${label}</div>
    <div class="text-xl font-black mt-1">${val}</div></div>`;

  // Build the component list for a category. Cloud is rolled up by service category
  // (Compute/Storage/Networking/…) across providers; Content/Personnel by component.
  const catItems = (cat) => {
    const rows = comps.filter(c => c.cost_category === cat);
    if (cat === "Cloud") {
      const bySvc = {};
      rows.forEach(c => { const k = c.service_group || "Other"; bySvc[k] = (bySvc[k] || 0) + Number(c.cost_usd); });
      return Object.entries(bySvc).sort((a, b) => b[1] - a[1]).map(([label, cost]) => ({ label, cost, fte: null }));
    }
    return rows.map(c => ({ label: c.component, cost: Number(c.cost_usd), fte: (cat === "Personnel" ? c.fte : null) }));
  };

  let breakdown = "";
  ["Content", "Cloud", "Personnel"].forEach(cat => {
    const items = catItems(cat);
    if (!items.length) return;
    const sub = items.reduce((s, i) => s + i.cost, 0);
    const extra = (cat === "Cloud")
      ? `<div class="text-[11px] text-db-text-muted mb-2">by provider: AWS ${fmtUsd(t.cloud_cost_aws_ttm_usd)} · Azure ${fmtUsd(t.cloud_cost_azure_ttm_usd)} · GCP ${fmtUsd(t.cloud_cost_gcp_ttm_usd)}</div>`
      : "";
    breakdown += `<div class="mb-4">
      <div class="flex items-center justify-between mb-1">
        <span class="font-bold text-sm" style="color:${CAT_COLOR[cat]}">${cat}${cat === "Cloud" ? " · by service" : ""}</span>
        <span class="text-[12px] font-mono text-db-text-muted">${fmtUsd(sub)} · ${fmtPct(tco ? sub/tco : 0, 1)} of TCO</span>
      </div>${extra}`;
    items.forEach(it => {
      const w = sub > 0 ? (it.cost / sub * 100) : 0;
      const fteTxt = (it.fte != null) ? ` · ${Number(it.fte).toFixed(1)} FTE` : "";
      breakdown += `<div class="mb-1.5">
        <div class="flex justify-between text-[12px]"><span class="text-db-text-muted">${it.label}${fteTxt}</span><span>${fmtUsd(it.cost)}</span></div>
        <div class="h-1.5 rounded bg-white/10 mt-1"><div class="h-1.5 rounded" style="width:${w}%;background:${CAT_COLOR[cat]}"></div></div>
      </div>`;
    });
    breakdown += `</div>`;
  });

  body.innerHTML = `
    <div class="mb-1 text-[11px] uppercase tracking-widest text-db-text-muted">Total cost of ownership · trailing 12 months</div>
    <h2 class="text-2xl font-black mb-1">${t.product_name || pid}</h2>
    <div class="text-[12px] text-db-text-muted mb-4">${t.product_family || ""} · reads from
      <span class="font-mono">product_tco_monthly</span> + <span class="font-mono">product_cost_detail_monthly</span></div>
    <div class="grid grid-cols-2 md:grid-cols-5 gap-2 mb-6">
      ${stat("Revenue (TTM)", fmtUsd(t.revenue_ttm_usd))}
      ${stat("Gross margin", fmtPct(t.gross_margin_pct))}
      ${stat("Operating margin", fmtPct(t.operating_margin_pct))}
      ${stat("Total TCO", fmtUsd(t.total_tco_ttm_usd))}
      ${stat("Allocated FTE", fmtNum(Math.round(Number(t.personnel_fte || 0))))}
    </div>
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div>
        <div class="text-[11px] uppercase tracking-widest text-db-text-muted mb-3">Cost components rolled into TCO</div>
        ${breakdown || '<div class="text-db-text-muted text-sm">No cost components.</div>'}
      </div>
      <div>
        <div class="text-[11px] uppercase tracking-widest text-db-text-muted mb-3">Monthly cost stack vs. operating margin</div>
        <div class="h-[280px]"><canvas id="tco-modal-chart"></canvas></div>
      </div>
    </div>`;

  // Monthly stacked cost + operating margin (stacks to revenue)
  const tr = d.trend || [];
  const labels = tr.map(r => r.month.slice(0, 7));
  if (tcoModalChart) { tcoModalChart.destroy(); tcoModalChart = null; }
  tcoModalChart = new Chart(document.getElementById("tco-modal-chart"), {
    type: "bar",
    data: { labels, datasets: [
      { label: "Content",          data: tr.map(r => Number(r.content_cost_usd)),   backgroundColor: CAT_COLOR.Content,   stack: "s" },
      { label: "Cloud",            data: tr.map(r => Number(r.cloud_cost_usd)),     backgroundColor: CAT_COLOR.Cloud,     stack: "s" },
      { label: "Personnel",        data: tr.map(r => Number(r.personnel_cost_usd)), backgroundColor: CAT_COLOR.Personnel, stack: "s" },
      { label: "Operating margin", data: tr.map(r => Number(r.operating_margin_usd)), backgroundColor: CAT_COLOR["Operating margin"], stack: "s" },
    ]},
    options: {
      plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } } },
      scales: { x: { stacked: true }, y: { stacked: true, ticks: { callback: v => "$" + (v/1e6).toFixed(1) + "M" } } },
    },
  });
}

async function loadProductPl() {
  const rows = await fetch("/api/product_pl").then(r => r.json());

  // Color a value by margin % (green > 50%, amber 35-50%, red <35%)
  const marginColor = (m) => m > 0.5 ? "#10b981" : m > 0.35 ? "#f59e0b" : "#ef4444";

  // --- Revenue-by-product horizontal bar, colored by margin ---
  const sorted = [...rows].sort((a,b) => Number(b.revenue_ttm_usd) - Number(a.revenue_ttm_usd));
  new Chart(document.getElementById("product-revenue-chart"), {
    type: "bar",
    data: {
      labels: sorted.map(r => r.product_name),
      datasets: [{
        label: "TTM Revenue",
        data: sorted.map(r => Number(r.revenue_ttm_usd)),
        backgroundColor: sorted.map(r => marginColor(Number(r.margin_pct || 0))),
      }],
    },
    options: {
      indexAxis: "y",
      onClick: (evt, els) => { if (els.length) openTcoModal(sorted[els[0].index].product_id); },
      onHover: (evt, els) => { evt.native.target.style.cursor = els.length ? "pointer" : "default"; },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: {
          label: ctx => `${fmtUsd(ctx.parsed.x)} · margin ${fmtPct(Number(sorted[ctx.dataIndex].margin_pct), 1)} · click for TCO`
        } },
      },
      scales: { x: { ticks: { callback: v => "$" + (v/1e6).toFixed(1) + "M" } } },
    },
  });

  // --- Stacked decomposition: content + infra + margin per product ---
  new Chart(document.getElementById("product-decomp-chart"), {
    type: "bar",
    data: {
      labels: sorted.map(r => r.product_name),
      datasets: [
        { label: "Content cost",     data: sorted.map(r => Number(r.content_cost_ttm_usd)),     backgroundColor: "#ef4444" },
        { label: "Cloud cost",       data: sorted.map(r => Number(r.cloud_cost_ttm_usd)),       backgroundColor: "#f59e0b" },
        { label: "Personnel cost",   data: sorted.map(r => Number(r.personnel_cost_ttm_usd)),   backgroundColor: "#8b5cf6" },
        { label: "Operating margin", data: sorted.map(r => Number(r.operating_margin_ttm_usd)), backgroundColor: "#10b981" },
      ],
    },
    options: {
      indexAxis: "y",
      plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } } },
      scales: { x: { stacked: true, ticks: { callback: v => "$" + (v/1e6).toFixed(1) + "M" } },
                y: { stacked: true } },
    },
  });

  // --- Table with MoM % column ---
  document.getElementById("product-pl-body").innerHTML = rows.map(r => {
    const mPct = Number(r.margin_pct || 0);
    const opPct = Number(r.operating_margin_pct || 0);
    const opTone = opPct > 0.4 ? "good" : opPct > 0.25 ? "warn" : "bad";
    const mom = r.mom_pct_change;
    let momCell;
    if (mom == null) {
      momCell = `<span class="text-db-text-muted">—</span>`;
    } else {
      const v = Number(mom);
      const arrow = v >= 0 ? "▲" : "▼";
      const color = v >= 0 ? "text-emerald-300" : "text-red-300";
      momCell = `<span class="${color} font-bold">${arrow} ${(v*100).toFixed(1)}%</span>`;
    }
    return `<tr class="cursor-pointer hover:bg-white/5 transition" onclick="openTcoModal('${r.product_id}')" title="Click for TCO cost breakdown">
      <td class="p-2 font-bold text-beacon-gold">${r.product_name}</td>
      <td class="p-2 text-db-text-muted">${r.product_family}</td>
      <td class="p-2 text-right">${fmtUsd(r.revenue_ttm_usd)}</td>
      <td class="p-2 text-right">${momCell}</td>
      <td class="p-2 text-right text-db-text-muted">${fmtUsd(r.content_cost_ttm_usd)}</td>
      <td class="p-2 text-right text-db-text-muted">${fmtUsd(r.cloud_cost_ttm_usd)}</td>
      <td class="p-2 text-right text-db-text-muted">${fmtUsd(r.personnel_cost_ttm_usd)}</td>
      <td class="p-2 text-right text-db-text-muted">${fmtPct(mPct, 1)}</td>
      <td class="p-2 text-right"><span class="pill pill-${opTone}">${fmtPct(opPct, 1)}</span></td>
    </tr>`;
  }).join("");
}

async function loadAnomalies() {
  const rows = await fetch("/api/top_anomalies").then(r => r.json());
  const body = document.getElementById("anomaly-body");
  if (rows.error) { body.innerHTML = `<tr><td colspan="7" class="p-3 text-red-300 text-xs"><strong>API error (${rows.type||'error'}):</strong> ${rows.error}</td></tr>`; return; }
  if (!rows.length) { body.innerHTML = `<tr><td colspan="7" class="p-3 text-center text-db-text-muted">No anomalies flagged in the current month.</td></tr>`; return; }
  body.innerHTML = rows.map(r => {
    const statusTone = r.status === "Overage" ? "bad" :
                       r.status === "Inactive" ? "bad" :
                       r.status === "Under-utilized" ? "warn" : "good";
    const utilTone = r.utilization_pct >= 1.0 ? "bad" :
                     r.utilization_pct < 0.5 ? "warn" : "good";
    const renewalTone = r.renewal_status === "Up_For_Renewal" ? "bad" :
                       r.renewal_status === "Lost" ? "bad" :
                       r.renewal_status === "Renewed" ? "good" : "info";
    return `<tr title="MLflow run: ${r.model_run_id||'—'}">
      <td class="p-2 font-bold">${r.client_name}</td>
      <td class="p-2 text-db-text-muted">${r.segment} · ${r.tier}</td>
      <td class="p-2">${r.product_name}</td>
      <td class="p-2"><span class="pill pill-${statusTone}">${r.status}</span></td>
      <td class="p-2 text-right"><span class="pill pill-${utilTone}">${fmtPct(r.utilization_pct, 1)}</span></td>
      <td class="p-2"><span class="pill pill-${renewalTone}">${r.renewal_status||'—'}</span></td>
      <td class="p-2 text-right text-db-text-muted text-xs font-mono">${Number(r.anomaly_score).toFixed(3)}</td>
    </tr>`;
  }).join("");
}

document.addEventListener("DOMContentLoaded", () => {
  loadKpis(); loadTco(); loadTrend(); loadVendors(); loadProductPl(); loadAnomalies();
  document.getElementById("tco-modal-close").addEventListener("click", closeTcoModal);
  document.getElementById("tco-modal-backdrop").addEventListener("click", closeTcoModal);
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeTcoModal(); });
});
