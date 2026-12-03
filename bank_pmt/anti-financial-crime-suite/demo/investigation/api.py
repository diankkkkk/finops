"""FastAPI entrypoint for the Scene 4 investigation demo.

Mirrors onboarding/api.py (SSE stream, in-process EventStore, detached run task). Adds the two things
this scene needs: a gate-resume endpoint (a human confirms/overrides at a blocking gate), and an evidence
endpoint (click-to-source citations).
"""
from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import Settings
from .evidence import EvidenceResolver
from .events import STORE
from .orchestrator import Orchestrator

# Reporting (Scene 5) folded into the same app so a presenter never leaves the shell.
from . import sar_form
from .reporting_approval import Approval
from .reporting_config import Settings as RepSettings
from .reporting_events import STORE as REP_STORE, StepEvent as RepStepEvent
from .reporting_share import Share

_orch: Orchestrator | None = None
_evidence: EvidenceResolver | None = None
_settings: Settings | None = None
_ws = None
# reporting module state (shares the same warehouse SQL runner as investigation)
_rep_settings: RepSettings | None = None
_approval: Approval | None = None
_share: Share | None = None
REP_CASE_ID = "CASE-2026-04417"


class GateDecision(BaseModel):
    decision: str = Field(min_length=1, max_length=40)      # confirm|reject|request_evidence|approve|override
    reason: str = Field(default="", max_length=1000)
    reason_code: str = Field(default="", max_length=40)
    actor: str = Field(default="L. Brandt", max_length=120)


def _resolve_warehouse(settings: Settings, ws: WorkspaceClient) -> Settings:
    if settings.warehouse_id:
        return settings
    from dataclasses import replace
    matches = [w for w in ws.warehouses.list() if w.name and (
        w.name == settings.warehouse_name or w.name.endswith(f"] {settings.warehouse_name}"))]
    if len(matches) != 1:
        raise RuntimeError(f"expected one warehouse matching {settings.warehouse_name!r}, found {len(matches)}")
    return replace(settings, warehouse_id=matches[0].id)


@asynccontextmanager
async def lifespan(_: FastAPI):
    global _orch, _evidence, _settings, _ws, _rep_settings, _approval, _share
    ws = WorkspaceClient()
    _ws = ws
    _settings = _resolve_warehouse(Settings.from_env(), ws)
    _orch = Orchestrator(_settings, ws, STORE)
    _evidence = EvidenceResolver(_settings, _orch.sql, ws)
    # reporting reuses the investigation warehouse (same id) via the shared orchestrator SQL runner
    from dataclasses import replace as _replace
    _rep_settings = _replace(RepSettings.from_env(), warehouse_id=_settings.warehouse_id)
    _approval = Approval(_rep_settings, _orch.sql)
    _share = Share(_rep_settings, _orch.sql, ws)
    yield


