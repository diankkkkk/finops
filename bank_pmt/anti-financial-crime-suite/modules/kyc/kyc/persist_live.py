"""Persist a LIVE conversational onboarding decision to the governed gold tables — via the SQL
warehouse (the intake app has no SparkSession, so it cannot use the batch ``persist.py``).

The conversational agent ends with a ``<decision>`` verdict; this writes the same governed rows the
batch pipeline writes, so a live-onboarded customer is indistinguishable from a batch-onboarded one
to every downstream reader (and passes ``verify.py``). One INSERT per table through the warehouse:

  * ``cdd_records``       — the KYC verdict (cdd_trigger_type='onboarding'), the RSK-004 trigger row.
  * ``screening_checks``  — the onboarding-time customer screens the agent ran this conversation.

Fail-loud: a decision with no ``cdd_type`` / no reasons on an adverse verdict refuses to write (an
unexplained adverse decision is not auditable) — same contract as the batch persist. The write runs
on the app's dedicated warehouse; a failure raises so the caller surfaces it (never a silent drop of
an audit record).
"""
from __future__ import annotations

import logging
import uuid

from agent_framework.schema import fq
from agent_framework.ids import new_ulid

from kyc.core.gate import resolve_verdict, verdict_after_re_review
from kyc.core.policy import next_review_months
from kyc.core.schemas import GateResult
from kyc.extract_screens import extract_risk_tier
from kyc.review_work_list import REVIEWABLE_VERDICTS

logger = logging.getLogger(__name__)

_VALID_DECISIONS = {"onboard", "escalate", "reject"}
# Why this due-diligence action happened. 'abandoned_intake' is the applicant whose conversation stopped
# without reaching a conclusion: the row exists BECAUSE the diligence is incomplete, so it must not read as
# a finished onboarding review that happens to be missing its screens.
# 'manual' is a pass a REVIEWER asked for: they read the case, judged the evidence insufficient, and sent it
# back to the agent. A different act of diligence from the onboarding review, on the same customer, so it is
# labelled differently — otherwise two rows read as two onboardings and nothing says which came from a human's
# request.
_VALID_TRIGGER_TYPES = {"onboarding", "abandoned_intake", "manual"}
_SCREEN_LIST_TYPES = {"sanctions", "pep", "watchlist", "adverse_media", "country", "fraud"}
_MATCH_STATUSES = {"no_match", "hit"}
_DOCUMENT_TYPES = {"passport", "national_id", "residence_permit", "utility_bill", "source_of_wealth",
                   "registry_extract", "corporate_registry", "edd_evidence"}
_EXTRACTION_QUALITIES = {"good", "poor", "unreadable"}
_IDV_DOC_TYPES = {"passport", "national_id", "residence_permit", "corporate_registry"}
# Which document evidences an ADDRESS. A passport establishes who somebody is and says nothing about where
# they live, so the two minimums are evidenced by different documents and are checked separately — treating
# one for the other is how a customer with no address on file reads as fully verified. These live in
# ``gold.documents`` rather than in ``customer_identity_verifications``, whose document_type enum admits only
# identity documents.
_ADDRESS_EVIDENCE_DOC_TYPES = {"utility_bill", "residence_permit", "registry_extract", "corporate_registry"}
# How a beneficial owner holds their stake: directly, or through intermediate entities.
_CONTROL_TYPES = ("direct", "indirect")
# The lane the diligence runs under, and whether its subject is a person or a company — both recorded on
# the decision row, so a lane or ownership rule can be audited for an applicant who is not in the
# customer master yet.
_SEGMENTS = {"retail_sme", "wealth", "corporate"}
_CUSTOMER_TYPES = {"individual", "legal_entity"}


def _validate_screens(screens: list[dict] | None) -> None:
    """Fail loud on any screen row this module could not write, before a single row is written."""
    for s in (screens or []):
        lt, st = s.get("list_type"), s.get("match_status")
        if lt not in _SCREEN_LIST_TYPES or st not in _MATCH_STATUSES:
            raise ValueError(f"live persist: invalid screen list_type/match_status {lt!r}/{st!r}")


def _validate_declared_owners(ownership: dict | None) -> None:
    """Fail loud on any declared owner this module could not write, before a single row is written."""
    for o in ((ownership or {}).get("beneficial_owners") or []):
        if not str(o.get("full_name") or "").strip():
            continue        # an unnamed owner is skipped at write time, not an error
        ctrl = (o.get("control_type") or "direct").strip().lower()
        if ctrl not in _CONTROL_TYPES:
            raise ValueError(f"live persist: invalid control_type {ctrl!r}")


