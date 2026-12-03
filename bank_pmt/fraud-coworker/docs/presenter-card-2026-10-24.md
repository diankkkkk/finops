# Presenter card, 2026-10-24 00:20Z

> **PREFLIGHT FAIL (6)**: do not present until scripts/preflight.sh passes.
> - app running at the expected SHA: app deployment 2026-10-23T21:19:46Z is older than the last bundle deploy; run `databricks bundle run demo_app`
> - routing version 1: app routing version 2, UC active versions {'2': 3, '1': 70}
> - exactly one pending proposal, current: app lists [] pending; current []; superseded [{'proposal_id': 'prop-20261023-1', 'reasons': ['T3OXTRV: routing changed since the draft (version 1 drafted, 2 active)', 'T3PXTRV: routing changed since the draft (version 1 drafted, 2 active)']}, {'proposal_id': 'prop-20261023-2', 'reasons': ['ALL.fraud_caught_proposed: drafted 2.0, replay now 1.0', 'ALL.fraud_loss_proposed: drafted 0.0, replay now 1129.94', 'ALL.fraud_loss_delta: drafted 0.0, replay now 1129.94', 'ALL.revenue_kept: drafted 920.45, replay now -209.49', 'T1MXTRV.fraud_caught_proposed: drafted 2.0, replay now 1.0', 'T1MXTRV.fraud_loss_proposed: drafted 0.0, replay now 1129.94', 'T1MXTRV.fraud_loss_delta: drafted 0.0, replay now 1129.94', 'T1MXTRV.revenue_kept: drafted 920.45, replay now -209.49']}]
> - proposal numbers trace to fraud_ops.gate_run: no single current pending proposal
> - injector pick in a routed segment: no single current pending proposal
> - feed streaming, declines 15 to 30%: feed is not streaming

## Beat 1: a good customer just got declined
- Authorization: 172800010706
- Cardholder: Dana G.
- Tier: platinum
- Tenure (days): 1978
- Merchant: Copperleaf Grand Hotel
- City: Calgary
- Amount: CAD 437.65
- Network score: 776
- Decline threshold: 700
- Segment: T3PXTRV
- Received: 2026-10-23T19:25:49Z
- Source: GET /api/auth/172800010706 (newest hero false decline of GET /api/feed)

## Beat 2: no single source wins everywhere
- Basis (on screen): Each source at 80% fraud catch on validation, segment by segment, then measured on the last 15 days.
- T4 run: fraud_ops.gate_run T4 job-1_117_044_624_146_101 at af1c755, plant none, passed true

| Hero segment | Network score FDR | Issuer model FDR | Fewest false declines |
|---|---|---|---|
| T3MXTRV | 9.7% | 1.2% | Issuer model |
| T3OXTRV | 11.6% | 2.4% | Issuer model |
| T3PXTRV | 9.9% | 5.6% | Issuer model |

- Hero tiles: network score 10.4%, issuer model 4.0%. Source: GET /api/comparison/cohort (run job-1_117_044_624_146_101)
- Source: GET /api/source-matrix (fraud_ops.t4_source_matrix run job-1_117_044_624_146_101)

## Beat 3: the agent found the pattern
- NOT AVAILABLE: 0 pending proposals in the app, need exactly 1 (run scripts/demo_reset.sh)

## Beat 4: a person approves
- Next authorization (injector pick): 174200072492
- Segment: T3PXTRV
- In a routed segment: NO: proposal routes []
- Source: fraud_ops.injector_pick pick-616003126267 at 2026-10-23T18:55:17.070Z

## Close: Genie (about 20 s per answer; ask one while talking)
1. Which score source over-declines which customers?
2. What changed in routing, and who approved it?
3. How many good customers did the approved change stop declining, and did we still catch the fraud?
4. Did fraud catch hold for the hero cohort when the issuer model decides?
5. How much interchange revenue does the approved change keep?
6. How has the false decline rate for the hero cohort trended week by week?

Source: src/genie/space.json sample_questions 1 to 6
