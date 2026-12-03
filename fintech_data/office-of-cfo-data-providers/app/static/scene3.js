// Scene 3 — Vendor Cost Intelligence + Re-pricing scenario (dark mode).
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
  const r = await fetch("/api/vendor_kpis").then(r => r.json());
  document.getElementById("as-of").textContent = r.as_of_month || "—";
  document.getElementById("kpi-grid").innerHTML = [
    { label: "Vendor spend (TTM)",   value: fmtUsd(r.vendor_spend_ttm_usd), sub: "Across " + fmtNum(r.active_vendors) + " vendors", tone: "info" },
    { label: "Spend % of revenue",   value: fmtPct(r.spend_pct_of_revenue), sub: "Content cost ratio",
      tone: r.spend_pct_of_revenue > 0.45 ? "bad" : r.spend_pct_of_revenue > 0.30 ? "warn" : "good" },
    { label: "Last 3 mo spend",      value: fmtUsd(r.spend_last3_usd), sub: "QoQ " + fmtPct(r.spend_qoq_pct),
      tone: r.spend_qoq_pct > 0.05 ? "bad" : r.spend_qoq_pct > 0 ? "warn" : "good" },
    { label: "Active vendors",       value: fmtNum(r.active_vendors), sub: "Billing in TTM window", tone: "info" },
  ].map(kpiCard).join("");
}

async function loadVendorTrend() {
  const rows = await fetch("/api/vendor_costs").then(r => r.json());
  const months = Array.from(new Set(rows.map(r => r.month.slice(0,7)))).sort();
  const totals = {};
  rows.forEach(r => totals[r.vendor_name] = (totals[r.vendor_name]||0) + Number(r.cost_usd));
  const topVendors = Object.entries(totals).sort((a,b) => b[1]-a[1]).slice(0,6).map(x=>x[0]);
  const palette = ["#c8a951","#3b82f6","#10b981","#ef4444","#8b5cf6","#f59e0b"];
  const datasets = topVendors.map((v, i) => ({
    label: v, borderColor: palette[i%palette.length], backgroundColor: palette[i%palette.length],
    data: months.map(m => { const r = rows.find(rr => rr.month.slice(0,7)===m && rr.vendor_name===v); return r ? Number(r.cost_usd) : 0; }),
    tension: 0.2, fill: false, borderWidth: 2, pointRadius: 1,
  }));
  new Chart(document.getElementById("vendor-trend-chart"), {
    type: "line", data: { labels: months, datasets },
    options: { plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } } },
               scales: { y: { ticks: { callback: v => "$"+(v/1e3).toFixed(0)+"K" } } } }
  });
}

async function loadVendorShare() {
  const rows = await fetch("/api/vendor_share").then(r => r.json());
  document.getElementById("vendor-count").textContent = rows.length;
  const top = rows.slice(0, 8);
  const palette = ["#c8a951","#3b82f6","#10b981","#ef4444","#8b5cf6","#f59e0b","#06b6d4","#f97316"];
  new Chart(document.getElementById("vendor-share-chart"), {
    type: "doughnut",
    data: { labels: top.map(r => r.vendor_name),
            datasets: [{ data: top.map(r => Number(r.cost_ttm)), backgroundColor: palette, borderColor: "#071519", borderWidth: 2 }] },
    options: { plugins: { legend: { position: "right", labels: { font: { size: 10 }, boxWidth: 10 } },
               tooltip: { callbacks: { label: ctx => `${ctx.label}: ${fmtUsd(ctx.parsed)}` } } } },
  });
}

async function loadForecast() {
  const rows = await fetch("/api/vendor_forecast").then(r => r.json());
  const months = Array.from(new Set(rows.map(r => r.month.slice(0,7)))).sort();
  const totals = {};
  rows.forEach(r => totals[r.vendor_name] = (totals[r.vendor_name]||0) + Number(r.forecast_cost_usd));
  const topVendors = Object.entries(totals).sort((a,b) => b[1]-a[1]).slice(0,5).map(x=>x[0]);
  const palette = ["#c8a951","#3b82f6","#10b981","#ef4444","#8b5cf6"];
  const datasets = topVendors.map((v, i) => ({
    label: v, borderColor: palette[i], backgroundColor: palette[i], borderDash: [4,4],
    data: months.map(m => { const r = rows.find(rr => rr.month.slice(0,7)===m && rr.vendor_name===v); return r ? Number(r.forecast_cost_usd) : null; }),
    tension: 0.2, pointRadius: 2,
  }));
  new Chart(document.getElementById("forecast-chart"), {
    type: "line", data: { labels: months, datasets },
    options: { plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } } },
               scales: { y: { ticks: { callback: v => "$"+(v/1e3).toFixed(0)+"K" } } } }
  });
}

