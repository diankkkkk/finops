STATUS: IN_PROGRESS

## Completed
[STEP] Session 1 init — read handoff (PRD-writing session) + state; gate 1 NOT merged to main (main a89923e) -> Phase A only (app/ with fakes)
[STEP] Vendored kit wheel + lockfile into app/vendor (sha256 47daf0a4 matches), uv path dependency added (app/pyproject.toml, uv.lock); fins_coworker imports OK
[STEP] Wrote backend/live/__init__.py + live/warehouse.py (Warehouse.as_user fail-closed via kit OBOIdentityPolicy, as_app, typed params, query_tags app+route, chunked results)
[STEP] datasource.py: LiveDataSource(warehouse, routing_store, feed_jobs) with bind(identity) -> OBO Session; feed/auth/comparison/proposals SQL on ops.feed_event, fraud.segment_metrics, ops.routing_proposal+routing_change_audit; DataSource.bind default self; dependency binds OBOIdentity.from_headers; app.py 401 user_identity_required + 503 not_ready handlers
[STEP] Wrote app/tests/fakes.py (fake statement-execution keyed by route query tag, records token per statement; fixtures reshaped to gate 2 columns)
[STEP] app/tests/test_live_obo.py 7 passed (reads as user token, 401 x3 header variants x9 routes runs nothing, mock needs no token, token never logged/echoed, typed params + no literals). Plants: SP fallback on no token -> 3 failed; reads as app SP -> 1 failed; restored -> full suite 32 passed
[STEP] Found apx build requirements.txt lists only the app wheel -> pip would fail on fins-coworker-kit (not on PyPI). Added app/scripts/stage_vendor.py (sha256 verify vs lockfile, copy wheel into .build, list first, idempotent), tests/test_vendor.py 3 passed (tamper -> fails, stages nothing), test_build.py runs it; ty fixes in warehouse.py + fakes.py
[STEP] Committed 8ba9223 + 9f26776 (fake token renamed, no 'dapi' for AC-26 scan)
[STEP] Full suites: pytest 35 passed, vitest 14 passed; clean py3.11 venv installs .build/requirements.txt and imports the app
[STEP] S2: wrote app/.../live/approval_state.py (LakebaseApprovalState: FOR UPDATE case_head, 3-claim ON CONFLICT, executions insert, routing upsert; executor commit/rollback; ContextVar bound txn) and live/governance.py (REGISTRY apply_routing_change passes kit surfaces, FraudIdentityAttestor, FraudCapabilityAuthorizer, RoutingDispatcher, Governance.approve)
[STEP] S2: tests/fakes.py broker plane (FakeMe /Me per token, FakeLedger with commit authors, FakeRuleVersions, FakeLakebase txn copy-on-commit with fail_upsert) + tests/test_kit_broker.py 13 passed: 5 refusals (no approval, other digest, approver==proposer, SP-in-group + non-member), exact once, replay refused, execute identity, unattested approver x5, proposer commit check, expiry, stale routing, concurrent -> one version, UC-then-Lakebase failure converges (recovered=True, 1 UC write), dispatch outside txn refused
[STEP] S2: plants on governance.py: SP may approve -> 1 failed; skip commit-author check -> 1 failed; skip audit recovery -> 1 failed; restored -> 13 passed
[STEP] S2: LiveDataSource(governance=...) approve() via Governance.approve (Conflict already_approved/proposal_changed, ApprovalDenied -> router 403 approval_denied, approved_by = attested email); route test 200/403/409 + bare write 403 -> 14 passed; full pytest 50 passed, vitest 14 passed, apx dev check clean
[STEP] S3 init — gate 1 still unmerged (main a89923e); Phase A, target AC-3

