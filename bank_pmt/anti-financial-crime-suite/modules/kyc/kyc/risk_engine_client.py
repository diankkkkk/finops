"""KYC ↔ Risk Engine integration — read the classification, never compute it.

Two paths, one boundary rule (KYC never scores risk itself, and never imports the scorer — it calls
the served endpoint or reads the published table):
  * live   — the conversational agent's ``score_risk`` tool assembles a feature vector for the
             customer (``assemble_risk_features``, KYC-owned SQL over tables KYC may read: silver
             identity, reference country risk, and its own gold screening rows) and POSTs it to the
             ``afc-risk-engine`` Model Serving endpoint (``score_via_endpoint``), getting the tier
             back synchronously — so the CDD decision can be made in-conversation without waiting for
             a batch. This is the engine's *integration point*.
  * batch  — ``read_risk_tier`` reads ``gold.v_customers_current`` (the persisted champion score the
             Risk Engine's batch wrote). Used by the headless onboarding pass after the risk batch.

Either way KYC also records the re-score trigger by writing its ``cdd_records`` row with
``cdd_trigger_type='onboarding'`` (done in persist.write_cdd_record) — the RSK-004 audit/async path.

Fail-closed: an unscored customer (no row in the view / an endpoint error / a feature vector that
can't be assembled) yields ``None``, which the decision logic treats as "not yet scored" → escalate,
never a silent low.

Boundary note: the feature SQL below reproduces the endpoint's INPUT contract (the RiskFeatures field
names the served model expects) from tables KYC is allowed to read — it does NOT import
``risk_engine`` code. The serving endpoint's input schema is a public contract; assembling a vector
for it is integration, not a cross-module code call.
"""
from __future__ import annotations

from agent_framework.schema import fq

import json
import logging

# ── LIVE (conversational) feature assembly — for a NEW customer who is NOT in the master data ──
# A genuine walk-in has no silver.customers row, so the live scorer must NOT read customer master.
# It builds the RiskFeatures vector from what the conversation itself established:
#   * geography  — the country code the customer stated → resolved to a tier via reference config
#                  (reference.v_country_risk_current works for ANY code; no customer row needed);
#   * customer   — the PEP / sanctions / adverse-media outcomes the agent's screening tools already
#                  returned this conversation (passed in, not re-queried against a customer id);
#   * segment    — the lane.
# Product/channel flags are left absent exactly as the batch leaves them. This is the ONLY hard input
# (the country tier); if it can't resolve, fail-closed to None → the agent escalates. There is NO
# dependency on silver.customers — onboarding a person not yet in the master data is the whole point.

logger = logging.getLogger(__name__)


def _resolve_country_tier(catalog: str, country_code: str, warehouse_id: str,
                          workspace_client=None) -> tuple[str | None, str | None]:
    """Resolve an ISO country code to (risk_level, country_risk_id) from reference config. Works for
    any code — reference data, not customer-specific. Returns (None, None) if unresolved."""
    from agent_framework.sql import result_columns, safe_identifier

    code = (country_code or "").strip().upper()
    if not code:
        return None, None
    cat = safe_identifier(catalog, what="catalog")
    try:
        cols, rows = result_columns(
            f"SELECT risk_level, country_risk_id FROM {fq(cat, 'reference', 'v_country_risk_current')} "
            f"WHERE upper(country_code) = :cc LIMIT 1",
            warehouse_id=warehouse_id, workspace_client=workspace_client,
            parameters=[{"name": "cc", "value": code, "type": "STRING"}])
    except Exception:  # noqa: BLE001
        return None, None
    if not rows:
        return None, None
    r = dict(zip(cols, rows[0]))
    return r.get("risk_level"), r.get("country_risk_id")