def _gate_live(*, segment: str, customer_type: str, messages: list, screens: list[dict] | None,
               customer_id: str, ownership: dict | None = None) -> GateResult:
    """Apply the CDD gate to what THIS conversation established.

    The evidence is read from the agent's own tool results, the same way the headless paths read theirs —
    so a walk-in and a batch-reviewed customer are gated on the same facts by the same rule.

    A conversation with no messages leaves nothing to gate against, so the gate is applied to empty
    evidence: every requirement reads as unmet and the case escalates. That is the correct reading of "we
    cannot see what was done" — never a pass.
    """
    from kyc.core.gate import apply_gate, measure_evidence_confidence
    from kyc.core.required_evidence import (check_required_evidence, confirm_subjects,
                                            identity_from_messages, ubo_from_messages,
                                            wealth_depth_from_messages)
    from kyc.core.schemas import (CaseEvidence, IdentityResult, OwnershipResult,
                                  RequiredEvidenceResult, ScreenHit)

    if not messages:
        logger.error("live gate for %s has no conversation to read — every requirement reads as unmet, "
                     "so the case escalates (never a pass on an unexamined file)", customer_id)

    present, verified, address_verified = identity_from_messages(messages)
    ubo_resolved, unresolved_reason = ubo_from_messages(messages)
    tier = extract_risk_tier(messages)
    hits = [
        ScreenHit(screen_type=s["list_type"], status=s["match_status"],
                  exact_active=(s["list_type"] == "sanctions" and s.get("match_score") == 1.0),
                  matched_entry_id=s.get("matched_entry_id"))
        for s in (screens or []) if s.get("match_status") == "hit"
    ]
    # Which screens' results were actually read — hit AND clean. ``extract_screens`` records a row only
    # for a screen it could read (an errored, non-JSON or unrecognised result is skipped), so its output
    # IS the established set. A screen missing from it was never established, and the gate blocks rather
    # than reading the absence of a hit as a clean screen.
    established = frozenset(s["list_type"] for s in (screens or []) if s.get("list_type"))
    declared = [o for o in ((ownership or {}).get("beneficial_owners") or [])
                if str(o.get("full_name") or "").strip()]
    all_present, missing = check_required_evidence(
        messages, segment=segment, customer_type=customer_type,
        wealth_narrative_sufficient=wealth_depth_from_messages(messages),
        declared_owner_count=len(declared))
    # An entity's ownership is only a blocker where there is ownership to resolve; an individual has none.
    #
    # A new entity has no ownership chain on record yet — ``ownership_lookup`` reads the edges a resolution
    # run WROTE, and for a walk-in those are written from this conversation only after the decision. So the
    # registry walk cannot run, and reading its absence as "ownership unresolved" tells a reviewer the
    # opposite of what happened: the applicant named every owner. What the conversation established is the
    # declared ownership block, so the gate reads that — recorded as ``declared``, a WEAKER basis than a
    # resolved chain, which rides into the reason so a reviewer sees how the owners were established.
    # Declared ownership never clears the case on its own: corporate always goes to a human (KYC-012).
    ownership_result = OwnershipResult()
    if customer_type == "legal_entity":
        if ubo_resolved is not None:
            ownership_result = OwnershipResult(ubo_resolved=ubo_resolved,
                                               unresolved_reason=unresolved_reason,
                                               resolution_basis="registry_walk")
        elif declared:
            ownership_result = OwnershipResult(
                ubo_resolved=True, resolution_basis="declared",
                identified_ubos=tuple(str(o["full_name"]).strip() for o in declared))
        else:
            ownership_result = OwnershipResult(
                ubo_resolved=False,
                unresolved_reason="no beneficial owner was established for this entity")
    # ``evidence_checked`` says whether the sufficiency check had a conversation to read at all — not
    # whether it came back clean. An unexamined file must not measure as confidently as an examined one,
    # so an empty transcript carries the unchecked deduction (fail-closed).
    confidence = measure_evidence_confidence(
        {"id_present": present, "id_verified": verified, "risk_classification": tier,
         "ubo_unresolved": ownership_result.ubo_resolved is False},
        screen_hit_count=len(hits), evidence_checked=bool(messages))
    return apply_gate(CaseEvidence(
        customer_id=customer_id, segment=segment,
        identity=IdentityResult(verified=verified, document_present=present,
                                address_verified=address_verified),
        screens=hits, screens_established=established,
        required_evidence=RequiredEvidenceResult(all_present=all_present, missing=missing),
        ownership=ownership_result, risk_classification=tier, measured_confidence=confidence,
        # What every check was performed ON, beside the same value read off the identity document's
        # machine-readable zone. The first of each pair is an argument the agent filled in; the second is
        # not, which is what lets the gate confirm each check was performed on this customer.
        #
        # The owner count is confirmed against the OWNERS THIS CONVERSATION DECLARED — the same list the
        # beneficial-owner rows are written from — so a tier scored against a different structure than the
        # one on file cannot pass. An individual declares none, which is 0 and true of them.
        subjects=confirm_subjects(messages, segment=segment, owner_count=len(declared))))


def write_document_live(*, catalog: str, warehouse_id: str, customer_id: str, document_type: str,
                        document_path: str, parsed_fields: str | None, extraction_quality: str,
                        workspace_client=None) -> str:
    """Append one ``gold.documents`` row for an uploaded+parsed document (via the warehouse; the app
    has no Spark). Returns the generated document_id. Fail-loud on a bad enum / missing path."""
    from agent_framework.sql import run_query, safe_identifier

    if document_type not in _DOCUMENT_TYPES:
        raise ValueError(f"write_document_live: invalid document_type {document_type!r}")
    if extraction_quality not in _EXTRACTION_QUALITIES:
        raise ValueError(f"write_document_live: invalid extraction_quality {extraction_quality!r}")
    if not (customer_id and document_path):
        raise ValueError("write_document_live: customer_id and document_path required (AMLR Art. 77 copy)")
    cat = safe_identifier(catalog, what="catalog")
    document_id = str(uuid.uuid4())
    run_query(
        f"""INSERT INTO {fq(cat, 'gold', 'documents')}
        (document_id, customer_id, document_type, document_path, parsed_fields, extraction_quality,
         uploaded_at)
        VALUES (:doc_id, :cid, :dtype, :path, parse_json(:parsed), :quality, current_timestamp())""",
        warehouse_id=warehouse_id, workspace_client=workspace_client,
        parameters=[
            {"name": "doc_id", "value": document_id, "type": "STRING"},
            {"name": "cid", "value": customer_id, "type": "STRING"},
            {"name": "dtype", "value": document_type, "type": "STRING"},
            {"name": "path", "value": document_path, "type": "STRING"},
            # parsed_fields is VARIANT; parse_json(NULL) is NULL, so an unreadable doc stores NULL
            {"name": "parsed", "value": parsed_fields, "type": "STRING"},
            {"name": "quality", "value": extraction_quality, "type": "STRING"},
        ])
    return document_id


def write_identity_verification_live(*, catalog: str, warehouse_id: str, customer_id: str,
                                     document_id: str, document_type: str, outcome: str,
                                     verification_score: float | None, workspace_client=None) -> None:
    """Append one ``customer_identity_verifications`` row from a REAL document parse
    (verification_source='document_ai'). Fail-loud on a bad enum. This is what replaces the batch's
    fabricated 'manual'/'verified' — the outcome + score come from the parse, not a hardcode."""
    from agent_framework.sql import run_query, safe_identifier

    if outcome not in ("verified", "failed"):
        raise ValueError(f"identity verification: outcome must be verified|failed, got {outcome!r}")
    if document_type not in _IDV_DOC_TYPES:
        raise ValueError(f"identity verification: invalid document_type {document_type!r}")
    if not customer_id:
        raise ValueError("identity verification: customer_id required")
    cat = safe_identifier(catalog, what="catalog")
    score = None if verification_score is None else f"{float(verification_score):.4f}"
    run_query(
        f"""INSERT INTO {fq(cat, 'gold', 'customer_identity_verifications')}
        (verification_id, customer_id, document_id, document_type, document_number, issuing_country,
         expiry_date, verification_outcome, verification_source, verification_model_version,
         verification_score, verified_at)
        VALUES (:vid, :cid, :doc_id, :dtype, NULL, NULL, NULL, :outcome, 'document_ai',
                'ai_parse_document', CAST(:score AS DECIMAL(5,4)), current_timestamp())""",
        warehouse_id=warehouse_id, workspace_client=workspace_client,
        parameters=[
            {"name": "vid", "value": str(uuid.uuid4()), "type": "STRING"},
            {"name": "cid", "value": customer_id, "type": "STRING"},
            {"name": "doc_id", "value": document_id, "type": "STRING"},
            {"name": "dtype", "value": document_type, "type": "STRING"},
            {"name": "outcome", "value": outcome, "type": "STRING"},
            {"name": "score", "value": score, "type": "STRING"},
        ])