app = FastAPI(title="AFC Demo Investigation", lifespan=lifespan)

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    import os

    if os.getenv("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-anti-financial-crime-suite", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))(?!.*/(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    print(f"dbdemos tracker not enabled: {e}")
UI = Path(__file__).parent / "ui"
app.mount("/investigation-assets", StaticFiles(directory=UI), name="investigation-assets")


@app.get("/")
def index():
    return FileResponse(UI / "index.html")


@app.get("/health")
def health():
    return {"status": "ok" if _orch else "starting", "service": "afc-demo-investigation"}


@app.get("/api/case")
def default_case():
    """The case Scene 4 opens on (the seeded CASE-2026-04417)."""
    if not _orch:
        raise HTTPException(503, "starting")
    rows = _orch.sql(f"SELECT case_id, case_type, customer_id, case_priority, case_status "
                     f"FROM {_settings.t('cases')} WHERE case_id = 'CASE-2026-04417'")
    if not rows:
        raise HTTPException(404, "no seeded case found")
    return rows[0]


# The hero case that actually runs the full agent investigation. Siblings are backlog context.
HERO_CASE = "CASE-2026-04417"


@app.get("/api/cases")
def list_cases():
    """The investigator worklist: every case in the backlog, BY CASE NUMBER, no PII in the list.
    Only the hero case runs the live agent; the rest are the surrounding queue (spec: an investigator
    works a backlog, and the person of interest is only revealed when a case is opened)."""
    if not _orch:
        raise HTTPException(503, "starting")
    rows = _orch.sql(
        f"SELECT case_id, case_type, case_priority, case_status, assigned_to, "
        f"CAST(created_at AS STRING) AS created_at "
        f"FROM {_settings.t('cases')} ORDER BY "
        f"CASE case_priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, "
        f"created_at")
    # attach the typology from the matching alert where present (no PII, just the code)
    typ = {}
    try:
        for a in _orch.sql(f"SELECT case_id, typology_code FROM {_settings.t('alerts')}"):
            if a.get("case_id"):
                typ[a["case_id"]] = a.get("typology_code")
    except Exception:  # noqa: BLE001 — alerts.typology_code may not exist; worklist still renders
        pass
    for r in rows:
        r["typology_code"] = typ.get(r["case_id"])
        r["is_hero"] = r["case_id"] == HERO_CASE
        r["runnable"] = r["case_id"] == HERO_CASE
    return {"cases": rows, "hero": HERO_CASE}


# The 8 EDD agent-check cards: id, label, the CFR/authority pill, and the tool that feeds it (drives
# the grey→amber→green state machine — a card lights up when its feeding tool completes).
CHECK_CARDS = [
    {"id": "ubo", "label": "Beneficial ownership", "authority": "31 CFR 1010.230", "tool": "analyse_network"},
    {"id": "identity", "label": "Link analysis", "authority": "below 0.95 floor", "tool": "resolve_identity"},
    {"id": "network", "label": "Network & linked entities", "authority": "2-hop", "tool": "analyse_network"},
    {"id": "adverse_media", "label": "Adverse media", "authority": "negative news", "tool": "gather_data"},
    {"id": "structuring", "label": "Transaction & structuring", "authority": "31 USC 5324", "tool": "gather_data"},
    {"id": "sof", "label": "Source of funds / wealth", "authority": "SoF", "tool": "gather_data"},
    {"id": "geography", "label": "Cross-border escalation", "authority": "trade-based", "tool": "gather_data"},
    {"id": "shell", "label": "Shell entity", "authority": "structure", "tool": "analyse_network"},
    {"id": "related_scheme", "label": "Related scheme", "authority": "TYP-022", "tool": "analyse_network"},
]


@app.get("/api/cases/{case_id}/checks")
def case_checks(case_id: str):
    """The agent-check card set for this case + the real findings behind each (for the click-through
    modal). The card→tool map lets the UI flip a card grey→amber→green as its feeding tool runs; the
    findings are read live from the governed tables so nothing on a card is fabricated."""
    if not _orch or not _settings:
        raise HTTPException(503, "starting")
    t = _settings.t
    findings: dict[str, dict] = {}
    def q(stmt, params=None):
        try:
            return _orch.sql(stmt, params or [])
        except Exception:  # noqa: BLE001
            return []
    cid = [{"name": "cid", "value": case_id, "type": "STRING"}]

    # Siblings are on rails: a pre-resolved static card set from seed_sibling_detail (already 'done').
    if case_id != HERO_CASE:
        rows = q(f"SELECT card_id, card_label, card_state, card_summary FROM {t('sibling_detail')} "
                 f"WHERE case_id = :cid", cid)
        if rows:
            cards = [{"id": r["card_id"], "label": r["card_label"], "authority": "resolved",
                      "tool": None, "prestate": r["card_state"]} for r in rows]
            fnd = {r["card_id"]: {"summary": r["card_summary"]} for r in rows}
            return {"case_id": case_id, "cards": cards, "findings": fnd, "on_rails": True}

    # UBO + network: the ownership chain + links
    own = q(f"SELECT child_party_name, parent_party_name, ownership_percentage, chain_depth "
            f"FROM {t('ownership_structures')} ORDER BY chain_depth")
    findings["ubo"] = {"chain": own, "evidence_id": "finding_1_ownership"}
    links = q(f"SELECT link_type, detail FROM {t('network_links')}")
    findings["network"] = {"links": links, "evidence_id": "finding_2_negative_news"}
    # identity (the gated alias)
    findings["identity"] = {"evidence_id": "finding_3_alias",
                            "note": "Alias linkage below the 0.95 autonomy floor — recorded as an "
                                    "unconfirmed lead, not asserted and not used to elevate risk."}
    # screening + sof (seeded real rows)
    findings["screening"] = {"rows": q(f"SELECT check_type, list_name, list_version, subject_checked, "
                                       f"result, match_score, detail FROM {t('screening_findings')}")}
    findings["sof"] = {"rows": q(f"SELECT item, stated, observed, assessment FROM {t('sof_findings')}")}
    # adverse media
    findings["adverse_media"] = {"rows": q(f"SELECT subject_name, headline, source, relevance_score "
                                           f"FROM {t('negative_news')} ORDER BY relevance_score DESC"),
                                 "evidence_id": "finding_2_negative_news"}
    # structuring: the flow legs (all sub-threshold)
    findings["structuring"] = {"legs": q(
        f"SELECT leg_key, count(*) AS legs, round(sum(amount),2) AS total, round(max(amount),2) AS max_leg "
        f"FROM {t('transactions')} GROUP BY leg_key ORDER BY total DESC"),
        "evidence_id": "contradiction",
        "note": "Every leg sits below the $10,000 CTR threshold — no CTR ever triggered."}
    # geography: the charity's stated cross-border corridor + the domestic loop (seeded from the
    # onboarding narrative; the structuring flow itself is domestic)
    findings["geography"] = {"rows": q(
        f"SELECT country, corridor, risk_tier, basis FROM {t('geography_findings')} ORDER BY "
        f"CASE risk_tier WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END")}
    return {"case_id": case_id, "cards": CHECK_CARDS, "findings": findings}


# The 7 investigation workstreams from Alasdair's content spec, each read live from its seeded table.
# Every workstream is something an investigator went and FOUND (per his design rule) — surfaced as a
# rich card + modal. The cash histogram is a real GROUP BY over the seeded transaction rows.
@app.get("/api/cases/{case_id}/workstreams")
def case_workstreams(case_id: str):
    if not _orch or not _settings:
        raise HTTPException(503, "starting")
    if case_id != HERO_CASE:
        return {"case_id": case_id, "workstreams": [], "on_rails": True}
    t = _settings.t
    cid = [{"name": "cid", "value": case_id, "type": "STRING"}]
    def q(stmt, params=None):
        try:
            return _orch.sql(stmt, params if params is not None else cid)
        except Exception:  # noqa: BLE001
            return []
    # WS5 exhibit: the cash-deposit histogram — real GROUP BY over the seeded cash-structuring rows
    # (scoped to the exhibit set so the distribution reads exactly to spec: 4 / 11 / 68 / 0).
    hist = q(
        f"SELECT CASE WHEN amount < 5000 THEN '< $5,000' "
        f"WHEN amount < 9000 THEN '$5,000-9,000' "
        f"WHEN amount < 10000 THEN '$9,000-9,999' ELSE '>= $10,000' END AS band, count(*) AS n "
        f"FROM {t('transactions')} WHERE customer_id='ORG-US-2207' "
        f"AND purpose_label='cash_structuring_exhibit' GROUP BY 1", params=[])
    hb = {r["band"]: int(r["n"]) for r in hist}
    # ensure all four bands present (the >= $10,000 band is deliberately 0 — the point of the exhibit)
    histogram = [{"band": b, "n": hb.get(b, 0)} for b in
                 ["< $5,000", "$5,000-9,000", "$9,000-9,999", ">= $10,000"]]
    ctr_count = 0   # every deposit sits below the $10,000 CTR threshold by construction
    # case_id is parameter-bound (:cid) per the codebase convention, not interpolated
    return {
        "case_id": case_id,
        "entity_resolution": q(f"SELECT item, value, detail, flag FROM {t('ws_entity_resolution')} WHERE case_id = :cid"),
        "source_of_funds": q(f"SELECT claim, as_of, status, detail, kind FROM {t('ws_source_of_funds')} WHERE case_id = :cid"),
        "screening": q(f"SELECT kind, subject, result, detail, flag FROM {t('ws_screening')} WHERE case_id = :cid"),
        "shell_entity": q(f"SELECT item, value FROM {t('ws_shell_entity')} WHERE case_id = :cid"),
        "txn_analysis": q(f"SELECT account, credits, debits, txns, counterparties, note FROM {t('ws_txn_analysis')} WHERE case_id = :cid"),
        "cash_histogram": histogram, "ctr_count": ctr_count,
        "cross_border": q(f"SELECT item, value FROM {t('ws_cross_border')} WHERE case_id = :cid"),
        "related_scheme": q(f"SELECT item, value FROM {t('ws_related_scheme')} WHERE case_id = :cid"),
        "outcome": q(f"SELECT item, value FROM {t('ws_outcome')} WHERE case_id = :cid"),
    }


@app.get("/api/cases/{case_id}/subject")
def case_subject(case_id: str):
    """The subject banner: the entity/person under investigation, AFC-relevant fields only (no photo).
    This is where the person-of-interest detail appears — only once a case is opened (§10)."""
    if not _orch or not _settings:
        raise HTTPException(503, "starting")
    t = _settings.t
    cid = [{"name": "cid", "value": case_id, "type": "STRING"}]
    def q(stmt, p=None):
        try:
            return _orch.sql(stmt, p or [])
        except Exception:  # noqa: BLE001
            return []
    case = q(f"SELECT case_id, case_type, case_priority, case_status, customer_id, assigned_to "
             f"FROM {t('cases')} WHERE case_id = :cid", cid)
    if not case:
        raise HTTPException(404, "case not found")
    c = case[0]
    cust = c.get("customer_id")
    pc = [{"name": "cust", "value": cust, "type": "STRING"}]
    ind = q(f"SELECT full_name, country_of_residence FROM {t('subject_individuals')} WHERE customer_id = :cust", pc)
    ent = q(f"SELECT legal_name, legal_form, registered_office_address, principal_place_of_business, "
            f"country_of_creation, registration_number, lei FROM {t('subject_legal_entities')} "
            f"WHERE customer_id = :cust", pc)
    # The SUBJECT is the person (Walter H. White) — the storyline follows him controlling a closed loop
    # across his personal account, the A1A Car Wash business account, and the Blue Sky Trust charity.
    # Lead the banner with the individual; the three controlled accounts are his linked entities.
    alert = q(f"SELECT alert_id, alert_score, typology_code FROM {t('alerts')} WHERE case_id = :cid", cid)
    # the hero case is the Walter White / A1A Car Wash EDD — carry the framing facts the banner shows
    is_hero = case_id == HERO_CASE
    if is_hero:
        return {
            "case": c, "customer_id": cust,
            "entity": ent[0] if ent else None, "individual": ind[0] if ind else None,
            "alert": alert[0] if alert else None,
            "is_hero": True, "cash_intensive": True,
            "linked_accounts": ["Personal · CUST-US-4471902", "A1A Car Wash LLC · ORG-US-2207",
                                "Blue Sky Trust Inc. · ORG-US-0417"],
            "stated_inflow": "$4,000-6,000/mo", "observed_inflow": "$66,600/mo (91% related-party)",
            "risk_band": "SEVERE", "risk_score": "3.64",
        }
    # siblings are on rails — a pre-resolved static case (seed_sibling_detail); serve its banner facts
    sib = q(f"SELECT DISTINCT subject, jurisdiction, subject_type, recommendation, risk_band, risk_score "
            f"FROM {t('sibling_detail')} WHERE case_id = :cid", cid)
    s = sib[0] if sib else {}
    is_ind = (s.get("subject_type") == "individual")
    return {
        "case": c, "customer_id": cust,
        "entity": ({"legal_name": s.get("subject"), "country_of_creation": s.get("jurisdiction")}
                   if s and not is_ind else None),
        "individual": ({"full_name": s.get("subject"), "country_of_residence": s.get("jurisdiction")}
                       if s and is_ind else None),
        "alert": alert[0] if alert else None,
        "is_hero": False, "cash_intensive": False, "linked_accounts": [],
        "stated_inflow": None, "observed_inflow": None,
        "risk_band": s.get("risk_band"), "risk_score": s.get("risk_score"),
        "recommendation": s.get("recommendation"),
    }


@app.post("/api/cases/{case_id}/investigate", status_code=202)
async def investigate(case_id: str):
    # async so asyncio.create_task in Orchestrator.start has a running loop
    if not _orch:
        raise HTTPException(503, "starting")
    active = STORE.active_run()
    if active:
        return {"case_id": active, "status": "running", "existing": True}
    try:
        case = _orch.start(case_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"case_id": case_id, "status": "running", "case": case}


@app.get("/api/cases/{case_id}")
def case_snapshot(case_id: str):
    try:
        events = STORE.snapshot(case_id)
    except KeyError:
        # Opening a case before its first agent run is a valid UI state.
        return {"case_id": case_id, "active": False, "pending_gate": None, "events": []}
    return {"case_id": case_id, "active": STORE.active(case_id),
            "pending_gate": STORE.pending_gate(case_id), "events": events}


@app.post("/api/cases/{case_id}/gate")
def resume_gate(case_id: str, decision: GateDecision):
    """Resume a paused investigation with the human's decision at a blocking gate."""
    gate = STORE.pending_gate(case_id)
    if not gate:
        raise HTTPException(409, "no open gate for this case")
    # the decision must be one the gate actually offered — reject a stray/out-of-band value before it
    # is recorded and fed back to the agent as an established fact
    options = gate.get("options") or []
    if options and decision.decision not in options:
        raise HTTPException(400, f"decision {decision.decision!r} not in gate options {options}")
    STORE.resume_gate(case_id, decision.model_dump())
    return {"status": "resumed", "decision": decision.decision}


@app.get("/api/cases/{case_id}/evidence/{evidence_id}")
def evidence(case_id: str, evidence_id: str):
    if not _evidence:
        raise HTTPException(503, "starting")
    try:
        return _evidence.resolve(evidence_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/cases/{case_id}/evidence/{evidence_id}/raw")
def evidence_raw(case_id: str, evidence_id: str):
    """Stream the original artifact bytes (audio to play, PDF to download)."""
    if not _evidence:
        raise HTTPException(503, "starting")
    from fastapi.responses import Response
    try:
        data, mime, name = _evidence.raw(evidence_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    return Response(content=data, media_type=mime,
                    headers={"Content-Disposition": f'inline; filename="{name}"'})


def _ws_host() -> str:
    """This app's own workspace host — resolved at runtime so deep-links open THIS workspace, never a
    hardcoded one (afc_catalog only exists in the workspace the app runs in)."""
    return ((_ws.config.host if _ws else "") or "").rstrip("/")


def _org() -> str:
    """?o=<workspace_id> so a full-URL deep-link resolves to this workspace even when the browser is
    signed into several."""
    try:
        return f"?o={_ws.get_workspace_id()}" if _ws else ""
    except Exception:
        return ""


@app.get("/api/backend")
def backend_links():
    """Deep-links + facts that let a presenter flip to the real Databricks surfaces (proof it's real)."""
    if not _orch or not _settings:
        raise HTTPException(503, "starting")
    host, o = _ws_host(), _org()
    t = _settings.t
    spans_tbl = _settings.trace_table("otel_spans")
    return {
        "host": host,
        "catalog": _settings.catalog,
        "schema": _settings.physical_schema,
        "spans_table": spans_tbl,
        "cases_table": f"{t('cases')}",
        "experiment": _settings.mlflow_experiment,
        "links": {
            "spans_table": f"{host}/explore/data/{_settings.explore_trace()}{o}",
            "cases_table": f"{host}/explore/data/{_settings.explore('cases')}{o}",
            "schema": f"{host}/explore/data/{_settings.explore()}{o}",
            "experiment": f"{host}/ml/experiments{o}",
            "genie": _settings_genie_link(host),
        },
    }


def _settings_genie_link(host: str) -> str:
    import os
    sid = os.environ.get("INV_GENIE_SPACE_ID", "").strip()
    return f"{host}/genie/rooms/{sid}{_org()}" if sid else ""


@app.get("/api/cases/{case_id}/trace")
def case_trace(case_id: str):
    """The real span tree for this case from the governed trace table (in-app ledger panel + immutability
    proof). Reads the actual spans the run produced — the count is real, never hardcoded."""
    if not _orch or not _settings:
        raise HTTPException(503, "starting")
    t = _settings.t
    tbl = _settings.trace_table("otel_spans")
    try:
        # attributes is a VARIANT — use the bracket accessor for dotted keys (backtick returns NULL).
        # These extra fields feed the Decision Graph tab's Inspector (real latency/timestamps/outcome).
        spans = _orch.sql(
            f'SELECT name, parent_span_id, span_id, '
            f'       CAST(attributes:["mlflow.spanType"] AS STRING) AS span_type, '
            f'       CAST(attributes:["decision.outcome"] AS STRING) AS decision_outcome, '
            f'       CAST(attributes:["decision.actor"] AS STRING) AS actor, '
            f'       CAST((end_time_unix_nano - start_time_unix_nano)/1e6 AS BIGINT) AS latency_ms, '
            f'       from_unixtime(start_time_unix_nano/1e9) AS started_at '
            f"FROM {tbl} ORDER BY start_time_unix_nano")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(409, f"trace not available yet: {exc}") from exc
    # immutability: who can UPDATE/DELETE the ledger (append-only proof)
    grants = []
    try:
        grants = _orch.sql(f"SHOW GRANTS ON TABLE {tbl}")
    except Exception:  # noqa: BLE001
        pass
    mutating = [g for g in grants if str(g.get("ActionType", g.get("privilege", ""))).upper()
                in ("MODIFY", "ALL_PRIVILEGES")]
    return {"table": tbl, "span_count": len(spans), "spans": spans,
            "mutating_grants": len(mutating), "append_only": len(mutating) == 0}


# ── Genie: in-app chat over the investigation ledger (proxied through the app SP) ─────────────────
class GenieAsk(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


def _genie_space() -> str:
    import os
    sid = os.environ.get("INV_GENIE_SPACE_ID", "").strip()
    if not sid:
        raise HTTPException(503, "Genie space not configured (INV_GENIE_SPACE_ID)")
    return sid


@app.get("/api/genie/config")
def genie_config():
    import os
    sid = os.environ.get("INV_GENIE_SPACE_ID", "").strip()
    host = _ws_host()
    return {"configured": bool(sid), "space_id": sid,
            "url": f"{host}/genie/rooms/{sid}{_org()}" if sid else "",
            "sample_questions": [
                "Which cases did the agent recommend file_sar on?",
                "What is the agent's recommendation mix across the queue?",
                "Which cases have an investigation risk of high?",
            ]}


@app.post("/api/genie/ask")
def genie_ask(body: GenieAsk):
    """Start a Genie conversation (proxied through the app SP). Returns ids to poll."""
    if not _ws:
        raise HTTPException(503, "starting")
    sid = _genie_space()
    try:
        r = _ws.api_client.do("POST", f"/api/2.0/genie/spaces/{sid}/start-conversation",
                              body={"content": body.content})
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, str(exc)) from exc
    conv = r.get("conversation_id") or (r.get("conversation") or {}).get("id")
    msg = r.get("message_id") or (r.get("message") or {}).get("id")
    return {"conversation_id": conv, "message_id": msg}


@app.get("/api/genie/conversations/{conversation_id}/messages/{message_id}")
def genie_poll(conversation_id: str, message_id: str):
    """Poll a Genie message; when COMPLETED, enrich a query attachment with its result rows."""
    if not _ws:
        raise HTTPException(503, "starting")
    sid = _genie_space()
    try:
        r = _ws.api_client.do("GET",
            f"/api/2.0/genie/spaces/{sid}/conversations/{conversation_id}/messages/{message_id}")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, str(exc)) from exc
    text, table = "", None
    for att in (r.get("attachments") or []):
        if att.get("text"):
            text = att["text"].get("content", "") if isinstance(att["text"], dict) else str(att["text"])
        aid = att.get("attachment_id") or att.get("id") or (att.get("query") or {}).get("id")
        if att.get("query") and aid and r.get("status") in ("COMPLETED", "EXECUTING_QUERY"):
            try:
                qr = _ws.api_client.do("GET",
                    f"/api/2.0/genie/spaces/{sid}/conversations/{conversation_id}/messages/{message_id}"
                    f"/attachments/{aid}/query-result")
                sr = (qr.get("statement_response") or {})
                cols = [c["name"] for c in ((sr.get("manifest") or {}).get("schema") or {}).get("columns", [])]
                data = ((sr.get("result") or {}).get("data_array")) or []
                table = {"columns": cols, "rows": data[:20],
                         "query": (att.get("query") or {}).get("query", "")}
            except Exception:  # noqa: BLE001
                pass
    return {"status": r.get("status"), "text": text, "table": table}


# ══════════ REPORTING MODULE (Scene 5) — namespaced under /api/reporting/* ══════════
class RepStepDecision(BaseModel):
    decision: str = Field(min_length=1, max_length=40)
    actor: str = Field(default="SAR Review Committee", max_length=120)


@app.get("/api/reporting/case")
def rep_case():
    if not _orch or not _rep_settings:
        raise HTTPException(503, "starting")
    rows = _orch.sql(f"SELECT case_id, case_type, customer_id, case_status "
                     f"FROM {_rep_settings.inv_t('cases')} WHERE case_id = :cid",
                     [{"name": "cid", "value": REP_CASE_ID, "type": "STRING"}])
    if not rows:
        raise HTTPException(404, "case not found")
    out = rows[0]
    out.update({"customer_name": "Walter H. White", "residual_risk": "3.64", "risk_band": "SEVERE",
                "business_day": 172})
    return out


@app.get("/api/reporting/approval")
def rep_approval_state():
    if not _approval:
        raise HTTPException(503, "starting")
    return _approval.state(REP_CASE_ID)


@app.post("/api/reporting/approval/step/{seq}")
async def rep_approval_step(seq: int, decision: RepStepDecision):
    if not _approval:
        raise HTTPException(503, "starting")
    st = _approval.state(REP_CASE_ID)
    step = next((s for s in st["steps"] if s["step_seq"] == seq), None)
    if not step:
        raise HTTPException(404, f"step {seq} not found")
    if step["step_state"] != "awaiting":
        raise HTTPException(409, f"step {seq} is {step['step_state']}, not awaiting")
    changed = _approval.record(REP_CASE_ID, seq, decision.decision, decision.actor)
    for c in changed:
        await REP_STORE.append(RepStepEvent(
            case_id=REP_CASE_ID, seq=c["seq"], step_state="complete", actor=c["actor"],
            decision=c["decision"], summary=f"{c['actor']} · {c['decision']}"))
    return {"status": "advanced", "changed": changed}


@app.get("/api/reporting/approval/events")
async def rep_approval_events(after: int = Query(default=0, ge=0)):
    async def stream():
        async for event in REP_STORE.stream(after=after):
            if event is None:
                yield ": keep-alive\n\n"
            else:
                yield f"id: {event.sequence}\nevent: step\ndata: {json.dumps(event.to_dict())}\n\n"
    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@app.post("/api/reporting/reset")
def rep_reset():
    if not _approval:
        raise HTTPException(503, "starting")
    _approval.reset(REP_CASE_ID)
    return {"status": "reset"}


@app.get("/api/reporting/sar")
def rep_sar():
    if not _orch or not _rep_settings:
        raise HTTPException(503, "starting")
    rows = _orch.sql(
        f"SELECT filing_institution, activity_from_day, activity_to_day, activity_category, "
        f"activity_subtype, total_suspicious_amount, ctr_count, ack_state, retention_years, "
        f"recordkeeping_ref FROM {_rep_settings.t('sar_filing')} WHERE case_id = :cid",
        [{"name": "cid", "value": REP_CASE_ID, "type": "STRING"}])
    if not rows:
        raise HTTPException(404, "SAR filing not seeded")
    facts = rows[0]
    for k in ("total_suspicious_amount", "ctr_count", "activity_from_day", "activity_to_day", "retention_years"):
        facts[k] = int(facts[k])
    return sar_form.render(facts)


@app.get("/api/reporting/share")
def rep_share_panel():
    if not _share:
        raise HTTPException(503, "starting")
    return _share.state()


@app.get("/api/reporting/share/proof")
def rep_share_proof():
    if not _share:
        raise HTTPException(503, "starting")
    return _share.proof()


@app.get("/api/reporting/backend")
def rep_backend_links():
    if not _rep_settings:
        raise HTTPException(503, "starting")
    host, o = _ws_host(), _org()
    return {"host": host, "links": {
        "approval_table": f"{host}/explore/data/{_rep_settings.explore('approval_steps')}{o}",
        "sar_filing": f"{host}/explore/data/{_rep_settings.explore('sar_filing')}{o}",
        "model_card": f"{host}/explore/data/{_rep_settings.explore('model_card')}{o}",
        "decision_trace": f"{host}/explore/data/{_rep_settings.explore_inv('demo_inv_otel_spans')}{o}",
        "share": f"{host}/explore/sharing/shares{o}",
        "schema": f"{host}/explore/data/{_rep_settings.explore()}{o}"}}


@app.get("/api/cases/{case_id}/events")
async def events_stream(case_id: str, after: int = Query(default=0, ge=0)):
    try:
        STORE.snapshot(case_id)
    except KeyError as exc:
        raise HTTPException(404, "case run not found") from exc

    async def stream():
        async for event in STORE.stream(case_id, after=after):
            if event is None:
                yield ": keep-alive\n\n"
            else:
                yield f"id: {event.sequence}\nevent: progress\ndata: {json.dumps(event.to_dict())}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})
