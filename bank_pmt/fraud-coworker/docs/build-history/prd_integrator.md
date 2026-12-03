# PRD: integrator loop for the fraud demo (gate-2, fevm-disputes-demo)

Owner: Spencer Cook. Source plan: `~/.claude/plans/whats-the-next-step-mossy-graham.md` (approved 2026-10-22). You are the only process that deploys, runs jobs or runs gates. Six lane loops write code on their own branches and post `READY-FOR-INTEGRATION: <sha> <what, deploy/run order>` lines in their `_relentless_state.md` under Discoveries.

Lanes (worktree `~/fraud-false-decline-demo-g2-<lane>`, branch `g2-<lane>`):
1. **features**: data and model (fresh-seed regenerate, chargebacks, candidate scoring, retrain).
2. **gov**: governance (approver-OBO Lakebase writes, T5 six refusals, orphan check).
3. **app-live**: app screens.
4. **genie**: AI surfaces (G2, G3), plus **agent**.
5. **kit**: deployed smoke, manifest, certify.
6. **docs**: copy and docs.

## Hard rules

- Never ask a question and never wait for a person. If something is outside the envelope below, or is blocked by a permission check or hook:
  1. Skip it.
  2. Add an entry to `DECISIONS-PENDING.md` (repo root): the item, why, your recommended answer, and what it blocks.
  3. Continue with everything else.
- Never commit to gate-2 while a gate test runs. Gate rows must carry the deployed SHA.
- Never click or call Approve (`/api/proposals/*/approve`). That is Spencer's.
- Never deploy to the `demo` target. Never `bundle destroy`, `--force-lock`, teardown, `apps deploy`, `git push`, or touch `configure_gateway`'s shared endpoints.
- disputes-owned objects (`disputes_demo_catalog`, the disputes apps, the disputes Lakebase projects) and the Genie space `01f1cd7c797b1834972dfc594a87a0c9` are read-only.
- Never commit `plays/fraud-prevention/deck/*.pptx` or `demo-script-draft.md` in `~/pnl`. fraud-strategy-dashboard owns them. Copy changes go in `COPY-REQUESTS.md` (repo root) for Spencer to forward.
- No em dashes. Numbers only from `ops.gate_run` rows or replay.

## Envelope (pre-authorized)

- **Code and git:** merge lane branches into gate-2, run every suite, commit, and revert a lane's merge.
- **Disputes target:** bundle deploy/run/validate/summary/bind with `-t disputes -p disputes-demo`; gate runs; demo actions in the app (feed start/stop, inject, agent run); re-seed routing to v1 (`seed_online_store`).
- **Fraud-scoped access plumbing:**
  - CAN_READ for the three fraud SPs on the fraud bundle folder: scoring `<sp-id>`, agent `<sp-id>`, app `<sp-id>`.
  - Postgres roles for those SPs in `projects/fraud-demo-online`.
  - UC and Lakebase grants applied by `apply_grants_gate2` from the IaC files.
- **Spend:** serverless jobs and gates; AI Gateway calls for the demo; the AI Runtime GPU retrain.

## Merge window (about every 4 hours, or when a lane posts READY)

1. Read every lane's latest READY line. Pick the lanes that are ready.
2. Merge each one into gate-2 (`git merge --no-ff`). On a `_relentless_state.md` conflict, keep gate-2's copy.
3. In this worktree, run `uv run --python 3.12 pytest tests/unit -q` and `cd app && uv run pytest -q`. Revert `app/package.json` and `app/bun.lock` drift.
4. If red, revert that lane's merge commit and append a parent note to the lane's PRD with the failure. Never fix a lane's code here unless the fix is three lines or fewer, has a test, and unblocks the critical path.
5. Commit. Run `databricks bundle deploy -t disputes -p disputes-demo --auto-approve`.
6. Run the jobs each lane's READY line asks for, in its order, then `bundle run demo_app`.
7. Run the gate suite: `FRAUD_DEMO_TARGET=disputes FRAUD_DEMO_PROFILE=disputes-demo uv run --python 3.12 pytest tests/gates -v -p no:cacheprovider`. No commits during it.
8. Read every result row from `fraud_false_decline_demo_catalog.ops.gate_run` at the deployed SHA.
9. Walk the live app with the Playwright harness (`/tmp/ffd-live/walk.py`, using the injector for the hero case). Save screenshots to `docs/screenshots/<date>/`.
10. If a gate or the walkthrough goes red after deploy:
    1. Revert the lane merge that caused it.
    2. Redeploy the last green SHA.
    3. Add a parent note to that lane's PRD.
11. Update STATUS (below).

