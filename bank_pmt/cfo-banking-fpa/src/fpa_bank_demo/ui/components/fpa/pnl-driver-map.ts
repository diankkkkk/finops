/**
 * Maps each Full P&L row to the assumption-workspace metrics that drive it.
 *
 * Used by the click-through investigation flow: when a CFO clicks a P&L row in the
 * Full P&L view, the vs Key Assumptions tab opens filtered to just these driver
 * assumptions — answering "why is this line off?" in one gesture.
 *
 * Keys here MUST match the `line_item` strings in `offline_fixtures.py:pnl_lines()`.
 * Values MUST match the `metric_name` strings in `assumption_seed.py`.
 */
export const PNL_DRIVER_MAP: Record<string, string[]> = {
  "Interest income": [
    "Balance per active account",
    "Utilization rate (% of line used)",
    "New accounts (portfolio-level)",
    "Activation rate (new accounts)",
    "Benchmark interest rate (Fed path)",
    "Attrition rate",
  ],
  "Interchange fees": [
    "Interchange rate (effective)",
    "Spend per active account",
    "Activation rate (new accounts)",
    "New accounts (portfolio-level)",
    "Total new accounts (all channels)",
  ],
  "Fee income": [
    "Activation rate (new accounts)",
    "Attrition rate",
    "New accounts (portfolio-level)",
  ],
  "Rewards & loyalty (contra)": [
    "Rewards expense (contra revenue)",
    "Spend per active account",
    "Interchange rate (effective)",
    "New accounts (portfolio-level)",
  ],
  "Interest expense (COF)": [
    "Cost of funds (COF)",
    "Deposit beta assumptions",
    "Funding mix (wholesale %)",
    "FTP (transfer pricing) — card receivables",
    "Benchmark interest rate (Fed path)",
    "Balance per active account",
  ],
  "Marketing & acquisition": [
    "Total new accounts (all channels)",
    "Activation rate (new accounts)",
    "New accounts (portfolio-level)",
  ],
  "Operations / servicing": [
    "Total new accounts (all channels)",
    "Attrition rate",
    "New accounts (portfolio-level)",
  ],
  "Fraud expense": [
    "Probability of default (PD)",
    "New accounts (portfolio-level)",
  ],
  "Net charge-offs (NCO)": [
    "Probability of default (PD)",
    "Loss given default (LGD)",
    "Roll rates (current → 30+ DPD)",
    "Recoveries assumption",
    "Unemployment rate",
    "GDP growth",
  ],
  "Loan loss provision": [
    "Probability of default (PD)",
    "Loss given default (LGD)",
    "Roll rates (current → 30+ DPD)",
    "Recoveries assumption",
    "Unemployment rate",
    "House price index (HPI)",
    "Disposable personal income (DPI)",
  ],
};

/** Returns true if the line item is drillable into the bridge view. */
export function isPnlLineDrillable(lineItem: string): boolean {
  return Object.prototype.hasOwnProperty.call(PNL_DRIVER_MAP, lineItem);
}

/** Drivers of a P&L line, or empty array if no mapping is defined. */
export function driversForPnlLine(lineItem: string): string[] {
  return PNL_DRIVER_MAP[lineItem] ?? [];
}
