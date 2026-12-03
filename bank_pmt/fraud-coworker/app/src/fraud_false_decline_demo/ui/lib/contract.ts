// Display helpers over the gate 1 Interface types (generated into lib/api.ts from the backend models).
import type { AuthorizationOut, FeedOut, ScoringResponse, SourceScore } from "@/lib/api";

export const DISCLAIMER =
  "All vendor scores simulated. Score and recommendation only; the issuer authorization host decides.";

export const SOURCE_ORDER = ["network_di", "plaid", "ews", "issuer_inhouse"] as const;

// One name per source on every screen (the demo script's names). Static rules show only where one fired.
export const SOURCE_LABEL: Record<string, string> = {
  network_di: "Network score",
  network_di_rules: "Network score",
  plaid: "Consortium score",
  ews: "Bureau score",
  issuer_inhouse: "Issuer model",
};

export const MCC_GROUP_LABEL: Record<string, string> = {
  TRV: "travel",
  GRO: "grocery",
  DIG: "digital goods",
  RET: "general retail",
};

/**
 * The one display mapping for every score and threshold on screen. All four sources and the routing
 * thresholds share a 0 to 999 scale; the issuer model's is 999 / (1 + e^-margin), so 2 is a fraud
 * probability of about 0.2%. Shown as a whole number, never as a probability or a raw margin.
 */
export const SCORE_MAX = 999;
export const SCORE_SCALE_NOTE = "All four on 0 to 999; higher means riskier.";

export function scoreText(score: number): string {
  const s = Math.min(Math.max(score, 0), SCORE_MAX);
  // A score that rounds to 0 is still a score (the issuer model's 0.11 is a fraud probability near 0.01%); a bare
  // "0" next to the network's 705 reads as a missing value, so it prints as under 1.
  return s > 0 && s < 0.5 ? "<1" : String(Math.round(s));
}

export const REC_LABEL: Record<string, string> = { approve: "Approve", decline: "Decline", review: "Review" };

/** A decision already taken, in the past tense, as the case card states it. */
export const DONE_LABEL: Record<string, string> = { approve: "Approved", decline: "Declined", review: "Sent to review" };

/** Interchange rate behind every revenue figure (DEMO-PRD §4); the screen always says it is assumed. */
export const INTERCHANGE_RATE = 0.02;
export const INTERCHANGE_NOTE = "Assumes a 2% interchange rate.";
// The proposal card's Revenue kept label (DEMO-PRD section 4, S14-S16): the figure is net of the fraud-loss change.
export const REVENUE_KEPT_NOTE =
  "Synthetic data. Gross interchange at an assumed 2%, before rewards cost, net of fraud-loss change.";

// On-screen labels decided 2026-10-22 (lane A3), one wording on every screen.
/** The replay and the T4 rows compare against the routing live today (the active routing rows). */
export const AGAINST_TODAY = "against today's routing";
/** T4's baseline is the routing that held before any approval: version 1, the network score plus static rules. It
 *  stays version 1 after an approval, so "Cases like it" names the version instead of saying "today's routing". */
export const AGAINST_V1 = "against routing version 1 (the network score, plus a static rule where one fires)";
/** A rate over fraud with no fraud in the window is undefined, not zero: the cell says so. */
export const NO_FRAUD_IN_WINDOW = "no fraud in window";
/** The source matrix's equal-catch rule; the catch is the matrix record's own field. */
export function matrixCatchText(matrixCatch: number): string {
  return `each source at ${pct(matrixCatch, 0)} fraud catch on validation`;
}

/**
 * Figures from outside this demo's data. Each one carries its source, and the screen prints the source
 * next to the figure, so it never reads as a number the demo computed.
 */
export const EXTERNAL_FIGURE = {
  anotherCard: { text: "73% of falsely declined customers used a different card or a non-card payment", source: "Javelin, 2024" },
} as const;

export function cited(f: { text: string; source: string }): string {
  return `${f.text} (${f.source}).`;
}

