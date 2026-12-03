/**
 * Driver-style detail rows for Full P&L (credit-card structure, Round 1).
 */
export type RagTone = "green" | "amber" | "red" | "neutral";

export type PnlDrillRow = {
  label: string;
  actual: string;
  plan: string;
  variance: string;
  actualTone?: RagTone;
  planTone?: RagTone;
  varianceTone?: RagTone;
  tone: RagTone;
  accent?: "neutral" | "positive" | "negative";
};

export const PNL_LINE_DRILLDOWN: Record<string, PnlDrillRow[]> = {
  "Interest income": [
    {
      label: "→ Yield on receivables",
      actual: "8.94%",
      plan: "8.84%",
      variance: "+10 bps",
      tone: "green",
      varianceTone: "green",
    },
    {
      label: "→ Revolver mix (% of balances)",
      actual: "41%",
      plan: "44%",
      variance: "−3 pts",
      tone: "amber",
      varianceTone: "amber",
    },
  ],
  "Interchange fees": [
    {
      label: "→ Purchase volume",
      actual: "$4.12B",
      plan: "$4.28B",
      variance: "−3.7%",
      tone: "red",
      varianceTone: "red",
    },
    {
      label: "→ Bps per dollar (effective)",
      actual: "3.21%",
      plan: "3.18%",
      variance: "+9 bps",
      tone: "green",
      varianceTone: "green",
    },
  ],
  "Fee income": [
    {
      label: "→ Annual & late fees",
      actual: "$72M",
      plan: "$70M",
      variance: "+2.9%",
      tone: "green",
      varianceTone: "green",
    },
    {
      label: "→ FX / cross-border",
      actual: "$36M",
      plan: "$35M",
      variance: "+2.9%",
      tone: "green",
      varianceTone: "green",
    },
  ],
  "Rewards & loyalty (contra)": [
    {
      label: "→ Points accrual rate",
      actual: "1.12cpp",
      plan: "1.05cpp",
      variance: "+6.7%",
      tone: "red",
      varianceTone: "red",
    },
    {
      label: "→ Partner true-up (holiday)",
      actual: "$23M",
      plan: "$21M",
      variance: "+9.5%",
      tone: "red",
      varianceTone: "red",
    },
  ],
  "Interest expense (COF)": [
    {
      label: "→ FTP pool (card receivables)",
      actual: "4.92%",
      plan: "4.85%",
      variance: "+7 bps",
      tone: "red",
      varianceTone: "red",
    },
    {
      label: "→ Deposit beta (realized)",
      actual: "54%",
      plan: "48%",
      variance: "+6 pts",
      tone: "red",
      varianceTone: "red",
    },
  ],
  "Marketing & acquisition": [
    {
      label: "→ Digital SEM / paid social",
      actual: "$112M",
      plan: "$105M",
      variance: "+6.7%",
      tone: "red",
      varianceTone: "red",
    },
    {
      label: "→ Direct mail & affiliate",
      actual: "$70M",
      plan: "$70M",
      variance: "—",
      tone: "neutral",
      varianceTone: "neutral",
    },
  ],
  "Operations / servicing": [
    {
      label: "→ Contact center volume",
      actual: "+8% vs plan",
      plan: "baseline",
      variance: "cost",
      tone: "amber",
      varianceTone: "amber",
    },
  ],
  "Fraud expense": [
    {
      label: "→ First-party scam spike (2 metros)",
      actual: "elevated",
      plan: "base",
      variance: "watch",
      tone: "red",
      varianceTone: "red",
    },
  ],
  "Net charge-offs (NCO)": [
    {
      label: "→ Roll rate (current → 30+)",
      actual: "1.35%",
      plan: "1.22%",
      variance: "+11 bps",
      tone: "red",
      varianceTone: "red",
    },
    {
      label: "→ Thin-file vintage overlay",
      actual: "+12 bps",
      plan: "flat",
      variance: "worse",
      tone: "red",
      varianceTone: "red",
    },
  ],
  "Loan loss provision": [
    {
      label: "→ CECL reserve build (M/M)",
      actual: "$6M",
      plan: "$4M",
      variance: "+50%",
      tone: "red",
      varianceTone: "red",
    },
  ],
  "Net income": [
    {
      label: "→ Pre-tax margin bridge",
      actual: "10.2%",
      plan: "10.6%",
      variance: "−40 bps",
      tone: "amber",
      varianceTone: "amber",
    },
    {
      label: "→ Effective tax rate",
      actual: "22.9%",
      plan: "23.7%",
      variance: "−80 bps",
      tone: "green",
      varianceTone: "green",
    },
  ],
};

export function normalizeLineItemKey(lineItem: string): string {
  if (!lineItem) return "";
  let s = lineItem.normalize("NFKC").trim();
  s = s.replace(/[\u2010\u2011\u2012\u2013\u2014\u2212\uFE63\uFF0D]/g, "-");
  s = s.replace(/[\u200B-\u200D\uFEFF]/g, "");
  s = s.replace(/\s+/g, " ");
  return s.toLowerCase();
}