[STEP] S3: wrote app/.../live/startup.py (LiveConfig.from_env names first unset env of 8 required + PGUSER default DATABRICKS_CLIENT_ID; start(): warehouse SELECT 1 as app SP -> endpoint state READY -> Lakebase routing 73 rows; LiveStartupError(dependency) "no mock fallback"), live/lakebase.py (LakebaseStore: psycopg_pool kwargs password refreshed every 35 min on a daemon thread, max_lifetime 45 min, rows() in RoutingRow shape, connect() non-autocommit for LakebaseApprovalExecutor), live/jobs.py (FeedJobs run_now once / cancel_all_runs), live/scoring.py (state()); datasource.LiveDataSource.from_env(env) uses startup.start; GATE1_NOT_WIRED removed; psycopg[binary]+psycopg-pool added
[STEP] S3: tests/test_datasource.py rewritten (AC-3): 4 broken-probe cases through the real app lifespan, later probes never run, all-pass serves /api/routing 73 rows live + 401 without token, 8 missing-env cases, uvicorn subprocess exits naming DATABRICKS_WAREHOUSE_ID, FeedJobs; tests/test_live_lakebase.py 3 (row shape, refresh window + current credential, background refresh) -> 20 passed
[STEP] S3: plants: endpoint NOT_READY accepted -> 1 failed; row count skipped -> 1 failed; mock fallback on LiveStartupError -> 4 failed; restored -> pass
[STEP] S3: full pytest 66 passed, vitest 14 passed, apx dev check clean (ty fix: lakebase rows() uses ROUTING_COLUMNS, not cur.description). Commit ec6f7d1. AC-3 DONE offline
[STEP] S4 init — gate 1 still unmerged (main a89923e); Phase A, target AC-2
[STEP] S4: live detail rescoring: datasource._RESCORE_SQL (v_authorization_enriched JOIN v_score_wide, OBO, casts from gate 1 sample_requests.py) + ScoringEndpoint.score (serving_endpoints.query dataframe_records, app SP) + Scorer protocol, LiveDataSource(…, scoring, governance); fakes: history rows, recorded predictions, served(json_strings) R7 switch. 66 passed (uncommitted)
[STEP] S4: live/uc.py UcProposalLedger (routing_proposal read, table_changes insert _commit_version -> DESCRIBE HISTORY userName) + UcRuleVersionStore (audit applied, one MERGE insert N+1/supersede, audit INSERT via from_json inline); Warehouse.user_client(token) fail-closed; from_env builds Governance(UC ledger/store, LakebaseApprovalExecutor(lakebase.connect)); fakes answer the 6 broker routes. 66 passed (uncommitted)
[STEP] S4: tests/snapshots/api_schema.json (mock, 10 paths/27 schemas; UPDATE_API_SNAPSHOT=1 regenerates) + tests/test_api_schema_snapshot.py (4: mock and live lifespan 0 diffs, additions allowed, diff detector not vacuous) + tests/test_live_datasource.py (AC-2 x nested/json_string: 16 route calls mock vs live, model validate + shape equal, rescore via endpoint as app SP read as user, approve via kit broker on UC ledger/store SQL -> v2 once, 409s; from_env wires Governance; commit_author). Full pytest 74 passed. Next: plants
[STEP] S4: plants: FeedOut gains a field -> 4 failed (snapshot + AC-2); rescore read as app SP -> 2 failed; contract R7 decode removed -> json_string case failed, nested passed; a value-only change (finding='') is not caught (by design: shape + model check, not copy). Restored -> pytest 74 passed, vitest 14 passed, apx check (tsc + ty) clean
[STEP] S4: commit 37af2b7. AC-2 DONE offline
[STEP] S5 init — gate 1 still unmerged (main a89923e); Phase A, parent-note items (hero segments first)
[STEP] S5: HERO_SEGMENTS=(T3OXTRV,T3MXTRV) in routing.py; generate.py hero slots online/mobile only (same-length choice list keeps RNG stream), title/finding copy 'online and mobile travel'; comparison.tsx + proposals.tsx copy; fixtures + ui api-snapshot regenerated; test_routes/test_fixtures/comparison.test updated. pytest 74, vitest 14. Commit 4f2df3d
[STEP] S5: inject-next backend: models RecordedResponse+InjectOut (additive), POST /api/feed/inject-next (operation injectNext); Mock: meta.json injector_authorization_id 4113982 (generator _injector_pick: newest hero good v1-declined that proposed routing approves), scored under current version, merged into feed by stream position, authorization() returns latest send; Live: app SP reads ops.injector_pick (pick_id, request, context, response) + scores via endpoint + INSERT ops.feed_event injected=true; context auth_status follows endpoint rec. tests/test_injector.py 7 passed; plants (predicted rec -> 3 failed; app-SP calls as user -> 2 failed); restored
[STEP] S5: inject-next UI: proposals approved state 'Send the next authorization' (secondary) -> rail 'The next one' with S10 copy from InjectOut (title when rec=approve; versions from picked_at + item), Source Model Serving reveal detail; feed rowKeys disambiguate repeated ids; .ffd-lead css; ui snapshot records POST inject-next approved; proposals.test +1. apx check clean, pytest 81, vitest 15. Commit 45f7ddc
[STEP] S5 (uncommitted): FR-13 backend: models AgentRunOut/Refusal/AgentAttemptOut; live/jobs.py run_phase/started_at + AgentJobs (run_now portfolio_agent mode=run_now; gate_t5 plant=none trigger=app; attempt_run refuses runs of other jobs); startup REQUIRED_ENV + FRAUD_DEMO_AGENT_JOB_ID, FRAUD_DEMO_T5_JOB_ID, LiveParts.agent_jobs; Mock timed phases (queue 1s, agent 6s, attempt 4s) + MOCK_REFUSALS x3; Live: agent outcome via OBO count(ops.routing_proposal where agent_run_id), attempt result via app SP ops.t5_refusal (plant='none'); routes runAgent/latestAgentRun/agentAttempt/agentAttemptResult. Mock smoke OK. Next: fakes jobs + tests/test_agent_routes.py, then UI

