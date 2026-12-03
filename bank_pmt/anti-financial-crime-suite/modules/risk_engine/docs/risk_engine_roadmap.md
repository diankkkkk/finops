---
status: proposed
decided: 2026-07-22
updated: 2026-07-24
author: Michael Uryukin
supersedes:
---

# Risk Engine — roadmap (what's next)

Companion to `modules/risk_engine/docs/risk_engine.md`, which describes what is **built** (the v0 per-customer
scoring engine). This doc is the **forward** view: the next workstreams for the risk module, in
rough priority order, each scoped enough to pick up. §1 (per-segment scoring) is now BUILT; the rest
is forward work.

Design principle carried across all of it: **be maximally flexible in the contract (schema is
expensive to retrofit once modules depend on it), minimal and reversible in the infrastructure
(endpoints/compute are expensive to over-build, easy to extend).** And the non-negotiables from the
golden rules still hold — fail-closed, pin the version a decision used, config the compliance
function owns (not code), integrate through tables.

---

## 1. Per-segment scoring — BUILT

> Delivered: `reference.risk_factors` + `risk_category_weights` carry a `segment` dimension; the
> scorer selects the lane's weight set (fail-closed on an unknown segment) from one endpoint that
> routes on `features.segment`. Category weights differ per lane (below) and the corporate lane
> weights ownership opacity higher at the factor level. Remaining forward work (independently-*trained*
> per-segment models, per-segment endpoints) stays in §4. The design that shipped:

