"""Three fixed, auditable LangGraphs for the onboarding narrative."""
from __future__ import annotations

import json
import time
from typing import Any, Awaitable, Callable, TypedDict

from .events import EventStore, RunEvent
from .fixtures import FixtureRegistry
from .tools import DatabricksTools
from .call_sessions import CALL_SESSIONS


class GraphState(TypedDict, total=False):
    run_id: str
    session_id: str
    lane: str
    registry: FixtureRegistry
    tools: DatabricksTools
    store: EventStore
    facts: dict[str, Any]
    documents: list[dict[str, Any]]
    screening: dict[str, Any]
    risk: dict[str, Any]
    registry_record: dict[str, Any]
    evidence_reasoning: str


Node = Callable[[GraphState], Awaitable[dict[str, Any]]]


def _record_decision_events(
    state: GraphState,
    *,
    confidence: float,
    requires_human: bool,
    reviewer: str | None = None,
) -> None:
    """Emit deterministic producer facts for generic Agent Ledger promotion."""
    import mlflow

    application_id = str(state["facts"]["application_id"])
    with mlflow.start_span(name="agent_decision") as span:
        span.set_attributes({
            "decision.session": state["session_id"],
            "decision.actor": "agent",
            "decision.event_seq": 1,
            "decision.outcome": "onboard",
            "decision.confidence": confidence,
            "decision.application_id": application_id,
            "decision.requires_human": str(requires_human).lower(),
            "decision.is_terminal": str(not requires_human).lower(),
        })
    if requires_human:
        if not reviewer:
            raise ValueError("reviewer is required when requires_human is true")
        with mlflow.start_span(name="human_review_decision") as span:
            span.set_attributes({
                "decision.session": state["session_id"],
                "decision.actor": "human",
                "decision.event_seq": 2,
                "decision.outcome": "onboard",
                "decision.supersedes": 1,
                "decision.application_id": application_id,
                "decision.reviewer": reviewer,
                "decision.requires_human": "false",
                "decision.is_terminal": "true",
            })