const CANONICAL_BY_NORMALIZED: ReadonlyMap<string, string> = (() => {
  const m = new Map<string, string>();
  for (const k of Object.keys(PNL_LINE_DRILLDOWN)) {
    m.set(normalizeLineItemKey(k), k);
  }
  return m;
})();

export const DISPLAY_ORDER_TO_CANONICAL: Readonly<Record<number, string>> = {
  10: "Interest income",
  20: "Interchange fees",
  30: "Fee income",
  35: "Rewards & loyalty (contra)",
  40: "Interest expense (COF)",
  50: "Marketing & acquisition",
  55: "Operations / servicing",
  58: "Fraud expense",
  60: "Net charge-offs (NCO)",
  65: "Loan loss provision",
  70: "Net income",
};

function parseDisplayOrder(raw: unknown): number | undefined {
  if (raw == null || raw === "") return undefined;
  if (typeof raw === "number" && Number.isFinite(raw)) return raw;
  if (typeof raw === "bigint") return Number(raw);
  if (typeof raw === "string") {
    const n = Number(raw.trim());
    if (Number.isFinite(n)) return n;
  }
  return undefined;
}

export function resolveCanonicalDrillKey(lineItem: string, displayOrder?: unknown): string | null {
  const ord = parseDisplayOrder(displayOrder);
  if (ord !== undefined) {
    const canon = DISPLAY_ORDER_TO_CANONICAL[ord];
    if (canon && Object.prototype.hasOwnProperty.call(PNL_LINE_DRILLDOWN, canon)) {
      return canon;
    }
  }
  const fromLabel = CANONICAL_BY_NORMALIZED.get(normalizeLineItemKey(lineItem));
  if (fromLabel) return fromLabel;
  return null;
}

/** @deprecated use resolveCanonicalDrillKey */
export function resolvePnlDrilldownKey(lineItem: string): string | null {
  return resolveCanonicalDrillKey(lineItem);
}

export function hasPnlDrilldown(lineItem: string, displayOrder?: unknown): boolean {
  return resolveCanonicalDrillKey(lineItem, displayOrder) !== null;
}

export function getPnlDrilldown(lineItem: string, displayOrder?: unknown): PnlDrillRow[] {
  const key = resolveCanonicalDrillKey(lineItem, displayOrder);
  return key ? (PNL_LINE_DRILLDOWN[key] ?? []) : [];
}

export const ORDERED_PNL_LINE_KEYS: readonly string[] = [
  "Interest income",
  "Interchange fees",
  "Fee income",
  "Rewards & loyalty (contra)",
  "Interest expense (COF)",
  "Marketing & acquisition",
  "Operations / servicing",
  "Fraud expense",
  "Net charge-offs (NCO)",
  "Loan loss provision",
  "Net income",
];

export type PnlSummaryKind = "revenue" | "expense" | "loss" | "bottom";

export const CANONICAL_SUMMARY_KIND: Readonly<Record<string, PnlSummaryKind>> = {
  "Interest income": "revenue",
  "Interchange fees": "revenue",
  "Fee income": "revenue",
  "Rewards & loyalty (contra)": "expense",
  "Interest expense (COF)": "expense",
  "Marketing & acquisition": "expense",
  "Operations / servicing": "expense",
  "Fraud expense": "expense",
  "Net charge-offs (NCO)": "loss",
  "Loan loss provision": "loss",
  "Net income": "bottom",
};

export function summaryKindForCanonical(canonical: string | null): PnlSummaryKind {
  if (!canonical) return "revenue";
  return CANONICAL_SUMMARY_KIND[canonical] ?? "revenue";
}

export function ragForSummaryVariance(kind: PnlSummaryKind, variancePct: number): RagTone {
  const v = variancePct;
  const abs = Math.abs(v);
  if (abs < 0.35 && kind !== "bottom") return "amber";
  if (kind === "revenue" || kind === "bottom") {
    if (v >= 0) return "green";
    if (abs < 1.25) return "amber";
    return "red";
  }
  if (kind === "expense" || kind === "loss") {
    if (v <= 0) return "green";
    if (abs < 1.25) return "amber";
    return "red";
  }
  return "neutral";
}

export function getPnlDriverRows(
  lineItem: string,
  displayOrder: unknown,
  sortedRowIndex: number,
): PnlDrillRow[] {
  const primary = getPnlDrilldown(lineItem, displayOrder);
  if (primary.length > 0) return primary;
  if (sortedRowIndex >= 0 && sortedRowIndex < ORDERED_PNL_LINE_KEYS.length) {
    const k = ORDERED_PNL_LINE_KEYS[sortedRowIndex];
    return PNL_LINE_DRILLDOWN[k] ?? [];
  }
  return [];
}
