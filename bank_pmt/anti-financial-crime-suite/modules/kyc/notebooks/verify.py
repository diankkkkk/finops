# Databricks notebook source
# MAGIC %md
# MAGIC # KYC — verify (post-batch, fail-loud)
# MAGIC Fail-loud assertions on the onboarded catalog: every prospect got a verdict, every verdict
# MAGIC row is valid + explained, screening rows were written, the CDD depth matches what the decision
# MAGIC found (no `clear` above the lightest depth, no `fail` at it), and the onboarding segment rules
# MAGIC held (wealth/corporate never straight-through `clear`ed at onboarding; a `fail` only on a
# MAGIC confirmed sanctions hit). The
# MAGIC verdict is lifecycle-agnostic (clear/review/fail) — onboarding-only rules are scoped to
# MAGIC cdd_trigger_type='onboarding' so a legitimate periodic-review retain doesn't trip them. Any
# MAGIC violation raises — a red job means a broken KYC pass.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
# max_prospects mirrors the batch's own cap (0 = the whole book). A capped dev run decides a real subset,
# so "every customer decided" is not the expectation for it — the remaining customers are untouched, not
# missed. Every other check still applies in full to the rows that WERE written.
dbutils.widgets.text("max_prospects", "0", "The batch's cohort cap (0 = all)")
catalog = dbutils.widgets.get("catalog")
max_prospects = int(dbutils.widgets.get("max_prospects") or 0)


def scalar(sql):
    return spark.sql(sql.format(c=catalog)).collect()[0][0]


checks = {}
# Checks that could NOT be evaluated, and why. A family guarded on "does this table have rows" simply
# omitted its checks from `checks` when the table was empty, so the run printed a wall of green having never
# evaluated them — a passing verify that says nothing, which is worse than a failing one because it stops
# anybody looking. Recording every skip makes the run state its own coverage.
skipped: dict[str, str] = {}


def skip(reason: str, *names: str) -> None:
    for n in names:
        skipped[n] = reason

# COMMAND ----------
# 1. every prospect decided — no customer left without a cdd_records row (idempotent pop is empty).
# Skipped for a capped run, which decides a subset by design; asserted in full whenever the batch ran
# over the whole book.
if max_prospects:
    print(f"NOTE: capped run (max_prospects={max_prospects}) — 'every customer decided' is not asserted; "
          "every other invariant is")
else:
    checks["undecided_customers"] = scalar(
        "SELECT count(*) FROM {c}.silver.customers cu "
        "LEFT JOIN (SELECT DISTINCT customer_id FROM {c}.gold.cdd_records) d USING (customer_id) "
        "WHERE d.customer_id IS NULL")

