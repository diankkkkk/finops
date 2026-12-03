"""MLflow 3 tracing for the KYC conversational intake — UC-backed traces, the Agent Ledger's basis.

MLflow tracing for the KYC conversational intake uses ``mlflow.langchain.autolog`` +
``mlflow.set_experiment(trace_location=UnityCatalog(...))`` writes every conversational turn's spans
to Delta tables in Unity Catalog, from which the separate Agent Ledger app extracts its decision graph.

  * ``_patch_sdk_perform`` — Databricks SDK BytesIO/protobuf incompatibility (len() on BytesIO).
  * ``_suppress_graph_interrupt`` — LangGraph's human-in-the-loop ``interrupt()`` raises
    ``GraphInterrupt`` as control flow; without this it surfaces as a logged traceback, an unhandled
    asyncio task exception, AND a span ERROR event on every turn. Patched in all three places, plus
    the mlflow 3.11.1 ``Span.to_otel_proto`` str-coerce workaround and on_resume/on_interrupt no-ops.
  * ``_install_uc_export_trace_diagnostics`` — MLflow silences UC-export failures after the first;
    this promotes every export failure to ERROR so a trace-export regression is loud, not invisible.

Configuration:
  * config comes from explicit env vars (strict ``agent_framework.config``, no ``:-default``);
  * the warehouse id comes from ``agent_framework.warehouses``;
  * the experiment name + UC trace destination must be unique per deployment — MLflow 3 permanently
    links an experiment to one UC trace location.

We deliberately do NOT call ``mlflow.openai.autolog()``: ``databricks_langchain.ChatDatabricks`` is
built on the OpenAI SDK, so that would emit a duplicate trace per LLM hop alongside the LangGraph one.

Config (set in modules/kyc/resources/kyc_app.yml, strict ${VAR}):
  KYC_MLFLOW_EXPERIMENT   — e.g. /Shared/afc-kyc-onboarding-traces (unique per deployment)
  KYC_TRACE_CATALOG       — UC catalog for the trace tables (defaults to CATALOG if unset)
  KYC_TRACE_SCHEMA        — UC schema for the trace tables (e.g. audit)
  KYC_TRACE_TABLE_PREFIX  — table prefix (e.g. kyc → audit.kyc_otel_spans + kyc_trace_metadata …)
"""
from __future__ import annotations

import logging
import os
from contextlib import contextmanager

logger = logging.getLogger(__name__)

_sdk_patched = False
_uc_export_diag_installed = False


def _patch_sdk_perform() -> None:
    """Fix Databricks SDK BytesIO incompatibility with protobuf payloads.

    The SDK's _BaseClient.do() wraps raw bytes into io.BytesIO for seekable retry support. Downstream
    code then calls len() on the BytesIO, which fails. We patch _perform to convert BytesIO back to
    plain bytes right before the HTTP call -- bytes work correctly with requests.Session and len()."""
    global _sdk_patched
    if _sdk_patched:
        return
    import io
    from databricks.sdk._base_client import _BaseClient

    _original_perform = _BaseClient._perform

    def _patched_perform(self, method, url, **kwargs):
        data = kwargs.get("data")
        if isinstance(data, io.BytesIO):
            kwargs["data"] = data.getvalue()
        return _original_perform(self, method, url, **kwargs)

    _BaseClient._perform = _patched_perform
    _sdk_patched = True
    logger.info("Patched SDK _perform to handle BytesIO->bytes conversion")


