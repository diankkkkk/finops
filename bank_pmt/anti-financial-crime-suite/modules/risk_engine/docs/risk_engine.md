---
status: built
decided: 2026-07-21
updated: 2026-07-27
author: Michael Uryukin
supersedes:
---

# Risk Engine

The risk-based spine of the AFC Suite. It implements the risk-based approach the AMLR mandates
(Arts. 9-10) via the AMLA RTS risk-assessment methodology, producing one score per customer that
calibrates every other module's controls. Source of truth: PRD §13 (RSK-001–010) and diagram
`docs/diagrams/06_risk_engine.mmd`. Sole writer of `gold.customer_risk_profiles`.

> **This doc describes what is BUILT (v0).** For what's NEXT — per-segment scoring, BWRA (RSK-001),
> the learned ML challenger, supervisory export, and the other deferred items — see the roadmap:
> [`modules/risk_engine/docs/risk_engine_roadmap.md`](risk_engine_roadmap.md).

## Why it exists — risk-based, not rule-based
The AMLR makes a uniform rulebook non-compliant by design: the depth of every control must match
each customer's actual risk. So one engine produces the calibrating signal, and modules bend to it
— KYC due-diligence depth, screening match thresholds, monitoring alert sensitivity, investigation
priority, review cadence. The only surviving hard rules are the few the regulation fixes (e.g. the
€10,000 cash limit, Art. 80).

The design guards against the failure mode where a risk engine quietly becomes a rulebook wearing
numbers. What keeps it risk-based is not the arithmetic but four properties:
- **Proportionate output, not a verdict.** It emits a continuous 1.00–4.00 score that tunes dials.
  The onboard/escalate/reject decision stays in the modules (score ≠ decision).
- **Compliance-owned, versioned methodology.** The factor weights live in `reference.risk_factors`
  — config the bank calibrates by publishing new effective-dated versions, never constants in code.
  Every score pins the version it used, so a past score stays reproducible after re-tuning (rules
  6+8).
- **On a path to learning.** The scorer is pluggable; a learned ML challenger replaces the
  transparent prior once the bank has real outcomes, behind the same interface (RSK-010).
- **Explainable + fail-closed.** Every score decomposes into its factor contributions (RSK-007), and
  a missing mandatory input raises rather than scoring around the gap (rule 4).

This mirrors how AMLR-ready institutions build it: a transparent, governed, event-driven structured
model as the customer rating, with unsupervised/black-box ML reserved for the monitoring module —
never as the rating itself.

## The model (AMLA RTS three-step)
1. **Inherent risk** (1.00–4.00) — composite (equal-weighted mean) over four categories: customer,
   product/service, delivery channel, geography. Within a category, the score is the
   weight-normalized aggregate of its factors, rescaled `1 + 3·raw`.
2. **Controls quality** (1.00–4.00) — effectiveness of the institution's AML/CFT controls. v1 ships
   a single versioned baseline (`reference.controls_quality`); the seven-category assessment
   (governance, CDD, monitoring, STR/SAR, record-keeping, training, audit) is a later workstream.
3. **Residual risk** (RSK-005) — `if controls >= inherent: residual = inherent; else residual =
   (inherent + controls) / 2`. The `>=` resolves the RSK-005-vs-§13.2 wording split in favour of
   §13.2, the diagram, and the contract comment (all `>=`); at equality both branches agree.

Residual maps to four tiers (RSK-003): `< 1.75 low` (SDD) · `1.75–2.49 medium` (full CDD) ·
`2.50–3.24 substantial` (EDD) · `>= 3.25 high` (full EDD + senior-management approval).

**Absent factors are renormalized, not zeroed.** A factor whose input does not exist yet (a retail
individual has no ownership complexity; there are no transaction flows at onboarding) is dropped and
its category renormalized over the present factors — so an absent input never silently pulls the
score toward `low` (which would fail open). The one hard input is the residence-country tier: a
customer whose country has no `country_risk` row fails closed.

## Architecture — two layers behind a pluggable scorer
Reuses the shape proven in the `customer_onboarding` accelerator (feature-extraction SQL → served
model) but produces the AMLA RTS decomposition instead of a free-form band, reads weights from
versioned config instead of a training notebook, and fails closed instead of soft.

- **Feature extraction** (`features/`) — named SELECTs turn governed tables into one fixed feature
  row per customer; geography resolves to a pinned tier via `v_country_risk_current`. Customer/
  product/channel signals come from gold tables a module fills when it runs (`screening_checks`,
  `beneficial_owners`, `customer_relationships`, `customer_profiles`) — LEFT JOINed, so the score
  works before those modules run and gets richer as they populate.
