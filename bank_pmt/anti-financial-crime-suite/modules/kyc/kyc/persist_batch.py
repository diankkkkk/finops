"""Persist KYC outputs to the governed gold tables — fail-closed, one writer per table.

KYC is the sole writer of 9 gold tables and a co-writer of screening_checks (onboarding-time customer
screens). Each writer here builds ONE row (or a small set) via ``spark.range(1).select(F.lit(...))``
with ``uuid()``/``current_timestamp()`` generated in-engine, then ``.writeTo().append()`` — same
pattern as the Risk Engine's persist. Event tables are append-only (never UPDATE); the two state
tables (customer_relationships, cdd_records) are written as new rows here for the MVP (a re-run
appends; dedup/refresh is a later concern).

Fail-closed (rule 4): a write refuses before touching Delta if a mandatory field is missing —
KYC records nothing rather than a half-formed row an auditor can't trust.
"""
from __future__ import annotations

from decimal import Decimal

from pyspark.sql import functions as F
from agent_framework.schema import fq
from agent_framework.ids import new_ulid

from kyc.core.schemas import GateResult, CaseEvidence, ScreenHit
from kyc.review_work_list import REVIEWABLE_VERDICTS

# screening_checks.list_type ↔ the matched-entry table the pin points at (for validation)
_SCREEN_LIST_TYPES = {"sanctions", "pep", "watchlist", "adverse_media", "country", "fraud"}


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(f"kyc.persist: {msg}")


# ── documents (event, append-only) ─────────────────────────────────────────────
def write_document(spark, catalog, *, customer_id, document_type, document_path,
                   parsed_fields=None, extraction_quality=None) -> str:
    """Append one documents row (a parsed artifact). Returns the generated document_id."""
    _require(bool(customer_id), "write_document requires customer_id")
    _require(bool(document_type), "write_document requires document_type")
    _require(bool(document_path), "write_document requires document_path (the stored copy, AMLR Art. 77)")
    df = spark.range(1).select(
        F.expr("uuid()").alias("document_id"),
        F.lit(customer_id).alias("customer_id"),
        F.lit(document_type).alias("document_type"),
        F.lit(document_path).alias("document_path"),
        F.lit(parsed_fields).cast("string").alias("parsed_fields"),
        F.lit(extraction_quality).alias("extraction_quality"),
        F.current_timestamp().alias("uploaded_at"),
    )
    doc_id = df.collect()[0]["document_id"]
    df.writeTo(f"{fq(catalog, 'gold', 'documents')}").append()
    return doc_id


# ── customer_identity_verifications (event, append-only) ────────────────────────
def write_identity_verification(spark, catalog, *, customer_id, document_type, verification_outcome,
                                verification_source, document_id=None, document_number=None,
                                issuing_country=None, verification_model_version=None,
                                verification_score=None) -> None:
    """Append one identity-verification attempt (AMLR Arts. 20/22)."""
    _require(bool(customer_id), "identity verification requires customer_id")
    _require(verification_outcome in ("verified", "failed"),
             f"verification_outcome must be verified|failed, got {verification_outcome!r}")
    _require(verification_source in ("eidas", "document_ai", "manual"),
             f"verification_source must be eidas|document_ai|manual, got {verification_source!r}")
    df = spark.range(1).select(
        F.expr("uuid()").alias("verification_id"),
        F.lit(customer_id).alias("customer_id"),
        F.lit(document_id).alias("document_id"),
        F.lit(document_type).alias("document_type"),
        F.lit(document_number).alias("document_number"),
        F.lit(issuing_country).alias("issuing_country"),
        F.lit(None).cast("date").alias("expiry_date"),
        F.lit(verification_outcome).alias("verification_outcome"),
        F.lit(verification_source).alias("verification_source"),
        F.lit(verification_model_version).alias("verification_model_version"),
        F.lit(verification_score).cast("decimal(5,4)").alias("verification_score"),
        F.current_timestamp().alias("verified_at"),
    )
    df.writeTo(f"{fq(catalog, 'gold', 'customer_identity_verifications')}").append()


