"""Headless batch CDD over an existing customer book — one agent-run review per customer.

WHAT THIS IS: the SHIPPABLE bulk-CDD engine. It runs Customer Due Diligence at scale over customers who
already exist in ``silver`` — the production capability a bank needs for (a) back-book remediation /
initial CDD of customers onboarded before the AML programme, and (b) perpetual-KYC periodic re-CDD
(KYC-040..045), which reuses this same machinery with ``cdd_trigger_type='periodic_review'``. The live
intake app (``modules/kyc/app``) handles NEW walk-in customers; this handles the book. In dev/demo the
"book" is the synthetic seeded population and ``cdd_trigger_type`` is labelled ``'onboarding'``
pragmatically (a fresh synthetic world getting its first CDD) — that label is the only demo concession;
the engine itself is production code.

A batch run is a collection of individual reviews. Each customer is reviewed by the SAME agent that
handles a walk-in (``kyc.agent.headless_graph``), calling the same tools in the same order: it reads the
identity document, screens the party, resolves ownership for an entity, reads the Risk Engine tier, and
passes the compliance gate. The evidence it gathers is what gets persisted — the tool results ARE the
audit trail, and the MLflow trace of the review is the record an auditor reads (AMLR Art. 77).

The gate runs on the assembled evidence rather than the review's conclusion, so the same facts
always yield the same outcome and an auditor can re-derive it from the stored row.

Stages (idempotent — a prospect already fully decided is excluded; pass full_refresh=True to first PURGE
the batch's own silver-backed output and regenerate the whole population — see _purge_kyc_batch_output;
live walk-ins and transaction screens are preserved):
  1. documents — parse each prospect's staged identity scan into a ``documents`` row. The batch
                 equivalent of the live upload endpoint, which parses a walk-in's file before the agent's
                 ``parse_id_document`` reads it. Distributed (``ai_parse_document``), and onboarding only:
                 an existing customer under re-review already has document rows. A prospect with no
                 staged scan gets none — a genuine "identity not established" the agent reports.
  2. registry  — snapshot each legal entity's stated ownership chain into ``ownership_structures``, the
                 register the agent's ``ownership_lookup`` reads. Ingestion, not diligence.
  3. review    — the agent reviews every prospect concurrently, then its transcript is persisted: the
                 screens it ran, the owners it resolved, the purpose-and-nature profile.
  4. gate      — assemble ONE aggregated row per prospect from what the agent established, apply the gate,
                 INSERT all cdd_records in one write.

Idempotency: a prospect is "done" when it has a cdd_records row whose decision is terminal (clear/fail)
OR it is currently escalated (in_progress) — so escalations are not re-reviewed on every run. The
prospect set is computed once, up front.
"""
from __future__ import annotations

import json
import logging
from decimal import Decimal

from pyspark.sql import functions as F
from pyspark.sql.types import (BooleanType, DecimalType, IntegerType, StringType, StructField, StructType,
                               TimestampType)

from agent_framework.schema import fq, physical_schema, physical_table
from agent_framework.ids import new_ulid

from kyc.agent.headless_graph import assess_cohort
from kyc.core.schemas import (
    CaseEvidence, IdentityResult, OwnershipResult, ScreenHit,
)
from kyc.core.gate import apply_gate, measure_evidence_confidence, required_cdd_depth, resolve_verdict
from kyc.core.policy import REVIEW_MONTHS_BY_TIER
from kyc.core.required_evidence import confirm_subjects
from kyc.review_work_list import REVIEWABLE_VERDICTS

logger = logging.getLogger(__name__)


def _prospect_view(spark, catalog, *, max_prospects: int = 0):
    """Register a temp view of prospects still needing an onboarding decision (idempotent set).

    ``max_prospects`` caps the cohort (0 = the whole book). A capped run decides a real, complete subset
    through the identical pipeline, which makes iterating on the agent affordable — the full cohort is
    several LLM turns and a dozen tool calls per case. Ordered by customer_id so a capped run is
    reproducible rather than an arbitrary sample.

    """
    limit = f"ORDER BY v.customer_id LIMIT {int(max_prospects)}" if max_prospects else ""
    spark.sql(f"""
        CREATE OR REPLACE TEMP VIEW kyc_prospects AS
        SELECT v.customer_id, v.customer_type, v.segment, v.display_name, v.risk_country,
               v.risk_classification
        FROM {fq(catalog, 'gold', 'v_customers_current')} v
        LEFT JOIN (
            SELECT customer_id, max(CASE WHEN cdd_decision IN ('clear','fail')
                                          OR cdd_status IN ('complete','in_progress')
                                    THEN 1 ELSE 0 END) AS decided
            FROM {fq(catalog, 'gold', 'cdd_records')}
            WHERE cdd_trigger_type = 'onboarding'
            GROUP BY customer_id
        ) d ON v.customer_id = d.customer_id
        WHERE coalesce(d.decided, 0) = 0
        {limit}
    """)
    return spark.table("kyc_prospects").count()