async def _emit(
    state: GraphState,
    *,
    kind: str,
    status: str,
    title: str,
    summary: str,
    visibility: str = "operations",
    duration_ms: int | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    await state["store"].append(
        RunEvent(
            run_id=state["run_id"],
            session_id=state["session_id"],
            lane=state["lane"],  # type: ignore[arg-type]
            kind=kind,
            status=status,
            title=title,
            summary=summary,
            visibility=visibility,  # type: ignore[arg-type]
            duration_ms=duration_ms,
            details=details or {},
        )
    )


def _step(name: str, title: str, function: Node) -> Node:
    async def wrapped(state: GraphState) -> dict[str, Any]:
        await _emit(state, kind="step", status="running", title=title, summary="In progress")
        started = time.perf_counter()
        try:
            update = await function(state)
        except Exception as exc:
            duration = int((time.perf_counter() - started) * 1000)
            await _emit(
                state,
                kind="step",
                status="failed",
                title=title,
                summary=f"{type(exc).__name__}: {exc}",
                duration_ms=duration,
            )
            raise
        duration = int((time.perf_counter() - started) * 1000)
        summary = str(update.pop("_summary", "Completed"))
        details = update.pop("_details", {})
        await _emit(
            state,
            kind="step",
            status="completed",
            title=title,
            summary=summary,
            duration_ms=duration,
            details=details,
        )
        return update

    wrapped.__name__ = name
    return wrapped


def _json_fixture(state: GraphState, fixture_id: str) -> dict[str, Any]:
    return json.loads(state["registry"].get(fixture_id).bytes())


def _document_evidence(
    fixture: Any,
    result: Any,
    *,
    source_channel: str | None = None,
    received_business_day: int | None = None,
) -> dict[str, Any]:
    """Join the parsed result to the immutable source-artifact identity."""
    return {
        **result.__dict__,
        "source_channel": source_channel or fixture.channel,
        "source_mime_type": fixture.mime_type,
        "source_sha256": fixture.sha256,
        "received_business_day": (
            fixture.business_day if received_business_day is None else received_business_day
        ),
    }


async def _personal_intake(state: GraphState) -> dict[str, Any]:
    facts = _json_fixture(state, "personal_form")
    await _emit(
        state,
        kind="customer",
        status="completed",
        title="Mobile application submitted",
        summary="Personal checking · identity and address supplied",
        visibility="customer",
        details={"business_day": 0, "surface": "mobile_form"},
    )
    return {"facts": facts, "_summary": f"{facts['full_name']} · {facts['product']}"}


async def _personal_identity_document(state: GraphState) -> dict[str, Any]:
    fixture = state["registry"].get("member_identity")
    result = await state["tools"].parse_document(fixture.fixture_id, fixture.bytes())
    documents = [_document_evidence(
        fixture, result, source_channel="mobile_upload", received_business_day=0,
    )]
    await _emit(
        state,
        kind="customer",
        status="completed",
        title="Identity document captured",
        summary="Driver licence uploaded and read",
        visibility="customer",
        details={"surface": "mobile_document"},
    )
    return {
        "documents": documents,
        "_summary": "Document AI extracted driver licence evidence",
        "_details": {"documents": documents},
    }


async def _personal_request_proof_of_address(state: GraphState) -> dict[str, Any]:
    await _emit(
        state,
        kind="customer",
        status="completed",
        title="Proof of address requested",
        summary=(
            "Thanks, Walter. We also need a recent proof of residential address. "
            "Please upload a utility statement or bank statement."
        ),
        visibility="customer",
        details={"surface": "mobile_chat"},
    )
    return {"_summary": "Requested separate residential-address evidence"}


async def _personal_proof_of_address(state: GraphState) -> dict[str, Any]:
    fixture = state["registry"].get("personal_proof_of_address")
    result = await state["tools"].parse_document(fixture.fixture_id, fixture.bytes())
    evidence = _document_evidence(fixture, result)
    documents = [*state.get("documents", []), evidence]
    await _emit(
        state,
        kind="customer",
        status="completed",
        title="Proof of address captured",
        summary="Utility statement uploaded and read",
        visibility="customer",
        details={"surface": "mobile_document"},
    )
    return {
        "documents": documents,
        "_summary": "Document AI extracted proof-of-address evidence",
        "_details": {"documents": [evidence]},
    }


async def _personal_verify(state: GraphState) -> dict[str, Any]:
    verification = _json_fixture(state, "personal_verifications")
    if not all(
        verification[key]
        for key in ("bureau_identity_match", "bureau_address_match", "usps_delivery_point_confirmed")
    ):
        raise RuntimeError("Required identity or address verification failed")
    return {"_summary": "Bureau identity + USPS address matched", "_details": verification}


async def _screen(
    state: GraphState, name_key: str, *, include_fraud: bool = False
) -> dict[str, Any]:
    name = state["facts"][name_key]
    result = await state["tools"].screen_name(name, include_fraud=include_fraud)
    sanctions_hits = [row for row in result["sanctions"] if row.get("matched_entry_id")]
    return {
        "screening": result,
        "_summary": f"Sanctions {len(sanctions_hits)} · PEP {len(result['pep'])} · media {len(result['adverse_media'])}",
        "_details": result,
    }


async def _personal_screen(state: GraphState) -> dict[str, Any]:
    return await _screen(state, "full_name", include_fraud=True)


async def _assess_evidence(state: GraphState) -> dict[str, Any]:
    """Ask the analyst to connect the evidence before scoring and final controls."""
    evidence = {
        "lane": state["lane"],
        "application_facts": state.get("facts", {}),
        "document_facts": [document.get("facts", {}) for document in state.get("documents", [])],
        "registry_record": state.get("registry_record", {}),
        "screening_results": state.get("screening", {}),
    }
    reasoning = await state["tools"].review_evidence(evidence)
    return {
        "evidence_reasoning": reasoning,
        "_summary": reasoning,
        "_details": {"reasoning": reasoning},
    }


async def _risk(state: GraphState, *, segment: str, entity: bool) -> dict[str, Any]:
    country = await state["tools"].country_risk("US")
    screening = state["screening"]
    supplied = state["facts"].get("risk_inputs")
    if not isinstance(supplied, dict):
        raise ValueError("Onboarding evidence does not contain risk_inputs")
    required = {
        "product_risk_input", "cash_intensity", "trade_finance", "correspondent_banking",
        "non_face_to_face", "third_party_introduced",
    }
    missing = sorted(required - set(supplied))
    if missing:
        raise ValueError(f"Onboarding evidence is missing risk inputs: {', '.join(missing)}")
    features = {
        "customer_id": state["facts"]["customer_id"],
        "segment": segment,
        "country_of_residence": "US",
        "country_risk_level": country["risk_level"],
        "country_risk_id": country["country_risk_id"],
        "nationalities": ["US"],
        "transaction_geography_level": supplied.get("transaction_geography_level"),
        "pep_status": "pep" if screening["pep"] else "none",
        "adverse_media_count": len(screening["adverse_media"]),
        "sanctions_proximity": any(row.get("matched_entry_id") for row in screening["sanctions"]),
        "has_nominees": supplied.get("has_nominees", False) if entity else None,
        "has_indirect_control": supplied.get("has_indirect_control", False) if entity else None,
        "bo_count": supplied.get("bo_count", 1) if entity else None,
        **{name: supplied[name] for name in required},
    }
    result = await state["tools"].score_risk(features)
    endpoint = state["tools"].settings.risk_endpoint
    return {
        "risk": result,
        "_summary": (
            f"Served endpoint {endpoint} · {result['risk_classification'].upper()} · "
            f"residual {float(result['residual_risk']):.2f}"
        ),
        "_details": {"features": features, "result": result, "serving_endpoint": endpoint},
    }


async def _personal_risk(state: GraphState) -> dict[str, Any]:
    return await _risk(state, segment="retail_sme", entity=False)


async def _guardrail(state: GraphState) -> dict[str, Any]:
    screening = state["screening"]
    exact_sanction = any(row.get("exact_active") in (True, "true", "1") for row in screening["sanctions"])
    if exact_sanction:
        raise RuntimeError("Compliance guardrail blocked an active exact sanctions match")
    return {"_summary": "PASS · no prohibited condition", "_details": {"verdict": "pass"}}


async def _personal_finish(state: GraphState) -> dict[str, Any]:
    persisted = await state["tools"].persist_outcome(
        session_id=state["session_id"], customer_id=state["facts"]["customer_id"], cdd_type="sdd",
        segment="retail_sme", customer_type="individual", screening=state["screening"], risk=state["risk"],
        requested_tools=["ai_parse_document", "verify_identity", "sanctions_check", "pep_screening",
                         "news_search", "afc-demo-risk-engine", "compliance_guardrail"], human_actions=[],
    )
    _record_decision_events(state, confidence=0.98, requires_human=False)
    await _emit(
        state,
        kind="customer",
        status="completed",
        title="Personal checking opened",
        summary="Account ••8841 is ready to use",
        visibility="customer",
        details={"surface": "mobile_success", "business_day": 0, "customer_elapsed": "4 minutes"},
    )
    return {"_summary": "Onboarded · zero human touches", "_details": {"human_touches": 0, **persisted}}


async def _business_intake(state: GraphState) -> dict[str, Any]:
    facts = _json_fixture(state, "business_form")
    await _emit(
        state, kind="customer", status="completed", title="Business web form submitted",
        summary="A1A Car Wash LLC · New Mexico", visibility="customer",
        details={"surface": "business_web", "business_day": 34},
    )
    return {"facts": facts, "_summary": f"{facts['legal_name']} · NAICS {facts['naics']}"}


async def _business_email(state: GraphState) -> dict[str, Any]:
    thread = state["registry"].get("business_email").bytes().decode()
    messages = [message.strip() for message in thread.split("\n---\n") if message.strip()]
    if len(messages) != 2:
        raise RuntimeError("Business email fixture must contain one request and one reply")
    await _emit(
        state, kind="customer", status="completed", title="Document request emailed",
        summary="Meridian requested three supporting documents", visibility="customer",
        details={"surface": "email", "business_day": 35, "thread": messages[0], "message_count": 1},
    )
    await __import__("asyncio").sleep(2)
    await _emit(
        state, kind="customer", status="completed", title="Customer email received",
        summary="Walter replied with 3 attachments", visibility="customer",
        details={"surface": "email", "business_day": 35, "thread": thread, "message_count": 2},
    )
    return {"_summary": "Request sent · customer reply received with requested evidence"}


async def _business_documents(state: GraphState) -> dict[str, Any]:
    ids = ("articles_of_organization", "operating_agreement", "member_identity")
    results = await __import__("asyncio").gather(*[
        state["tools"].parse_document(fid, state["registry"].get(fid).bytes()) for fid in ids
    ])
    elements = sum(len(result.elements) for result in results)
    return {
        "documents": [
            _document_evidence(state["registry"].get(fid), result)
            for fid, result in zip(ids, results, strict=True)
        ],
        "_summary": f"3 attachments parsed · {elements} provenance regions",
        "_details": {"documents": [
            _document_evidence(state["registry"].get(fid), result)
            for fid, result in zip(ids, results, strict=True)
        ]},
    }


async def _business_registry(state: GraphState) -> dict[str, Any]:
    expected = _json_fixture(state, "business_registry")
    rows = await state["tools"]._invoke_uc_tool(
        "lookup_registry", {"search": state["facts"]["legal_name"]}
    )
    if len(rows) != 1:
        raise RuntimeError(f"Registry lookup returned {len(rows)} records for the business")
    registry = rows[0]
    extracted_names = json.dumps(state["documents"]).lower()
    if registry["legal_name"].lower() not in extracted_names:
        raise RuntimeError("Registry legal name is not supported by extracted documents")
    if str(registry.get("registration_number") or "") != str(expected["business_id"]):
        raise RuntimeError("Business registry verification failed")
    return {
        "registry_record": registry,
        "_summary": "NM registry record matched · one UBO · two authorised managers",
        "_details": registry,
    }


async def _business_review(state: GraphState) -> dict[str, Any]:
    confidences = [
        float(element["confidence"])
        for document in state["documents"]
        for element in document.get("elements", [])
        if isinstance(element, dict) and isinstance(element.get("confidence"), (int, float))
    ]
    measured = min(confidences) if confidences else None
    reason = (
        f"Officer confirmed the lowest-confidence Document AI region ({measured:.2f}) against the source image"
        if measured is not None and measured < 0.85
        else "Officer confirmed the ownership field against the source image as the required CDD sample check"
    )
    await _emit(
        state, kind="human", status="completed", title="Field review accepted",
        summary=reason,
        details={"actor": "demo_onboarding_officer", "decision": "accept", "confidence": measured},
    )
    return {"_summary": "Human acceptance recorded separately", "_details": {"human_touches": 1}}


async def _business_ownership(state: GraphState) -> dict[str, Any]:
    documents = json.dumps(state["documents"]).lower()
    if "100.0" not in documents and "100" not in documents:
        raise RuntimeError("The extracted operating agreement does not establish the ownership percentage")
    chain = [{
        "parent_party_name": state["facts"]["applicant"],
        "parent_party_type": "individual",
        "child_party_name": state["facts"]["legal_name"],
        "child_party_type": "legal_entity",
        "ownership_percentage": 100.0,
        "control_via_other_means": False,
        "is_nominee": False,
    }]
    resolved, analysis = await __import__("asyncio").gather(
        state["tools"]._invoke_tool("resolve_ubo", {"ownership_chain": json.dumps(chain)}),
        state["tools"]._invoke_tool("ownership_analysis", {"findings": json.dumps(chain)}),
    )
    if not resolved.get("ubo_resolved"):
        raise RuntimeError(f"Beneficial ownership did not resolve: {resolved.get('unresolved_reason')}")
    return {
        "_summary": "Walter Hartwell White · 100% direct beneficial owner",
        "_details": {"chain": chain, "resolution": resolved, "analysis": analysis},
    }


async def _business_screen(state: GraphState) -> dict[str, Any]:
    parties = list(dict.fromkeys(
        [state["facts"]["legal_name"]]
        + list(state.get("registry_record", {}).get("legal_representatives") or [])
    ))
    screened = await state["tools"].screen_parties(
        [{"name": name, "include_pep": index > 0, "include_fraud": index == 0}
         for index, name in enumerate(parties)],
        country_code="US",
        stage="Business entity and controller screening",
    )
    merged = screened["merged"]
    return {
        "screening": merged,
        "_summary": f"Entity, UBO and {len(parties) - 2} additional controller(s) screened",
        "_details": {"screened_parties": parties, "results": merged,
                     "results_by_party": screened["per_party"]},
    }


async def _business_risk(state: GraphState) -> dict[str, Any]:
    return await _risk(state, segment="corporate", entity=True)


async def _business_gate(state: GraphState) -> dict[str, Any]:
    await _guardrail(state)
    await _emit(
        state, kind="human", status="completed", title="CDD officer approval",
        summary="Officer approved onboarding with enhanced transaction monitoring",
        details={"actor": "demo_cdd_officer", "decision": "approve"},
    )
    return {"_summary": "Officer approval recorded separately", "_details": {"human_touches": 2}}


async def _business_finish(state: GraphState) -> dict[str, Any]:
    persisted = await state["tools"].persist_outcome(
        session_id=state["session_id"], customer_id=state["facts"]["customer_id"], cdd_type="cdd",
        segment="corporate", customer_type="legal_entity", screening=state["screening"], risk=state["risk"],
        requested_tools=["ai_parse_document", "lookup_registry", "resolve_ownership", "sanctions_check",
                         "pep_screening", "news_search", "afc-demo-risk-engine", "compliance_guardrail"],
        human_actions=[
            {
                "outcome": "concur",
                "rationale": "Onboarding officer accepted the lowest-confidence Document AI field after checking it against the source document.",
                "reviewer": "demo_onboarding_officer",
            },
            {
                "outcome": "concur",
                "rationale": "CDD officer approved the clear machine verdict with enhanced transaction monitoring.",
                "reviewer": "demo_cdd_officer",
            },
        ],
    )
    _record_decision_events(
        state, confidence=0.92, requires_human=True, reviewer="demo_cdd_officer",
    )
    await _emit(
        state, kind="customer", status="completed", title="Business checking opened",
        summary="A1A Car Wash LLC account is ready", visibility="customer",
        details={"surface": "business_success", "business_day": 36, "customer_elapsed": "2 days"},
    )
    return {"_summary": "Onboarded with monitoring", "_details": persisted}


async def _charity_intake(state: GraphState) -> dict[str, Any]:
    facts = _json_fixture(state, "charity_form")
    await _emit(
        state, kind="customer", status="completed", title="Non-profit web form submitted",
        summary="Blue Sky Trust Inc. · 501(c)(3)", visibility="customer",
        details={"surface": "charity_web", "business_day": 75},
    )
    return {"facts": facts, "_summary": f"{facts['legal_name']} · {facts['entity_type']}"}


async def _charity_documents(state: GraphState) -> dict[str, Any]:
    ids = ("charity_determination_letter", "charity_funding_plan")
    results = await __import__("asyncio").gather(*[
        state["tools"].parse_document(fid, state["registry"].get(fid).bytes()) for fid in ids
    ])
    return {
        "documents": [
            _document_evidence(state["registry"].get(fid), result)
            for fid, result in zip(ids, results, strict=True)
        ],
        "_summary": "Determination letter + funding plan parsed",
        "_details": {"documents": [
            _document_evidence(state["registry"].get(fid), result)
            for fid, result in zip(ids, results, strict=True)
        ]},
    }


async def _charity_registry(state: GraphState) -> dict[str, Any]:
    source_record = _json_fixture(state, "charity_registry")
    registry, master_rows = await __import__("asyncio").gather(
        state["tools"].verify_exempt_status(source_record),
        state["tools"]._invoke_uc_tool("lookup_registry", {"search": source_record["legal_name"]}),
    )
    if len(master_rows) != 1:
        raise RuntimeError(f"Registry lookup returned {len(master_rows)} records for the charity")
    return {
        "registry_record": master_rows[0],
        "_summary": "IRS exempt status active · founder and financial controller identified",
        "_details": {"exempt": registry, "registry": master_rows[0]},
    }


async def _charity_interview(state: GraphState) -> dict[str, Any]:
    audio = state["registry"].get("charity_call_audio")
    audio_url = f"/api/runs/{state['run_id']}/charity-call/audio"
    CALL_SESSIONS.ready(state["run_id"], state["session_id"], audio_url)
    await _emit(
        state, kind="customer", status="ready", title="Verification call ready",
        summary="Start the recorded verification call", visibility="customer",
        details={"surface": "voice", "call_state": "ready", "audio_url": audio_url,
                 "audio_sha256": audio.sha256},
    )
    call = await CALL_SESSIONS.wait(state["run_id"])
    transcript = call.transcript
    await _emit(
        state, kind="customer", status="completed", title="Verification call completed",
        summary=f"Recorded call · {len(call.fragments)} live transcript updates", visibility="customer",
        details={"surface": "voice", "business_day": 75, "transcript": transcript,
                 "audio_sha256": audio.sha256,
                 "transcription_endpoint": state["tools"].settings.transcription_endpoint,
                 "clip_count": len(call.fragments)},
    )
    facts = await state["tools"].extract_transcript(transcript)
    return {
        "facts": state["facts"] | {"interview": facts},
        "_summary": f"Source of funds extracted · ${facts['expected_monthly_inflow_min_usd']:,}–${facts['expected_monthly_inflow_max_usd']:,}/month",
        "_details": facts,
    }


async def _charity_screen(state: GraphState) -> dict[str, Any]:
    parties = list(dict.fromkeys(
        [state["facts"]["legal_name"]]
        + list(state.get("registry_record", {}).get("legal_representatives") or [])
    ))
    screened = await state["tools"].screen_parties(
        [{"name": name, "include_pep": index > 0, "enhanced_pep": index > 0,
          "include_fraud": index == 0}
         for index, name in enumerate(parties)],
        country_code="US",
        stage="Charity and controller enhanced screening",
    )
    merged = screened["merged"]
    return {
        "screening": merged,
        "_summary": f"Charity and {len(parties) - 1} controllers screened with enhanced checks",
        "_details": {"screened_parties": parties, "results": merged,
                     "results_by_party": screened["per_party"]},
    }


async def _charity_risk(state: GraphState) -> dict[str, Any]:
    # Public fundraising creates higher source-of-funds opacity than ordinary card receipts even
    # where each individual cash event is capped; the product remains the highest-risk lane.
    return await _risk(state, segment="corporate", entity=True)


async def _charity_gate(state: GraphState) -> dict[str, Any]:
    await _guardrail(state)
    await _emit(
        state, kind="human", status="completed", title="Mandatory EDD officer gate",
        summary="Officer approved the documented source-of-funds profile",
        details={"actor": "demo_edd_officer", "decision": "approve"},
    )
    return {"_summary": "Mandatory officer approval recorded", "_details": {"human_touches": 1}}


async def _charity_finish(state: GraphState) -> dict[str, Any]:
    persisted = await state["tools"].persist_outcome(
        session_id=state["session_id"], customer_id=state["facts"]["customer_id"], cdd_type="edd",
        segment="corporate", customer_type="legal_entity", screening=state["screening"], risk=state["risk"],
        requested_tools=["ai_parse_document", "verify_exempt_status", "extract_transcript", "sanctions_check",
                         "pep_screening", "news_search", "afc-demo-risk-engine", "compliance_guardrail"],
        human_actions=[{"outcome": "senior_approval", "rationale": "EDD officer approved the documented source-of-funds profile and mandatory enhanced controls.", "reviewer": "demo_edd_officer"}],
    )
    _record_decision_events(
        state, confidence=0.92, requires_human=True, reviewer="demo_edd_officer",
    )
    await _emit(
        state, kind="customer", status="completed", title="Non-profit account opened",
        summary="Blue Sky Trust Inc. account is ready", visibility="customer",
        details={"surface": "charity_success", "business_day": 75, "customer_elapsed": "4 days"},
    )
    return {"_summary": "Onboarded under enhanced due diligence", "_details": persisted}


def _compile(nodes: list[tuple[str, str, Node]]):
    from langgraph.graph import END, START, StateGraph
    from .tracing import trace_tags

    async def attach_trace_context(state: GraphState) -> dict[str, Any]:
        # LangGraph autolog has opened the native trace before this real graph node runs.
        trace_tags(state["run_id"], state["session_id"], state["lane"])
        return {}

    graph = StateGraph(GraphState)
    graph.add_node("attach_trace_context", attach_trace_context)
    graph.add_edge(START, "attach_trace_context")
    previous = "attach_trace_context"
    for name, title, node in nodes:
        graph.add_node(name, _step(name, title, node))
        graph.add_edge(previous, name)
        previous = name
    graph.add_edge(previous, END)
    return graph.compile()


# The ordered controls each lane runs. This is the single source of truth for both the compiled
# graphs and the deterministic checklist the UI pre-lists for each product (name, title, node).
_LANE_STEPS: dict[str, list[tuple[str, str, Any]]] = {
    "personal": [
        ("capture_application", "Capture mobile application", _personal_intake),
        ("capture_identity_document", "Parse identity document", _personal_identity_document),
        ("request_proof_of_address", "Request proof of address", _personal_request_proof_of_address),
        ("capture_proof_of_address", "Parse proof of address", _personal_proof_of_address),
        ("verify_identity", "Verify identity and address", _personal_verify),
        ("screen_lists", "Screen sanctions, PEP and adverse media", _personal_screen),
        ("assess_evidence", "Assess collected evidence", _assess_evidence),
        ("score_risk", "Score risk", _personal_risk),
        ("guardrail_check", "Run compliance guardrail", _guardrail),
        ("persist_outcome", "Record onboarding decision", _personal_finish),
    ],
    "business": [
        ("intake_web_form", "Capture business web form", _business_intake),
        ("request_evidence", "Request and receive email evidence", _business_email),
        ("extract_documents", "Extract three submitted documents", _business_documents),
        ("verify_registry", "Cross-check registry and EIN", _business_registry),
        ("human_review", "Review low-confidence field", _business_review),
        ("resolve_ownership", "Resolve beneficial ownership", _business_ownership),
        ("screen_parties", "Screen entity and beneficial owner", _business_screen),
        ("assess_evidence", "Assess collected evidence", _assess_evidence),
        ("score_risk", "Score business risk", _business_risk),
        ("guardrail_gate", "Run CDD officer gate", _business_gate),
        ("persist_outcome", "Record business onboarding decision", _business_finish),
    ],
    "charity": [
        ("intake_web_form", "Capture non-profit web form", _charity_intake),
        ("extract_documents", "Extract charity evidence", _charity_documents),
        ("verify_exempt_status", "Verify exempt status", _charity_registry),
        ("conduct_interview", "Analyse verification call", _charity_interview),
        ("screen_parties", "Screen charity and founder", _charity_screen),
        ("assess_evidence", "Assess collected evidence", _assess_evidence),
        ("score_risk", "Score non-profit risk", _charity_risk),
        ("mandatory_officer_gate", "Run mandatory EDD gate", _charity_gate),
        ("persist_outcome", "Record charity onboarding decision", _charity_finish),
    ],
}


def build_graphs() -> dict[str, Any]:
    return {lane: _compile(steps) for lane, steps in _LANE_STEPS.items()}


def lane_control_titles() -> dict[str, list[str]]:
    """The ordered control titles each lane runs — the deterministic checklist per product."""
    return {lane: [title for _, title, _ in steps] for lane, steps in _LANE_STEPS.items()}