**Why.** v0 scores every customer with one shared, segment-agnostic weighted model. On afc (gold
input tables still empty) this showed its limit: corporate and retail customers all scored
`low`/`medium`, because the four inherent categories are equal-weighted and any single strong signal
averages down. A corporate's ownership-structure risk and a retail customer's geography/PEP risk
should not weigh the same — AMLR/AMLA RTS expects a segment-aware assessment (KYC-010 "segment-aware
feature set"; PRD `risk-scoring (per segment)`).

**Approach.** Make the scoring weights per segment (retail_sme / wealth / corporate).
- **Contract (flexible now):** add a `segment` dimension to **both** `reference.risk_category_weights`
  **and** `reference.risk_factors`. Carry the full per-segment capability in the schema now — a
  segment may use identical weights until tuned — rather than re-touch the contract later. Dedup keys
  become `(risk_factors_version, segment, factor_category)` and `(…, segment, factor_name)`.
- **Config:** ship real per-segment **category** weights (proposed defaults below); ship factor
  weights identical across segments in v1 (the `segment` column lets them diverge when calibrated,
  but we don't invent unvalidated factor-level differences yet).
- **Scorer:** construct with per-segment weight maps; `score()` selects the set for
  `features.segment` (already on every feature row); fail loud on an unknown/uncovered segment.
  `math_amla.composite_inherent` is unchanged (it already takes a category-weights dict).
- **Serving (minimal, reversible):** keep **one** endpoint. The served model holds all segments'
  weights and routes on the `segment` field in the request. That model contract — not the endpoint
  count — is what makes it future-ready. One endpoint = 1× cost, one caller URL, one release cadence.
  Fan out to per-segment endpoints only when §4 (independently-trained segment models) lands; the
  register job is already parameterized for that flip.

**Proposed default category weights** (each column sums to 1.00; bank recalibrates):

| category   | retail_sme | wealth | corporate | rationale |
|------------|-----------:|-------:|----------:|-----------|
| customer   | 0.30 | 0.40 | 0.30 | wealth: PEP / source-of-wealth dominant |
| product    | 0.15 | 0.15 | 0.25 | corporate: trade-finance / correspondent exposure |
| channel    | 0.15 | 0.15 | 0.15 | steady |
| geography  | 0.40 | 0.30 | 0.30 | retail: geography is the primary discriminator |

**Deploy note.** Adding a NOT NULL `segment` column to the already-populated config tables is a
config **re-ship** (truncate + re-run `afc_setup_config`), NOT a reconcile ADD COLUMN — the
schema-reconcile step correctly refuses NOT NULL on non-empty tables (fail-closed). Platform config
is safe to truncate + re-ship; document this in `docs/decisions/2026-07-22-schema-evolution.md`.

**Satisfies / relates to:** RSK-002 (composite scoring, sharpened), RSK-006 (configurable factor
library), KYC-010 (segment-aware). **Out of scope here:** per-segment endpoints (§4), per-segment
*trained* models (§4), factor-level per-segment differentiation (mechanism only in v1).

---

## 2. BWRA — Business-Wide Risk Assessment (RSK-001, P0) — design sketch

**Status: BUILT — compute + agent-draft + human-ratify all ship + are verified on dev.** The computed
exposure snapshot (`governance.bwra_assessments`, `afc_risk_engine_bwra_compute`) and the §2-a
`channel_scored` scorer snapshot shipped per [risk_engine_next.md](risk_engine_next.md) §2. Publication
follows the PRD's agent-assembles / human-approves pattern: `afc_risk_engine_bwra_draft` runs `ai_query`
over a snapshot to draft the narrative into `audit.bwra_narrative_drafts` (a machine trace, flagging what
it cannot ground — never fabricated); `afc_risk_engine_bwra_ratify` is the human-gated MLRO sign-off that
completes the flagged sections and writes the effective-dated, approved-only `governance.bwra_publications`
(resolved via `v_bwra_current`). The full regulatory-complete BWRA still needs the external Union/National
RA inputs (a data/human gap the draft surfaces in `flagged_gaps` for the MLRO). Group aggregation
(RSK-008) shipped as the `scope` columns; the many-entities bridge is P1 (below).

**What it is.** Not per-customer scoring. BWRA is the **firm-wide, documented, regularly-reviewed
assessment of the ML/TF risk the institution itself faces**, across its whole book of customers,
products, channels, and geographies (AMLR Art. 10; PRD RSK-001 line 797, glossary line 1027). Where
`customer_risk_profiles` answers "how risky is *this customer*", BWRA answers "where is *our business*
most exposed" — the input a compliance function uses to set policy, staffing, and control intensity.

**Why it's a distinct workstream (not just a rollup).** The deferral note in v0 called it "an
aggregate over per-customer scores." That is *part* of it but understates it: BWRA is a governance
artifact with its own methodology, review cadence, and documentation obligations. It aggregates
customer scores **and** incorporates inputs the per-customer engine doesn't see — the Union and
National risk assessments (AMLD6 Arts. 7-8, which the PRD names as Risk Engine inputs), the product
and channel inventory, and the institution's own control posture. It needs the per-customer engine to
exist first (§1 should land before this), but it is not merely `GROUP BY`.

**Proposed shape (sketch — open to design).**
- A **`bwra` table** (schema: likely `reference` or a new `governance`/`audit` home — open question).
  `kind: reference_effective` — a BWRA is *published, effective-dated, and superseded as a whole*
  (rule 8): a past decision made "under BWRA version X" must stay reconstructable. Columns roughly:
  `bwra_version` (PK), `assessment_date`, `published_by`, `overall_inherent`, `overall_residual`,
  per-dimension breakdown (customer / product / channel / geography exposure scores), narrative /
  methodology reference, `effective_from` / `effective_to`.
- A **per-dimension detail table** (or a VARIANT/struct column) holding the breakdown — e.g. exposure
  by geography tier, by product type, by segment — so the assessment is inspectable, not a single
  scalar.
- An **authoring/refresh step** (a notebook + job, `afc_bwra_*`) that: aggregates the current
  `customer_risk_profiles` distribution (by segment, by country tier, by product) into the exposure
  breakdown, folds in the Union/National assessment inputs, and writes a new effective-dated `bwra`
  version. Human-reviewed before publish (it's a governance artifact, not an automatic score).
- **Group-wide aggregation (RSK-008, P1)** rides on the same table: a weighted average of
  entity-level residual scores for group-level reporting (PRD line 804). Likely a `group_bwra` view or
  a `scope` column (entity vs group) on the same table.

**Open questions to resolve at design time.**
- Home schema: `reference` (config-like, versioned methodology) vs a dedicated `governance` schema?
- How much is computed (aggregate over customer scores) vs authored (compliance narrative + the
  national/union RA inputs)? Probably both — a computed draft a human finalizes.
- Cadence + trigger: periodic (annual/quarterly) + event-driven (a material book change)?
- Does BWRA *feed back* into per-customer scoring (e.g. a business-wide geography exposure nudging
  country tiers), or is it read-only reporting? v1 likely read-only; the feedback loop is a later call.

**Satisfies:** RSK-001 (P0, Art. 10; §19 check-back lines 1073/1075 map it here), RSK-008 (P1, group
aggregation). Currently a **gap** — no table exists.

---

## 3. Supervisory data export (RSK-009, P0)

**Status: DEFERRED** — planned in [risk_engine_next.md](risk_engine_next.md) §3, held until the
**reporting** module lands (it owns the full regulatory submission; the score-slice alone has little
standalone value). The distribution/triple export-of-record reads BWRA (§2, built) with no new table.

Export inherent / controls-quality / residual risk scores in **AMLA RTS format** (PRD line 805;
overlaps RPT-032 line 707, which is the reporting module's broader supervisory export incl. alert
metrics, CDD completion, TFS speed). The three score components already exist as columns on
`customer_risk_profiles`, so this is a formatting/serialization step, not new scoring. **Open
question:** owned by the risk module or the reporting module? The PRD assigns RSK-009 to the Risk
Engine and RPT-032 to reporting — likely the risk module produces the score-export slice and
reporting composes the full submission. Deferred; data is export-ready.

---

## 4. Learned ML challenger + per-segment models (RSK-010)

The training **pipeline is built and rehearsed** (`modules/risk_engine/training/`, `afc_risk_engine_train`
in `mode=rehearsal`) — it trains a logistic-regression challenger, evaluates it head-to-head against
the champion on a temporal holdout, and recommends promote/reject. What's **not** done, by design:

- **Train on real outcomes.** The challenger is only trainable once `v_risk_training_labels` has real
  closed cases/SARs (investigations + reporting modules producing outcomes). Until then, rehearsal
  only; the shipped champion is the transparent scorecard.
- **Per-segment trained models.** Once real outcomes exist, each segment gets its own model trained
  on its own population (a corporate-laundering model ≠ retail). **This is the trigger for
  per-segment endpoints** (§1 kept one endpoint precisely until here): independently-owned,
  independently-retrained segment models justify the 3× cost and separate lifecycle. The register
  job's per-segment fan-out is already parameterized.
- **Governance to add before any promotion:** outcome-label definition + observation window, class
  imbalance / reject-inference handling, independent model validation sign-off (SR 11-7 / ECB-TRIM).

---

## 5. Seven-category controls-quality assessment (AMLA RTS step 2)

**Status: DEFERRED** — planned in [risk_engine_next.md](risk_engine_next.md) §5, held until the
**Agent Ledger / ops-cockpit** produces the real per-category scores (building the empty seven-slot
config now just reproduces today's single baseline — zero new value until a producer fills it).

v1 ships controls-quality as a **single versioned baseline** (`reference.controls_quality`, default
3.00). The full model is a **seven-category** assessment (PRD §13.2 line 772: internal governance,
CDD policies, transaction monitoring, STR/SAR reporting, record-keeping, staff training, internal
audit → composite). The PRD routes the seven-category assessment through the Agent Ledger /
operations cockpit (line 213), so this workstream likely spans the risk module (consume the composite)
and the ledger (produce the per-category scores). Contract already effective-dated, so this is an
expansion of the same table's methodology, not a new pin.

---

## 6. Model governance & monitoring (deploy-time obligations)

**Status: BUILT on NATIVE Databricks Lakehouse Monitoring** (per [risk_engine_next.md](risk_engine_next.md)
§6, CLAUDE.md golden rule 9 — native-first). An InferenceLog monitor on `gold.customer_risk_profiles`
(`afc_risk_engine_monitor` job + `setup_monitor.py`) computes drift (PSI/KS/JS/χ²), per-slice fairness
(`slicing_exprs` on residence/segment/PEP), and calibration NATIVELY, writing `_profile_metrics` /
`_drift_metrics` tables into `audit` + an auto dashboard. **Back-test / calibration accuracy** light up
natively once a `label_col` has realized outcomes (deferred until investigations + reporting produce
them — a one-line monitor update, no code). No hand-rolled PSI/ECE and no custom monitoring table.
Persisted factor contributions (§6a) **deferred** — reconstructable-from-pins suffices until replay is
demanded.

Named in `modules/risk_engine/docs/risk_engine.md` as deploy-time obligations; collected here as roadmap items the
deploying institution must stand up before the engine is production-validated:
- **Drift / back-testing / calibration monitoring** — score-distribution/PSI over time, back-test
  against realized outcomes, calibration curves. `verify.py` checks internal consistency, not model
  *performance*.
- **Fairness / disparate-impact review** — geography is a legitimate AML factor but a proxy for
  nationality/ethnicity; **nationality is deliberately excluded from scoring** (snapshotted for audit,
  no factor consumes it — do not add one). A periodic disparate-impact review across residence tiers
  is a required control, especially for thin-file customers where geography dominates.
- **Persisted factor contributions** — currently servable + reconstructable from pins, not stored;
  decide if regulator replay needs them written at score time.

---

## Sequencing (suggested)
1. **Per-segment scoring** (§1) — ✅ BUILT (sharpened the core signal; the per-lane weights are live).
2. **BWRA** (§2) — ✅ BUILT: compute (`afc_risk_engine_bwra_compute`) + agent-draft (`_draft`, `ai_query`) +
   human-ratify (`_ratify`) + governance tables + `audit.bwra_narrative_drafts` + §2-a channel snapshot.
3. **Drift / calibration / fairness monitoring** (§6) — ✅ BUILT (`afc_risk_engine_monitor`); back-test deferred.
4. **Supervisory export** (§3) — DEFERRED until the reporting module is active (score-slice alone has little value).
5. **Seven-category controls** (§5) — DEFERRED until the Agent Ledger / ops-cockpit produces the category scores.
6. **Learned challenger + per-segment models + per-segment endpoints** (§4) — gated on real outcomes.

## P1 fast-follows (committed, not yet built)
- **Union/National RA-reference table — many-RAs-per-BWRA.** v1 carries `union_ra_reference`/
  `national_ra_reference` as advisory strings on `bwra_publications`. The enforced-FK upgrade is a
  **`bwra_national_ra` bridge child** (one BWRA → many national RAs), NOT a single FK — a
  multi-Member-State group takes multiple national RAs into account (AMLD6 Art. 8). Modelled as a
  bridge so `national_ra_version`/`union_ra_version` become rule-6 FK pins rather than free strings.
- **RSK-008 group aggregation bridge** — `bwra_group_membership` (group→entity assessment links); v1
  shipped only the `scope` columns.
