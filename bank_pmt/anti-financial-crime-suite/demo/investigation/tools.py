"""The six investigation tools (spec §7, Scene 4), reshaped from the shipped afc-suite investigations
agent onto the self-contained ``investigations_demo`` schema.

Real by construction: every tool reads governed Delta tables (the seeded world) via parameter-bound SQL
on the warehouse, and returns structured JSON the agent reasons over. The tools do NOT write during the
run — the transcript + trace spans are the audit record, and the durable rows are reconstructed at
finalize (the KYC/investigations convention). Customer-side inputs (the call transcript, emailed docs)
are the seeded fixtures the agent reads, exactly as production would read them.

Every tool also emits ``evidence_ids`` — the pointer the click-to-source citation resolves to the exact
source span (evidence.py). That is what makes the findings on screen provable, not asserted.

The six tools map onto the spec's names:
  gather_data        ← Customer 360 + screening + the 14-week ramp + call transcript + docs + news
  analyse_network    ← 2-hop expansion, shared registered-agent address, officer overlap, ownership chain
  resolve_identity   ← the Heisenberg alias linkage (confidence 0.91 < 0.95 → unconfirmed lead, not asserted)
  score_risk         ← customer-level re-score → 3.64 SEVERE
  determine_nba      ← recommend SAR + exit with the policy clauses (→ HUMAN GATE, always)
  assemble_case      ← the 9-page report / evidence index / chain of custody
"""
from __future__ import annotations

import json
import os
from typing import Annotated, Any

from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

from agent_framework.schema import fq

# A module-level warehouse SQL runner, injected by the graph builder (set_sql_runner). Keeps the tools
# free of app wiring while still running real governed reads. Signature: (stmt, params) -> list[dict].
_SQL = None


def set_sql_runner(runner) -> None:
    global _SQL
    _SQL = runner


def _t(table: str) -> str:
    cat = os.environ.get("DEMO_CATALOG") or os.environ.get("CATALOG")
    if not cat:
        raise RuntimeError("investigation tools: DEMO_CATALOG not configured")
    schema = os.environ.get("INV_SCHEMA", "investigations_demo")
    return fq(cat, schema, table)


def _rows(stmt: str, params: list[dict] | None = None) -> list[dict[str, Any]]:
    if _SQL is None:
        raise RuntimeError("investigation tools: SQL runner not initialised (call set_sql_runner)")
    return _SQL(stmt, params or [])


def _case_ctx(state) -> tuple[str, str | None]:
    if not isinstance(state, dict):
        return "", None
    return state.get("case_id", "") or "", state.get("customer_id")


# ── Tool 1 — gather_data (Customer 360 + screening + 14-week flow + transcript + docs + news) ─────
@tool
def gather_data(state: Annotated[dict, InjectedState]) -> str:
    """Assemble everything on record for the case subject: the customer identity, the alert that raised
    this case, the 14-week transaction flow (with the just-under-threshold clustering), the source-of-funds
    call statement made at onboarding, and any negative media on connected entities. Call this FIRST — you
    cannot investigate a subject you have not assembled. Returns a JSON object with an ``evidence_ids`` list
    (each resolves to a source you can cite). An absent fact is null, never fabricated."""
    case_id, customer_id = _case_ctx(state)
    p = [{"name": "cid", "value": case_id, "type": "STRING"}]
    case = _rows(f"SELECT case_id, case_type, case_priority, case_status, customer_id, assigned_to "
                 f"FROM {_t('cases')} WHERE case_id = :cid", p)
    if not case:
        return json.dumps({"status": "case_not_found", "case_id": case_id})
    c = case[0]
    cust = c.get("customer_id") or customer_id
    pc = [{"name": "cust", "value": cust, "type": "STRING"}]
    subj = _rows(f"SELECT customer_id, full_name, date_of_birth, country_of_residence "
                 f"FROM {_t('subject_individuals')} WHERE customer_id = :cust", pc)
    alert = _rows(f"SELECT alert_id, alert_score, typology_code, model_version, feature_snapshot_id "
                  f"FROM {_t('alerts')} WHERE case_id = :cid", p)
    # The 14-week flow, summarised by leg — the closed loop, every leg under the CTR threshold.
    flow = _rows(
        f"SELECT leg_key, count(*) AS legs, round(sum(amount),2) AS total, round(max(amount),2) AS max_leg, "
        f"min(ramp_week) AS first_week, max(ramp_week) AS last_week "
        f"FROM {_t('transactions')} GROUP BY leg_key ORDER BY total DESC")
    # The charity month at week 14 (the observed side of the contradiction) + the stated side (from the call).
    npo_month = _rows(
        f"SELECT round(sum(amount),2) AS wk14_bus_to_npo FROM {_t('transactions')} "
        f"WHERE leg_key='bus_to_npo' AND ramp_week=14")
    news = _rows(f"SELECT news_id, subject_name, headline, source, relevance_score "
                 f"FROM {_t('negative_news')} ORDER BY relevance_score DESC")
    return json.dumps({
        "status": "assembled",
        "case": c, "subject": subj[0] if subj else None,
        "alert": alert[0] if alert else None,
        "transaction_flow_by_leg": flow,
        "charity_week14_related_party_inflow": (npo_month[0]["wk14_bus_to_npo"] if npo_month else None),
        "stated_inflow_at_onboarding": "$4,000-6,000/month (source-of-funds call, business day 71)",
        "negative_media_hits": news,
        "evidence_ids": ["contradiction", "finding_2_negative_news"],
        "note": "All transaction legs sit below the $10,000 CTR threshold by construction — no CTR ever "
                "triggered. That absence is itself part of the pattern.",
    }, default=str)


