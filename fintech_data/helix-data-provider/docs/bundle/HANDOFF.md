# Helix — owner handoff

Everything a new owner needs to run, edit, redeploy, and demo Helix — including
the non-obvious lessons that aren't visible in the code. If you're picking this
up cold, read this top to bottom once.

> **Working through Claude / Claude Code?** `CLAUDE.md` (repo root) carries the
> conventions Claude must follow (caching rules, `pnpm run testBuild` before
> trusting a build, no `rm -rf`, use context7 for library docs). This file
> carries the *project* knowledge that used to live only in a previous
> maintainer's local Claude memory — it does not travel with the repo
> automatically, which is why it's checked in here.

---

## 1. What this is

A fictional financial **data provider** ("Helix" — think a global market-data, index and analytics provider)
built end-to-end on Databricks, served as a Next.js app on Databricks Apps. The
demo narrative is told from the **"built on Databricks" data-provider lens**:
every *Why Databricks* explainer describes *how a data provider would architect
this surface and why it's valuable*, independent of exactly what this one demo
wired up. Keep that lens when editing copy (see §6).

## 2. Deployments

Every install is described by one gitignored config file (`helix.config.env`, or
`HELIX_CONFIG=helix.config.<name>.env`). Copy `helix.config.example.env` and fill it in; `setup.sh`
appends the Genie / dashboard IDs it creates. Nothing workspace-specific is committed.

### e2-demo-west (Henry's original live deploy)

To redeploy it, create `helix.config.e2dw.env` with these values (they were previously hardcoded in
`app.yaml.e2dw` and `src/lib/use-cases.ts`), then `HELIX_CONFIG=helix.config.e2dw.env scripts/deploy.sh`.
Verify before trusting; IDs drift.

| Key | Value |
|---|---|
| `HELIX_PROFILE` | `e2-demo-west` (org `2556758628403379`, AWS) |
| `HELIX_WAREHOUSE_ID` | `75fd8278393d07eb` (Shared Endpoint, Pro 2XL) |
| `HELIX_CATALOG` / `HELIX_SCHEMA` | `financial_services` / `helix_data_provider` (shared catalog owned by another user) |
| `HELIX_APP_NAME` | `helix-data-provider-demo` (SP `7fb2ed7c-de0a-47d6-bc6a-ce2210a9d9c8`) |
| `HELIX_LAKEBASE_INSTANCE` | empty (no Lakebase on e2dw) |
| `HELIX_GENIE_*` | bond-risk `01f15d45195c1ad19f433efb8434dda5`, equity-markets `01f15d4565801d728610bd168cf4a996`, stress-testing `01f15d459ac81fc1819c03b01aa25c0d`, research `01f15d45cebf16399d3a59c235e44255` |
| `HELIX_DASHBOARD_*` | bond-risk `01f15d496fd01eb19bcbb609a91378ef`, equity-markets `01f15d4970831b30b435a250cd3ef74d`, stress-testing `01f15d49711b169ca2160f8a6990b48e`, research `01f15d4971a81736b4b2471057e42e26` |