# ── screening_checks (event, append-only — KYC co-writes onboarding customer screens) ──
def write_screening_check(spark, catalog, *, customer_id, hit: ScreenHit,
                          screened_against_version=None, match_score=None) -> str:
    """Append one customer-screen screening_checks row (customer_id set, transaction_id NULL —
    a customer screen, not a transaction screen). Fail-closed on an unknown list_type. Returns the
    ``screening_id`` (a ULID) so a caller — e.g. the event-driven re-scan — can pin the exact hit that
    triggered a downstream refresh (cdd_records.trigger_screening_id, provenance)."""
    _require(bool(customer_id), "screening check requires customer_id")
    _require(hit.screen_type in _SCREEN_LIST_TYPES,
             f"list_type must be one of {_SCREEN_LIST_TYPES}, got {hit.screen_type!r}")
    _require(hit.status in ("no_match", "hit"), f"match_status must be no_match|hit, got {hit.status!r}")
    screening_id = new_ulid()
    df = spark.range(1).select(
        F.lit(screening_id).alias("screening_id"),
        F.lit(customer_id).alias("customer_id"),
        F.lit(None).cast("string").alias("transaction_id"),   # onboarding customer screen
        F.lit(hit.screen_type).alias("list_type"),
        F.lit(screened_against_version).alias("screened_against_version"),
        F.lit(getattr(hit, "matched_entry_id", None)).alias("matched_entry_id"),
        F.lit(match_score).cast("decimal(5,4)").alias("match_score"),
        F.lit(hit.status).alias("match_status"),
        F.lit(None).cast("string").alias("screening_verdict"),  # NULL on customer screens
        F.current_timestamp().alias("screened_at"),
    )
    df.writeTo(f"{fq(catalog, 'gold', 'screening_checks')}").append()
    return screening_id


# ── customer_profiles (event, append-only) ──────────────────────────────────────
def write_profile(spark, catalog, *, customer_id, intended_purpose,
                  expected_transaction_pattern=None, expected_monthly_volume=None,
                  declared_currency=None, source_of_funds_declared=None) -> None:
    """Append one purpose-and-nature declaration (AMLR Art. 25 / KYC-009)."""
    _require(bool(customer_id), "profile requires customer_id")
    _require(bool(intended_purpose), "profile requires intended_purpose (AMLR Art. 25)")
    df = spark.range(1).select(
        F.expr("uuid()").alias("profile_id"),
        F.lit(customer_id).alias("customer_id"),
        F.lit(intended_purpose).alias("intended_purpose"),
        F.lit(expected_transaction_pattern).alias("expected_transaction_pattern"),
        F.lit(expected_monthly_volume).cast("decimal(18,2)").alias("expected_monthly_volume"),
        F.lit(declared_currency).alias("declared_currency"),
        F.lit(source_of_funds_declared).alias("source_of_funds_declared"),
        F.current_timestamp().alias("declared_at"),
    )
    df.writeTo(f"{fq(catalog, 'gold', 'customer_profiles')}").append()