// ---- Multi-factor what-if (content/vendor + cloud-by-service + personnel) ----
async function loadWhatifOptions() {
  const o = await fetch("/api/whatif_options").then(r => r.json());
  const vsel = document.getElementById("wi-vendor");
  vsel.innerHTML = `<option value="ALL">All content vendors</option>` +
    (o.vendors || []).map(v => `<option value="${v}">${v}</option>`).join("");
  const gm = (o.vendors || []).find(v => v.startsWith("GlobalMarket"));
  if (gm) vsel.value = gm;
  const csel = document.getElementById("wi-cloud");
  csel.innerHTML = `<option value="ALL">All cloud services</option>` +
    (o.cloud_services || []).map(s => `<option value="${s}">${s}</option>`).join("");
}

let wiWaterfall = null;
function renderWaterfall(r) {
  let run = r.operating_income_before;
  const steps = [["Operating income", [0, run], "#3b82f6"]];
  r.levers.forEach(l => {
    const next = run - l.impact;                       // cost up (impact>0) lowers income
    const color = l.impact > 0 ? "#ef4444" : (l.impact < 0 ? "#10b981" : "#475569");
    steps.push([l.name, [Math.min(run, next), Math.max(run, next)], color]);
    run = next;
  });
  steps.push(["New op income", [0, r.operating_income_after], "#c8a951"]);
  if (wiWaterfall) wiWaterfall.destroy();
  wiWaterfall = new Chart(document.getElementById("wi-waterfall"), {
    type: "bar",
    data: { labels: steps.map(s => s[0]),
            datasets: [{ data: steps.map(s => s[1]), backgroundColor: steps.map(s => s[2]), borderWidth: 0 }] },
    options: {
      plugins: { legend: { display: false },
        tooltip: { callbacks: { label: ctx => fmtUsd(Math.abs(ctx.raw[1] - ctx.raw[0])) } } },
      scales: { x: { ticks: { font: { size: 9 } } },
                y: { ticks: { callback: v => "$" + (v/1e6).toFixed(1) + "M" } } },
    },
  });
}