**FE Demo West cleanup protection:** the App, VS endpoint, and VS index are registered as cleanup
exceptions in `databricks-field-eng/fe-infra-management` (PR #273, **expires 2026-12-31**). Genie
spaces and dashboards have no exception. Renew before expiry, or re-run `setup.sh` to recreate.

### FINS Demo Gateway

The gateway workspace is `fevm-fins-demo`: catalog `fintech_data`, schema and app named after the
demo, both pre-created on approval. `setup.sh` adopts the existing schema and app.

**Submitting** (gateway app > Submit). The gateway reads the repo's default branch only, so submit
after this folder is on `fins-fe` main.

| Form field | Value |
|---|---|
| Demo name (<= 30 chars; becomes the app name + schema) | `helix-data-provider` (schema `fintech_data.helix_data_provider`) |
| Slogan (< 50 chars) | `AI-ready data products, built on Databricks` |
| Sub-industry | FinTech / Data Providers |
| Repo / folder URL | `https://github.com/databricks-field-eng/fins-fe/tree/main/helix-data-provider-demo` |
| Captain sign-off | Already obtained (FinTech captains) |
| Demo video URL | Recording link from Amit (the only enablement asset not in the repo; suggested, not blocking). Script + deck: `DEMO_SCRIPT.md`, `SLIDES.md` |

**After approval** the gateway copies this folder to `databricks-field-eng/fins-demo` (branch
`demo/helix-data-provider`, folder `fintech_data/helix-data-provider/`), creates the schema and a
blank app, and grants 7 days of deploy access (Opal role `fe-industry-contributors-fins`). In that
window, on a CLI profile for `fevm-fins-demo`:

1. `cp helix.config.example.env helix.config.env`; set `HELIX_PROFILE`, `HELIX_WAREHOUSE_ID`, and keep
   `HELIX_CATALOG=fintech_data`, `HELIX_SCHEMA=helix_data_provider`, `HELIX_APP_NAME=helix-data-provider`.
2. `scripts/setup.sh` (~10 min; waits for the blank app's compute) -> `scripts/deploy.sh` -> `scripts/smoke.sh` (expect 19/19).
3. Open a PR from `demo/helix-data-provider` to `fins-demo` main. Idle submissions auto-delete after 30 days.

### Data

All 17 tables are committed as parquet (`bundle/seed/data/`, ~8 MB): real Yahoo Finance / FRED
market data plus synthetic research, news, audit events and mid-cap fundamentals
(`equity_universe_enriched` was backfilled from 40 curated mega-caps to 503 names by
`bundle/seed/backfill_enriched.sql`). `scripts/refresh-data.sh` tops the real tables up with real
data to yesterday and moves the synthetic dates forward; see `bundle/refresh/refresh_data.py`.

## 3. Install runbook

Full detail in `docs/bundle/fresh-workspace.md`:

```bash
scripts/setup.sh && scripts/deploy.sh && scripts/smoke.sh     # teardown: scripts/teardown.sh
```

Things setup handles that used to bite by hand: Genie spaces need the app SP at **CAN_EDIT** (the
`/genie` internals panel reads `serialized_space`); `read_files` reserves `_rescued_data`, so the seed
load renames the rescue column; dashboard embedding must be allowed for the app's domain; the
Lakebase `database` resource must be attached before the SP's Postgres role exists.

## 4. Build & deploy — the rules that bite

- **`pnpm run testBuild` is NOT a deployable build.** It writes to `.next-test/` (validation only).
  `scripts/deploy.sh` runs the real `pnpm run build` itself and ships `app-server/standalone/`.
- **`NEXT_PUBLIC_*` is inlined into the browser bundle at BUILD time**, not read from `app.yaml`.
  `deploy.sh` exports the target workspace's values (host, workspace id, catalog/schema, Genie and
  dashboard IDs) from the config + CLI profile before building, so a stray `.env.local` can't leak in.
- **`bundle.tar.gz` sits near Apps' 10 MB per-file limit** (~10 MB today). `deploy.sh` fails early
  with a clear message if it goes over.
- `scripts/deploy-config.sh` ships **only** `app.yaml` (env changes); code
  changes always need a full build first.

## 5. Architecture decisions you'd otherwise rediscover the hard way

- **Dashboard embeds are a plain iframe**, not the `@databricks/aibi-client` SDK.
  `src/components/helix/dashboard-embed.tsx` renders
  `<iframe src="<host>/embed/dashboardsv3/<id>?o=<orgId>">` and relies on the
  viewer's workspace SSO — no scoped token, no SP entitlements, no SELECT grant
  on the SP. The earlier SDK + scoped-token + token-exchange chase was a dead end
  (it required workspace-admin entitlements the maintainer didn't have). Use the
  plain `/embed/dashboardsv3` iframe for FE demo dashboard embedding.
- **Genie is consumed two ways, neither is the first-party iframe.** The `/genie`
  page is a **publisher-built UI on the Genie Conversation API** (REST, SP-auth) —
  the first-party Genie iframe isn't supported for "built on Databricks"
  customer-facing surfaces. See `src/lib/databricks-genie.ts`. Dashboards-tab
  "Ask" uses the same API.
- **No branded MCP server any more.** The old `/api/mcp/ask-helix` route was removed (Apps OAuth
  doesn't work for external MCP clients). `/connect-ai` explains how a subscriber's agent reaches
  the data through **Databricks managed MCP** (Genie spaces, Vector Search indexes). There is no
  `search_notes()` UC function, so don't claim a UC Functions MCP tool.
- **AI dock routing** (`src/app/api/ai/product-qa/route.ts`): if the page
  registered page-actions (`actions.length > 0`) it goes **straight to the
  Foundation Model endpoint** (`databricks-claude-sonnet-*`) carrying the action
  manifest; otherwise it goes to the **MAS supervisor**, which routes to Genie /
  KA but **strips the action manifest on handoff**. Consequence: action pages
  must hit the FM path. **`send()` in `ask-helix-dock.tsx` must keep
  `pageActions` + `brand` in its `useCallback` deps** — drop them and the manifest
  is silently empty, routing every page to MAS and producing prose instead of
  action pills.
- **No MAS in any install → the FM endpoint is the brain.** When
  `HELIX_AGENT_ENDPOINT` is empty, the route sends *all* no-action requests
  (the Ask-Helix dock AND the page agent cards — Profiler / Movers / Next Steps)
  straight to `HELIX_FM_ENDPOINT` (a Claude foundation model, default
  `databricks-claude-sonnet-4-6`). The local pattern engine is only the
  last-resort fallback when no model is reachable — if you ever see the canned
  "I'm grounded on Helix's full catalog…" reply, the FM endpoint is missing or
  unauthorized in that workspace. **When moving workspaces, set `HELIX_FM_ENDPOINT`
  to a Claude FM that exists there** (`databricks serving-endpoints list`).
  Provisioning a real Supervisor + setting `HELIX_AGENT_ENDPOINT` upgrades this
  to true multi-agent routing (Genie spaces + Knowledge Assistant).
- **Vector Search route auth = SP `all-apis` token**, not PAT/OBO (OBO usually
  lacks the `vector-search` scope → "Invalid Token"). Index name is
  env-qualified. UC REST also needs the `all-apis` scope, **not** `sql`.
- **Equity universe = 503 rows** (40 curated mega-caps + 463 backfilled). Names
  are real but some mid-cap market caps are hash-synthetic — if a sophisticated
  audience notices, frame as "demo dataset, names retained for recognizability."

## 6. Demo-copy accuracy (the *Why Databricks* lens)

`src/components/helix/why-databricks.tsx` is the narrative. Edit it through the
**built-on data-provider lens**: describe how a provider *would* architect each
surface on Databricks and the value of doing so — not strictly what this one
demo deployment wired up. So referencing Clean Rooms, Delta Sharing, MAS,
Knowledge Assistant, UniForm/Iceberg, marketplaces is fine **as the architecture
story**, even though e2dw doesn't run all of them.

The bar for an *overclaim* is therefore narrow:
- **Factual errors about Databricks** (a product that doesn't exist, or a
  capability described wrongly). Example fixed: a fictional "Reyden (Databricks
  Real-Time)" was replaced with **low-latency Databricks SQL Serverless +
  Photon**.
- **Wrong value story** for a data provider.
- **Internal inconsistencies** (a page's tag/section saying one thing, the
  explainer another) — e.g., `/portfolios` is framed as a **standard governed
  capability**: the subscriber opts to share their holdings and the publisher's
  models run against them (no special privacy badge; uses its own `portfolios`
  explainer, not the borrowed `companies-catalog` one). It deliberately does NOT
  over-claim Clean Rooms or headline Delta Sharing — sharing is the opt-in
  mechanism, the value is applying models to the customer's data on their terms.

What's genuinely running on e2dw today: Genie (4 spaces), Vector Search, AI/BI
dashboards (iframe), UC Metric Views, Statement Execution API, Unity Catalog
governance. Not running on e2dw (aspirational/architecture-only here): MAS,
Knowledge Assistant, Lakebase chat history, Clean Rooms, per-recipient Delta
Sharing, cross-cloud marketplaces.

## 7. Secrets & access (what doesn't ship in the repo)

- `.env.local` is gitignored. The **only secret** values are the auth pair:
  either `DATABRICKS_TOKEN` (a PAT, simplest for local dev) **or**
  `DATABRICKS_M2M_CLIENT_ID` / `_SECRET` (an SP). Everything else in
  `.env.example` (host, warehouse, catalog, schema, `NEXT_PUBLIC_*` mirrors) is
  non-secret config. On Databricks Apps, `DATABRICKS_CLIENT_ID` / `_SECRET` are
  auto-injected for the app SP — no secret in `app.yaml`.
- A new owner needs their **own** workspace access, SP creds, warehouse, and UC
  grants. Those are a credential handoff, not a repo artifact.

## 8. Where workspace-specific values live

Nowhere in the repo. They come from three places, all resolved at setup / deploy time:

| Source | Values |
|---|---|
| `helix.config.env` (gitignored) | profile, warehouse, catalog, schema, app name, FM endpoint, VS endpoint, Lakebase instance, Genie + dashboard IDs |
| CLI profile (via `scripts/helix_env.py`) | workspace host, workspace id, current user, app service principal, Lakebase host |
| `app.yaml.template` + `scripts/deploy.sh` | renders the above into the app's env and the build's `NEXT_PUBLIC_*` |

App SQL is unqualified (it runs against the session default catalog/schema), and the metric views
in `src/lib/metric-views.ts` use bare names, so a move needs no code change. The FINS gateway's
"no hardcoded paths" check passes on this layout.