# ── cdd_records (state — the decision) ───────────────────────────────────────────
def write_cdd_record(spark, catalog, inp: CaseEvidence, gate: GateResult, verdict: str, *,
                     agent_recommendation=None, blocked_by_gate=None,
                     cdd_trigger_type="onboarding", next_review_date=None,
                     trigger_screening_id=None, trigger_alert_id=None,
                     trigger_risk_profile_id=None, customer_type="individual") -> str:
    """Append one cdd_records row carrying the KYC verdict (KYC-013/014). Returns the cdd_id (a ULID).

    ``verdict`` is what ``resolve_verdict`` settled on from the review's conclusion and ``gate``;
    ``gate`` supplies the depth, the confidence, the reviewer and the audit-facing why.
    ``agent_recommendation`` is that conclusion, and ``blocked_by_gate`` records whether the gate refused
    it — both NULL where the caller supplied none.
    ``trigger_risk_profile_id`` pins the exact risk-profile row this was scored against (rule 6, the id
    returned by score_customer/rescore_customer). ``customer_type`` records whether the diligence treated
    its subject as a person or a company. Fail-closed: a review/fail with no reasons, or a missing
    cdd_type, refuses to write (an unexplained adverse decision is not auditable)."""
    _require(verdict in ("clear", "review", "fail"), f"invalid cdd_decision {verdict!r}")
    _require(agent_recommendation is None or agent_recommendation in ("onboard", "escalate", "reject"),
             f"invalid agent_recommendation {agent_recommendation!r}")
    _require(gate.cdd_type in ("sdd", "cdd", "edd"), f"invalid cdd_type {gate.cdd_type!r}")
    _require(cdd_trigger_type in ("onboarding", "periodic_review", "event_driven",
                                  "screening_hit", "alert", "manual"),
             f"invalid cdd_trigger_type {cdd_trigger_type!r}")
    _require(customer_type in ("individual", "legal_entity"), f"invalid customer_type {customer_type!r}")
    # The machine 'why' (rule 7): why the gate blocked, or the basis it passed on — distinct from the
    # human rationale a later cdd_dispositions row carries. Joined to one string.
    reasons = gate.block_reasons or ([gate.pass_basis] if gate.pass_basis else [])
    if verdict in REVIEWABLE_VERDICTS:
        _require(bool(reasons), f"a {verdict} decision must carry reasons (audit)")
    # cdd_status is the WORK lifecycle, NOT the verdict, and what finishes the work is that nobody is owed a
    # decision on it — the same set that reaches the reviewer's queue. Only a 'clear' finishes by itself; a
    # 'fail' is queued and suspends at the human step exactly as a 'review' does, so recording it complete
    # asserted a sign-off nobody had given.
    # 'abandoned' (AMLR Art. 21 could-not-complete) is set by the caller, not derived from a verdict.
    cdd_status = "in_progress" if verdict in REVIEWABLE_VERDICTS else "complete"
    decision_rationale = "; ".join(reasons) if reasons else None
    cdd_id = new_ulid()
    df = spark.range(1).select(
        F.lit(cdd_id).alias("cdd_id"),
        F.lit(inp.customer_id).alias("customer_id"),
        F.lit(gate.cdd_type).alias("cdd_type"),
        F.lit(cdd_trigger_type).alias("cdd_trigger_type"),
        F.lit(trigger_screening_id).cast("string").alias("trigger_screening_id"),
        F.lit(trigger_alert_id).cast("string").alias("trigger_alert_id"),
        F.lit(trigger_risk_profile_id).cast("string").alias("trigger_risk_profile_id"),
        F.lit(cdd_status).alias("cdd_status"),
        F.lit(verdict).alias("cdd_decision"),
        F.lit(str(gate.confidence)).cast("decimal(4,3)").alias("decision_confidence"),
        (F.current_timestamp() if cdd_status == "complete"
         else F.lit(None).cast("timestamp")).alias("completed_at"),
        F.lit(next_review_date).cast("date").alias("next_review_date"),
        F.lit(decision_rationale).alias("decision_rationale"),
        F.lit(agent_recommendation).cast("string").alias("agent_recommendation"),
        F.lit(blocked_by_gate).cast("boolean").alias("blocked_by_gate"),
        # The queue a case needing a person went to. The LANE supplies it for wealth and corporate; a
        # confirmed sanctions fail in the retail lane resolves none, so without this fallback the verdict sat
        # in the governed record and on nobody's desk. Matches the live and cohort writers.
        F.lit(gate.routed_to
              or ("reviewer" if verdict in REVIEWABLE_VERDICTS else None)).alias("reviewer"),
        # The lane and subject type this diligence ran under, snapshotted beside the verdict so a lane or
        # ownership rule can be audited without joining to the customer master — which a first onboarding
        # has not written yet.
        F.lit(inp.segment).alias("segment_reviewed"),
        F.lit(customer_type).alias("customer_type_reviewed"),
        F.current_timestamp().alias("created_at"),
        F.lit(None).cast("timestamp").alias("updated_at"),
    )
    df.writeTo(f"{fq(catalog, 'gold', 'cdd_records')}").append()
    return cdd_id