/** How the demo script names each source on screen. */
export const SCRIPT_SOURCE_LABEL: Record<string, string> = {
  network_di: "Network score",
  plaid: "Consortium score",
  ews: "Bureau score",
  issuer_inhouse: "Issuer model",
};

const RULE_LABEL: Record<string, string> = {
  cnp_high_amount: "the card-not-present high-amount rule",
  digital_goods_cnp: "the card-not-present digital goods rule",
};

export function ruleText(names: string[]): string {
  return names.map((n) => RULE_LABEL[n] ?? `the ${n.replaceAll("_", " ")} rule`).join(" and ");
}

/**
 * Every feature in the model feature vector, in `src/features/definitions.py` FEATURES order. A backend test
 * checks this list against that file, and a vitest test checks that each one has plain words, a desk label and
 * a decoded value, so a feature the model starts to emit can never reach the case card as a raw name.
 */
export const MODEL_FEATURES = [
  "tenure_days", "account_tier_ord", "amount_requested", "log_amount", "mcc_group", "payment_channel",
  "is_card_present", "is_cross_border", "hour_of_day_local", "txn_count_10m", "txn_count_1h", "txn_count_24h",
  "amount_sum_24h", "distinct_mcc_24h", "xb_travel_count_30d", "avg_amount_30d", "amount_to_avg_30d",
  "seconds_since_last_txn", "new_device_7d", "plaid_signal", "ews_signal",
] as const;

// The model's integer encodings (definitions.py ENCODINGS), decoded for the screen.
const MCC_GROUP_BY_CODE = ["TRV", "GRO", "DIG", "RET"];
const CHANNEL_BY_CODE = ["in person", "online", "on mobile"];

function mccWords(v: number): string {
  return MCC_GROUP_LABEL[MCC_GROUP_BY_CODE[v]] ?? "other";
}

function hourText(v: number): string {
  return `${String(Math.round(v) % 24).padStart(2, "0")}:00`;
}

// The in-house model's TreeSHAP features, in plain words (demo script: "Why approve" lines).
const PLAIN: Record<string, (v: number, lowers: boolean) => string> = {
  tenure_days: (v) => `${Math.floor(v / 365.25)} years with this issuer.`,
  xb_travel_count_30d: (v, lowers) => (lowers ? `${v} cross-border travel purchases in the last 30 days.` : `Few cross-border travel purchases before this one.`),
  new_device_7d: (v) => (v ? "A device first seen this week." : "No new device in the last 7 days."),
  account_tier_ord: (_, lowers) => (lowers ? "A long-standing premium account." : "An entry-tier account."),
  amount_to_avg_30d: (_, lowers) => (lowers ? "Amount within this card's 30-day average." : "Amount well above this card's 30-day average."),
  txn_count_1h: (v, lowers) => (lowers ? "No burst of purchases in the last hour." : `${v} purchases in the last hour.`),
  seconds_since_last_txn: (v, lowers) => (lowers ? `Last purchase ${featureValue("seconds_since_last_txn", v)}, no rapid retries.` : "Purchases close together."),
  log_amount: (_, lowers) => (lowers ? "A small amount." : "A large amount."),
  ews_signal: (_, lowers) => (lowers ? "No account warning from the bank network." : "An account warning from the bank network."),
  plaid_signal: (_, lowers) => (lowers ? "No account-link warning." : "A fresh account-link signal."),
  amount_requested: (_, lowers) => (lowers ? "An ordinary amount for a purchase." : "A large amount for a purchase."),
  mcc_group: (v, lowers) => `A ${mccWords(v)} purchase, ${lowers ? "a lower-risk" : "a higher-risk"} merchant type.`,
  payment_channel: (v, lowers) => `Paid ${CHANNEL_BY_CODE[v] ?? "through another channel"}, ${lowers ? "a lower-risk" : "a higher-risk"} channel.`,
  is_card_present: (v) => (v ? "The card was present." : "The card was not present."),
  is_cross_border: (v) => (v ? "A cross-border purchase." : "A domestic purchase."),
  hour_of_day_local: (v, lowers) => `At ${hourText(v)} local time, ${lowers ? "a usual" : "an unusual"} hour.`,
  txn_count_10m: (v, lowers) => (lowers ? "No burst of purchases in the last 10 minutes." : `${v} purchases in the last 10 minutes.`),
  txn_count_24h: (v, lowers) => (lowers ? "A normal number of purchases today." : `${v} purchases in the last 24 hours.`),
  amount_sum_24h: (_, lowers) => (lowers ? "Normal spend in the last 24 hours." : "High spend in the last 24 hours."),
  distinct_mcc_24h: (v, lowers) => (lowers ? "Few merchant types in the last 24 hours." : `${v} merchant types in the last 24 hours.`),
  avg_amount_30d: (_, lowers) => (lowers ? "In line with this card's usual purchase size." : "Out of line with this card's usual purchase size."),
};