[HANDOFF] Session 5 ended — context_limit
[STEP] S6 init — target AC-21 (FR-13 agent routes verify + UI)
[STEP] S6: pytest 88 passed (test_agent_routes incl.) excl test_build; vitest proposals.test.tsx: old 403 test replaced by 4 AC-21 tests (mock attempt: 1 HaltBanner + IdentityChip, no POST /api/routing; live-shaped SP app id 2 layers; unchanged=false copy; Run now reserved slot) -> 18 passed. UI plants: 1 refusal only -> 2 failed; always 'nothing written' -> 1 failed; no chip -> 2 failed; restored
[STEP] S6: backend plants test_agent_routes: attempt_run accepts other jobs -> 1 failed; no trigger=app -> 1 failed; t5_refusal SQL without plant='none' -> passed (gap: fake filtered itself). Fixed fakes.py (filters only if SQL does) + plant row unchanged=False -> plant now 1 failed; restored 6 passed
[STEP] S6: fixed broken node_modules/coworker-ds (bun file: dep had self-referencing relative symlinks -> tsc TS2307; rm + bun install restores absolute links). apx check clean, pytest 89 passed (incl test_build), vitest 18. Commit 78c2076. AC-21 Phase A part DONE (gate half Phase B)
[STEP] S6: AC-25 Phase A: tests/test_reveal_toggle.py +test_live_payloads_voice_and_integrity (AC-2 live fakes: no em dash in any body, no product names, no first person on card/trail pending+approved, vendor simulated + disclaimer on every response), +test_ui_and_card_copy_have_no_em_dash (ui ts/tsx/css/json + backend py/json; fixed core/_static.py docstring), +vacuity check; vitest revenue row has INTERCHANGE_NOTE. Plants (fake proposal 'We found', em dash title, 'Lakebase' trail source) -> each 1 failed; restored
[STEP] S6: pytest 92 passed, vitest 18 passed, apx check clean. Commit 82471bf. AC-25 Phase A part DONE (DOM on live payloads = Phase B)
[HANDOFF] Session 6 ended cleanly — next: 10/21 UI fixes 1-7
[STEP] S7 init — checking gate 1 merge; Phase A 10/21 UI fixes

