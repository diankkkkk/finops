STATUS: IN_PROGRESS

## Completed
[STEP] Session 2 start: read handoff + state — app/ not yet created

[STEP] Read gate1 Interface, DEMO-PRD §4/§8, BUILD-SPEC §4, DESIGN-LANGUAGE.md, coworker-ds .d.ts — contract unchanged in gate-1 discoveries
[STEP] Built coworker-ds (npm ci && npm run build) — dist/coworker-ds.{js,css} created; dist/ + node_modules gitignored in disputes repo
[STEP] apx init in /tmp then rsync to app/ (Python 3.12 pinned); added coworker-ds file: dep, vitest3+RTL+jsdom, pytest/httpx; baseline `apx build` OK
[STEP] backend/contract.py (gate1 Interface models, extra=forbid, JSON-string tolerant), backend/routing.py (port of gate1 segments+routing)
[STEP] backend/fixtures/generate.py -> authorizations.json(2000, hero 4100231 at idx 39 T3OXTRV declined by network 812, inhouse 1.5), routing_v1(72), segment_metrics(288), proposals(1: recovered 2736, revenue_kept 43.8k)
[STEP] backend models.py, datasource.py (DataSource ABC, MockDataSource stream+versioned routing, MockApprovalBroker KIT_SEAM, LiveDataSource fails fast), router.py (all FR-3 routes + GET /api/routing, /api/me), lazy WorkspaceClient in core/_defaults.py
[STEP] pytest app/tests: test_contract (parses prd_gate1.md Interface), test_approval_gate, test_datasource, test_routes, test_fixtures — 23 passed
[STEP] AC-3 planted failure: replaced broker.require with a fake approval in datasource.py -> test_routing_write_requires_approval FAILED (200 != 403); restored -> 4 passed. AC-3 PASS

[STEP] Session 3 start: read handoff+state; session-1 ESCALATION note was about apx MCP check loop -> avoid mcp check, use `apx` CLI

[STEP] Verified s2 screens exist (feed/detail/comparison/proposals + parts.tsx); bunx tsc --noEmit clean
[STEP] scripts/dump_ui_snapshot.py -> ui/test/api-snapshot.json (11 recorded responses incl 403 approval_required); vitest harness + 4 screen tests written
[STEP] bun run test: 9 passed / 4 files; renamed vitest.config.ts -> vitest.config.mts, tsconfig include updated
[STEP] app/tests/test_build.py (AC-1 gate, marker build): PASS in 42s. AC-1 PASS. AC-2/3/5 tests still green (23 passed via `uv run --project app pytest app -m 'not build'`)
[STEP] app/README.md rewritten

[STEP] Session 4 start: read handoff+state; AC-4 next (AC-6 test status to verify)

[STEP] s4 backend: AuthContext presentation fields + rules_fired, generator hero per demo script (EUR 842.00, 20:14Z=21:14 Lisbon, tenure 3800d), finding computed 3.9x, trail sources product-free; regenerated fixtures, api-snapshot, api.ts; pytest 23 passed
[STEP] s4 ui/components/fraud/reveal.tsx written
[STEP] s4 UI: RevealToggle in topbar, Source tags on every rail row, demo-script copy on detail/proposals, 'representative' removed; tsc clean, vitest 9 passed
[STEP] s4 AC-6: ui/test/reveal.test.tsx (5) + app/tests/test_reveal_toggle.py (2) pass; planted failure (Source renders XrayTag xrayOn={false}) -> 5/5 vitest fail; restored. AC-6 PASS

[STEP] Session 5 start: read handoff+state; AC-4 walkthrough next

[STEP] Session 6 start: read handoff+state; screenshots 01,02 exist; continuing AC-4 beats 2-4

[STEP] s6 feed audit: amber 2 (hero row bar + truth text) -> truth text now navy (globals.css:86)

[STEP] Session 7 start: read handoff+state; continuing AC-4 beats 2-4 (feed amber fix uncommitted in globals.css)

## In Progress
Working on: AC-4 walkthrough (apx dev start, chrome-devtools, screenshots)

## Discoveries
- s4: AC-6 was never built; s3 handoff listing only AC-4 was wrong
- XrayTag xrayOn=false only hides via CSS (.src-tag display:none) -> text stays in DOM; app glue renders null when off
- XrayPlatform has hardcoded disputes copy ('normal disputes app', Case Agent, Genie), no props -> not used; flag as DS gap
- gate1 static rules: cnp_high_amount needs amount>=1500, so hero (842 CNP) fires no rule; script's 'cross-border travel rule' does not exist -> decision copy is data-driven
- `uv run pytest app` from worktree root picks gate-1 root .venv (starlette wants httpx2) -> `uv run --project app pytest app`
- vitest tests use ui/test/api-snapshot.json recorded by scripts/dump_ui_snapshot.py; refresh after backend changes
- coworker-ds dist/ did not exist; built in place (gitignored by disputes repo root). tokens scoped to .dc-root (must wrap app). styles.css pulls DM fonts from Google Fonts
- StatusPill maps only dispute statuses; unknown strings render label=status, tone=muted. AWAITING_ANALYST_APPROVAL=amber 'In review'; APPROVED='Filed' (wrong word for fraud) -> pass custom labels like 'Approved'
- Button has no type=submit/aria passthrough issues: spreads ...rest so data-testid works

- apx merges ui/vite.config.ts (root=uiRoot, no configFile:false) -> put resolve.dedupe there
- gate 1 facts used: bands low<300/medium<600/high<800/critical; routing v1 network_di_rules 700/650 + static rules cnp_high_amount(+60), digital_goods_cnp(+40); AUTH_STATUS declined/referral/approved; response codes 59/01/00
- fixture stream over-samples hero cohort (every 11th after idx 39), all declined under v1

## Remaining
- AC-4 (walkthrough + screenshots)

## Blockers