def _document_pass(spark, catalog, kyc_schema="gold", *, cohort_table="kyc_prospects"):
    """Parse each prospect's staged identity scan into a ``documents`` row — the batch's upload endpoint.

    A walk-in POSTs a file to ``/api/kyc/documents``, which stores it, parses it, and writes the
    ``documents`` row BEFORE the agent's ``parse_id_document`` tool reads it. This is the same step for a
    book: whoever ingests a prospect's document fills the volume (a bank's back-book migration/scan
    pipeline, or in dev/demo the synthetic-seed job), and this reads those bytes, runs
    ``ai_parse_document`` on them (distributed), and writes the row with the parse plus a derived
    extraction quality.

    It stops there. Whether the document ESTABLISHES identity is the agent's finding — it reads this row,
    checks the parsed name and date of birth against the file, and records the verification. A prospect
    with no staged scan gets no row, which the agent reports as identity not established (fail-closed).

    No synthetic rendering happens here — shippable batch code never imports the synthetic doc generator.
    """
    vol_dir = f"/Volumes/{catalog}/{physical_schema(kyc_schema)}/{physical_table(kyc_schema, 'documents')}"

    # 1. read every staged document's raw bytes from the volume. customer_id is the parent directory
    #    ({vol}/{customer_id}/{file}); INNER-joining the cohort scopes to THIS batch's prospects
    #    (CUST-*) and naturally excludes live walk-in uploads (KYC-*).
    try:
        raw = (spark.read.format("binaryFile")
               .option("recursiveFileLookup", "true")
               .load(vol_dir))
    except Exception:
        return  # documents volume absent/empty → no identity to establish this run (fail-closed)
    raw.selectExpr(
        "regexp_extract(path, '/documents/([^/]+)/', 1) AS customer_id",
        "path AS document_path",
        # The scan's own timestamp is WHEN THE DOCUMENT WAS CAPTURED, which is what makes it proof "as of"
        # a date. Stamping the parse run instead would make every back-book document look captured today,
        # and a perpetual review could never find a stale one.
        "modificationTime AS captured_at",
        "content",
    ).where("customer_id <> ''").createOrReplaceTempView("kyc_volume_docs")

    # A customer's folder holds more than one kind of scan — identity AND proof of address are separate
    # requirements (AMLR Arts. 22/23), and the agent reads each through its own tool. The kind comes from the
    # filename where the ingestion names it (…/utility_bill_*.png), and otherwise from the customer type:
    # a bank's scan pipeline may name files anything, so an unrecognised name is treated as the identity
    # document rather than dropped.
    spark.sql(f"""
        CREATE OR REPLACE TEMP VIEW kyc_staged_docs AS
        SELECT v.customer_id,
               CASE
                 WHEN lower(v.document_path) LIKE '%utility_bill%'   THEN 'utility_bill'
                 WHEN lower(v.document_path) LIKE '%source_of_wealth%' THEN 'source_of_wealth'
                 WHEN p.customer_type = 'legal_entity'               THEN 'corporate_registry'
                 ELSE 'passport'
               END                                           AS document_type,
               v.document_path,
               v.captured_at,
               v.content
        FROM kyc_volume_docs v
        JOIN {cohort_table} p ON p.customer_id = v.customer_id
    """)
    if spark.table("kyc_staged_docs").isEmpty():
        return  # no prospect has a staged document yet (fail-closed, no fabrication)

    # 2. parse ALL docs (distributed) + derive quality/score from the ai_parse_document output.
    #    quality: mean element confidence (good>=0.85, poor>=0.5, else unreadable) over readable text.
    spark.sql("""
        CREATE OR REPLACE TEMP VIEW kyc_parsed_docs AS
        WITH parsed AS (
            SELECT customer_id, document_type, document_path, captured_at,
                   CAST(ai_parse_document(content) AS STRING) AS parsed
            FROM kyc_staged_docs
        ),
        scored AS (
            SELECT customer_id, document_type, document_path, captured_at, parsed,
                   aggregate(
                       filter(from_json(parsed, 'STRUCT<document: STRUCT<elements: ARRAY<STRUCT<content: STRING, confidence: DOUBLE>>>>')
                                   .document.elements,
                              x -> x.content IS NOT NULL AND length(trim(x.content)) > 0),
                       named_struct('s', CAST(0.0 AS DOUBLE), 'n', 0),
                       (acc, x) -> named_struct('s', acc.s + coalesce(x.confidence, 0.0), 'n', acc.n + 1)
                   ) AS agg
            FROM parsed
        )
        SELECT customer_id, document_type, document_path, captured_at, parsed,
               CASE WHEN agg.n = 0 THEN CAST(NULL AS DOUBLE) ELSE agg.s / agg.n END AS mean_conf
        FROM scored
    """)

    # 3. write the documents rows (parsed_fields VARIANT; quality from mean_conf). uploaded_at is the
    #    SCAN's timestamp, not this run's: the document is proof as of when it was captured, and the agent
    #    reads that date to judge whether an older document is still current.
    spark.sql(f"""
        INSERT INTO {fq(catalog, 'gold', 'documents')}
        (document_id, customer_id, document_type, document_path, parsed_fields, extraction_quality,
         uploaded_at)
        SELECT uuid(), customer_id, document_type, document_path, parse_json(parsed),
               CASE WHEN mean_conf IS NULL THEN 'unreadable'
                    WHEN mean_conf >= 0.85 THEN 'good'
                    WHEN mean_conf >= 0.50 THEN 'poor' ELSE 'unreadable' END,
               coalesce(captured_at, current_timestamp())
        FROM kyc_parsed_docs
    """)


def _profile_pass(spark, catalog, *, cohort_table="kyc_prospects"):
    """The purpose-and-nature declaration per cohort member (AMLR Art. 25).

    Segment-derived rather than agent-gathered: a walk-in states their purpose in conversation, but a
    book customer has nobody to ask, so the declaration follows from what the segment IS. Written for
    every decided customer either way.
    """
    spark.sql(f"""
        INSERT INTO {fq(catalog, 'gold', 'customer_profiles')}
        (profile_id, customer_id, intended_purpose, expected_transaction_pattern,
         expected_monthly_volume, declared_currency, source_of_funds_declared, declared_at)
        SELECT uuid(), p.customer_id,
               CASE p.segment WHEN 'wealth' THEN 'Wealth management and private banking'
                              WHEN 'corporate' THEN 'Corporate treasury, trade, and clearing'
                              ELSE 'Everyday banking and business payments' END,
               NULL, NULL, NULL,
               CASE p.segment WHEN 'wealth' THEN 'Accumulated wealth (business sale, investments, inheritance)'
                              WHEN 'corporate' THEN 'Operating revenue'
                              ELSE 'Salary / business income' END,
               current_timestamp()
        FROM {cohort_table} p
    """)


