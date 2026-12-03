# PRD: lane copy+docs (g2-docs)

Owner: Spencer Cook. Plan: `~/.claude/plans/whats-the-next-step-mossy-graham.md` (approved 2026-10-22). You edit docs in this repo only. You never commit `~/pnl/plays/fraud-prevention/deck/*.pptx` or `demo-script-draft.md`, because fraud-strategy-dashboard owns them. For those files, write proposed changes to `COPY-REQUESTS.md` in this repo, each with the gate `run_id` behind every number.

## Acceptance criteria

- **W1 BUILD-SPEC amendments.**
  - D14: "one bundle target per workspace; disputes is the live target; demo retires at the old workspace's expiry".
  - The T4 bar (already present; check it).
  - `holdout_status`.
  - The fresh-seed regenerate decision.
  - The approver-OBO Lakebase writer.
- **W2 Governance sentence.** Put the verbatim three-layer sentence from the parent notes everywhere this repo describes governance: README, BUILD-SPEC, prd_gate2, docs/architecture. A unit or docs test greps for it.
- **W3 prd_gate2 alignment.**
  - Q3, FR-10/11/12 and AC-17 say no service principal is in fraud-demo-approvers.
  - The app SP has no write on `fraud.rule_version` or the Lakebase active row.
  - Re-scope the app SP's `ops.routing_change_audit` MODIFY and the attestor reads to match g2-gov's grants. Read `src/schema/grants/` and do not invent grants.
- **W4 Architecture diagrams.**
  - Update `docs/architecture/*.mmd` and README to the as-built state: live mode, agent live, Genie G1 to G3, live jobs, Lakebase OBO writer.
  - Render them with `./render.sh` and check each PNG by reading it.
- **W5 16:9 slide figure.**
  - Hand-build an SVG of the as-built architecture at a 1920x1080 viewBox in the style of `~/pnl/plays/fraud-prevention/assets/fraud-arch-v2.svg`: zones, numbered callouts for beats 1 to 4, live versus simulated marked.
  - Render it to PNG with headless Chrome and read it back.
  - Put it at `docs/architecture/as-built-16x9.svg` and `.png`. Spencer reviews it.
- **W6 COPY-REQUESTS.md.** Keep a running list of deck and script changes with sources. Numbers stay as `{field}` placeholders until the integrator posts the frozen gate rows (Sun 6pm); then fill them, each with its `run_id`.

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
