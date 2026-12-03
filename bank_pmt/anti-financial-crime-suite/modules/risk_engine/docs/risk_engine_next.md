---
status: proposed
decided: 2026-07-28
updated: 2026-07-28
author: Michael Uryukin
supersedes:
---

# Risk Engine — next workstreams: implementation plan

Status: **PLAN ONLY.** No code written. Decision-quality — ready to execute on approval.
Scope: roadmap `modules/risk_engine/docs/risk_engine_roadmap.md` **§2 BWRA (RSK-001, P0)**, **§3 supervisory export (RSK-009, P0)**, **§5 seven-category controls (AMLA RTS step 2)**, **§6 model governance & monitoring**. Out of scope: §4 (learned ML / per-segment trained models) — gated on real closed-case outcomes that do not exist yet.
**The three risk-engine docs (how they relate):**
| Doc | Answers | Analogy |
|---|---|---|
| `risk_engine.md` | **What's BUILT** — the v0 per-customer scoring engine, as it stands today. | the *manual* for what exists |
| `risk_engine_roadmap.md` | **What's NEXT** — every forward workstream (§1–§6), one line each, priority order. | the *table of contents* of future work |
| `risk_engine_next.md` (this doc) | **HOW to build the next slice** — the detailed plan for the §2/§3/§5/§6 items the roadmap lists. | the *worked-out plan* for the items we're picking up now |

Flow: `risk_engine.md` (done) → `roadmap.md` (what's left) → **this doc** (how to do the buildable-now part of what's left).

---

# PART 1 — Review layer (plain language)

Read this part to understand and approve. It has no code. Each feature: **what it is**, **why we need
it**, **what's hard**, **how we'd solve it**, and **what I need you to decide**. The build spec (Part 2,
below) is the detailed how — read that when you're greenlighting the build, not to decide.

The Risk Engine already scores **each customer** ("how risky is this one person/company?"). These four
features are the things it does *not* do yet.

## ⛔ Build now vs. defer — the strict rule

**Rule (Michael):** do not build anything that depends on another module until that module exists. Building a
shell ahead of its producer is wasted scaffolding. Applying that strictly:

| Feature | Build now? | Why |
|---|---|---|
| **§2 BWRA** (computed core) | ✅ **BUILD** | Aggregates `customer_risk_profiles`, which the Risk Engine already writes. No other module needed. (Its full *regulatory-complete* form waits on a human adding EU/national risk inputs — a data/human gap, not a module gap. The `channel` slice needs a small in-module scorer tweak, §2-a.) |
| **§6 drift / calibration / fairness** | ✅ **BUILD** | Runs on the scores we already produce. No other module. This is the piece easy to miss — it's independently buildable. |
| **§6 back-testing** | 🚫 **DEFER** | Needs real closed-case outcomes (confirmed SARs) — produced by **investigations + reporting**, not built. |
| **§3 supervisory export** | 🚫 **DEFER** | The valuable part is the full regulatory submission, owned by the **reporting** module (not built). The score-slice alone has little standalone value. |
| **§5 seven-category controls** | 🚫 **DEFER** | The real seven category scores come from the **Agent Ledger / ops-cockpit** (not built). Building the empty seven-slot shell now reproduces today's single number and adds zero value until a producer fills it. |

**So: 2 buildable now** — §2 BWRA (computed) and §6 drift/calibration/fairness. The other three (§3, §5, §6
back-testing) are **module-gated: do not start them until their producing module lands.** Each deferred item
below carries a **`DEFER UNTIL:`** banner naming its blocker.

## §2 · BWRA — "where is our whole bank most exposed to financial crime?"

**What it is (plainly).** BWRA = *Business-Wide Risk Assessment*. Today we score customers one at a time.
BWRA zooms out to the **whole bank**: a single, firm-level report that says "across our entire book of
customers, products, countries and channels, where is our biggest money-laundering exposure?" Think of the
per-customer score as a thermometer on one patient; BWRA is the hospital-wide health report.

**Why we need it.** The EU law (AMLR Article 10) *requires* every bank to produce and regularly review one.
It's the document the compliance team uses to decide policy, staffing, and how hard to screen — and the
regulator can ask to see it. Right now the suite has no such thing.

**What's hard (the honest part).** Two things:
1. **It's not just an average of customer scores.** You can't get a true business-wide picture by averaging
   — the law says it must *also* fold in things a single customer's score never sees: the **EU-wide and
   national risk assessments** that governments publish, plus the bank's product/channel mix and its own
   sanctions-evasion exposure. So part of it is *computed* (roll up our customer scores by segment/country/
   product) and part is *authored* (a human compliance officer adds the external inputs and signs it off).
2. **It's a governance record, not a live number.** A past decision "made under this year's BWRA" must stay
   reconstructable years later — so each published BWRA is frozen and dated, never edited in place.

**How we'd solve it.** A new table that stores each **published, dated** BWRA (computed rollup + the human's
narrative and sign-off), fed by a new job that (a) aggregates the current customer scores into an exposure
breakdown and (b) leaves room for the compliance officer to add the external inputs and publish. Read-only
in v1 — it reports exposure; it does not change individual customer scores.

**What I need you to decide.** *Where should this live?* — a brand-new `governance` folder in the data model
(cleaner long-term if we'll add more firm-level governance tables), **or** the existing `reporting` folder
(honest and simplest if BWRA is the only such table for now). One line of code either way; it's a
naming/boundary call, not a technical one. My lean: `governance`, but only if we expect siblings soon.

## §3 · Supervisory export — "hand the regulator the scores in their format"

> 🚫 **DEFER UNTIL: the reporting module exists.** The valuable deliverable is the full regulatory submission,
> which the reporting module owns. Do not build the score-slice ahead of it. (Plan kept for when reporting lands.)

**What it is.** A button/job that exports our risk scores (inherent / controls / residual) in the **exact
layout the regulator (AMLA) expects** to receive them.

**Why we need it.** The law (RSK-009) says supervisors can demand these figures in a standard shape. We
already compute and store all three numbers — we just don't yet emit them in the prescribed format.

**What's hard.** Almost nothing technical — the data exists. The only real question is **ownership**: the
risk module produces the *score* slice, but the broader regulatory submission (alerts, CDD completion, etc.)
belongs to the not-yet-built *reporting* module. We shouldn't build the whole submission here.

**How we'd solve it.** A small export job that formats the score columns we already have + a tiny lineage
record (so we can prove which scores were sent, when). Ship the score slice now; the reporting module
composes the full submission later.

**What I need you to decide.** Nothing blocking — just confirm you're happy the risk module owns only the
*score* slice and reporting owns the rest.

## §5 · Seven-category controls quality — "grade our defences properly, not with one number"

> 🚫 **DEFER UNTIL: the Agent Ledger / ops-cockpit produces the seven category scores.** Building the empty
> seven-slot table now just reproduces today's single number — zero new value until a producer fills it.
> (Plan kept for when that producer lands.)

**What it is.** Every residual risk score = inherent risk **minus how good our controls are**. Today "how
good our controls are" is a **single hand-set number** (e.g. 3.0 out of 4). The law's method (AMLA RTS
step 2) actually wants that number built from **seven graded categories**: governance, CDD policies,
transaction monitoring, SAR reporting, record-keeping, staff training, internal audit.

