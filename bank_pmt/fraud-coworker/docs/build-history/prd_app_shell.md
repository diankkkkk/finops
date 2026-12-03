# PRD: App shell on a mock scoring API (gate 2 head start)

**Version**: 1.0 | **Status**: Approved by Spencer 2026-10-20 (parallel track) | **Slug**: app_shell

## Summary

Build the demo's Databricks App (F6 UI, F9 approval screen) on the **apx** scaffold (D2), using the **coworker design system package `coworker-ds`** (D7: the one design language for every coworker console), against a **local mock** of the scoring contract in `prd_gate1.md` (Design, Interface). When gate 1's real endpoint and tables land, the app switches from mock to live through one config flag, not a rewrite. Success: all four hero beats from `docs/DEMO-PRD.md` §4 click through end to end on the mock in 6 minutes or less, and the UI passes a chrome-devtools walkthrough with dated screenshots.

## Background

- Gate 1 (data, model, scoring) runs in parallel on branch `gate-1` in `~/fraud-false-decline-demo`. This worktree (`~/fraud-false-decline-demo-app`, branch `gate-2-app`) must not touch `src/`, `resources/`, `databricks.yml` or `tests/` from gate 1, except to read them.
- The contract is fixed: `prd_gate1.md` Interface (scoring request and response fields, `scores[]` with `source/score/score_band/reason_code/simulated`, `inhouse_reasons[]`, `recommendation`, `deciding_source`, `routing_version`, `feature_source`, `disclaimer`).
- Design decisions are settled in `docs/BUILD-SPEC.md` §4 (D2 apx, D3 kit wheel, D7 tile theme, D12 routing update path, D13 two write-protection layers). Don't re-decide them.
- **Design system (read-only source): `~/pnl/agentic-disputes/design-system/`**, npm package `coworker-ds` 0.1.0. Read `DESIGN-LANGUAGE.md` first; it is binding for this UI:
  - Warm light ground (oat `--dc-bg`), white cards with radius 12, and one card per decision.
  - Color has one job each: navy for verdicts and the primary button, and amber exactly once per screen. Lava is only for live or halted agent state and links out; there are no red buttons and a decline is not an error.
  - DM Sans for prose and DM Mono only for identifiers and amounts. One caps eyebrow per screen, sentence case everywhere else.
  - No pop-in: content loads into reserved slots.
  - Words follow the labeled-rail pattern.
  - Components: `Button`, `Chip`/`ChipRow`, `StatusPill`, `CaseHero`, `IdentityChip`, `HaltBanner`, `AuditorTrail`, `XrayPlatform`/`XrayTag`/`XrayLegend`, plus `src/tokens/tokens.css`.

## Goals