[STEP] S8 init — gate 1 still unmerged (main a89923e); Phase A 10/21 UI fixes (S7 cut off during audit)
[STEP] S8: audit: none of 10/21 UI fixes 1-7 done yet
[STEP] S8: item 1 score scale: contract.ts SCORE_MAX/SCORE_SCALE_NOTE/scoreText (one 0-999 whole-number mapping), used for scores + thresholds in detail, feed, proposals, injector; scale note under The scores; detail.test +2 (4 passed); plant raw toFixed(1) + no note -> 1 failed; restored
[STEP] S8: item 2 one segment map: contract.ts SEGMENT_TENURE/CHANNEL/BORDER + segmentParts; segmentLabel, segmentShort ('5+ years · online · cross-border · travel'), cohortLabel(codes) ('5+ year cardholders on cross-border online and mobile travel') + sentence(); comparison/detail/proposals use cohortLabel (no typed cohort text); feed.test +1, comparison.test text updated; vitest 21 passed; plant '5y+' in segmentShort -> 1 failed; restored
[STEP] S8: item 3 external figure: contract.ts EXTERNAL_FIGURE.anotherCard {text, source 'Javelin, 2024'} + cited(); detail Cost row prints source on screen (toggle off); detail.test +1 (5 passed); plant uncited -> 1 failed; restored
[STEP] S8 (uncommitted): item 4 backend: models T4SegmentRow + CasesOut (additive); fixtures/generate.py _t4_offline_result -> t4_offline_result.json (73 rows, gate 1 column shape, other fixtures byte-identical); datasource cases_population/cases_out (AC-8 pooling round(n*rate)), Mock.cases (source 'mock fixture'), Live.cases (_CASES_SQL OBO on ops.t4_offline_result latest passing plant=none run, split(:segment_codes)); GET /api/cases/{segment_code} getCases (404). Mock smoke OK. Next: fakes route 'cases' + tests/test_cases.py, then UI
[STEP] S8 (uncommitted): item 4 tests: fakes Tables.t4_offline_result (passing run t4-run-7 + planted t4-run-8 + validation rows) + 'cases' handler filtering only as SQL does + obo_identity(); tests/test_cases.py 4 passed (AC-8 pooling, fixture shape 16 cols/73 rows + labeled mock, live OBO reads passing test rows, routes 401/404/503). Plants: no plant filter -> 1 failed; mock labeled as T4 table -> 2 failed; restored. Next: UI detail Cases via getCases + snapshot
[STEP] S8 (uncommitted): item 4 UI: api.ts regenerated (refresh_openapi); detail Cases uses useGetCasesSuspense (no comparison fetch, no browser math), source rail ops.t4_offline_result + run id, visible 'mock numbers' tag when source=mock fixture; dump_ui_snapshot records 'GET /api/cases hero', harness serves it; detail.test +2 (mock labeled; live-shaped override 18.4%/10.3%/92.7%/95.5%, no tag) -> vitest 24 passed; plants (never tag, always tag) -> each 1 failed; restored
[STEP] S8: pytest 96 passed, vitest 24 passed, apx check clean. Commit 648a2c2 (10/21 items 1-4)
[STEP] S8: items 5-7: index.tsx marked row (newest declined hero cohort, data-cohort=declined, navy edge in globals.css, amber stays flag-only); parts.tsx PresenceChip (wraps DS IdentityChip, data-label per pip, CSS hover ::after) + presenceLabel, used in __root and proposals; Decided by 'Network score, routing v1'; feed.test +3 -> vitest 27; plants (no labels, amber marker, old copy) -> each 1 failed; restored; apx check clean, test_reveal_toggle+schema 9 passed. Commit (see git log)
[HANDOFF] Session 8 ended cleanly: 10/21 UI fixes 1-7 done (648a2c2, d4de48e). pytest 96, vitest 27, apx check clean. Next: Beat 2 source_matrix
[STEP] S9 init — gate 1 still unmerged (main a89923e); Phase A Beat 2 source_matrix
[STEP] S9 (uncommitted): generate.py _t4_source_matrix (gate 1 ops.t4_source_matrix columns, n_fraud>=30, own RNG SEED+25) -> fixtures/t4_source_matrix.json 272 rows/68 segs, winners issuer 19/ews 17/network 16/plaid 16, issuer wins both hero; other fixtures byte-identical