/** True when the feature has its own plain-words line (the vitest coverage check reads this). */
export function hasPlainWords(feature: string): boolean {
  return feature in PLAIN;
}

// Desk words for the model's features (01-VOICE-STANDARD desk test: no engineering identifiers on the case card).
// The raw feature names stay visible behind "Show data sources".
const FEATURE_LABEL: Record<string, string> = {
  tenure_days: "Tenure",
  account_tier_ord: "Card tier",
  amount_requested: "Amount",
  log_amount: "Amount",
  mcc_group: "Merchant type",
  payment_channel: "Channel",
  is_card_present: "Card present",
  is_cross_border: "Cross-border",
  hour_of_day_local: "Local time",
  txn_count_10m: "Purchases, last 10 minutes",
  txn_count_1h: "Purchases, last hour",
  txn_count_24h: "Purchases, last 24 hours",
  amount_sum_24h: "Spend, last 24 hours",
  distinct_mcc_24h: "Merchant types, last 24 hours",
  xb_travel_count_30d: "Cross-border travel, last 30 days",
  avg_amount_30d: "Average purchase, last 30 days",
  amount_to_avg_30d: "Amount against usual",
  seconds_since_last_txn: "Last purchase",
  new_device_7d: "New device this week",
  plaid_signal: "Consortium signal",
  ews_signal: "Bureau signal",
};

const TIER = ["standard", "gold", "platinum", "enterprise"];

export function featureLabel(feature: string): string {
  return FEATURE_LABEL[feature] ?? feature.replaceAll("_", " ");
}

// Amount features print through the shared money formatter, in the authorization's currency: the feature pipeline
// applies no FX, so the model reads them in the same unit as the amount requested.
const AMOUNT_FEATURES = new Set(["amount_requested", "amount_sum_24h", "avg_amount_30d"]);

export function featureValue(feature: string, v: number, currency = "USD"): string {
  if (AMOUNT_FEATURES.has(feature)) return money(v, currency);
  switch (feature) {
    case "tenure_days": return `${(v / 365.25).toFixed(1)} years`;
    case "account_tier_ord": return TIER[v] ?? String(v);
    case "seconds_since_last_txn": return v >= 86400 ? `${(v / 86400).toFixed(1)} days ago` : v >= 3600 ? `${(v / 3600).toFixed(1)} hours ago` : `${Math.round(v)} seconds ago`;
    case "new_device_7d": case "is_card_present": case "is_cross_border": return v ? "yes" : "no";
    case "amount_to_avg_30d": return `${v.toFixed(1)}x`;
    case "mcc_group": return mccWords(v);
    case "payment_channel": return CHANNEL_BY_CODE[v] ?? String(v);
    case "hour_of_day_local": return hourText(v);
    default: return Number.isInteger(v) ? String(v) : v.toFixed(2);
  }
}

// Simulated vendor reason codes, in words. BASELINE means the source raised nothing.
const REASON_LABEL: Record<string, string> = {
  XB_TRAVEL: "cross-border travel",
  RISK_PATTERN: "risk pattern",
  LINK_FRESH: "fresh account link",
  ACCOUNT_SIGNAL: "account signal",
  NEW_ACCOUNT: "new account",
  BASELINE: "nothing raised",
};