def _suppress_graph_interrupt() -> None:
    """Suppress GraphInterrupt noise from logs and MLflow traces.

    GraphInterrupt is LangGraph's control-flow mechanism for human-in-the-loop. It's not an error, but
    it surfaces in three places:
      1. Python loggers (LangGraph logs the traceback before re-raising)
      2. asyncio exception handler (unhandled task exceptions)
      3. MLflow autolog tracer (records it as a span error event)
    This function patches all three to treat GraphInterrupt as normal flow.
    """
    from langgraph.errors import GraphInterrupt

    # --- 1. Logger filters ---
    class _GIFilter(logging.Filter):
        def filter(self, record: logging.LogRecord) -> bool:
            msg = record.getMessage()
            if "GraphInterrupt" in msg:
                return False
            if record.exc_info and record.exc_info[0] and issubclass(record.exc_info[0], GraphInterrupt):
                return False
            if record.exc_text and "GraphInterrupt" in record.exc_text:
                return False
            return True

    gi_filter = _GIFilter()
    for handler in logging.root.handlers:
        handler.addFilter(gi_filter)
    for name in ("langgraph", "langgraph._internal", "langgraph._internal._runnable",
                 "langchain_core", "langchain"):
        logging.getLogger(name).addFilter(gi_filter)

    # --- 2. asyncio exception handler ---
    import asyncio as _aio
    try:
        _loop = _aio.get_running_loop()
        _orig = getattr(_loop, "_exception_handler", None)

        def _gi_exc_handler(loop, ctx):
            if isinstance(ctx.get("exception"), GraphInterrupt):
                return
            (_orig or loop.default_exception_handler)(loop, ctx) if _orig else loop.default_exception_handler(ctx)

        _loop.set_exception_handler(_gi_exc_handler)
    except RuntimeError:
        pass

    # --- 3. MLflow autolog tracer: redirect GraphInterrupt from on_chain_error to on_chain_end so
    #        the span closes with OK status, not ERROR ---
    try:
        from mlflow.langchain.langchain_tracer import MlflowLangchainTracer

        _orig_on_chain_error = MlflowLangchainTracer.on_chain_error

        def _patched_on_chain_error(self, error, *args, **kwargs):
            if isinstance(error, GraphInterrupt):
                return self.on_chain_end({"status": "interrupted"}, *args, **kwargs)
            return _orig_on_chain_error(self, error, *args, **kwargs)

        MlflowLangchainTracer.on_chain_error = _patched_on_chain_error

        # LangGraph 1.x invokes on_resume / on_interrupt on every callback handler when interrupt()
        # resumes. MlflowLangchainTracer (up to at least mlflow 3.11.1) does not implement them, so the
        # LangChain callback manager logs a noisy AttributeError WARNING each turn. Install no-ops so
        # the warning goes away. Guarded with hasattr so this becomes a no-op automatically once mlflow
        # ships the real implementation.
        if not hasattr(MlflowLangchainTracer, "on_resume"):
            MlflowLangchainTracer.on_resume = lambda self, *a, **kw: None
        if not hasattr(MlflowLangchainTracer, "on_interrupt"):
            MlflowLangchainTracer.on_interrupt = lambda self, *a, **kw: None

        logger.info("Patched MlflowLangchainTracer (GraphInterrupt + on_resume/on_interrupt no-ops)")
    except ImportError:
        logger.debug("mlflow.langchain.langchain_tracer not available — skipping patch")

    # --- 4. mlflow 3.11.1 Span.to_otel_proto TypeError workaround ---
    # Span.to_otel_proto assigns ``self.name`` straight to the protobuf ``name`` field (expected str).
    # Some spans produced in the LangGraph pipeline (observed during interrupt/resume handoff) have a
    # non-str ``name`` — every export batch that contains one is dropped with "bad argument type for
    # built-in operation" and the whole batch is lost. Replace the method with a drop-in that coerces
    # str-typed protobuf fields and logs the offender once.
    try:
        from mlflow.entities.span import Span as _MlflowSpan, _set_otel_proto_anyvalue  # type: ignore
        from opentelemetry.proto.trace.v1.trace_pb2 import Span as _OTelProtoSpan

        def _coerced_to_otel_proto(self):
            otel_span = _OTelProtoSpan()
            otel_span.trace_id = bytes.fromhex(self._trace_id)
            otel_span.span_id = bytes.fromhex(self.span_id)

            raw_name = self.name
            if not isinstance(raw_name, str):
                logger.warning("Coercing non-str span name (%s=%r) -> str for OTLP export",
                               type(raw_name).__name__, raw_name)
                raw_name = "" if raw_name is None else str(raw_name)
            otel_span.name = raw_name

            otel_span.start_time_unix_nano = self.start_time_ns
            if self.end_time_ns:
                otel_span.end_time_unix_nano = self.end_time_ns
            if self.parent_id:
                otel_span.parent_span_id = bytes.fromhex(self.parent_id)
            otel_span.status.CopyFrom(self.status.to_otel_proto_status())
            for key, value in self.attributes.items():
                attr = otel_span.attributes.add()
                attr.key = key if isinstance(key, str) else str(key)
                _set_otel_proto_anyvalue(attr.value, value)
            for event in self.events:
                otel_span.events.append(event.to_otel_proto())
            return otel_span

        _MlflowSpan.to_otel_proto = _coerced_to_otel_proto
        logger.info("Patched mlflow.entities.Span.to_otel_proto with str-coerce workaround")
    except ImportError:
        logger.debug("mlflow.entities.span not available — skipping Span patch")


