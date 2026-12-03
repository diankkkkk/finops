// Scene 0 — FP&A CFO Morning View (dark mode).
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

const FN_COLOR = {
  "Content Acquisition": "#ef4444",
  "Cloud Infrastructure": "#f59e0b",
  "R&D / Product Engineering": "#8b5cf6",
  "Customer Support": "#06b6d4",
  "Sales & Marketing": "#3b82f6",
  "G&A": "#94a3b8",
};

function kpiCard({ label, value, sub, tone, info }) {
  const infoIcon = info ? `<span class="group relative inline-flex items-center">
      <svg class="w-3 h-3 text-db-text-muted/60 hover:text-beacon-gold cursor-help" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
      <span class="pointer-events-none hidden group-hover:block absolute left-1/2 -translate-x-1/2 top-5 z-30 w-56 p-2.5 rounded-lg bg-db-navy-deep border border-db-border-strong text-[10px] text-db-text-muted normal-case tracking-normal font-normal leading-relaxed shadow-2xl">${info}</span>
    </span>` : "";
  return `<div class="kpi-card ${tone||''} rounded-lg p-4">
    <div class="flex items-center gap-1">
      <div class="text-[10px] uppercase tracking-widest text-db-text-muted">${label}</div>
      ${infoIcon}
    </div>
    <div class="text-2xl font-black mt-2">${value}</div>
    <div class="mt-2 text-[11px] text-db-text-muted">${sub}</div>
  </div>`;
}

async function loadFpaKpis() {
  const r = await fetch("/api/fpa_kpis").then(r => r.json());
  const asOf = document.getElementById("as-of");
  if (asOf) asOf.textContent = r.as_of_month || "—";
  // Over budget (positive variance) is unfavorable for a cost line.
  const varPct = Number(r.plan_variance_pct);
  document.getElementById("fpa-kpi-grid").innerHTML = [
    { label: "Revenue (TTM)",      value: fmtUsd(r.revenue_ttm_usd), sub: "Management-company view", tone: "info",
      info: "Recognized product revenue over the trailing 12 months (TTM). Sum of monthly revenue across all products (product_pl_monthly)." },
    { label: "Total OpEx (TTM)",   value: fmtUsd(r.opex_ttm_usd), sub: "All functions", tone: "info",
      info: "Total operating expense over the trailing 12 months across every function — Content Acquisition, Cloud Infrastructure, R&D, Customer Support, Sales & Marketing, and G&A (fpa_expense_monthly actuals)." },
    { label: "Operating income",   value: fmtUsd(r.operating_income_usd),
      sub: fmtPct(r.operating_margin_pct) + " margin",
      tone: (r.operating_margin_pct > 0.4 ? "good" : r.operating_margin_pct > 0.25 ? "warn" : "bad"),
      info: "Fully-loaded: Revenue (TTM) − Total OpEx (TTM), i.e. after S&M and G&A. Margin = operating income ÷ revenue. This is lower than the product-level operating margin on the Product P&L page, which excludes corporate S&M/G&A." },
    { label: "Plan variance",      value: (varPct >= 0 ? "+" : "") + fmtPct(r.plan_variance_pct),
      sub: fmtUsd(r.plan_variance_usd) + " vs budget",
      tone: (varPct <= 0.0 ? "good" : varPct < 0.03 ? "warn" : "bad"),
      info: "Actual OpEx vs the approved budget, TTM. % = (Actual − Budget) ÷ Budget; $ = Actual − Budget. Positive (red) means over budget; negative (green) means under." },
    { label: "Forecast (TTM)",     value: fmtUsd(r.forecast_ttm_usd), sub: "Re-forecast opex", tone: "info",
      info: "Latest re-forecast of trailing-12-month operating expense (fpa_expense_monthly forecast) — the current expectation, which may differ from both actuals and the original budget." },
    { label: "Budget (TTM)",       value: fmtUsd(r.budget_ttm_usd), sub: "Approved plan", tone: "info",
      info: "The approved operating-expense plan for the trailing 12 months (fpa_expense_monthly budget). The baseline that Plan variance is measured against." },
    { label: "Platform headcount", value: fmtNum(Math.round(Number(r.personnel_fte || 0))),
      sub: "Allocated FTE · Workday", tone: "info",
      info: "Full-time-equivalent headcount allocated to the platform in the current month, sourced from Workday (product_tco_monthly). A point-in-time count, not a TTM sum." },
    { label: "OpEx / revenue",     value: fmtPct(r.opex_ttm_usd / r.revenue_ttm_usd),
      sub: "Cost ratio", tone: "info",
      info: "Cost efficiency ratio: Total OpEx (TTM) ÷ Revenue (TTM). Lower is better; it is the inverse complement of operating margin (OpEx/Revenue + operating margin ≈ 100%)." },
  ].map(kpiCard).join("");
}