def _entity_edges(entity_customer_id, legal_name, graph, legal_representatives):
    """Build the resolver's edge set for one entity from its ownership_graph (the source system's
    ownership edges), falling back to legal_representatives as direct individual owners when the source
    carries no graph. Returns a list[OwnershipEdge]."""
    from kyc.core.ubo_resolution import OwnershipEdge
    from decimal import Decimal
    if graph:
        # A VARIANT round-tripped through to_json arrives as a JSON string; decode until it is a list
        # (a VARIANT that stored a JSON string yields a string on the first decode — decode again).
        edges = graph
        while isinstance(edges, str):
            edges = json.loads(edges)
        return [
            OwnershipEdge(
                owner_ref=d["owner_ref"], owner_name=d["owner_name"], owner_type=d["owner_type"],
                owns_ref=d.get("owns_ref", entity_customer_id),
                pct=(Decimal(str(d["pct"])) if d.get("pct") is not None else None),
                control_via_other_means=bool(d.get("control_via_other_means", False)),
                is_nominee=bool(d.get("is_nominee", False)),
            )
            for d in (edges or [])
        ]
    # Fallback: the seeded legal_representatives are direct natural-person owners (no stake on record →
    # treated as control-limb, so a simple entity with named reps still resolves rather than blocking).
    return [
        OwnershipEdge(owner_ref=f"REP-{entity_customer_id}-{i}", owner_name=rep, owner_type="individual",
                      owns_ref=entity_customer_id, pct=None, control_via_other_means=True)
        for i, rep in enumerate(legal_representatives or [])
    ]


def _registry_pass(spark, catalog, *, cohort_table="kyc_prospects"):
    """Snapshot each legal entity's STATED ownership chain into ``ownership_structures``.

    This is the register, not the diligence: what the corporate registry says about who owns whom, which
    the agent's ``ownership_lookup`` tool then reads. Walking that chain to the natural persons behind it
    — AMLR Art. 52 ownership (effective stake >= the configured threshold, indirect stakes multiplied down
    the chain), AMLR Art. 53 control, or the AMLR Art. 22(2) senior-managing-official fallback — is the
    agent's work, through ``resolve_ubo``. An entity with no stated structure gets no edges, so the
    agent's lookup comes back empty and it reports the chain as unresolved.
    """
    import uuid
    from kyc.persist_batch import write_ownership_edges_batch

    entities = spark.sql(f"""
        SELECT p.customer_id, e.legal_name,
               to_json(e.ownership_graph) AS ownership_graph,
               e.legal_representatives
        FROM {cohort_table} p
        JOIN {fq(catalog, 'silver', 'customers_legal_entities')} e ON e.customer_id = p.customer_id
        WHERE p.customer_type = 'legal_entity'
    """).collect()
    if not entities:
        return

    # Edge derivation is per-entity (parsing the stated graph is Python), but the WRITE is accumulated
    # across every entity and flushed once — one set-based append, not one writeTo per entity.
    all_edges: list[dict] = []
    for r in entities:
        cid, legal_name = r["customer_id"], r["legal_name"]
        edges = _entity_edges(cid, legal_name, r["ownership_graph"], r["legal_representatives"])
        resolution_id = str(uuid.uuid4())   # one run id per entity, shared by that run's edges
        # chain_depth 1 = a direct owner of the entity; deeper edges (owner owns an intermediate, not the
        # entity itself) are depth 2+.
        all_edges.extend(
            {"legal_entity_customer_id": cid, "resolution_id": resolution_id,
             "parent_party_id": e.owner_ref, "parent_party_name": e.owner_name,
             "parent_party_type": e.owner_type, "child_party_id": e.owns_ref,
             "child_party_name": (legal_name if e.owns_ref == cid else e.owns_ref),
             "child_party_type": "legal_entity",
             "ownership_percentage": (float(e.pct) if e.pct is not None else None),
             # The qualifying limbs travel WITH the edge: the agent resolves the chain from what this
             # table returns, so a limb left behind here is a limb the resolver cannot apply.
             "control_via_other_means": bool(e.control_via_other_means),
             "is_nominee": bool(e.is_nominee),
             "chain_depth": (1 if e.owns_ref == cid else 2)}
            for e in edges)

    write_ownership_edges_batch(spark, catalog, all_edges)


def _cohort_roster(spark, catalog, *, cohort_table="kyc_prospects") -> list[dict]:
    """WHO each cohort member is — the file the agent opens.

    Identity, screening, and ownership are deliberately absent: the agent establishes them itself, and
    handing it their outcomes would let a review conclude without running the checks.
    """
    return [
        {"customer_id": r["customer_id"], "segment": r["segment"],
         "customer_type": r["customer_type"], "display_name": r["display_name"],
         "country_code": r["risk_country"]}
        for r in spark.sql(f"""
            SELECT customer_id, segment, customer_type, display_name, risk_country
            FROM {cohort_table}
        """).collect()]


def _review_cohort(spark, catalog, *, trigger_type: str, cohort_table="kyc_prospects") -> dict:
    """Run the agent over every cohort member, then persist the evidence each review gathered.

    Returns ``{customer_id: (RequiredEvidenceResult, assessment)}``. The writes are accumulated across the whole
    cohort and flushed table by table — the tool results are per-case, the persistence is set-based.
    """
    from kyc.extract_ownership import extract_resolved_ubos
    from kyc.extract_screens import extract_screens
    from kyc.persist_batch import (write_beneficial_owners_batch, write_bo_verifications_batch,
                                   write_screening_checks_batch)

    roster = _cohort_roster(spark, catalog, cohort_table=cohort_table)
    assessments = assess_cohort(roster, trigger_type=trigger_type)

    entity_types = {r["customer_id"]: r["customer_type"] for r in roster}
    screen_rows: list[dict] = []
    bo_rows: list[dict] = []
    for customer_id, (_required_evidence, assessment) in assessments.items():
        messages = assessment.get("messages") or []
        # The screens the agent ran, reconstructed from its tool results — the same extraction the live
        # path uses, so a batch-reviewed customer's screening_checks rows are indistinguishable.
        screen_rows.extend({"customer_id": customer_id, **s} for s in extract_screens(messages))
        if entity_types.get(customer_id) == "legal_entity":
            bo_rows.extend(extract_resolved_ubos(messages, legal_entity_customer_id=customer_id))

    write_screening_checks_batch(spark, catalog, screen_rows)
    write_beneficial_owners_batch(spark, catalog, bo_rows)
    write_bo_verifications_batch(spark, catalog, [b["beneficial_owner_id"] for b in bo_rows])
    return assessments