def _install_uc_export_trace_diagnostics() -> None:
    """Make MLflow's UC trace-export failures loud instead of silent.

    By default the UC exporter logs only the FIRST failure at WARNING, then drops subsequent failures
    to DEBUG with no traceback — which makes trace-export regressions near-invisible. This helper
    raises ``mlflow.tracing.*`` loggers to DEBUG and promotes any ``Failed to log spans`` /
    ``Failed to export`` record to ERROR."""
    global _uc_export_diag_installed
    if _uc_export_diag_installed:
        return

    for name in ("mlflow.tracing", "mlflow.tracing.export", "mlflow.tracing.export.uc_table",
                 "mlflow.tracing.export.mlflow_v3", "mlflow.tracing.export.span_batcher",
                 "mlflow.tracing.export.async_export_queue", "mlflow.tracing.processor",
                 "mlflow.tracing.client"):
        logging.getLogger(name).setLevel(logging.DEBUG)

    class _PromoteExportFailures(logging.Filter):
        def filter(self, record: logging.LogRecord) -> bool:
            msg = record.getMessage()
            if "Failed to log spans" in msg or "Failed to export" in msg:
                record.levelno = logging.ERROR
                record.levelname = "ERROR"
            return True

    logging.getLogger("mlflow.tracing.export.uc_table").addFilter(_PromoteExportFailures())
    # Silence MLflow's per-call cost-calculation DEBUG noise for models not in litellm's price catalog
    # (e.g. Databricks-hosted Claude) — a full traceback at DEBUG every LLM call buries real diagnostics.
    logging.getLogger("mlflow.tracing.utils").setLevel(logging.INFO)

    _uc_export_diag_installed = True
    logger.info("Installed UC trace export diagnostics (mlflow.tracing=DEBUG + failure promotion)")


def _patch_uc_user_session_attrs() -> None:
    """Stop MLflow's root-span user/session stamping from dropping the whole trace.

    ``DatabricksUCTableSpanProcessor.on_end`` stamps the trace user/session onto the ROOT span with
    ``set_attribute``, wrapped in ``_bypass_attribute_guard`` — but that guard only clears the span's
    end-time, NOT OpenTelemetry's attribute-immutability guard. When the root span's attributes are
    already immutable, ``set_attribute`` raises a bare ``TypeError`` that propagates out of ``on_end``
    BEFORE ``super().on_end()`` exports the span. The result: child spans land but the root span is
    dropped, so the trace never finalizes (``*_otel_spans`` fills, ``*_trace_unified`` stays empty) and
    nothing is queryable by the Agent Ledger or the Traces UI.

    The user and session are already recorded in ``trace_metadata`` (which is what the Agent Ledger
    groups on), so stamping them onto the span attribute is redundant convenience. Make it best-effort:
    log once and let the export proceed, so the trace finalizes.
    """
    try:
        from mlflow.tracing.processor.uc_table import DatabricksUCTableSpanProcessor
    except ImportError:
        logger.debug("DatabricksUCTableSpanProcessor not available — skipping user/session attr patch")
        return

    _orig = DatabricksUCTableSpanProcessor._set_user_session_span_attributes
    if getattr(_orig, "_afc_best_effort", False):
        return

    def _best_effort(self, root_span):
        try:
            _orig(self, root_span)
        except Exception as exc:
            logger.warning(
                "could not stamp user/session onto the root span (%s: %s) — the trace still finalizes "
                "and the session/user remain in trace_metadata (what the Agent Ledger reads)",
                type(exc).__name__, exc)

    _best_effort._afc_best_effort = True
    DatabricksUCTableSpanProcessor._set_user_session_span_attributes = _best_effort
    logger.info("Patched DatabricksUCTableSpanProcessor user/session stamping to best-effort")


