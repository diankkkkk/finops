# PRD: Genie and LLM surfaces in the fraud app (stream g2-genie)

Owner: Spencer Cook. Decided 2026-10-22: the app gets three AI surfaces, built in this order. The portfolio agent's proposal (beat 3) stays with stream g2-agent.

Context:
- App: `app/` (apx: FastAPI backend, React UI).
- Workspace: fevm-disputes-demo, profile `disputes-demo`.
- Genie space for the closing question: `01f1cda1d9b116bc9f483f7a48edf25b` ("Fraud Chargebacks and Score Source Analysis"), definition in `~/pnl/plays/fraud-prevention/assets/genie/fraud-chargebacks-genie-space.json`. Do not use or change space `01f1cd7c797b1834972dfc594a87a0c9`; another session owns it.
- Model: AI Gateway in disputes, `databricks-claude-sonnet-5-5`.
- The app already has OBO identity through the kit (`IdentityConfig`, `OBOIdentity`).

## Constraints

- Local only. No deploy, no `bundle run`, no workspace write API, no grant, no sharing of the Genie space. Read-only workspace calls are allowed for checking API shapes.
- Mock mode must keep working offline. Each surface gets a mock response from recorded fixtures, labeled mock exactly as the other mock tags are.
- Honesty rules for every AI surface:
  - Every number shown comes from a tool or query result and carries its source behind "Show data sources".
  - The model never generates numbers.
  - The model never writes anything and never changes routing.
  - It refuses questions its tools cannot answer.
  - The data is synthetic and the vendor scores are simulated; say so where an answer uses them.
- Writing: no em dashes, short sentences, the app's existing voice and desk words.
- Commit each AC as it passes. Plant a failure before calling an AC done.

## Acceptance criteria

- **G1 Genie Ask panel.**
  - An "Ask about this" panel on the comparison and transaction-detail screens.
  - It calls the Genie Conversation API for the space above, as the signed-in user (OBO, the request header token, never the body), through a backend route.
  - It shows Genie's answer text, the SQL Genie ran (behind "Show data sources"), and a link that opens the full space.
  - The closing question is a one-click suggestion: "Which approved transactions came back as fraud chargebacks, and which score source would have caught them?"
  - Tests:
    - The route forwards the user token and never the app SP's.
    - A Genie error shows a plain error state.
    - Planted: a route that uses the SP token fails the test.
- **G2 Explain this decline.**
  - On the detail screen, a short case note from AI Gateway that explains the four scores and the TreeSHAP reasons in plain language.
  - The prompt contains only the scored response for that authorization.
  - A post-check rejects the note if it contains any number not present in the response, and shows the response-only fallback text instead.
  - Tests:
    - The number check passes on a grounded note.
    - The check rejects a note with an invented number (planted).
    - Mock mode uses a recorded note.
- **G3 Analyst chat.**
  - A chat panel. Claude via AI Gateway with exactly three read tools:
    - the Genie space above, as the user (OBO);
    - the T4 and matrix gate rows from `ops.gate_run` and `ops.t4_source_matrix` (`plant = 'none'`);
    - one authorization's scored response.
  - No write tool exists.
  - Every number in an answer cites its tool result. It refuses what the tools cannot answer.
  - Calls are metered and logged through the gateway, using the kit's gateway mechanics (`fins_coworker.mechanics.gateway`) if they fit.
  - Tests:
    - The tool list is exactly three, all read-only.
    - A planted write tool fails the test.
    - A refusal case.
    - A citation check on a canned transcript.
- **G4 Integration note.** READY-FOR-INTEGRATION with what the parent must deploy, the app resources and scopes to add to `resources/app.yml` (Genie space access, serving endpoint for the model), and the grants it needs (Genie space CAN RUN for the readers and approvers groups is Spencer's call).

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