def _cohort_findings(spark, catalog, *, cohort_table="kyc_prospects"):
    """ONE aggregated findings row per cohort member: the screen-hit flags, the champion risk tier, the
    resolved beneficial ownership, and the identity outcome.

    Read AFTER the agent's reviews have been persisted — this is what its checks established, assembled
    set-wise for the whole cohort as the input to the decision rule.
    """
    return spark.sql(f"""
        WITH champ AS (
          SELECT customer_id, risk_profile_id,
                 ROW_NUMBER() OVER (PARTITION BY customer_id
                                    ORDER BY scored_at DESC, risk_profile_id DESC) AS rn
          FROM {fq(catalog, 'gold', 'customer_risk_profiles')} WHERE scoring_role = 'champion'
        )
        SELECT p.customer_id, p.segment, p.customer_type, p.risk_classification, p.display_name,
               -- the customer's country OF RECORD. The tier turns on the country, and the country reaching
               -- the Risk Engine is one the review transcribed from the case file — so the gate confirms
               -- the tier was scored against this, the country the master data holds.
               p.risk_country,
               max(cp.risk_profile_id) AS trigger_risk_profile_id,
               max(CASE WHEN s.list_type='sanctions' AND s.match_status='hit' THEN 1 ELSE 0 END) AS sanctions_hit,
               -- exact_active is match_score=1.0 (set by the screen pass), NOT the mere presence of a
               -- matched_entry_id (every hit pins one). Only a confirmed exact+active match rejects.
               max(CASE WHEN s.list_type='sanctions' AND s.match_status='hit'
                        AND s.match_score = 1.0 THEN 1 ELSE 0 END) AS sanctions_exact,
               max(CASE WHEN s.list_type='pep' AND s.match_status='hit' THEN 1 ELSE 0 END) AS pep_hit,
               max(CASE WHEN s.list_type='watchlist' AND s.match_status='hit' THEN 1 ELSE 0 END) AS watch_hit,
               max(CASE WHEN s.list_type='adverse_media' AND s.match_status='hit' THEN 1 ELSE 0 END) AS adverse_hit,
               max(CASE WHEN s.list_type='country' AND s.match_status='hit' THEN 1 ELSE 0 END) AS country_hit,
               -- Which screens' results were RECORDED for this customer, hit or clean. The hit flags above
               -- cannot express "this screen never ran": their 0 covers both a clean screen and a missing
               -- one, and reading the second as the first clears a customer nobody screened. A screen that
               -- ran leaves a screening_checks row whatever it found, so this is the established set.
               array_join(array_distinct(collect_list(s.list_type)), ',') AS screens_established,
               -- resolved beneficial ownership: the count of current UBO rows and the
               -- qualifying basis the resolver wrote. A legal entity with zero rows is UNRESOLVED (the
               -- hard blocker); the basis (ownership / control / smo_fallback) is surfaced for the audit.
               count(bo.beneficial_owner_id) AS bo_count,
               array_join(array_distinct(collect_list(bo.basis)), ',') AS bo_basis,
               array_join(array_distinct(collect_list(bo.full_name)), ', ') AS bo_names,
               -- real identity outcome from the document parse (document_ai), NOT a hardcode
               max(CASE WHEN idv.verification_outcome = 'verified' THEN 1 ELSE 0 END) AS id_verified,
               max(CASE WHEN idv.customer_id IS NOT NULL THEN 1 ELSE 0 END) AS id_present,
               -- address is its OWN requirement (AMLR Art. 22), read from a readable proof-of-address
               -- document. A passport proves who somebody is, never where they live.
               max(CASE WHEN adr.customer_id IS NOT NULL THEN 1 ELSE 0 END) AS address_verified
        FROM {cohort_table} p
        LEFT JOIN {fq(catalog, 'gold', 'screening_checks')} s
               ON s.customer_id = p.customer_id AND s.transaction_id IS NULL
        LEFT JOIN (
            SELECT legal_entity_customer_id, beneficial_owner_id, full_name,
                   CASE WHEN is_senior_managing_official THEN 'smo_fallback'
                        WHEN control_via_other_means THEN 'control'
                        ELSE 'ownership' END AS basis
            FROM {fq(catalog, 'gold', 'beneficial_owners')} WHERE effective_to IS NULL
        ) bo ON bo.legal_entity_customer_id = p.customer_id
        LEFT JOIN (
            SELECT DISTINCT customer_id FROM {fq(catalog, 'gold', 'documents')}
            WHERE document_type = 'utility_bill' AND extraction_quality = 'good'
        ) adr ON adr.customer_id = p.customer_id
        LEFT JOIN {fq(catalog, 'gold', 'customer_identity_verifications')} idv
               ON idv.customer_id = p.customer_id
        LEFT JOIN champ cp ON cp.customer_id = p.customer_id AND cp.rn = 1
        GROUP BY p.customer_id, p.segment, p.customer_type, p.risk_classification, p.display_name,
                 p.risk_country
    """).collect()