# ── beneficial_owners (scd2) — corporate lane ────────────────────────────────────
def write_beneficial_owner(spark, catalog, *, beneficial_owner_id, legal_entity_customer_id,
                           full_name, control_type, ownership_percentage=None,
                           beneficial_owner_customer_id=None, date_of_birth=None,
                           nationalities=None, relationship_source=None,
                           control_via_other_means=False, is_senior_managing_official=False) -> None:
    """Append one current (effective_to NULL) beneficial-owner version (AMLR Arts. 22(2), 51-53).

    The qualifying basis is carried explicitly: an ownership UBO has ownership_percentage >= threshold;
    a control UBO sets control_via_other_means (AMLR Art. 53); an SMO-fallback UBO sets
    is_senior_managing_official (AMLR Art. 22(2)). The resolver sets exactly one basis truthfully per row."""
    _require(bool(beneficial_owner_id), "beneficial owner requires beneficial_owner_id (business key)")
    _require(bool(legal_entity_customer_id), "beneficial owner requires legal_entity_customer_id")
    _require(bool(full_name), "beneficial owner requires full_name")
    _require(control_type in ("direct", "indirect"), f"invalid control_type {control_type!r}")
    nats = nationalities or []
    df = spark.range(1).select(
        F.expr("uuid()").alias("beneficial_owner_version_id"),
        F.lit(beneficial_owner_id).alias("beneficial_owner_id"),
        F.lit(legal_entity_customer_id).alias("legal_entity_customer_id"),
        F.lit(beneficial_owner_customer_id).alias("beneficial_owner_customer_id"),
        F.lit(full_name).alias("full_name"),
        F.lit(date_of_birth).cast("date").alias("date_of_birth"),
        (F.array(*[F.lit(n) for n in nats]) if nats
         else F.array().cast("array<string>")).alias("nationalities"),
        F.lit(ownership_percentage).cast("decimal(5,2)").alias("ownership_percentage"),
        F.lit(control_type).alias("control_type"),
        F.lit(bool(control_via_other_means)).alias("control_via_other_means"),
        F.lit(bool(is_senior_managing_official)).alias("is_senior_managing_official"),
        F.lit(relationship_source).alias("relationship_source"),
        F.current_timestamp().alias("effective_from"),
        F.lit(None).cast("timestamp").alias("effective_to"),   # NULL = current version
    )
    df.writeTo(f"{fq(catalog, 'gold', 'beneficial_owners')}").append()


# ── beneficial_owner_verifications (event) ───────────────────────────────────────
def write_bo_verification(spark, catalog, *, beneficial_owner_id, verification_method,
                          verification_outcome, register_used=None, discrepancy_details=None) -> None:
    """Append one beneficial-owner verification attempt (AMLR Art. 22(7); discrepancy → AMLR Art. 24)."""
    _require(bool(beneficial_owner_id), "bo verification requires beneficial_owner_id")
    _require(verification_method in ("customer_declaration", "public_register",
                                     "central_register", "reliable_source"),
             f"invalid verification_method {verification_method!r}")
    _require(verification_outcome in ("verified", "failed", "discrepancy_found"),
             f"invalid verification_outcome {verification_outcome!r}")
    if verification_outcome == "discrepancy_found":
        _require(bool(discrepancy_details), "discrepancy_found requires discrepancy_details (AMLR Art. 24)")
    df = spark.range(1).select(
        F.expr("uuid()").alias("verification_id"),
        F.lit(beneficial_owner_id).alias("beneficial_owner_id"),
        F.lit(verification_method).alias("verification_method"),
        F.lit(register_used).alias("register_used"),
        F.lit(verification_outcome).alias("verification_outcome"),
        F.lit(discrepancy_details).alias("discrepancy_details"),
        F.current_timestamp().alias("verified_at"),
    )
    df.writeTo(f"{fq(catalog, 'gold', 'beneficial_owner_verifications')}").append()