def assemble_risk_features_live(*, segment: str, country_code: str, catalog: str, warehouse_id: str,
                                customer_id: str, pep_hit: bool = False, sanctions_hit: bool = False,
                                adverse_media_count: int = 0, nationalities: list | None = None,
                                is_legal_entity: bool = False, has_nominees: bool = False,
                                has_indirect_control: bool = False, bo_count: int | None = None,
                                workspace_client=None) -> dict | None:
    """Assemble the RiskFeatures vector for a NEW customer from conversation facts — no master-data read.

    ``country_code`` is what the customer stated (residence/creation); the screening flags are the
    outcomes the agent's tools already produced this conversation. Ownership facts
    (``has_nominees`` / ``has_indirect_control`` / ``bo_count``) are what the corporate lane resolved
    from the conversation — RAW facts only; the Risk Engine weights them (KYC never does risk math).
    They are sent only for a legal entity (``is_legal_entity``); for an individual they are None
    (no ownership to assess). ``customer_id`` is the minted session id — a PASSTHROUGH label required
    by the endpoint schema, never a scoring feature. Returns the endpoint-shaped dict, or ``None`` if
    the country tier can't resolve (the one hard input → fail-closed → escalate)."""
    risk_level, country_risk_id = _resolve_country_tier(catalog, country_code, warehouse_id,
                                                        workspace_client=workspace_client)
    if not country_risk_id:
        return None
    return {
        "customer_id": (customer_id or "").strip(),
        "segment": segment,
        "country_of_residence": (country_code or "").strip().upper(),
        "country_risk_level": risk_level,
        "country_risk_id": country_risk_id,
        "nationalities": nationalities or [],
        "transaction_geography_level": None,   # no flows at onboarding
        "pep_status": "pep" if pep_hit else "none",
        "adverse_media_count": int(adverse_media_count or 0),
        "sanctions_proximity": bool(sanctions_hit),
        # ownership opacity — raw facts, entity-only (None for individuals). The scorer weights them.
        "has_nominees": bool(has_nominees) if is_legal_entity else None,
        "has_indirect_control": bool(has_indirect_control) if is_legal_entity else None,
        "bo_count": int(bo_count or 0) if is_legal_entity else None,
        # product/channel flags absent (as batch) — the scorer renormalizes over present factors
    }


# One feature row for a single customer_id, columns named as the endpoint's RiskFeatures fields.
# KYC populates what onboarding can know: identity/geography (silver + reference) and the screening
# signals KYC itself wrote to gold.screening_checks. Product/channel flags are left absent (the
# onboarding application does not assess them here) — the served scorer renormalizes over the
# categories that actually have data, so an absent factor does not pull the score toward `low`.
# MIRRORS the Risk Engine's BATCH extractor (modules/risk_engine/features/feature_sql.py::FEATURE_QUERY)
# field-for-field, so the SAME customer scores the SAME tier live and in the batch (audit consistency).
# It reads only governed tables KYC is permitted to read (silver customer master, reference country
# risk, KYC's own gold screening/ownership/relationship output) — it does NOT import risk_engine code,
# so the module boundary holds; the coupling is the shared endpoint INPUT contract, not shared code.
# KEEP IN SYNC: if the batch extractor's derivations change, change them here too (both feed one model).
RISK_FEATURE_QUERY = """
WITH me AS (
  SELECT c.customer_id, c.segment, c.customer_type,
         COALESCE(i.country_of_residence, e.country_of_creation) AS country_of_residence,
         i.nationalities                            AS nationalities,
         concat(coalesce(e.nominee_shareholders, array()),
                coalesce(e.nominee_directors, array()))   AS nominee_names
  FROM {fq(catalog, 'silver', 'customers')} c
  LEFT JOIN {fq(catalog, 'silver', 'customers_individuals')}    i USING (customer_id)
  LEFT JOIN {fq(catalog, 'silver', 'customers_legal_entities')} e USING (customer_id)
  WHERE c.customer_id = :cid
),
scr AS (
  SELECT customer_id, list_type, match_status,
         ROW_NUMBER() OVER (PARTITION BY customer_id, list_type ORDER BY screened_at DESC) AS rn
  FROM {fq(catalog, 'gold', 'screening_checks')}
  WHERE customer_id = :cid AND transaction_id IS NULL
),
media AS (
  SELECT count(*) AS hits FROM {fq(catalog, 'gold', 'screening_checks')}
  WHERE customer_id = :cid AND transaction_id IS NULL
    AND list_type = 'adverse_media' AND match_status = 'hit'
),
bo AS (
  SELECT count(*) AS bo_count,
         MAX(CASE WHEN control_type = 'indirect' THEN 1 ELSE 0 END) AS has_indirect
  FROM (SELECT beneficial_owner_id, control_type,
               ROW_NUMBER() OVER (PARTITION BY beneficial_owner_id ORDER BY effective_from DESC) AS rn
        FROM {fq(catalog, 'gold', 'beneficial_owners')} WHERE legal_entity_customer_id = :cid)
  WHERE rn = 1
),
rel AS (
  SELECT MAX(CASE WHEN relationship_type = 'correspondent' THEN 1 ELSE 0 END) AS is_correspondent,
         MAX(CASE WHEN relationship_type IN ('pep_family','close_associate') THEN 1 ELSE 0 END) AS is_pep_linked
  FROM {fq(catalog, 'gold', 'customer_relationships')}
  WHERE customer_id_1 = :cid AND relationship_status = 'active'
)
SELECT me.customer_id, me.segment, me.customer_type, me.country_of_residence, me.nationalities,
       me.nominee_names,
       cr.risk_level      AS country_risk_level,
       cr.country_risk_id AS country_risk_id,
       max(CASE WHEN sp.list_type = 'pep'       AND sp.match_status = 'hit' THEN 1 ELSE 0 END) AS pep_hit,
       max(CASE WHEN ss.list_type = 'sanctions' AND ss.match_status = 'hit' THEN 1 ELSE 0 END) AS sanctions_hit,
       (SELECT hits FROM media)         AS adverse_media_count,
       (SELECT bo_count FROM bo)        AS bo_count,
       (SELECT has_indirect FROM bo)    AS has_indirect,
       (SELECT is_correspondent FROM rel) AS is_correspondent,
       (SELECT is_pep_linked FROM rel)  AS is_pep_linked
FROM me
LEFT JOIN {fq(catalog, 'reference', 'v_country_risk_current')} cr ON cr.country_code = me.country_of_residence
LEFT JOIN (SELECT customer_id, list_type, match_status FROM scr WHERE rn = 1) sp ON sp.customer_id = me.customer_id
LEFT JOIN (SELECT customer_id, list_type, match_status FROM scr WHERE rn = 1) ss ON ss.customer_id = me.customer_id
GROUP BY me.customer_id, me.segment, me.customer_type, me.country_of_residence, me.nationalities,
         me.nominee_names, cr.risk_level, cr.country_risk_id
"""