def _established_screens(row) -> frozenset[str]:
    """The screen types whose result was recorded for this customer, from a findings row.

    Shared by all three headless paths: each reads the same comma-joined ``screens_established`` column,
    and the gate needs the set rather than the string. An absent or empty column yields the empty set,
    which the gate treats as nothing established — so a findings query that forgets the column blocks its
    cohort to humans instead of clearing it.
    """
    try:
        raw = row["screens_established"]
    except (KeyError, TypeError, ValueError):
        return frozenset()
    return frozenset(t for t in (raw or "").split(",") if t)


def _decide_pass(spark, catalog, *, cdd_trigger_type: str = "onboarding"):
    """Review every prospect, then gate what those reviews established.

    The agent runs first and its evidence is persisted; the aggregation then reads that evidence and
    ``gate.apply_gate`` turns it into a verdict per customer, written as
    one set-based INSERT.
    """
    assessments = _review_cohort(spark, catalog, trigger_type=cdd_trigger_type)
    agg = _cohort_findings(spark, catalog)

    items: list[dict] = []
    rows: list[dict] = []
    for r in agg:
        screens = []
        if r["sanctions_hit"]:
            # exact_active drives reject-vs-escalate; a non-exact sanctions hit is a review signal.
            screens.append(ScreenHit("sanctions", "hit", exact_active=bool(r["sanctions_exact"])))
        for lt, flag in (("pep", r["pep_hit"]), ("watchlist", r["watch_hit"]),
                         ("adverse_media", r["adverse_hit"]), ("country", r["country_hit"])):
            if flag:
                screens.append(ScreenHit(lt, "hit"))
        # ownership: a legal entity with >=1 resolved UBO row is resolved, and the basis
        # (ownership / control / smo_fallback the resolver wrote) rides into the decision rationale; zero
        # rows means the resolver could not reach a natural person (circular / nominee) → hard blocker.
        # Individuals have no ownership to resolve.
        if r["customer_type"] == "legal_entity":
            resolved = (r["bo_count"] or 0) > 0
            ownership = OwnershipResult(
                ubo_resolved=resolved,
                unresolved_reason=None if resolved else "ultimate beneficial owner could not be resolved to a natural person",
                resolution_basis=(r["bo_basis"] or None) if resolved else None,
                identified_ubos=tuple(n for n in (r["bo_names"] or "").split(", ") if n),
            )
        else:
            ownership = OwnershipResult()
        # identity from the real parse: present = a verification row exists; verified = it passed
        # (good scan). A failed/absent parse → unverified → decision escalates (AMLR Art. 23), not onboards.
        # Address is its OWN requirement (AMLR Art. 22) read from its own document — a passport proves who
        # somebody is, never where they live, so deriving one from the other would clear a customer on
        # evidence that was never gathered.
        id_verified = bool(r["id_verified"])
        id_present = bool(r["id_present"])
        identity = IdentityResult(verified=id_verified, document_present=id_present,
                                  address_verified=bool(r["address_verified"]))
        rows.append({
            "row": r, "screens": screens, "ownership": ownership, "identity": identity,
            "findings": {
                "customer_id": r["customer_id"], "segment": r["segment"],
                "display_name": r["display_name"],
                # risk_classification is filled in below from the tier the AGENT scored, not the stored
                # champion profile — that profile predates this review's screens.
                "customer_type": r["customer_type"],
                "sanctions_hit": bool(r["sanctions_hit"]), "pep_hit": bool(r["pep_hit"]),
                "watchlist_hit": bool(r["watch_hit"]), "adverse_media_hit": bool(r["adverse_hit"]),
                "country_hit": bool(r["country_hit"]),
                "bo_count": r["bo_count"], "bo_basis": r["bo_basis"], "bo_names": r["bo_names"],
                "ubo_unresolved": ownership.ubo_resolved is False,
                "id_verified": id_verified, "id_present": id_present,
            },
        })

    for x in rows:
        r = x["row"]
        required_evidence, assessment = assessments[r["customer_id"]]
        # The tier the AGENT scored, from the facts its own checks established. The stored champion profile
        # predates this review, so it cannot know what these screens found — depth-labelling a freshly
        # discovered sanctions hit against a stale-clean tier would call it simple due diligence. Absent
        # (the tool never ran, or came back unknown) → None, which the decision rule treats as EDD.
        tier = assessment.get("risk_tier")
        x["findings"]["risk_classification"] = tier
        # Confidence is measured here, not by the agent: it is derived from what the evidence
        # establishes, so it can only be computed once that evidence has been gathered and read back.
        assessment["measured_confidence"] = measure_evidence_confidence(
            x["findings"],
            screen_hit_count=sum(1 for s in x["screens"] if s.status == "hit"),
            evidence_checked=assessment["gate_evaluated"])
        inp = CaseEvidence(
            customer_id=r["customer_id"], segment=r["segment"],
            identity=x["identity"], screens=x["screens"],
            screens_established=_established_screens(r),
            required_evidence=required_evidence,
            ownership=x["ownership"], risk_classification=tier,
            measured_confidence=assessment["measured_confidence"],
            # The review transcribes the country from its case file into its own score_risk call, so the
            # gate confirms the tier was scored against the country of record rather than a retyped one.
            # What each check was performed ON, beside the customer's name and country OF RECORD. The
            # review transcribes both into its own tool calls, so confirming them against the master
            # data is what stops a check performed on the wrong subject reading as a clean one.
            # The owner count is confirmed against the ownership ON RECORD, which is what the Risk Engine's
            # opacity factors should have been weighted from — a tier scored against a smaller structure
            # than the file holds describes a simpler company than the one being onboarded.
            subjects=confirm_subjects(assessment.get("messages") or [],
                                     name=r["display_name"], country=r["risk_country"],
                                     segment=r["segment"], owner_count=int(r["bo_count"] or 0)),
        )
        items.append({"inp": inp, "trigger_risk_profile_id": r["trigger_risk_profile_id"],
                      "agent_recommendation": assessment.get("recommendation"),
                      "customer_type": r["customer_type"], "assessment": assessment})

    # the gate + the set-based cdd_records write are shared with the event-driven refresh; onboarding
    # only differs in how `items` were assembled above (identity-from-parse, resolved ownership).
    return persist_cohort_decisions(spark, catalog, items, cdd_trigger_type="onboarding")


