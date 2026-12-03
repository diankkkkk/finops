# Build spec: fraud false-decline demo

Engineering spec for `DEMO-PRD.md`. Started at gate 0, 2026-10-19. Sections fill in gate by gate.

## 1. Data model mapping (gate 0, confirmed 2026-10-19)

Source: `databricks-industry-solutions/databricks-industry-data-models`, `data-models/payments_fintech/v1/mvm/schemas/` (transaction, fraud, cardholder). The industry model is the canonical substrate. Gaps are closed with model-native extensions, as the Disputes build did, and routed upstream.

| Demo need | Model entity | Column(s) |
|---|---|---|
| The authorization | `transaction.authorization` | `amount_requested`, `auth_status` (approved/declined/referral/error), `merchant_category_code`, `payment_channel`, `is_card_present`, `card_type`, `request_timestamp`, `pan_record_id` |
| Cross-border | `transaction.payment_txn` | `is_cross_border` (joined by `payment_txn_id`) |
| Tenure and premium tier | `cardholder.cardholder_account` | `open_date`, `account_tier` |
| Segment assignment | `cardholder.segment` | `segment_code`, `assignment_method`, `criteria_version` |
| One score per source per authorization | `fraud.score_event` | `authorization_id`, `fraud_score`, `score_band`, `recommended_action`, `reason_code`, `model_id`, `model_version`, `latency_ms`, `feature_set_hash` |
| Routing table, versioned | `fraud.fraud_rule` + `fraud.rule_version` | one rule per segment, a new `rule_version` row per approved change |
| Confirmed fraud | `fraud.fraud_case` | `authorization_id`, `is_fraudulent` |
| Alerts for triage (F11) | `fraud.alert` | `authorization_id`, `auth_response_code`, `decline_reason` |

Extensions (schema `idm_ext`, model-native, routed upstream):

| # | Extension | Why |
|---|---|---|
| E1 | `authorization.response_code` and `authorization.decline_reason` | The table COMMENT says it stores the response code and decline reason, but the DDL has neither. `fraud.alert` has `auth_response_code`, so the enum is taken from there. Same COMMENT-vs-DDL gap Disputes found on `chargeback`. |
| E2 | `score_event.score_source` (`network_di` / `plaid` / `ews` / `issuer_inhouse`) | `event_source` only allows `scoring_engine/rule_engine/ml_model`. It can't tell four sources apart on one authorization. |
| E3 | `idm_ext.auth_ground_truth` (`authorization_id`, `is_fraud`, `label_source = 'simulator'`) | A declined good customer never produces a fraud case or a chargeback, so the model can't label false declines. In production this is the counterfactual problem (labels come only from approved traffic plus outreach). The demo uses simulator ground truth and says so on screen. |

## 2. Data generator (F1, F2)

Targets from the PRD: about 50K cardholders, about 5M authorizations over 90 days, fraud prevalence about 0.15%.

- Segments: tenure band (`<1y`, `1-5y`, `5y+`) x channel (`pos`, `online`, `mobile`) x cross-border (yes/no) x MCC group (travel, grocery, digital goods, general retail).
- Hero segment: `5y+` tenure, cross-border, travel MCC, `platinum`/`enterprise` tier.
- Planted bias: the simulated network score (`network_di`) adds a cross-border-travel penalty that does not depend on tenure. On high-tenure travelers it pushes good customers over the decline threshold. The issuer in-house model sees tenure and travel history, so it does not. T4 measures the result (at least 20% lower false-decline rate in the hero cohort at equal or better fraud catch; 30% until 2026-10-22, see the T4 bar amendment).
- Plaid and EWS columns get their own documented biases (account-linkage freshness for Plaid, new-account risk for EWS), so the comparison view isn't a one-source story.
- Fraud patterns: card testing (small online bursts), account takeover (new device plus high-value digital goods), cross-border cash-out. Fraud is spread across segments so the hero segment still has some fraud to catch.
- Tokens: `pan_record_id` and a synthetic token only. No 13-19 digit numbers anywhere (T7).
- Live simulator: replays the same generator at a configurable TPS into Kafka (D9) and calls the scoring endpoint (D10).

## 3. Architecture