_resolved_locations: dict[str, object] = {}
# Experiments already found to have no resolvable UC trace location, so the redirect warning fires once
# each rather than on every request (the binding cannot change within a process).
_unresolved_locations: set[str] = set()


def _resolved_trace_location(experiment_name: str):
    """The UC trace location an experiment is LINKED to, as the backend resolved it.

    The distinction matters and is the whole reason this function exists. A ``UnityCatalog(catalog, schema,
    table_prefix)`` built by hand carries no table names — ``_otel_spans_table_name`` and its siblings are
    private fields the BACKEND fills in when the experiment is linked to the location. The UC span exporter
    reads exactly that field, so a hand-built location makes it log "No active spans table name found" and
    DROP the batch. Fetching the experiment's own location gets the populated object.

    Cached per experiment: the link is permanent (MLflow 3 binds one experiment to one location for good), so
    re-reading it on every call would be a workspace round-trip for a value that cannot change.
    """
    if experiment_name in _resolved_locations:
        return _resolved_locations[experiment_name]

    import mlflow
    from mlflow.tracking._tracking_service.utils import _get_store

    experiment = mlflow.get_experiment_by_name(experiment_name)
    if experiment is None:
        raise RuntimeError(f"no MLflow experiment named {experiment_name!r}")
    location = getattr(_get_store().get_experiment(experiment.experiment_id), "trace_location", None)
    if location is None or not getattr(location, "full_otel_spans_table_name", None):
        raise RuntimeError(
            f"experiment {experiment_name!r} has no resolved UC trace location — nothing would be exported")
    _resolved_locations[experiment_name] = location
    return location


@contextmanager
def traces_to(*, experiment_name: str):
    """Send the spans produced inside this block to ANOTHER experiment's UC trace location.

    WHY this exists. One journey can be produced by two processes: a batch job suspends a case's human-review
    step, and the intake app resumes it when a reviewer decides. MLflow 3 binds an experiment permanently to
    one UC trace location, so each process writes to its own tables — and the Agent Ledger groups a session
    WITHIN one source table. The journey therefore renders as two disconnected graphs: one ending at
    "escalated to a human", one holding an orphan human decision. Both halves already carry the same session
    id, so the only thing missing is that they be written to the same place.

    HOW, and the honest caveat. The public ``mlflow.tracing.set_destination`` refuses a table-prefix
    ``UnityCatalog`` destination, so this sets MLflow's destination ContextVar directly — with the location
    read back from the target experiment rather than constructed, because a constructed one has no resolved
    table names and the exporter silently drops every span (see :func:`_resolved_trace_location`).

    It is CONTEXT-LOCAL, which is what makes it usable in a concurrent app: a ContextVar is isolated per
    thread and inherited by child async tasks, so one request cannot divert another's traces. And it DEGRADES
    — if a later MLflow moves these internals, the block logs at ERROR and runs anyway. Losing the redirect
    costs the ledger a stitched graph; raising here would cost a reviewer their decision.
    """
    token = None
    try:
        from mlflow.tracing.provider import _MLFLOW_TRACE_USER_DESTINATION as _dest

        location = _resolved_trace_location(experiment_name)
        token = _dest._context_local_value.set(location)
        logger.info("traces for this operation -> %s (experiment %s)",
                    location.full_otel_spans_table_name, experiment_name)
    except Exception as exc:
        # A target experiment with no resolved UC trace location is the expected steady state where the
        # app SP lacks CREATE TABLE on the schema (a schema-admin grant closes it). It cannot change
        # within a process — MLflow binds an experiment to its location once — so warn ONCE per experiment
        # without a traceback, rather than re-raising the same stack on every resumed-review request. Any
        # OTHER failure is unexpected: log it at ERROR with the traceback every time.
        if "no resolved UC trace location" in str(exc):
            if experiment_name not in _unresolved_locations:
                _unresolved_locations.add(experiment_name)
                logger.warning("traces will not be stitched into experiment %s — it has no resolved UC "
                               "trace location (the app service principal lacks CREATE TABLE on the schema). "
                               "The work is still traced to this process's own location, so the Agent Ledger "
                               "shows this journey as two separate graphs. Grant CREATE TABLE on the schema "
                               "to the app's service principal to stitch them.", experiment_name)
        else:
            logger.error("could not redirect traces to experiment %s (%s: %s) — the work still happens and "
                         "is still traced, but to this process's own location, so the Agent Ledger will show "
                         "the two halves of this journey as separate graphs", experiment_name,
                         type(exc).__name__, exc, exc_info=True)
    try:
        yield
    finally:
        if token is not None:
            try:
                from mlflow.tracing.provider import _MLFLOW_TRACE_USER_DESTINATION as _dest
                _dest._context_local_value.reset(token)
            except Exception:
                logger.error("could not restore the previous trace destination — later traces from this "
                             "context may go to the wrong location", exc_info=True)


