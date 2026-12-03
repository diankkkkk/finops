# Risk Engine

The risk-based spine of the suite (AMLR Arts. 9-10, AMLA RTS). It produces one risk signal per
customer that calibrates every other module's controls — KYC due-diligence depth, screening match
thresholds, monitoring alert sensitivity, investigation case priority. Sole writer of
`gold.customer_risk_profiles`. Full design + rationale: `modules/risk_engine/docs/risk_engine.md`; what's next
(per-segment scoring, BWRA, deferred items): `modules/risk_engine/docs/risk_engine_roadmap.md`.

## The model (AMLA RTS three-step)
1. **Inherent risk** (1.00–4.00) — composite over four categories: customer, product, channel,
   geography. Each category is a weight-normalized aggregate of its factors.
2. **Controls quality** (1.00–4.00) — the effectiveness of the institution's AML/CFT controls. v1
   ships a single versioned baseline (`reference.controls_quality`); the seven-category assessment
   is a later workstream.
3. **Residual risk** — `if controls >= inherent: inherent; else (inherent + controls) / 2`.

The residual maps to four tiers: `< 1.75 low` · `1.75–2.49 medium` · `2.50–3.24 substantial` ·
`>= 3.25 high`.

### Worked example
A corporate customer resident in a high-risk country (`country_of_residence` tier `high` → 1.0),
flagged PEP (→ 1.0), with a sanctions-proximity hit (→ 1.0), opaque ownership (nominee + indirect
control + >3 beneficial owners → the three `ownership_*` factors each → 1.0), non-face-to-face
onboarding (→ 1.0):
- each category = weighted mean of its *present* factors, rescaled `1 + 3·raw` to the 1–4 band →
  customer ≈ 3.96, geography = 4.00, channel = 4.00, product ≈ 3.x;
- **inherent** = category-weighted mean ≈ 3.93;
- **residual** = `(3.93 + 3.00) / 2` = 3.47 (controls 3.00 < inherent, so the average branch) → **high**.
A clean retail customer in a low-risk country with no hits lands at inherent 1.00 → residual 1.00 →
**low** (SDD-eligible). Both are reproducible: the row pins the factor/category/controls versions used.

## Why this is risk-based, not a rulebook
- The output is a **proportionate score that calibrates** controls, not a fixed verdict. The
  onboard/escalate/reject decision belongs to the KYC module, which reads the score.
- The **whole scoring tree is versioned config the compliance function owns** — the within-category
  factor weights (`reference.risk_factors`) AND the inter-category weights
  (`reference.risk_category_weights`); neither is a constant in code. Every score pins the exact
  versions it used, so it stays reproducible after re-tuning (rules 6+8).
- The scorer is **pluggable** — the transparent deterministic champion and a learned ML challenger
  are two implementations of one interface (`scorer.py`). A challenger can be scored in **shadow**
  (`scoring_role='challenger'`) alongside the champion on the same customers for A/B comparison, and
  `v_risk_training_labels` is the labelled set it trains on once real outcomes exist. On synthetic
  data the champion is an explainable prior (RSK-010).
- Every score is **explainable** factor by factor (the category decomposition) and **fails closed**
  — a missing mandatory input (e.g. a residence country with no risk tier) raises rather than
  scoring around the gap.

## How your module reads the risk signal
The engine writes; you read. Never call it — read the table (rule 2, integrate through tables).
- **Current risk of a customer** → `v_customers_current` (which reads the latest **champion** row):
  columns `risk_score`, `risk_classification`, `risk_scored_at`. Use `risk_classification` to
  calibrate your control — screening tightens match thresholds for `high`/`substantial`, monitoring
  raises alert sensitivity, KYC deepens CDD, investigations prioritise.
- **Full score history / a specific past score** → `gold.customer_risk_profiles` (append-only). Each
  row carries the four-category decomposition inputs, the pinned recipe versions, and
  `previous_risk_profile_id` linking the prior score.
- **Data coverage of a score** → `score_completeness` (0–1): how much of the model was actually
  observed. A thin-file prospect scored on geography alone reads lower completeness — treat its score
  as provisional.
- **Trigger a re-score** when your module produces an outcome (a screening hit, an alert, a case
  disposition): you don't call the engine, you write your own table; the engine re-scores on that
  trigger (RSK-004), pinning `trigger_screening_id` / `trigger_alert_id` / `trigger_case_id`.

## What feeds each category (feature sources)
`features/feature_sql.py` builds one feature row per customer from governed tables (LEFT JOINed, so a
factor with no data yet is simply absent and renormalized out — never a fabricated zero):
- **customer** — `pep_status` + `sanctions_proximity` + `adverse_media` from `gold.screening_checks`
  and `gold.customer_relationships`; ownership opacity as three raw facts (`ownership_nominees`,
  `ownership_indirect_control`, `ownership_breadth`) from `gold.beneficial_owners` + nominee presence
  — the module supplies the facts, the engine weights them.
