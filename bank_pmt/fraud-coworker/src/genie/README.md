# Closing Genie space as code

`space.json` is the source of truth for the closing Genie space ("Fraud Chargebacks and Score Source Analysis"). The
app's "Ask about this" panel and the demo close use it. Trusted SQL is in `sql/`, with `${catalog}` substituted at
apply time.

On the governed branch the space id is the placeholder `pending-genie` (in `space.json`, `apply_space.py` and the app's
`DEFAULT_SPACE`), because the space does not exist on fins_governed_bank yet. Create it once with
`python src/genie/apply_space.py --profile fins-demo --catalog fins_governed_bank --catalog-guard fins_governed_bank --create WAREHOUSE_ID`,
then replace `pending-genie` in those three places and in the target's `genie_space_id` (the overrides file). The
update and check paths refuse to run while the placeholder is set.

```
python src/genie/apply_space.py --profile disputes-demo --catalog C --catalog-guard C --check   # GENIE_SPACE_OK or the difference
python src/genie/apply_space.py --profile disputes-demo --catalog C --catalog-guard C           # update when it differs
```

C is the bundle variable `catalog`. The caller needs CAN EDIT on the space. A second run changes nothing.

## The close questions

Each one is a sample question with trusted SQL. Questions 2, 3 and 5 answer for the latest approved change only (the
proposal with the latest `executed_at` in `fraud_ops.routing_change_audit`), never the earlier rehearsal approvals the
append-only tables keep (GAPS 2026-10-24 P1-8). Before the on-call approval, that latest change is the last rehearsal
approval, so ask the close after the approval. Answers name segments in plain words ("5+ year cardholders, in person,
cross-border travel"), never a raw code (P2-9); the trusted SQL returns those words as `segment_name`. The numbers below are UC truth on 2026-10-22, after Spencer approved `prop-20261022-1`.

| # | Question | Answer (truth) |
|---|---|---|
| 1 | Which score source over-declines which customers? | At 80% catch the Network score is above the best source in all 9 matrix segments. Worst: <1y online domestic general retail, 64.6% vs Bureau score 1.5%. Hero travel: 2.1% vs Issuer model 0.4% (T3OXTRV). |
| 2 | What changed in routing, and who approved it? | One change (`prop-20261022-1`, drafted by fraud-demo-agent-sp) routed T3OXTRV and T3PXTRV to the Issuer model at 432.78. Approved by spencer.cook@databricks.com at 2026-10-23 00:55Z. Routing version 2. |
| 3 | How many good customers did the approved change stop declining, and did we still catch the fraud? | Net 48 fewer good declines over 15 days. T3OXTRV: 695 fewer. T3PXTRV: 647 more. Fraud caught: 707 of 746, was 681. |
| 4 | Did fraud catch hold for the hero cohort when the issuer model decides? | Yes. T4 at 381a917 passed: catch 92.7% to 95.5%, false declines 18.4% to 10.3% (43.9% fewer, CI 40.0 to 47.3%). |
| 5 | How much interchange revenue does the approved change keep? | $571.66 over 15 days at the 2% assumption. T3OXTRV: +$8,136.37. T3PXTRV: -$7,776.42. |
| 6 | How has the false decline rate for the hero cohort trended week by week? | Flat at 17.4 to 19.1% a week over 14 weeks (routing version 1). |
| 7 | Which approved transactions came back as fraud chargebacks, and which score source would have caught them? | 18 segment and reason groups. The Issuer model catches the most in every group, and the Network score catches 0 in the hero segments. |

Questions 1 to 6 read only tables the readers group can SELECT (`tests/unit/test_genie_space.py`). Question 7 and
the other chargeback examples read `dispute.dispute_case`, `transaction.authorization`, `fraud.score_event`,
`fraud.fraud_rule` and `cardholder.segment`, and the readers group has no grants on those. Today only Spencer can
run them.

Question 4 uses the newest unplanted T4 row whose `n_good` equals the hero good count in the current test window
(the newest `fraud.segment_metrics` window). The newer T4 rows at a60e672 and 06da14f ran on a data state that is no
longer in the tables, so the query skips them.
