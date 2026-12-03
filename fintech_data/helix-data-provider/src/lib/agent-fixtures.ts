/**
 * AI fixture store — durable per-tile responses keyed by
 * (persona, agent, refreshKey).
 *
 * **Why this exists.** Inline agent tiles (Profiler, Movers, Factor Lens,
 * ESG Lens, Research Link, Holdings, Risk Reviewer, Next Steps) currently
 * stream from the MAS endpoint on every page load. For a *demo*, that's
 * the wrong tradeoff — the audience doesn't care that "Profiler is live."
 * They care that the page renders instantly. So we ship a localStorage
 * fixture store: once a tile has been generated, we serve it from this
 * store on subsequent loads instead of re-billing the model.
 *
 * **Lifecycle.**
 *  - On tile fetch completion, AppAgentCard writes the final content into
 *    this store, keyed by (persona, agent, refreshKey).
 *  - On tile mount, AppAgentCard checks the store first. If a fixture is
 *    present, render it instantly and skip the fetch entirely.
 *  - The Demo Setup menu exposes a "Refresh AI tiles on this page" action
 *    that fires a `helix:prebake` window event. Every mounted AppAgentCard
 *    catches that event and force-regenerates — the new response replaces
 *    the old fixture.
 *  - Demo Setup also exposes "Clear all AI fixtures" which empties the
 *    store entirely (next page load falls back to live).
 *  - Each fixture records the data date it was generated against
 *    (data-as-of.ts). Once a data refresh moves that date on, older
 *    fixtures are treated as misses and the tile regenerates live.
 *
 * Storage lives in localStorage (browser-local, survives reload). For a
 * shared "ship with the repo" version, the same map would be committed
 * to git and read at module load — out of scope for this pass.
 */

const STORAGE_KEY = "helix-agent-fixtures";

export type FixtureRecord = {
  content: string;
  /** Epoch ms when the fixture was last generated. */
  ts: number;
  /** MAX(date) of equity_prices_daily when generated. Missing on
   *  fixtures written before this field existed. */
  asOf?: string;
};

export type FixtureMap = Record<string, FixtureRecord>;

/** Stable key for a single tile. Persona is NOT in the key — for tiles
 *  with genuinely persona-specific data (e.g., /assets reads a different
 *  portfolio per persona), the caller bakes persona into `refreshKey`
 *  itself. For everything else (companies, ticker pages, markets,
 *  research) the fixture is shared across personas, which means a
 *  persona switch surfaces the same cached content — and that's the
 *  desired behavior: the MAS-side persona-tuning is the *live* selling
 *  point, fixtures are the demo accelerant. */
export function fixtureKey(
  agentId: string,
  refreshKey: string | number | undefined,
): string {
  return `${agentId}:${refreshKey ?? "_"}`;
}

function loadMap(): FixtureMap {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as FixtureMap;
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function saveMap(map: FixtureMap): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(map));
  } catch {
    // Quota / private mode — silently ignore. The demo still works
    // without persistence; tiles just go back to live calls on reload.
  }
}

/** Look up a fixture. Returns null on miss. */
export function getFixture(
  agentId: string,
  refreshKey: string | number | undefined,
): string | null {
  return getFixtureRecord(agentId, refreshKey)?.content ?? null;
}

/** Look up a fixture's full record (content + timestamp). Used by the
 *  tile footer to render "Updated 2h ago." Pass the current data date
 *  (`asOf`) to skip fixtures generated against older data; null means
 *  the date is unknown, so any fixture is served. */
export function getFixtureRecord(
  agentId: string,
  refreshKey: string | number | undefined,
  asOf: string | null = null,
): FixtureRecord | null {
  const map = loadMap();
  const record = map[fixtureKey(agentId, refreshKey)] ?? null;
  if (record && asOf && record.asOf !== asOf) return null;
  return record;
}

/** Write a fixture. Overwrites any existing entry for the same key. */
export function setFixture(
  agentId: string,
  refreshKey: string | number | undefined,
  content: string,
  asOf: string | null = null,
): void {
  if (!content) return;
  const map = loadMap();
  map[fixtureKey(agentId, refreshKey)] = { content, ts: Date.now(), ...(asOf ? { asOf } : {}) };
  saveMap(map);
}

/** Empty the fixture store entirely. */
export function clearAllFixtures(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* ignore */
  }
}

/** How many fixtures are currently cached. Used by Demo Setup for the
 *  status line ("48 fixtures cached") and to drive enablement of the
 *  "Clear" button. */