**Why we need it.** It's the difference between "our controls are a 3, trust me" and "here are the seven
things we assessed and here's the composite" — which is what a regulator expects and what makes the residual
score defensible.

**What's hard.** Not much, and it's mostly *later*: the seven real category scores are meant to be produced
by the governance layer / operations cockpit (the Agent Ledger side), which isn't built. So v1 is just
**making room** for seven categories without changing today's behaviour.

**How we'd solve it.** Add a small config table that can hold the seven category scores and roll them into
the one composite the scorer already uses. Ship it pre-filled to reproduce today's single baseline exactly;
the real per-category scores light up when the governance layer produces them — no code change then.

**What I need you to decide.** Nothing blocking. (A minor fork — which folder — is settled in the detail:
it stays next to the existing controls config.)

## §6 · Model governance & monitoring — "prove the risk model still works over time"

> ⚠️ **SPLIT.** ✅ Build now: **drift, calibration, fairness** (run on the scores we already produce — no other
> module). 🚫 **DEFER UNTIL** investigations + reporting produce real closed-case outcomes: **back-testing**
> (there's nothing to test the predictions against yet). The monitoring job ships with the back-test as a
> fail-loud no-op ("no outcomes yet") until then.

**What it is.** The ongoing checks a bank must run on any risk model: is the score **drifting**? Does it
still **predict real outcomes** (back-testing)? Is it **fair** (not unintentionally penalising a nationality
via geography)? And optionally: store *why* each score came out as it did (the factor contributions).

**Why we need it.** A regulator (and the EU AI Act) won't accept "we built a model once." These are standing
obligations before the engine is production-validated. Today `verify.py` checks the model is *internally
consistent*, not that it's *performing*.

**What's hard.** **Back-testing needs real outcomes** (closed cases / confirmed SARs) that don't exist yet —
so that piece waits, same gate as the learned-model work (§4). Drift, calibration and the fairness review,
though, only need the scores we *already* produce.

**How we solve it (native).** Databricks **Lakehouse Monitoring** does this out of the box — we point a
monitor at the score table and the platform computes drift, per-slice fairness, and calibration, with a
dashboard and alerts. We do NOT hand-write the statistics (CLAUDE.md rule 9). Back-testing's accuracy
metrics light up automatically once realized outcomes are wired as the monitor's label column.

**Decided:** persist per-score factor contributions? **No — deferred.** Contributions stay servable +
reconstructable from the pinned config; we add storage only if regulator "replay" becomes a real ask.

## The one decision that actually blocks building §2

Everything above is buildable; only **§2's home-schema choice** (`governance` vs `reporting`) needs your
call before that piece starts. The rest I can sequence and build on approval.

---

# PART 2 — Build spec (the detail)

> This is the detailed how — the "devil in the details" for when you greenlight the build. You don't need to
> read it to approve; Part 1 is the review surface.

This plan obeys the golden rules verbatim: a new table is a **contract edit** (`data_model/contracts/*.yaml`), never a hand-edited DDL; DDL/ERD regenerate via `python3 data_model/generate_ddl_erd_from_contracts.py`. It respects the generator's enforced invariants — one PK per table, resolvable FKs, `reference` may not carry `effective_from/to` (invariant B → use `reference_effective`), `event` tables must state a `Dedup key (…)` (invariant E), DECIMAL money-named columns need a `*_currency` neighbour (invariant D), and the rule-7 machine/human split (invariant A).

---

## 0. Cross-cutting decisions (read once, applied throughout)

**D0.0 — The generator run is a fail-loud GATE, not a closing step.** For **every** section, the FIRST execution step is: add the contract edits, run `python3 data_model/generate_ddl_erd_from_contracts.py`, and confirm **ZERO validation errors** — including the D0.4 name-set extension and its backward-compat audit landing in the PR — **before any notebook or job code is written.** The generator-source edits (D0.4 name-sets, `LAYERS`, `DOMAIN_COLORS`, the two hand-added `_current` views) are the highest-risk changes here; a clean regenerate is the checkpoint that de-risks them. No downstream code is authored against a contract that has not regenerated clean.

**D0.1 — New `governance` schema, or reuse `reference`/`audit`/`reporting`?**
Recommendation: **add one new schema, `governance`**, home for BWRA — **as an explicit user decision, not a settled fact.**
- The generator derives the CREATE-SCHEMA loop from `sorted({t["schema"] …})` (~line 362), so declaring `schema: governance` makes `CREATE SCHEMA IF NOT EXISTS governance` appear automatically — free, reversible (one line, one table pair in v1).
- `reference` = *methodology config the accelerator ships and the bank calibrates* (country lists, factor weights, seeded idempotently). A BWRA is **bank-authored output**, has no shippable default, and would muddy the `afc_data_model_seed_reference` "ship defaults" boundary.
- `audit` = append-only machine/agent traces. `governance` cleanly holds firm-level, human-in-the-loop, effective-dated artifacts.
- **Confirm with the user (real fork):** a net-new top-level schema vs. homing BWRA in the existing **`reporting`** (supervisory-facing) layer. The `governance` case rests partly on future governance tables (model-inventory / policy registers) that are not yet concrete; if that future story stays speculative, `reporting` is the honest home for a single v1 table pair. One reversible `CREATE SCHEMA` line either way — the choice is a boundary call, decided deliberately.
- **Not free — one line each, two DIFFERENT keys (verified):** `DOMAIN_COLORS` (L36-40) is keyed by **domain** (looked up via `c['domain']`/`t['domain']` at L884/908/951); `LAYERS` (L968+) is keyed by **schema** (`schema_of[t] == sch`). The contract sets `domain == schema == "governance"`, so adding the string `"governance"` to **both** works — but add it to `DOMAIN_COLORS` as the domain value and to `LAYERS` as the schema value. Without both, governance tables render grey and vanish from the layer-first landing map.
- **No special-casing check (verified):** the `_current` view block is hand-written per table with no schema-gated logic. A `reference_effective` table in `governance` behaves identically once its `_current` view line is hand-added (D0.2).

Design fork (honest): the seven-category **controls** table (§5) is a genuine toss-up between `reference` (it *is* the calibrated step-2 input the scorer pins) and `governance`. **Pick: controls stays in `reference`** (co-located with `controls_quality` it extends, keeps the scorer's config-loader home intact); **BWRA in `governance`** (subject to the user fork above). Reasoning in §5.

**D0.2 — `_current` views are hand-maintained in the generator.** The view block (~L464-600) is source code; each `reference_effective` table needs one hand-added `CREATE OR REPLACE VIEW …_current` line there. Called out per section. The generated `99_views.py` is never touched.

**D0.3 — Seeding.** `afc_data_model_seed_reference` ships defaults **only into `reference`**, only-if-empty (non-destructive). BWRA in `governance` is **not** seeded — it is computed + agent-drafted + human-ratified output from the `afc_risk_engine_bwra_*` jobs. No fake default BWRA.

**D0.4 — Generator name-set extension (make the rule-7 split *enforced*, not just disciplined).** Invariant A fires only when a table carries a column from **both** fixed literal name-sets — `MACHINE_OUTPUT_COLUMNS = {match_score, match_status, match_method, matched_name, screening_verdict, model_score, risk_score, auto_cleared}` and `HUMAN_DISPOSITION_COLUMNS = {reviewed_by, review_decision, review_date, review_notes, whitelist_justification, cleared_by, approved_by, disposition_outcome}`. BWRA's `overall_*` scores and `published_by` sign-off are in **neither** set, so a *fused* BWRA table would pass validation silently.
- **Why the existing naming trick can't be reused:** `customer_risk_profiles` passes only because it is machine-only (it names its machine column `risk_score`, in the set, and carries no human column — invariant A never fires there). BWRA has **three distinct machine scores** (inherent / controls / residual) and cannot overload the single `risk_score` name onto all three. That is the concrete reason this plan **edits the generator** (framework code, "rarely edited") rather than naming into the existing set.
- **Extension:** add `overall_inherent`, `overall_controls_quality`, `overall_residual` to `MACHINE_OUTPUT_COLUMNS`; add `published_by` to `HUMAN_DISPOSITION_COLUMNS`.
- **Backward-compat sweep (mandatory before shipping the edit):** extending a global enforced set is a retrofit landmine — audit it. Verified safe: the three `reference_effective` tables already carrying `published_by` — `risk_factor_versions` (06_reference.yaml:37), `controls_quality` (:76), `policies` (:118) — carry **no** `MACHINE_OUTPUT_COLUMNS` column, so invariant A does not retro-fire. The `overall_*` names are new to the repo. State this audit in the PR.

---

## §2. BWRA — Business-Wide Risk Assessment (RSK-001, P0)

### What it is + why
The firm-wide, documented, regularly-reviewed assessment of the ML/TF risk **the institution itself faces** across its whole book. Where `customer_risk_profiles` answers "how risky is *this customer*", BWRA answers "where is *our business* most exposed" — the input compliance uses to set policy, staffing, control intensity.

**The statutory anchor is AMLR (EU) 2024/1624 Art. 10, which has two limbs the plan must both honour:**
- **Art. 10(2)** — the four inherent risk-factor categories (**customer, product/service/transaction, delivery channel, geography**), which PRD §13.3 enumerates.
- **Art. 10(1)** — the assessment must ALSO cover **the risk of non-implementation and evasion of targeted financial sanctions (TFS), and proliferation-financing (PF) risk.** PRD §13.3 enumerates only the Art. 10(2) categories, so a four-category rollup is faithful to §13.3 — but §13.3 is not the whole of Art. 10. TFS-evasion/PF is a named statutory limb and is carried explicitly below.

AMLD6 (Dir. EU 2024/1640) Arts. 7-8 name the **Union and National risk assessments** as inputs the per-customer engine never sees.

**Missing today:** no table. Not a `GROUP BY` — a governance artifact with its own methodology, review cadence, documentation obligation, blending a **computed** rollup with **authored** narrative + external RA inputs.

### Resolving the roadmap's five open questions

| Open question | Recommendation | Why |
|---|---|---|
| **Home schema** | **`governance`** (new), as an explicit user fork vs. `reporting` | D0.1: bank-authored output, not shipped config, not machine trace — but the future-governance justification is not yet concrete, so the user decides. |
| **Computed vs authored** | **Both, split across two tables by rule-7 principle** | An as-computed exposure rollup and an effective-dated human publication are two events by two actors. Fusing them means UPDATE-on-approve, destroying the as-computed record Art. 10 auditability needs. Enforced via the D0.4 generator edit. |
| **Cadence + trigger** | **Periodic (annual mandatory, quarterly recommended) + event-driven (material book change)** | Art. 10 expects regular review + update on material change. A `trigger_type` enum, not a scheduler assumption. |
| **Feed back into per-customer scoring?** | **v1 read-only. No feedback loop.** | A BWRA→country-tier loop is a methodology change with circularity risk. v1 is a reporting/governance sink; the loop is a later, separately-validated call. |
| **Group aggregation (RSK-008, P1)** | **`scope` (`entity`\|`group`) on both tables now; a bridge child event table when it lands (not a self-FK)** | See the RSK-008 note below — the correct group→entities linkage on an append-only table is a membership bridge. Ship the `scope` columns now (schema is expensive to retrofit); build the bridge at P1. |

### What the computed rollup can and cannot say (regulatory faithfulness — stated ONCE)

An Art. 10 BWRA reflects all four Art. 10(2) categories plus the Art. 10(1) TFS/PF limb. This plan computes an **exposure rollup over the customer book** and pins it as immutable machine output. The single load-bearing limit, stated once and pointed to elsewhere:

> **`exposure_by_customer` and `exposure_by_geography` are faithful book proxies** for their categories (the firm's geographic footprint *is* where its customers are; segment+PEP roll into the customer category). **`exposure_by_product` and `exposure_by_channel` are customer-book-derived exposure, NOT the firm's product/service and delivery-channel INVENTORY risk** — Art. 10 means the risk of what the firm *offers* and the channels it *operates*, weighted by volume/notional, not the headcount-weighted distribution of what current customers hold (a product no customer holds yet contributes zero). The computed rollup captures the customer-book slice; **the inventory-level assessment is the authored narrative's job** (Table 2, mandatory). The BWRA-of-record is the computed rollup PLUS the authored inventory + TFS/PF assessment; neither alone is the Art. 10 artifact. Columns are named/commented so no reader mistakes a GROUP-BY for the statutory category. `verify.py` cannot check narrative content; the obligation lives in the Table-2 column comments.

**TFS-evasion / PF (Art. 10(1)).** Carried two ways: (1) the authored `narrative` MUST assess TFS non-implementation/evasion and PF exposure (parallel to the inventory obligation); (2) an optional `exposure_by_sanctions_pf VARIANT` key on Table 1 for any book-derivable sanctions/PF exposure signal (cheap — VARIANT is extensible; populated where a signal exists, absent otherwise, never fabricated).

**The channel decomposability gap (contract edit to `01_customers.yaml`).** `channel` is a live `risk_category_weights` category feeding the composite `inherent_risk`, but `customer_risk_profiles` has **no `channel_scored` snapshot column** (verified — it snapshots `segment_scored`, `nationalities_scored`, `country_of_residence_scored`, `product_risk_scored`, `pep_status_scored`, not channel). So even the *book-derived* channel slice cannot be recovered from history. Fix: add one **nullable** `channel_scored STRING` to `customer_risk_profiles` (already computed at score time — this snapshots it, like its five siblings). Nullable + additive → the reconcile ADD path handles it on a populated `event` table with no NOT-NULL-on-populated hazard. Until the scorer backfills it going forward, `exposure_by_channel` is populated only for rows carrying `channel_scored`; **`bwra_assessments.channel_decomposable BOOLEAN` is false when the aggregated population predates the snapshot** — a fail-loud marker, never a fabricated channel distribution.
- **Scoped as its own work item (§2-a):** persisting `channel_scored` edits the already-built, sensitive scorer **write/persist path** (`risk_engine/scorers/deterministic.py` + `persist.py`), not just new BWRA notebooks. Own test/verify surface; the actual gate on `channel_decomposable` flipping true. Ships independently.

### The contract change

New file `data_model/contracts/08_governance.yaml` (`domain: governance`, `schema: governance`, `owner: risk_engine`). Two tables (rule-7 split).

**Table 1 — `bwra_assessments`** (computed exposure snapshot). `kind: event` (append-only; a re-compute is a new row). Writer `risk_engine`, readers `[reporting, monitoring]`. Description states `Dedup key (scope, scope_entity_id, computed_at)`.

- `bwra_assessment_id STRING pk` (ULID)
- `scope STRING not_null enum: [entity, group]`; `scope_entity_id STRING not_null` (opaque identity string, same pattern as `cdd_records.reviewer` — "no users table in the accelerator"; a fixed sentinel, e.g. `"GROUP"`, for group scope)
- `overall_inherent DECIMAL(3,2) not_null`, `overall_controls_quality DECIMAL(3,2) not_null`, `overall_residual DECIMAL(3,2) not_null` (1.00-4.00, per-customer scale)
- `overall_classification STRING not_null enum: [low, medium, substantial, high]`
- `classification_distribution VARIANT not_null` — counts + % per tier (the tier distribution; §3's export-of-record grain)
- `customers_assessed BIGINT not_null`, `customers_unscored BIGINT not_null` (book coverage — an unscored tail is surfaced, not hidden), `score_completeness DECIMAL(4,3)`
- `channel_decomposable BOOLEAN not_null` (see channel gap above)
- **`methodology_homogeneous BOOLEAN not_null`** — the version-heterogeneity marker (analogous to `channel_decomposable`): `false` when the aggregated champion rows span more than one `risk_factors_version` or `risk_category_weights_version` at `input_as_of`. Fail-loud honesty on the reproducibility of a heterogeneous aggregate (see recipe pins).
- **Dimension breakdown as `VARIANT`:** `exposure_by_customer`, `exposure_by_geography` (faithful book proxies); `exposure_by_product`, `exposure_by_channel` (customer-book-derived; NOT firm-inventory — see faithfulness limit above; column comments say so verbatim); optional `exposure_by_sanctions_pf` (Art. 10(1), populated where derivable). VARIANT precedent: `documents.parsed_fields`. Fork: a normalized `bwra_dimension_exposures` child is cleaner for BI `GROUP BY`. **Pick: VARIANT for v1** (§3 serializes it directly); promote to a child table only if a dashboard needs it. Reversible.
- **Population-boundary pin (rule 6):** `input_as_of TIMESTAMP not_null` — the max `scored_at` boundary of the champion rows aggregated. **This documents the population, not the figure.** The authoritative immutable figure a supervisor was shown is the stored snapshot on this event row itself; any later reconstruction is an *as-of query* against append-only `customer_risk_profiles` (`latest champion per customer where scored_at <= input_as_of`). Re-running against a changed book yields a *different* row; the exact figure already sent stays reconstructable.
- **Recipe pins (rule 6) — with correct, non-overstated semantics:**
  - `risk_factors_version STRING fk: risk_factor_versions.risk_factors_version`, `risk_category_weights_version STRING fk: risk_category_weights.risk_category_weights_version` — these are **the compute-time reference methodology, NOT a claim that the aggregated population is homogeneous.** Because `customer_risk_profiles` is append-only with per-row version pins, the champion rows aggregated at `input_as_of` may span MULTIPLE methodology versions. The true per-customer version mix is recovered by the as-of query against `customer_risk_profiles` (which carries the exact per-row pins); `methodology_homogeneous=false` flags when the aggregate is mixed. Column comments state this verbatim — no reader should read the single pin as "every customer was scored under this version."
  - `controls_quality_version STRING fk: controls_quality.controls_quality_version` — **a genuinely single, authoritative firm-level pin** (unlike the two above). Controls quality is a firm-wide property set at compute time, not a per-customer recipe element; one version applies to the whole aggregate. The §5 seven categories are children keyed by this version, so the single axis already recovers them.
- `trigger_type STRING not_null enum: [scheduled_annual, scheduled_quarterly, material_change, manual]`
- `computed_by STRING` (the job/SP — **not** a human sign-off), `rescore_reason STRING`, `computed_at TIMESTAMP not_null`

No human column — invariant-A clean.

**Table 2 — `bwra_publications`** (authored, effective-dated governance record). `kind: reference_effective` (published, effective-dated, superseded as a whole — rule 8). Writer `risk_engine` (the publish job; `ALLOWED_WRITERS` has no separate governance token). Readers `[reporting, kyc, screening, monitoring]`.

- `bwra_version STRING pk` (e.g. `2026-annual-v1`)
- `bwra_assessment_id STRING fk: bwra_assessments.bwra_assessment_id not_null` — pins the exact snapshot this ratifies (rule 6; the rule-7-compliant human→machine link)
- **`scope STRING not_null enum: [entity, group]`, `scope_entity_id STRING not_null`** — **denormalized from Table 1** so the effective window and "one current per scope" invariant are self-contained here. Load-bearing: the RSK-008 group path means an entity publication and a group publication coexist as two concurrent `effective_to IS NULL` rows; the supersede MUST partition by `scope`/`scope_entity_id` on this table, or it corrupts the other scope's current row. A governance table's supersede key must sit on the table being superseded.
- `assessment_date DATE not_null`, `next_review_date DATE not_null` — Art. 10 "regularly reviewed and updated": a supervisor sees whether the firm-wide assessment is current or **overdue** (an overdue review is itself a breach). Same overdue-marker pattern as `cdd_records.next_review_date`.
- `narrative STRING` — the authored methodology narrative. **Must record: (a)** per-finding incorporation of the Union/National RA(s); **(b)** the inventory-level product/service + delivery-channel assessment the computed rollup cannot capture; **(c)** the Art. 10(1) TFS-non-implementation/evasion + PF assessment. (Single canonical statement of the rollup limit is in the faithfulness section above; this comment carries the obligation into the contract.)
- **Union/National RA inputs (AMLD6 Arts. 7-8).** `union_ra_reference STRING`, `union_ra_version STRING`, `national_ra_reference STRING`, `national_ra_version STRING`. On the authored publication, not Table 1: "taking into account" a national RA is an MLRO governance judgment, not a machine output. Free strings, advisory rule-6 pin (no RA table modelled yet). **`national_ra_reference` is a single string in v1 but the committed fast-follow RA-reference table MUST be many-RAs-per-BWRA** — a group operating across several Member States (exactly the RSK-008 scope this plan ships) must take multiple national RAs into account; the enforced-FK upgrade is a bridge (`bwra_national_ra` child), not a single FK. Flagged in the roadmap fold-in so the schema is not retrofitted.
- `methodology_reference STRING`, `published_by STRING` (the MLRO sign-off — the human-disposition column mandating the split; added to `HUMAN_DISPOSITION_COLUMNS` per D0.4)
- `effective_from TIMESTAMP not_null`, `effective_to TIMESTAMP` (NULL = current)

**Draft/approved lifecycle — resolved as a fork.** Options: (a) reference_effective with a persisted `draft` row, (b) distinct draft version, (c) `event` mirroring `case_dispositions`. **Pick: reference_effective, approved-only inserts — no draft row ever persisted**, mirroring `case_dispositions` discipline. Authoring/draft narrative lives transiently in the publish job before the INSERT.
- **Over (a):** a persisted draft with `effective_to NULL` would look "current" under the repo's standard `effective_to IS NULL` test, needing a custom view filter — quietly breaking the convention every other table follows. Approved-only inserts keep `effective_to IS NULL` = current with **zero** custom filter.
- **Over the `event` precedent (c):** the `effective_from/to` + `next_review_date` window is exactly the Art. 10 "current or overdue" surface, served by the standard `v_*_current` pattern — the one thing `event` doesn't give.
- **Fail-closed:** because no unapproved row is ever inserted, nothing unapproved can go effective — the gate is structural, not a filter. No `approval_status` column (dropped).

**Generator edit:** the D0.4 name-set extension makes invariant A reject any future collapse of Tables 1+2.

**View (D0.2):**
```sql
CREATE OR REPLACE VIEW {catalog}.governance.v_bwra_current AS
SELECT * FROM {catalog}.governance.bwra_publications
WHERE effective_to IS NULL;
```
Standard convention preserved (no approval filter) because only approved rows exist.

### RSK-008 group aggregation — correct shape for the P1 build
A group BWRA is a weighted aggregate of many entity BWRAs — one-group→many-entities. A single self-FK cannot back-link entity rows written before a later group row on an append-only table. The correct shape when RSK-008 lands is a **bridge/membership child event table** — `bwra_group_membership (membership_id pk, group_bwra_assessment_id fk, entity_bwra_assessment_id fk, computed_at)`. **v1 ships only the `scope` columns** on both tables; the bridge is a P1 contract addition. No self-FK now.

### Controls dimension sources from §5
The BWRA's step-2 controls dimension **is** the firm's seven-category controls assessment (§5) — controls effectiveness is a firm-wide property. **Primary path: `overall_controls_quality` sources from the §5 seven-category composite under the pinned `controls_quality_version`.** Fallback (before §5, or v1's single 3.00 baseline): book-weighted aggregate of per-customer `controls_quality`, degenerate in v1 (all 3.00) — same number, honest provenance. One version pin serves both.

### Infrastructure (co-located per-module pattern)
Notebooks in `modules/risk_engine/notebooks/`, job YAML in `modules/risk_engine/resources/`.
- `risk_engine/bwra/aggregate.py` — **reads champion-latest rows directly from append-only `customer_risk_profiles`** (`ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY scored_at DESC, risk_profile_id DESC)`, `scoring_role = 'champion'`, `scored_at <= input_as_of`), because the `overall_inherent`/`overall_controls_quality`/`*_scored` snapshot columns it aggregates **do NOT exist on `v_customers_current`** (verified: that view exposes only `risk_score, risk_classification, scored_at`). There is no `v_customer_risk_current` view. Reads `v_country_risk_current` for country tiers (+ §5 composite when present). Computes the `overall_*` triple, `classification_distribution`, `input_as_of`, the VARIANT breakdowns, `channel_decomposable`, `methodology_homogeneous`. Named SELECTs, no `SELECT *`. Fail-closed: zero scored customers, or unpinnable methodology version → raise.
- `notebooks/bwra_compute.py` — driver: calls `aggregate`, appends one `bwra_assessments` row. Idempotent on the dedup key.
- **Publication — BUILT as an agent-assembled draft + human MLRO ratify** (the PRD's agent-assembles /
  human-approves pattern, e.g. SAR RPT-003), native-first (CLAUDE.md rule 9): a batch `ai_query` job, not
  a serving endpoint. Two stages:
  - **`bwra/narrative.py` + `notebooks/bwra_draft.py`** (`afc_risk_engine_bwra_draft`): `ai_query`
    (`databricks-claude-sonnet-4-5`, `responseFormat` structured) drafts the narrative from ONLY the
    computed snapshot, and writes it to the append-only **`audit.bwra_narrative_drafts`** trace — NOT
    `bwra_publications`. The Art. 10 sections the book cannot ground (Union/National RA incorporation,
    inventory-level product/channel risk, TFS/PF) are returned in `flagged_gaps`, never fabricated
    (`narrative.UNGROUNDABLE_SECTIONS`; the same fail-loud honesty the aggregate markers enforce).
    Fail-closed on no snapshot and on an empty/errored model response. NOTE: `ai_query` requires exactly
    ONE top-level `responseFormat` field (schema wraps both payload fields in a `draft` struct) and
    returns a JSON **string** (parsed in the notebook).
  - **`bwra/publish.py` + `notebooks/bwra_ratify.py`** (`afc_risk_engine_bwra_ratify`): the human MLRO
    gate. Reads a reviewed `draft_id`, and `ratify()` does the approved-only supersede+insert into
    `bwra_publications` — **close the prior current publication for that scope/scope_entity_id
    (`effective_to = now`) and insert the ratified row**, partitioned by scope, fail-closed if the pinned
    assessment id is a phantom. `bwra_publications` stays structurally approved-only: **no draft row ever
    lands there** (the agent draft lives in `audit`), so the rule-7 gate is structural, not disciplinary.
    Run MANUALLY per publication — deliberately not a downstream task of the draft job.
- **§2-a — scorer write-path change (its own item):** extend `deterministic.py`/`persist.py` to snapshot `channel_scored` on every future score. Separate test/verify surface; gates `channel_decomposable` flipping true.
- **DAB jobs (`risk_engine_bwra_job.yml`):** `afc_risk_engine_bwra_compute` (compute), `afc_risk_engine_bwra_draft` (agent), `afc_risk_engine_bwra_ratify` (MLRO); serverless `client: "5"`, wheels matching the batch job. Compute runs after `afc_risk_engine_batch`; no default schedule; parameterized `trigger_type` / `model_endpoint`.
- **Grants (no ad-hoc resources — lands in `setup.py`):** the new `governance` schema needs `USE SCHEMA` + `SELECT` for the declared readers (Table 1: `reporting`, `monitoring`; Table 2: `reporting`, `kyc`, `screening`, `monitoring`) and `CREATE`/`MODIFY` for the `risk_engine` writer, plus the app/job-SP grant block gains the governance-schema grants (mirroring the existing per-schema app-SP block).

Minimal + reversible: three notebooks (compute / draft / ratify) + one job file + one scoped scorer edit,
existing serverless env, native `ai_query` (no serving endpoint to stand up or maintain).

### Verify / tests
Add to `verify.py`, guarded to no-op when no BWRA exists yet:
- `overall_*` in `[1.00, 4.00]`; `overall_classification` consistent with `overall_residual` bands.
- Every `audit.bwra_narrative_drafts.bwra_assessment_id` resolves (the agent drafted a real snapshot).
- Every `bwra_publications.bwra_assessment_id` and every recipe pin resolves.
- **At most one** current publication per `scope`/`scope_entity_id` (partition on the denormalized keys).
- `bwra_assessments` append-only (row count monotonic on dedup key across re-runs).
- Fail-closed: `bwra_compute` on an empty book raises (unit test).
- `channel_decomposable=false` ⇒ `exposure_by_channel` is the explicit marker; `methodology_homogeneous=false` correctly set when the aggregated population spans versions (unit test on a mixed set) — never a fabricated distribution or a false homogeneity claim.

Unit tests (`tests/test_bwra_aggregate.py`): known score set → known `overall_*` + breakdowns + `classification_distribution`; empty-book raise; the channel-marker path; the mixed-version → `methodology_homogeneous=false` path.

### Effort / dependencies / sequencing
**Effort: L** (BWRA notebooks + job + contract) **+ S for §2-a** (scorer write-path). Depends on §1 (built). Independent of §3/§5/§6, but §3's firm slice reads BWRA (land §2 first); the controls dimension is sharper once §5 lands. RSK-008 ships as `scope` columns now, bridge at P1.

### Uncertainty flagged
- **External RA inputs** — v1 stores references/versions, not RA content. Ingesting/diffing RA content is a separate workstream; the enforced-FK, **many-RAs-per-BWRA** RA-reference table is a committed roadmap fast-follow.
- **VARIANT vs child dimension table** — reversible; VARIANT for v1.
- **Book-rollup weighting** (book-weighted mean vs exposure-/tail-weighted) — a compliance-owned methodology call; v1 ships the mean + the VARIANT tail; becomes pinned config (`bwra_methodology` reference row) if the bank tunes it. Fast-follow.
- **Firm-level residual FORMULA and the four-tier CLASSIFICATION bands are BOTH v1 customer-scale borrows, not RTS-prescribed for a BWRA.** v1 applies the per-customer RTS step-3 formula (`residual = inherent if controls ≥ inherent, else (inherent+controls)/2`) AND the PRD §13.4 four tiers (<1.75 / 1.75-2.49 / 2.50-3.24 / ≥3.25) — designed for customer/residual risk — to a firm-wide aggregate. Both are defensible v1 methodology assumptions, flagged as such; `verify.py` asserts band-consistency only as the v1 default, not settled law.

---

## §3. Supervisory data export (RSK-009, P0)

### What it is + why
Export inherent / controls / residual scores in **AMLA RTS format** for the supervisor (PRD RSK-009 requires all three components in RTS format; overlaps RPT-032). **Serialization, not new scoring.** Missing today: DEFERRED, format unbuilt.

### Ownership + grain (regulatory: data minimization)
AMLA supervisory reporting on the *risk assessment* is **predominantly aggregate/distributional** — a per-customer risk-score transmission is a GDPR data-minimization risk. So:
- **The export-of-record is composed from `bwra_assessments` (§2) and serializes the full RTS triple — `overall_inherent`, `overall_controls_quality`, `overall_residual` — TOGETHER with the `classification_distribution`.** So it is literally RSK-009-shaped (all three components in RTS format), not just a residual-tier histogram. No second export grain is pre-modelled into the contract — the components already live on the BWRA event row. (The GDPR rationale for suppressing the per-customer dump is sound; the per-customer detail is internal lineage only, below.)
- **The per-customer slice is INTERNAL lineage/audit only, never transmitted.** It records which exact score fed a submission period, for reproducibility. Named `risk_score_export_lineage`.
- **Ownership:** Risk Engine writes the lineage table; the reporting module composes the submission (integrate through tables, not calls) and records it in the existing `reporting.regulatory_submissions` (`submission_type: supervisory_export`, `regulator: amla`).

### The contract change
New table **`reporting.risk_score_export_lineage`** in `07_reporting.yaml`, `writer: risk_engine`, `readers: [reporting]`. `kind: event`. Description states `Dedup key (export_batch_id, customer_id)` and **"INTERNAL lineage/audit — per-customer rows are NEVER transmitted to a supervisor; reporting submits the inherent/controls/residual triple + classification distribution from bwra_assessments."**

- `risk_export_id STRING pk` (ULID)
- `export_batch_id STRING not_null` (one submission period)
- `customer_id STRING fk: customers.customer_id not_null`
- `source_risk_profile_id STRING fk: customer_risk_profiles.risk_profile_id not_null` — pins the exact score row (rule 6)
- `inherent_risk DECIMAL(3,2) not_null`, `controls_quality DECIMAL(3,2) not_null`, `residual_risk DECIMAL(3,2) not_null`, `risk_classification STRING not_null enum: [low, medium, substantial, high]` — the RTS three-step slice, denormalized from the pinned score (immutable as-of-record)
- `export_status STRING not_null enum: [exported, excluded_unscored]` — a customer with **no champion score** appears as an explicit `excluded_unscored` marker (fail-loud coverage)
- `rts_format_version STRING not_null` (pin the layout era)
- `exported_at TIMESTAMP not_null`

No `_current` view (`event` table).

### Infrastructure
- `risk_engine/export/rts_slice.py` — pure builder over champion-latest `customer_risk_profiles`; emits `excluded_unscored` rows for current customers with no champion score; stamps `rts_format_version`. No `SELECT *`.
- `notebooks/export_supervisory.py` — appends rows for a new `export_batch_id`. Idempotent on dedup key.
- **Job:** standalone `afc_risk_engine_export` (`risk_engine_export_job.yml`), gated behind `verify` (never export an unverified book — fail-closed). Standalone because supervisory-period cadence ≠ scoring cadence. Reversible.

### Verify / tests
- Every `source_risk_profile_id` resolves; the three exported components **equal** the pinned source (no transcription drift).
- `rts_format_version` non-null on every row.
- Every current customer appears exactly once per `export_batch_id` — `exported` or `excluded_unscored` (completeness incl. the unscored tail).
- Unit test `test_rts_slice.py`: known score → known slice; unscored → `excluded_unscored`; format-version stamping.

### Effort / dependencies / sequencing
**Effort: S.** Depends on §1 (the lineage slice). The distribution/triple export-of-record depends on §2 but adds **no** new table — it's a reporting-side serialization. Ship the lineage table first; wire the distribution submission once §2 lands.

### Uncertainty flagged
- **Concrete AMLA RTS layout** is unpinned in the repo. v1 models the pinnable `rts_format_version`; exact field names/serialization are a reporting deliverable finalized when AMLA publishes the template. Do not fabricate a format, and do not pre-model a speculative second export grain.

---

## §5. Seven-category controls-quality assessment (AMLA RTS step 2)

### What it is + why
v1 ships controls as a **single versioned baseline** (`reference.controls_quality`, default 3.00). The full model is **seven categories** — **internal governance, CDD policies, transaction monitoring, STR/SAR reporting, record-keeping, staff training, internal audit** → composite. (Source: the seven names come from the roadmap and `risk_engine.md:42`, matched 1:1 here; PRD §13.2 states only "1.00-4.00 scale across seven categories" and does not name them — do not cite §13.2 as naming them.) PRD routes *production* through the Agent Ledger / ops cockpit; this workstream builds the **risk-module consumption + the config contract**.

### Home schema (the fork) — **extend `reference`**
The controls value *is* the step-2 input the residual formula consumes and every score pins; it belongs with the methodology config the scorer loads via `reference_config.load_config`. Moving it to `governance` would sever the pin's home from the config loader for no benefit.

**New table `reference.controls_quality_categories`**, `kind: reference` (plain child of the effective-dated header — same pattern as `risk_factors` under `risk_factor_versions`; validity inherited, so it must **not** carry `effective_from/to` — invariant B). Writer `platform`, readers `[risk_engine]`. Description states `Dedup key (controls_quality_version, control_category)`.

- `controls_category_id STRING pk` (ULID)
- `controls_quality_version STRING fk: controls_quality.controls_quality_version not_null` (inherits the header's effective window; `customer_risk_profiles.controls_quality_version` **already exists** — no change to the score table)
- `control_category STRING not_null enum: [internal_governance, cdd_policies, transaction_monitoring, str_sar_reporting, record_keeping, staff_training, internal_audit]`
- `category_score DECIMAL(3,2) not_null` (1.00-4.00)
- `category_weight DECIMAL(5,4) not_null` (contribution to the composite; mirrors `risk_factors.factor_weight`)
- `assessment_basis STRING` (audit-trail note)

Invariant-A clean. The ledger's per-category machine-output vs. human-review split is governed by rule-7 in the ledger's own tables — out of scope here; this is the calibrated config the risk module consumes.

**Backward-compat:** `controls_quality.controls_quality_score` stays the composite. v1's single baseline is the degenerate case (seven equal, or categories empty → scorer uses the header composite). No change to `customer_risk_profiles`.

**View (D0.2):**
```sql
CREATE OR REPLACE VIEW {catalog}.reference.v_controls_quality_categories_current AS
SELECT c.* FROM {catalog}.reference.controls_quality_categories c
JOIN {catalog}.reference.controls_quality h ON h.controls_quality_version = c.controls_quality_version
WHERE h.effective_to IS NULL;
```

### Infrastructure
- **Config side:** `afc_data_model_seed_reference` ships default seven rows (all 3.00, equal weight → composite 3.00) only-if-empty. A seed edit, no new job.
- **Scorer side:** extend `risk_engine/reference_config.py::load_config` to load the seven and verify the composite reconciles to the header (fail-closed on mismatch). `scoring_formula.py` residual math unchanged (takes a scalar).
- **Ledger side (out of scope, named):** the Agent Ledger produces real (non-default) versions — a separate module's workstream (PRD §13.2). The cross-module seam.

### Verify / tests
- Where categories exist for a version, the weighted composite **reconciles** to `controls_quality.controls_quality_score` (within tolerance) — fail-loud on drift.
- **Exactly seven** categories present when the breakdown is used — some-but-not-all seven is a **config error → fail loud**, never a silent renormalize over a subset.
- Each `category_score` in `[1.00, 4.00]`; weights sum to 1.00.
- Unit test: seven + weights → known composite; empty-breakdown fallback to the header baseline; partial-breakdown raises.

### Effort / dependencies / sequencing
**Effort: S/M.** The risk half (contract + seed + one `load_config` change, residual math unchanged) is self-contained and shippable now. Ledger-produced real scores gated on the ops-cockpit workstream.

### Uncertainty flagged
- **Category weighting** — a compliance-owned methodology call; v1 ships equal weights, configurable.
- **Who writes real versions** — the Agent Ledger, per PRD; that module's write path is outside this plan.

---

## §6. Model governance & monitoring — BUILT ON NATIVE LAKEHOUSE MONITORING

### What it is + why
Deploy-time obligations before production validation (named in `risk_engine.md`): **drift**,
**calibration**, **fairness/disparate-impact**, back-test. `verify.py` checks internal *consistency*,
not model *performance* — this is the gap.

**Regulatory framing (EU-first).** An AML risk-scoring model is plausibly a **high-risk AI system under
the EU AI Act** (PRD §12 line 730): §6 maps to **Art. 9 (risk mgmt), Art. 10 (data governance), Art. 15
(accuracy/robustness)**. Independent model-validation sign-off (**SR 11-7**, **ECB-TRIM**) is the
organizational process these metrics *feed*, not something modelled here.

### How it's built — native, not hand-rolled (CLAUDE.md golden rule 9)
Databricks **Lakehouse Monitoring** computes every §6 metric natively; we do NOT reimplement PSI/ECE/
disparate-impact in Python. An **InferenceLog** monitor on `gold.customer_risk_profiles`
(`scored_at` = timestamp, `risk_classification` = prediction, `scoring_model_version` = model id)
produces, on each refresh:
- **Drift** — PSI, KS, Jensen-Shannon, χ², L-∞ on the residual score + inputs across time windows
  (native; the same PSI thresholds we would have coded).
- **Fairness / disparate-impact** — per-slice metrics via **`slicing_exprs`** on
  `country_of_residence_scored` / `segment_scored` / `pep_status_scored` (native predictive-parity /
  statistical-parity family). Geography is a legitimate factor but a nationality proxy — MONITORED via
  slices, never a scoring input; **nationality stays excluded from scoring**.
- **Calibration / classification performance** — accuracy / precision / ROC-AUC / **log-loss**, which
  the platform computes **only when a `label_col` has realized outcomes** — the exact native
  equivalent of the deferred back-test gate (no fabricated metric when outcomes are absent). v1 omits
  `label_col` (no realized outcomes yet); wire it to a labelled column once
  `v_risk_training_labels` is populated by investigations + reporting.

The monitor writes its own `<table>_profile_metrics` + `<table>_drift_metrics` Delta tables into the
`audit` schema and auto-generates a dashboard; native **alerts** replace a hand-rolled breach→red job.

### No contract table
`audit.risk_model_monitoring` is **NOT** a contract table — the native metric tables ARE the record
(a governed `05_audit.yaml` comment points here). **§6a persisted factor contributions: DEFERRED** —
servable + reconstructable-from-pins is sufficient until regulator replay is actually demanded (no
`risk_factor_contributions` table). Both decisions follow "don't build what the platform ships / what
isn't needed yet."

### Infrastructure
- `notebooks/setup_monitor.py` — idempotently creates the InferenceLog monitor via the Databricks SDK
  (`w.quality_monitors`), output schema `audit`, the three fairness slices. No hand-rolled metric code.
- **Job `afc_risk_engine_monitor`** (`risk_engine_monitor_job.yml`, serverless `client: "5"`) — ensures
  the monitor exists; refreshes are scheduled natively on the monitor. Runs after `afc_risk_engine_batch`
  (scores to profile) + `afc_data_model_setup` (audit schema).
- **Grant:** the `audit` schema is already `account users`-readable (KYC setup); the native metric
  tables land there and inherit it.

### Verify / tests
No custom-metric unit tests (the platform owns the math). `verify.py` is unchanged for §6 — model
*performance* is the monitor's job, not verify's *consistency* checks. Operational check: after the
first refresh, `audit.customer_risk_profiles_drift_metrics` is populated and the dashboard renders.

### Effort / dependencies / sequencing
**Effort: S** (one setup notebook + one job; the platform does the compute). Independent of §2/§3/§5.
Calibration/accuracy light up when `v_risk_training_labels` is non-empty — no code change, just add
`label_col` to the monitor.

### Uncertainty flagged
- **Alert thresholds** — configured on the native monitor (risk-appetite calls the model-validation
  function owns); Databricks ships PSI guidance (<0.1 none / <0.2 moderate / ≥0.2 significant).
- **`label_col` wiring** — deferred until realized outcomes exist; a one-line monitor update, not new code.

---

## Consolidated view

| § | New/changed tables | Schema | Kind | New job(s) | Generator touchpoint | Effort | Gated on |
|---|---|---|---|---|---|---|---|
| §2 | `bwra_assessments`, `bwra_publications` (+`audit.bwra_narrative_drafts` agent trace); +`channel_scored` on `customer_risk_profiles` (§2-a scorer write-path) | `governance` (new) | event, reference_effective; (nullable ADD) | `afc_risk_engine_bwra_compute` / `_draft` / `_ratify` | dedup key stated; 1 `_current` view; ext. MACHINE(×3)/HUMAN name-sets; add `governance` to LAYERS (schema key) + DOMAIN_COLORS (domain key); governance-schema grants in setup.py | **L** (+S §2-a) | §1 |
| §3 | `risk_score_export_lineage` | `reporting` | event | `afc_risk_engine_export` | dedup key stated; no money-hint names | **S** | §1; triple+distribution submission needs §2 (no new table) |
| §5 | `controls_quality_categories` | `reference` | reference | seed edit (no new job) | dedup key stated; 1 `_current` view; no `effective_*` (invariant B) | **S/M** | ledger for *real* scores |
| §6 | NONE — native Lakehouse Monitoring (InferenceLog monitor on `customer_risk_profiles`; metrics land in `audit` as `_profile_metrics`/`_drift_metrics`) | `audit` (native tables) | n/a (platform) | `afc_risk_engine_monitor` (`setup_monitor.py`) | none — no contract table (rule 9); §6a factor-contributions deferred | **S** | calibration/back-test need `label_col` outcomes |

**Suggested build order:** §5 config half (self-contained, v1 behaviour identical) → §6 drift/calibration/fairness (needs only today's data) → §2 BWRA + §2-a scorer write-path (the substantial P0 gap) → §3 lineage table, then the triple+distribution submission after §2. §6 back-test and §5 ledger-produced scores light up later, no new code.

**As-built note (strict scope: §2 + §6 native).** §2 shipped as a contract edit — `09_governance.yaml`
(new; `governance` schema) + `channel_scored` on `01_customers.yaml` — regenerated clean (D0.0 gate).
§6 shipped as a **native Lakehouse Monitoring** monitor (no contract table — golden rule 9). §3 and §5
remain deferred (module-gated) per Part 1; §6a factor-contributions deferred. No ad-hoc Databricks
resources — the governance schema/tables come via `afc_data_model_setup`, the monitor via `setup_monitor.py`
run by `afc_risk_engine_monitor`, governance-schema grants via `setup.py`.

**Deploy note:** all four sections add **new** tables (pure additive `CREATE TABLE IF NOT EXISTS` via the reconcile ADD path). The one edit to an existing populated table — `channel_scored` on `customer_risk_profiles` — is **nullable**, so the reconcile ADD path handles it with no NOT-NULL-on-populated hazard; the §2-a scorer change backfills it going forward and `channel_decomposable=false` marks pre-backfill BWRA rows.

---

## Roadmap doc update (fold-in)

On approval, update `modules/risk_engine/docs/risk_engine_roadmap.md`: mark **§2, §3, §5, §6** as **`planned`** with a pointer to `modules/risk_engine/docs/risk_engine_next.md`; update "Sequencing (suggested)" to the build order above; and **add a P1 line committing a future `reference_effective` Union/National RA-reference table that is many-RAs-per-BWRA** (a `bwra_national_ra` bridge, not a single FK — a multi-Member-State group takes multiple national RAs into account), so `national_ra_version`/`union_ra_version` become enforced rule-6 FK pins rather than advisory strings. Leave §4 as-is (gated on real outcomes). One-line status flips + pointers, not a rewrite (docs-freshness rule).