[STEP] S9 (uncommitted): models SourceMatrixRow/SourceMatrixOut (additive), GET /api/source-matrix getSourceMatrix; datasource.source_matrix_out (hero declared order, SOURCES order, is_lowest_fdr passed through), Mock.source_matrix (fixture, 'mock fixture'), Live _SOURCE_MATRIX_SQL OBO (same latest passing plant=none T4 run as cases); fakes t4_source_matrix (+planted run-8 network wins) + 'source_matrix' handler; tests/test_source_matrix.py 3 passed; plants (no run join, plant/passed filter dropped, app-SP read) -> each 1 failed; restored

[STEP] S9 (uncommitted): UI: api.ts regenerated; comparison.tsx table now reads GET /api/source-matrix (Matrix: FDR/Fraud catch toggle, Good customers col, data-winner from is_lowest_fdr only, ROUTE_BY_SEGMENT line only when >1 winning source, 'mock numbers' tag, Source reveal ops.t4_source_matrix + run id); cohort tiles still from /api/comparison; harness + dump_ui_snapshot record GET /api/source-matrix; comparison.test +2 (4 passed). UI plants (browser-computed winner, claim always, no mock tag) -> each 1 failed; restored

[STEP] S9: commit a762538 Beat 2 source matrix (pytest 99, vitest 29, apx check clean)
[STEP] S9 (uncommitted): feature_source reveal (Genie S1): contract.ts featureSourceText (rtm -> real-time stream; missing -> defaults; else 'Features from Lakebase, seeded in batch.'), detail screen's two features.card_features reveals use it (drops 'read at swipe time'/'live features'); detail.test +3 (batch_seed, rtm, missing); plants (old copy -> 3 failed; rtm ignored -> 2 failed); restored 10 passed

[STEP] S9: commit 0a669af feature_source reveal (pytest 99, vitest 32)
[HANDOFF] Session 9 ended cleanly: all Phase A items done (parent note 1-6, 10/21 UI fixes 1-7). Phase B blocked on gate 1 merge
[STEP] S10 init — gate 1 still unmerged (main a89923e); Phase A optional NFR-7 browser-math gaps
[STEP] S10: NFR-7 browser math moved server side: models CohortMetric/CohortOut/FeedSummaryOut (additive); DataSource.cohort() (pools comparison() hero rows, source by mode) + feed_summary(limit) (feed() declined good, interchange 0.02 rounded) concrete on the ABC; GET /api/comparison/cohort getCohort, GET /api/feed/summary getFeedSummary; comparison.tsx tiles read cohort (no sum/reduce), index.tsx summary via useGetFeedSummary enabled only while truth shown; api.ts regenerated, ui snapshot + harness record both. tests/test_server_figures.py 6, vitest +2 (34). Plants: one-segment pooling -> 2 failed; count fraud declines -> passed first (no fraud decline in view), added mixed-feed unit test -> 1 failed; browser rate -> vitest 1 + static 1 failed; summary fetched with truth off -> 1 failed; restored. pytest 105, vitest 34, apx check clean
[STEP] S10: commit beeeacc NFR-7 server-side figures
[HANDOFF] Session 10 ended cleanly: Phase A has no open items. Phase B waits for gate 1 PR #1 merge to main