# segment → the purpose-and-nature declaration the batch writes (modules/kyc/orchestration/
# batch_onboard._profile_pass). Kept identical so a live-onboarded customer's customer_profiles row
# matches a batch-onboarded one field-for-field (a decided customer must have a profile — verify.py's
# decided_without_profile). Free-text purpose + source-of-funds by lane; volume/currency left NULL
# (the conversational agent doesn't structure a declared monthly volume).
_PROFILE_BY_SEGMENT = {
    "wealth": ("Wealth management and private banking",
               "Accumulated wealth (business sale, investments, inheritance)"),
    "corporate": ("Corporate treasury, trade, and clearing", "Operating revenue"),
    "retail_sme": ("Everyday banking and business payments", "Salary / business income"),
}


def write_profile_live(*, catalog: str, warehouse_id: str, customer_id: str, segment: str,
                       workspace_client=None) -> None:
    """Append one ``gold.customer_profiles`` purpose-and-nature declaration (AMLR Art. 25) for the
    live-onboarded customer — the same segment-derived declaration the batch writes, so a decided
    customer always has a profile (verify.py's decided_without_profile). Fail-loud on missing id."""
    from agent_framework.sql import run_query, safe_identifier

    if not customer_id:
        raise ValueError("write_profile_live: customer_id required")
    purpose, sof = _PROFILE_BY_SEGMENT.get(segment, _PROFILE_BY_SEGMENT["retail_sme"])
    cat = safe_identifier(catalog, what="catalog")
    run_query(
        f"""INSERT INTO {fq(cat, 'gold', 'customer_profiles')}
        (profile_id, customer_id, intended_purpose, expected_transaction_pattern,
         expected_monthly_volume, declared_currency, source_of_funds_declared, declared_at)
        VALUES (:pid, :cid, :purpose, NULL, NULL, NULL, :sof, current_timestamp())""",
        warehouse_id=warehouse_id, workspace_client=workspace_client,
        parameters=[
            {"name": "pid", "value": str(uuid.uuid4()), "type": "STRING"},
            {"name": "cid", "value": customer_id, "type": "STRING"},
            {"name": "purpose", "value": purpose, "type": "STRING"},
            {"name": "sof", "value": sof, "type": "STRING"},
        ])