@contextmanager
def traced_session(session_id: str, *, span_name: str = "resumed", **tags):
    """Trace the work in this block into an EXISTING MLflow session.

    A session is what the Agent Ledger groups a journey by, and it is not inherited: a process that resumes
    another's suspended graph starts a session of its own unless told otherwise. So the diligence, the pause and
    the human's decision end up under different ids and the journey renders as separate graphs — everything
    present, nothing joined.

    The tag must be applied from INSIDE a running trace (``update_current_trace`` needs one), so a span is
    opened here to hold it. Best-effort: a decision that could not be tagged is still recorded and still
    traced, so this degrades to a split journey rather than a lost one.
    """
    try:
        import mlflow
    except Exception:
        logger.error("mlflow unavailable — cannot join session %s; this work will trace on its own",
                     session_id, exc_info=True)
        yield
        return

    with mlflow.start_span(name=span_name):
        try:
            mlflow.update_current_trace(
                metadata={"mlflow.trace.session": session_id},
                tags={k: str(v) for k, v in tags.items() if v is not None})
        except Exception:
            logger.error("could not join session %s — this work is traced, but as a SEPARATE graph rather "
                         "than part of the journey it belongs to", session_id, exc_info=True)
        yield


def setup_mlflow_tracing(*, experiment_var: str = "KYC_MLFLOW_EXPERIMENT",
                         table_prefix_var: str = "KYC_TRACE_TABLE_PREFIX",
                         suppress_graph_interrupt: bool = True) -> None:
    """Configure MLflow 3 autolog with UC-backed tracing.

    Reads config from env vars (fail-loud, no defaults except KYC_TRACE_CATALOG→CATALOG). Idempotent
    across the app's helper patches. Called once at startup, BEFORE the graph is built.

    The experiment and table-prefix env vars are parameters because MLflow 3 links an experiment to ONE
    UC trace location permanently: a second workload writing its own trace tables needs its own
    experiment, not a second location under the existing one. ``suppress_graph_interrupt`` belongs to a
    graph that uses ``interrupt()`` for human-in-the-loop; a headless graph has none.
    """
    from agent_framework.config import require
    from agent_framework.warehouses import get_configured_warehouse_id

    _patch_sdk_perform()

    import mlflow
    import mlflow.langchain
    try:
        from mlflow.entities.trace_location import UnityCatalog
    except ImportError:
        UnityCatalog = None

    on_databricks = os.environ.get("DATABRICKS_HOST") or os.environ.get("DATABRICKS_CLIENT_ID")
    if not on_databricks:
        from databricks.sdk.core import Config
        if not Config().host:
            raise RuntimeError("Cannot detect Databricks environment. "
                               "Set DATABRICKS_HOST or DATABRICKS_CLIENT_ID.")

    # The warehouse the UC trace exporter uses to write the Delta trace tables.
    os.environ["MLFLOW_TRACING_SQL_WAREHOUSE_ID"] = get_configured_warehouse_id()

    # LangGraph traces only — NOT openai.autolog (ChatDatabricks is OpenAI-SDK-based; that would
    # duplicate every LLM span alongside the LangGraph trace).
    mlflow.langchain.autolog(run_tracer_inline=True)
    logging.getLogger("mlflow.utils.autologging_utils").setLevel(logging.ERROR)

    _install_uc_export_trace_diagnostics()
    _patch_uc_user_session_attrs()
    if suppress_graph_interrupt:
        _suppress_graph_interrupt()

    mlflow.set_tracking_uri("databricks")

    experiment = require(experiment_var)   # unique per deployment (MLflow 3 links it to one UC location)
    catalog = os.environ.get("KYC_TRACE_CATALOG") or require("CATALOG")
    schema = require("KYC_TRACE_SCHEMA")
    table_prefix = os.environ.get(table_prefix_var) or None

    if UnityCatalog is not None:
        uc_kwargs = dict(catalog_name=catalog, schema_name=schema)
        if table_prefix:
            uc_kwargs["table_prefix"] = table_prefix
        expected_spans = f"{catalog}.{schema}.{table_prefix + '_' if table_prefix else ''}otel_spans"
        # If the experiment is ALREADY linked to this UC location, attach to it without re-linking. A
        # setup job running as an identity that HAS CREATE TABLE can pre-create + link the trace tables
        # and grant this SP MODIFY; the app then only appends spans (needs MODIFY, not CREATE TABLE).
        # Re-linking is also impossible once the experiment has traces (MLflow forbids linking a
        # destination to a non-empty experiment), so attach-not-relink is what makes UC tracing durable
        # across restarts here.
        try:
            _existing = _resolved_trace_location(experiment)
        except Exception:  # noqa: BLE001 — not linked yet (or no experiment): fall through to linking
            _existing = None
        if _existing is not None and getattr(_existing, "full_otel_spans_table_name", None) == expected_spans:
            mlflow.set_experiment(experiment)
            logger.info("MLflow traces -> %s (pre-linked; attached without re-linking, experiment=%s)",
                        expected_spans, experiment)
            logger.info("MLflow autolog enabled (experiment=%s)", experiment)
            return
        try:
            mlflow.set_experiment(experiment_name=experiment, trace_location=UnityCatalog(**uc_kwargs))
            logger.info("MLflow traces -> %s.%s (prefix=%s, experiment=%s)",
                        catalog, schema, table_prefix or "default", experiment)
        except Exception as exc:  # noqa: BLE001
            # Linking a UC trace location creates the *_otel_spans/_logs tables as the WRITER (this app's
            # SP). In a bank-provisioned schema the SP may lack CREATE TABLE and the deploy identity lacks
            # MANAGE to grant it — an environment gap only a schema admin can close. Tracing is a
            # side-channel: degrade LOUDLY (ERROR) to an experiment-only destination so the app still
            # serves every scene, rather than failing startup. Governed writes (decisions, screening,
            # risk) are unaffected — they go to their own tables via MODIFY, not through tracing.
            if any(k in str(exc) for k in ("PERMISSION_DENIED", "CREATE TABLE", "does not have",
                                           "UNAUTHORIZED_ACCESS")):
                logger.error("MLflow UC trace location %s.%s (prefix=%s) could not be linked — the trace "
                             "writer lacks CREATE TABLE on the schema and the deploy identity cannot grant "
                             "it. Falling back to experiment-only tracing (no UC-backed trace tables). To "
                             "enable UC traces, a schema admin must GRANT CREATE TABLE on %s.%s to this "
                             "app's service principal. (%s)",
                             catalog, schema, table_prefix or "default", catalog, schema, exc)
                mlflow.set_experiment(experiment)
            else:
                raise
    else:
        # older mlflow without the UC trace-location entity — fall back to the experiment only
        mlflow.set_experiment(experiment)
        logger.warning("mlflow UnityCatalog trace-location unavailable — traces go to experiment "
                       "%s without a UC destination (upgrade mlflow for UC-backed traces)", experiment)
    logger.info("MLflow autolog enabled (experiment=%s)", experiment)
