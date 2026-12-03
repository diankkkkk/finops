---
status: implemented
decided: 2026-07-29
updated: 2026-07-29
author: Michael Uryukin
---

# KYC-040 — event-driven CDD refresh: design

How perpetual KYC re-runs due diligence when something *changes* (as opposed to KYC-041's calendar).
AMLR Art. 26 requires ongoing monitoring on **both** a risk-calibrated schedule (KYC-041, done) **and**
on trigger events (KYC-040, this doc).

## The one principle

**A trigger decides only WHO to re-check. The CDD decides WHAT to do.**

Every change event — a risk-tier move, a customer-attribute change, a sanctions/PEP/watchlist update —
resolves to a **set of affected customers** (the delta), and that set is run through the *same* CDD the
batch onboarding uses: re-screen against every list → `decide()` → write a new `cdd_records` row. There
is deliberately **no per-trigger verdict logic**: `decide()` already resolves an exact-active sanctions
hit to `fail`, a PEP/watchlist/adverse-media hit to `review`, an unresolved UBO to `review`, etc.
Re-deciding any of that outside `decide()` would duplicate the decision core.

## Shape: one dispatcher job, set-based cohort refresh

```
                     table-update trigger (ONE job, watches all change tables)
                                          │
              ┌───────────────────────────┼───────────────────────────┐
   customer_risk_profiles      customers_individuals /        sanctions_lists / pep_lists /
     committed                 customers_legal_entities          watchlists committed
        │                          committed                        │
        ▼                             ▼                              ▼
   tier moved past          scored attributes drifted        name matches a designation
   what the CDD used        from the score's baseline        ADDED since the prior version
        │                             │                              │
        └───────────────── UNION → affected cohort ──────────────────┘
                                          │
                        refresh_cohort (set-based, ONE pass):
                        rescore? → re-screen all lists → decide() → write cdd_records
```

- **One job** (`afc_kyc_event_refresh`), not one per trigger and not one per list. It watches all the
  change tables; the notebook reads `{{job.trigger.table_update.updated_tables}}` to see which fired and
  builds the cohort from each fired source's delta, unions them, runs one refresh. (Rationale for one
  job over N: the cohort derivation is the only per-source difference and it's a few SQL blocks; a
  per-source or per-list job set is sprawl for a system where "which refresh ran when" is one audit fact.)
- **Table-update trigger, not cron** — the job fires when a watched table gets new commits (push), not
  on a timer (poll). Debounced (`wait_after_last_change_seconds`) so an ingest/re-score burst → one run.
- **One shared review, one set-based write** — `refresh_cohort` reuses `batch_onboard`'s `_review_cohort`
  (the same agent, running each case concurrently) and `persist_cohort_decisions` (one INSERT across the
  whole cohort). Nothing about the refresh is re-implemented per trigger.

## The three built triggers — how each derives its cohort (the delta, never a whole-book scan)

| Trigger (KYC-040) | Watched table | Affected cohort = | Rescore? |
|---|---|---|---|
| risk profile change | `customer_risk_profiles` | champion tier moved past the profile the current CDD pinned (rule 6) | no — the score already moved |
| customer circumstance change | `customers_individuals` / `_legal_entities` | current scored attributes (residence/creation country, nationalities) drifted from the baseline the champion score used | **yes** — an input moved |
| screening list update | `sanctions_lists` / `pep_lists` / `watchlists` | previously-`clear` customers matching a designation **added since the prior list version** (delta ⨝ book) | no — list membership isn't a scoring input |

**Onboard-exclusion is automatic** — no `_change_type` filtering needed. A just-onboarded customer's
current attributes equal the baseline its onboarding score used → zero drift → not in the customer-change
cohort; and it isn't newly-list-matched. The `customer_risk_profiles` contract mandates this "diff
current state against the scored baseline" approach ("never reconstruct customer attributes by timestamp").

