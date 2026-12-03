# Decisions pending (integrator, gate-2)

The integrator appends here and never waits. Each item: what, why, recommendation, what it blocks.

1. **A second actor works in the gate-2 worktree.**
   - What: between 15:08 and 15:16 on 10/22, commits by spencer.cook+data merged g2-gov, g2-app-live, g2-kit and g2-agent branch tips into gate-2 and committed G9 260b712 and c5043ea directly. gate_t5 also ran at c5043ea (20:36Z) and extra gate_t5 runs at 0dbe86a (20:46Z, 20:52Z, 20:56Z, 21:01Z) overlapped the integrator's T5 run.
   - Why: the PRD makes the integrator the only process that merges, deploys and runs gates. Two writers on one worktree lose state edits, and overlapping gate runs make "latest row per plant" unreliable.
   - Recommendation: one writer. If the interactive session is the parent, have it post parent notes only and leave merges, deploys and gate jobs to the integrator.
   - Blocks: trustworthy T5 rows (the T5 assertions read the latest row per plant).
2. **Consent to the new postgres app scope (gov V1).**
   - What: approver-OBO Lakebase writes need Spencer to open the app once and accept the new `postgres` scope.
   - Recommendation: open <workspace-url> once before clicking Approve.
   - Blocks: I1 Approve writing routing under the approver's own Postgres identity.
