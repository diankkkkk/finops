"""The review queue and the case pack — what a human reviewer reads, assembled from the governed record.

A verdict of ``review`` (or a ``fail`` somebody must confirm) names a decision a person still has to make.
This module answers two questions for that person: WHICH cases are waiting, and everything known about ONE
of them.

**The queue is a query, not a table.** ``cdd_records`` already holds every case with its verdict, lane,
confidence and trigger, so a second table listing "what needs review" could disagree with the record it
describes — a case present in one and absent from the other, with no way to tell which is right. Deriving
the queue means that cannot happen: a case is in the queue exactly when the governed record says it is
undecided.

**The pack is read from ``gold`` and ``audit``, never from the Agent Ledger.** The ledger is the finer
record of what the agent did and it is worth linking to, but it is populated by a separate job with its own
failure modes — so a pack sourced from it goes blank exactly when that job has not run, and a reviewer
cannot tell an unremarkable case from an unreported one. The facts a decision rests on come from the tables
that always exist; the ledger provides the deep-dive link, which is its job.

Read-only and fail-loud: a query that cannot run raises rather than returning an empty pack, because an
empty pack reads as "nothing was found about this customer" — the most dangerous thing it could falsely say.
"""
from __future__ import annotations

from agent_framework.schema import fq

import logging
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

# Verdicts that put a case in front of a person. A `clear` that straight-through processed was never routed
# to anybody, which is what STP means; it is not in the queue and never was.
_REVIEWABLE_VERDICTS = ("review", "fail")


def _rows_as_dicts(columns: list[str], rows: list[list]) -> list[dict]:
    return [dict(zip(columns, r)) for r in rows]