# ── ownership_structures (event) — one resolution run's edges ────────────────────
# ONE definition of an edge row, shared by the per-entity and the set-based writer below. An edge carries
# the facts resolution needs — the parties, the stake, and the limb the owner qualifies under — and both
# writers feed the same table the agent later reads back through ownership_lookup. Defining the shape twice
# is how a column comes to exist in one path and not the other, which reads downstream as a missing FACT
# (an owner with no qualifying limb resolves to nobody) rather than as a schema mismatch anyone would spot.
def _ownership_edge_schema():
    """The ``ownership_structures`` columns both writers supply, typed.

    Explicit rather than inferred: an all-null column (an undisclosed ``ownership_percentage``, a chain
    with no nominee) has no inferable type, so ``createDataFrame`` on column names alone fails.
    """
    from pyspark.sql.types import (BooleanType, DecimalType, IntegerType, StringType, StructField,
                                   StructType)
    return StructType([
        StructField("legal_entity_customer_id", StringType(), False),
        StructField("resolution_id", StringType(), False),
        StructField("parent_party_id", StringType(), True),
        StructField("parent_party_name", StringType(), True),
        StructField("parent_party_type", StringType(), True),
        StructField("child_party_id", StringType(), True),
        StructField("child_party_name", StringType(), True),
        StructField("child_party_type", StringType(), True),
        StructField("ownership_percentage", DecimalType(5, 2), True),
        # The limbs this edge qualifies its owner under — AMLR Art. 53 control, AMLR Art. 22(1)(b) nominee.
        # Resolution applies the limbs from what this table returns, so an edge stored without them
        # resolves to nobody: a control-limb owner reads back as a nil stake with no control, and a
        # nominee reads back as a genuine owner.
        StructField("control_via_other_means", BooleanType(), True),
        StructField("is_nominee", BooleanType(), True),
        StructField("chain_depth", IntegerType(), True),
    ])


def _ownership_edge_row(e: dict, legal_entity_customer_id: str, resolution_id: str) -> tuple:
    """One edge dict as a row in ``_ownership_edge_schema`` order."""
    return (legal_entity_customer_id, resolution_id,
            e.get("parent_party_id"), e["parent_party_name"], e["parent_party_type"],
            e.get("child_party_id"), e["child_party_name"], e["child_party_type"],
            (Decimal(str(e["ownership_percentage"])) if e.get("ownership_percentage") is not None
             else None),
            bool(e.get("control_via_other_means", False)), bool(e.get("is_nominee", False)),
            int(e["chain_depth"]))


def _append_ownership_edges(spark, catalog, rows) -> None:
    schema = _ownership_edge_schema()
    df = (spark.createDataFrame(rows, schema)
          .withColumn("structure_id", F.expr("uuid()"))
          .withColumn("resolved_at", F.current_timestamp()))
    df.select("structure_id", *[f.name for f in schema.fields], "resolved_at").writeTo(
        f"{fq(catalog, 'gold', 'ownership_structures')}").append()


def write_ownership_edges(spark, catalog, *, legal_entity_customer_id, edges: list[dict],
                          resolution_id=None) -> str:
    """Append the full edge set of ONE UBO-resolution run under a shared resolution_id.

    ``edges`` is a list of dicts: parent_party_id/name/type, child_party_id/name/type,
    ownership_percentage, control_via_other_means, is_nominee, chain_depth. Returns the resolution_id
    used."""
    _require(bool(legal_entity_customer_id), "ownership edges require legal_entity_customer_id")
    _require(bool(edges), "write_ownership_edges called with no edges")
    # one shared resolution_id for the run (generated in-engine if not supplied)
    resolution_id = resolution_id or spark.range(1).select(F.expr("uuid()")).collect()[0][0]
    _append_ownership_edges(
        spark, catalog,
        [_ownership_edge_row(e, legal_entity_customer_id, resolution_id) for e in edges])
    return resolution_id


# ── batch writers — one set-based write across MANY entities (the headless batch path) ──
# The per-entity single-row writers above suit the live app (one entity per session). The batch
# resolves every legal-entity prospect in one pass, so it accumulates rows across all of them and
# writes each table ONCE, rather than a writeTo per entity (which dominated batch latency).
def write_ownership_edges_batch(spark, catalog, edge_rows: list[dict]) -> None:
    """One INSERT of ownership_structures edges spanning every resolution run. Each row dict carries
    legal_entity_customer_id, resolution_id, parent_party_*, child_party_*, ownership_percentage,
    control_via_other_means, is_nominee, chain_depth. No-op on an empty list."""
    if not edge_rows:
        return
    _append_ownership_edges(
        spark, catalog,
        [_ownership_edge_row(e, e["legal_entity_customer_id"], e["resolution_id"])
         for e in edge_rows])


