"""
API schemas for Agent Ledger.

These Pydantic models are used for API request/response serialization
in the FastAPI layer.
"""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field, model_validator

from .. import __version__


# ---------------------------------------------------------------------------
# Use case registration
# ---------------------------------------------------------------------------


class UseCaseIn(BaseModel):
    """Request body for registering a new use case."""

    name: str
    description: str | None = None
    source_catalog: str
    source_schema: str
    source_table: str = "mlflow_experiment_trace_otel_spans"
    verbosity: float = Field(default=0.5, ge=0.0, le=1.0)
    prompt_guide: str = ""
    display_name: str | None = None
    process_path: list[str] = Field(default_factory=list)
    business_key_attribute: str | None = None
    trace_tag_key: str | None = None
    trace_tag_value: str | None = None

    @model_validator(mode="after")
    def validate_trace_tag_selector(self):
        if bool(self.trace_tag_key) != bool(self.trace_tag_value):
            raise ValueError("trace_tag_key and trace_tag_value must be configured together")
        if any(not segment.strip() for segment in self.process_path):
            raise ValueError("process_path entries must be non-empty")
        return self


class UseCaseOut(BaseModel):
    """A registered use case."""

    id: int
    name: str
    description: str | None = None
    source_catalog: str
    source_schema: str
    source_table: str
    verbosity: float
    prompt_guide: str
    display_name: str | None = None
    process_path: list[str] = Field(default_factory=list)
    business_key_attribute: str | None = None
    trace_tag_key: str | None = None
    trace_tag_value: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------------------
# Case schemas (agent_ledger tables)
# ---------------------------------------------------------------------------


class CaseOut(BaseModel):
    """A session entry from agent_ledger.agent_summary."""

    session_id: str
    parent_run_id: str | None = None
    use_case_name: str | None = None
    agent_run_timestamp: datetime | None = None
    created_at: datetime | None = None
    status: str = "COMPLETED"
    retry_count: int = 0
    display_name: str | None = None
    process_path: list[str] = Field(default_factory=list)
    business_key: str | None = None
    initial_outcome: str | None = None
    current_outcome: str | None = None
    decision_actor: str | None = None
    decided_at: datetime | None = None
    requires_human: bool | None = None
    human_review_state: str = "not_requested"
    decision_event_count: int = 0


class DecisionEventOut(BaseModel):
    """One immutable producer-defined decision event."""

    session_id: str
    event_seq: int
    actor: str | None = None
    outcome: str | None = None
    confidence: float | None = None
    supersedes: int | None = None
    attributes: dict[str, str] = Field(default_factory=dict)
    decided_at: datetime | None = None


class AgentSummaryOut(BaseModel):
    """Full agent summary for a session."""

    session_id: str
    parent_run_id: str | None = None
    use_case_name: str | None = None
    agent_run_timestamp: datetime | None = None
    summary: str | None = None
    model_name: str | None = None
    total_input_tokens: int | None = None
    total_output_tokens: int | None = None
    total_tokens: int | None = None
    llm_call_count: int | None = None
    total_duration_ms: int | None = None
    created_at: datetime | None = None
    status: str = "COMPLETED"
    retry_count: int = 0


class EvidenceQuote(BaseModel):
    """A verbatim excerpt from a raw span that supports a step's output or reasoning."""

    span_id: str
    trace_id: str
    span_name: str
    text: str
    field: str


class AgentStepOut(BaseModel):
    """A single step from agent_ledger.agent_steps."""

    session_id: str
    step_id: str
    step_number: int
    step_name: str
    step_type: str | None = None
    inputs_summary: str | None = None
    key_facts: list[str] = Field(default_factory=list)
    output_summary: str | None = None
    reasoning: str | None = None
    parent_steps: list[str] = Field(default_factory=list)
    source_span_ids: list[str] = Field(default_factory=list)
    data_sources: list[str] = Field(default_factory=list)
    evidence_quotes: list[EvidenceQuote] = Field(default_factory=list)
    model_name: str | None = None
    step_run_timestamp: datetime | None = None


class SpanDetailOut(BaseModel):
    """Full detail of a single clean_span for the trace viewer."""

    span_id: str
    trace_id: str
    session_id: str
    name: str
    span_type: str | None = None
    function_name: str | None = None
    inputs: str | None = None
    outputs: str | None = None
    model_name: str | None = None
    start_time_unix_nano: int | None = None
    end_time_unix_nano: int | None = None


class GraphEdgeOut(BaseModel):
    """An edge between two nodes in the decision graph."""

    source: str
    target: str


class TraceGraphOut(BaseModel):
    """Step graph built from agent_steps with edges from parent_steps."""

    session_id: str
    steps: list[AgentStepOut]
    edges: list[GraphEdgeOut]
    summary: str | None = None


# ---------------------------------------------------------------------------
# System
# ---------------------------------------------------------------------------


class VersionOut(BaseModel):
    version: str

    @classmethod
    def from_metadata(cls):
        return cls(version=__version__)