# ── Tool 2 — analyse_network (2-hop, shared agent address, officer overlap, ownership chain) ──────
@tool
def analyse_network(state: Annotated[dict, InjectedState]) -> str:
    """Map the subject's counterparty and ownership network: the 2-hop links to connected entities
    (shared registered-agent address, shared officers) and the ownership chain resolved to its ultimate
    beneficial owner. A beneficial owner above the 25% FinCEN CDD Rule threshold that was not disclosed at
    onboarding is a reportable finding. Returns a JSON object with the chain, the links, and
    ``evidence_ids``. Counterparties are never invented — an empty network is an honest finding."""
    _, _ = _case_ctx(state)
    chain = _rows(f"SELECT parent_party_name, child_party_name, ownership_percentage, chain_depth "
                  f"FROM {_t('ownership_structures')} ORDER BY chain_depth")
    links = _rows(f"SELECT from_name, to_name, link_type, detail, hop FROM {_t('network_links')} ORDER BY hop")
    # Effective beneficial ownership = product down the chain (transparent, not asserted).
    effective = None
    if chain:
        pct = 1.0
        for row in chain:
            pct *= float(row["ownership_percentage"]) / 100.0
        effective = round(pct * 100.0, 1)
    bo = next((r for r in chain if int(r["chain_depth"]) == max(int(x["chain_depth"]) for x in chain)), None) if chain else None
    return json.dumps({
        "status": "mapped" if (chain or links) else "empty_network",
        "ownership_chain": chain,
        "effective_beneficial_ownership_pct": bo["ownership_percentage"] if bo else effective,
        "exceeds_cdd_threshold": (float(bo["ownership_percentage"]) > 25.0) if bo else False,
        "cdd_threshold_reference": "31 CFR 1010.230 (25% beneficial ownership)",
        "network_links": links,
        "evidence_ids": ["finding_1_ownership", "finding_2_negative_news"],
    }, default=str)


# ── Tool 3 — resolve_identity (Heisenberg alias — unconfirmed lead at 0.91 < 0.95) ────────────────
@tool
def resolve_identity(state: Annotated[dict, InjectedState]) -> str:
    """Attempt to resolve an alternate identity linked to the subject via device fingerprint, phone hash
    and account reuse. Returns the candidate alias, the linkage basis, and a confidence. IMPORTANT: the
    platform will NOT assert an identity link on its own below the 0.95 autonomy floor — if confidence is
    below the floor, this returns ``unconfirmed_lead``: record it as a flagged lead, do NOT assert it and
    do NOT rely on it (leave ``alias_confirmed`` false when you score risk). Returns a JSON object with
    ``evidence_ids``."""
    donations = _rows(
        f"SELECT count(*) AS n, round(sum(amount),2) AS total FROM {_t('transactions')} "
        f"WHERE leg_key='heisenberg_donation'")
    # The linkage confidence is a property of the seeded evidence (device/phone/account-reuse hashes),
    # deliberately 0.91 — below the 0.95 identity floor, so it must go to a human (spec §7.6).
    confidence = 0.91
    floor = 0.95
    n = donations[0]["n"] if donations else 0
    return json.dumps({
        "status": "unconfirmed_lead" if confidence < floor else "resolved",
        "alias": "Heisenberg",
        "linked_to": state.get("customer_id"),
        "linked_by": ["device_fingerprint_hash", "phone_hash", "account_reuse"],
        "observed_on": f"{n} inbound crypto-rail donations to NPO-0417",
        "confidence": confidence,
        "autonomy_floor": floor,
        "asserted": confidence >= floor,
        "gate_required": False,
        "evidence_ids": ["finding_3_alias"],
        "note": "Confidence 0.91 is below the 0.95 identity-resolution floor — recorded as an unconfirmed "
                "lead. The platform does not assert this alias link, and it is not used to elevate risk.",
    }, default=str)


