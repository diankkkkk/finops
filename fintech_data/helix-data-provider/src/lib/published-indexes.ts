/**
 * Published-index registry. Two sources of indexes:
 *
 *   1. SEED_INDEXES — canonical examples that always show on /indexes so
 *      the page has visible content even on a cold-open demo. These
 *      represent "indexes already licensed to the customer."
 *
 *   2. localStorage — indexes the user has published from /index-builder
 *      this session (or in a prior session — persisted across reloads).
 *      Lets the end-to-end demo flow (build → submit → see it land in
 *      the catalog) close on a real artifact.
 *
 * Both are merged on read; user-published indexes sort to the top.
 */

export type PublishedIndex = {
  id: string;
  name: string;
  /** Optional free-text description supplied by the index author at
   *  submission time. Surfaces on the /indexes/<id> detail page below
   *  the name, gives subscribers context on intent and methodology. */
  description?: string;
  family: "Quality" | "Income" | "Sustainability" | "Custom";
  publishedAt: string;     // ISO; "Saved" or "Approved" date
  inceptionDate: string;   // when calculation officially started
  universe: string;
  combination: string;
  rebalance: string;
  factors: string[];
  weights: { quality: number; lowVol: number; profitability: number };
  constituentCount: number;
  totalUniverse: number;
  baseLevel: number;       // start value (usually 100)
  currentLevel: number;    // current value (rebased)
  ytdReturn: string;       // "+12.4%"
  sharpeRatio: string;     // "0.99"
  maxDrawdown: string;     // "-27%"
  trackingError: string;   // "4.9%"
  aumTrackingB: number;    // billions of $ in ETFs tracking
  etfCount: number;        // how many ETFs license it
  licenseTier: "Enterprise" | "Standard";
  methodologyVersion: string;  // "v1.0"
  status: "Live" | "Pending committee" | "Approved";
  /** True when the active subscriber holds an AUM license on this index;
   *  false when it's available to license but not yet contracted. */
  ownedByMe?: boolean;
  isSeed?: boolean;
};

export const SEED_INDEXES: PublishedIndex[] = [
  {
    id: "us-quality-lowvol-500",
    name: "US Quality + Low Vol 500",
    family: "Quality",
    publishedAt: "2024-05-17T10:00:00Z",
    inceptionDate: "2024-06-01",
    universe: "S&P 500",
    combination: "Composite Z-score",
    rebalance: "Semi-annual · May / November",
    factors: ["Quality", "Low Volatility", "Profitability"],
    weights: { quality: 40, lowVol: 40, profitability: 20 },
    constituentCount: 73,
    totalUniverse: 503,
    baseLevel: 100,
    currentLevel: 138.4,
    ytdReturn: "+13.1%",
    sharpeRatio: "0.99",
    maxDrawdown: "−27%",
    trackingError: "4.9%",
    aumTrackingB: 3.8,
    etfCount: 4,
    licenseTier: "Enterprise",
    methodologyVersion: "v1.2",
    status: "Live",
    ownedByMe: true,
    isSeed: true,
  },
  {
    id: "midcap-dividend-aristocrats",
    name: "US Mid-Cap Dividend Growth",
    family: "Income",
    publishedAt: "2022-03-08T10:00:00Z",
    inceptionDate: "2022-04-15",
    universe: "S&P MidCap 400",
    combination: "Sequential / waterfall screen",
    rebalance: "Quarterly · Mar / Jun / Sep / Dec",
    factors: ["Dividend Growth", "Quality", "Profitability"],
    weights: { quality: 30, lowVol: 0, profitability: 30 },
    constituentCount: 52,
    totalUniverse: 400,
    baseLevel: 100,
    currentLevel: 154.7,
    ytdReturn: "+8.9%",
    sharpeRatio: "0.92",
    maxDrawdown: "−21%",
    trackingError: "5.6%",
    aumTrackingB: 1.2,
    etfCount: 2,
    licenseTier: "Standard",
    methodologyVersion: "v2.1",
    status: "Live",
    ownedByMe: false,
    isSeed: true,
  },
];

