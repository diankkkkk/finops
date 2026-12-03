# PRD Brief: Gate 2, fraud false-decline demo (live app, agent, approval)

## Discovery Summary
Gate 2 of `docs/DEMO-PRD.md` takes the four hero beats from mock to live, on F6 to F9:
- **F6:** the app on live data.
- **F7:** the MLflow comparison job.
- **F8:** the portfolio agent.
- **F9:** human approval with two write-protection layers.

Tests: T4 (live) and T5. The app shell already exists and passes on mock data (branch `gate-2-app`, `prd_app_shell.md`, AC-1/2/3/5/6). Gate 1 (data, model, scoring endpoint) is finishing on branch `gate-1` in `~/fraud-false-decline-demo`. All design decisions are settled in `docs/BUILD-SPEC.md` §4 (D1-D16); do not re-decide them.

## Scope
- In:
  1. **LiveDataSource** in the app (`app/src/fraud_false_decline_demo/backend/datasource.py`):
     - Scoring through `fraud-demo-scoring`.
     - Feed and history reads from UC (`fraud_false_decline_demo_catalog`), with OBO user reads per the fins-coworker-kit contract (D3).
     - The routing active row from Lakebase.
     - Same Interface as mock; `FRAUD_DEMO_DATA=live`.
  2. **F7:** a scheduled MLflow evaluation job writing `fraud.segment_metrics` (FDR, catch and approval rate by source by segment, on labeled outcomes). The comparison screen reads it.
  3. **F8 portfolio agent:**
     - LangGraph with a Lakebase checkpointer, logged as an MLflow ResponsesAgent (D4).
     - Model calls through AI Gateway, two tiers (D6): `databricks-claude-sonnet-5-5` heavy, `databricks-claude-haiku-5-5` fast.
     - Tools are UC functions: read segment metrics, run the routing replay over the last 30 days, draft the proposal.
     - No write tool.
     - Runs as a 15-minute scheduled job plus the app's Run now (D5).
     - The proposal copy follows `plays/fraud-prevention/demo-script-draft.md` (pnl repo) and the coworker voice standard.
  4. **F9 approval:**
     - The fins-coworker-kit approval broker (vendored wheel, exact-proposal digest, approver identity recorded; D3/D13).
     - Approval writes a new UC `fraud.rule_version` row and upserts the Lakebase active row; the endpoint picks it up through its 2s cache (D12).
     - The UC grant limiting MODIFY on `fraud.rule_version` to an approvers group (D13).
  5. **T5:** a planted direct write from the agent path is refused by BOTH the broker and the UC grant, visibly in the app (HaltBanner-style refusal, the "Try the write without an approval" path).
  6. **T4 live:** the comparison and proposal screens show figures computed from F7 and the replay, matching `ops.t4_offline_result` within rounding.
  7. **Deploy the app** as a Databricks App from the bundle (D14 single `demo` target), with app SP grants in versioned IaC (memory rule: grants in IaC).
- Out:
  - F4/T6 (RTM; separate PRD).
  - F10 rules replay UI beyond what the agent needs; F11 explain-on-demand; F12 fresh-workspace deploy (all gate 3).
  - The AC-4 browser walkthrough: done by the parent session in a tight chrome-devtools loop, not by relentless.

## Users & Workflow
The fraud strategy lead drives beats 1-4 (DEMO-PRD §4): decline, compare, agent, approval. Spencer presents solo on 10/30. Marc Leprince runs it on 10/29 as the test witness.

## Success Criteria
- The app on `FRAUD_DEMO_DATA=live` serves all four screens from live sources. The response contract is unchanged from mock.
- The agent drafts a proposal from real F7 metrics and the replay. Its card states the change and evidence with no first person, and its trail shows its own identity.
- Approval writes routing version N+1 (UC row with the approver identity, plus the Lakebase active row). The next scored authorization in the cohort uses it within 2s.
- T5: a planted agent-path write fails at the broker AND at the UC grant, plant-first, visible in the app.
- T4 live numbers trace to `ops.t4_offline_result` and F7.
- Every gate test plant-first, recorded in `ops.gate_run`.

## Constraints
- **Infrastructure:** workspace profile `fraud-demo`; catalog `fraud_false_decline_demo_catalog` only; DBR 19.9; the R3 scoring principal exists (see `prd_gate1.md` parent notes).
- **Escalate before:** creating the app's own service principal grants beyond IaC-declared ones, creating account or workspace groups (the D13 approvers group), any new secret, any FEVM action.
- **Design system:** coworker-ds. Design and voice rules from `agentic-disputes/design-system/DESIGN-LANGUAGE.md` and `docs/voice-handoff/01-VOICE-STANDARD.md`.
- **Copy and test rules:**
  - Copy follows the record.
  - Planted failures before passes.
  - No em dashes.
- **Skills:** databricks-apps, apx, databricks-agent-bricks (for agent patterns only), databricks-mlflow-evaluation, databricks-unity-catalog, databricks-lakebase, databricks-dabs, fins-coworker-kit (assess-coworker-conformance at the end).

## Dependencies
- Gate 1 merged to main first. Gate 2 branches from main after gate 1 merges; until then, write code against the gate 1 Interface.
- fins-coworker-kit wheel: `agentic-disputes` vendored wheel pattern.
- AI Gateway routes on the workspace.

## Slug
gate2
