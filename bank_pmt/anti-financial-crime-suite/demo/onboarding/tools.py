"""Real Databricks tools used by all three onboarding graphs."""
from __future__ import annotations

import asyncio
import base64
import binascii
import csv
import io
import json
import os
import re
import uuid
from dataclasses import dataclass, replace
from typing import Any, TypeVar

from langgraph.graph import MessagesState
from pydantic import BaseModel, Field, model_validator

from agent_framework.schema import fq

from .config import Settings

T = TypeVar("T", bound=BaseModel)


class DocumentFacts(BaseModel):
    document_type: str
    legal_name: str | None = None
    person_name: str | None = None
    registration_number: str | None = None
    ein: str | None = None
    address: str | None = None
    ownership_percentage: float | None = None
    entity_status: str | None = None
    facts: list[str] = Field(default_factory=list)


class TranscriptFacts(BaseModel):
    charitable_purpose: str
    seed_funding_usd: int
    expected_monthly_inflow_min_usd: int
    expected_monthly_inflow_max_usd: int
    donor_geographies: list[str]
    beneficiary_structure: str
    international_activity: bool
    cash_activity: str
    evidence_quotes: list[str]

    @model_validator(mode="after")
    def validate_required_call_facts(self) -> "TranscriptFacts":
        if self.expected_monthly_inflow_min_usd <= 0:
            raise ValueError("Expected monthly inflow was not established from the call")
        if self.expected_monthly_inflow_max_usd < self.expected_monthly_inflow_min_usd:
            raise ValueError("Expected monthly inflow range is invalid")
        if self.seed_funding_usd <= 0:
            raise ValueError("Seed funding was not established from the call")
        if not self.evidence_quotes:
            raise ValueError("Call facts have no transcript evidence")
        return self


class StageEvidenceAssessment(BaseModel):
    summary: str
    material_findings: list[str] = Field(default_factory=list)
    discrepancies: list[str] = Field(default_factory=list)
    next_step: str


@dataclass(frozen=True)
class DocumentResult:
    fixture_id: str
    parsed_text: str
    facts: dict[str, Any]
    elements: list[dict[str, Any]]


class ToolStageState(MessagesState):
    stage: str
    rationale: str
    pending_tool_calls: list[dict[str, Any]]
    reason_about_results: bool


