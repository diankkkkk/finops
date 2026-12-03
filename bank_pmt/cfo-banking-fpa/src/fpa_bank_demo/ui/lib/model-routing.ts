/**
 * Frontend mirror of the backend's _MODEL_REGISTRY routing in fpa_facade.py.
 * Maps an assumption metric_name to the forecast KPIs it would move when its
 * slider is dragged. Used by the assumption-card hover/active highlight on the
 * Forecast Output Panel.
 *
 * Keep this in sync with `_MODEL_REGISTRY` in src/fpa_bank_demo/backend/fpa_facade.py.
 */
export const ASSUMPTION_TO_KPIS: Record<string, string[]> = {
  // ---------- NCO model surface ----------
  "Unemployment rate": [
    "Losses / NCO ($)",
    "Provision ($)",
    "Net income ($)",
    "Active accounts",
    "Balances / receivables ($)",
  ],
  "GDP growth": [
    "Losses / NCO ($)",
    "Provision ($)",
    "Net income ($)",
    "Purchase volume ($)",
    "Interchange income ($)",
    "Other fee income ($)",
  ],
  "Cost of funds (COF)": [
    "Losses / NCO ($)",
    "Provision ($)",
    "Net income ($)",
    "Interest income ($)",
    "Interest expense / COF ($)",
    "NIM %",
  ],
  "Roll rates (current → 30+ DPD)": [
    "Losses / NCO ($)",
    "Provision ($)",
    "Net income ($)",
  ],
  "Balances / receivables ($)": [
    "Losses / NCO ($)",
    "Provision ($)",
    "Net income ($)",
    "Interest income ($)",
    "Interest expense / COF ($)",
    "NIM %",
    "Purchase volume ($)",
    "Interchange income ($)",
    "Other fee income ($)",
  ],
  "Active accounts": [
    "Losses / NCO ($)",
    "Provision ($)",
    "Net income ($)",
    "Purchase volume ($)",
    "Interchange income ($)",
    "Other fee income ($)",
  ],

  // ---------- NIM model surface ----------
  "Benchmark interest rate (Fed path)": [
    "Interest income ($)",
    "Interest expense / COF ($)",
    "NIM %",
  ],
  "FTP (transfer pricing) — card receivables": [
    "Interest income ($)",
    "Interest expense / COF ($)",
    "NIM %",
  ],
  "Deposit beta assumptions": [
    "Interest income ($)",
    "Interest expense / COF ($)",
    "NIM %",
  ],

  // ---------- Acquisition model surface ----------
  "Attrition rate": ["Active accounts", "Balances / receivables ($)"],
  "New accounts (portfolio-level)": ["Active accounts", "Balances / receivables ($)"],
  "Activation rate (new accounts)": ["Active accounts", "Balances / receivables ($)"],

  // ---------- Spend model surface ----------
  "Disposable personal income (DPI)": [
    "Purchase volume ($)",
    "Interchange income ($)",
    "Other fee income ($)",
  ],
  "Spend per active account": [
    "Purchase volume ($)",
    "Interchange income ($)",
    "Other fee income ($)",
  ],
  "Interchange rate (effective)": [
    "Purchase volume ($)",
    "Interchange income ($)",
    "Other fee income ($)",
  ],

  // ---------- Rewards model surface ----------
  "Rewards expense (contra revenue)": ["Rewards expense ($)"],
};

/** Resolve an assumption's metric_name to the set of KPIs it would move. */
export function kpisForAssumption(metricName: string | null | undefined): Set<string> {
  if (!metricName) return new Set();
  return new Set(ASSUMPTION_TO_KPIS[metricName] ?? []);
}
