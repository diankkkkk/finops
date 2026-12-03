# PRD: fins-coworker-kit adoption for the fraud tile (stream g2-kit)

Owner: Spencer Cook. Decided 2026-10-21: adopt four kit capabilities before the Fri 10/30 B&P community call. Kit: `~/pnl/fins-coworker-kit` (vendored wheel 1.1.0 in `app/`). Kit skills: `~/pnl/fins-coworker-kit/.assistant/skills/` (read `certify-coworker/SKILL.md` and `publish-coworker-docs/SKILL.md` first). Reference consumer: `~/pnl/plays/disputes-demo/build` (see `certification/generate_source_manifests.py`).

## Constraints

- Local only. No deploy, no `bundle run`, no workspace write API, no grant. Read-only workspace calls (profile `disputes-demo`) are allowed. The parent deploys and runs anything live.
- Do not change the app's approval path or identity code in this stream (that is the Fri-Sat refactor, behind certify-coworker).
- No customer names. All data is synthetic and must be labeled so.
- No em dashes. Commit each AC as it passes. Plant a failure before calling an AC done.

## Acceptance criteria

- **K1 Certification manifest.** A script (`app/certification/generate_manifests.py` or the kit CLI) writes a release evidence manifest with `fins_coworker.certification`: source revision, app wheel and kit wheel SHA-256, and the gate evidence (gate id, plant, passed, run id, git sha) read from `ops.gate_run` for a given git sha. `validate_evidence_manifest` passes on it. Test: a planted digest mismatch fails validation.
- **K2 Deployed smoke.** A `fins_coworker.deployed_smoke` adapter for the fraud app: read-only checks against the deployed app (`/api/me`, comparison, proposals, source matrix) and the scoring endpoint, producing the kit's smoke observation. Offline tests with fakes pass; a planted failing observation fails. The parent runs it live after each deploy.
- **K3 Conformance.** A local conformance profile run through `fins_coworker.conformance` (`conformance_cli`) that wraps the existing app and unit tests in the kit's format. The CLI passes locally; a planted contract break fails it.
- **K4 Docs.** Run `publish-coworker-docs` from K1 evidence: an internal field-enablement brief and a maintainer dossier in `docs/coworker/`, labeled synthetic, numbers only from the manifest's gate evidence.
- **K5 Done gate.** `certify-coworker` passes at its static and local levels for the fraud tile. Record the level reached and anything the live level needs from the parent as a READY-FOR-INTEGRATION line.

## Parent notes 2026-10-21 night: the move to fevm-disputes-demo (Spencer decisions)

Applies to every stream. These notes override earlier notes where they differ.