export function reasonLabel(source: string, code: string): string {
  return source === "issuer_inhouse" ? featureLabel(code).toLowerCase() : REASON_LABEL[code] ?? code.toLowerCase().replaceAll("_", " ");
}

// Segment codes T{1|2|3}{P|O|M}{X|D}{TRV|GRO|DIG|RET} (prd_gate1 Data model), in words. One map for every
// screen: the feed's short form, the detail's long form and the cohort line all read these words. The code
// itself is mono and easy to misread (O and 0), so it only appears behind "Show data sources".
const SEGMENT_TENURE: Record<string, { years: string; holders: string }> = {
  T1: { years: "under 1 year", holders: "cardholders under 1 year" },
  T2: { years: "1 to 5 years", holders: "1 to 5 year cardholders" },
  T3: { years: "5+ years", holders: "5+ year cardholders" },
};
const SEGMENT_CHANNEL: Record<string, string> = { P: "in person", O: "online", M: "mobile" };
const SEGMENT_BORDER: Record<string, string> = { X: "cross-border", D: "domestic" };

function segmentParts(code: string) {
  return {
    tenure: SEGMENT_TENURE[code.slice(0, 2)] ?? { years: code, holders: code },
    channel: SEGMENT_CHANNEL[code[2]] ?? "",
    border: SEGMENT_BORDER[code[3]] ?? "",
    mcc: MCC_GROUP_LABEL[code.slice(4)] ?? "",
  };
}

/** "5+ years with the issuer, online, cross-border, travel". */
export function segmentLabel(code: string): string {
  const p = segmentParts(code);
  return `${p.tenure.years} with the issuer, ${p.channel}, ${p.border}, ${p.mcc}`;
}

/** Short segment words for tables, the same words as segmentLabel: "5+ years · online · cross-border · travel". */
export function segmentShort(code: string): string {
  const p = segmentParts(code);
  return [p.tenure.years, p.channel, p.border, p.mcc].join(" · ");
}

/** Segments that differ only by channel, as one phrase: "5+ year cardholders on cross-border online and mobile travel".
 *  A cohort that covers every channel drops the channel words: "5+ year cardholders on cross-border travel". */
export function cohortLabel(codes: readonly string[]): string {
  const p = segmentParts(codes[0] ?? "");
  const set = new Set(codes.map((c) => segmentParts(c).channel));
  const channels = set.size === Object.keys(SEGMENT_CHANNEL).length ? "" : [...set].join(" and ");
  return [p.tenure.holders, "on", p.border, channels, p.mcc].filter(Boolean).join(" ");
}

// A run of the portfolio agent opens with its segment read (live `metrics_read`, mock `segment_metrics_read`, or
// `metrics_not_read` when the read failed). The proposal's trail column also carries the thread's earlier runs.
const RUN_START = new Set(["metrics_read", "segment_metrics_read", "metrics_not_read"]);
const RUN_END = new Set(["proposal_recorded", "proposal_drafted"]);

/**
 * The run that produced this proposal, and the thread's earlier runs before it (GAPS 2026-10-22 P2-16). The
 * producing run starts at the last run-start event before the proposal was recorded; events after it (the
 * approval and the writes) belong to it. A trail with no run-start event is one run.
 */
export function splitTrail<T extends { event: string }>(trail: readonly T[]): { current: T[]; earlier: T[] } {
  let end = trail.findIndex((t) => RUN_END.has(t.event));
  if (end < 0) end = trail.length - 1;
  let start = -1;
  for (let i = end; i >= 0; i--) if (RUN_START.has(trail[i].event)) { start = i; break; }
  return start <= 0 ? { current: [...trail], earlier: [] } : { current: trail.slice(start), earlier: trail.slice(0, start) };
}

/** First letter up, for a label that opens a line. */
export function sentence(text: string): string {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}