async function loadFpaExpense() {
  const rows = await fetch("/api/fpa_expense").then(r => r.json());

  // Variance-by-function horizontal bar (favorable green / unfavorable red)
  new Chart(document.getElementById("fpa-variance-chart"), {
    type: "bar",
    data: {
      labels: rows.map(r => r.function),
      datasets: [{
        data: rows.map(r => Number(r.variance_usd)),
        backgroundColor: rows.map(r => Number(r.variance_usd) > 0 ? "#ef4444" : "#10b981"),
      }],
    },
    options: {
      indexAxis: "y",
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: {
          label: ctx => `${fmtUsd(ctx.parsed.x)} · ${fmtPct(Number(rows[ctx.dataIndex].variance_pct),1)} vs budget`
        } },
      },
      scales: { x: { ticks: { callback: v => "$" + (v/1e6).toFixed(1) + "M" } } },
    },
  });

  document.getElementById("fpa-expense-body").innerHTML = rows.map(r => {
    const v = Number(r.variance_usd);
    const tone = v <= 0 ? "good" : (Number(r.variance_pct) < 0.03 ? "warn" : "bad");
    const arrow = v > 0 ? "▲" : "▼";
    return `<tr>
      <td class="p-2 font-bold"><span class="inline-block w-2 h-2 rounded-full mr-2" style="background:${FN_COLOR[r.function]||'#94a3b8'}"></span>${r.function}</td>
      <td class="p-2 text-right">${fmtUsd(r.actual_usd)}</td>
      <td class="p-2 text-right text-db-text-muted">${fmtUsd(r.budget_usd)}</td>
      <td class="p-2 text-right text-db-text-muted">${fmtUsd(r.forecast_usd)}</td>
      <td class="p-2 text-right">${fmtUsd(r.variance_usd)}</td>
      <td class="p-2 text-right"><span class="pill pill-${tone}">${arrow} ${fmtPct(Math.abs(Number(r.variance_pct)),1)}</span></td>
      <td class="p-2 text-[11px] text-db-text-muted max-w-[380px] leading-snug" id="insight-${fnSlug(r.function)}">
        <span class="inline-flex items-center gap-1.5 text-db-text-muted/70"><span class="skeleton inline-block w-24 h-3"></span></span>
      </td>
    </tr>`;
  }).join("");
}

const fnSlug = (s) => (s || "").replace(/[^a-z0-9]/gi, "").toLowerCase();

// FP&A AI insight — LLM-generated (ai_query) variance narrative per function. Loads after the
// table so the numbers are never blocked on model latency; fills each row's insight cell in place.
async function loadFpaInsights() {
  try {
    const rows = await fetch("/api/fpa_insights").then(r => r.json());
    if (rows.error) {
      document.querySelectorAll('[id^="insight-"]').forEach(td => {
        td.innerHTML = `<span class="text-db-text-muted/60 italic">insight unavailable</span>`;
      });
      console.warn("fpa_insights error:", rows.error);
      return;
    }
    rows.forEach(r => {
      const td = document.getElementById(`insight-${fnSlug(r.function)}`);
      if (td) td.innerHTML = `<span class="text-beacon-gold-soft/90">${(r.insight || "").trim() || "—"}</span>`;
    });
    // Any row the model didn't cover (shouldn't happen) gets a dash instead of a stuck spinner.
    document.querySelectorAll('[id^="insight-"]').forEach(td => {
      if (td.querySelector(".skeleton")) td.innerHTML = `<span class="text-db-text-muted/60">—</span>`;
    });
  } catch (e) {
    document.querySelectorAll('[id^="insight-"]').forEach(td => {
      td.innerHTML = `<span class="text-db-text-muted/60 italic">insight unavailable</span>`;
    });
    console.warn("fpa_insights failed:", e);
  }
}

async function loadFpaTrend() {
  const rows = await fetch("/api/fpa_trend").then(r => r.json());
  const months = Array.from(new Set(rows.map(r => r.month.slice(0,7)))).sort();
  const functions = Array.from(new Set(rows.map(r => r.function)));
  const datasets = functions.map(fn => ({
    label: fn, stack: "opex", backgroundColor: FN_COLOR[fn] || "#94a3b8",
    data: months.map(m => {
      const row = rows.find(r => r.month.slice(0,7) === m && r.function === fn);
      return row ? Number(row.actual_usd) : 0;
    }),
  }));
  // budget + revenue lines (one value per month)
  const monthMeta = m => rows.find(r => r.month.slice(0,7) === m) || {};
  datasets.push({
    type: "line", label: "OpEx budget", stack: undefined,
    data: months.map(m => Number(monthMeta(m).opex_budget || 0)),
    borderColor: "#eeede9", borderDash: [5,3], borderWidth: 1.5, pointRadius: 0, tension: 0.2,
  });
  datasets.push({
    type: "line", label: "Revenue", stack: undefined,
    data: months.map(m => Number(monthMeta(m).revenue_usd || 0)),
    borderColor: "#c8a951", borderWidth: 2, pointRadius: 0, tension: 0.2,
  });
  new Chart(document.getElementById("fpa-trend-chart"), {
    type: "bar",
    data: { labels: months, datasets },
    options: {
      plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 9 } } } },
      scales: { x: { stacked: true }, y: { stacked: true, ticks: { callback: v => "$" + (v/1e6).toFixed(0) + "M" } } },
    },
  });
}

document.addEventListener("DOMContentLoaded", () => {
  loadFpaKpis();
  loadFpaTrend();
  // Render the variance table first, then fill the AI-insight cells once they exist in the DOM.
  loadFpaExpense().then(loadFpaInsights);
});