def write_screening_checks_batch(spark, catalog, screen_rows: list[dict]) -> None:
    """One INSERT of customer screens (transaction_id NULL) across every reviewed customer.

    Each row dict: customer_id, list_type, match_status, matched_entry_id, match_score,
    screened_against_version — the shape ``kyc.extract_screens`` produces from an agent's tool results.
    Fails CLOSED on an unknown list_type or match_status: a screen whose result cannot be classified is
    never written as a pass. No-op on an empty list.
    """
    if not screen_rows:
        return
    from pyspark.sql.types import DecimalType, StringType, StructField, StructType
    for s in screen_rows:
        _require(bool(s.get("customer_id")), "screening check requires customer_id")
        _require(s.get("list_type") in _SCREEN_LIST_TYPES,
                 f"list_type must be one of {_SCREEN_LIST_TYPES}, got {s.get('list_type')!r}")
        _require(s.get("match_status") in ("no_match", "hit"),
                 f"match_status must be no_match|hit, got {s.get('match_status')!r}")
    schema = StructType([
        StructField("customer_id", StringType(), False),
        StructField("list_type", StringType(), False),
        StructField("screened_against_version", StringType(), True),
        StructField("matched_entry_id", StringType(), True),
        StructField("match_score", DecimalType(5, 4), True),
        StructField("match_status", StringType(), False),
    ])
    rows = [(s["customer_id"], s["list_type"], s.get("screened_against_version"),
             s.get("matched_entry_id"),
             (Decimal(str(s["match_score"])) if s.get("match_score") is not None else None),
             s["match_status"]) for s in screen_rows]
    df = (spark.createDataFrame(rows, schema)
          .withColumn("screening_id", F.expr("uuid()"))
          .withColumn("transaction_id", F.lit(None).cast("string"))   # a customer screen
          .withColumn("screening_verdict", F.lit(None).cast("string"))  # NULL on customer screens
          .withColumn("screened_at", F.current_timestamp()))
    df.select("screening_id", "customer_id", "transaction_id", "list_type",
              "screened_against_version", "matched_entry_id", "match_score", "match_status",
              "screening_verdict", "screened_at").writeTo(
        f"{fq(catalog, 'gold', 'screening_checks')}").append()


def write_beneficial_owners_batch(spark, catalog, bo_rows: list[dict]) -> None:
    """One INSERT of current (effective_to NULL) beneficial_owners versions across all entities. Each
    row dict: beneficial_owner_id, legal_entity_customer_id, full_name, control_type,
    ownership_percentage, control_via_other_means, is_senior_managing_official, relationship_source."""
    if not bo_rows:
        return
    from pyspark.sql.types import (BooleanType, DecimalType, StringType, StructField, StructType)
    schema = StructType([
        StructField("beneficial_owner_id", StringType(), False),
        StructField("legal_entity_customer_id", StringType(), False),
        StructField("full_name", StringType(), False),
        StructField("control_type", StringType(), False),
        StructField("ownership_percentage", DecimalType(5, 2), True),
        StructField("control_via_other_means", BooleanType(), True),
        StructField("is_senior_managing_official", BooleanType(), True),
        StructField("relationship_source", StringType(), True),
    ])
    rows = [(b["beneficial_owner_id"], b["legal_entity_customer_id"], b["full_name"], b["control_type"],
             (Decimal(str(b["ownership_percentage"])) if b.get("ownership_percentage") is not None else None),
             bool(b.get("control_via_other_means", False)),
             bool(b.get("is_senior_managing_official", False)),
             b.get("relationship_source")) for b in bo_rows]
    df = (spark.createDataFrame(rows, schema)
          .withColumn("beneficial_owner_version_id", F.expr("uuid()"))
          .withColumn("beneficial_owner_customer_id", F.lit(None).cast("string"))
          .withColumn("date_of_birth", F.lit(None).cast("date"))
          .withColumn("nationalities", F.array().cast("array<string>"))
          .withColumn("effective_from", F.current_timestamp())
          .withColumn("effective_to", F.lit(None).cast("timestamp")))
    df.select("beneficial_owner_version_id", "beneficial_owner_id", "legal_entity_customer_id",
              "beneficial_owner_customer_id", "full_name", "date_of_birth", "nationalities",
              "ownership_percentage", "control_type", "control_via_other_means",
              "is_senior_managing_official", "relationship_source", "effective_from",
              "effective_to").writeTo(f"{fq(catalog, 'gold', 'beneficial_owners')}").append()