def assemble_risk_features(*, catalog: str, customer_id: str, warehouse_id: str,
                           workspace_client=None) -> dict | None:
    """Assemble the RiskFeatures vector for one customer via the SQL warehouse (the app has no Spark).

    Returns a dict with the endpoint's field names, or ``None`` if the customer isn't in the silver
    feed / has no resolvable geography (fail-closed → the caller escalates). Product/channel flags
    are omitted (absent at onboarding); the served scorer fills their dataclass defaults and
    renormalizes.
    """
    from agent_framework.sql import result_columns, safe_identifier

    # customer_id is a BOUND parameter (:cid); catalog is a validated identifier (the API binds
    # values, not identifiers) — no string interpolation of caller data into SQL.
    sql = RISK_FEATURE_QUERY.format(catalog=safe_identifier(catalog, what="catalog"))
    try:
        cols, rows = result_columns(
            sql, warehouse_id=warehouse_id, workspace_client=workspace_client,
            parameters=[{"name": "cid", "value": customer_id, "type": "STRING"}])
        if not rows:
            return None
        r = dict(zip(cols, rows[0]))
    except Exception:
        # Fail-closed: no vector → the caller escalates. Logged at ERROR because the return value cannot
        # carry the difference: None ALSO means "this customer is not in the master data", which is a normal
        # answer for a walk-in. So a warehouse outage and a new applicant are indistinguishable downstream,
        # and the log is the only place the outage exists. print() would put it on stdout, outside the
        # structured stream an operator actually watches.
        logger.error("feature assembly failed for %s — returning None, so the case escalates as though the "
                     "customer were absent from the master data", customer_id, exc_info=True)
        return None

    if not r.get("country_risk_id") or not r.get("country_of_residence"):
        # No resolvable geography tier → the one hard input is missing → fail-closed.
        return None

    def _arr(v):
        if isinstance(v, list):
            return v
        if isinstance(v, str):
            try:
                return json.loads(v)
            except (json.JSONDecodeError, ValueError):
                return [x.strip() for x in v.strip("[]").split(",") if x.strip()]
        return []

    nats = _arr(r.get("nationalities"))
    # ── Derivations mirror the batch extractor exactly (risk_engine/features/extract.py) ──
    # pep_status: own PEP screening hit OR a PEP-family/close-associate relationship (AMLR Art. 46).
    if int(r.get("pep_hit") or 0):
        pep_status = "pep"
    elif int(r.get("is_pep_linked") or 0):
        pep_status = "family_member"
    else:
        pep_status = "none"
    # Ownership opacity — KYC sends RAW FACTS only; the Risk Engine owns the weighting (KYC never
    # does risk math). None for individuals — no ownership structure to assess (absent, not zero).
    is_entity = r.get("customer_type") == "legal_entity"
    has_nominees = (len(_arr(r.get("nominee_names"))) > 0) if is_entity else None
    has_indirect_control = (int(r.get("has_indirect") or 0) == 1) if is_entity else None
    bo_count = int(r.get("bo_count") or 0) if is_entity else None
    # correspondent_banking is OBSERVED: KYC queried customer_relationships, so absence of a
    # correspondent relationship is a real negative (False), not missing data — matching the batch
    # (this observed-negative is load-bearing: omitting it makes the scorer treat the whole channel
    # category as unobserved and renormalize, which shifts the tier vs. the batch). trade_finance /
    # non_face_to_face / third_party_introduced stay ABSENT here exactly as the batch leaves them (no
    # silver source yet); when a source exists it must be added to the BATCH extractor first, then
    # mirrored here — never live-only, which would diverge live from batch for the same customer.
    return {
        "customer_id": r["customer_id"],
        "segment": r["segment"],
        "country_of_residence": r["country_of_residence"],
        "country_risk_level": r.get("country_risk_level"),
        "country_risk_id": r.get("country_risk_id"),
        "nationalities": nats,
        "transaction_geography_level": None,   # no flows at onboarding (batch sets this at re-score)
        "pep_status": pep_status,
        "adverse_media_count": int(r.get("adverse_media_count") or 0),
        "sanctions_proximity": bool(int(r.get("sanctions_hit") or 0)),
        "has_nominees": has_nominees,
        "has_indirect_control": has_indirect_control,
        "bo_count": bo_count,
        "correspondent_banking": bool(int(r.get("is_correspondent") or 0)),
    }


