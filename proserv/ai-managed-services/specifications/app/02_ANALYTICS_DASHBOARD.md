# Analytics & Dashboard Pages

> **ARCHIVED.** `/analytics`, `/dashboard` and the template landing page (`/assistant`, HomeView) were never linked from the nav and have been moved to `app/_archive/client-views/` (not compiled, no routes). The spec below is kept for reference only.

Two sidebar pages, both analytics, different reasons. Keep both.

## Analytics page (`/analytics`)
Warehouse-backed charts rendered in-app via `@databricks/appkit-ui/react` (`LineChart`, `BarChart`, `DataTable`). Header shows warehouse name + state. Queries in `config/queries/*.sql`, typed at build. The in-app surface for the operator who's already in the cockpit and wants to drill a finding without context-switching.

### Layout
**Top row:** Weekly handoffs per incident — affected vs cohort (line chart, full width) — the hero divergence from `gold_handoff_weekly`. Cohort flat ~1.6, affected climb to 3.1 and peak 3 weeks ago. The chart that started everything.

**Second row:** Payments incidents by queue (bar chart, left) — `Tier 1 - General` towers (the mis-triage path), colored by `is_mistriaged`. | Credits exposed by client (table, right) — client, tier, credits $, handoffs/incident, FCR%, breach-window days. Meridian tops it.

**Third row:** Client drill-down (full width) — dropdown picks a client → its weekly handoffs + open backlog as bars. Click a client/finding → Findings page pre-filtered (`?finding=` / `?client=`).

### Queries
- `weekly_handoffs` — `week`, `cohort_label`, `AVG(handoffs_per_incident)` from `gold_handoff_weekly`, GROUP BY 1,2, ORDER BY week. (Affected vs Cohort series.)
- `payments_by_queue` — `queue`, `is_mistriaged`, `COUNT(*)` from `silver_incidents WHERE is_payments`, GROUP BY 1,2, ORDER BY 3 DESC.
- `credits_by_client` — `client_name`, `tier`, `credits_exposed_usd`, `handoffs_per_incident`, `fcr_pct`, `breach_window_days` from `gold_client_scorecard`, ORDER BY credits_exposed_usd DESC. Click a row → Findings pre-filtered by client.

> Rollups via widget-level GROUP BY on silver/gold — no extra tables. Update `AnalyticsView.tsx` queryKey list to match the kept files; point every `FROM` at the real `{catalog}.{schema}`.

## Dashboard page (`/dashboard`)
Embed the AI/BI dashboard from `04-ai-bi.md` (Section B) as a full-page SSO iframe. Look up `dashboard_id` in `resources.json` → `config.dashboardId`. Do not rebuild — point at the existing one. Proves a published AI/BI dashboard lives inside a custom app with the same SSO + data.