- **The scorer** (`scorer.py` — the `RiskScorer` interface) — pure, no I/O. `scorers/deterministic.py`
  is the v0 champion (config-driven weighted factors). `scorers/ml.py` is `LearnedRiskScorer` — a
  learned model in the same scorecard shape, fitted by the training pipeline (below).
  Everything downstream depends only on this interface, so champion↔challenger is a model-version
  swap, not a code change. **The whole scoring tree is versioned config the compliance function
  owns** — both the within-category factor weights (`reference.risk_factors`) AND the inter-category
  weights (`reference.risk_category_weights`, equal-weighted by default); neither is a constant in
  code. Each score pins both versions.
- **Persist** (`persist.py`) — appends ONE `customer_risk_profiles` row (kind=event; never UPDATE),
  pinning every recipe version + input snapshot + trigger linkage + `previous_risk_profile_id` +
  `score_completeness` (the fraction of category weight actually observed — a data-coverage signal
  so downstream CDD can treat a thin-file score differently). Fail-closed on any missing pin.
- **Champion/challenger + learning** — every row carries `scoring_role` (champion|challenger).
  `v_customers_current` reads **champion only**, so a shadow challenger can be scored on the same
  customers for A/B comparison in the one append-only table without ever driving a decision until
  promoted. The `v_risk_training_labels` view joins each champion score's feature snapshot to the
  realized AML outcome that FOLLOWED it (a filed SAR or an adverse case disposition, forward-windowed
  to avoid leakage) — the labelled training set the ML challenger needs. It is empty until the
  investigations/reporting modules produce outcomes (by design: the challenger is trainable only once
  the institution has real history).
- **Serving** — `pyfunc_model.py` wraps a scorer as an MLflow pyfunc; `notebooks/register_scorer.py`
  registers it to Unity Catalog (alias `champion`) and serves it on **one warm Model Serving endpoint**
  (`afc-risk-engine`). The v0 champion is segment-agnostic (segment is a feature; segment differences
  are which features are present, handled by renormalization), so one endpoint scores every lane —
  three identical endpoints would be 3× standing cost for no functional difference. The
  `risk-scoring (per segment)` topology arrives with a genuinely segment-specific ML challenger,
  trained on each lane's own population + outcomes.

## How modules interact with it — through tables only
Validated against PRD §8.4 (the screening architecture has no risk-engine box — correctly):
- **Risk → module (calibrate):** modules read the current tier (`customer_risk_profiles` via
  `v_customers_current`) to tune controls.
- **module → Risk (feedback, RSK-004):** a screening hit / alert / case outcome is a re-score
  trigger, linked via `trigger_screening_id` / `trigger_alert_id` / `trigger_case_id`.
- **Co-consumers of reference:** screening's country check and the engine's geography category both
  read `country_risk` / `country_designations` — neither calls the other.

## Requirements coverage (PRD §13.5)
| Req | Status |
|---|---|
| RSK-002 composite customer scoring | **PARTIAL** — the four-category composite is complete and correct; the factor *set* is a defensible subset of §13.3's ~22 variables (see Known limitations), not the full library |
| RSK-003 four-tier classification | ✅ `math_amla.classify`, exact boundaries |
| RSK-004 re-score on trigger | ✅ `orchestration/rescore_on_trigger` + trigger FKs (CDD-refresh → `periodic_review`) |
| RSK-005 residual formula | ✅ `math_amla.residual_risk` (`>=`) |
| RSK-006 configurable factor library | **PARTIAL** — factor weights AND inter-category weights are versioned config the bank owns (`reference.risk_factors` + `risk_category_weights`); the shipped factor set is a subset of Annex I and is not yet sector-specific |
| RSK-007 audit trail | ✅ append-only history + `previous_risk_profile_id` + input snapshots (factor breakdown servable, reconstructable — see limitations) |
| RSK-010 served, version-tracked, challenger | **PARTIAL** — served (single warm endpoint), UC-registered, version-tracked, genuinely pluggable, with a shadow-challenger path (`scoring_role`) + a labelled training view + the full **training pipeline built and rehearsed** (`modules/risk_engine/training/`). The served *artifact* is the deterministic champion; the learned challenger is trained on the institution's real outcomes once they exist (rehearsed on synthetic to prove the machine, model discarded) |
| RSK-001 BWRA · RSK-008 group aggregation | **DEFERRED** (fast-follow) — BWRA is a firm-wide documented assessment, not merely a rollup; it needs its own table + authoring step |
| RSK-009 supervisory export | **DEFERRED** — the three score components exist as columns (export-ready); the AMLA-RTS-format export itself is unbuilt (reporting-module concern) |

## Known limitations & deploy-time obligations
Honest scope of a v0 accelerator the deploying bank calibrates. None are silent — each is a named
obligation, not a hidden gap.

Deferred by design (fast-follow):
- **BWRA (RSK-001) + group aggregation (RSK-008)** — BWRA is a firm-wide *documented* ML/TF risk
  assessment across customers/products/channels/geographies, not merely a rollup of customer
  residuals; it needs its own table + authoring/review step. Sequenced after the per-customer engine.