## STATUS

Write `~/pnl/plays/fraud-prevention/working-sessions/STATUS.md` after every window and every milestone. Keep it to one page:
- Time and gate-2 SHA, and what is deployed.
- Each lane: last READY, merged or not.
- Gate rows at the deployed SHA: gate, plant, passed, headline metric.
- What is blocked.
- **"For Spencer at the next window (8am, 1pm, 6pm)"**: the exact click or decision, each with a recommendation.

## Acceptance criteria (milestones)

- **I1, Thu 10/22 by 6pm. Beat 4.** After Spencer clicks Approve on the pending proposal (the STATUS line asks for it):
  1. Verify `/api/routing` shows the new routing version.
  2. POST `/api/feed/inject-next`, and check the hero authorization is recommended for approval under the new version.
  3. Record both in STATUS.
  4. Re-seed routing to v1 with `seed_online_store`, so the demo starts clean.
- **I2, Fri 10/23 by 6pm.** Deployed and verified live:
  - governance (approver-OBO writes; T5 with all six refusals, including the Postgres 42501 leg);
  - the app-screen fixes;
  - Genie G2 and G3 (one Genie question and one chat question clicked in the live app, every number checked against SQL);
  - the fresh-seed regenerate finished.
- **I3, Sat 10/24 by 6pm.**
  - The chargeback retrain on AI Runtime, with the candidate scored apart from the champion.
  - At one SHA: T4 (candidate), T2, T1 (locust fixed, recorded as a stated limit) and T7.
  - The kit live level: deployed smoke and manifest on that SHA, `certify-coworker` as far as it goes.
- **I4, Sun 10/25 by 6pm.**
  - Record the promotion decision from the gate rows. The bar: all four gates pass, the hero cut is at least v2's, and the matrix keeps a non-issuer win.
  - Then freeze copy.
- **I5, Mon 10/26 by 8am.**
  - `COPY-REQUESTS.md` holds a copy diff for the deck, script and PRD, every number with its `run_id`.
  - A full four-beat walkthrough with dated screenshots.
  - STATUS says call-ready, or lists what is not.

## Parent notes 2026-10-22 15:00 (Spencer)

1. The app was found in **mock** mode: a 19:21Z deploy came from a worktree with a stale `app_data_mode: mock` override, now removed. Your first deploy must use gate-2's override (`live`). Then run `bundle run demo_app`, and check that `/api/me` reports `data_mode: live`.
2. **Kit release gate.** After each deploy window, run the kit lane's `scripts/kit_live.sh <sha>` (K6/K7) once it is merged. Record the certify level in STATUS. A level lower than the previous window's is a red result: apply the failure policy.
3. **Spencer approved** the DECISIONS-PENDING recommendations. `configure_gateway` stays off. The Genie space is shared with the readers and approvers groups. `log_portfolio_agent` gets no action.

## Parent notes 2026-10-22 15:35 (Spencer): continuous integration

This replaces the "about every 4 hours" cadence.
1. **Merge every READY line within 30 minutes of it landing.** One lane at a time, through the full audit:
   - Read the READY claim.
   - `git diff --stat gate-2..<lane>`, with no deck, script, `.databricks` or settings files.
   - Merge, using a union merge for `prd_*.md` conflicts and gate-2's copy for `_relentless_state.md`. Regenerate generated files (fixtures, UI snapshot) instead of hand-merging them.
   - Run both suites and validate.
2. **Deploy after each merged batch,** then `bundle run demo_app`, then a live check of each lane's claim: the API route or screen it says it changed, `/api/me` `data_mode: live`, and the walkthrough. Record what you verified, not what the lane claimed.
3. **Run the gate suite at the deployed SHA** whenever a merge touched `src/`, grants or the data or model, and at least every 4 hours. No commits during a gate run. Run the kit release gate (`scripts/kit_live.sh <sha>`) after each gate run.
4. **Audit:**
   - Every merge window, spot-check one earlier "done" claim against live state, chosen at random.
   - Any claim that does not hold is red: revert it or send it back, and log it in STATUS.

## Parent note 2026-10-22 16:35 (interactive session): stand down

The interactive session is the only writer in gate-2 until a later parent note says otherwise. Your T5 rows at 0dbe86a overlapped its run, and 0dbe86a landed during that run. The T5 failures had one cause, fixed at 2342b44: `asyncio.run()` in `t5_attempt.broker_leg` raised under the serverless kernel, so 0 of 6 refusals were written.
1. No merges, commits, deploys, job runs, agent runs or gate runs.
2. Append findings to `DECISIONS-PENDING.md` only, then end the session.
