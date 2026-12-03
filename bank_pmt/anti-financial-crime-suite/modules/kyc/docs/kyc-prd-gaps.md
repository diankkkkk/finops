---
status: proposed
decided: 2026-07-28
updated: 2026-07-28
author: Michael Uryukin
supersedes:
---

# KYC — PRD gap-closure plan (roadmap to KYC-001..045 complete)

> **The buildable execution plan for these gaps is [`kyc-prd-gaps-execution.md`](kyc-prd-gaps-execution.md)** —
> this doc is the prioritized *what's missing* (the gap list); that doc is the *how* (contract edits,
> jobs, tests, build sequence, and the one blocking decision).

Prioritized not-built/partial items from the PRD status column (docs/prd/AFC_Application_Suite_PRD.md §7), each with the PRD req,
what's missing, a proposed approach (files/tables/jobs), an effort estimate (S/M/L), and dependencies.
Ordered by priority; the perpetual-KYC review job leads.

Effort key: S ≈ ≤1 day, M ≈ 2-4 days, L ≈ ≥1 week (design + build + verify).

---

## 1. Perpetual-KYC periodic review job — KYC-041 (headline gap) · L

**Missing.** `next_review_date` is a schema hook written NULL by both the batch
(`orchestration/batch_onboard.py:389`) and live (`live_persist.py:184`) paths. Nothing computes a
risk-calibrated review interval, and there is no scheduler that re-triggers CDD when a review falls due.

**Approach:**
- Add a review-cycle calibration to `modules/kyc/domain.py`: `REVIEW_MONTHS_BY_TIER = {low: 36,
  medium: 24, substantial: 12, high: 12}` (triennial/biennial/annual, PRD KYC-041), with the interval
  tightenable per lane.
- Compute `next_review_date` at decision time: extend `decision.decide` (or a thin persist-side helper)
  to emit `next_review_date = completed_at + REVIEW_MONTHS_BY_TIER[tier]` for onboard/complete rows;
  wire it through both `persist.write_cdd_record` (already has the param) and `live_persist` (currently
  hardcodes NULL) and the batch row-build.
- New job `modules/kyc/notebooks/periodic_review.py` + `resources/kyc_periodic_review_job.yml`
  (scheduled, e.g. daily quartz cron): SELECT customers whose latest cdd_records.next_review_date <=
  today and no open review row exists, then enqueue a re-CDD by writing a new `cdd_records` row with
  `cdd_trigger_type='periodic_review'` (enum already valid) and `cdd_status='in_progress'`. Re-run the
  set-based screen + Risk-Engine rescore (Risk Engine already supports `periodic_review` trigger:
  `modules/risk_engine/orchestration/rescore_on_trigger.py`) and re-decide via `decision.decide`.
- Append-only: each review is a NEW cdd_records row, never a mutation of the onboarding row.

**Dependencies:** Risk Engine rescore-on-trigger (exists). Cleanest if item #5 (cdd_dispositions)
lands first so human sign-off on a review is a separate event, but not a hard blocker.

---

## 2. Event-driven CDD refresh + monitoring seam — KYC-040, KYC-044 · L

**Missing.** No path from a material change / adverse-media hit / sanctions-list update / risk-profile
change to a re-CDD. `cdd_trigger_type` enum has `event_driven`/`screening_hit`/`alert` and cdd_records
has `trigger_screening_id`/`trigger_alert_id`, but nothing writes them.

**Approach:**
- New `modules/kyc/orchestration/event_refresh.py`: given a trigger event (screening re-scan hit,
  Risk-Engine profile-tier change, list-version bump), open a `cdd_records` row with the matching
  `cdd_trigger_type` and the `trigger_screening_id`/`trigger_alert_id` FK, then run the same re-CDD
  spine as #1.
> **BUILT (2026-07-29) — see `kyc-040-event-driven-design.md` for the implemented design.** One
> table-update-triggered dispatcher (`afc_kyc_event_refresh`) over all change tables; the trigger picks
> the affected cohort (risk-tier move / attribute drift / new list match, each a delta — never a
> whole-book scan), the set-based `refresh_cohort` runs the same CDD. KYC-044 is the
> `event_refresh.refresh_on_alerts(customer_ids, reason)` push seam Module 3 will call.