1. Home is fevm-disputes-demo. Bundle target `disputes`, CLI profile `disputes-demo`. The old workspace (`demo`, `fraud-demo`) is a frozen fallback until 10/30. Do not deploy to it.
2. Streams do not deploy. No `bundle deploy`, no `bundle run`, no workspace write API, no grant, no new principal. Read-only workspace calls are allowed. The parent merges your branch into gate-2, deploys, and runs the gates.
3. First task in every session: merge state is gate-2 381a917. Make `uv run --python 3.12 pytest tests/unit -q` and (if you touch the app) `cd app && uv run pytest -q` pass before anything else. Revert `app/package.json` and `app/bun.lock` drift from `apx build`; never commit it.
4. Serverless only in disputes. No classic job clusters. Jobs use `environments` (version 4). Lakebase jobs pin `psycopg==3.3.6` (never `psycopg[binary]`: its OpenSSL fails the FIPS self-test) and `databricks-sdk==0.154.0`. Gate tasks set `max_retries: 0`. Add new jobs in the same style as `resources/jobs_setup.yml`.
5. The disputes target owns every UC schema and the scratch volume. Never declare a schema or volume under `targets.demo`.
6. Hero cohort is three segments: T3PXTRV, T3OXTRV, T3MXTRV (8e5bc23). Chargebacks are the training label (`src/features/labels.py`, `dispute.dispute_case`). Copy follows the record in `ops.gate_run`.
7. Account groups (account-level, assigned to disputes): `fraud-demo-approvers` (81400724168651), `fraud-demo-readers` (82945280613718). The app SP (<sp-id>) gets NO MODIFY on `fraud.rule_version` and is NOT a member of fraud-demo-approvers. The approver writes the routing version under their own OBO identity. T5 must prove a direct write by the app SP or the agent SP is refused. If the app needs to know whether the signed-in user is an approver, read it from the user's own OBO identity, not from an SP group membership.
8. Agent lane: build beat 3 (the portfolio agent's proposal) on fins-coworker-kit's graph (`fins_coworker.graph`, LangGraph case lifecycle). Spencer's cutoff: live in disputes by Thu 10/22 end of day. Model via AI Gateway in disputes (`databricks-claude-sonnet-5-5`).
9. Delivery: commit on your branch. When a unit of work is ready, add a line under Discoveries: `READY-FOR-INTEGRATION: <sha> <one line what, and what the parent must deploy or run>`. Do not mark Blockers for things the parent does (deploys, grants, gate runs); write them as READY-FOR-INTEGRATION requests.
10. Writing: no em dashes. Short sentences. Numbers only from gate rows or replay.

## Lane kit ACs (2026-10-22, live level)

- **K6** One command the integrator runs after each deploy: `scripts/kit_live.sh <deployed sha>`.
  - It runs the deployed smoke runner against fraud-ffd-ui and the evidence manifest from that SHA's `ops.gate_run` rows.
  - It runs `certify-coworker` at the highest level the evidence supports.
  - It writes results to `docs/coworker/`.
  - Read-only toward the workspace except reading gate rows.
  - Test it offline with fakes.

## Parent notes 2026-10-22: unattended plan (Spencer approved). These override earlier notes where they differ.

1. **Never ask, never wait.** If something is outside these rules, or a permission check or hook blocks it:
   1. Skip it.
   2. Write it under Discoveries as `PENDING-DECISION: <item>, <why>, <recommended answer>`.
   3. Continue with the rest of your lane.
   Do not file it as a Blocker unless your whole lane is stuck.
2. **You never deploy, run a workspace job, run a gate, or write to the workspace.** The integrator (gate-2) does all of that. Read-only workspace calls are fine.
3. **Deliver with** `READY-FOR-INTEGRATION: <sha> <what>; parent: <exact deploy and job-run order>`. Keep your branch mergeable onto gate-2: start each session with `git merge gate-2`, and keep gate-2's `_relentless_state.md` out of conflicts by keeping your own.
4. **Tests green before every READY line:** `uv run --python 3.12 pytest tests/unit -q` and, if you touched the app, `cd app && uv run pytest -q`. Plant a failure before calling an AC done. Revert `app/package.json` and `app/bun.lock` drift.
5. **Decisions of 2026-10-22 that bind every lane:**
   - **Fresh-seed regenerate by 10/25:** chargeback labels; AC-7 floor of at least 20,000 hero goods and 300 hero fraud; `holdout_status` on every T4 row.
   - **The active routing row is upserted only under the approver's OBO Lakebase role** (fraud-demo-approvers). The app SP has no write on either path (UC or Lakebase).
   - **T5 passes only with all six refusals:** agent SP and app SP, against all three layers.
   - **The governance sentence, verbatim wherever governance is described:** "Three layers: the approval broker (exact digest, approver distinct from proposer), the UC grant (MODIFY on fraud.rule_version to fraud-demo-approvers, which has no service principals), and the Lakebase role (only the approver's OBO role may upsert the active row). T5 tries the agent SP and the app SP against all three."
   - **One injector mechanism:** save the pre-approval (version N) response in `ops.injector_pick`, and show it next to the post-approval (N+1) response. No version override in the request.
   - **On-screen labels:** the matrix says "each source at 80% fraud catch on validation"; the replay and T4 say "against today's routing".
   - **An orphan check:** a `fraud.rule_version` row with no matching `ops.routing_change_audit` digest fails T5 or hygiene.
   - **Hero cohort:** three segments; T4 bar 20% (`MAX_RATIO` 0.80).
6. **Never commit** `~/pnl/plays/fraud-prevention/deck/*.pptx` or `demo-script-draft.md`; another session owns them.
7. **Writing:** no em dashes; short sentences; numbers only from gate rows or replay.

## Lane kit: kit adoption (Spencer 2026-10-22, "exploit the coworker kit")

- **K7** `scripts/kit_live.sh` is the release gate. It exits non-zero unless `certify-coworker` reaches at least the level the previous deployed SHA reached. Give the integrator one command and its exact exit codes in the READY line.
- **K8** After the first live certification passes, run `publish-coworker-docs` from that evidence: an internal field brief plus a maintainer dossier in `docs/coworker/`, labeled synthetic, with no customer names. The docs lane links them in COPY-REQUESTS.md.