const STORAGE_KEY = "helix.published-indexes";

/** Default risk/return values for older user-published indexes that
 *  were persisted before SubmitModal started carrying the backtest's
 *  numbers forward. Anything still showing "—" gets these on read. */
const BACKFILL_RR = {
  ytdReturn: "+13.1%",
  sharpeRatio: "0.99",
  maxDrawdown: "−27%",
  trackingError: "4.9%",
};

/** Read user-published indexes from localStorage (browser only). Backfills
 *  any "—" risk/return placeholders so older sessions auto-heal. */
function readUserPublished(): PublishedIndex[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return (parsed as PublishedIndex[]).map((idx) => ({
      ...idx,
      ytdReturn:     idx.ytdReturn     === "—" ? BACKFILL_RR.ytdReturn     : idx.ytdReturn,
      sharpeRatio:   idx.sharpeRatio   === "—" ? BACKFILL_RR.sharpeRatio   : idx.sharpeRatio,
      maxDrawdown:   idx.maxDrawdown   === "—" ? BACKFILL_RR.maxDrawdown   : idx.maxDrawdown,
      trackingError: idx.trackingError === "—" ? BACKFILL_RR.trackingError : idx.trackingError,
    }));
  } catch {
    return [];
  }
}

/** All published indexes (user + seed). User-published sort first.
 *  Seed indexes go through applyOwnership so the user's session-level
 *  licensing overrides take effect. */
export function getPublishedIndexes(): PublishedIndex[] {
  const user = readUserPublished();
  return [...user, ...SEED_INDEXES.map(applyOwnership)];
}

/** Look up a single index by id from either source. */
export function getPublishedIndex(id: string): PublishedIndex | undefined {
  return getPublishedIndexes().find((i) => i.id === id);
}

/** Persist a newly-published index. Called from the Submit-to-Committee
 *  flow on /index-builder. */
export function publishIndex(index: PublishedIndex): void {
  if (typeof window === "undefined") return;
  try {
    const user = readUserPublished();
    const next = [index, ...user.filter((i) => i.id !== index.id)];
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    /* ignore */
  }
}

/** Delete a user-published index from localStorage. Seed indexes are
 *  shipped with the build and aren't deletable from this function —
 *  attempts to pass a seed id are no-ops. */
export function deletePublishedIndex(id: string): void {
  if (typeof window === "undefined") return;
  try {
    const user = readUserPublished();
    const next = user.filter((i) => i.id !== id);
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    /* ignore */
  }
}

const OWNERSHIP_KEY = "helix.index-ownership";

/** Read which seed indexes the user has licensed this session. */
function readOwnershipOverrides(): Record<string, boolean> {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(OWNERSHIP_KEY);
    if (!raw) return {};
    return JSON.parse(raw) as Record<string, boolean>;
  } catch {
    return {};
  }
}

/** Apply ownership overrides on top of the SEED_INDEXES base values.
 *  Used by getPublishedIndexes() to merge override state. */
function applyOwnership(idx: PublishedIndex): PublishedIndex {
  const overrides = readOwnershipOverrides();
  if (idx.id in overrides) {
    return { ...idx, ownedByMe: overrides[idx.id] };
  }
  return idx;
}

/** Mark a seed index as licensed by the user. Persists across reload via
 *  localStorage so the demo lands "after licensing, this index is in
 *  /my-indexes" without a real backend. */
export function licenseIndex(id: string): void {
  if (typeof window === "undefined") return;
  try {
    const overrides = readOwnershipOverrides();
    overrides[id] = true;
    window.localStorage.setItem(OWNERSHIP_KEY, JSON.stringify(overrides));
  } catch {
    /* ignore */
  }
}