**Dependencies:** the set-based `refresh_cohort` engine (reuses `batch_onboard`'s passes). KYC-044 full
loop depends on Module 3 (out of this module).

---

## 3. Stale-CDD detection + review completion tracking — KYC-042, KYC-043 · M

**Missing.** No query flags CDD out of line with Art. 20; no due-vs-reviewed AMLA-RTS metric. (PRD
traceability table wrongly says "Covered".)

**Approach:**
- Add reference views in `data_model/ddl` (or a KYC gold view): `v_cdd_stale` (customers whose latest
  next_review_date < today, or missing a mandatory refresh) and `v_cdd_review_completion` (count due in
  window vs. count with a completed periodic_review row).
- Surface both in `notebooks/verify.py` as invariants and optionally a small metric view/dashboard for
  the AMLA RTS completion-rate metric.

**Dependencies:** #1 (next_review_date must actually be populated for these to be meaningful).

---

## 4. Senior-management approval workflow for PEP + former-PEP decay — KYC-025, KYC-027 · M

**Missing.** Escalate routes to advisor/analyst, not a distinct senior-management (SMO) sign-off tier
(Art. 42). Former-PEP 12-month decay (Art. 45) not modelled — a former PEP reads as a live hit.

**Approach:**
- KYC-025: add a `senior_approval` routing tier and gate — a PEP-relationship escalate requires an SMO
  disposition before onboard. Cleanest as a distinct disposition type on the #5 `cdd_dispositions` table
  (`disposition IN concur|override|reroute|senior_approval`) rather than a new column.
- KYC-027: add former-PEP decay to `pep_screening` (or a decision post-filter): if pep_lists status is
  `former` and `office_end_date + 12 months < today` (interval configurable), downgrade the hit from a
  hard escalate to informational. Requires an `office_end_date` on the PEP list contract.

**Dependencies:** #5 (cdd_dispositions) for the SMO event. PEP list schema change (office_end_date) for
decay — coordinate with the screening/reference data owner.

---

## 5. Human case pack + append-only disposition record — KYC-014 · M

**Partial.** escalate reasons carry a narrative seed, but there is no structured case pack and no
append-only human-disposition event (reviewer is inlined on cdd_records — see
kyc-audit-findings-open.md #2, the top open audit item).

**Approach:**
- Add append-only `gold.cdd_dispositions (disposition_id, cdd_id FK, reviewer, disposition
  [concur|override|reroute|senior_approval], from_decision, to_decision, rationale, disposed_at)` to
  `data_model/ddl/01_customers.py`. cdd_records keeps the machine verdict immutable; every human touch
  is a disposition row (mirrors screening_checks→screening_dispositions).
- Add the KYC verify invariant: no escalate/reject acted on by a human without a matching disposition.
- The structured multi-tab case pack (identity + screens + docs + score + narrative) is the review
  module's read surface; define the contract here so KYC and the review module agree up front.

**Dependencies:** design agreement with the review-module owner (per kyc-audit-findings-open
recommendation). Unblocks #1 human sign-off and #4 SMO approval.

---

## 6. UBO threshold + multi-layer chain walk — KYC-006, KYC-007 · M

**Partial.** `resolve_ubo` is name-presence single-layer; the 25%/15% threshold is not applied or
configurable, and ownership chains are not walked to natural persons.

**Approach:**
- KYC-006: add a configurable `OWNERSHIP_THRESHOLD` (default 0.25, settable to 0.15) and filter
  `resolve_ubo` / `ownership_lookup` on `ownership_percentage >= threshold`; a BO below threshold does
  not count toward resolution.
- KYC-007: make resolution recurse — where a direct owner is itself a legal entity, walk into its
  beneficial_owners until natural persons are reached (or mark unresolved: circular/nominee). Implement
  as a recursive CTE in the UC function or a Python walk in `agent/ownership.py` fed the edge set.

**Dependencies:** beneficial_owners must carry ownership_percentage + owner-type (entity vs person) —
verify the seed populates it.

---

## 7. Tiered high-risk-country EDD + factor-based EDD triggers — KYC-030, KYC-032 · M

**Partial.** A country hit → flat escalate; EDD depth is tier-driven only, not a distinct risk-factor
trigger set or a tiered countermeasure ladder.

**Approach:**
- KYC-032: map the country designation tier (EU high-risk / FATF grey / FATF black, already returned by
  `check_sanctioned_country`) to a graded response — EDD → enhanced scrutiny → relationship prohibition
  (Arts. 29-31) — in `decision.decide`.
- KYC-030: add an explicit EDD-trigger factor set (PEP, high-risk country nexus, complex ownership,
  asset/net-worth thresholds) that forces `cdd_type='edd'` independent of the numeric tier.

**Dependencies:** none hard; KYC-031 (below) shares the correspondent factor.

---

## 8. Correspondent-banking EDD — KYC-031 · M

**Missing.** correspondent_banking is a Risk-Engine feature only; no respondent-institution assessment,
shell-institution prohibition (Art. 39), or written-record + senior-approval workflow.

**Approach:** a correspondent-banking EDD sub-flow (respondent questionnaire capture, shell-institution
hard block, written-rationale field, SMO approval via #5/#4). Corporate lane; likely a dedicated
evidence type in gold.documents (`edd_evidence` enum already exists).

**Dependencies:** #4/#5 (SMO approval + disposition).

---

## 9. eIDAS / qualified-trust-service identity — KYC-005 · M

**Partial.** Identity is verified from the Document-AI parse (`verification_source='document_ai'`);
persist enum already allows `'eidas'` but no electronic-ID / NFC-chip path is wired.

**Approach:** integrate an eIDAS electronic-identification / qualified-trust-service check as an
alternative verification source writing `customer_identity_verifications` with
`verification_source='eidas'`. External IdP integration — scope as a connector.

**Dependencies:** external eIDAS provider selection (procurement/design); largest external unknown.

---

## 10. BO register change monitoring — KYC-045 (P1) · M

**Missing.** No automated comparison against a central BO register when register data changes (Art. 24
discrepancy path).

**Approach:** a scheduled diff of gold.beneficial_owners against a (mock or real) central-register feed;
on divergence, open an `event_driven` cdd_records refresh (reuses #2) and flag a discrepancy for
Art. 24 reporting.

**Dependencies:** #2 (event-driven refresh spine); a register feed source (mock for the accelerator).

---

## Recommended sequence
1. **#5 cdd_dispositions** first (small, unblocks human sign-off across #1/#4/#8; top open audit item).
2. **#1 periodic review job** — the headline KYC-041 gap; delivers the pKYC story end-to-end.
3. **#2 event-driven refresh** + **#3 stale/completion tracking** — completes the pKYC suite
   (KYC-040/042/043/044).
4. **#4 PEP lifecycle**, **#6 UBO fidelity**, **#7 tiered EDD** — depth items, parallelizable.
5. **#8 correspondent**, **#9 eIDAS**, **#10 BO register** (P1) — the longer-lead specialised items.

KYC-033 (crypto EDD) stays OUT-OF-SCOPE for this MVP. `create_account` is correctly dropped (the
cdd_records row is the outcome) — not on this plan.