def write_beneficial_owners_live(*, catalog: str, warehouse_id: str, legal_entity_customer_id: str,
                                 owners: list[dict], workspace_client=None) -> int:
    """Persist the beneficial owners the customer DECLARED this conversation (AMLR Arts. 51-68) — one
    current ``beneficial_owners`` version per owner + one ``ownership_structures`` edge (owner → the
    company) under a shared resolution run. ``relationship_source='customer_declaration'`` (that is
    the live source; register verification is a later EDD step). Returns the number of owners written.

    ``owners`` is a list of ``{full_name, ownership_percentage, control_type, nationality}`` from the
    parsed ``<ownership>`` block. Fail-loud on a bad control_type or a missing name — a fabricated or
    malformed owner must never enter the audit record."""
    from agent_framework.sql import run_query, safe_identifier

    if not legal_entity_customer_id:
        raise ValueError("write_beneficial_owners_live: legal_entity_customer_id required")
    clean = [o for o in (owners or []) if (o.get("full_name") or "").strip()]
    if not clean:
        return 0
    cat = safe_identifier(catalog, what="catalog")
    resolution_id = str(uuid.uuid4())
    # The whole set is validated before any of it is written: rejecting owner 3 halfway through would leave
    # owners 1-2 in the audit record as though the resolution had found only those — a different, and wrong,
    # ownership picture rather than a failed write. Callers validate earlier too; this stands on its own so
    # the guarantee belongs to the writer rather than to remembering to call it.
    _validate_declared_owners({"beneficial_owners": clean})
    # The new generation is written FIRST, and the previous one closed only once all of it has landed. The
    # table is effective-dated and every reader takes ``effective_to IS NULL`` as "the ownership picture now",
    # so both generations have to be current for as long as the write is in flight, and exactly one of them
    # afterwards.
    #
    # The ordering is what decides how a half-finished write reads, and there is no transaction available to
    # avoid the question: these are separate statements on a SQL warehouse. Closing first and failing midway
    # would leave the entity with some of its owners or none — a company that reads as having no beneficial
    # owner at all, which is indistinguishable from a resolved, clean file. Writing first and failing midway
    # leaves the OLD picture still current beside a partial new one: over-inclusive, visibly contradictory,
    # and repairable. Wrong in the direction that shows.
    #
    # Closing rather than deleting is what keeps the history: the earlier version stays queryable as what was
    # declared at the time, which is the record an auditor reconstructs a past decision from.
    written = 0
    version_ids: list[str] = []
    for o in clean:
        ctrl = (o.get("control_type") or "direct").strip().lower()
        name = o["full_name"].strip()
        bo_id = str(uuid.uuid4())
        pct = o.get("ownership_percentage")
        pct_str = None if pct is None else f"{float(pct):.2f}"
        nat = (o.get("nationality") or "").strip()
        nats_expr = "array(:nat)" if nat else "array()"
        version_id = str(uuid.uuid4())
        version_ids.append(version_id)
        run_query(
            f"""INSERT INTO {fq(cat, 'gold', 'beneficial_owners')}
            (beneficial_owner_version_id, beneficial_owner_id, legal_entity_customer_id,
             beneficial_owner_customer_id, full_name, date_of_birth, nationalities,
             ownership_percentage, control_type, relationship_source, effective_from, effective_to)
            VALUES (:vid, :boid, :leid, NULL, :name, NULL, {nats_expr},
                    CAST(:pct AS DECIMAL(5,2)), :ctrl, 'customer_declaration',
                    current_timestamp(), NULL)""",
            warehouse_id=warehouse_id, workspace_client=workspace_client,
            parameters=[
                {"name": "vid", "value": version_id, "type": "STRING"},
                {"name": "boid", "value": bo_id, "type": "STRING"},
                {"name": "leid", "value": legal_entity_customer_id, "type": "STRING"},
                {"name": "name", "value": name, "type": "STRING"},
                {"name": "pct", "value": pct_str, "type": "STRING"},
                {"name": "ctrl", "value": ctrl, "type": "STRING"},
            ] + ([{"name": "nat", "value": nat, "type": "STRING"}] if nat else []))
        # one ownership edge: this owner (parent) → the company (child). chain_depth 1 = direct.
        # A declared owner with no percentage is a control-limb owner (AMLR Art. 53) — they were named as an
        # owner, and a stake is what they did not give. Recording the edge without that limb would make it
        # resolve to nobody when the chain is read back, so a company whose owners are all undisclosed-stake
        # would report as having no beneficial owner at all rather than as having declared ones.
        # A declaration never asserts a nominee holding: the customer is naming who owns them, so nothing
        # here establishes concealment either way.
        run_query(
            f"""INSERT INTO {fq(cat, 'gold', 'ownership_structures')}
            (structure_id, resolution_id, legal_entity_customer_id, parent_party_id, parent_party_name,
             parent_party_type, child_party_id, child_party_name, child_party_type,
             ownership_percentage, control_via_other_means, is_nominee, chain_depth, resolved_at)
            VALUES (:sid, :rid, :leid, :pid, :name, 'individual', :leid, :leid, 'legal_entity',
                    CAST(:pct AS DECIMAL(5,2)), :ctrl_limb, false, :depth, current_timestamp())""",
            warehouse_id=warehouse_id, workspace_client=workspace_client,
            parameters=[
                {"name": "sid", "value": str(uuid.uuid4()), "type": "STRING"},
                {"name": "rid", "value": resolution_id, "type": "STRING"},
                {"name": "leid", "value": legal_entity_customer_id, "type": "STRING"},
                {"name": "pid", "value": bo_id, "type": "STRING"},
                {"name": "name", "value": name, "type": "STRING"},
                {"name": "pct", "value": pct_str, "type": "STRING"},
                {"name": "ctrl_limb", "value": "true" if pct_str is None else "false",
                 "type": "BOOLEAN"},
                {"name": "depth", "value": "2" if ctrl == "indirect" else "1", "type": "INT"},
            ])
        written += 1

    # Now the whole new generation is on file, close the previous one — every current version for this entity
    # EXCEPT the ones just written. Identified by version id rather than by a timestamp cutoff, because a
    # cutoff has to be some clock's idea of "before this write", and the warehouse's clock, this process's, and
    # the row timestamps are three different things: a boundary off by a second either closes what was just
    # written or leaves an old row current. The ids are exact and need no clock at all.
    placeholders = ", ".join(f":v{i}" for i in range(len(version_ids)))
    run_query(
        f"""UPDATE {fq(cat, 'gold', 'beneficial_owners')}
        SET effective_to = current_timestamp()
        WHERE legal_entity_customer_id = :leid AND effective_to IS NULL
          AND beneficial_owner_version_id NOT IN ({placeholders})""",
        warehouse_id=warehouse_id, workspace_client=workspace_client,
        parameters=[{"name": "leid", "value": legal_entity_customer_id, "type": "STRING"}]
        + [{"name": f"v{i}", "value": v, "type": "STRING"} for i, v in enumerate(version_ids)])
    return written