def write_bo_verifications_batch(spark, catalog, bo_ids: list[str], *,
                                 verification_method="public_register",
                                 verification_outcome="verified") -> None:
    """One INSERT of beneficial_owner_verifications, one per beneficial_owner_id."""
    if not bo_ids:
        return
    from pyspark.sql.types import StringType, StructField, StructType
    schema = StructType([StructField("beneficial_owner_id", StringType(), False)])
    df = (spark.createDataFrame([(x,) for x in bo_ids], schema)
          .withColumn("verification_id", F.expr("uuid()"))
          .withColumn("verification_method", F.lit(verification_method))
          .withColumn("register_used", F.lit(None).cast("string"))
          .withColumn("verification_outcome", F.lit(verification_outcome))
          .withColumn("discrepancy_details", F.lit(None).cast("string"))
          .withColumn("verified_at", F.current_timestamp()))
    df.select("verification_id", "beneficial_owner_id", "verification_method", "register_used",
              "verification_outcome", "discrepancy_details", "verified_at").writeTo(
        f"{fq(catalog, 'gold', 'beneficial_owner_verifications')}").append()


# ── cdd_evidence_plans (event, append-only) — the agent's reasoning per verdict ──
def write_evidence_plans_batch(spark, catalog, plan_rows: list[dict]) -> None:
    """One INSERT of the agent's reasoning behind each CDD verdict (AMLR Arts. 20/33/34-41).

    Each row dict carries ``cdd_id`` (the verdict this reasoning produced), ``customer_id``,
    ``cdd_trigger_type``, and the ``assessment`` the agent returned. No-op on an empty list.

    Fail-closed (rule 4): a degraded case must never be silent, so a row claiming a fallback without
    stating why refuses to write — as does a plan with no verdict to attach to.
    """
    if not plan_rows:
        return
    from pyspark.sql.types import (ArrayType, BooleanType, DecimalType, IntegerType, StringType,
                                   StructField, StructType)

    schema = StructType([
        StructField("cdd_id", StringType(), False),
        StructField("customer_id", StringType(), False),
        StructField("cdd_trigger_type", StringType(), False),
        StructField("iterations", IntegerType(), False),
        StructField("sufficiency", StringType(), True),
        StructField("requested_tools", ArrayType(StringType()), True),
        StructField("evidence_gaps", ArrayType(StringType()), True),
        StructField("plan_rationale", StringType(), True),
        StructField("nba_recommendation", StringType(), True),
        StructField("measured_confidence", DecimalType(4, 3), True),
        StructField("gate_evaluated", BooleanType(), False),
        StructField("model_name", StringType(), True),
        StructField("fallback_used", BooleanType(), False),
        StructField("fallback_reason", StringType(), True),
        StructField("mlflow_session_id", StringType(), True),
    ])
    rows = []
    for p in plan_rows:
        a = p["assessment"]
        _require(bool(p.get("cdd_id")), "an evidence plan requires the cdd_id of the verdict it explains")
        fallback_used = bool(a.get("fallback_used"))
        _require(not fallback_used or bool(a.get("fallback_reason")),
                 f"fallback for {p['customer_id']} must state its reason (a degraded case is never silent)")
        # WHICH model reviewed this case, carried on the assessment by the review that ran. Fail-loud rather
        # than NULL: this row is the record of how a verdict was reached, so one that cannot say what produced
        # it is not something an auditor can act on — and a NULL reads as "no model was involved", which for
        # an agentic review is untrue.
        #
        # READ, never re-resolved. Resolving it here would state the endpoint THIS process is configured for
        # rather than the one the review used, which are the same only while nobody reconfigures anything
        # between the two — and it made a Spark write path import the chat-model stack (which loads psycopg
        # and libpq on the driver) to answer a question the review had already answered.
        model_name = a.get("model_name")
        _require(bool(model_name),
                 f"the review of {p['customer_id']} did not record which model performed it — the audit row "
                 f"would claim no model was involved")
        confidence = a.get("measured_confidence")
        rows.append((
            p["cdd_id"], p["customer_id"], p["cdd_trigger_type"],
            int(a.get("iterations") or 0), a.get("sufficiency"),
            [str(t) for t in (a.get("requested_tools") or [])],
            [str(g) for g in (a.get("evidence_gaps") or [])],
            a.get("plan_rationale") or None, a.get("nba_recommendation") or None,
            Decimal(str(confidence)) if confidence is not None else None,
            bool(a.get("gate_evaluated")), model_name,
            fallback_used, a.get("fallback_reason"), a.get("mlflow_session_id"),
        ))
    df = (spark.createDataFrame(rows, schema)
          .withColumn("plan_id", F.expr("uuid()"))
          .withColumn("created_at", F.current_timestamp()))
    df.select("plan_id", *[f.name for f in schema.fields], "created_at").writeTo(
        f"{fq(catalog, 'gold', 'cdd_evidence_plans')}").append()


