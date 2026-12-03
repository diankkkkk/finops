# Archived views (not built, not routed)

Unreachable pages removed from the app (no nav link pointed to them). Kept for reference only.
They are outside `client/src`, so neither tsc nor Vite compiles them.

- `client-views/HomeView.tsx` — template landing page at `/assistant` (example story, hard-coded).
- `client-views/AnalyticsView.tsx` — `/analytics`, unlinked.
- `client-views/DashboardView.tsx` — `/dashboard`, unlinked.

To restore: move back under `client/src/<dir>/` and re-add the import + route in `client/src/App.tsx`.
- `client-views/StrategicReviewsView.tsx` — VP `/vp/reviews` "Decisions in Flight". Every row was scripted
  (statuses, people, confidences, "awaiting attrition data") — no source table holds VP decision threads.
  Archived until a VP decision log exists. The scripted rows are inlined at the bottom of the file.

## Dead-code sweep (2026-10-28)

Moved here because nothing in the running app reached them (verified by import graph + grep). Nothing under
`_archive/` is compiled (`tsconfig.*` include only `client/src`, `server`, `shared`, `config`).

| Archived | Was | Why dead |
|---|---|---|
| `client/architecture/IngestionFlow.tsx`, `RtPitch.tsx` | Platform-page diagrams | Never imported |
| `client/chat/ChatView.tsx` | Full-page chat | No route (`/c/:id` → `ChatRedirect`) |
| `server/agent/tools/genie.ts` | `ask_genie` agent tool | Agent uses `lib/genieDirect.ts` |
| `server/routes/activity.ts` | `GET /api/activity/recent` | No client caller (feed page was archived) |
| `server/routes/genie.ts` | `POST /api/genie/ask` | On-page Genie chat removed from client |
| `config/app.cloudsync.json` | Template config variant | Never referenced |
| `config/queries/{finding_facts,weekly_handoffs,payments_by_queue,credits_by_client}.sql` | `/api/charts/*` queries | No caller (only the archived AnalyticsView used them); removed from `QUERY_FILES` |
| `snippets/*.txt` | Unused exports cut from live files: `cadenceBuckets`, `useConversation{Messages,Loading,Error}`, `getStoredTheme`, `fetchWarehouse` + `GET /api/warehouse`, `fetchActivity`, `recentActivity` + `ActivityEvent` | No importer / no caller |

To restore a route: move the file back and re-add its `register*Routes(...)` call in `server/server.ts`.
`shared/appkit-types/analytics.d.ts` still lists the four archived query keys until the next typegen run (harmless).