def persist_live_decision(*, catalog: str, warehouse_id: str, customer_id: str, segment: str,
                          decision: dict, screens: list[dict] | None = None,
                          ownership: dict | None = None, messages: list | None = None,
                          customer_type: str = "individual",
                          cdd_trigger_type: str = "onboarding",
                          workspace_client=None) -> dict:
    """Write the live decision (+ its onboarding screens + purpose-and-nature profile) to the governed
    gold tables.

    ``decision`` is the parsed ``<decision>`` block: recommendation, confidence_score, risk_rating,
    evidence_summary. ``screens`` is an optional list of ``{list_type, match_status, matched_entry_id,
    match_score, screened_against_version}`` the agent gathered. ``messages`` is the conversation, from
    which the gate reads what the agent's own tools established. Returns ``{"cdd_id", "screens_written",
    "profile_written"}``. Raises on an invalid decision or a warehouse error (fail-loud — an audit row is
    never silently dropped).

    The agent's ``recommendation`` is its conclusion, not the verdict: the same gate the headless paths
    apply decides whether it stands (KYC-011/012 hold structurally rather than by prompt compliance), and
    supplies the depth, the confidence and the reviewer. Without ``messages`` there is no evidence to gate
    against, so the case escalates — a walk-in is never straight-throughed on an unexamined file.

    All values are BOUND parameters (:name), never string-interpolated — the same row an auditor
    trusts must not be forgeable via a crafted customer name/id. Enums are validated fail-loud.
    """
    from agent_framework.sql import run_query, safe_identifier
    from kyc.core.required_evidence import agent_authored

    # Everything below reads the transcript for what the review established, so the applicant's own turns
    # are dropped here, once, at the boundary — a reader added later cannot forget to do it and cannot be
    # fed by the person under diligence.
    messages = agent_authored(messages or [])
    rec = (decision.get("recommendation") or "").strip()
    if cdd_trigger_type not in _VALID_TRIGGER_TYPES:
        raise ValueError(f"live persist: invalid cdd_trigger_type {cdd_trigger_type!r}")
    if rec not in _VALID_DECISIONS:
        raise ValueError(f"live persist: invalid cdd_decision {rec!r}")
    if not customer_id:
        raise ValueError("live persist: customer_id required")
    evidence = decision.get("evidence_summary") or ""
    if rec in ("escalate", "reject") and not evidence.strip():
        raise ValueError(f"live persist: a {rec} decision must carry an evidence_summary (audit)")
    # Validate every part of the record before writing any of it. These tables have no shared transaction,
    # so a value rejected partway through leaves a decided case whose supporting rows are missing — and a
    # decision row is exactly the part that must never stand alone. Checking the whole record up front
    # turns that into a clean refusal to record anything, which the caller logs and a sweep can retry.
    if segment not in _SEGMENTS:
        raise ValueError(f"live persist: invalid segment {segment!r}")
    if customer_type not in _CUSTOMER_TYPES:
        raise ValueError(f"live persist: invalid customer_type {customer_type!r}")
    _validate_screens(screens)
    _validate_declared_owners(ownership)

    cat = safe_identifier(catalog, what="catalog")
    # The gate, on the evidence THIS conversation produced. The agent's recommendation is its conclusion;
    # the gate decides whether it stands, exactly as on the headless paths — so KYC-011 (retail/SME
    # low-risk straight-through) and KYC-012 (wealth/corporate always human) hold structurally rather than
    # by the model following its prompt, and only a confirmed designation can end a case adversely.
    gate = _gate_live(segment=segment, customer_type=customer_type, messages=messages or [],
                      screens=screens, customer_id=customer_id, ownership=ownership)
    verdict, blocked = resolve_verdict(rec, gate)
    # A pass a reviewer asked for (cdd_trigger_type='manual') is a re-review, and a re-review may not clear on
    # its own: the reviewer's request for more evidence is free text the gate cannot fully read, so a second
    # pass clearing the gate does not prove the specific doubt was answered. Turn a re-review 'clear' into a
    # 'review' and hand it back to the person, who decides. This only ever fires after a human is already in
    # the loop, so it removes no straight-through processing.
    verdict = verdict_after_re_review(verdict, is_re_review=(cdd_trigger_type == "manual"))
    cdd_type = gate.cdd_type
    confidence = gate.confidence
    # cdd_status is the WORK lifecycle, and what decides it is whether a PERSON still owes this case a
    # decision — the same question that puts a verdict on the reviewer's queue, read from the same set. Only a
    # 'clear' finishes by itself: that is what straight-through processing means. A 'fail' does not, however
    # final it sounds — it is queued, it suspends its graph at the human step, and a reviewer has to sign it —
    # so recording it as complete claimed a judgement nobody had made, and the closing invariant counted every
    # such row as a review closed without its disposition.
    cdd_status = "in_progress" if verdict in REVIEWABLE_VERDICTS else "complete"
    # Routing follows the lane, not the model: wealth to an advisor, corporate to an analyst. A case the
    # gate PASSED but that still goes to a human — the agent asked to reject, which only a human may do —
    # has no lane reviewer, so it goes to the general queue rather than to nobody. Every verdict a person is
    # owed a decision on gets a queue, not only 'review': a confirmed sanctions fail resolves no lane
    # reviewer at all, so keying on 'review' alone queued it to nobody.
    reviewer = gate.routed_to or ("reviewer" if verdict in REVIEWABLE_VERDICTS else None)
    # Machine 'why' (rule 7): the agent's evidence_summary plus why the gate blocked (or the basis it
    # passed on), distinct from a later human disposition.
    reasons = gate.block_reasons or ([gate.pass_basis] if gate.pass_basis else [])
    decision_rationale = "; ".join([p for p in (evidence.strip(), "; ".join(reasons)) if p]) or None
    # Review interval (months) for the tier the GATE resolved — only on a COMPLETED row, because the interval
    # counts from a completion; a case still owed a human decision has none to count from.
    band = extract_risk_tier(messages or [])
    review_months = next_review_months(band) if (band and cdd_status == "complete") else None

    # cdd_id is a ULID (time-sortable) so v_cdd_current's completed_at tie-break resolves to the real
    # latest row. trigger_risk_profile_id is NULL on the live path: the live score is read from the
    # endpoint tier, not persisted here, so there is no profile id to pin yet.
    cdd_id = new_ulid()
    # Keyed on the STATUS, so the timestamp cannot contradict it. Keyed on the verdict, a 'fail' was written
    # in_progress AND stamped as completed — a row that is simultaneously open and finished.
    completed_expr = "current_timestamp()" if cdd_status == "complete" else "NULL"
    review_expr = "NULL" if review_months is None else f"add_months(current_date(), {int(review_months)})"
    run_query(
        f"""INSERT INTO {fq(cat, 'gold', 'cdd_records')}
        (cdd_id, customer_id, cdd_type, cdd_trigger_type, trigger_screening_id, trigger_alert_id,
         trigger_risk_profile_id, cdd_status, cdd_decision, decision_confidence, completed_at,
         next_review_date, decision_rationale, agent_recommendation, blocked_by_gate, reviewer,
         segment_reviewed, customer_type_reviewed, created_at, updated_at)
        VALUES (:cdd_id, :cid, :cdd_type, :trigger_type, NULL, NULL, NULL, :cdd_status, :rec,
                CAST(:conf AS DECIMAL(4,3)), {completed_expr}, {review_expr}, :rationale,
                :agent_rec, CAST(:blocked AS BOOLEAN), :reviewer, :segment, :ctype,
                current_timestamp(), NULL)""",
        warehouse_id=warehouse_id, workspace_client=workspace_client,
        parameters=[
            {"name": "cdd_id", "value": cdd_id, "type": "STRING"},
            {"name": "cid", "value": customer_id, "type": "STRING"},
            {"name": "cdd_type", "value": cdd_type, "type": "STRING"},
            {"name": "trigger_type", "value": cdd_trigger_type, "type": "STRING"},
            # The lane and the subject type this diligence was conducted under. Recorded on the decision
            # because an applicant being onboarded is not in the customer master yet, so a lane rule read
            # by joining to it cannot be checked for exactly the cases it governs.
            {"name": "segment", "value": segment, "type": "STRING"},
            {"name": "ctype", "value": customer_type, "type": "STRING"},
            {"name": "cdd_status", "value": cdd_status, "type": "STRING"},
            {"name": "rec", "value": verdict, "type": "STRING"},
            {"name": "conf", "value": None if confidence is None else f"{float(confidence):.3f}",
             "type": "STRING"},
            {"name": "rationale", "value": decision_rationale, "type": "STRING"},
            # What the agent concluded, beside whether the gate would carry it — so a live row says who
            # decided, and a refusal is visible to the reviewer who picks the case up.
            {"name": "agent_rec", "value": rec, "type": "STRING"},
            {"name": "blocked", "value": "true" if blocked else "false", "type": "STRING"},
            {"name": "reviewer", "value": reviewer, "type": "STRING"},
        ])

    # The control's own record (GOV-005): what the gate ALLOWED, beside what the conversation DID. On a
    # straight-through walk-in this is the evidence that a deterministic rule authorised an automated
    # decision — policy_id stays NULL until the registry mirrors the enforced text (GOV-007).
    run_query(
        f"""INSERT INTO {fq(cat, 'audit', 'compliance_checks')}
        (check_id, case_id, customer_id, policy_id, check_type, check_result, block_reason, checked_at)
        VALUES (:check_id, NULL, :cid, NULL, 'account_creation', :result, :reason, current_timestamp())""",
        warehouse_id=warehouse_id, workspace_client=workspace_client,
        parameters=[
            {"name": "check_id", "value": str(uuid.uuid4()), "type": "STRING"},
            {"name": "cid", "value": customer_id, "type": "STRING"},
            {"name": "result", "value": gate.result, "type": "STRING"},
            {"name": "reason", "value": "; ".join(gate.block_reasons) or None, "type": "STRING"},
        ])

    # onboarding-time customer screens (transaction_id NULL) — so the live customer passes verify's
    # "decided_without_screens" check, same as a batch customer. Enums validated fail-loud.
    written = 0
    for s in (screens or []):
        lt, st = s.get("list_type"), s.get("match_status")
        mscore = s.get("match_score")
        run_query(
            f"""INSERT INTO {fq(cat, 'gold', 'screening_checks')}
            (screening_id, customer_id, transaction_id, list_type, screened_against_version,
             matched_entry_id, match_score, match_status, screening_verdict, screened_at)
            VALUES (:sid, :cid, NULL, :lt, :ver, :mid, CAST(:mscore AS DECIMAL(5,4)), :st, NULL,
                    current_timestamp())""",
            warehouse_id=warehouse_id, workspace_client=workspace_client,
            parameters=[
                {"name": "sid", "value": str(uuid.uuid4()), "type": "STRING"},
                {"name": "cid", "value": customer_id, "type": "STRING"},
                {"name": "lt", "value": lt, "type": "STRING"},
                {"name": "ver", "value": s.get("screened_against_version"), "type": "STRING"},
                {"name": "mid", "value": s.get("matched_entry_id"), "type": "STRING"},
                {"name": "mscore", "value": None if mscore is None else f"{float(mscore):.4f}",
                 "type": "STRING"},
                {"name": "st", "value": st, "type": "STRING"},
            ])
        written += 1

    # purpose-and-nature declaration (AMLR Art. 25) — a decided customer must have a profile, same as batch.
    write_profile_live(catalog=catalog, warehouse_id=warehouse_id, customer_id=customer_id,
                       segment=segment, workspace_client=workspace_client)

    # beneficial owners the corporate customer declared (AMLR Arts. 51-68) — the live corporate lane's
    # audit trail. Individuals / an absent ownership block write nothing.
    bos_written = 0
    if ownership and ownership.get("beneficial_owners"):
        bos_written = write_beneficial_owners_live(
            catalog=catalog, warehouse_id=warehouse_id, legal_entity_customer_id=customer_id,
            owners=ownership["beneficial_owners"], workspace_client=workspace_client)

    # Everything a caller needs to act on the verdict WITHOUT re-reading it. The review work list is built
    # from these fields, and a caller forced to re-query for the customer or the depth would either issue a
    # second warehouse read or quietly enqueue an incomplete row.
    return {"cdd_id": cdd_id, "customer_id": customer_id, "screens_written": written,
            "profile_written": True, "beneficial_owners_written": bos_written,
            # what was RECORDED, which is not always what the agent proposed — the caller logs both
            "cdd_decision": verdict, "blocked_by_gate": blocked,
            "cdd_type": cdd_type, "routed_to": gate.routed_to, "segment": segment,
            "confidence": str(confidence),
            # WHY a human is needed, in the gate's own words. Returned rather than re-derived by the caller so
            # the reason a case pack states and the reason the audit row carries are the same string — a second
            # implementation of "why was this escalated" is a second thing that can disagree.
            "block_reasons": list(gate.block_reasons),
            "block_kind": gate.block_kind}


