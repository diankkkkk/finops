# Integration note: stream g2-genie (Genie and LLM surfaces)

For the parent session that merges g2-genie into gate-2 and deploys to fevm-disputes-demo.
Stream g2-genie deployed nothing, granted nothing and wrote nothing to the workspace.
Everything below was checked with read-only calls on 2026-10-22.

## What lands

| AC | Commit | Surface | Route | Calls run as |
|----|--------|---------|-------|--------------|
| G1 | 20fa612 | Ask about this panel on /comparison and /auth/$id | `GET /api/genie/space`, `POST /api/genie/ask` | the signed-in user (OBO header token) |
| G2 | b095407 | Explain this decline on /auth/$id | `GET /api/auth/{id}/note` | the app SP, prompt is the scored response only |
| G3 | c22ca5b | Analyst chat on /comparison | `GET /api/chat/suggestions`, `POST /api/chat` | model as the app SP; the Genie tool and the gate rows tool as the user |
| G4 | this commit | app resources, scope and env in `resources/app.yml` | | |

Mock mode (`FRAUD_DEMO_DATA=mock`) serves all three from recorded fixtures, tagged mock. No network.

## Already in the branch: `resources/app.yml` and `databricks.yml`

You do not need to hand-edit these. `tests/unit/test_bundle_gate2.py` pins them and runs `bundle validate` on both targets.

- User scope `dashboards.genie`. The Ask panel and the chat's Genie tool call the space with the user's token.
- App resource `llm-endpoint`: serving endpoint `${var.llm_heavy_endpoint}` (`databricks-claude-sonnet-5-5`), `CAN_QUERY`.
- Env `FRAUD_DEMO_NOTE_ENDPOINT` and `FRAUD_DEMO_CHAT_ENDPOINT`, both `value_from: llm-endpoint`.
- Env `FRAUD_DEMO_GENIE_SPACE: ${var.genie_space_id}`. New variable, default `01f1cda1d9b116bc9f483f7a48edf25b`.
- No `genie_space` app resource, on purpose. The app SP never calls Genie (`allow_service_principal=False` in `ai/genie.py`). A resource would give the SP CAN_RUN on the space for no reason. This replaces the G1 line that asked for one.

## What the parent must deploy or run

1. Merge g2-genie into gate-2. Expect a small conflict in `resources/app.yml` if g2-agent also touched the resources or env lists. Keep both.
2. `databricks bundle deploy -t disputes -p disputes-demo`. This adds the scope, the endpoint resource and the env.
3. Apply `src/schema/grants/gate2_grants.sql` (from c22ca5b). It adds SELECT on `fraud_ops.gate_run` for readers and approvers. The chat's gate rows tool reads it as the user.
4. Restart the app so the new env takes effect. Each user consents once to the new `dashboards.genie` scope on next sign-in.

## Grants that are Spencer's call

Without these, the Genie surfaces show the plain error state for everyone but Spencer. The note and the chat's other two tools still work.

**A. CAN RUN on the Genie space** for `fraud-demo-readers` and `fraud-demo-approvers`. Space owner is Spencer. Do not touch space `01f1cd7c797b1834972dfc594a87a0c9`.

**B. SELECT on the tables the space reads.** Genie runs its SQL as the user. The space reads 7 tables. Readers and approvers hold SELECT on only one of them today (`fraud_ops.t4_source_matrix`):

```sql
-- For each of ${readers_group} and ${approvers_group}:
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`cardholder` TO `<group>`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`dispute` TO `<group>`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`transaction` TO `<group>`;
GRANT SELECT ON TABLE `${catalog}`.`cardholder`.`segment` TO `<group>`;
GRANT SELECT ON TABLE `${catalog}`.`dispute`.`dispute_case` TO `<group>`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`fraud_rule` TO `<group>`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`score_event` TO `<group>`;
GRANT SELECT ON TABLE `${catalog}`.`idm_ext`.`auth_ground_truth` TO `<group>`;
GRANT SELECT ON TABLE `${catalog}`.`transaction`.`authorization` TO `<group>`;
```

`idm_ext.auth_ground_truth` holds the fraud label. The data is synthetic. Showing readers the label is still a choice. These lines are not in `gate2_grants.sql`. Add them there if Spencer says yes, so the drift check covers them.

The space's warehouse is `839a5a79bfc0fe93`, the same one the app uses. The `users` group already has CAN_USE on it. Nothing to add.

## Checked, nothing to do

- `databricks-claude-sonnet-5-5` has AI Gateway usage tracking on. Every note and chat call sends the kit's `Databricks-Ai-Gateway-Request-Tags` header (`fins_coworker.mechanics.gateway.request_tags`). Token spend goes to the kit's `SpendLedger`.
- No write tool exists. The chat has exactly three read tools. Tests fail if a fourth or a write tool appears.

## Smoke after deploy (as a reader, after grants A and B)

1. /comparison, Ask about this: click the closing question. Expect answer text, the SQL behind Show data sources, and an Open the full space link.
2. /auth/$id on a hero decline: Explain this decline. Expect a note with every number under Show data sources. If the model writes a number that is not in the response, the response-only fallback text shows instead.
3. /comparison, chat: ask a T4 question. Expect cited gate rows. Ask something the tools cannot answer. Expect the fixed refusal.

Expect the chat to say that the latest two unplanted T4 runs (2026-10-22) failed the FDR clause. The tool returns the latest passing run too. That is the record in `fraud_ops.gate_run`, not a bug.