- **Supervisory export (RSK-009)** — the three score components (`inherent_risk`, `controls_quality`,
  `residual_risk`) are columns already; the AMLA-RTS-format export is a reporting-module deliverable.
- **ML challenger MODEL (not the pipeline)** — the learned model is trained at deploy time on the
  institution's own outcomes via `v_risk_training_labels`; shipping a model trained on synthetic
  labels would only re-learn the scorecard (opacity without signal), and worse, a synthetic-warm-start
  risks *negative transfer* — starting the model in a confidently-wrong place it must then unlearn.
  So the accelerator ships the **machine, not the model**: the full training pipeline
  (`modules/risk_engine/training/` — build frame → train → evaluate head-to-head → promote/reject) is
  **built and rehearsed** on a throwaway synthetic frame (proves the plumbing end-to-end; the model is
  discarded, never promoted). The day real closed cases/SARs populate the labels view, the SAME
  pipeline runs on real answers — no new code. The learned model is an interpretable logistic
  regression: genuinely learned weights, but the SAME scorecard shape as the champion, so promoting it
  does not trade an auditable model for a black box.

### The learning pipeline (how a learned challenger is born)
`modules/risk_engine/training/` + `notebooks/train_challenger.py` (`afc_risk_engine_train` job,
`mode=rehearsal|production`):
- **dataset** — builds the `(features seen at score time, realized outcome)` frame. Production reads
  `v_risk_training_labels`; rehearsal fabricates a small labelled frame (real feature schema, known
  planted signal) purely to exercise the machine.
- **train** — fits a logistic regression predicting the adverse outcome, translates the learned
  coefficients into the scorer's (factor weight, category weight) shape → a `LearnedRiskScorer` behind
  the same interface. Fails loud on too-few-rows / single-class (a model that "learns" from a handful
  of positives is worse than none). `class_weight=balanced` for the rare-positive reality.
- **evaluate** — temporal train/test split (predict the future, never shuffle it away = no leakage);
  reports ROC-AUC + average-precision + the base rate (accuracy is a trap on rare events); runs the
  challenger head-to-head against the champion on the same holdout and recommends promotion ONLY if the
  challenger beats the champion by a margin. Never auto-promotes — the recommendation feeds a
  human/independent-validation sign-off.
- **Not yet built (named):** the production frame assembly (re-deriving features from pinned snapshots)
  and the challenger UC-registration step are explicit `NotImplementedError` seams, wired when the
  first real training run is approved; observation-window/label-definition governance and
  reject-inference (customers exited before an outcome) are deploy-time modelling decisions.
- **Seven-category controls-quality assessment** — v1 uses the single versioned baseline
  (`reference.controls_quality`).

Model-governance obligations the deploying institution must add (not accelerator scope, but named
so they are not mistaken as done):
- **Drift / back-testing / calibration monitoring** — `verify.py` checks internal consistency, not
  model *performance*. Score-distribution/PSI-over-time, back-testing against outcomes, and
  calibration curves are a deploy-time monitoring obligation.
- **Fairness / disparate-impact review** — geography (country of residence) is a legitimate AML risk
  factor but also a proxy for nationality/ethnicity; **nationality is deliberately excluded from
  scoring** (it is snapshotted for audit but no factor consumes it — do not add one). A periodic
  disparate-impact review across residence tiers is a required control, especially for thin-file
  customers where geography dominates.
- **Independent model validation** — a model-inventory entry, assumptions/limitations register, and
  validation sign-off are expected under model-risk-management regimes (SR 11-7, ECB/TRIM) before
  production use.

Methodology notes (defensible v0 choices, documented for the validator):
- **Equal category weights + linear additive aggregation** — no interaction effects (a single maxed
  factor is averaged, not floored). The equal category weights are the shipped *default*; the bank
  recalibrates via `reference.risk_category_weights`. A highest-factor floor / interaction terms are
  a calibration-time enhancement.
- **Factor contributions are servable + reconstructable, not persisted** — the per-factor breakdown
  is returned by the scorer and the served endpoint; regulator replay of a past score recomputes it
  from the pinned inputs + version (deterministic), rather than reading stored contributions.
- **Factor→category placement is config, not code** — e.g. `correspondent_banking` sits in the
  `channel` category (per §13.3), set in `reference.risk_factors.factor_category`; the bank can
  recategorize a factor by editing that config, no code change.

## Verify
`notebooks/verify.py` (the batch job's fail-loud gate): every customer scored; tiers valid and
consistent with residual bands; recipe pins non-null and resolvable; residual formula holds on every
row; a re-score appends a linked row (never mutates); the engine fails closed on a customer with no
country tier; the four-category decomposition reconstructs the composite. Pure-path unit tests:
`modules/risk_engine/tests/test_risk_engine_scorer.py`.
