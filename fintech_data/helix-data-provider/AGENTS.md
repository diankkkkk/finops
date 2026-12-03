# AGENTS.md

Pointer doc for AI agents (Claude Code, Cursor, etc.) working on this repo.

## What this is

A subscriber-facing data-provider demo (Helix). Single-tenant, no auth flow,
no user management — the persona is set in `localStorage` via the Demo Setup
gear. See `README.md` for surfaces; see `DEMO_SCRIPT.md` for the talk track
the demo is designed to support.

## Where things live

- `src/app/` — Next.js App Router routes and API handlers.
- `src/components/helix/` — Helix-specific UI (topbar, left-nav, product
  detail tabs, dashboard embed, persona / brand context, ontology cards).
- `src/components/ui/` — shadcn/ui primitives.
- `src/lib/` — data model + helpers:
  - `products.ts`, `models.ts` — catalog content.
  - `product-extras.ts`, `model-extras.ts` — Use Cases / Benefits / Features.
  - `personas.ts`, `brand.ts` — Demo Setup knobs.
  - `metric-views.ts`, `ontology-schema.ts`, `ontology-export.ts` —
    Certified UC Metric Views + formal W3C OWL schema docs.
  - `databricks-sql.ts` — SQL execute helper (mints sql-scoped Apps SP token).
  - `mcp-config.ts` — MCP server URLs for the Connect AI page.

## Important Databricks patterns

- **Dashboard embed**: `src/components/helix/dashboard-embed.tsx` uses the
  `@databricks/aibi-client` SDK with a 2-step OAuth scoped token. The token-
  mint route is `src/app/api/embed-token/route.ts`. It accepts both the Apps-
  auto-injected `DATABRICKS_CLIENT_ID/_SECRET` and local `DATABRICKS_M2M_*`
  names. The Service Principal needs `CAN_RUN` on each dashboard.
- **SQL execute**: `src/lib/databricks-sql.ts` mints a `sql`-scoped Apps SP
  token (cached) and calls `/api/2.0/sql/statements/`. Falls back to OBO
  token and PAT for local dev. The SP needs `CAN_USE` on the warehouse and
  `USE CATALOG / USE SCHEMA / SELECT` on the target schemas.
- **Persona + Brand context** live in `src/components/helix/persona-context.tsx`
  and `brand-context.tsx`. Both persist to `localStorage` and re-render the
  UI live when the Demo Setup gear flips them.
- **BrandedText** (`src/components/helix/branded-text.tsx`) swaps the literal
  string "Helix" → `brand.name` at render time. Use it whenever user-visible
  copy mentions the app name.

## Conventions

- **Don't reintroduce upstream Firefly patterns.** No better-auth, no Drizzle,
  no Postgres, no Go proxy, no multi-tenant org switching. The orphan cleanup
  removed all of that.
- **Run `pnpm run testBuild`** (not `pnpm run build`) when verifying changes.
  It builds into `.next-test/` so it doesn't conflict with the dev server's
  `.next/`. See `CLAUDE.md`.
- **Path renamed**: project lives at `~/helix-data-provider-demo`.
  Active workspace catalog is `dataprovider_demo`. (A legacy
  workspace-side catalog may still exist under an older name in the
  deployment workspace; that's purely a deploy artifact.)