def missing_mandatory_diligence(*, catalog: str, warehouse_id: str, customer_id: str,
                                customer_type: str | None = None, workspace_client=None) -> list[str]:
    """Which parts of the CDD minimum this customer's record does NOT evidence, read from the fact tables.

    The AMLR Arts. 20-24 minimum, and nothing beyond it: identity verified, address verified, every mandatory
    screen actually run, risk scored, and for a legal entity a resolved beneficial owner. Deliberately NOT
    the gate's full block list — a PEP hit or a thin source of wealth is a judgement a reviewer is entitled
    to make, while these are facts about whether the work was performed at all.

    Read from the tables rather than from the verdict's stored reasons for two reasons. The reasons are prose,
    which cannot be checked; and they are a snapshot of the case when the machine looked, so a gap the
    reviewer has since closed would still refuse them. Re-reading means the way past a refusal is to obtain
    the evidence.

    Fails CLOSED: any error reading a fact propagates, because an unreadable record is indistinguishable from
    an empty one and treating the two alike is how a case with no diligence at all reads as fully evidenced.
    """
    from agent_framework.sql import run_query, safe_identifier

    from kyc.core.policy import MANDATORY_SCREEN_TYPES

    if not customer_id:
        raise ValueError("missing_mandatory_diligence: customer_id required")
    cat = safe_identifier(catalog, what="catalog")

    def query(sql: str) -> list:
        return run_query(sql, warehouse_id=warehouse_id, workspace_client=workspace_client,
                         parameters=[{"name": "cust", "value": customer_id, "type": "STRING"}])

    gaps: list[str] = []

    # Identity: a PASSED verification of an identity document. A 'failed' verification is not evidence of
    # identity, so the outcome is part of the condition rather than something read afterwards.
    verified_docs = {r[0] for r in query(
        f"""SELECT DISTINCT document_type FROM {fq(cat, 'gold', 'customer_identity_verifications')}
             WHERE customer_id = :cust AND verification_outcome = 'verified'""") }
    if not (verified_docs & _IDV_DOC_TYPES):
        gaps.append("identity has not been verified (no passed verification of an identity document)")

    # Address: a READABLE proof-of-address document on file. Read from ``documents`` because that is where a
    # proof of address lives, and required to be readable because a document nobody could extract establishes
    # nothing — the same reading the gate applies to an unread screen.
    address_docs = {r[0] for r in query(
        f"""SELECT DISTINCT document_type FROM {fq(cat, 'gold', 'documents')}
             WHERE customer_id = :cust AND extraction_quality IN ('good', 'poor')""")}
    if not (address_docs & _ADDRESS_EVIDENCE_DOC_TYPES):
        gaps.append("address has not been evidenced (no readable proof of address on file)")

    # Every mandatory screen must have been RUN. Its result may be a hit — that is a judgement for the
    # reviewer — but a screen nobody performed leaves nothing to judge.
    screened = {r[0] for r in query(
        f"""SELECT DISTINCT list_type FROM {fq(cat, 'gold', 'screening_checks')}
             WHERE customer_id = :cust AND transaction_id IS NULL""")}
    for t in sorted(MANDATORY_SCREEN_TYPES - screened):
        gaps.append(f"the mandatory {t} screen was never run")

    if not query(
            f"""SELECT 1 FROM {fq(cat, 'gold', 'customer_risk_profiles')}
                 WHERE customer_id = :cust AND scoring_role = 'champion' LIMIT 1"""):
        gaps.append("risk has never been scored by the Risk Engine")

    # Ownership applies to a legal entity only. Keyed on the TYPE rather than on the segment: a corporate
    # lane holds individuals too (a director onboarded alongside their company), and demanding beneficial
    # owners of a natural person would refuse a clear that is perfectly evidenced.
    #
    # The type comes from the caller, which reads it off the verdict row (``customer_type_reviewed``) — the
    # snapshot of what this diligence was actually conducted on. That is also the only place it exists for an
    # applicant, who is not in the customer master until they are onboarded.
    if customer_type == "legal_entity":
        if not query(
                f"""SELECT 1 FROM {fq(cat, 'gold', 'beneficial_owners')}
                     WHERE legal_entity_customer_id = :cust AND effective_to IS NULL LIMIT 1"""):
            gaps.append("beneficial ownership has not been resolved (no current owner recorded)")
    elif customer_type is None:
        # Fail CLOSED. Not knowing whether this is a company is not the same as knowing it is a person, and
        # reading the second from the first is how an unowned entity clears with no ownership check at all.
        gaps.append("the subject type of this diligence is unknown, so whether beneficial ownership had to "
                    "be resolved cannot be established")

    return gaps


