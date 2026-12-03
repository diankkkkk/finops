# AI Spend Intelligence — Interactivity Upgrade Spec

Goal: turn the current (static-feeling) app into a **functioning demo** matching the UX of
cfo-proserv's `/ai-cost-governance` page. Mirror proserve's mechanics (read them directly).

## Reference code (read via gh api, repo databricks-field-eng/fins-demo, subdir proserv/cfo-proserv)
- `templates/base.html` — persona dropdown (top-right), cookie+sessionStorage sync, reload logic
- `app.py` — `_resolve_persona_from_cookie`, `/api/get-page-chips`, `/api/ai-cost/*` endpoints, `/api/generate-email`
- `static/js/ai_cost.js` — client-side filter recompute, chart toggles, draggable threshold, forecast sliders, see-more, badges
- `static/modal.js` — Genie SSE streaming (status→tool_start→tool_result→token→suggested_questions), stale-guard, follow-ups
- `static/cascading_filters.js`, `static/custom_dropdowns.js` — filter cascade + custom dropdown UI

## 1. Persona selector (4 personas) — TOP PRIORITY
Top-right dropdown (like proserve). Persist via cookie + sessionStorage. On select, reframe content
(swap Key Insights, reorder/emphasize KPIs, change persona name/role in header). Personas:
| Persona | Name (display) | Lens / emphasis |
|---|---|---|
| CFO / Office of the CFO | e.g. "Priya Rao, CFO" | AI as % opex/revenue, budget vs actual, reallocation, forecast |
| Chief AI Officer / Head of AI Platform | "David Okafor, Chief AI Officer" | provider mix, model roster, surface usage, frontier-vs-open, concentration |
| FinOps / AI Governance Lead | "Sara Lindqvist, Head of AI FinOps" | budgets at risk, spend controls, governance coverage, attribution |
| LOB Leader | "Marcus Bell, Head of Retail Banking" | this unit's AI spend, run-vs-change value, ROI, chargeback |
Implement persona-scoped Key Insights + KPI ordering in the `dashboard_sections` payload keyed by
persona (pre-authored, demo-stable), with a live Claude/Genie drill-down for depth.

## 2. Working filters w/ instant client-side recompute
Wire the header dropdowns (Region, Legal Entity, LOB/Cost Centre, Workspace, Model Provider). Backend
returns per-dimension breakouts; client filters + re-sums locally (ratios recomputed, not averaged) so
every KPI/chart/table updates instantly with no refetch. Cascade + custom-dropdown UI like proserve.

## 3. Genie — streaming, thought-process, follow-ups
Wire to the real Genie space `01f19cea88251780b283f2ae1389a5ed`. SSE stream with status/tool_start/
tool_result/token/suggested_questions; stale-guard via monotonic request id + AbortController; history
cap ~12; persona-scoped starter chips. Every "Ask AI" affordance opens the drawer pre-seeded with that
question.

## 4. Signature interactions ("functioning demo" feel)
- **Clickable insight cards** → open Genie drawer with the matching question, or a drill-down detail panel.
- **Chart toggles** (e.g. Model Providers: by provider / by surface / by model roster).
- **Draggable threshold** on the Value Lens scatter (run-vs-change) — recolors points live.
- **Forecast sliders** (usage growth, IT budget %, revenue %) — update ceiling lines live (wireframe already has `scenario`).
- **See-more** expansion on the spend-controls / entity tables.
- **Action buttons** on rows (e.g. "Nudge owner", "Set fallbacks") → Claude-generated email modal via
  the workspace AI Gateway (`${host}/ai-gateway/mlflow/v1`, model `databricks-claude-sonnet-5` or available),
  with a tone selector + "AI Rewrite" (proserve `/api/generate-email` pattern).
- **Color-coded badges**: budget status (over=red, at-risk=amber, on-track=green); recoverability; concentration flag.
- Sticky filter+KPI header; hover states; skeletons; token-by-token Genie rendering.

## Then: redeploy + VERIFY
Rebuild frontend → sync → `databricks apps deploy ai-spend-intelligence`. Verify with screenshots:
(a) switching persona changes insights/KPIs, (b) a filter instantly recomputes, (c) Genie streams an
answer with thought-process + follow-ups, (d) a drill-down / nudge email works. Fix before finishing.