async function runWhatif() {
  const val = (id) => document.getElementById(id).value;
  const btn = document.getElementById("wi-run");
  btn.disabled = true; btn.textContent = "Recomputing…";
  const qs = new URLSearchParams({
    vendor: val("wi-vendor"), vendor_pct: val("wi-vendor-pct"),
    cloud_service: val("wi-cloud"), cloud_pct: val("wi-cloud-pct"),
    personnel_pct: val("wi-personnel-pct"),
  });
  let r;
  try { r = await fetch("/api/whatif_scenario?" + qs).then(x => x.json()); }
  finally { btn.disabled = false; btn.textContent = "Recompute operating margin"; }
  if (r.error) return;

  document.getElementById("wi-output").classList.remove("hidden");
  const dIncome = r.operating_income_after - r.operating_income_before;
  const tone = dIncome >= 0 ? "good" : (dIncome < -0.02 * r.revenue_ttm ? "bad" : "warn");
  document.getElementById("wi-kpis").innerHTML = [
    { label: "Operating income · before", value: fmtUsd(r.operating_income_before), sub: fmtPct(r.operating_margin_before) + " margin", tone: "info" },
    { label: "Operating income · after",  value: fmtUsd(r.operating_income_after),  sub: fmtPct(r.operating_margin_after) + " margin", tone },
    { label: "Δ Operating income",        value: (dIncome >= 0 ? "+" : "") + fmtUsd(dIncome), sub: "Combined lever impact", tone },
    { label: "Margin after",              value: fmtPct(r.operating_margin_after), sub: "vs " + fmtPct(r.operating_margin_before) + " before", tone },
  ].map(kpiCard).join("");

  document.getElementById("wi-levers").innerHTML = r.levers.map(l => {
    const incomeImpact = -l.impact;                    // effect on operating income
    const cls = l.pct === 0 ? "text-db-text-muted" : (incomeImpact < 0 ? "text-red-300" : "text-emerald-300");
    return `<tr>
      <td class="p-2 font-bold text-beacon-gold">${l.name}</td>
      <td class="p-2 text-db-text-muted">${l.target}</td>
      <td class="p-2 text-right text-db-text-muted">${fmtUsd(l.base)}</td>
      <td class="p-2 text-right">${(l.pct >= 0 ? "+" : "") + (l.pct * 100).toFixed(0)}%</td>
      <td class="p-2 text-right ${cls}">${l.pct === 0 ? "—" : (incomeImpact >= 0 ? "+" : "") + fmtUsd(incomeImpact)}</td>
    </tr>`;
  }).join("");

  // Affected products — which products actually move, and by how much.
  const prods = r.products || [];
  document.getElementById("wi-products-count").textContent = prods.length;
  const body = document.getElementById("wi-products");
  if (!prods.length) {
    body.innerHTML = `<tr><td colspan="7" class="p-3 text-center text-db-text-muted">No products affected — set a non-zero change on at least one lever.</td></tr>`;
  } else {
    // Sub-label breaking the cost Δ into its content / cloud / personnel parts.
    const part = (v) => (v ? (v >= 0 ? "+" : "") + fmtUsd(v) : "—");
    // "Moved by" chips: which lever(s) actually move this product (non-zero delta).
    const chip = (label, on, color) => on
      ? `<span class="inline-block text-[9px] font-bold px-1.5 py-0.5 rounded-full mr-1" style="background:${color}22;color:${color};border:1px solid ${color}66">${label}</span>`
      : "";
    const movedBy = (p) =>
      chip("Content", Math.abs(p.content_delta) >= 1, "#f59e0b") +
      chip("Cloud", Math.abs(p.cloud_delta) >= 1, "#3b82f6") +
      chip("People", Math.abs(p.personnel_delta) >= 1, "#8b5cf6");
    body.innerHTML = prods.map(p => {
      const dpp = (p.op_margin_after - p.op_margin_before) * 100;
      const tone = dpp < -1 ? "bad" : dpp < 0 ? "warn" : "good";
      return `<tr>
        <td class="p-2">
          <div class="font-bold text-beacon-gold">${p.product_name}</div>
          <div class="mt-1">${movedBy(p)}</div>
        </td>
        <td class="p-2 text-db-text-muted">${p.product_family}</td>
        <td class="p-2 text-right">${fmtUsd(p.revenue_ttm)}</td>
        <td class="p-2 text-right">${fmtPct(p.op_margin_before, 1)}</td>
        <td class="p-2 text-right ${p.cost_delta >= 0 ? "text-red-300" : "text-emerald-300"}">
          ${(p.cost_delta >= 0 ? "+" : "") + fmtUsd(p.cost_delta)}
          <span class="block text-[10px] text-db-text-muted">${part(p.content_delta)} / ${part(p.cloud_delta)} / ${part(p.personnel_delta)}</span>
        </td>
        <td class="p-2 text-right font-bold">${fmtPct(p.op_margin_after, 1)}</td>
        <td class="p-2 text-right"><span class="pill pill-${tone}">${(dpp >= 0 ? "+" : "") + dpp.toFixed(1)}pp</span></td>
      </tr>`;
    }).join("");
  }

  renderWaterfall(r);
}

document.addEventListener("DOMContentLoaded", async () => {
  loadKpis(); loadVendorTrend(); loadVendorShare(); loadForecast();
  await loadWhatifOptions();
  const wireSlider = (id, lbl) => {
    const el = document.getElementById(id), out = document.getElementById(lbl);
    const upd = () => out.textContent = (el.value >= 0 ? "+" : "") + el.value + "%";
    el.addEventListener("input", upd); upd();
  };
  wireSlider("wi-vendor-pct", "wi-vendor-pct-lbl");
  wireSlider("wi-cloud-pct", "wi-cloud-pct-lbl");
  wireSlider("wi-personnel-pct", "wi-personnel-pct-lbl");
  document.getElementById("wi-run").addEventListener("click", runWhatif);
});