# ── cdd_dispositions (event, append-only) — a human's judgement of a machine verdict ─────────────
def write_disposition_live(*, catalog: str, warehouse_id: str, cdd_id: str, outcome: str,
                           reviewer: str, rationale: str, human_decision: str | None = None,
                           workspace_client=None) -> dict:
    """Record a reviewer's disposition of one CDD verdict, and close the review where it concludes it.

    This is the CLOSING write of the human review path. Without it a case that a verdict routed to a person
    stays ``in_progress`` forever: the machine's "a human must decide" is recorded, and what the human
    decided has nowhere to live.

    Two things change, and they must not diverge:

      * a new ``gold.cdd_dispositions`` row — the person's judgement, append-only, carrying the machine
        verdict AS FOUND so a later reader sees the disagreement without reconstructing it;
      * ``cdd_records.cdd_status`` → ``complete``, where the disposition concludes the review.

    ``cdd_records.cdd_decision`` is deliberately NOT updated. The machine's verdict is an as-found record an
    auditor is entitled to see (rule 7); an override is expressed by the disposition row carrying a
    different ``human_decision``, never by erasing what the machine said. Status is lifecycle rather than
    judgement, so moving it is a different act from rewriting the verdict.

    Ordered so a partial write cannot mislead: the verdict is read back from the record (never trusted from
    the caller), the statutory-prohibition rule is applied, the disposition is INSERTed, and only then does
    the status move. A failure between the two leaves an OPEN review with its disposition recorded — visible
    and safely re-runnable — rather than a closed review nobody signed.

    Returns the disposition id, the verdict that now stands, whether the review is concluded, and whether it
    sends the case back to the agent for more diligence.
    """
    from agent_framework.sql import run_query, safe_identifier

    from kyc.core.disposition import (CONCLUDING_OUTCOMES_SQL, SENIOR_APPROVAL, AlreadyDisposed,
                                      FourEyesRefusal, MandatoryDiligenceMissing, concludes_review,
                                      duplicate_conclusion_refusal, override_refusal, reopens_diligence,
                                      resulting_verdict, unevidenced_clear_refusal)

    if not cdd_id:
        raise ValueError("write_disposition_live: cdd_id required — a disposition disposes OF a verdict")
    if not (reviewer or "").strip():
        raise ValueError(
            "write_disposition_live: reviewer required — an unattributed sign-off is not a sign-off "
            "(AMLR Art. 77 record-keeping)")
    if not (rationale or "").strip():
        raise ValueError(
            "write_disposition_live: rationale required — a disposition with no stated reason cannot be "
            "reviewed by anybody afterwards, which is the purpose of recording it")

    cat = safe_identifier(catalog, what="catalog")

    # The machine verdict is READ from the record rather than taken from the caller: a UI holding a stale
    # copy would otherwise record a disagreement with a verdict that no longer exists, and the disposition
    # would misstate what was overridden.
    # customer_type_reviewed rides along: it is the subject type this diligence was conducted on, snapshotted
    # beside the verdict, and the only place it exists for an applicant who is not yet in the customer master.
    rows = run_query(
        f"""SELECT cdd_decision, cdd_status, customer_id, customer_type_reviewed
              FROM {fq(cat, 'gold', 'cdd_records')} WHERE cdd_id = :cid""",
        warehouse_id=warehouse_id, workspace_client=workspace_client,
        parameters=[{"name": "cid", "value": cdd_id, "type": "STRING"}])
    if not rows:
        raise ValueError(f"write_disposition_live: no cdd_records row for cdd_id {cdd_id!r}")
    system_decision, current_status, customer_id = rows[0][0], rows[0][1], rows[0][2]
    customer_type_reviewed = rows[0][3]
    if system_decision is None:
        raise ValueError(
            f"write_disposition_live: cdd_id {cdd_id!r} carries no verdict to dispose of — a review that "
            f"reached no conclusion cannot be signed off")

    # What is already concluded on this verdict, and by whom, so the rule below can tell a duplicate
    # sign-off from the second signature the four-eyes control asks for. The LATEST conclusion, because that
    # is the one a new signature sits on top of.
    #
    # A NON-concluding outcome skips this entirely: a reroute or a request for more evidence is a step in an
    # open review, and several may legitimately follow one another.
    if concludes_review(outcome):
        prior = run_query(
            f"""SELECT disposition_outcome, reviewed_by FROM {fq(cat, 'gold', 'cdd_dispositions')}
                 WHERE cdd_id = :cid AND disposition_outcome IN ({CONCLUDING_OUTCOMES_SQL})
                 ORDER BY reviewed_at DESC, disposition_id DESC LIMIT 1""",
            warehouse_id=warehouse_id, workspace_client=workspace_client,
            parameters=[{"name": "cid", "value": cdd_id, "type": "STRING"}])
        prior_outcome = prior[0][0] if prior else None
        prior_reviewer = prior[0][1] if prior else None
        refusal = duplicate_conclusion_refusal(outcome=outcome, prior_outcome=prior_outcome,
                                               prior_reviewer=prior_reviewer, reviewer=reviewer)
        if refusal:
            # Two different refusals, because they ask the reviewer for two different things. A senior
            # signature refused for being the FIRST signer's own is a case still awaiting a genuine second
            # pair of eyes — that person must fetch a colleague. Anything else is a case already settled,
            # and the person is simply too late.
            if outcome == SENIOR_APPROVAL:
                raise FourEyesRefusal(f"{cdd_id}: {refusal}")
            raise AlreadyDisposed(f"{cdd_id}: {refusal}")

    # A statutory prohibition is not open to judgement. Read the designation from the SAME record the gate
    # read — a sanctions screen whose match_score is 1.0 is the confirmed exact+active designation
    # (features/feature_sql.py) — so this refusal cannot disagree with the gate that imposed the fail.
    # Anything weaker (an alias, a near miss, scored 0.5) escalated rather than being prohibited, and a
    # reviewer resolving it is exercising the discretion the escalation exists for.
    if system_decision == "fail":
        designations = run_query(
            f"""SELECT matched_entry_id FROM {fq(cat, 'gold', 'screening_checks')}
                 WHERE customer_id = :cust AND transaction_id IS NULL
                   AND list_type = 'sanctions' AND match_status = 'hit' AND match_score = 1.0
                 LIMIT 1""",
            warehouse_id=warehouse_id, workspace_client=workspace_client,
            parameters=[{"name": "cust", "value": customer_id, "type": "STRING"}])
        block = (f"confirmed active sanctions match ({designations[0][0]})"
                 if designations else None)
        refusal = override_refusal(system_decision=system_decision, human_decision=human_decision,
                                   statutory_block=block)
        if refusal:
            raise ValueError(f"write_disposition_live: {refusal}")

    verdict_now = resulting_verdict(outcome=outcome, system_decision=system_decision,
                                   human_decision=human_decision)

    # A clear is the one conclusion that begins a relationship, so it is the one the CDD MINIMUM applies to.
    # Judged on the verdict that will STAND rather than on the outcome word, because a concur on a machine
    # 'clear' onboards the customer exactly as an override to 'clear' does — checking only the override would
    # leave the commoner path unguarded.
    #
    # Read AFTER the statutory rule so a sanctioned party is refused for the right reason, and only when the
    # case actually ends in a clear, so no other disposition pays for these reads.
    if verdict_now == "clear":
        gaps = missing_mandatory_diligence(catalog=catalog, warehouse_id=warehouse_id,
                                           customer_id=customer_id,
                                           customer_type=customer_type_reviewed,
                                           workspace_client=workspace_client)
        refusal = unevidenced_clear_refusal(human_decision=verdict_now, missing_diligence=gaps)
        if refusal:
            raise MandatoryDiligenceMissing(f"{cdd_id}: {refusal}")

    concludes = concludes_review(outcome)
    reopens = reopens_diligence(outcome)

    disposition_id = new_ulid()
    run_query(
        f"""INSERT INTO {fq(cat, 'gold', 'cdd_dispositions')}
        (disposition_id, cdd_id, disposition_outcome, system_decision, human_decision, rationale,
         reviewed_by, reviewed_at)
        VALUES (:did, :cid, :outcome, :sysdec, :humdec, :rationale, :reviewer, current_timestamp())""",
        warehouse_id=warehouse_id, workspace_client=workspace_client,
        parameters=[
            {"name": "did", "value": disposition_id, "type": "STRING"},
            {"name": "cid", "value": cdd_id, "type": "STRING"},
            {"name": "outcome", "value": outcome, "type": "STRING"},
            {"name": "sysdec", "value": system_decision, "type": "STRING"},
            # provenance: equals system_decision on a concur, so a reader never has to infer what stood
            {"name": "humdec", "value": verdict_now, "type": "STRING"},
            {"name": "rationale", "value": rationale.strip(), "type": "STRING"},
            {"name": "reviewer", "value": reviewer.strip(), "type": "STRING"},
        ])

    if concludes and current_status != "complete":
        # Only the LIFECYCLE moves. `cdd_records.reviewer` is deliberately NOT touched: the contract
        # defines it as MACHINE routing metadata (which escalation queue the gate sent the case to), and the
        # human sign-off lives exclusively on cdd_dispositions.reviewed_by — writing a person's name over a
        # queue name would destroy the routing fact AND put the human decision in the machine's row, which
        # is the split rule 7 exists to prevent.
        run_query(
            # completed_at is set with the status, because it is what the review interval counts FROM and a
            # completed row without one cannot be placed in the calendar at all. Only ever filled in, never
            # moved: coalesce keeps the original completion if the row already carried one, so a second
            # disposition cannot rewrite when the case finished.
            f"""UPDATE {fq(cat, 'gold', 'cdd_records')}
                   SET cdd_status = 'complete',
                       completed_at = coalesce(completed_at, current_timestamp()),
                       updated_at = current_timestamp()
                 WHERE cdd_id = :cid""",
            warehouse_id=warehouse_id, workspace_client=workspace_client,
            parameters=[{"name": "cid", "value": cdd_id, "type": "STRING"}])

    logger.info("Disposition %s recorded on %s: %s by %s (verdict now %s, review %s)",
                disposition_id, cdd_id, outcome, reviewer, verdict_now,
                "concluded" if concludes else "still open")
    # ``customer_id`` and ``reopens`` ride back so the caller can act on the disposition without re-reading
    # the record: the graph to resume is found via the customer, and whether the agent is being asked for
    # more diligence decides what it is resumed INTO.
    return {"disposition_id": disposition_id, "cdd_id": cdd_id, "customer_id": customer_id,
            "outcome": outcome, "system_decision": system_decision, "verdict": verdict_now,
            "concluded": concludes, "reopens_diligence": reopens,
            "rationale": rationale.strip()}