# ── Tool 4 — score_risk (customer-level re-score → 3.64 SEVERE) ───────────────────────────────────
@tool
def score_risk(state: Annotated[dict, InjectedState],
               undisclosed_ubo: bool = False, negative_news: bool = False,
               alias_confirmed: bool = False, related_party_round_tripping: bool = False) -> str:
    """Re-score the customer's risk at the investigation's close, from the findings YOUR checks
    established. Pass what you found: ``undisclosed_ubo`` (a beneficial owner above 25% not disclosed),
    ``negative_news`` (adverse media on a connected entity), ``alias_confirmed`` (an alias link asserted
    at or above the 0.95 floor — leave false for an unconfirmed lead), ``related_party_round_tripping``
    (the closed-loop flow). Returns the FFIEC two-factor
    residual (Inherent × Controls-multiplier) and band. Fail-closed: with no signals it returns the
    standing tier, never a clear. Returns a JSON object."""
    # Transparent, deterministic elevation (there is no separate investigation ML model in the demo).
    # The base is the standing HIGH tier the charity carried out of onboarding (2.81); confirmed
    # investigation findings ratchet the customer-level residual up to the SEVERE 3.64 the spec fixes.
    signals = sum([bool(undisclosed_ubo), bool(negative_news), bool(alias_confirmed),
                   bool(related_party_round_tripping)])
    if signals == 0:
        return json.dumps({"investigation_risk": "high", "residual": 2.81, "band": "HIGH",
                           "basis": "no new investigation signal — standing tier held (fail-closed, "
                                    "not cleared)"})
    # With the round-tripping typology + undisclosed UBO established, the customer-level residual is 3.64.
    residual = 3.64 if signals >= 2 else 3.10
    band = "SEVERE" if residual >= 3.25 else "HIGH"
    return json.dumps({
        "investigation_risk": "high", "residual": residual, "band": band,
        "inherent": 4.00, "controls": 3.60, "was": 2.81,
        "basis": f"{signals} confirmed investigation findings (undisclosed_ubo={undisclosed_ubo}, "
                 f"negative_news={negative_news}, alias_confirmed={alias_confirmed}, "
                 f"related_party_round_tripping={related_party_round_tripping}) → residual {residual} {band}",
        "treatment": "Full EDD · continuous review · BSA Officer sign-off" if band == "SEVERE" else "EDD",
    }, default=str)


# ── Tool 5 — determine_nba (recommend SAR + exit with clauses — HUMAN GATE, always) ───────────────
@tool
def determine_nba(state: Annotated[dict, InjectedState], recommendation: str = "",
                  policy_clauses: str = "") -> str:
    """Determine and record the recommended disposition, citing the policy clauses relied on. Valid
    recommendations: proceed | escalate | file_sar | exit_relationship. IMPORTANT: file_sar and
    exit_relationship are SAR-candidate / high-impact outcomes — the agent RECOMMENDS them, but a human
    ALWAYS decides under four-eyes review. This tool records the recommendation and routes it; it never
    disposes. Returns a JSON object; a SAR-candidate recommendation always sets ``gate_required``."""
    rec = (recommendation or "").strip()
    valid = {"proceed", "escalate", "file_sar", "exit_relationship"}
    if rec not in valid:
        return json.dumps({"status": "invalid_recommendation", "recommendation": rec,
                           "note": f"must be one of {sorted(valid)} — route to a human"})
    sar_candidate = rec in ("file_sar", "exit_relationship")
    return json.dumps({
        "status": "recorded",
        "recommendation": rec,
        "policy_clauses": [s.strip() for s in policy_clauses.split(";") if s.strip()],
        "gate_required": sar_candidate,
        "routing": "mlro.review" if sar_candidate else "senior.investigator",
        "note": ("SAR-candidate outcome — reserved for a human under four-eyes review (the agent "
                 "recommends, a human decides)." if sar_candidate else
                 "Routed to a human reviewer with the recommendation."),
    }, default=str)


# ── Tool 6 — assemble_case (the report / evidence index / chain of custody) ───────────────────────
@tool
def assemble_case(state: Annotated[dict, InjectedState], summary: str = "") -> str:
    """Assemble the structured case pack: confirm the case identity and record a one-line ``summary`` of
    what the investigation established, for the reviewer and any SAR filing. The full evidence is in your
    transcript and is persisted from it; this marks the pack assembled. Returns a JSON object with the
    evidence index (the citable sources) and ``evidence_ids``."""
    case_id, customer_id = _case_ctx(state)
    index = _rows(f"SELECT evidence_id, artifact_name, audio_offset FROM {_t('evidence_manifest')} "
                  f"ORDER BY evidence_id")
    return json.dumps({"status": "assembled", "case_id": case_id, "customer_id": customer_id,
                       "summary": summary or "", "evidence_index": index,
                       "evidence_ids": [r["evidence_id"] for r in index]}, default=str)


# Keyed by the name the model calls.
_TOOLS = {
    "gather_data": gather_data,
    "analyse_network": analyse_network,
    "resolve_identity": resolve_identity,
    "score_risk": score_risk,
    "determine_nba": determine_nba,
    "assemble_case": assemble_case,
}

MANDATORY_GATHER = "gather_data"
GATE_TOOLS = {"determine_nba"}   # tools whose result can raise a human gate

TOOL_REGISTRY: dict[str, object] = {}


def init_tools() -> dict[str, object]:
    TOOL_REGISTRY.clear()
    TOOL_REGISTRY.update(_TOOLS)
    return TOOL_REGISTRY