- **product** — `product_risk` (the requested product's inherent risk, from the onboarding
  application, snapshotted); `cash_intensity` (absent until a monitoring-time cash ratio exists);
  `trade_finance` flag.
- **channel** — `non_face_to_face`, `third_party_introduced`, `correspondent_banking` (onboarding
  application flags / relationship signals).
- **geography** — residence (persons) / creation (entities) country resolved to a tier via
  `reference.v_country_risk_current` (the one *mandatory* input — a country with no tier fails closed).

## Layout
```
core/               the pure core (no I/O, no Spark, unit-tested):
  schemas.py          RiskFeatures / RiskScoreResult (frozen dataclasses)
  scorer.py           RiskScorer — the pluggable interface everything depends on
  scoring_formula.py  composite / residual / tier — the pure regulatory math
scorers/
  deterministic.py  v0 champion — config-driven weighted factors, renormalized per category
  ml.py             LearnedRiskScorer — learned weights, scorecard shape (fitted by training/, on real outcomes)
features/
  feature_sql.py    named SELECTs: governed tables -> one feature row per customer
  extract.py        run SQL, resolve geography to a pinned tier, assemble RiskFeatures
reference_config.py load the current risk-factor weights + controls-quality baseline (pinned)
persist.py          append ONE customer_risk_profiles row; fail-closed; resolve previous_risk_profile_id
serving_model.py    RiskScorerServingModel — the Model Serving contract (same for champion/challenger)
orchestration/      score_customer · rescore_on_trigger (RSK-004) · batch_score
training/           the learning machine: dataset · train (logistic → LearnedRiskScorer) · evaluate
bwra/               Business-Wide Risk Assessment (RSK-001): aggregate (pure) · read · write ·
                    narrative (pure ai_query prompt core) · publish (MLRO ratify — supersede+insert)
notebooks/          register_scorer · batch_score · verify · train_challenger ·
                    bwra_compute · bwra_draft (agent) · bwra_ratify (MLRO) (DAB tasks)
resources/          job YAML + risk_engine_monitor.yml (native Lakehouse Monitoring — RSK §6)
```

## Run
```bash
# after afc_data_model_setup + afc_synthetic_seed + afc_data_model_seed_reference
databricks bundle run afc_risk_engine_register -t dev   # register + serve (single warm endpoint)
databricks bundle run afc_risk_engine_batch    -t dev   # score the world + fail-loud verify

# BWRA (RSK-001) — firm-wide risk assessment, after the batch has scored the book:
databricks bundle run afc_risk_engine_bwra_compute -t dev   # aggregate the book → governance.bwra_assessments
databricks bundle run afc_risk_engine_bwra_draft   -t dev   # ai_query drafts the narrative → audit.bwra_narrative_drafts
databricks bundle run afc_risk_engine_bwra_ratify  -t dev \
  --params draft_id=<id>,bwra_version=2026-annual-v1,published_by=<mlro>,assessment_date=<d>,next_review_date=<d>
# ↑ MLRO sign-off: ratifies a reviewed draft into governance.bwra_publications (approved-only)

# Model monitoring (RSK §6) is a NATIVE Lakehouse Monitoring resource (risk_engine_monitor.yml),
# created by `bundle deploy` — drift / per-slice fairness / calibration, no job to run.
```

## Test
```bash
python3 modules/risk_engine/tests/test_risk_engine_scorer.py     # pure scoring path, no Spark
python3 modules/risk_engine/tests/test_risk_engine_training.py   # the learning pipeline (train / evaluate / fail-loud)
python3 data_model/tests/test_schema_reconcile.py                # schema-evolution diff logic (owned by data_model)
```

## Extending it
- **Re-tune the methodology:** publish a new effective-dated version of `reference.risk_factors`,
  `reference.risk_category_weights` (the inter-category weights — e.g. weight geography and customer
  higher than product/channel), and/or `reference.controls_quality` via the config path — never edit
  weights in code. The next score pins the new versions automatically.
- **Add a factor:** add the row to the factor config AND a deriver in
  `scorers/deterministic.py::FACTOR_FEATURE_MAP` (the scorer fails loud on a factor with no
  mapping, so the two cannot silently diverge).
- **Train the learned challenger:** the pipeline is built (`training/` + `notebooks/train_challenger.py`,
  the `afc_risk_engine_train` job). It reads real outcomes from `v_risk_training_labels`, fits an
  interpretable model (`scorers/ml.py::LearnedRiskScorer` — learned weights, scorecard shape),
  evaluates it head-to-head against the champion on a temporal holdout, and recommends promotion only
  if it wins. On synthetic data run `mode=rehearsal` — it exercises the whole machine and discards the
  model (no real outcomes to learn from yet). Promotion to `champion` is a human/validation-signed-off
  step, not automatic.

## Rehearse the learning pipeline
```bash
databricks bundle run afc_risk_engine_train -t dev            # mode=rehearsal (default): prove the machine
python3 modules/risk_engine/tests/test_risk_engine_training.py   # the pipeline's own unit tests
```
