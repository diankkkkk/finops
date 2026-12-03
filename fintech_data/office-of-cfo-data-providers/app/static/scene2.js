// Scene 2 — Usage & Leakage (dark mode).
Chart.defaults.color = 'rgba(238,237,233,0.6)';
Chart.defaults.borderColor = 'rgba(238,237,233,0.08)';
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

function kpiCard({ label, value, sub, tone }) {
  return `<div class="kpi-card ${tone} rounded-lg p-4">
    <div class="text-[10px] uppercase tracking-widest text-db-text-muted">${label}</div>
    <div class="text-2xl font-black mt-2">${value}</div>
    <div class="mt-2 text-[11px] text-db-text-muted">${sub}</div>
  </div>`;
}

async function loadKpis() {
  const r = await fetch("/api/usage_kpis").then(r => r.json());
  document.getElementById("as-of").textContent = r.as_of_month || "—";
  document.getElementById("kpi-grid").innerHTML = [
    { label: "Revenue leakage (TTM)", value: fmtUsd(r.leakage_ttm_usd),  sub: "Unbilled overage", tone: r.leakage_ttm_usd > 0 ? "warn" : "good" },
    { label: "Clients in overage",    value: fmtNum(r.clients_in_overage), sub: "Of " + fmtNum(r.clients_total) + " total", tone: "warn" },
    { label: "Under-utilized",        value: fmtNum(r.clients_under_utilized), sub: "Upsell candidates", tone: "info" },
    { label: "ML-flagged rows",       value: fmtNum(r.ml_flagged_rows),    sub: "overage_anomaly_detector", tone: "warn" },
    { label: "Total clients",         value: fmtNum(r.clients_total),      sub: "Active in TTM window", tone: "good" },
  ].map(kpiCard).join("");
}

async function loadUtilChart() {
  const rows = await fetch("/api/utilization_distribution").then(r => r.json());
  const labels = rows.map(r => r.bucket);
  const data = rows.map(r => Number(r.n));
  const colors = labels.map(l => (l === "100–125%" || l === "125%+") ? "#ef4444" : l === "< 25%" ? "#f59e0b" : "#3b82f6");
  new Chart(document.getElementById("util-chart"), {
    type: "bar", data: { labels, datasets: [{ data, backgroundColor: colors }] },
    options: { plugins: { legend: { display: false } } },
  });
}

async function loadSegChart() {
  const rows = await fetch("/api/leakage_by_segment").then(r => r.json());
  new Chart(document.getElementById("seg-chart"), {
    type: "bar",
    data: { labels: rows.map(r => r.segment),
            datasets: [{ label: "Leakage $", data: rows.map(r => Number(r.leakage_usd)), backgroundColor: "#c8a951" }] },
    options: { indexAxis: "y", plugins: { legend: { display: false } },
               scales: { x: { ticks: { callback: v => "$" + (v/1e3).toFixed(0) + "K" } } } }
  });
}

async function loadLeakers() {
  const rows = await fetch("/api/top_leakers").then(r => r.json());
  const body = document.getElementById("leakers-body");
  if (rows.error) { body.innerHTML = `<tr><td colspan="8" class="p-3 text-red-300 text-xs"><strong>API error (${rows.type||'error'}):</strong> ${rows.error}</td></tr>`; return; }
  if (!rows.length) { body.innerHTML = `<tr><td colspan="8" class="p-3 text-center text-db-text-muted">No leakers in current month.</td></tr>`; return; }
  body.innerHTML = rows.map(r => {
    const util = Number(r.utilization_pct || 0);
    const renewalTone = r.renewal_status === "Up_For_Renewal" ? "bad" : r.renewal_status === "Lost" ? "bad" : r.renewal_status === "Renewed" ? "good" : "info";
    return `<tr title="MLflow run: ${r.model_run_id||'—'}">
      <td class="p-2 font-bold">${r.client_name}</td>
      <td class="p-2 text-db-text-muted">${r.segment} · ${r.tier}</td>
      <td class="p-2">${r.product_name}</td>
      <td class="p-2 text-right"><span class="pill pill-${util > 1.0 ? 'bad' : util < 0.5 ? 'warn' : 'good'}">${fmtPct(util, 0)}</span></td>
      <td class="p-2 text-right">${fmtNum(r.overage_calls)}</td>
      <td class="p-2 text-right font-bold">${fmtUsd(r.leakage_revenue_usd)}</td>
      <td class="p-2"><span class="pill pill-${renewalTone}">${r.renewal_status || '—'}</span></td>
      <td class="p-2 text-right text-xs text-db-text-muted">${r.anomaly_score != null ? Number(r.anomaly_score).toFixed(3) : '—'}</td>
    </tr>`;
  }).join("");
}

document.addEventListener("DOMContentLoaded", () => { loadKpis(); loadUtilChart(); loadSegChart(); loadLeakers(); });
