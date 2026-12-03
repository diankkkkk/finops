// Revenue Assurance scene (dark mode).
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

const STATUS_COLOR = {
  "Aligned": "#10b981", "Under-billed": "#f59e0b", "Over-billed": "#ef4444",
  "Disputed": "#8b5cf6", "Open": "#3b82f6",
};
const STATUS_TONE = {
  "Aligned": "good", "Under-billed": "warn", "Over-billed": "bad", "Disputed": "bad", "Open": "info",
};

function kpiCard({ label, value, sub, tone }) {
  return `<div class="kpi-card ${tone||''} rounded-lg p-4">
    <div class="text-[10px] uppercase tracking-widest text-db-text-muted">${label}</div>
    <div class="text-2xl font-black mt-2">${value}</div>
    <div class="mt-2 text-[11px] text-db-text-muted">${sub}</div>
  </div>`;
}

async function loadAssuranceKpis() {
  const r = await fetch("/api/assurance_kpis").then(r => r.json());
  const asOf = document.getElementById("as-of");
  if (asOf) asOf.textContent = r.as_of_month || "—";
  document.getElementById("assurance-kpi-grid").innerHTML = [
    { label: "Invoiced (TTM)",     value: fmtUsd(r.invoiced_ttm_usd), sub: "Billed to clients", tone: "info" },
    { label: "Recognized (TTM)",   value: fmtUsd(r.recognized_ttm_usd), sub: "GL revenue", tone: "info" },
    { label: "Unbilled overage",   value: fmtUsd(r.unbilled_ttm_usd),
      sub: "Leakage — not invoiced", tone: r.unbilled_ttm_usd > 0 ? "warn" : "good" },
    { label: "Disputed",           value: fmtUsd(r.disputed_ttm_usd),
      sub: "Invoices in dispute", tone: r.disputed_ttm_usd > 0 ? "bad" : "good" },
    { label: "Billing accuracy",   value: fmtPct(r.billing_accuracy_pct),
      sub: "Lines reconciled clean",
      tone: (r.billing_accuracy_pct > 0.9 ? "good" : r.billing_accuracy_pct > 0.75 ? "warn" : "bad") },
    { label: "Exceptions",         value: (r.exception_count == null ? "—" : Number(r.exception_count).toLocaleString()),
      sub: "Lines needing review", tone: "warn" },
  ].map(kpiCard).join("");
}

async function loadAssuranceStatus() {
  const rows = await fetch("/api/assurance_status").then(r => r.json());
  new Chart(document.getElementById("assurance-status-chart"), {
    type: "doughnut",
    data: {
      labels: rows.map(r => r.reconciliation_status),
      datasets: [{
        data: rows.map(r => Number(r.exposure_usd)),
        backgroundColor: rows.map(r => STATUS_COLOR[r.reconciliation_status] || "#94a3b8"),
        borderWidth: 0,
      }],
    },
    options: {
      cutout: "58%",
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } },
        tooltip: { callbacks: {
          label: ctx => `${ctx.label}: ${fmtUsd(ctx.parsed)} (${Number(rows[ctx.dataIndex].line_count).toLocaleString()} lines)`
        } },
      },
    },
  });
}

async function loadAssuranceTrend() {
  const rows = await fetch("/api/assurance_trend").then(r => r.json());
  const labels = rows.map(r => r.month.slice(0,7));
  new Chart(document.getElementById("assurance-trend-chart"), {
    type: "bar",
    data: { labels, datasets: [
      { label: "Recognized", data: rows.map(r => Number(r.recognized_usd)), backgroundColor: "rgba(59,130,246,0.7)" },
      { label: "Invoiced",   data: rows.map(r => Number(r.invoiced_usd)),   backgroundColor: "rgba(16,185,129,0.7)" },
      { type: "line", label: "Unbilled overage", data: rows.map(r => Number(r.unbilled_usd)),
        borderColor: "#f59e0b", backgroundColor: "#f59e0b", borderWidth: 2, pointRadius: 0, tension: 0.3 },
    ]},
    options: {
      plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 } } } },
      scales: { y: { ticks: { callback: v => "$" + (v/1e6).toFixed(1) + "M" } } },
    },
  });
}

async function loadAssuranceExceptions() {
  const rows = await fetch("/api/assurance_exceptions").then(r => r.json());
  const body = document.getElementById("assurance-exceptions-body");
  if (rows.error) { body.innerHTML = `<tr><td colspan="8" class="p-3 text-red-300 text-xs"><strong>API error:</strong> ${rows.error}</td></tr>`; return; }
  if (!rows.length) { body.innerHTML = `<tr><td colspan="8" class="p-3 text-center text-db-text-muted">No exceptions in the current month.</td></tr>`; return; }
  body.innerHTML = rows.map(r => {
    const st = r.reconciliation_status;
    const delta = Number(r.billing_variance_usd);
    return `<tr>
      <td class="p-2 font-bold">${r.client_name}</td>
      <td class="p-2 text-db-text-muted">${r.segment} · ${r.tier}</td>
      <td class="p-2">${r.product_name}</td>
      <td class="p-2"><span class="pill pill-${STATUS_TONE[st]||'info'}">${st}</span></td>
      <td class="p-2 text-right text-db-text-muted">${fmtUsd(r.recognized_usd)}</td>
      <td class="p-2 text-right">${fmtUsd(r.invoiced_usd)}</td>
      <td class="p-2 text-right ${r.unbilled_overage_usd > 0 ? 'text-amber-300' : 'text-db-text-muted'}">${fmtUsd(r.unbilled_overage_usd)}</td>
      <td class="p-2 text-right ${delta > 0 ? 'text-red-300' : delta < 0 ? 'text-emerald-300' : 'text-db-text-muted'}">${fmtUsd(delta)}</td>
    </tr>`;
  }).join("");
}

document.addEventListener("DOMContentLoaded", () => {
  loadAssuranceKpis(); loadAssuranceStatus(); loadAssuranceTrend(); loadAssuranceExceptions();
});