def list_reviews(*, catalog: str, warehouse_id: str, status: str = "pending", limit: int = 200,
                 workspace_client=None) -> list[dict]:
    """The cases awaiting a human decision, oldest waiting first.

    Ordered the same way the Lakebase work list orders it, because this is the FALLBACK for that same queue:
    a reviewer must be offered the same case whether or not the cache is up.

    ``status``:
      * ``pending``    — the queue: undecided cases with a verdict a person must act on;
      * ``resolved``   — cases a person has already disposed of, so a reviewer can find their own work;
      * ``superseded`` — undecided verdicts a LATER verdict for the same customer replaced;
      * ``all``        — every one of them.

    Each entry carries what the queue list must show to let somebody CHOOSE what to open — the verdict, the
    lane, why the gate refused it, the risk tier and how long it has waited — and nothing more. The pack is
    a separate call, so opening the queue does not read every document for every case.
    """
    from agent_framework.sql import result_columns, safe_identifier

    if status not in ("pending", "resolved", "superseded", "all"):
        raise ValueError(f"list_reviews: status must be pending|resolved|superseded|all — got {status!r}")
    if not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise ValueError(f"list_reviews: limit must be 1-1000 — got {limit!r}")

    cat = safe_identifier(catalog, what="catalog")
    verdicts = ", ".join(f"'{v}'" for v in _REVIEWABLE_VERDICTS)   # module constants, not caller input

    # An open case is one no disposition has concluded. Derived by anti-join rather than read from
    # cdd_status alone: status is a single value that a failed write could leave behind, while the presence
    # of a concluding disposition is the fact that actually decides whether somebody still owes a decision.
    #
    # SUPERSEDED is the second way a case stops being work: a later verdict for the same customer replaced
    # it. That is the shape a send-back produces — the reviewer's request concludes nothing, so this verdict
    # correctly stays undecided, and the re-review records a fresh one. Both rows are genuine, so neither is
    # hidden; they are just separated, because two entries for one customer is the state in which the wrong
    # one gets worked. Read off the cdd_id, a ULID, so "later" is a fact rather than an assumption about
    # write order. This fallback and the Lakebase work list must agree on that, or which entry a reviewer
    # sees would depend on whether the cache happened to be up.
    superseded = (f"EXISTS (SELECT 1 FROM {fq(cat, 'gold', 'cdd_records')} n "
                  f"WHERE n.customer_id = r.customer_id AND n.cdd_id > r.cdd_id "
                  f"AND n.cdd_decision IN ({verdicts}))")
    where = {
        "pending": f"d.cdd_id IS NULL AND NOT {superseded}",
        "resolved": "d.cdd_id IS NOT NULL",
        "superseded": f"d.cdd_id IS NULL AND {superseded}",
        "all": "TRUE",
    }[status]

    cols, rows = result_columns(
        f"""SELECT r.cdd_id, r.customer_id, r.cdd_decision, r.cdd_type, r.cdd_trigger_type,
                   r.segment_reviewed, r.customer_type_reviewed, r.decision_confidence,
                   r.blocked_by_gate, r.agent_recommendation, r.decision_rationale,
                   r.cdd_status,
                   -- WHERE the gate routed it (a queue name, machine metadata) and WHO signed it off (a
                   -- person, from the disposition). Two different facts: naming the column `reviewer` for
                   -- both is how a queue name gets read as a human's decision.
                   r.reviewer AS routed_to,
                   d.reviewed_by AS signed_off_by,
                   p.risk_classification, p.risk_score,
                   cast(r.created_at AS STRING) AS created_at,
                   datediff(current_date(), cast(r.created_at AS DATE)) AS days_waiting,
                   d.cdd_id IS NOT NULL AS is_resolved
              FROM {fq(cat, 'gold', 'cdd_records')} r
              LEFT JOIN (SELECT cdd_id, reviewed_by,
                                row_number() OVER (PARTITION BY cdd_id
                                                   ORDER BY reviewed_at) AS rn
                           FROM {fq(cat, 'gold', 'cdd_dispositions')}
                          WHERE disposition_outcome IN ('concur', 'override', 'senior_approval')) d
                     ON d.cdd_id = r.cdd_id AND d.rn = 1
              LEFT JOIN (SELECT customer_id, risk_classification, risk_score,
                                row_number() OVER (PARTITION BY customer_id
                                                   ORDER BY scored_at DESC) AS rn
                           FROM {fq(cat, 'gold', 'customer_risk_profiles')}
                          WHERE scoring_role = 'champion') p
                     ON p.customer_id = r.customer_id AND p.rn = 1
             WHERE r.cdd_decision IN ({verdicts}) AND {where}
             -- Oldest waiting first, the same order the Lakebase work list uses. A reviewer working a queue
             -- should take the person who has waited longest, and newest-first starves the bottom of it —
             -- but the deciding reason is that this is a FALLBACK for the same queue: an order that depends
             -- on whether the cache happened to be up means the case a reviewer opens depends on it too.
             ORDER BY r.created_at ASC
             LIMIT {int(limit)}""",
        warehouse_id=warehouse_id, workspace_client=workspace_client)
    return _rows_as_dicts(cols, rows)


