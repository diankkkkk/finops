# Chargeback-label retrain on fevm-disputes-demo (cutoff Sun 2026-10-25)

Spencer's decisions on 2026-10-21:
- Chargebacks are the training label.
- Two clocks, no regenerate.
- Retrain on AI Runtime.
- Promote only if T4, T2, T1 and T7 pass.
- Otherwise v2 stays champion.

## Rule: a candidate never touches what the demo shows

`batch_score` today scores `@champion` and replaces the issuer rows in `fraud.score_event`. The app, the matrix and T4 all read those rows. A candidate written there before it passes would put an unpromoted model's numbers on screen. So:

1. The candidate is scored into `fraud_ml.candidate_score_event`, which has the same columns plus `model_version`. `fraud.score_event` is not touched.
2. T4 takes `--candidate-version`. With it, T4 reads the issuer scores from the candidate table. Without it, T4 reads `fraud.score_event` as today. The gate row records which one it read.
3. Promotion is one job, run only after the gates pass:
   - Set `@champion` on the candidate.
   - Rescore `fraud.score_event`.
   - Re-log `fraud_scoring_service` as a new version.
   - Point `fraud-demo-scoring` at it.
   - Re-run T2 and T1 on the endpoint.

## Sequence

| Step | Job (serverless unless noted) | Writes | Status |
|---|---|---|---|
| 0 | `build_training_features` with `label_mode: chargeback` | `fraud_ml.auth_features` (train/validation labels from chargebacks by day 75) | job on branch `g2-features` |
| 0b | gate_t4 on champion v2 against the new labels | fraud_ops.gate_run | T4 thresholds are chosen on validation, so the chargeback labels alone move v2's numbers. Record this run separately. |
| 1 | `train_xgb_airuntime` (AI Runtime, GPU) | new version of `fraud_ml.issuer_inhouse_xgb`, no alias | live |
| 2 | `batch_score_candidate`: `batch_score.py --model-version N --target candidate` | `fraud_ml.candidate_score_event` | job on branch `g2-features` (D2). No `sparkContext.broadcast`: the booster goes in the UDF closure. |
| 3 | gate_t4 `--candidate-version N`, planted first (swap_scores, inhouse_shuffled) | fraud_ops.gate_run | job param `candidate_version` on branch `g2-features` (D3) |
| 4 | `promote_candidate` (only if 3 passes) | champion alias, `fraud.score_event`, new serving version | job on branch `g2-features` (D4). Refuses unless T4 (candidate), T2, T1 and T7 passed at the deployed SHA, the hero cut is at least the champion's on the same labels, and the matrix has a non-issuer winner. Prints `scoring_service_version`. |
| 5 | gate_t2, gate_t1 on the updated endpoint, then T7 | fraud_ops.gate_run | jobs live |

## Open checks before Sunday

- AI Runtime run 525790543902066 stopped at 399 of 400 rounds. Compare with v2's best iteration before trusting a candidate. If v2 stopped early on the same data, check whether early stopping fires on AI Runtime.
- Promotion changes every number on screen and in the deck. Copy follows the gate rows from step 3 and 5.