class DatabricksTools:
    def __init__(self, settings: Settings):
        self.settings = settings
        from databricks.sdk import WorkspaceClient

        self.ws = WorkspaceClient()
        if not settings.warehouse_id:
            candidates = list(self.ws.warehouses.list())
            matches = [warehouse for warehouse in candidates if warehouse.name and (
                warehouse.name == settings.warehouse_name or warehouse.name.endswith(f"] {settings.warehouse_name}")
            )]
            if len(matches) != 1 or not matches[0].id:
                raise RuntimeError(
                    f"Expected exactly one SQL warehouse matching {settings.warehouse_name!r}; found {len(matches)}"
                )
            self.settings = replace(settings, warehouse_id=matches[0].id)

        # Use the production KYC registry unchanged. This is the same UCFunctionToolkit-backed
        # collection bound to the normal app's ToolNode; invoking these objects is what gives MLflow
        # its native UC tool spans. Do not replace this with statement-execution SQL.
        os.environ["CATALOG"] = self.settings.catalog
        os.environ["KYC_SCHEMA"] = "gold"
        os.environ["DATABRICKS_WAREHOUSE_ID"] = str(self.settings.warehouse_id)
        from kyc.agent.tools import build_tool_registry

        self.tool_registry = build_tool_registry(self.settings.catalog, "gold")
        from langchain_core.tools import StructuredTool

        async def _document_ai_tool(fixture_id: str, content_b64: str) -> dict[str, Any]:
            """Parse one submitted document with Databricks Document AI."""
            try:
                content = base64.b64decode(content_b64, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise ValueError("Document content is not valid base64") from exc
            result = await self._parse_document_impl(fixture_id, content)
            return result.__dict__

        async def _risk_endpoint_tool(features: dict[str, Any]) -> dict[str, Any]:
            """Score an assembled onboarding feature vector with the served AFC Risk Engine."""
            return await self._score_risk_impl(features)

        async def _transcript_tool(transcript: str) -> dict[str, Any]:
            """Extract structured enhanced-due-diligence evidence from a verification call."""
            return await self._extract_transcript_impl(transcript)

        async def _exempt_status_tool(record: dict[str, Any]) -> dict[str, Any]:
            """Validate the supplied non-profit registry record and its exempt status."""
            if record.get("exempt_status") != "active":
                raise RuntimeError("Charity exempt status is not active")
            return record

        # The normal KYC app executes capabilities through a ToolNode. Keep that execution contract here:
        # these are real calls with real inputs/results, so MLflow records native TOOL spans. The demo does
        # not manufacture graph nodes later from a requested-tools list.
        self.tool_registry["ai_parse_document"] = StructuredTool.from_function(
            coroutine=_document_ai_tool,
            name="ai_parse_document",
            description="Parse one submitted onboarding document with Databricks Document AI.",
        )
        self.tool_registry["score_risk"] = StructuredTool.from_function(
            coroutine=_risk_endpoint_tool,
            name="score_risk",
            description="Call the served AFC Risk Engine for an assembled onboarding feature vector.",
        )
        self.tool_registry["extract_verification_call"] = StructuredTool.from_function(
            coroutine=_transcript_tool,
            name="extract_verification_call",
            description="Extract structured EDD evidence from the recorded customer verification call.",
        )
        self.tool_registry["verify_exempt_status"] = StructuredTool.from_function(
            coroutine=_exempt_status_tool,
            name="verify_exempt_status",
            description="Validate a non-profit registry record and its exempt status.",
        )
        from langchain_core.messages import AIMessage
        from langgraph.graph import END, START, StateGraph
        from langgraph.prebuilt import ToolNode

        async def determine_required_checks(state: ToolStageState) -> dict[str, Any]:
            return {"messages": [AIMessage(
                content=state["rationale"],
                tool_calls=state["pending_tool_calls"],
            )]}

        async def record_stage_evidence(state: ToolStageState) -> dict[str, Any]:
            tool_messages = [
                message for message in state["messages"]
                if getattr(message, "tool_call_id", None)
            ]
            completed = len(tool_messages)
            if state["reason_about_results"]:
                from databricks_langchain import ChatDatabricks

                evidence = [
                    {"tool": message.name, "result": message.content}
                    for message in tool_messages
                ]
                prompt = (
                    "Assess the completed due-diligence stage from the tool evidence below. "
                    "State only facts supported by the results; do not infer missing facts. "
                    "Identify contradictions explicitly. The next step is to continue the fixed "
                    "onboarding workflow using these findings.\n\n"
                    f"Stage: {state['stage']}\nObjective: {state['rationale']}\n"
                    f"Tool evidence: {json.dumps(evidence, default=str)}"
                )

                def assess() -> StageEvidenceAssessment:
                    model = ChatDatabricks(endpoint=self.settings.model_endpoint, temperature=0)
                    result = model.with_structured_output(StageEvidenceAssessment).invoke(prompt)
                    return result if isinstance(result, StageEvidenceAssessment) else StageEvidenceAssessment.model_validate(result)

                assessment = await asyncio.to_thread(assess)
                content = json.dumps(assessment.model_dump())
            else:
                content = f"{state['stage']} collected evidence from {completed} required check(s)."
            return {"messages": [AIMessage(
                content=content
            )]}

        tool_graph = StateGraph(ToolStageState)
        tool_graph.add_node("determine_required_checks", determine_required_checks)
        tool_graph.add_node("execute_due_diligence_tools", ToolNode(list(self.tool_registry.values())))
        tool_graph.add_node("record_stage_evidence", record_stage_evidence)
        tool_graph.add_edge(START, "determine_required_checks")
        tool_graph.add_edge("determine_required_checks", "execute_due_diligence_tools")
        tool_graph.add_edge("execute_due_diligence_tools", "record_stage_evidence")
        tool_graph.add_edge("record_stage_evidence", END)
        self.tool_graph = tool_graph.compile()

    def _sql(self, statement: str, parameters: list[dict[str, str]] | None = None) -> tuple[list[str], list[list[Any]]]:
        from databricks.sdk.service.sql import StatementParameterListItem, StatementState

        response = None
        for attempt in range(4):
            response = self.ws.statement_execution.execute_statement(
                warehouse_id=self.settings.warehouse_id,
                statement=statement,
                wait_timeout="50s",
                parameters=[StatementParameterListItem.from_dict(p) for p in (parameters or [])],
            )
            if not response.status or response.status.state == StatementState.SUCCEEDED:
                break
            detail = response.status.error.message if response.status.error else str(response.status.state)
            retryable = "Deadlock found when trying to get lock" in detail or "SQLTransactionRollbackException" in detail
            if not retryable or attempt == 3:
                raise RuntimeError(f"SQL statement failed: {detail}")
            # Databricks AI Functions may briefly collide while concurrently creating remote sessions.
            # Retry only that explicit transaction rollback; never retry an unknown or compliance failure.
            time.sleep(0.5 * (2 ** attempt))
        if response is None:
            raise RuntimeError("SQL statement execution returned no response")
        columns = [column.name for column in (response.manifest.schema.columns if response.manifest else [])]
        rows = response.result.data_array if response.result and response.result.data_array else []
        return columns, rows

    async def parse_document(self, fixture_id: str, content: bytes) -> DocumentResult:
        result = await self._invoke_tool("ai_parse_document", {
            "fixture_id": fixture_id,
            "content_b64": base64.b64encode(content).decode("ascii"),
        })
        return DocumentResult(
            fixture_id=str(result["fixture_id"]),
            parsed_text=str(result["parsed_text"]),
            facts=dict(result["facts"]),
            elements=list(result["elements"]),
        )

    async def _parse_document_impl(self, fixture_id: str, content: bytes) -> DocumentResult:
        columns, rows = await asyncio.to_thread(
            self._sql,
            "SELECT CAST(ai_parse_document(unbase64(:document)) AS STRING) AS parsed",
            [{"name": "document", "value": base64.b64encode(content).decode("ascii"), "type": "STRING"}],
        )
        if columns != ["parsed"] or not rows or not rows[0][0]:
            raise RuntimeError(f"Document AI returned no parse for {fixture_id}")
        parsed = json.loads(rows[0][0])
        elements = ((parsed.get("document") or {}).get("elements") or [])
        parsed_text = "\n".join(
            str(element.get("content", "")).strip()
            for element in elements
            if isinstance(element, dict) and str(element.get("content", "")).strip()
        )
        if not parsed_text:
            raise RuntimeError(f"Document AI returned no readable text for {fixture_id}")
        facts = await self._structured(
            DocumentFacts,
            "Extract only facts explicitly present in this parsed customer document. Do not infer missing values.\n\n"
            + parsed_text,
        )
        return DocumentResult(fixture_id, parsed_text, facts.model_dump(), elements)

    async def extract_transcript(self, transcript: str) -> dict[str, Any]:
        return await self._invoke_tool("extract_verification_call", {"transcript": transcript})

    async def _extract_transcript_impl(self, transcript: str) -> dict[str, Any]:
        result = await self._structured(
            TranscriptFacts,
            "Extract the requested onboarding facts only from this call transcript. Evidence quotes must be exact "
            "verbatim customer statements. Amounts are integer US dollars.\n\n" + transcript,
        )
        evidence_locations = []
        for quote in result.evidence_quotes:
            start = transcript.find(quote)
            if start < 0:
                raise RuntimeError(f"Model returned a transcript quote that is not present: {quote!r}")
            end = start + len(quote)
            turn = transcript.count("\n", 0, start) + 1
            evidence_locations.append({
                "quote": quote,
                "character_start": start,
                "character_end": end,
                "turn_start": turn,
                "turn_end": transcript.count("\n", 0, end) + 1,
            })
        return result.model_dump() | {"evidence_locations": evidence_locations}

    async def _structured(self, schema: type[T], prompt: str) -> T:
        from databricks_langchain import ChatDatabricks

        def invoke() -> T:
            model = ChatDatabricks(endpoint=self.settings.model_endpoint, temperature=0)
            return model.with_structured_output(schema).invoke(prompt)

        result = await asyncio.to_thread(invoke)
        if not isinstance(result, schema):
            result = schema.model_validate(result)
        return result

    async def review_evidence(self, evidence: dict[str, Any]) -> str:
        """Produce an evidence-based analyst review before scoring and final controls."""
        from databricks_langchain import ChatDatabricks
        from langchain_core.messages import HumanMessage, SystemMessage

        messages = [
            SystemMessage(content=(
                "You are an AML onboarding analyst. Review the evidence already collected for this file. "
                "Explain what the evidence establishes, how the findings relate to one another, which "
                "facts may affect customer risk, and anything that remains unresolved. Do not assign a "
                "risk score or tier and do not make the final onboarding decision. Use only the supplied "
                "evidence. Write a concise analytical paragraph, not a checklist or process narration."
            )),
            HumanMessage(content=json.dumps(evidence, default=str)),
        ]
        model = ChatDatabricks(endpoint=self.settings.model_endpoint, temperature=0)
        response = await model.ainvoke(messages)
        content = response.content
        if isinstance(content, list):
            text_parts = [
                str(block.get("text") or block.get("content") or "")
                for block in content if isinstance(block, dict)
                and block.get("type") not in {"reasoning", "thinking", "redacted_thinking"}
            ]
            content = "\n".join(part for part in text_parts if part.strip())
        review = str(content).strip()
        if not review:
            raise RuntimeError("Evidence review returned no analyst reasoning")
        return review

    async def screen_name(
        self,
        name: str,
        *,
        include_pep: bool = True,
        enhanced_pep: bool = False,
        include_fraud: bool = False,
    ) -> dict[str, Any]:
        calls = [
            ("sanctions", "sanctions_check", {"search_name": name}),
            ("adverse_media", "news_search", {"search_name": name}),
        ]
        if include_pep:
            pep_tool = "enhanced_pep_screening" if enhanced_pep else "pep_screening"
            threshold = 0.75 if enhanced_pep else 0.82
            calls.append(("pep", pep_tool, {"search_name": name, "match_threshold": threshold}))
        if include_fraud:
            calls.append(("fraud", "check_fraud", {"search_name": name}))
        raw_results = await self._invoke_tool_batch(
            stage=f"Screen {name}",
            rationale=(f"Assess {name}'s role and due-diligence tier, then perform only the "
                       "screening controls required for this party."),
            calls=[(tool_name, arguments) for _, tool_name, arguments in calls],
            reason_about_results=True,
        )
        response = {
            result_key: self._decode_uc_result(tool_name, raw)
            for (result_key, tool_name, _), raw in zip(calls, raw_results, strict=True)
        }
        response.setdefault("pep", [])
        return response

    async def screen_parties(
        self,
        parties: list[dict[str, Any]],
        *,
        country_code: str,
        stage: str,
    ) -> dict[str, Any]:
        """Run the required party checks, then assess the complete screening stage once."""
        calls: list[tuple[str, str, str, dict[str, Any]]] = []
        for party in parties:
            name = str(party["name"])
            calls.extend([
                (name, "sanctions", "sanctions_check", {"search_name": name}),
                (name, "adverse_media", "news_search", {"search_name": name}),
            ])
            if party.get("include_pep", True):
                enhanced = bool(party.get("enhanced_pep"))
                calls.append((
                    name,
                    "pep",
                    "enhanced_pep_screening" if enhanced else "pep_screening",
                    {"search_name": name, "match_threshold": 0.75 if enhanced else 0.82},
                ))
            if party.get("include_fraud"):
                calls.append((name, "fraud", "check_fraud", {"search_name": name}))
        calls.append((
            country_code,
            "country",
            "check_sanctioned_country",
            {"search_country": country_code},
        ))
        raw_results = await self._invoke_tool_batch(
            stage=stage,
            rationale=("Assess the entity, its in-scope controlling persons, and its jurisdiction "
                       "using the screening controls required by their roles and due-diligence tier."),
            calls=[(tool_name, arguments) for _, _, tool_name, arguments in calls],
            reason_about_results=True,
        )
        per_party: dict[str, dict[str, list[dict[str, Any]]]] = {}
        merged: dict[str, list[dict[str, Any]]] = {}
        for (party, result_key, tool_name, _), raw in zip(calls, raw_results, strict=True):
            rows = self._decode_uc_result(tool_name, raw)
            per_party.setdefault(party, {})[result_key] = rows
            merged.setdefault(result_key, []).extend(rows)
        return {"merged": merged, "per_party": per_party}

    async def screen_country(self, country_code: str) -> list[dict[str, Any]]:
        return await self._invoke_uc_tool(
            "check_sanctioned_country", {"search_country": country_code}
        )

    async def _invoke_uc_tool(self, name: str, arguments: dict[str, Any]) -> list[dict[str, Any]]:
        """Invoke and decode the production UCFunctionToolkit tool result."""
        raw = await self._invoke_tool_raw(name, arguments)
        return self._decode_uc_result(name, raw)

    def _decode_uc_result(self, name: str, raw: Any) -> list[dict[str, Any]]:
        envelope = json.loads(raw) if isinstance(raw, str) else raw
        if not isinstance(envelope, dict) or envelope.get("format") != "CSV":
            raise RuntimeError(f"UC tool {name} returned an unsupported result envelope")
        if envelope.get("truncated"):
            raise RuntimeError(f"UC tool {name} returned a truncated result")
        rows = list(csv.DictReader(io.StringIO(str(envelope.get("value") or ""))))
        return [{key: self._uc_scalar(value) for key, value in row.items()} for row in rows]

    async def _invoke_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        raw = await self._invoke_tool_raw(name, arguments)
        value = json.loads(raw) if isinstance(raw, str) else raw
        if not isinstance(value, dict):
            raise RuntimeError(f"Tool {name} returned {type(value).__name__}, expected an object")
        return value

    async def _invoke_tool_raw(self, name: str, arguments: dict[str, Any]) -> Any:
        """Invoke one real tool through the same ToolNode contract as the production KYC agent."""
        return (await self._invoke_tool_batch(
            stage=name,
            rationale=f"Complete the required {name} check using the evidence available at this stage.",
            calls=[(name, arguments)],
        ))[0]

    async def _invoke_tool_batch(
        self,
        *,
        stage: str,
        rationale: str,
        calls: list[tuple[str, dict[str, Any]]],
        reason_about_results: bool = False,
    ) -> list[Any]:
        """Execute one due-diligence stage through native LangGraph and ToolNode nodes."""
        pending = []
        call_ids = []
        for name, arguments in calls:
            tool = self.tool_registry.get(name)
            if tool is None:
                raise RuntimeError(f"Production KYC tool registry has no {name!r} tool")
            call_id = f"toolu_{uuid.uuid4().hex}"
            call_ids.append(call_id)
            pending.append({
                "name": tool.name,
                "args": arguments,
                "id": call_id,
                "type": "tool_call",
            })
        invoked = await self.tool_graph.ainvoke({
            "messages": [],
            "stage": stage,
            "rationale": rationale,
            "pending_tool_calls": pending,
            "reason_about_results": reason_about_results,
        })
        by_id = {
            message.tool_call_id: message.content
            for message in invoked.get("messages", [])
            if getattr(message, "tool_call_id", None)
        }
        missing = [call_id for call_id in call_ids if call_id not in by_id]
        if missing:
            raise RuntimeError(f"Production ToolNode returned no result for {len(missing)} call(s) in {stage}")
        return [by_id[call_id] for call_id in call_ids]

    @staticmethod
    def _uc_scalar(value: str | None) -> Any:
        if value is None or value == "":
            return None
        stripped = value.strip()
        if stripped.startswith(("[", "{")):
            try:
                return json.loads(stripped)
            except json.JSONDecodeError:
                # UCFunctionToolkit CSV renders ARRAY<STRING> values in NumPy-like notation:
                # ['first value' 'second value'] (space-separated, not valid JSON).
                if stripped.startswith("[") and stripped.endswith("]"):
                    quoted = re.findall(r"'([^']*)'|\"([^\"]*)\"", stripped)
                    if quoted:
                        return [single or double for single, double in quoted]
        lowered = value.lower()
        if lowered in {"true", "false"}:
            return lowered == "true"
        try:
            return float(value) if "." in value else int(value)
        except ValueError:
            return value

    async def score_risk(self, features: dict[str, Any]) -> dict[str, Any]:
        return await self._invoke_tool("score_risk", {"features": features})

    async def rescore_risk(
        self, *, features: dict[str, Any], trigger_alert_id: str, rescore_reason: str,
        previous_risk_profile_id: str | None = None,
    ) -> dict[str, Any]:
        """Run and persist an alert-triggered score through the Risk Engine-owned boundary."""
        if not trigger_alert_id.strip():
            raise ValueError("trigger_alert_id is required")

        def query() -> dict[str, Any]:
            alert_columns, alert_rows = self._sql(
                f"SELECT customer_id FROM {fq(self._identifier(self.settings.catalog), 'gold', 'alerts')} "
                "WHERE alert_id = :alert_id",
                [{"name": "alert_id", "value": trigger_alert_id, "type": "STRING"}],
            )
            if len(alert_rows) != 1:
                raise ValueError(f"Expected one governed alert {trigger_alert_id!r}")
            alert_customer = alert_rows[0][alert_columns.index("customer_id")]
            if alert_customer != features.get("customer_id"):
                raise ValueError("Alert customer does not match the risk feature customer")
            response = self.ws.serving_endpoints.query(
                name=self.settings.risk_endpoint, dataframe_records=[features],
            )
            predictions = response.predictions or []
            if not predictions:
                raise RuntimeError("Risk endpoint returned no rescore prediction")
            prediction = predictions[0]
            result = prediction.as_dict() if hasattr(prediction, "as_dict") else dict(prediction)
            challenger_response = self.ws.serving_endpoints.query(
                name=self.settings.risk_challenger_endpoint, dataframe_records=[features],
            )
            challenger_predictions = challenger_response.predictions or []
            if not challenger_predictions:
                raise RuntimeError("Risk challenger endpoint returned no rescore prediction")
            challenger_prediction = challenger_predictions[0]
            challenger_result = (
                challenger_prediction.as_dict()
                if hasattr(challenger_prediction, "as_dict") else dict(challenger_prediction)
            )
            from risk_engine.online_persist import write_online_profile

            profile_id = write_online_profile(
                catalog=self._identifier(self.settings.catalog), execute=self._sql,
                features=features, result=result, score_trigger_type="alert",
                trigger_alert_id=trigger_alert_id, rescore_reason=rescore_reason,
                previous_risk_profile_id=previous_risk_profile_id,
            )
            challenger_profile_id = write_online_profile(
                catalog=self._identifier(self.settings.catalog), execute=self._sql,
                features=features, result=challenger_result, score_trigger_type="alert",
                scoring_role="challenger", trigger_alert_id=trigger_alert_id,
                rescore_reason=rescore_reason, previous_risk_profile_id=profile_id,
            )
            return result | {
                "risk_profile_id": profile_id, "trigger_alert_id": trigger_alert_id,
                "challenger": challenger_result | {"risk_profile_id": challenger_profile_id},
            }

        return await asyncio.to_thread(query)

    def latest_risk_profiles(self, customer_ids: dict[str, str]) -> dict[str, dict[str, Any]]:
        """Read the latest champion row for each lane, regardless of what triggered the score."""
        statement = f"""
WITH ranked AS (
  SELECT customer_id, risk_profile_id, risk_score, risk_classification, inherent_risk,
         controls_quality, residual_risk, scoring_model_version, risk_factors_version,
         risk_category_weights_version, controls_quality_version, country_risk_id,
         score_completeness, scored_at,
         ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY scored_at DESC, risk_profile_id DESC) AS row_number
  FROM {fq(self._identifier(self.settings.catalog), 'gold', 'customer_risk_profiles')}
  WHERE scoring_role = 'champion'
    AND customer_id IN (:personal_customer, :business_customer, :charity_customer)
)
SELECT customer_id, risk_profile_id, risk_score, risk_classification, inherent_risk,
       controls_quality, residual_risk, scoring_model_version, risk_factors_version,
       risk_category_weights_version, controls_quality_version, country_risk_id,
       score_completeness, CAST(scored_at AS STRING) AS scored_at
FROM ranked WHERE row_number = 1
"""
        parameters = [
            {"name": f"{lane}_customer", "value": customer_id, "type": "STRING"}
            for lane, customer_id in customer_ids.items()
        ]
        columns, rows = self._sql(statement, parameters)
        by_customer = {str(row[0]): dict(zip(columns, row, strict=True)) for row in rows}
        numeric = {"risk_score", "inherent_risk", "controls_quality", "residual_risk", "score_completeness"}
        restored: dict[str, dict[str, Any]] = {}
        for lane, customer_id in customer_ids.items():
            row = by_customer.get(customer_id)
            if row:
                restored[lane] = {
                    key: float(value) if key in numeric and value is not None else value
                    for key, value in row.items()
                }
        return restored

    def risk_profile_history(self, customer_ids: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
        """Read champion onboarding and later trigger scores without collapsing score history."""
        statement = f"""
SELECT customer_id, risk_profile_id, risk_score, risk_classification, inherent_risk,
       controls_quality, residual_risk, scoring_model_version, risk_factors_version,
       controls_quality_version, score_trigger_type, trigger_alert_id,
       previous_risk_profile_id, rescore_reason, CAST(scored_at AS STRING) AS scored_at
FROM {fq(self._identifier(self.settings.catalog), 'gold', 'customer_risk_profiles')}
WHERE scoring_role = 'champion'
  AND customer_id IN (:personal_customer, :business_customer, :charity_customer)
ORDER BY scored_at ASC, risk_profile_id ASC
"""
        parameters = [
            {"name": f"{lane}_customer", "value": customer_id, "type": "STRING"}
            for lane, customer_id in customer_ids.items()
        ]
        columns, rows = self._sql(statement, parameters)
        lane_by_customer = {customer_id: lane for lane, customer_id in customer_ids.items()}
        histories = {lane: [] for lane in customer_ids}
        numeric = {"risk_score", "inherent_risk", "controls_quality", "residual_risk"}
        for raw in rows:
            row = dict(zip(columns, raw, strict=True))
            lane = lane_by_customer.get(str(row["customer_id"]))
            if lane:
                histories[lane].append({
                    key: float(value) if key in numeric and value is not None else value
                    for key, value in row.items()
                })
        return histories

    async def _score_risk_impl(self, features: dict[str, Any]) -> dict[str, Any]:
        def query() -> dict[str, Any]:
            response = self.ws.serving_endpoints.query(
                name=self.settings.risk_endpoint,
                dataframe_records=[features],
            )
            predictions = response.predictions or []
            if not predictions:
                raise RuntimeError("Risk endpoint returned no prediction")
            prediction = predictions[0]
            result = prediction.as_dict() if hasattr(prediction, "as_dict") else dict(prediction)
            challenger_response = self.ws.serving_endpoints.query(
                name=self.settings.risk_challenger_endpoint,
                dataframe_records=[features],
            )
            challenger_predictions = challenger_response.predictions or []
            if not challenger_predictions:
                raise RuntimeError("Risk challenger endpoint returned no prediction")
            challenger_prediction = challenger_predictions[0]
            challenger_result = (
                challenger_prediction.as_dict()
                if hasattr(challenger_prediction, "as_dict") else dict(challenger_prediction)
            )
            from risk_engine.online_persist import write_online_profile

            profile_id = write_online_profile(
                catalog=self._identifier(self.settings.catalog),
                execute=self._sql,
                features=features,
                result=result,
            )
            challenger_profile_id = write_online_profile(
                catalog=self._identifier(self.settings.catalog), execute=self._sql,
                features=features, result=challenger_result, scoring_role="challenger",
                previous_risk_profile_id=profile_id,
                rescore_reason="Online onboarding shadow challenger score",
            )
            return result | {
                "risk_profile_id": profile_id,
                "challenger": challenger_result | {"risk_profile_id": challenger_profile_id},
            }

        return await asyncio.to_thread(query)

    async def verify_exempt_status(self, record: dict[str, Any]) -> dict[str, Any]:
        return await self._invoke_tool("verify_exempt_status", {"record": record})

    async def country_risk(self, country_code: str) -> dict[str, Any]:
        catalog = self._identifier(self.settings.catalog)
        columns, rows = await asyncio.to_thread(
            self._sql,
            f"SELECT country_risk_id, country_code, risk_level FROM "
            f"{fq(catalog, 'reference', 'v_country_risk_current')} WHERE upper(country_code) = upper(:code) LIMIT 1",
            [{"name": "code", "value": country_code, "type": "STRING"}],
        )
        records = self._records(columns, rows)
        if not records:
            raise RuntimeError(f"No current country-risk configuration for {country_code}")
        return records[0]

    async def trigger_ledger(self) -> int | None:
        job_id = self.settings.ledger_extract_job_id
        if not job_id and self.settings.ledger_extract_job_name:
            requested = self.settings.ledger_extract_job_name
            jobs = [job for job in self.ws.jobs.list() if job.settings and job.settings.name and (
                job.settings.name == requested or job.settings.name.endswith(f"] {requested}")
            )]
            if len(jobs) != 1 or jobs[0].job_id is None:
                raise RuntimeError(
                    f"Expected one ledger job matching {requested!r}; found {len(jobs)}"
                )
            job_id = str(jobs[0].job_id)
        if not job_id:
            return None
        waiter = await asyncio.to_thread(
            self.ws.jobs.run_now, job_id=int(job_id)
        )
        return waiter.response.run_id if waiter.response else None

    async def wait_for_ledger(self, run_id: int, timeout_seconds: int = 1200) -> str:
        """Wait for the real Ledger job and return its terminal result state."""
        from databricks.sdk.service.jobs import RunLifeCycleState

        deadline = asyncio.get_running_loop().time() + timeout_seconds
        terminal = {
            RunLifeCycleState.TERMINATED,
            RunLifeCycleState.SKIPPED,
            RunLifeCycleState.INTERNAL_ERROR,
            RunLifeCycleState.BLOCKED,
        }
        while True:
            run = await asyncio.to_thread(self.ws.jobs.get_run, run_id)
            state = run.state
            if state and state.life_cycle_state in terminal:
                result = state.result_state.value if state.result_state else state.life_cycle_state.value
                return str(result)
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError(f"Ledger job run {run_id} did not finish within {timeout_seconds}s")
            await asyncio.sleep(5)

    async def persist_outcome(
        self,
        *,
        session_id: str,
        customer_id: str,
        cdd_type: str,
        segment: str,
        customer_type: str,
        screening: dict[str, Any],
        risk: dict[str, Any],
        requested_tools: list[str],
        human_actions: list[dict[str, str]],
    ) -> dict[str, Any]:
        """Write the governed KYC result. Machine and human decisions are separate rows."""
        catalog = self._identifier(self.settings.catalog)
        cdd_id = f"CDD-{uuid.uuid4()}"
        screening_ids: list[str] = []

        for list_type, rows in (
            ("sanctions", screening.get("sanctions", [])),
            ("pep", screening.get("pep", [])),
            ("adverse_media", screening.get("adverse_media", [])),
        ):
            usable = rows or [{}]
            for row in usable:
                screening_id = f"SCR-{uuid.uuid4()}"
                screening_ids.append(screening_id)
                matched_id = row.get("matched_entry_id")
                version = row.get("list_version") or row.get("screened_versions")
                score = row.get("match_score")
                await asyncio.to_thread(
                    self._sql,
                    f"INSERT INTO {fq(catalog, 'gold', 'screening_checks')} "
                    "(screening_id, customer_id, transaction_id, list_type, screened_against_version, "
                    "matched_entry_id, match_score, match_status, screening_verdict, screened_at) "
                    "VALUES (:sid, :cid, NULL, :list_type, :version, :matched, :score, :status, NULL, current_timestamp())",
                    [
                        {"name": "sid", "value": screening_id, "type": "STRING"},
                        {"name": "cid", "value": customer_id, "type": "STRING"},
                        {"name": "list_type", "value": list_type, "type": "STRING"},
                        {"name": "version", "value": str(version) if version else None, "type": "STRING"},
                        {"name": "matched", "value": str(matched_id) if matched_id else None, "type": "STRING"},
                        {"name": "score", "value": str(score) if score is not None else None, "type": "DECIMAL(5,4)"},
                        {"name": "status", "value": "hit" if matched_id else "no_match", "type": "STRING"},
                    ],
                )

        classification = str(risk["risk_classification"])
        months = {"low": 36, "medium": 24, "substantial": 12, "high": 6}.get(classification, 12)
        confidence = "0.980" if not human_actions else "0.920"
        rationale = (
            f"Screening completed; served risk model returned {classification} with residual "
            f"{risk['residual_risk']}. Input and model versions are retained in the trace."
        )
        await asyncio.to_thread(
            self._sql,
            f"INSERT INTO {fq(catalog, 'gold', 'cdd_records')} "
            "(cdd_id, customer_id, cdd_type, cdd_trigger_type, trigger_screening_id, trigger_alert_id, "
            "trigger_risk_profile_id, cdd_status, cdd_decision, decision_confidence, completed_at, "
            "next_review_date, decision_rationale, agent_recommendation, blocked_by_gate, reviewer, "
            "segment_reviewed, customer_type_reviewed, created_at, updated_at) "
            "VALUES (:cdd, :customer, :cdd_type, 'onboarding', NULL, NULL, :risk_profile, 'complete', 'clear', "
            ":confidence, current_timestamp(), add_months(current_date(), :months), :rationale, 'onboard', "
            "false, NULL, :segment, :customer_type, current_timestamp(), NULL)",
            [
                {"name": "cdd", "value": cdd_id, "type": "STRING"},
                {"name": "customer", "value": customer_id, "type": "STRING"},
                {"name": "cdd_type", "value": cdd_type, "type": "STRING"},
                {"name": "risk_profile", "value": str(risk["risk_profile_id"]), "type": "STRING"},
                {"name": "confidence", "value": confidence, "type": "DECIMAL(4,3)"},
                {"name": "months", "value": str(months), "type": "INT"},
                {"name": "rationale", "value": rationale, "type": "STRING"},
                {"name": "segment", "value": segment, "type": "STRING"},
                {"name": "customer_type", "value": customer_type, "type": "STRING"},
            ],
        )

        plan_id = f"PLAN-{uuid.uuid4()}"
        await asyncio.to_thread(
            self._sql,
            f"INSERT INTO {fq(catalog, 'gold', 'cdd_evidence_plans')} "
            "(plan_id, cdd_id, customer_id, cdd_trigger_type, iterations, sufficiency, requested_tools, "
            "evidence_gaps, plan_rationale, nba_recommendation, measured_confidence, gate_evaluated, "
            "model_name, fallback_used, fallback_reason, mlflow_session_id, created_at) "
            "VALUES (:plan, :cdd, :customer, 'onboarding', 1, 'sufficient', "
            "from_json(:tools, 'array<string>'), from_json('[]', 'array<string>'), :rationale, "
            "'Proceed under the controls selected by the risk tier', :confidence, true, :model, false, "
            "NULL, :session, current_timestamp())",
            [
                {"name": "plan", "value": plan_id, "type": "STRING"},
                {"name": "cdd", "value": cdd_id, "type": "STRING"},
                {"name": "customer", "value": customer_id, "type": "STRING"},
                {"name": "tools", "value": json.dumps(requested_tools), "type": "STRING"},
                {"name": "rationale", "value": rationale, "type": "STRING"},
                {"name": "confidence", "value": confidence, "type": "DECIMAL(4,3)"},
                {"name": "model", "value": self.settings.model_endpoint, "type": "STRING"},
                {"name": "session", "value": session_id, "type": "STRING"},
            ],
        )

        for action in human_actions:
            await asyncio.to_thread(
                self._sql,
                f"INSERT INTO {fq(catalog, 'gold', 'cdd_dispositions')} "
                "(disposition_id, cdd_id, disposition_outcome, system_decision, human_decision, "
                "rationale, reviewed_by, reviewed_at) "
                "VALUES (:id, :cdd, :outcome, 'clear', 'clear', :rationale, :reviewer, current_timestamp())",
                [
                    {"name": "id", "value": f"DISP-{uuid.uuid4()}", "type": "STRING"},
                    {"name": "cdd", "value": cdd_id, "type": "STRING"},
                    {"name": "outcome", "value": action["outcome"], "type": "STRING"},
                    {"name": "rationale", "value": action["rationale"], "type": "STRING"},
                    {"name": "reviewer", "value": action["reviewer"], "type": "STRING"},
                ],
            )
        return {"cdd_id": cdd_id, "screening_ids": screening_ids, "plan_id": plan_id}

    @staticmethod
    def _records(columns: list[str], rows: list[list[Any]]) -> list[dict[str, Any]]:
        return [dict(zip(columns, row)) for row in rows]

    @staticmethod
    def _identifier(value: str) -> str:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
            raise ValueError(f"Unsafe catalog identifier: {value!r}")
        return value
