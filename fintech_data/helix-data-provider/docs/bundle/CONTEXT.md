# Helix Data-Provider Demo — Context & Knowledge Export

> Consolidated from Claude's project memory (`~/.claude/projects/-Users-henry-hai-fins-fe/memory/`)
> on 2026-06-12, for a laptop transition. This captures the durable project knowledge,
> decisions, gotchas, and working preferences that *don't* travel with the git repo.
> Much of the operational detail is also committed in-repo at **`docs/bundle/HANDOFF.md`**.
>
> **Repo:** `databricks-field-eng/fins-fe`, folder `helix-data-provider-demo/` (moving from the
> `helix-data-provider-demo` branch to `main` for the FINS Demo Gateway, Oct 2026).

---

## 1. Current deployment state

> Updated 2026-10-05 (new owner: Amit Vaswani). Deployments are now config-driven: see
> `docs/bundle/HANDOFF.md` §2 for each install's values (e2-demo-west, FINS gateway) and
> `docs/bundle/fresh-workspace.md` for the install. Nothing workspace-specific is hardcoded.

```bash
HELIX_CONFIG=helix.config.<name>.env scripts/setup.sh    # idempotent install / update
HELIX_CONFIG=helix.config.<name>.env scripts/deploy.sh   # build + deploy
HELIX_CONFIG=helix.config.<name>.env scripts/smoke.sh    # 19 checks against the live app
```