[STEP] S11 init: gate 1 still not merged (origin/main a89923e, gate-1 94d61b1 only on origin/gate-1, PR #1 open). Phase A has no open items, so no code changes
[HANDOFF] Session 11 ended cleanly: blocked on the gate 1 merge

[STEP] S12 init: gate 1 still not merged (origin/main a89923e; origin/gate-1 94d61b1, PR #1 open). Phase A has no open items, so no code changes
[HANDOFF] Session 12 ended cleanly: blocked on the gate 1 merge

[STEP] S13 init: gate 1 still not merged (origin/main a89923e; origin/gate-1 94d61b1, PR #1 open). Phase A has no open items, so no code changes
[HANDOFF] Session 13 ended cleanly: blocked on the gate 1 merge

## In Progress
Working on: nothing in flight. Next: check gate 1 merge (origin/main in ~/fraud-false-decline-demo); Phase B only after it lands

## Discoveries
- Gate 1 routing has 73 rows incl segment_code FALLBACK (gate 1 src/common/segments.py FALLBACK_CODE); the mock fixture routing_v1 has only 72, so tests/fakes.FakeRoutingStore appends a FALLBACK row (mock fixture unchanged)
- Tests that start the app in live mode MUST monkeypatch live.warehouse._workspace_client (OBO user client factory): the real SDK client against the fake host hangs past pytest-timeout
- from_env now wires Governance (UcProposalLedger/UcRuleVersionStore in live/uc.py, LakebaseApprovalExecutor). LakebaseApprovalState SQL itself is still only exercised in Phase B (tests use FakeLakebase executor)
- Beat 2 source_matrix (parent note): ComparisonOut is in the frozen snapshot, so the matrix must be an additive route/model (e.g. GET /api/source-matrix), not a change to /api/comparison
- New routes (inject-next, FR-13) only add to the OpenAPI doc; schema_differences allows additions, no snapshot regen needed
- ops.routing_change_audit.lakebase_committed_at is written NULL by the UC audit insert (UC goes before Lakebase); fill or drop in Phase B DDL
- Live env names (unverified until S2/FR-1): DATABRICKS_WAREHOUSE_ID, FRAUD_DEMO_CATALOG, FRAUD_DEMO_SCORING_ENDPOINT, LAKEBASE_ENDPOINT, PGHOST, PGDATABASE (default fraud_online), PGUSER (default DATABRICKS_CLIENT_ID), FRAUD_DEMO_FEED_JOB_ID, FRAUD_DEMO_AGENT_SP, FRAUD_DEMO_APPROVERS_GROUP -> resources/app.yml env must set these
- app/package.json + bun.lock carry TanStack patch bumps from the build test's bun install; left uncommitted
- apx 0.3.8 build has no hook and .build/requirements.txt lists only the app wheel: run `uv run python scripts/stage_vendor.py` after every `apx build` (kit not on PyPI). Parent's fraud-ffd-ui redeploy must include this step
- vitest 3 needs `bun run test --bail 1`
- ty rejects WorkspaceClient class as the kit's client_factory (WorkspaceClientLike protocol) -> wrap in a function
- Unverified until Phase B: `LIMIT :limit` parameter marker on DBSQL; ops.feed_event needs an `injected` column (FR-4/AC-27, missing from the PRD data-model list); app reads card JSON keys `title` and `the_pattern` (run_agent.py must write them)
- Kit OBOIdentity/OBOIdentityPolicy (fins_coworker.identity): user_client(token, allow_service_principal=False) is fail-closed, builds client_factory(host=service_client.config.host, token, auth_type="pat"); token repr redacted. Wheel has no runtime deps
- gate 1 fraud.rule_version status COMMENT has no 'superseded' (PRD says superseded) -> kept PRD value, confirm Phase B
- UC idempotency: rule_version_ids fixed in signed proposed_rows + MERGE WHEN NOT MATCHED -> retry is a UC no-op
- Live approve: the `approver` header arg is display only; approved_by is the /Me-attested email. Live ledger/store SQL (table_changes + DESCRIBE HISTORY author, UC MERGE + audit) not written yet: Governance needs live ProposalLedger + RuleVersionStore impls when from_env lands (AC-3/AC-2)
- Gate 1 not merged to main yet (main a89923e on 2026-10-21); Phase B blocked
- No recorded live gate 1 endpoint JSON exists in the gate 1 repo (only tests/fixtures/scoring CSV + contract.encode). AC-2 fakes replay mock fixture responses in the gate 1 served shape (nested and R7 JSON-string); Phase B should record one real response
- Rescored detail context: cardholder_name/merchant_* None and merchant_utc_offset_min 0 (not in v_authorization_enriched); response_code falls back to RESPONSE_CODE by auth_status when authorization_ext has none
- Commit hook flags `git commit -q -m "..."` as --no-verify bypass; use `git commit -F <msgfile>`
- A19 replay_ref on scoring requests (point-in-time replay table) not in the gate 1 Interface yet; app requests omit it
- HEAD _relentless_state.md was a stale gate 1 copy; app shell history lives in _relentless_state_app.md
- `uv run pytest app` from worktree root picks the wrong venv -> `uv run --project app pytest app` (from app-state discoveries)

- DECISION FOR PHASE B (Spencer): live inject-next reads ops.injector_pick and appends ops.feed_event AS THE APP SP (no user has MODIFY on feed_event; a one-shot job is too slow on cue). gate2_grants.sql must add app SP SELECT ops.injector_pick + MODIFY ops.feed_event, and FR-3's app-SP list gains the injector. Not in the PRD FR-12 list
- Feed rows keyed by authorization_id in index.tsx: the injector sends the same id twice (N and N+1) -> keys must disambiguate

- Phase B DDL: ops.t5_refusal needs `checksums_unchanged BOOLEAN` (app reads `unchanged` from it; app SP has no SELECT on ops.gate_run) and run_id = the Jobs run id; ops.routing_proposal.agent_run_id = Jobs run id as STRING
- Fakes must filter only as the SQL does (check `statement`), else SQL filters go untested (found on t5_refusal plant filter)
- If tsc says TS2307 coworker-ds: node_modules/coworker-ds has self-links; `rm -rf app/node_modules/coworker-ds && bun install`
- Never pipe `git commit` into head: closing the pipe kills git mid-hook and the commit silently does not land
- `apx dev check` can fail once with bun 'Failed to link semver: EEXIST' (transient); rerun
- Phase B grants: readers/approvers group needs SELECT on ops.t4_offline_result (live 'Cases like it' reads it as the user, OBO)
- Live env adds FRAUD_DEMO_AGENT_JOB_ID, FRAUD_DEMO_T5_JOB_ID (resources/app.yml must set them)

## Discoveries (S10)
- Gate 1 branch is complete with PR #1 open (gate-1 94d61b1, 2026-10-21); origin/main still a89923e
- Live feed summary reruns the feed OBO query: fetched only while ground truth is shown (polls 1s while streaming); count it in NFR-2 warehouse load

## Discoveries (S9)
- gate 1 ops.t4_source_matrix holds only segments with >= 30 test fraud (MATRIX_MIN_FRAUD): fewer than 72 segments (mock 68); is_lowest_fdr can tie; fdr/catch nullable (NaN to NULL)
- UI harness override keys drop a trailing numeric id: override `GET /api/auth`, not `GET /api/auth/<id>`
- NFR-7 gaps still open (browser-computed figures, app-shell code): comparison hero tiles pool FDR/catch with sum()/sum() over /api/comparison rows; feed summary sums interchange (amount * INTERCHANGE_RATE) in index.tsx. Fix needs additive server fields (ComparisonOut is frozen), e.g. hero rows from segment_metrics scope='hero' in Phase B
- Phase B grants: readers group also needs SELECT on ops.t4_source_matrix (live Beat 2 reads it OBO)

## Remaining
- Phase A: ALL DONE (10/21 UI fixes 1-7; source matrix a762538; feature_source reveal 0a669af; NFR-7 browser math S10)
- AC-21, AC-25: Phase A parts DONE (78c2076, 82471bf); gate halves Phase B
- AC-4: offline half DONE (tests/test_live_obo.py); gate half Phase B
- Phase B (after gate 1 merge): AC-1, AC-4 gate, AC-5..AC-13, AC-15..AC-24, AC-26, AC-27

## Blockers
- Phase B waits for gate 1 merge to main