```mermaid
flowchart LR
  SIM[Simulator job<br/>plays the auth host] -->|auth events| K[(Confluent Kafka)]
  SIM -->|score request<br/>with network DI score| EP[Scoring endpoint<br/>serverless pyfunc]
  K --> RTM[RTM job<br/>DBR 18.3+ classic] -->|postgresql sink| LB[(Lakebase<br/>features, signals,<br/>active routing)]
  LB --> EP
  K --> BR[Micro-batch to Delta<br/>history] --> EVAL[MLflow eval job<br/>F7 comparison]
  EVAL --> UC[(UC tables)]
  AG[Portfolio agent<br/>LangGraph, 15 min + Run now] -->|reads| UC
  AG -->|proposal| APP[App<br/>apx FastAPI + React]
  APP -->|approved change<br/>kit broker| UC
  APP -->|active row| LB
  AG & APP -->|model calls| GW[AI Gateway<br/>two tiers]
```

## 4. Decision log (settled with Spencer, 2026-10-19)

| # | Decision | Alternatives rejected | Why |
|---|---|---|---|
| D1 | Design decisions live in this log; `DEMO-PRD.md` links here | A PRD section; a separate DESIGN.md | The PRD stays on what and why. One engineering doc. |
| D2 | App on the **apx** scaffold (FastAPI + React + shadcn, TanStack Router, Orval client), restyled with the coworker tiles' visual tokens | Fork the Disputes app shell; build as a coworker-kit domain | The tile-family look without inheriting dispute-specific code. The kit contract is built for case work and doesn't fit the scoring and comparison screens. |
| D3 | **fins-coworker-kit** wheel vendored in `app/vendor/` (pinned by SHA-256, as Disputes does) for OBO reads and the approval contract | Copy the pattern by hand | Same contract and tests as the Disputes, AML and KYC tiles. |
| D4 | Portfolio agent on **LangGraph** with a Lakebase checkpointer, logged as an MLflow ResponsesAgent, UC functions as tools, no write tool | Agent Bricks; plain Agent Framework | The approval gate needs the checkpointed interrupt. Same substrate as Disputes. |
| D5 | Agent runs as a **15-minute scheduled job plus a Run now button** | On demand only; event-triggered | The real-world "always watching" shape, while beat 3 still happens on cue. |
| D6 | **Two AI Gateway tiers**, as in Disputes: heavy tier (Claude Sonnet) for the agent, fast load-balanced tier for F11 explanations. Disputes-style request tags; budgets from day one. | One model; Opus for the agent | Cost and latency on the 50-alert T3 runs, with cost visible per feature. |
| D7 | UI uses the **coworker design system package `coworker-ds`** (`agentic-disputes/design-system`, `DESIGN-LANGUAGE.md` binding) as a local dependency, with shadcn only for primitives it lacks; polished with databricks-impeccable. Refined 2026-10-20 from "port tokens into shadcn": the package is the one design language for every coworker console. The Claude Design project isn't reachable from Claude Code (ZDR policy blocks the connection). | Ed's look; fresh brand | The demo catalog reads as one family. Ed's credit stays in the README and on a slide. |
| D8 | RTM writes features to Lakebase with the **native `format("postgresql")` sink, DBR 18.3+** (Public Preview, named as such) | `foreach` writer on 16.4 LTS; online feature store sync | Workspace auth, built-in batching, retries, and ON CONFLICT upserts. The `foreach` writer needs a Postgres password role in a secret scope (OAuth doesn't work on executors). Sync lag would break T6. Hot-key upserts need aggressive per-table autovacuum. |
| D9 | Stream bus is **Confluent Cloud Kafka** (Spencer's own trial, AWS us-west-2), key in a secret scope | Kinesis EFO; Rate-source simulator | RTM can't read Delta, Auto Loader or Zerobus. Kafka is what issuers run and what Ed's demo uses. |
| D10 | Simulator is a **Databricks job** the app starts and stops through the Jobs API | Inside the app; Spencer's laptop | Keeps load off the app container. It shows as the auth host calling Databricks, and the T1 burst can come from it. |
| D11 | Scoring is **one serverless pyfunc**: the network DI score arrives in the request; RTM features and simulated Plaid/EWS signals come from Lakebase; XGBoost with TreeSHAP; segment routing applied last | Feature Serving plus a model endpoint; automatic feature lookup | One hop fits the 50ms p99 budget. A network score really does arrive on the auth message. Automatic lookup would need the managed online store, which conflicts with D8. |
| D12 | Routing change: approval writes a new UC `fraud.rule_version` row (the audit record) and upserts the active row in Lakebase; the endpoint reads it with a **2-second cache** | Synced table only; redeploy the endpoint | Beat 4 can't wait on sync lag or a redeploy. UC keeps the governed history. Amended 2026-10-22: the approver writes both rows under their own OBO identity (see the approver-OBO writer amendment). |
| D13 | Write protection, **both layers**: the kit approval broker (app SP writes only with an approval that matches the exact proposal; approver recorded on the row) **and** a UC grant limiting `MODIFY` on `rule_version` to an approvers group | Broker only; approver's own OBO write | Defense in depth for the beat that sells. T5 plants a direct write from the agent path and shows both layers refuse it. Amended 2026-10-21 and 2026-10-22: three layers, no service principal in the approvers group (see the approver-OBO writer amendment). |
| D14 | **One DAB target** (`demo`) with bundle variables (workspace, catalog, Confluent secret scope, model routes). Lakebase Autoscaling is created inside the bundle. | dev + prod like Disputes; dev now, prod later | F12's one-command deploy into a fresh workspace. SAs change variables only. Amended 2026-10-22: one bundle target per workspace; disputes is the live target; demo retires at the old workspace's expiry. |
| D15 | History generated on Spark with the synthetic-data-gen skill; F7 runs as a scheduled MLflow evaluation job writing to UC; model in UC with a `champion` alias | Pandas generator; on-demand evaluation | 5M rows needs Spark. The app reads finished comparison tables, not live evaluation. |
| D16 | RTM runs on a fixed-size classic cluster (no autoscale, Photon or spot), started during the day-of health check 1 hour before the call, not left running | Always on | RTM requires fixed size. Cost. |

## 4a. Amendment: chargeback labels (Spencer 2026-10-21)

**Two clocks, no regenerate** (superseded 2026-10-22 by the fresh-seed regenerate amendment; the two clocks stay)**:** Fraud chargebacks become `dispute.dispute_case` rows and training labels for approved transactions. Authorizations are NOT regenerated; chargebacks use a separate filing lag and 120-day window (sourced from Chargebacks911 / Visa 10.x / Mastercard rules).

**Sourced parameter:** chargeback filing window = 120 days from transaction (Chargebacks911, verified against Visa/MC scheme rules).

**Assumption parameters (labeled in config, Spencer 2026-10-21):**
- Lag shape: lognormal-like with median ~35 days, capped at 120 days, seeded. Capture rate 1.0 (every approved fraud is eventually charged back).
- Reason codes: Visa 10.4 (CNP fraud), 10.3 (CP fraud), Mastercard 4837 (no cardholder authorization). Derived deterministically per fraud type.
- Dispute channel: "scheme_portal" (chargebacks arrive through the scheme).
- Label semantics: approved → 1 if chargeback filed by cutoff else 0 (only mature label windows). Declined → ground truth. Training reads chargebacks as of training split cutoff; T4 evaluates test window with chargebacks as of history end + 120 days.
- Friendly fraud: 0.0 (demo assumes only true fraud chargebacks).

**Data coherence:** Segment tier fixed for T3PXTRV (added to HERO_SEGMENTS in commit 8e5bc23 but segment table wasn't updated). `derive_chargebacks` job includes an UPDATE to mark T3PXTRV as `premium`.

## 5. Build process

Build loop: **relentless**, one run per gate. Each run gets `relentless-prd` input made from that gate's DEMO-PRD deliverables and tests; `relentless-gates` enforces those tests as exit criteria.

Gates are **loosened** (Spencer, 2026-10-19). They are checkpoints, not hard stops. A run that passes its gate's tests goes on to the next gate. Spencer reviews when he chooses and can send a gate back. Merges to main are pre-authorized after a clean Isaac Review. These do not loosen: the integrity rules (DEMO-PRD §8) and T5, which is part of the product.

| Use | Plugin / skill |
|---|---|
| Build loop | relentless (`relentless-prd`, `relentless-orchestrate`, `relentless-gates`) |
| Data, history | `databricks-synthetic-data-gen`, `databricks-unity-catalog` |
| Model | `databricks-ml-training` (XGBoost on Ray), `databricks-mlflow-evaluation` |
| Real-time features | `databricks-spark-structured-streaming` (`real-time-mode.md`, `lakebase-sink-python.md`, `kafka-streaming.md`), `databricks-lakebase` |
| Scoring | `databricks-model-serving` |
| App | `apx`, `databricks-apps`, `databricks-impeccable` |
| Agent and governance | fins-coworker-kit wheel; `assess-coworker-conformance` at gate 2 |
| Packaging | `databricks-dabs` |
| Release gates (gate 3) | `fins-demo-guild` (FINS Demo Gateway, per-gate fix skills, `fins-demo-ship`) **and** `fe-demo-review` |

Verification at every gate:
- pytest per layer. Each gate test is shown to fail on a planted failure before it counts as passing (`verify-agent-output`).
- Live checks of the deployed app with chrome-devtools at gates 2 and 3, with dated screenshots in `docs/screenshots/`.
- A Locust load test for T1: a 60-second burst from 50 concurrent clients, reporting p50/p99 and QPS. Serving overhead and end-to-end are reported separately.
- Isaac Review (`/review`) on each gate's diff before merge.

**Pace target (set 2026-10-19, aggressive):** all build gates 2 days ahead of the PRD dates, so 10/27 to 10/29 is rehearsal, recording and hardening.

| By | Target |
|---|---|
| Mon 10/19 | Gate 0 closed. F1/F2 history in UC (industry data model + E1-E3), T7 green |
| Tue 10/20 | F3 trained and registered with TreeSHAP; **T4 checked offline** (the story's proof, pulled forward from gate 2) |
| Wed 10/21 | F5 live, T1 + T2 green; F4 + T6 the day Confluent keys arrive. Gate 1 done (PRD: 10/22) |
| Fri 10/23 | F6-F9, T4 + T5 green live. Gate 2 done (PRD: 10/26) |
| Mon 10/26 | F10-F12, clean DAB deploy, both release gates. Gate 3 done (PRD: 10/28) |

Rule: a missed day is reported the same day with the cause, not absorbed silently.

Routing pyfunc built for the demo only; amendment note to Louis Bedard, the FE sign-off owner (DEMO-PRD §11, Genie C17).

## 6. Gate 0 results (2026-10-19)

Workspace `<workspace-url>` (FEVM `aws_stable_classic`, us-west-2, expires 2026-11-18), catalog `fraud_false_decline_demo_catalog`, CLI profile `fraud-demo`.

| Check | Runtime | Result |
|---|---|---|
| Classic RTM | DBR 19.9 (`19.x-scala2.13`, Spark 4.2.0) | Pass: 14,175 rows under `trigger(realTime=...)`. The plan check isn't available under Spark Connect. |
| Classic Ray | DBR 19.9 ML (`19.x-cpu-ml-scala2.13`) | Pass: Ray 2.37.0, 8 of 8 remote tasks |
| RTM probe (informational) | DBR 18.3 (`18.x-scala2.13`, the 18 LTS alias) | 0 rows in last progress. Not used. |
| Serverless Model Serving | Serverless | Passed on the 2026-10-19 rerun after an experiment-path fix (`preflight/results-2026-10-19.json`, serving.pass = true, endpoint deleted after) |

Runtime for the build: DBR 19.9 (meets D8's 18.3+ floor for the native Lakebase sink). Workspace facts: the public DBFS root is disabled (use UC Volumes); the metastore is shared.

## 7. Open for gate 1

- Done 2026-10-19: the FEVM workspace (expires 2026-11-18) and the compute preflight. Still open: proving the RTM Kafka source and the native Lakebase sink on a classic cluster before any T6 work (Genie P6).
- Confluent Cloud trial (Spencer): bootstrap URL and API key, stored in a secret scope.
- Catalog and schema names in the new workspace.
- Feature list for the RTM pipeline and the online store key.


## Amendment 2026-10-22: T4 bar 30% to 20% (Spencer)

- The hero cohort went back to three segments (T3PXTRV, T3OXTRV, T3MXTRV; 8e5bc23) because the 10/20 narrowing came from a proxy window.
- On the test window with ground-truth labels (run at 06da14f), the issuer model cut hero false declines from 12.1% to 9.5%. That is 21.6% fewer (95% interval 18.0% to 25.0%), at better catch (91.7% to 93.6%). It wins all three segments at 80% catch: online 2.15% to 0.40%, in person 3.75% to 2.33%, mobile 2.16% to 1.42%.
- That fails the 30% bar. The cohort was not changed to clear it. Picking the cohort after seeing test-window results would be selection.
- Spencer lowered the bar to 20% (`MAX_RATIO` 0.80) and the copy reports the measured number ("about a fifth fewer").
- 2026-10-26 (Demo PRD Rev 3): the bar is back at the PRD's 30% (`MAX_RATIO` 0.70). The v4 champion measures 42.7% on the T4 cohort and 51% on the three routing segments.
- The 30% bar and the 43.9% two-segment result stay in the gate history (`fraud_ops.gate_run`) as recorded.

## Amendment 2026-10-22: D14, one bundle target per workspace (Spencer)

- One bundle target per workspace; disputes is the live target; demo retires at the old workspace's expiry.
- `disputes` deploys to fevm-disputes-demo (CLI profile `disputes-demo`). It owns every UC schema and the scratch volume.
- `demo` stays in `databricks.yml` for the old workspace (`fevm-fraud-false-decline-demo`, profile `fraud-demo`, expires 2026-11-18, section 6). Nothing deploys to it. It is a frozen fallback until the call on 10/30, then it retires with the workspace.
- An SA deploying into a new workspace adds one target for that workspace and changes variables only.

## Amendment 2026-10-22: fresh-seed regenerate (Spencer)

- History is regenerated on a fresh seed by 10/25. This replaces the "no regenerate" line in 4a; the two label clocks stay as written there.
- Why: the hero cohort and the T4 bar were both settled after seeing results on the current test window. That window is no longer a clean holdout.
- The new seed and its date are recorded in `src/data/config/generator.yml`.
- Chargeback labels are derived again on the new history (`derive_chargebacks`), and training reads them.
- AC-7 floor on the test window, three-segment cohort: at least 20,000 hero goods and at least 300 hero fraud. Cardholders scale up if needed. A unit test computes the expected counts from config.
- Every gate re-runs on the new history. Copy follows the new gate rows.

## Amendment 2026-10-22: `holdout_status` on every T4 row (Spencer)

- Every T4 row in `fraud_ops.gate_run` records `holdout_status` in its config, next to the score source table and the model version.
- `fresh`: the run is on the regenerated history, and nothing was tuned against its test window.
- `reused_after_tuning`: the run is on the old history, whose test window informed the cohort and the bar. Every T4 row before the regenerate is in this state.

## Amendment 2026-10-22: approver-OBO writer (Spencer)

- The active routing row is upserted only under the approver's OBO Lakebase role (fraud-demo-approvers). The app SP has no write on either path (UC or Lakebase).
- The UC `fraud.rule_version` MERGE runs on the approver's own OBO token. `fraud-demo-approvers` (account group) holds MODIFY on it and has people only. The app SP is not a member (parent note 7, 2026-10-21).
- Grants are versioned in `src/schema/grants/gate2_grants.sql` (UC) and `src/schema/grants/gate2_lakebase_grants.sql` (Lakebase). The approver's Lakebase role and the removal of the app SP's routing write land with the governance lane (g2-gov V1).
- The governance line, used verbatim wherever the repo describes governance:

Three layers: the approval broker (exact digest, approver distinct from proposer), the UC grant (MODIFY on fraud.rule_version to fraud-demo-approvers, which has no service principals), and the Lakebase role (only the approver's OBO role may upsert the active row). T5 tries the agent SP and the app SP against all three.

- T5 passes only with all six refusals: the agent SP and the app SP, each against all three layers. A `fraud.rule_version` row with no matching `fraud_ops.routing_change_audit` digest fails T5 or hygiene (the orphan check).
