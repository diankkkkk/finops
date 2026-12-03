# PRD Brief: Gate 1, fraud false-decline demo (data, model, scoring)

## Discovery Summary
Build gate 1 of the demo in `docs/DEMO-PRD.md`: synthetic card authorizations in the Databricks Payments & Fintech industry data model shape with four score sources (F1, F2), the in-house XGBoost model on Ray with TreeSHAP (F3), and the single synchronous scoring endpoint (F5). F4 (RTM features) follows when Confluent keys arrive. All design decisions are settled in `docs/BUILD-SPEC.md` §4 (D1-D16); do not re-decide them.

## Scope
- In, in this order:
  1. UC schemas in catalog `fraud_false_decline_demo_catalog`. The tables are the subset of the industry data model in BUILD-SPEC §1, plus extensions E1-E3 in schema `idm_ext`. Source DDL: `databricks-industry-solutions/databricks-industry-data-models`, `data-models/payments_fintech/v1/mvm/schemas/` (transaction, fraud, cardholder).
  2. The F1/F2 generator per BUILD-SPEC §2: ~50K cardholders, ~5M auths over 90 days, ~0.15% fraud, segments, the planted network-score bias, and Plaid/EWS biases. Spark generation (D15). Ground truth in `idm_ext.auth_ground_truth`.
  3. F3: XGBoost on Ray on DBR 19 ML classic. Registered in UC with a `champion` alias. TreeSHAP reasons.
  4. **T4 offline**: the hero-segment false-decline rate of the in-house model is at least 30% lower than network score + rules, at equal or better fraud catch, on held-out labeled history.
  5. F5: the serverless pyfunc endpoint per D11. The network DI score comes in the request. Features and Plaid/EWS signals come from Lakebase, which until F4 lands is seeded by a batch load of the same features. Routing per segment is read from Lakebase with a 2s cache (D12).
  6. T1 (Locust burst), T2, T7.
- Out: F4/T6 until Confluent keys exist (stub the feature write path; don't fake RTM). Also out: the app (F6+), agent, approval, rules replay, real vendor data, PAN.

## Users & Workflow
Spencer reviews gate 1 async. The SAs drive it later. The scoring endpoint is called by the simulator, which plays the issuer auth host.

## Success Criteria (from DEMO-PRD §6)
- T1: p99 < 50ms including feature lookup, 60s burst from 50 concurrent clients. Serving overhead and end-to-end reported separately; QPS next to the 5,000 TPS design target.
- T2: TreeSHAP reasons inline on every in-house score.
- T4 (offline, pulled forward): as above.
- T7: no PAN-shaped (13-19 digit) values anywhere in the catalog.
- Each test is shown to fail on a planted failure before it counts (verify-agent-output).

## Constraints
- Workspace profile `fraud-demo` (<workspace-url>), catalog `fraud_false_decline_demo_catalog`. The metastore is shared, so touch only this catalog.
- Runtime: DBR 19 classic for Spark/Ray jobs. Final answer depends on the preflight results in `preflight/results-*.json`.
- Packaging: DAB, one `demo` target with variables (D14). Put everything in `databricks.yml` + `src/` per the README layout.
- Integrity (DEMO-PRD §8, binding): all vendor scores simulated and labeled; no PAN; two latency numbers kept apart.
- Skills to use: databricks-synthetic-data-gen, databricks-unity-catalog, databricks-ml-training, databricks-model-serving, databricks-lakebase, databricks-dabs, databricks-mlflow-evaluation.
- Python tooling: uv, Python 3.12 locally (3.14 breaks mlflow deps).
- No secrets in files. Fixed-size clusters auto-terminate. Delete scratch endpoints.

## Dependencies
- Industry data model DDL (GitHub, readable via `gh`).
- Lakebase Autoscaling project created by the bundle.
- Confluent keys from Spencer (F4 only).

## Slug
gate1