**Rescore boundary (rule 6):** only the customer-attribute trigger re-scores (a changed input can move
the tier). Risk-change already has a fresh score (it *is* the trigger); list-change doesn't touch a
scoring input (the *verdict* flips on the new screen, the *score* doesn't). Either way the cohort is
always re-screened and the current champion profile is pinned as `trigger_risk_profile_id`.

## The seams (event source not built here) — KYC-044

- **transaction alert** — `event_refresh.refresh_on_alerts(customer_ids, reason)` is the callable a
  transaction-monitoring module (Module 3, out of this accelerator) invokes when an alert fires. Ships
  ready + tested; nothing drives it until Module 3 lands (KYC-044). It's a **push seam**, not a scan.
- **regulatory change** — would call the same cohort path once a country-designation feed exists.

## Boundary with Module 2 (Screening) — the honest line

The list-update trigger matches new designations to the book with KYC's **exact/`LIKE`** screening
functions. **Fuzzy matching at scale** (phonetic, transliteration, alias resolution — PRD **SCR-003**)
is the Screening module's engine; **SCR-002** ("batch re-screening of customer base when sanctions lists
are updated") is formally Module 2's. In this accelerator KYC does a provable exact-match version; a
production deployment would route the delta through Module 2's fuzzy engine and KYC would consume the
resulting hit via the same cohort path. This is the accelerator's honest scope, documented not hidden.

## Files

- `orchestration/refresh_cohort.py` — the refresh core (guard → rescore? → review → decide → write).
- `orchestration/batch_onboard.py::_review_cohort` / `persist_cohort_decisions` — shared with onboarding.
- `orchestration/event_refresh.py::refresh_on_alerts` — the KYC-044 consumer seam.
- `notebooks/refresh_dispatch.py` + `resources/kyc_event_refresh_job.yml` — the one dispatcher job.
- `notebooks/verify.py` — the provenance invariants: `event_driven_without_trigger` (every event_driven row
  pins at least one of the three trigger FKs), `refresh_with_a_hit_that_does_not_pin_it` (a refresh whose
  own re-screen found a hit pins THAT hit, so the record leads from a designation to the verdict it caused
  rather than only recording that a refresh happened), and `trigger_screening_id_that_names_no_screen` (a
  pin naming no row reads as provenance and leads nowhere, which is worse than an absent one).

## Trigger firing — infra prerequisite (honest status)

The `trigger.table_update` config is valid, deploys, and arms on all six change tables (verified via
`bundle validate` + `jobs get`). A **manual run processes all sources**, so the CDD the trigger drives is
provable independently of whether the trigger fires it.

**Auto-firing — observed (2026-07-29/30), and NOT observable on a `dev` deploy.** Both halves matter:

- **It fires.** Five runs on this job carry `trigger: TABLE`, each from a real commit to
  `sanctions_lists` — reproducible, not a one-off — and they wrote real `event_driven` cdd_records rows,
  so an auto-fired run does the due diligence end to end. Confirm with
  `databricks jobs list-runs --job-id <id>` and look for `TABLE` in the trigger column.
- **A `dev` deploy cannot show it.** The `dev` target is `mode: development`, which PAUSES every trigger
  by design — nothing in this repo's YAML sets `pause_status`, so a freshly deployed dev job reads
  `PAUSED` and will never self-fire however many times the watched tables are written. The runs above
  exist because the trigger was unpaused by hand at the time. **Anyone re-checking this on dev will find a
  paused trigger and no new TABLE runs; that is the deploy mode, not a regression.**

To re-observe it: unpause the trigger (`databricks jobs update`, or the Jobs UI), commit to one of the six
watched tables, wait out `min_time_between_triggers_seconds`, then look for a fresh `TABLE` run.
Re-pausing afterwards is the tidy end state, and the next `bundle deploy` re-pauses it anyway. A
production target that omits `mode: development` arms the trigger on deploy.

**File events** are enabled on this catalog's storage (`metastore_default_location`,
`enable_file_events: true`, managed Azure Queue), and UC managed Delta is a supported table type — so the
firing path itself has no missing prerequisite.

**The `wait_after_last_change_seconds` debounce — why the shipped config omits it.** It detects
immediately but RESETS on every commit to ANY of the six watched tables. On a busy book (incidental
writes to `customer_risk_profiles`/customer tables within each window) the timer can keep deferring —
starvation. `min_time_between_triggers_seconds` instead fires promptly on the first change and then
rate-limits, which never defers indefinitely. Shipped config: no `wait_after_last_change_seconds`,
`min_time_between_triggers_seconds: 300` — at most one refresh per five minutes, which a bank tunes to
its book's write rate.

**Deploy note:** each `bundle deploy` resets the trigger to the state its target implies, so a dev deploy
re-pauses it. The WHO-detection and the CDD are identical whether the trigger fires the run or a person
does — the trigger is the wake-up, not the logic.

The first cut (PR #21) had KYC re-screen the **whole clear book** every night on a cron. That was wrong
twice: O(book) work for an O(delta) change, and the book-wide re-screen is Module 2's SCR-002, not KYC's.
This design fixes both — delta-driven cohorts, table-triggered, set-based.