def read_risk_tier(spark, catalog: str, customer_id: str) -> tuple[str | None, float | None]:
    """Return (risk_classification, risk_score) from v_customers_current, or (None, None) if the
    Risk Engine has not scored this customer yet (fail-closed → caller escalates).

    customer_id is a BOUND parameter (:cid via spark.sql args); catalog is validated as a bare
    identifier — Spark can't bind an identifier, but a validated one can never carry SQL."""
    from agent_framework.sql import safe_identifier
    cat = safe_identifier(catalog, what="catalog")
    rows = spark.sql(
        f"SELECT risk_classification, risk_score FROM {fq(cat, 'gold', 'v_customers_current')} "
        f"WHERE customer_id = :cid",
        args={"cid": customer_id},
    ).collect()
    if not rows or rows[0]["risk_classification"] is None:
        return None, None
    r = rows[0]
    return r["risk_classification"], float(r["risk_score"]) if r["risk_score"] is not None else None


def score_via_endpoint(feature_vector: dict, *, endpoint: str = "afc-risk-engine",
                       workspace_client=None) -> dict | None:
    """Call the afc-risk-engine serving endpoint with a feature vector; return the full prediction
    (or None on any error → fail-closed to escalate). Uses the Databricks SDK's serving client.

    The AFC risk methodology is AMLA-aligned: the tier (``risk_classification``) is a *function of* a
    numeric residual-risk score, and the score + its decomposition must be logged for audit (RSK-002/
    005/007/009). So this returns the whole prediction dict the pyfunc emits — ``risk_score`` (the
    numeric 1.00–4.00 residual), ``risk_classification`` (the band), and the AMLA decomposition
    (``inherent_risk``, ``controls_quality``, ``residual_risk``, ``score_completeness``, category
    contributions) — and lets the caller keep what it needs rather than collapsing to the band here.

    ``feature_vector`` is a single RiskFeatures-shaped record (the endpoint bakes the config in, so
    only the features are sent — never the recipe versions). ``workspace_client`` is injected for
    testability; defaults to a fresh ``WorkspaceClient()``.
    """
    try:
        if workspace_client is None:
            from databricks.sdk import WorkspaceClient
            workspace_client = WorkspaceClient()
        resp = workspace_client.serving_endpoints.query(
            name=endpoint, dataframe_records=[feature_vector]
        )
        preds = getattr(resp, "predictions", None)
        if not preds:
            return None
        pred = preds[0]
        # the pyfunc returns a dict per row with risk_classification + risk_score + the AMLA decomposition
        if isinstance(pred, dict):
            return pred if pred.get("risk_classification") is not None else None
        if isinstance(pred, str):
            parsed = json.loads(pred)
            return parsed if parsed.get("risk_classification") is not None else None
        return None
    except Exception:
        # Fail-closed: no prediction → the case escalates, never a silent low. Logged at ERROR because None
        # is also what a well-formed response with no classification returns, so the endpoint being DOWN is
        # invisible in the value — every customer escalating for want of a risk tier looks like a policy
        # outcome rather than an outage until somebody reads this line.
        logger.error("risk endpoint %r query failed — returning None, so the customer escalates rather than "
                     "onboarding on an unknown tier", endpoint, exc_info=True)
        return None