export function plainReason(feature: string, value: number, direction: string): string {
  const f = PLAIN[feature];
  return f ? f(value, direction === "lowers_risk") : `${feature.replaceAll("_", " ")} ${direction === "lowers_risk" ? "lowers" : "raises"} risk.`;
}

// Gate 1 R7: if Model Serving rejects nested types, these three fields arrive JSON-encoded with the
// same names. Accept both shapes; the rest of the UI only ever sees the nested one.
const NESTED = ["scores", "inhouse_reasons", "timing_ms"] as const;

export function normalizeResponse(r: ScoringResponse): ScoringResponse {
  const out: Record<string, unknown> = { ...r };
  for (const k of NESTED) {
    const v = out[k];
    if (typeof v === "string") out[k] = JSON.parse(v);
  }
  return out as ScoringResponse;
}

export function normalizeAuth(a: AuthorizationOut): AuthorizationOut {
  return { ...a, response: normalizeResponse(a.response) };
}

export function normalizeFeed(f: FeedOut): FeedOut {
  return { ...f, items: f.items.map(normalizeAuth) };
}

export function scoreOf(r: ScoringResponse, source: string): SourceScore | undefined {
  return r.scores.find((s) => s.source === source);
}

export function recommend(score: number, decline: number, review: number): "approve" | "decline" | "review" {
  if (score >= decline) return "decline";
  if (score >= review) return "review";
  return "approve";
}

/** A declined good customer: the host declined it and the simulator's label says it wasn't fraud. */
export function isFalseDecline(a: AuthorizationOut): boolean {
  return a.context.auth_status === "declined" && !a.context.is_fraud;
}

export function money(amount: number, currency = "USD", digits = 2, display: "symbol" | "code" = "symbol"): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    currencyDisplay: display,
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(amount);
}

export function pct(x: number, digits = 1): string {
  return `${(x * 100).toFixed(digits)}%`;
}

export function count(n: number): string {
  return new Intl.NumberFormat("en-US").format(n);
}

export function timeOf(iso: string): string {
  return iso.slice(11, 19);
}

export function tenureText(days: number): string {
  const years = Math.floor(days / 365.25);
  return years >= 1 ? `${years} ${years === 1 ? "year" : "years"} on book` : `${Math.round(days / 30)} months on book`;
}

/** HH:MM at the merchant, from the UTC request time and the merchant's offset. */
export function localTime(iso: string, offsetMin: number): string {
  return new Date(Date.parse(iso) + offsetMin * 60_000).toISOString().slice(11, 16);
}

export function sinceYear(iso: string, tenureDays: number): number {
  return new Date(Date.parse(iso) - tenureDays * 86_400_000).getUTCFullYear();
}

/** "10/30, 11:42" in UTC, the way the approval row reads in the demo script. */
export function shortStamp(iso: string): string {
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getUTCMonth() + 1}/${d.getUTCDate()}, ${p(d.getUTCHours())}:${p(d.getUTCMinutes())} UTC`;
}

/** Genie S1: what the reveal says about where the card's features came from, read from the response's
 * `feature_source`. Gate 1 seeds the online store in batch (`batch_seed`) and labels a card with no row
 * `missing`; only the real-time stream (`rtm`, not built in this gate) keeps the row current. A recorded
 * authorization sent again with `replay_ref` (`replay`, gate 2 A19) is scored on its point-in-time row. */
export function featureSourceText(featureSource: string): string {
  if (featureSource === "rtm") return "Features from Lakebase, kept current by the real-time stream.";
  if (featureSource === "missing") return "No feature row for this card, so the endpoint used its defaults.";
  if (featureSource === "replay") return "Features as of this authorization, replayed from history.";
  return "Features from Lakebase, seeded in batch.";
}

/** The Lakebase table the endpoint read the features from, by the same `feature_source`. */
export function featureObject(featureSource: string): string {
  return featureSource === "replay" ? "features.replay_features" : "features.card_features";
}