export function fixtureCount(): number {
  return Object.keys(loadMap()).length;
}

/* ──────────────────────────────────────────────────────────────────
 * Pre-bake event protocol.
 *
 * The Demo Setup menu fires `helix:prebake` to force a regenerate of
 * every mounted inline tile. AppAgentCard listens for it and triggers
 * a force-fetch. Optionally `detail.pathname` scopes the refresh to a
 * specific route — useful if we ever want a "refresh this page only"
 * affordance vs. an "all pages" refresh.
 * ────────────────────────────────────────────────────────────────── */

export const PREBAKE_EVENT = "helix:prebake";

export type PrebakeDetail = {
  /** If present, only tiles whose pathname matches should regenerate.
   *  Omit for "all mounted tiles regardless of route" — though in practice
   *  only the current page's tiles are mounted at any moment. */
  pathname?: string;
};

export function firePrebake(detail: PrebakeDetail = {}): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent(PREBAKE_EVENT, { detail }));
}

/**
 * Canonical demo paths walked by "Refresh all" in the Demo Setup menu.
 * Each path is loaded into a hidden iframe, given a beat to mount its
 * inline tiles, then sent a `helix:prebake` event into its own window
 * so every tile force-regenerates and writes back to the shared
 * localStorage fixture store. Order matters only for the progress bar.
 *
 * Includes the unfiltered /companies view AND the first 3 sector
 * variants (alphabetical: Communication Services, Consumer
 * Discretionary, Consumer Staples) so common filter clicks during the
 * demo are also cached. /companies reads `?sector=` from the URL on
 * mount and applies the filter, so each variant gets its own
 * refreshKey-scoped fixtures.
 *
 * /research is intentionally absent — its Profiler + Next Steps tiles
 * ship as hand-authored static content, not MAS-generated.
 * /assets is included; the per-persona refreshKey naturally separates
 * fixtures so this captures the *currently active* persona's book.
 */
export const CANONICAL_PREBAKE_PATHS = [
  "/",
  "/companies",
  "/companies?sector=Communication+Services",
  "/companies?sector=Consumer+Discretionary",
  "/companies?sector=Consumer+Staples",
  "/companies/AAPL",
  "/companies/NVDA",
  "/companies/XOM",
  "/markets",
  "/portfolios",
];

/**
 * Run the full pre-bake. Walks `CANONICAL_PREBAKE_PATHS` sequentially,
 * loading each path into an off-screen iframe and dispatching the
 * prebake event into the iframe's window. Each step takes ~30s (mount
 * + N×3s staggered tile regenerates).
 *
 * `onProgress` is called with `(index, total, pathname)` so the UI
 * can render a progress bar / current-path label.
 */
export async function refreshAllCanonical(
  onProgress: (index: number, total: number, pathname: string) => void,
): Promise<void> {
  if (typeof document === "undefined") return;
  const paths = CANONICAL_PREBAKE_PATHS;
  for (let i = 0; i < paths.length; i++) {
    const path = paths[i];
    onProgress(i, paths.length, path);
    await new Promise<void>((resolve) => {
      const iframe = document.createElement("iframe");
      iframe.src = path;
      // Off-screen but still rendered so the tiles fire their fetches.
      iframe.style.position = "fixed";
      iframe.style.bottom = "-2000px";
      iframe.style.width = "1280px";
      iframe.style.height = "900px";
      iframe.style.border = "0";
      iframe.setAttribute("aria-hidden", "true");
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        iframe.remove();
        resolve();
      };
      iframe.onload = () => {
        // Wait a beat for tiles to mount, then fire prebake into the
        // iframe's own window so its mounted AppAgentCards see the
        // event and force-regenerate. localStorage is shared with the
        // parent, so the writes accumulate there.
        window.setTimeout(() => {
          try {
            iframe.contentWindow?.dispatchEvent(
              new CustomEvent(PREBAKE_EVENT, { detail: { pathname: path } }),
            );
          } catch {
            /* ignore — same-origin so should always succeed */
          }
        }, 1500);
        // Give each page ~30s for its staggered tile fetches to finish.
        window.setTimeout(finish, 30_000);
      };
      // Hard 35s ceiling even if onload never fires (network hiccup).
      window.setTimeout(finish, 35_000);
      document.body.appendChild(iframe);
    });
  }
  onProgress(paths.length, paths.length, "");
}