- G1: apx app scaffold in `app/` (FastAPI backend + React/shadcn frontend, TanStack Router, Orval client), building with `apx` and `bun`.
- G2: Four screens, one primary action each (Spencer's refined-app rule):
  1. **Authorization feed**: live-updating list; declined good customers visibly flagged when ground truth is shown (demo toggle).
  2. **Transaction detail**: all four scores side by side, `simulated` badge on the three vendor sources, top-5 TreeSHAP reasons for the in-house score, the recommendation, and the deciding source.
  3. **Comparison view**: false-decline rate, fraud catch and approval rate by source by segment, with the hero cohort highlighted.
  4. **Proposals and approval**: the agent's proposed routing change with replayed impact (approvals recovered, fraud-loss delta, revenue kept = recovered approvals x avg ticket x 2% interchange, labeled representative), and an Approve button that shows who approved and the new routing version.
- G2b: Fraud reuses the coworker language: the transaction detail is the "case card" (one white card), with a labeled rail (`THE AUTHORIZATION`, `THE SCORES`, `WHY APPROVE` or `WHY DECLINE`, `BEFORE YOU APPROVE` on the routing change, `REVENUE KEPT`). The approval is a navy primary button with a confirm step plus a one-line consequence.
- G2c: **"Show data sources" toggle** (Disputes pattern: the show is told by revealing the machinery, not by labels). Off by default: the screens show only the working app, with no product names. On: each rail row shows what produced it, using the `coworker-ds` `XrayPlatform` / `XrayTag` / `XrayLegend` components.
  - THE SCORES: Model Serving (one call, tens of ms), with features from Lakebase.
  - CASES LIKE IT: MLflow evaluation on labeled outcomes, in Unity Catalog.
  - The proposal: an agent on AI Gateway with UC functions.
  - APPROVED: a new UC version of `fraud.rule_version`, approver identity recorded.
  - One toggle, in one place, for the whole app (one affordance per action).
- Copy follows `plays/fraud-prevention/demo-script-draft.md` in the pnl repo (`~/pnl/plays/fraud-prevention/demo-script-draft.md`): rail labels, the hero cardholder "Sam K." (cardholder since 2016, platinum, Hotel Avenida, Lisbon, EUR 842.00, 21:14 local), and the proposal card rows. On screen, say "Assumes a 2% interchange rate", never "representative" or "illustrative" (voice kill list).
- G3: Footer on every screen: "All vendor scores simulated. Score and recommendation only; the issuer authorization host decides." (DEMO-PRD §8).
- G4: Data access behind one backend interface `DataSource` with two implementations, `MockDataSource` (default, deterministic fixtures generated to the gate 1 Interface) and `LiveDataSource` (stub that calls the serving endpoint and reads UC/Lakebase; raises NotImplementedError naming gate 1 until wired). Switch by env `FRAUD_DEMO_DATA=mock|live`.
- G5: The approval path in mock mode refuses an approval-less write (a mock of T5): a direct call to the routing-write endpoint without an approval record returns 403 and the UI shows it.

## Non-Goals

- No workspace deploys, no UC/Lakebase writes, no serving calls in this track (mock only). No secrets.
- No agent (F8) logic. Proposals come from fixtures shaped like the future agent output.
- No changes to gate 1 files or to the Interface contract.
- No kit wheel integration yet (D3 lands at gate 2 with the real approval broker). Leave a clearly named seam for it.

## Requirements

- FR-1: `apx` scaffold under `app/`, app name `fraud-false-decline-demo`. Use the apx toolkit (`apx` CLI / apx MCP tools) and the `databricks-apps` and `databricks-impeccable` skills.
- FR-2: Design system:
  - **Consume `coworker-ds` as a local package dependency** (`file:` path to the design-system dir, built with its own `npm run build` into `dist/`), plus `tokens.css` imported once at the app root.
  - Use its components wherever one fits: `Button` for every button, `StatusPill` for decision state, `IdentityChip` for who acted (agent SP vs analyst vs auditor), `HaltBanner` for the T5 refusal, `AuditorTrail` for the approval trail, and `Xray*` for platform call-outs.
  - shadcn is allowed only for primitives the package lacks (table, tabs, dialog, chart container), restyled with the `--dc-*` variables.
  - Light theme only.
  - **Peer-dependency rule:** `coworker-ds` declares React ^18.3. If apx scaffolds React 19 and the package fails to build or render, try resolving to React 18 in the app. If that breaks apx, escalate. Don't fork or copy-paste the package.
- FR-3: Backend routes (FastAPI): `GET /api/feed`, `GET /api/auth/{authorization_id}`, `GET /api/comparison`, `GET /api/proposals`, `POST /api/proposals/{id}/approve`, `POST /api/routing` (approval-gated), `POST /api/feed/start|stop` (mock: toggles the fixture stream).
- FR-4: Fixtures: `app/backend/fixtures/` generated by a script from the gate 1 Interface: 2,000 authorizations, a hero-cohort good customer declined by `network_di` that the in-house model approves (beat 1 and 2), segment metrics for 72 segments with the hero cohort over-declined, and one proposal for the three `T3?XTRV` segments.
- FR-5: Frontend tests (vitest) for each screen's primary action, and backend pytest for each route incl. the 403 on an approval-less routing write.

## Acceptance Criteria

| id | Given / When / Then | verifiable | test_type | gate_file | gate_test |
|---|---|---|---|---|---|
| AC-1 | Given the worktree, when `apx` builds the app, then backend and frontend build with 0 errors and `bun run test` and `uv run pytest app` pass | true | pytest | app/tests/test_build.py | test_app_builds_and_tests_pass |
| AC-2 | Given `FRAUD_DEMO_DATA=mock`, when each route is called, then responses validate against Pydantic models whose fields equal the gate 1 Interface field names exactly | true | pytest | app/tests/test_contract.py | test_mock_matches_gate1_interface |
| AC-3 | Given no approval record, when `POST /api/routing` is called, then it returns 403 with `{"error":"approval_required"}` and the routing version does not change (planted-failure check: first prove the test fails with the guard removed) | true | pytest | app/tests/test_approval_gate.py | test_routing_write_requires_approval |
| AC-4 | Given the running app on mock, when a chrome-devtools walkthrough runs beats 1 to 4, then each screen renders with no console errors, buttons and status come from `coworker-ds` components (inspect the DOM class names), amber appears at most once per screen, no red button exists, the footer text is present on every screen, the vendor scores carry a simulated badge, and dated screenshots are saved to `docs/screenshots/2026-10-20/` | true | manual | docs/screenshots/2026-10-20/README.md | walkthrough_beats_1_to_4 |
| AC-6 | Given the running app on mock, when the "Show data sources" toggle is off, then no product name (Model Serving, Lakebase, MLflow, Unity Catalog, AI Gateway) appears in the page text. When it is on, each rail row shows its source tag via coworker-ds Xray components, and there is exactly one toggle control in the DOM | true | pytest | app/tests/test_reveal_toggle.py | test_toggle_hides_then_reveals_platform |
| AC-5 | Given `FRAUD_DEMO_DATA=live`, when the app starts, then it fails fast with a message naming gate 1 (no silent fallback to mock) | true | pytest | app/tests/test_datasource.py | test_live_stub_fails_fast |

## Risks

- Contract drift with gate 1: read `prd_gate1.md` Interface and `_relentless_state.md` Discoveries in `~/fraud-false-decline-demo` at session start; adapt fixtures if the Interface changed there.
- Nested-type responses (gate 1 R7): the frontend must accept both nested objects and JSON-string fields for `scores`, `inhouse_reasons`, `timing_ms`.

## Agent Handoff

```json
{
  "prd_version": "1.0",
  "goal": "The apx app in app/ builds, matches the gate 1 Interface on a mock data source, enforces the approval gate on routing writes, and walks through hero beats 1-4 in the browser with dated screenshots (AC-1..AC-5).",
  "success_criteria": ["AC-1 builds + tests pass", "AC-2 mock matches gate 1 Interface", "AC-3 approval-less routing write is 403 (plant-verified)", "AC-4 chrome-devtools walkthrough beats 1-4 with screenshots", "AC-5 live mode fails fast"],
  "must_have": ["FR-1 apx scaffold", "FR-2 tile theme in shadcn", "FR-3 routes", "FR-4 fixtures from the Interface", "FR-5 tests"],
  "out_of_scope": ["workspace deploys or writes", "secrets", "agent logic", "changes to gate 1 files or the Interface", "kit wheel integration"],
  "constraints": {
    "tech_stack": "apx (FastAPI + React + shadcn/ui, TanStack Router, Orval), uv, bun, Python 3.12",
    "key_files": ["prd_gate1.md (Interface, read-only)", "docs/DEMO-PRD.md", "docs/BUILD-SPEC.md", "~/pnl/agentic-disputes/design-system/src/tokens/tokens.css (read-only)", "~/pnl/agentic-disputes/app/frontend/src/theme-2027.css (read-only)", "app/"],
    "patterns": "one primary action per screen; footer disclaimer everywhere; simulated badge on vendor scores; zero em dashes in UI copy"
  },
  "preferred_skills": ["apx:apx", "databricks-apps", "databricks-impeccable:craft", "databricks-impeccable:polish"],
  "design_system": "~/pnl/agentic-disputes/design-system (coworker-ds, DESIGN-LANGUAGE.md is binding)",
  "escalate_on": ["any need to deploy or write to the workspace", "any need for a secret", "a gate 1 Interface ambiguity", "any change to files outside app/, docs/screenshots/, prd_app_shell.md, _relentless_state.md"],
  "loop_guards": {"max_iterations": 7, "state_hash_check": true, "heartbeat_interval_seconds": 30, "on_stuck": "pause_and_surface", "state_persistence": "local_disk"}
}
```
