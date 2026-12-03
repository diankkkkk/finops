# PRD: lane data+model (g2-features)

Owner: Spencer Cook. Plan: `~/.claude/plans/whats-the-next-step-mossy-graham.md` (approved 2026-10-22). Retrain design: `docs/RETRAIN-PLAN.md`. You write and test code only. The integrator (gate-2) deploys and runs every job.

## Acceptance criteria

- **D1 Fresh-seed regenerate.**
  - A config and job path regenerates history on a new seed. Record the seed in `src/data/config/generator.yml` with the date.
  - `generate_history` must run on serverless:
    - Its executors import `src` from `/Workspace` files (probe run 995911975225259 showed that works).
    - Check every other classic-only API it uses: broadcast, cache and `sparkContext` are not available on serverless.
  - AC-7 floor: at least 20,000 hero goods and at least 300 hero fraud in the test window for the three-segment cohort. Scale cardholders if needed; a unit test computes the expected counts from config.
  - READY line gives the order: `create_tables` (IF NOT EXISTS), `generate_history`, `derive_chargebacks`, `seed_online_store`, `build_training_features`.
- **D2 Candidate scoring apart from the champion** (RETRAIN-PLAN):
  - `batch_score.py --model-version N --target candidate` writes `ml.candidate_score_event` and never touches `fraud.score_event`.
  - No `sparkContext.broadcast`: the booster goes in the UDF closure.
  - A serverless job `batch_score_candidate`.
  - Unit tests with a planted write to `fraud.score_event` that fails.
- **D3 T4 on a candidate.**
  - `t4_offline_eval.py --candidate-version N` reads issuer scores from `ml.candidate_score_event`.
  - Without the flag, behavior is unchanged.
  - The `ops.gate_run` config records the source table, the version and `holdout_status`: `fresh` after D1, `reused_after_tuning` before.
- **D4 Promotion job** (`promote_candidate`, serverless). It refuses unless gate rows at the deployed SHA show all of these:
  - T4 (candidate), T2, T1 and T7 passed;
  - the candidate's hero cut is at least v2's on the same labels;
  - the matrix has at least one non-issuer winner.

  Then it:
  1. sets `@champion` on the candidate;
  2. rescores `fraud.score_event`;
  3. runs `log_scoring_model` (which writes a new serving version);
  4. prints the serving version for the integrator to set in `scoring_service_version`.

  Unit tests cover each refusal.
- **D5 AI Runtime trainer.**
  - `src/model/train_xgb_air.py` reads `is_fraud` (already done).
  - A unit test checks the trainer and the feature build agree on label_mode.
  - The `train_xgb_airuntime` job registers a non-champion version only.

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