def persist_cohort_decisions(spark, catalog, items: list[dict], *, cdd_trigger_type: str) -> dict:
    """Run the pure decision on each cohort member and INSERT all cdd_records in ONE set-based write —
    the shared tail of BOTH onboarding (batch_onboard) and event-driven refresh (refresh_cohort). The
    two paths differ only in how they assemble `items` and in `cdd_trigger_type`; the gate loop,
    the ULID cdd_id, the risk-calibrated next_review_date, and the set-based append are identical here.

    Each item: ``{"inp": CaseEvidence, "customer_type": str, "agent_recommendation"?: str,
    "trigger_screening_id"?: str, "trigger_alert_id"?: str, "trigger_risk_profile_id"?: str}`` — the
    review's own conclusion plus the per-customer trigger provenance pinned on its row.

    ``customer_type`` is REQUIRED rather than defaulted, because neither default is safe: assuming
    ``individual`` exempts an entity from the ownership invariants only entities carry, and assuming
    ``legal_entity`` makes every genuine person fail them. A caller that does not know the type cannot
    produce an auditable row, so it fails loud here instead.
    Returns ``{"decisions": Counter of cdd_status}``.
    """
    rows = []
    gate_rows = []
    for it in items:
        inp = it["inp"]
        customer_type = it.get("customer_type")
        if customer_type not in ("individual", "legal_entity"):
            raise ValueError(f"persist_cohort_decisions: {inp.customer_id} has no usable customer_type "
                             f"({customer_type!r}) — the ownership obligations on the row depend on it")
        gate = apply_gate(inp)
        # The review's own conclusion, checked by the gate: on a straight-through case it stands as it is
        # (KYC-011 zero manual touch), and where the gate refuses it the refusal is recorded.
        proposal = it.get("agent_recommendation")
        verdict, blocked = resolve_verdict(proposal, gate)
        # The audit row for the control itself (GOV-005): what the gate ALLOWED, beside what the review DID.
        gate_rows.append({"customer_id": inp.customer_id, "check_result": gate.result,
                          "block_reason": "; ".join(gate.block_reasons) or None})
        # The work is finished only where nobody is owed a decision on it, which is the same set that reaches
        # the reviewer's queue. A 'fail' is queued and suspends at the human step like a 'review' does, so
        # recording it complete asserted a sign-off that had not happened.
        cdd_status = "in_progress" if verdict in REVIEWABLE_VERDICTS else "complete"
        # Review interval (months) for the tier — NULL when tier unknown OR still in_progress (no
        # completed_at to add to). Only complete rows get a next_review_date.
        review_months = (REVIEW_MONTHS_BY_TIER.get(inp.risk_classification)
                         if cdd_status == "complete" else None)
        # Machine 'why' — why the gate blocked, or the basis it passed on. Distinct from a later human
        # disposition.
        reasons = gate.block_reasons or ([gate.pass_basis] if gate.pass_basis else [])
        decision_rationale = "; ".join(reasons) if reasons else None
        # Which queue a case needing a person went to. The LANE supplies it for wealth and corporate; a
        # confirmed sanctions fail in the retail lane resolves none, so without a fallback the verdict sat in
        # the governed record and on nobody's desk. Every verdict a person is owed a decision on names a
        # queue, matching the live writer.
        routed_to = gate.routed_to or ("reviewer" if verdict in REVIEWABLE_VERDICTS else None)
        # cdd_id minted HERE rather than in the DataFrame: the verdict row's identity has to be known on
        # the driver so the evidence plan can reference the exact verdict its reasoning produced.
        rows.append((new_ulid(), inp.customer_id, gate.cdd_type, cdd_trigger_type,
                     it.get("trigger_screening_id"), it.get("trigger_alert_id"),
                     it.get("trigger_risk_profile_id"), cdd_status,
                     verdict, Decimal(str(gate.confidence)),
                     # Keyed on the STATUS, so the completion timestamp cannot contradict it. Keyed on the
                     # verdict, a 'fail' was written in_progress AND stamped completed.
                     "now" if cdd_status == "complete" else None, review_months,
                     decision_rationale, proposal, (None if proposal is None else blocked),
                     routed_to, inp.segment, customer_type))

    if not rows:
        return {"decisions": {}}
    schema = StructType([
        StructField("cdd_id", StringType(), False),
        StructField("customer_id", StringType(), False),
        StructField("cdd_type", StringType(), False),
        StructField("cdd_trigger_type", StringType(), False),
        StructField("trigger_screening_id", StringType(), True),
        StructField("trigger_alert_id", StringType(), True),
        StructField("trigger_risk_profile_id", StringType(), True),
        StructField("cdd_status", StringType(), False),
        StructField("cdd_decision", StringType(), False),
        StructField("decision_confidence", DecimalType(4, 3), False),
        StructField("_completed", StringType(), True),
        StructField("_review_months", IntegerType(), True),
        StructField("decision_rationale", StringType(), True),
        StructField("agent_recommendation", StringType(), True),
        StructField("blocked_by_gate", BooleanType(), True),
        StructField("reviewer", StringType(), True),
        StructField("segment_reviewed", StringType(), False),
        StructField("customer_type_reviewed", StringType(), False),
    ])
    # cdd_id is a ULID (time-sortable) so v_cdd_current's completed_at tie-break resolves to the genuine
    # latest row, not an arbitrary uuid. next_review_date = completed_at + review-months (AMLR Art. 26).
    df = (spark.createDataFrame(rows, schema)
          .withColumn("completed_at",
                      F.when(F.col("_completed").isNull(), None).otherwise(F.current_timestamp()))
          .withColumn("next_review_date",
                      F.when(F.col("_review_months").isNull(), None)
                       .otherwise(F.add_months(F.current_date(), F.col("_review_months")).cast("date")))
          .withColumn("created_at", F.current_timestamp())
          .withColumn("updated_at", F.lit(None).cast("timestamp")))
    df.select("cdd_id", "customer_id", "cdd_type", "cdd_trigger_type", "trigger_screening_id",
              "trigger_alert_id", "trigger_risk_profile_id", "cdd_status", "cdd_decision",
              "decision_confidence", "completed_at", "next_review_date", "decision_rationale",
              "agent_recommendation", "blocked_by_gate", "reviewer", "segment_reviewed",
              "customer_type_reviewed", "created_at", "updated_at").writeTo(
        f"{fq(catalog, 'gold', 'cdd_records')}").append()
    # The evidence plans reference the verdict rows just written; a plan is only meaningful alongside its
    # verdict, so it is written after — and only for the items that carry an agent assessment.
    from kyc.persist_batch import write_compliance_checks_batch, write_evidence_plans_batch
    write_evidence_plans_batch(
        spark, catalog,
        [{"cdd_id": row[0], "customer_id": row[1], "cdd_trigger_type": cdd_trigger_type,
          "assessment": it["assessment"]}
         for row, it in zip(rows, items) if it.get("assessment")])
    # The control's own record (GOV-005) — one row per gate firing, for every case including a pass.
    write_compliance_checks_batch(spark, catalog, gate_rows)

    # A verdict that needs a person gets its human-review step OPENED, so the reviewer's decision lands in the
    # same trace session as the diligence and the Agent Ledger shows one journey rather than a story ending at
    # "escalated to a human". Only possible here: the pause is resumed by a decision about a specific cdd_id,
    # and until the rows above were written no case had one.
    review_pauses = _open_review_pauses(rows, items)

    from collections import Counter
    _CDD_STATUS = 7
    return {"decisions": dict(Counter(row[_CDD_STATUS] for row in rows)),
            "review_pauses": review_pauses}