The FEVM `fevm-msci-demo` workspace was decommissioned 2026-06-04; the e2-demo-west cleanup
exception (PR #273 in `fe-infra-management`) expires **2026-12-31**.

---

## 2. The repo is self-sufficient (data committed)

All 17 base tables are committed as parquet in **`bundle/seed/data/`** (~8 MB). A fresh
`git clone → bundle/seed/install.sh` rebuilds **data → metric views → Genie → Vector Search →
search corpus → dashboards** on any workspace, no external dependency.

- **`bundle/seed/seed_data.py`** — uploads committed parquet → target seed volume → CTAS-loads.
  Gotcha: `read_files` reserves `_rescued_data`; the `*_universe` tables carry an Auto Loader rescue
  column, so the load uses `rescuedDataColumn=>'_rescued_col'` + `SELECT * EXCEPT(_rescued_col)`.
- **`bundle/seed/install.sh`** — 6-step orchestrator (env-driven `HELIX_SEED_CATALOG`/`_SCHEMA`).
- **`bundle/seed/snapshot_from_fevm.py`** — the historical one-time FEVM capture; kept for reference,
  NOT in the install path (FEVM is gone).
- Market data was originally a one-time yfinance/FRED snapshot — **no generator** beyond the committed
  parquet. That's the source of truth now.

Row counts (sanity): equity_prices_daily 251,458 · fred_series 166,690 · corporate_actions 50,723 ·
equity_universe 503 · equity_universe_enriched 503 · analyst_reports 50.

---

## 3. Local dev (`pnpm dev`)

- Repo at `~/fins-fe/helix-data-provider-demo`. `pnpm dev` → Turbopack on **http://localhost:3000**
  (binds `0.0.0.0`, so reachable from a phone on the same Wi-Fi at `http://<mac-LAN-ip>:3000`).
- **`.env.local` is gitignored and must point at e2-demo-west** (FEVM is dead). Build from
  `.env.example`: host/warehouse/catalog/schema + `NEXT_PUBLIC_*` mirrors + `HELIX_FM_ENDPOINT`.
- **Auth for local:** the SQL route (`databricks-sql.ts`) mints an SP token from M2M
  client/secret first and *throws* on failure (doesn't fall back to PAT if M2M is present-but-bad).
  For local dev: blank `DATABRICKS_M2M_CLIENT_ID/_SECRET` and set `DATABRICKS_TOKEN` to a valid
  **e2-demo-west PAT** (`databricks tokens create --profile e2-demo-west`). FEVM creds are
  `invalid_client` on e2dw.
- `NEXT_PUBLIC_*` are inlined at BUILD time — set them to e2dw for local too.
- Next.js does NOT hot-reload `.env` — restart `pnpm dev` after editing `.env.local`.
- Build check: `pnpm run testBuild` (full build into `.next-test`; NOT a deployable build — see §9).

---

## 4. The AI brain / action routing (`/api/ai/product-qa`)

**No MAS on e2dw.** `HELIX_AGENT_ENDPOINT=""`, so the route uses **`HELIX_FM_ENDPOINT`
(`databricks-claude-sonnet-4-6`) directly as the brain for everything** — the Ask-Helix dock AND the
page agent cards (Profiler / Movers / Next-Steps). The local pattern engine is only the last-resort
fallback; its catch-all *"I'm grounded on Helix's full catalog…"* means the FM endpoint is
unreachable/missing.

Routing logic: `if (AGENT_ENDPOINT || FM_ENDPOINT || actions.length > 0)` → real model.
`useFm = actions.length > 0 || !AGENT_ENDPOINT`.
- **actions present** → FM endpoint with the action-aware system prompt (page-action manifest).
- **no actions + MAS set** → MAS supervisor (only when a real MAS exists).
- **no actions + no MAS (e2dw)** → FM endpoint.
- `X-Helix-Source` response header = `databricks-fm` / `databricks-agent` / `pattern-fallback`.

**Why MAS is bypassed for action pages:** the MAS supervisor passes `instructions` only to itself,
not to the Genie/KA sub-agents it hands off to — so the page-action manifest never reaches them and
you get prose instead of an action proposal.

**CRITICAL bug to avoid:** the dock's `send()` `useCallback` in `ask-helix-dock.tsx` MUST include
`pageActions` + `brand` in its deps. Missing them → stale empty actions array → silently routes away
from the action path → "the LLM isn't proposing actions" (it's a different code path entirely).

---

## 5. Data / Assets universe

`equity_universe_enriched` = **503 rows** (40 curated mega-caps with real names/values + 463 synthetic
mid-caps). On e2dw it's `financial_services.helix_data_provider.equity_universe_enriched` (the app
refs it UNQUALIFIED via the session catalog/schema).

- The original FEVM 503 was lost in the catalog migration (e2dw snapshot + FEVM legacy were both 40).
  **Regenerated to 503** via the committed, deterministic **`bundle/seed/backfill_enriched.sql`**
  (`hash(ticker)`, `__CATALOG__/__SCHEMA__` placeholders); the 503-row parquet is committed.
- Backfill distribution: mkt cap $2–80B (skewed mid, median ~$15B); Irwin-Hall-ish factor z-scores
  (value +0.15, low_vol −0.05 tilt); ESG AA→CCC (~3/6/26/30/25/10%); sector-driven carbon; holders
  rotated through 10 institutions.
- Canonical screener demo: **mid-cap quality + low-vol** ($2–50B, z>0.5) ≈ **11 matches**.
- Fidelity caveat: some real names (Ford/Linde/Dell) landed at synthetic mid-cap values → frame as
  "demo dataset, names retained for recognizability" if a sharp audience notices.

---

## 6. Key architecture decisions (the "why")

- **Dashboards = plain `/embed/dashboardsv3/<id>?o=<org>` iframe** (viewer workspace SSO). The
  `@databricks/aibi-client` SDK + scoped-token + SP-entitlement chase was a dead end (needed
  workspace-admin entitlements). The dep was REMOVED. Lesson: for FE-demo dashboards, plain iframe.
- **Genie = publisher-built UI on the Conversation API** (`/genie`), NOT the first-party iframe
  (unsupported for "Built on Databricks" customer surfaces). Left pane surfaces curation IP
  (instructions / certified Q→SQL / joins / benchmarks) — the "publisher's investment is visible"
  beat. On **mobile** the curation pane is dropped → chat-only. Files under `src/components/genie/`
  + `src/lib/databricks-genie.ts` + `/api/genie/...` routes.
- **No branded MCP server.** `/api/mcp/ask-helix` was removed (Apps OAuth vs external MCP clients);
  `/connect-ai` describes Databricks managed MCP (Genie, Vector Search). No `search_notes()` UC function exists.
- **Workbench catalog browser** — ported from upstream firefly into `/workbench` as a left rail
  (`src/components/unity-catalog/catalog-tree-view.tsx`). Autocomplete fed by static `CATALOG_ITEMS`
  (built from PRODUCTS + METRIC_VIEWS), not live UC — zero extra fetches, can drift.
- **Metric views** (6) — governed measures consumed identically by Genie, dashboards, workbench,
  the dock, MCP, Subscriber SQL. The `/ontology` "Powers" / "Every metric also resolves in" UI
  reflects this. UC Metric View value prop: define once, consumed everywhere.
- **AI Search (topbar)** — `search_corpus_idx` (570 rows: companies + research + products + models),
  queried in **hybrid mode + managed reranker** (`databricks_reranker`, REST-exposed). Built by
  `bundle/seed/search_corpus.py` (+ committed `search_corpus_static.json` for products/models).
  Research results deep-link to the note via `/research?open=<reportId>`.

---

## 7. Mobile (iPhone) support — shipped 2026-06-12

All behind `md:` breakpoints / `useIsMobile()` (width-based, NOT user-agent) so **desktop ≥768px is
untouched** and desktop-browser device-emulation works.
- Hamburger → two-level accordion nav (`mobile-nav.tsx`); desktop rail hidden on mobile.
- Ask-Helix → floating FAB → full-screen sheet (shared `dockBody`, single instance).
- Mobile search overlay (`mobile-search.tsx`); topbar condensed; `h-dvh` + `viewport` iOS fixes.
- Genie chat-only; **Workbench + Index Builder gated** via reusable `DesktopOnly` ("open on desktop").
- Tables not yet wrapped for horizontal scroll (they fit/cramp, don't break) — optional follow-up.
- **Databricks Apps aren't public** — the deployed app is gated by workspace SSO + (likely) an IP
  access list on FE Demo West. A phone off-VPN/on cellular is blocked at the network layer. Test
  mobile via the **local dev server** (LAN/device-emulation) instead.

---

## 8. Repo handoff for a new owner / new laptop

- **`docs/bundle/HANDOFF.md`** (in-repo) is the canonical forward doc: per-install config values, runbook,
  the gotchas below, what's secret, the WhyDatabricks accuracy lens.
- `docs/bundle/fresh-workspace.md` — full first-time install runbook.
- Other docs: `README.md`, `DEMO_SCRIPT.md`, `LISTING.md`, `AGENTS.md`, `CLAUDE.md`.
- **Secrets never in git**: only the auth pair is secret (`DATABRICKS_TOKEN` PAT *or*
  `DATABRICKS_M2M_CLIENT_ID/_SECRET`). On Apps, `DATABRICKS_CLIENT_ID/_SECRET` are auto-injected.

---

## 9. Working preferences & gotchas (learned the hard way)

- **`pnpm run testBuild` ≠ `pnpm run build`.** testBuild writes `.next-test/` (validation only);
  `deploy.sh` ships `app-server/standalone/` from `pnpm run build`, which it runs itself.
  `deploy-config.sh` ships only `app.yaml` (env), never code.
- **`NEXT_PUBLIC_*` are baked at BUILD time per target** — `app.yaml` runtime values never reach the
  client bundle. This caused the original "dashboard not found" (client pointed at FEVM). `deploy.sh`
  exports them from `helix.config.env` + the CLI profile before building.
- **CLAUDE.md rules:** use `unstable_cache` for DB queries in API routes (cache tags, no custom
  Cache-Control); TanStack Query client-side; use context7 for library docs; **only delete files,
  never `rm -rf` folders.**
- **Action lifecycle:** once a PageAction is Applied, drop it from the dock's available-actions chip
  (don't re-offer one-shots) — user explicitly liked this.
- **Accuracy / no-overclaim lens (WhyDatabricks):** write copy as "how a data provider *built on*
  Databricks would architect this + the value" — real Databricks capabilities, not "this demo does
  it." Fix only genuine product mis-statements (e.g. fictional "Reyden" → low-latency SQL Serverless)
  and internal inconsistencies. `/portfolios` is framed as a standard governed capability (models on
  opt-in shared data), not Clean Rooms; dashboards say plain `/embed` iframe, not aibi-client.

---

## 10. Restore this on the new laptop

Claude's memory is **local per-user** and does not sync. To carry it over:
1. Copy the raw memory directory to the new laptop's equivalent path:
   `~/.claude/projects/-Users-<you>-fins-fe/memory/` (keep `MEMORY.md` + the `*.md` files).
2. Or just keep this file — it's the consolidated snapshot.
3. The repo (`git clone`) already carries `docs/bundle/HANDOFF.md` + the full self-sufficient install,
   so a teammate without your memory can still stand everything up.