def get_case_pack(*, catalog: str, warehouse_id: str, cdd_id: str, workspace_client=None) -> dict:
    """Everything a reviewer needs to decide ONE case (KYC-014), assembled from the governed tables.

    Structured as the reviewer's own questions rather than as the tables it came from:

      * ``verdict``      — what the machine concluded, how confident, whether the gate refused it, and the
                           rationale the review wrote;
      * ``identity``     — the verification result and the document behind it;
      * ``screens``      — every list screened, what matched, and WHICH EDITION was screened, so a clean
                           result is as auditable as a hit;
      * ``risk``         — the tier and its factor decomposition, with the recipe versions pinned;
      * ``ownership``    — the resolved beneficial owners for a legal entity;
      * ``documents``    — what was collected, and how well each parsed;
      * ``gate``         — the control's own record: what it allowed or refused, and why;
      * ``dispositions`` — anybody who has already acted on this case (a reroute, or a first signature
                           awaiting a second).

    Raises when the case does not exist — a pack for an unknown case would be an empty pack, and an empty
    pack reads as "nothing is known about this customer".
    """
    from agent_framework.sql import result_columns, safe_identifier

    if not cdd_id:
        raise ValueError("get_case_pack: cdd_id required")
    cat = safe_identifier(catalog, what="catalog")
    p = [{"name": "cid", "value": cdd_id, "type": "STRING"}]

    def q(sql: str, params=None) -> list[dict]:
        cols, rows = result_columns(sql, warehouse_id=warehouse_id, parameters=params or p,
                                   workspace_client=workspace_client)
        return _rows_as_dicts(cols, rows)

    verdict = q(
        f"""SELECT cdd_id, customer_id, cdd_decision, cdd_type, cdd_trigger_type, cdd_status,
                   decision_confidence, agent_recommendation, blocked_by_gate, decision_rationale,
                   segment_reviewed, customer_type_reviewed, reviewer,
                   cast(created_at AS STRING) AS created_at,
                   cast(next_review_date AS STRING) AS next_review_date,
                   trigger_screening_id, trigger_alert_id, trigger_risk_profile_id
              FROM {fq(cat, 'gold', 'cdd_records')} WHERE cdd_id = :cid""")
    if not verdict:
        raise ValueError(f"get_case_pack: no case with cdd_id {cdd_id!r}")
    v = verdict[0]
    customer_id = v["customer_id"]
    cp = [{"name": "cust", "value": customer_id, "type": "STRING"}]

    # Who the customer IS comes from silver (the bank's own feed). LEFT-joined on the satellites because a
    # walk-in is a natural person with no legal-entity row and vice versa — an absent satellite is the
    # normal case, not a fault.
    # The seven reads below are INDEPENDENT of each other — each answers a different question about the same
    # customer — so they are issued CONCURRENTLY. Run in sequence they cost seven warehouse round-trips one
    # after another, which is what made opening a case take seconds; overlapped, the page waits for the
    # slowest single query rather than the sum of all of them. Each is its own statement on its own thread,
    # so a slow one delays only itself.
    _sql: dict[str, str] = {}

    def later(name: str, sql: str) -> None:
        _sql[name] = sql

    later("customer",
        f"""SELECT c.customer_id, c.customer_type, c.segment,
                   i.full_name, cast(i.date_of_birth AS STRING) AS date_of_birth,
                   i.nationalities, i.country_of_residence, i.special_status,
                   e.legal_name, e.legal_form, e.registration_number, e.country_of_creation,
                   e.nominee_shareholders, e.nominee_directors
              FROM {fq(cat, 'silver', 'customers')} c
              LEFT JOIN {fq(cat, 'silver', 'customers_individuals')} i USING (customer_id)
              LEFT JOIN {fq(cat, 'silver', 'customers_legal_entities')} e USING (customer_id)
             WHERE c.customer_id = :cust""")

    later("identity",
        f"""SELECT verification_outcome, verification_source, verification_score,
                   document_type, cast(verified_at AS STRING) AS verified_at
              FROM {fq(cat, 'gold', 'customer_identity_verifications')}
             WHERE customer_id = :cust ORDER BY verified_at DESC""")

    # screened_against_version is included deliberately: a clean screen is the positive claim "we looked and
    # this person is not designated", and that claim is only auditable if the record says what was looked at.
    #
    # The LATEST screen per list, not every screen ever run. screening_checks is append-only across passes —
    # an onboarding, then each periodic review, then each re-review — so an unfiltered read grew one row per
    # list per pass and rendered the same battery eight times over. A reviewer scrolling eight identical
    # sanctions rows cannot see which one their decision rests on, and the repetition itself reads as eight
    # findings. The earlier passes stay in the table and stay queryable; they are history, not this case.
    later("screens",
        f"""SELECT list_type, match_status, matched_entry_id, match_score, screened_against_version,
                   cast(screened_at AS STRING) AS screened_at
              FROM (SELECT *, row_number() OVER (PARTITION BY list_type ORDER BY screened_at DESC) AS rn
                      FROM {fq(cat, 'gold', 'screening_checks')}
                     WHERE customer_id = :cust AND transaction_id IS NULL)
             WHERE rn = 1
             ORDER BY list_type""")

    # The AMLA three-step decomposition (inherent → controls → residual) plus the pinned recipe versions:
    # a reviewer disagreeing with a tier needs to see WHICH factor drove it and under which methodology,
    # not just the label.
    later("risk",
        f"""SELECT risk_classification, risk_score, inherent_risk, controls_quality, residual_risk,
                   score_completeness, segment_scored, country_of_residence_scored, pep_status_scored,
                   product_risk_scored, channel_scored,
                   risk_factors_version, risk_category_weights_version, controls_quality_version,
                   cast(scored_at AS STRING) AS scored_at
              FROM {fq(cat, 'gold', 'customer_risk_profiles')}
             WHERE customer_id = :cust AND scoring_role = 'champion'
             ORDER BY scored_at DESC LIMIT 1""")

    # Current owners only (effective_to IS NULL): the table is effective-dated, so without that filter a
    # superseded resolution's owners appear alongside the current ones and the percentages read as
    # exceeding 100%.
    later("ownership",
        f"""SELECT full_name, ownership_percentage, control_type, control_via_other_means,
                   is_senior_managing_official, relationship_source
              FROM {fq(cat, 'gold', 'beneficial_owners')}
             WHERE legal_entity_customer_id = :cust AND effective_to IS NULL
             ORDER BY ownership_percentage DESC""")

    later("documents",
        f"""SELECT document_id, document_type, extraction_quality,
                   cast(uploaded_at AS STRING) AS uploaded_at
              FROM {fq(cat, 'gold', 'documents')} WHERE customer_id = :cust ORDER BY uploaded_at DESC""")

    # The gate firing this verdict rests on — the most recent one, not every firing in the customer's
    # history. One row is written per pass, so a customer reviewed eight times showed a reviewer the same
    # block reason eight times, and repetition reads as eight separate findings rather than one control
    # firing once per review. The earlier firings remain in audit.compliance_checks, where they belong.
    later("gate",
        f"""SELECT check_type, check_result, block_reason, cast(checked_at AS STRING) AS checked_at
              FROM {fq(cat, 'audit', 'compliance_checks')}
             WHERE customer_id = :cust ORDER BY checked_at DESC LIMIT 1""")

    # The dispositions read keys on the cdd_id, not the customer — a customer can have several verdicts and
    # only this one's sign-offs belong on this pack.
    _by_cdd = {"dispositions":
        f"""SELECT disposition_id, disposition_outcome, system_decision, human_decision, rationale,
                   reviewed_by, cast(reviewed_at AS STRING) AS reviewed_at
              FROM {fq(cat, 'gold', 'cdd_dispositions')} WHERE cdd_id = :cid ORDER BY reviewed_at"""}

    with ThreadPoolExecutor(max_workers=8, thread_name_prefix="case-pack") as pool:
        futures = {name: pool.submit(q, sql, cp) for name, sql in _sql.items()}
        futures.update({name: pool.submit(q, sql, p) for name, sql in _by_cdd.items()})
        # A failure in ANY part raises here, which is deliberate: a pack silently missing its screening
        # section would show a reviewer a case that looks unremarkable because the adverse facts failed to
        # load. Better to fail the request and say so.
        results = {name: f.result() for name, f in futures.items()}

    return {
        "verdict": v,
        "customer": (results["customer"] or [None])[0],
        "identity": results["identity"],
        "screens": results["screens"],
        "risk": (results["risk"] or [None])[0],
        "ownership": results["ownership"],
        "documents": results["documents"],
        "gate": results["gate"],
        "dispositions": results["dispositions"],
        # The Agent Ledger holds the step-by-step story. Named rather than fetched: it lives in another
        # schema, is written by a separate job, and a pack that waits on it would go blank when that job
        # has not run.
        "trace_key": {"customer_id": customer_id, "cdd_id": cdd_id},
    }