# Column positions in the cdd_records tuple built above, in its order. Named, because reading a verdict out of
# a positional row by number is how the wrong field ends up deciding whether a case goes to a human — and the
# neighbours here are exactly the confusable ones (segment sits beside customer_type, the machine's routing
# target beside the gate's refusal flag).
_COL_CDD_ID = 0
_COL_CUSTOMER_ID = 1
_COL_CDD_TYPE = 2
_COL_CDD_DECISION = 8
_COL_CONFIDENCE = 9
_COL_RATIONALE = 12
_COL_BLOCKED = 14
_COL_REVIEWER = 15
_COL_SEGMENT = 16


def _open_review_pauses(rows: list[tuple], items: list[dict]) -> dict:
    """Suspend the review graph for each verdict a person must act on.

    Best-effort by design: every case here is already decided, recorded and reviewable from the governed
    tables, so a pause that cannot be opened costs the trace's completeness and nothing else. It must never
    fail a batch run — and it is logged at ERROR, because a ledger that quietly stops showing the human half of
    a decision misleads an auditor about what happened.
    """
    cases = []
    endpoints: set[str] = set()
    for row, it in zip(rows, items):
        if row[_COL_CDD_DECISION] not in REVIEWABLE_VERDICTS:
            continue
        assessment = it.get("assessment") or {}
        if assessment.get("model_name"):
            endpoints.add(str(assessment["model_name"]))
        cases.append({
            "cdd_id": row[_COL_CDD_ID], "customer_id": row[_COL_CUSTOMER_ID],
            "segment": row[_COL_SEGMENT],
            # What the queue row must show a reviewer choosing what to open.
            "cdd_decision": row[_COL_CDD_DECISION], "cdd_type": row[_COL_CDD_TYPE],
            "routed_to": row[_COL_REVIEWER], "confidence": str(row[_COL_CONFIDENCE]),
            "blocked_by_gate": row[_COL_BLOCKED],
            "risk_rating": it["inp"].risk_classification,
            # whether the ownership obligations apply, so a pass a reviewer asks for records its own
            # verdict without a chat session to read the kind back from
            "customer_type": it.get("customer_type"),
            "messages": assessment.get("messages") or [],
            # The review's own closing findings, which the escalated entry point requires as proof the
            # diligence ran — a case with the flag and no findings is refused rather than handed to a reviewer
            # with an empty file.
            "analyst_findings": {"recommendation": assessment.get("recommendation"),
                                 "sufficiency": assessment.get("sufficiency"),
                                 "rationale": assessment.get("plan_rationale") or "",
                                 "evidence_gaps": assessment.get("evidence_gaps") or [],
                                 "escalation_note": assessment.get("nba_recommendation") or ""},
            # The gate's own words for why a person is needed, taken from the rationale just written, so the
            # reason the case pack states is the reason the audit row carries.
            "block_reasons": [r for r in str(row[_COL_RATIONALE] or "").split("; ") if r],
            # The session the review traced under, so the pause and the diligence share one trace session.
            "session_id": assessment.get("mlflow_session_id"),
        })
    if not cases:
        return {"opened": 0, "failed": 0}
    try:
        from databricks_langchain import ChatDatabricks

        from kyc.agent.suspend_batch import open_review_pauses_sync

        # The endpoint the cohort's reviews ran on, read off their own records rather than resolved again, so
        # every briefing is written by the model that did the work. A cohort runs on one endpoint, so more
        # than one here means the reviews disagree about what performed them — fail loud rather than pick.
        if len(endpoints) != 1:
            raise RuntimeError(f"the cohort's reviews record {len(endpoints)} model endpoint(s) "
                               f"({sorted(endpoints)}) — a briefing must be written by the model that "
                               f"performed the review, and this cannot say which that was")
        return open_review_pauses_sync(cases, llm=ChatDatabricks(endpoint=endpoints.pop()))
    except Exception:
        logger.error("could not open human-review pauses for %d escalated case(s) — all of them are decided "
                     "and reviewable; what is missing is the human step inside their traces", len(cases),
                     exc_info=True)
        return {"opened": 0, "failed": len(cases)}