# 2. every decision row valid + explained
checks["bad_decision_enum"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE cdd_decision IS NOT NULL AND cdd_decision NOT IN ('clear','review','fail')")
checks["bad_cdd_type"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records WHERE cdd_type NOT IN ('sdd','cdd','edd')")
checks["confidence_out_of_range"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE decision_confidence IS NOT NULL AND decision_confidence NOT BETWEEN 0 AND 1")

# 3. screening was written for every customer a review examined (KYC ran its screens). Two kinds of row
#    legitimately have none, and counting either would report a gap somebody already owns as a gap nobody
#    noticed:
#      * a review that could not RUN — the model endpoint unreachable or throttled — performed nothing, and
#        escalates unreviewed with a stated reason (counted by unreviewed_escalations below), so counting it
#        here would report an infrastructure outage as a missing-diligence defect;
#      * an ``abandoned_intake`` row: the applicant's conversation stopped before screening, which is WHY
#        the row exists. A customer nobody screened is precisely who must not be lost, and that row is what
#        puts them in front of a human.
checks["examined_without_screens"] = scalar(
    "SELECT count(*) FROM (SELECT DISTINCT customer_id FROM {c}.gold.cdd_records "
    "                      WHERE cdd_trigger_type <> 'abandoned_intake') d "
    "LEFT JOIN (SELECT DISTINCT customer_id FROM {c}.gold.screening_checks "
    "           WHERE transaction_id IS NULL) s USING (customer_id) "
    "WHERE s.customer_id IS NULL "
    "  AND d.customer_id NOT IN (SELECT customer_id FROM {c}.gold.cdd_evidence_plans "
    "                            WHERE fallback_used)")

# 3b. an abandoned intake is exempt from the screening check above, so it must not be able to carry any
#     other outcome. It exists to hand an unfinished case to a human: cleared, it would be a customer
#     onboarded on a conversation that stopped early; failed, it would be an adverse decision nobody made.
#     Either would be a way to use the exemption to skip diligence rather than to record that it is missing.
checks["abandoned_intake_not_awaiting_a_human"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records WHERE cdd_trigger_type = 'abandoned_intake' "
    "  AND NOT (cdd_decision = 'review' AND cdd_status = 'in_progress' AND reviewer IS NOT NULL)")

# 4. risk-together: the CDD depth must match what the decision found. cdd_type comes from the tier the
#    verdict was actually made against, so a REJECTED customer can never be recorded at the lightest depth
#    — labelling a sanctioned party 'sdd' (simple due diligence) would be an unauditable contradiction.
#    v_customers_current is deliberately not used: it carries whatever the latest rescore wrote, which may
#    postdate the verdict, so the two would disagree for legitimate reasons.
checks["fail_at_simple_depth"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records WHERE cdd_decision = 'fail' AND cdd_type = 'sdd'")

# 4b. fail discipline: a FAIL verdict must be backed by a CONFIRMED exact+active sanctions hit
#     (match_score = 1.0). A bare/alias/inactive sanctions hit (match_score < 1.0) is a review signal
#     — it must be review, NOT fail. Guards the exact_active mapping (the fail-vs-review line):
#     count fails with NO exact-active sanctions row.
checks["fail_without_exact_active_sanctions"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records r "
    "WHERE r.cdd_decision = 'fail' AND NOT EXISTS ("
    "  SELECT 1 FROM {c}.gold.screening_checks s "
    "  WHERE s.customer_id = r.customer_id AND s.transaction_id IS NULL "
    "    AND s.list_type = 'sanctions' AND s.match_status = 'hit' AND s.match_score = 1.0)")

# 5. segment rule: wealth & corporate are NEVER straight-through cleared AT ONBOARDING.
#    Scoped to onboarding: a periodic-review clear (retain) on an existing wealth/corporate customer is
#    legitimate — the STP prohibition is an onboarding rule, not a lifetime one.
#    Read from the lane recorded ON the decision, never joined from the customer master: an applicant
#    being onboarded has no master row yet, so a join scopes this check to exactly the customers the rule
#    does NOT govern and passes silently for the ones it does.
checks["wealth_corporate_onboarded"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records r "
    "WHERE r.cdd_decision = 'clear' AND r.cdd_trigger_type = 'onboarding' "
    "AND r.segment_reviewed IN ('wealth','corporate')")

# Every decision says which lane it was conducted under and whether its subject was a person or a
# company. Without those the lane and ownership rules above have nothing to test, so a row missing them
# is a case no invariant can reach.
checks["decision_without_its_lane_recorded"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE segment_reviewed IS NULL OR customer_type_reviewed IS NULL")

# 5b. The controls the gate enforces, asserted on the ROWS it wrote. Each of these was a rule with no
#     invariant behind it: the gate applied it, and nothing checked that what landed in the table agrees.
#     A control nobody verifies is a control that can regress silently, which is how a rule becomes a
#     comment. Read from the persisted row so a defect in the gate itself is visible, not assumed away.

# A straight-through case is one no human saw, so the confidence the gate required must be present ON it.
_MIN_CLEAR_CONFIDENCE = 0.70    # kyc.core.policy.LANES[*]['confidence_threshold'] — the lowest of them
checks["cleared_below_the_confidence_threshold"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records WHERE cdd_decision = 'clear' "
    f"  AND (decision_confidence IS NULL OR decision_confidence < {_MIN_CLEAR_CONFIDENCE})")

# The AMLR Art. 20 battery, by name. Requiring "at least one screening row" passes a customer screened
# against one list out of five — which is what the previous coverage check actually asserted.
_MANDATORY_SCREENS = ("sanctions", "pep", "adverse_media", "watchlist", "country")
checks["cleared_without_the_full_screening_battery"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records r WHERE r.cdd_decision = 'clear' "
    "  AND r.cdd_trigger_type <> 'abandoned_intake' "
    "  AND (SELECT count(DISTINCT s.list_type) FROM {c}.gold.screening_checks s "
    "       WHERE s.customer_id = r.customer_id AND s.transaction_id IS NULL "
    f"        AND s.list_type IN {_MANDATORY_SCREENS}) < {len(_MANDATORY_SCREENS)}")

# Perpetual KYC only works if a completed case is actually scheduled: a clear with no next review date
# never comes back, so the customer is onboarded once and never looked at again (AMLR Art. 26).
checks["cleared_without_a_next_review_date"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE cdd_decision = 'clear' AND cdd_status = 'complete' AND next_review_date IS NULL")

# And the interval is capped: AMLR Art. 26(2) allows at most 5 years between reviews, whatever the tier.
checks["review_scheduled_beyond_the_statutory_cap"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE next_review_date IS NOT NULL AND completed_at IS NOT NULL "
    "  AND next_review_date > add_months(CAST(completed_at AS DATE), 60)")

# A decided row must say what was decided. NULL is reserved for work still in progress, so a completed
# case with no verdict is a decision nobody can read — and the enum check above skips NULLs by design.
checks["completed_without_a_verdict"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE cdd_status = 'complete' AND cdd_decision IS NULL")

# COMMAND ----------
# 6. clear implies SDD depth (only a low tier clears, low → sdd)
checks["clear_not_sdd"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records WHERE cdd_decision = 'clear' AND cdd_type <> 'sdd'")

# 6b. identity is REAL, not fabricated: every identity verification came from a document parse
#     (document_ai) or eIDAS — never the old hardcoded 'manual' pass. A 'manual' row here means the
#     fabrication regressed. Also: no onboard without a VERIFIED identity (AMLR Art. 23).
checks["fabricated_manual_identity"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_identity_verifications "
    "WHERE verification_source = 'manual'")
# Scoped to onboarding: identity is PROVEN at onboarding; a periodic review re-checks screens+risk,
# not identity re-proof (the re_cdd spine treats an existing customer's identity as established).
checks["onboard_without_verified_identity"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records r WHERE r.cdd_decision = 'clear' "
    "AND r.cdd_trigger_type = 'onboarding' "
    "AND NOT EXISTS (SELECT 1 FROM {c}.gold.customer_identity_verifications v "
    "                WHERE v.customer_id = r.customer_id AND v.verification_outcome = 'verified')")

# 7. table coverage — a purpose-and-nature profile was written for every decided customer
checks["decided_without_profile"] = scalar(
    "SELECT count(*) FROM (SELECT DISTINCT customer_id FROM {c}.gold.cdd_records) d "
    "LEFT JOIN (SELECT DISTINCT customer_id FROM {c}.gold.customer_profiles) p USING (customer_id) "
    "WHERE p.customer_id IS NULL")

# 8. beneficial-ownership resolution is never silent — a decided legal entity either has >=1 resolved
#    beneficial owner (ownership/control/SMO-fallback) OR its decision reflects that the UBO could not
#    be resolved (a genuinely opaque structure — circular/nominee — routes to review/fail, never clear).
#    A legal entity with zero resolved owners AND a 'clear' verdict would be an unresolved UBO that
#    passed silently, the exact fail-open this guards against.
#    Read from the type recorded ON the decision for the same reason as check 5: a company being
#    onboarded is not in the customer master yet, so joining to it exempts every new entity from the
#    ownership rules — the cases with the least history behind them.
checks["legal_entity_ubo_unresolved_but_cleared"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records r "
    "WHERE r.customer_type_reviewed = 'legal_entity' AND r.cdd_decision = 'clear' "
    "  AND NOT EXISTS (SELECT 1 FROM {c}.gold.beneficial_owners b "
    "                  WHERE b.legal_entity_customer_id = r.customer_id AND b.effective_to IS NULL)")
# every decided legal entity has an ownership-structure resolution run recorded (the edges the
# resolver walked — the 'what the register said' evidence snapshot), so the corporate lane always
# leaves an ownership audit trail even when the outcome is unresolved.
# An ``abandoned_intake`` is exempt for the same reason as check 3 above: the conversation stopped before the
# applicant named an owner, which is WHY the row exists. The company is recorded so that a human picks it up,
# and 3b holds it to exactly that outcome. Counting it here would report a case somebody already owns as a
# missing ownership trail — and the only way to satisfy the check would be to invent owners nobody declared.
checks["legal_entity_without_ownership_edges"] = scalar(
    "SELECT count(*) FROM (SELECT DISTINCT r.customer_id FROM {c}.gold.cdd_records r "
    "  WHERE r.customer_type_reviewed = 'legal_entity' "
    "    AND r.cdd_trigger_type <> 'abandoned_intake') d "
    "LEFT JOIN (SELECT DISTINCT legal_entity_customer_id AS customer_id "
    "           FROM {c}.gold.ownership_structures) o USING (customer_id) "
    "WHERE o.customer_id IS NULL")

# 9. bounded agency: the gate only ever makes an outcome MORE conservative. A review that escalated or
#    rejected is never pulled back to straight-through, so blocked_by_gate marks refused OPTIMISM only.
#    A row flagged as blocked whose verdict is 'clear' would mean the gate refused something and the case
#    straight-through'd anyway — the exact fail-open the gate exists to prevent.
checks["blocked_but_cleared"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records WHERE blocked_by_gate AND cdd_decision = 'clear'")
# a refusal must be explained — an override with no stated reason is not auditable (AMLR Art. 77)
checks["blocked_without_reasons"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE blocked_by_gate AND (decision_rationale IS NULL OR trim(decision_rationale) = '')")
# and a refusal is only meaningful against a conclusion: flagged as blocked with nothing recorded as
# having been proposed is a contradiction.
checks["blocked_without_a_recommendation"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records WHERE blocked_by_gate AND agent_recommendation IS NULL")

# 10. the gate's own record (GOV-005). A straight-through decision has no human in it, so it is an
#     automated decision with legal effect — defensible only where the record shows a deterministic
#     control permitted it. A `clear` with no compliance_checks row is an STP nobody can prove was
#     authorised, which is the whole reason that table exists. Guarded: a catalog whose verdicts predate
#     the control legitimately has none.
_GATE_CHECKS = ("cleared_without_a_gate_record", "gate_block_without_reason",
                "gate_passed_without_authorising_the_verdict", "decided_without_a_gate_record",
                "gate_record_without_a_result", "gate_blocked_but_verdict_not_flagged")
if scalar("SELECT count(*) FROM {c}.audit.compliance_checks") == 0:
    skip("audit.compliance_checks is empty — the gate has never recorded a firing here", *_GATE_CHECKS)
else:
    checks["cleared_without_a_gate_record"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_records r "
        "WHERE r.cdd_decision = 'clear' "
        "  AND r.created_at >= (SELECT min(checked_at) FROM {c}.audit.compliance_checks) "
        "  AND NOT EXISTS (SELECT 1 FROM {c}.audit.compliance_checks g "
        "                  WHERE g.customer_id = r.customer_id AND g.check_type = 'account_creation')")
    # a refusal with no stated reason is not auditable
    checks["gate_block_without_reason"] = scalar(
        "SELECT count(*) FROM {c}.audit.compliance_checks "
        "WHERE check_result = 'block' AND (block_reason IS NULL OR trim(block_reason) = '')")
    # A verdict flagged as refused, beside a gate that PASSED, is legitimate in exactly one case: the review
    # proposed rejecting the customer, and only a human may do that — so the case goes to a human even though
    # the gate found no grounds to block. Reading every such row as a contradiction fails the job on correct
    # behaviour. What is NOT legitimate is that pairing on any other recommendation, which would mean the
    # control allowed what the row refused.
    checks["gate_passed_without_authorising_the_verdict"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_records r "
        "JOIN {c}.audit.compliance_checks g ON g.customer_id = r.customer_id "
        "WHERE r.blocked_by_gate AND g.check_result = 'pass' "
        "  AND g.check_type = 'account_creation' "
        "  AND r.agent_recommendation <> 'reject' "
        "  AND g.checked_at BETWEEN r.created_at - INTERVAL 1 MINUTE AND r.created_at + INTERVAL 1 MINUTE")
    # the gate runs on EVERY verdict, not only the straight-through ones (GOV-005 / KYC-013 — the
    # guardrail sits before account creation, and a case routed to a human was still authorised to be
    # routed there rather than onboarded). A decided customer with no gate record is a verdict whose
    # control cannot be shown to have run at all, which is indistinguishable from it having been skipped.
    checks["decided_without_a_gate_record"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_records r "
        "WHERE r.created_at >= (SELECT min(checked_at) FROM {c}.audit.compliance_checks) "
        "  AND NOT EXISTS (SELECT 1 FROM {c}.audit.compliance_checks g "
        "                  WHERE g.customer_id = r.customer_id AND g.check_type = 'account_creation')")
    # every gate record states which side it came down on — a row with neither pass nor block records
    # that the control ran without recording what it concluded.
    checks["gate_record_without_a_result"] = scalar(
        "SELECT count(*) FROM {c}.audit.compliance_checks "
        "WHERE check_type = 'account_creation' AND check_result NOT IN ('pass', 'block')")
    # the two records must agree: a row the gate refused must be flagged as refused on the verdict,
    # or the audit trail and the customer's file tell different stories about the same case.
    checks["gate_blocked_but_verdict_not_flagged"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_records r "
        "JOIN {c}.audit.compliance_checks g ON g.customer_id = r.customer_id "
        "WHERE g.check_type = 'account_creation' AND g.check_result = 'block' "
        "  AND r.agent_recommendation = 'onboard' AND NOT r.blocked_by_gate "
        "  AND g.checked_at BETWEEN r.created_at - INTERVAL 1 MINUTE AND r.created_at + INTERVAL 1 MINUTE")

# COMMAND ----------
# Perpetual-KYC invariants. Guarded no-ops until the relevant rows exist.

# An in_progress review MUST carry a NULL next_review_date — the periodic due-selection guard relies on
# it (a half-finished review must not look scheduled, or the customer drops out of the due set).
checks["in_progress_with_review_date"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE cdd_status = 'in_progress' AND next_review_date IS NOT NULL")

# ...and a NULL completed_at, for the same reason one step earlier: completed_at is what the review interval
# counts FROM, so a row that is open and stamped as finished is self-contradictory. It arose from writers
# keying the timestamp on the VERDICT ('review') while keying the status on whether anybody is still owed a
# decision — so a 'fail' was recorded in_progress and completed at once, and every reader of completed_at
# believed the case closed.
checks["in_progress_with_completion_timestamp"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE cdd_status = 'in_progress' AND completed_at IS NOT NULL")

# The mirror: a completed row with no completion time cannot be placed in the review calendar at all.
checks["complete_without_completion_timestamp"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE cdd_status = 'complete' AND completed_at IS NULL")

# A verdict a person must act on names the queue it went to. Without one it sits in the governed record and
# on nobody's desk — the same failure as an unqueued case, one column earlier. A confirmed sanctions fail
# resolves no LANE reviewer, so the fallback must cover every reviewable verdict, not only 'review'.
checks["reviewable_verdict_routed_to_nobody"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE cdd_decision IN ('review','fail') AND (reviewer IS NULL OR trim(reviewer) = '')")

# One verdict, one FIRST-LINE conclusion. Two reviewers opening the same case both read it as undecided and
# both signed it, leaving contradictory sign-offs with nothing to say which stands. A senior signature is
# deliberately not counted here: it is the SECOND signature four-eyes asks for (AMLR Art. 42), so a case
# carrying a concur AND a senior_approval is the control working, not a duplicate.
checks["verdict_concluded_more_than_once"] = scalar(
    "SELECT count(*) FROM (SELECT cdd_id FROM {c}.gold.cdd_dispositions "
    "  WHERE disposition_outcome IN ('concur','override') "
    "  GROUP BY cdd_id HAVING count(*) > 1)")

# ...and where a second signature IS present, it must be a second PERSON. A four-eyes control that one person
# can satisfy twice has the form of the control and none of its substance, which is the finding an audit
# looks for. Compared case-insensitively on the trimmed identity, because one person typing their address two
# ways is still one person.
checks["senior_signature_by_the_first_signer"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_dispositions s "
    " JOIN {c}.gold.cdd_dispositions f ON f.cdd_id = s.cdd_id "
    "WHERE s.disposition_outcome = 'senior_approval' "
    "  AND f.disposition_outcome IN ('concur','override') "
    "  AND lower(trim(s.reviewed_by)) = lower(trim(f.reviewed_by))")

# A cleared customer's file evidences the CDD minimum (AMLR Arts. 20-24). Verdicts a HUMAN cleared are the
# ones at risk: the machine's own clear cannot happen without the gate, but a reviewer's override reaches the
# record through a different door, and clearing a case whose diligence was never performed records work that
# never happened. Identity is the sharpest of the five to state in one query, and the one no relationship may
# begin without (AMLR Art. 23).
checks["human_cleared_without_verified_identity"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records r "
    " JOIN {c}.gold.cdd_dispositions d ON d.cdd_id = r.cdd_id "
    "WHERE d.human_decision = 'clear' "
    "  AND d.disposition_outcome IN ('concur','override','senior_approval') "
    "  AND NOT EXISTS (SELECT 1 FROM {c}.gold.customer_identity_verifications v "
    "                   WHERE v.customer_id = r.customer_id AND v.verification_outcome = 'verified')")

# A review is only superseded when a fresh one REPLACES it: a designation lands on a party under review, so
# the reviewer must decide on the designation rather than on the file as it stood without it. Marked
# superseded with nothing newer behind it, the customer has no live review at all — the work was taken off
# somebody's desk and never given back, which is the one outcome superseding must never produce.
checks["superseded_without_a_replacement"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records s "
    "WHERE s.cdd_status = 'superseded' "
    "  AND NOT EXISTS (SELECT 1 FROM {c}.gold.cdd_records n "
    "                  WHERE n.customer_id = s.customer_id AND n.created_at > s.created_at)")

# every batch/periodic COMPLETED row pins the risk-profile it scored against. The LIVE path is exempt
# (it reads the endpoint tier and persists no profile row), identified by no matching champion profile
# existing; here we assert the pin on rows whose customer HAS a champion profile.
checks["completed_batch_without_profile_pin"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records r "
    "WHERE r.cdd_status = 'complete' AND r.cdd_trigger_type IN ('onboarding','periodic_review','event_driven') "
    "  AND r.trigger_risk_profile_id IS NULL "
    "  AND EXISTS (SELECT 1 FROM {c}.gold.customer_risk_profiles p "
    "              WHERE p.customer_id = r.customer_id AND p.scoring_role = 'champion')")

# provenance: every event_driven refresh must pin WHAT fired it — either a screening/alert hit
# (trigger_screening_id / trigger_alert_id) OR the risk-profile that moved (trigger_risk_profile_id, the
# risk-change trigger). An event_driven row with NONE of the three is unauditable. Guarded no-op until
# event-driven rows exist.
checks["event_driven_without_trigger"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records "
    "WHERE cdd_trigger_type = 'event_driven' "
    "  AND trigger_screening_id IS NULL AND trigger_alert_id IS NULL "
    "  AND trigger_risk_profile_id IS NULL")

# The check above is satisfied by ANY of the three pins, and every refresh carries the risk-profile one —
# so a refresh caused by a list designation passes it while recording nothing about the designation. That
# leaves an auditor holding a verdict with no way back to the hit behind it, which is the one direction the
# provenance columns exist to serve. A refresh whose own re-screen FOUND a hit must therefore pin that hit
# specifically; a refresh that found nothing has no hit to point at and is not required to invent one.
checks["refresh_with_a_hit_that_does_not_pin_it"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records r "
    "WHERE r.cdd_trigger_type = 'event_driven' AND r.trigger_screening_id IS NULL "
    "  AND EXISTS (SELECT 1 FROM {c}.gold.screening_checks s "
    "              WHERE s.customer_id = r.customer_id AND s.transaction_id IS NULL "
    "                AND s.match_status = 'hit' AND s.screened_at <= r.created_at)")

# A pin that names no row is worse than an absent one: it reads as provenance and leads nowhere.
checks["trigger_screening_id_that_names_no_screen"] = scalar(
    "SELECT count(*) FROM {c}.gold.cdd_records r "
    "WHERE r.trigger_screening_id IS NOT NULL "
    "  AND NOT EXISTS (SELECT 1 FROM {c}.gold.screening_checks s "
    "                  WHERE s.screening_id = r.trigger_screening_id)")

# COMMAND ----------
# the agent's reasoning: every verdict a review produced must carry the record that explains it, and every
# record must be readable. Guarded — a catalog whose verdicts predate the agent legitimately has none.
_PLAN_CHECKS = ("case_without_plan", "completed_review_without_rationale", "fallback_without_reason",
                "review_below_mandatory_floor", "plan_confidence_out_of_range")
if scalar("SELECT count(*) FROM {c}.gold.cdd_evidence_plans") == 0:
    skip("gold.cdd_evidence_plans is empty — only the headless paths write plans, so a live-only "
         "catalog has none and the AMLR Art. 20 floor is UNASSERTED for every walk-in", *_PLAN_CHECKS)
else:
    # a verdict with no plan is a decision whose reasoning was lost; the plan is how a reviewer sees
    # WHY, and how an auditor tells a thin file from a deliberately deep one. Scoped to verdicts written
    # from the first traced run onwards, so verdicts that predate the agent are not counted against it.
    # An evidence plan is what the headless supervisor decided to gather BEFORE it looked; a walk-in has
    # no such step — the prospect is present, so the conversation gathers and reasons in one pass, and its
    # reasoning is the transcript plus decision_rationale. Restricted to the headless paths, which are the
    # ones a plan row exists for: a live verdict carries no trigger_risk_profile_id.
    checks["case_without_plan"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_records r "
        "LEFT JOIN {c}.gold.cdd_evidence_plans p USING (cdd_id) "
        "WHERE r.cdd_trigger_type IN ('onboarding','periodic_review','event_driven') "
        "  AND r.trigger_risk_profile_id IS NOT NULL "
        "  AND r.created_at >= (SELECT min(created_at) FROM {c}.gold.cdd_evidence_plans) "
        "  AND p.cdd_id IS NULL")
    # an unexplained judgement is not auditable. A review that could not RUN (fallback_used — the endpoint
    # was unreachable or throttled) legitimately has no rationale: it established nothing and says so in
    # fallback_reason, checked below. Only a review that DID run must explain itself.
    checks["completed_review_without_rationale"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_evidence_plans "
        "WHERE NOT fallback_used AND (plan_rationale IS NULL OR trim(plan_rationale) = '')")
    # a degraded case must never be silent (rule 4)
    checks["fallback_without_reason"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_evidence_plans "
        "WHERE fallback_used AND (fallback_reason IS NULL OR trim(fallback_reason) = '')")
    # the mandatory floor (AMLR Art. 20) holds for every customer a review actually EXAMINED. The agent runs
    # that floor itself, so this guards against a review concluding below it. A case whose review could not
    # run is excluded — it gathered nothing by definition, escalates unreviewed, and is counted separately.
    checks["review_below_mandatory_floor"] = scalar(
        "SELECT count(*) FROM (SELECT DISTINCT customer_id FROM {c}.gold.cdd_evidence_plans "
        "                      WHERE NOT fallback_used) p "
        "LEFT JOIN (SELECT DISTINCT customer_id FROM {c}.gold.screening_checks "
        "           WHERE transaction_id IS NULL) s USING (customer_id) "
        "LEFT JOIN (SELECT DISTINCT customer_id FROM {c}.gold.customer_profiles) f USING (customer_id) "
        "WHERE s.customer_id IS NULL OR f.customer_id IS NULL")
    # confidence is a probability; an out-of-range value means the measurement is broken
    checks["plan_confidence_out_of_range"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_evidence_plans "
        "WHERE measured_confidence IS NOT NULL AND measured_confidence NOT BETWEEN 0 AND 1")

# COMMAND ----------
# The human half of the record: a verdict routed to a person, and what that person concluded.
_DISPOSITION_CHECKS = ("disposition_without_cdd", "disposition_without_rationale",
                       "disposition_without_reviewer", "override_without_stated_verdict",
                       "closed_review_without_disposition", "statutory_fail_overridden")
if scalar("SELECT count(*) FROM {c}.gold.cdd_dispositions") == 0:
    skip("gold.cdd_dispositions is empty — no human has signed off any case here yet, so nothing asserts "
         "that a closed review carries a decision-maker's name", *_DISPOSITION_CHECKS)
else:
    # a disposition disposes OF a verdict; one pointing at no verdict explains nothing
    checks["disposition_without_cdd"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_dispositions d "
        "WHERE NOT EXISTS (SELECT 1 FROM {c}.gold.cdd_records r WHERE r.cdd_id = d.cdd_id)")
    # an unexplained or unattributed sign-off is not auditable (AMLR Art. 77): a later reader must be able
    # to see who decided and why, and neither can be reconstructed from anywhere else
    checks["disposition_without_rationale"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_dispositions "
        "WHERE rationale IS NULL OR trim(rationale) = ''")
    checks["disposition_without_reviewer"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_dispositions "
        "WHERE reviewed_by IS NULL OR trim(reviewed_by) = ''")
    # an override that does not say what it overrides TO leaves the standing verdict unknowable
    checks["override_without_stated_verdict"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_dispositions "
        "WHERE disposition_outcome = 'override' AND (human_decision IS NULL "
        "      OR human_decision NOT IN ('clear','review','fail'))")
    # THE closing invariant: a review recorded as complete must carry the judgement that closed it.
    # Scoped to verdicts from the first disposition onwards, so cases decided before any human sign-off
    # existed are not counted against it. A 'clear' that straight-through processed is excluded — it was
    # never routed to a person, which is what STP means.
    checks["closed_review_without_disposition"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_records r "
        "LEFT JOIN (SELECT DISTINCT cdd_id FROM {c}.gold.cdd_dispositions) d USING (cdd_id) "
        "WHERE r.cdd_status = 'complete' AND r.cdd_decision IN ('review','fail') "
        "  AND r.created_at >= (SELECT min(reviewed_at) FROM {c}.gold.cdd_dispositions) "
        "  AND d.cdd_id IS NULL")
    # A confirmed active designation is prohibited by AMLR, not a matter of judgement — no signature may
    # turn that fail into an onboarding. The writer refuses it; this proves none reached the record by any
    # other path.
    checks["statutory_fail_overridden"] = scalar(
        "SELECT count(*) FROM {c}.gold.cdd_dispositions d "
        "JOIN {c}.gold.cdd_records r ON r.cdd_id = d.cdd_id "
        "WHERE d.human_decision = 'clear' AND r.cdd_decision = 'fail' "
        "  AND EXISTS (SELECT 1 FROM {c}.gold.screening_checks s "
        "              WHERE s.customer_id = r.customer_id AND s.transaction_id IS NULL "
        "                AND s.list_type = 'sanctions' AND s.match_status = 'hit' "
        "                AND s.match_score = 1.0)")

# COMMAND ----------
# Reviews that could not RUN. Every one escalated with a stated reason, so nothing is silently wrong and
# the invariants above legitimately hold — which is exactly why this needs saying out loud: a run where the
# endpoint was throttled produces a page of escalations that LOOK like cautious diligence and are not
# findings at all. Reported separately, and asserted only past a threshold: the odd transient failure is
# normal operation, a cohort of them is an outage that must not read as a clean run.
_UNREVIEWED_TOLERANCE = 0.10
unreviewed = scalar("SELECT count(*) FROM {c}.gold.cdd_evidence_plans WHERE fallback_used")
reviews = scalar("SELECT count(*) FROM {c}.gold.cdd_evidence_plans")
if reviews:
    share = unreviewed / reviews
    print(f"reviews that could not run: {unreviewed} of {reviews} ({share:.0%}) — escalated unreviewed, "
          f"NOT diligence findings")
    if share > _UNREVIEWED_TOLERANCE:
        checks["unreviewed_escalations_above_tolerance"] = unreviewed

# COMMAND ----------
print(f"KYC verify — {len(checks)} invariants EVALUATED (all must be 0):")
for k, v in sorted(checks.items()):
    print(f"  {k:46} {v}")

# What this run could NOT check, said out loud. A skipped invariant is not a passing one, and a report
# listing only the checks it ran reads as complete coverage — which is how a green verify stops anybody
# looking. The run states its own coverage instead.
if skipped:
    print(f"\n{len(skipped)} invariant(s) NOT EVALUATED — UNVERIFIED, not passing:")
    for k, why in sorted(skipped.items()):
        print(f"  {k:46} {why}")

failed = {k: v for k, v in checks.items() if v}
# raise, not assert: an assertion is stripped under python -O, and this is the one statement in the file
# whose removal would turn a failing verify into a passing one.
if failed:
    raise AssertionError(f"KYC VERIFY FAILED — nonzero: {failed}")
print(f"\nKYC VERIFY PASSED — {len(checks)} invariants hold"
      + (f"; {len(skipped)} could NOT be evaluated (above)" if skipped else ""))