# ── audit.compliance_checks (event) — the guardrail result before account creation ──────
def write_compliance_checks_batch(spark, catalog, check_rows: list[dict]) -> None:
    """One INSERT of the gate's result per case (GOV-005, KYC-013, PRD §14).

    This row is the queryable evidence that the decision was authorised by a deterministic control.
    That matters most for a straight-through case: STP has no human in it, so it is an automated decision
    with legal effect, defensible only where the record shows a rule permitted it — the trace shows what
    the review DID, this shows what the control ALLOWED.

    Each row dict carries ``customer_id``, ``check_result`` (pass|block), and optionally ``block_reason``
    and ``policy_id``. ``check_type`` is ``account_creation``: this is the gate GOV-005 names before the
    relationship is established. No-op on an empty list.

    ``policy_id`` stays NULL until ``reference.policies`` holds the text actually enforced rather than a
    summary of it (GOV-007) — pinning a version that names the wrong string would be worse than pinning
    none, since an auditor would reconstruct the case against a policy it was never judged under.

    Fail-closed: a block with no stated reason refuses to write — an unexplained refusal is not auditable.
    """
    if not check_rows:
        return
    from pyspark.sql.types import StringType, StructField, StructType
    schema = StructType([
        StructField("customer_id", StringType(), False),
        StructField("policy_id", StringType(), True),
        StructField("check_type", StringType(), False),
        StructField("check_result", StringType(), False),
        StructField("block_reason", StringType(), True),
    ])
    rows = []
    for c in check_rows:
        result = c.get("check_result")
        _require(result in ("pass", "block"), f"invalid check_result {result!r}")
        _require(bool(c.get("customer_id")), "a compliance check requires the customer it judged")
        reason = (c.get("block_reason") or "").strip() or None
        _require(result != "block" or reason is not None,
                 f"a blocked check for {c['customer_id']} must state its reason (never an unexplained refusal)")
        rows.append((c["customer_id"], c.get("policy_id"), "account_creation", result, reason))
    df = (spark.createDataFrame(rows, schema)
          .withColumn("check_id", F.expr("uuid()"))
          .withColumn("case_id", F.lit(None).cast("string"))
          .withColumn("checked_at", F.current_timestamp()))
    df.select("check_id", "case_id", "customer_id", "policy_id", "check_type", "check_result",
              "block_reason", "checked_at").writeTo(f"{fq(catalog, 'audit', 'compliance_checks')}").append()


# ── customer_relationships (state) — PEP-family / director / UBO / correspondent links ──
def write_relationship(spark, catalog, *, customer_id_1, customer_id_2, relationship_type) -> None:
    """Append one inter-customer relationship (both parties are customers). MVP: new row per link."""
    _require(bool(customer_id_1) and bool(customer_id_2), "relationship requires both customer ids")
    _require(relationship_type in ("pep_family", "close_associate", "director", "ubo", "correspondent"),
             f"invalid relationship_type {relationship_type!r}")
    df = spark.range(1).select(
        F.expr("uuid()").alias("relationship_id"),
        F.lit(customer_id_1).alias("customer_id_1"),
        F.lit(customer_id_2).alias("customer_id_2"),
        F.lit(relationship_type).alias("relationship_type"),
        F.lit("active").alias("relationship_status"),
        F.current_timestamp().alias("established_at"),
        F.lit(None).cast("timestamp").alias("ended_at"),
        F.current_timestamp().alias("created_at"),
        F.lit(None).cast("timestamp").alias("updated_at"),
    )
    df.writeTo(f"{fq(catalog, 'gold', 'customer_relationships')}").append()