# The KYC-owned gold tables the batch writes, each keyed to the customer being onboarded. Used by the
# full_refresh purge — every entry deletes ONLY the batch's silver-backed population (so live walk-in
# rows for minted KYC-* ids, which the batch can't recreate, are never touched).
_BATCH_OUTPUT_TABLES = (
    ("cdd_records", "customer_id"),
    ("cdd_evidence_plans", "customer_id"),
    ("screening_checks", "customer_id"),
    ("customer_identity_verifications", "customer_id"),
    ("documents", "customer_id"),
    ("customer_profiles", "customer_id"),
    ("beneficial_owners", "legal_entity_customer_id"),
    ("beneficial_owner_verifications", None),   # keyed by beneficial_owner_id → resolve via BO join
    ("ownership_structures", "legal_entity_customer_id"),
)

# The batch's output outside the KYC schema. The gate's own audit rows live in `audit` alongside the
# traces, because the control record is read by reporting and the ledger rather than by KYC.
_BATCH_AUDIT_TABLES = (("compliance_checks", "customer_id"),)


def _purge_kyc_batch_output(spark, catalog: str, kyc_schema: str) -> dict:
    """full_refresh: delete the batch's own KYC gold output so a re-run regenerates the whole
    population cleanly (e.g. to drop rows a superseded pass wrote — the append-only tables never
    overwrite on their own). SCOPED and non-destructive to everything the batch doesn't own:

      * only rows whose customer is in ``silver.customers`` are deleted — the batch's population. Live
        walk-ins (minted ``KYC-*`` ids with no silver row) survive: the batch cannot recreate them, so
        wiping them would lose real onboardings;
      * ``screening_checks`` deletes ONLY onboarding rows (``transaction_id IS NULL``) for that
        population — the screening module's transaction screens (multi-writer table) are untouched;
      * ``beneficial_owner_verifications`` (keyed by beneficial_owner_id) is scoped via a join back to
        its entity's silver membership, same population rule.

    Returns per-table deleted counts. DESTRUCTIVE — gated behind the full_refresh flag (default off).
    """
    from agent_framework.sql import safe_identifier
    cat = safe_identifier(catalog, what="catalog")
    sch = safe_identifier(kyc_schema, what="kyc_schema")
    in_pop = f"SELECT customer_id FROM {fq(cat, 'silver', 'customers')}"
    deleted: dict[str, int] = {}
    for table, key in _BATCH_OUTPUT_TABLES:
        fqn = fq(cat, sch, table)
        before = spark.table(fqn).count()
        if table == "screening_checks":
            # onboarding screens only (transaction_id NULL) for the silver population — leave the
            # screening module's transaction screens intact.
            where = f"transaction_id IS NULL AND customer_id IN ({in_pop})"
        elif table == "beneficial_owner_verifications":
            # keyed by beneficial_owner_id; scope to BOs whose entity is in the silver population.
            where = (f"beneficial_owner_id IN (SELECT beneficial_owner_id FROM {fq(cat, sch, 'beneficial_owners')} "
                     f"WHERE legal_entity_customer_id IN ({in_pop}))")
        else:
            where = f"{key} IN ({in_pop})"
        spark.sql(f"DELETE FROM {fqn} WHERE {where}")
        deleted[table] = before - spark.table(fqn).count()
    for table, key in _BATCH_AUDIT_TABLES:
        fqn = fq(cat, "audit", table)
        try:
            before = spark.table(fqn).count()
        except Exception:
            continue   # the audit schema has not been provisioned in this catalog yet
        spark.sql(f"DELETE FROM {fqn} WHERE {key} IN ({in_pop})")
        deleted[table] = before - spark.table(fqn).count()
    return deleted


def batch_onboard(spark, catalog: str, *, kyc_schema: str = "gold", full_refresh: bool = False,
                  max_prospects: int = 0) -> dict:
    # catalog/kyc_schema are interpolated into the pass SQL (Spark can't bind identifiers); validate
    # them as bare identifiers so job config can never carry SQL. Prospect values (display_name,
    # risk_country) are SQL column references inside the passes, not Python-interpolated — safe.
    from agent_framework.sql import safe_identifier
    safe_identifier(catalog, what="catalog")
    safe_identifier(kyc_schema, what="kyc_schema")
    purged = None
    if full_refresh:
        # DESTRUCTIVE (opt-in): clear the batch's own silver-backed output first, so the run below
        # regenerates the whole population — and stale rows a prior/superseded pass wrote (e.g. old
        # source='manual' identity verifications) are gone. Live walk-ins + transaction screens survive.
        purged = _purge_kyc_batch_output(spark, catalog, kyc_schema)
        print(f"full_refresh: purged KYC batch output (silver population only): {purged}")
    n = _prospect_view(spark, catalog, max_prospects=max_prospects)
    if n == 0:
        return {"prospects": 0, "decisions": {}, "purged": purged}
    # What the agent READS before it starts, mirroring the live path: the parsed identity document (the
    # upload endpoint's job for a walk-in) and the registry's stated ownership chain. Both are ingestion;
    # the diligence over them is the agent's.
    _document_pass(spark, catalog, kyc_schema)
    _registry_pass(spark, catalog)
    # The purpose-and-nature declaration follows from the segment — a book customer has nobody to ask.
    _profile_pass(spark, catalog)
    # The reviews themselves, then the verdict from what they established.
    result = _decide_pass(spark, catalog)
    result["prospects"] = n
    result["purged"] = purged
    return result
