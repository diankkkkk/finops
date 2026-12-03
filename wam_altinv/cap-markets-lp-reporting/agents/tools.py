"""
tools.py -- the governed tools the four specialist agents call.

Every tool reads through the Phase 2 semantic layer (views + fn_* functions) and
writes an audit row. CLAUDE.md rule 3: the Capital Account Agent CALLS
fn_*/vw_lp_performance -- it never recomputes IRR/DPI/TVPI itself.

Each tool returns (payload, audit_events) so the caller records provenance
without the tool needing to know how audit is persisted.
"""
from __future__ import annotations

import json, os, subprocess, sys, time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

REPO = next((p for p in Path(__file__).resolve().parents
             if (p / "config" / "demo_config.py").exists()),
            Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(REPO))
from config.demo_config import CONFIG  # noqa: E402

PROFILE = os.environ.get("LPR_PROFILE", "DEFAULT")
# DATABRICKS_APP_NAME is set only inside a deployed app, where there is no CLI:
# the SDK auto-authenticates via the app service principal. Locally the CLI is
# the fallback. Same contract as app/server/sql_client.py.
IN_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sql_via_sdk(stmt: str) -> tuple[list[str], list[list]]:
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    r = w.statement_execution.execute_statement(
        warehouse_id=CONFIG.warehouse_id, statement=stmt, wait_timeout="50s")
    if r.status and r.status.state and r.status.state.value != "SUCCEEDED":
        raise RuntimeError(f"{r.status.state.value}: {r.status.error}")
    cols = [c.name for c in r.manifest.schema.columns] if r.manifest else []
    rows = [list(x) for x in (r.result.data_array or [])] if r.result else []
    return cols, rows


def _sql_via_cli(stmt: str) -> tuple[list[str], list[list]]:
    payload = json.dumps({"warehouse_id": CONFIG.warehouse_id, "statement": stmt,
                          "wait_timeout": "50s"})
    out = subprocess.check_output(
        ["databricks", "api", "post", "/api/2.0/sql/statements", "-p", PROFILE, "--json", payload],
        stderr=subprocess.STDOUT, timeout=300).decode()
    d = json.loads(out)
    st = d.get("status", {}).get("state")
    if st != "SUCCEEDED":
        raise RuntimeError(f"{st}: {str(d.get('status', {}).get('error', ''))[:250]}")
    cols = [c["name"] for c in d["manifest"]["schema"]["columns"]]
    return cols, (d.get("result", {}).get("data_array") or [])


def sql(stmt: str) -> tuple[list[str], list[list]]:
    if IN_APP:
        return _sql_via_sdk(stmt)           # must work; no CLI in the app runtime
    try:
        return _sql_via_sdk(stmt)
    except Exception:
        return _sql_via_cli(stmt)           # local fallback


def rows_as_dicts(cols, rows) -> list[dict]:
    return [dict(zip(cols, r)) for r in rows]


@dataclass
class AuditEvent:
    actor: str
    action: str
    object_ref: str
    occurred_at: str = field(default_factory=_now)
    model_version: str | None = None


# ------------------------------------------------------------- vector search
_VS_COLS = ["chunk_id", "account_id", "clause_ref", "chunk_text"]
# The endpoint is storage-optimized, which rejects server-side `filters_json`.
# So we over-fetch and filter to the LP in-process. This is stricter, not looser:
# the tool only ever RETURNS the requested LP's clauses, so P3-VS-INDEX's
# no-leakage guarantee holds regardless of what the ANN returns.
_VS_OVERFETCH = 200


def _vs_filter(rows: list[dict], account_id: str, k: int) -> list[dict]:
    return [r for r in rows if r.get("account_id") == account_id][:k]


def _vs_query_sdk(account_id: str, query: str, k: int) -> list[dict]:
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    r = w.vector_search_indexes.query_index(
        index_name=CONFIG.fq_vs_index, columns=_VS_COLS,
        query_text=query, num_results=_VS_OVERFETCH)
    cols = [c.name for c in r.manifest.columns] if r.manifest else []
    data = (r.result.data_array or []) if r.result else []
    return _vs_filter([dict(zip(cols, row)) for row in data], account_id, k)


def _vs_query_cli(account_id: str, query: str, k: int) -> list[dict]:
    # The typed `vector-search-indexes query-index` command mis-parses this
    # response, so go through the raw REST endpoint, which returns clean JSON.
    body = json.dumps({"columns": _VS_COLS, "query_text": query, "num_results": _VS_OVERFETCH})
    out = subprocess.check_output(
        ["databricks", "api", "post",
         f"/api/2.0/vector-search/indexes/{CONFIG.fq_vs_index}/query",
         "-p", PROFILE, "--json", body],
        stderr=subprocess.STDOUT, timeout=120).decode()
    d = json.loads(out)
    data = (d.get("result", {}) or {}).get("data_array") or []
    cols = [c["name"] for c in (d.get("manifest", {}) or {}).get("columns", [])]
    return _vs_filter([dict(zip(cols, r)) for r in data], account_id, k)


# ---------------------------------------------------------------- side letter
def retrieve_side_letter_clauses(account_id: str, query: str, k: int = 3) -> tuple[list[dict], list[AuditEvent]]:
    """Vector Search over side-letter clauses, SCOPED to one LP.

    The account_id filter is the governance point: an agent working LP02's report
    cannot retrieve LP05's terms. Falls back to a direct clause read if the index
    is still provisioning, so the demo never hard-fails on infra timing.
    """
    ev = [AuditEvent("side_letter_agent", "vector_search_query",
                     f"{CONFIG.vs_index}?account={account_id}", model_version=CONFIG.embedding_model)]
    try:
        hits = _vs_query_sdk(account_id, query, k)
        if hits:
            return hits, ev
    except Exception:
        try:
            hits = _vs_query_cli(account_id, query, k)
            if hits:
                return hits, ev
        except Exception:
            pass
    # Deterministic fallback: read the clause rows directly.
    cols, rows = sql(f"""SELECT chunk_id, account_id, clause_ref, chunk_text
                         FROM {CONFIG.table('side_letter_chunks')}
                         WHERE account_id = '{account_id}' AND clause_ref IN ('3.1','3.2','3.3')
                         ORDER BY clause_ref""")
    ev.append(AuditEvent("side_letter_agent", "clause_read_fallback",
                         CONFIG.table("side_letter_chunks")))
    return rows_as_dicts(cols, rows), ev


def extract_fee_terms(account_id: str) -> tuple[dict, list[AuditEvent]]:
    """Structured terms + the ambiguity flag that drives escalation."""
    cols, rows = sql(f"""SELECT account_id, mgmt_fee_basis, mgmt_fee_rate_pct, mfn_clause,
                                mfn_matched_rate_pct, entitled_rate_pct, charged_rate_pct,
                                carried_interest_pct, hurdle_rate_pct, catch_up_pct,
                                co_invest_rights, terms_ambiguous, review_required
                         FROM {CONFIG.table('lp_fee_terms')} WHERE account_id='{account_id}'""")
    d = rows_as_dicts(cols, rows)
    return (d[0] if d else {}), [AuditEvent("side_letter_agent", "term_extracted",
                                            CONFIG.table("lp_fee_terms"))]


# ---------------------------------------------------------------- capital account
def get_capital_account(account_id: str) -> tuple[dict, list[AuditEvent]]:
    """ILPA s3 roll + s9 metrics, straight from the governed view.

    Note what this does NOT do: recompute anything. The metrics come from
    vw_lp_capital_account, which computes them through fn_dpi/fn_rvpi/fn_tvpi.
    """
    cols, rows = sql(f"""SELECT * FROM {CONFIG.table('vw_lp_capital_account')}
                         WHERE account_id='{account_id}' AND period='{CONFIG.reporting_period}'""")
    d = rows_as_dicts(cols, rows)
    return (d[0] if d else {}), [
        AuditEvent("capital_account_agent", "uc_function_called", "fn_dpi/fn_rvpi/fn_tvpi"),
        AuditEvent("capital_account_agent", "table_read", CONFIG.table("vw_lp_capital_account")),
    ]


def get_cash_flows(account_id: str) -> tuple[dict, list[AuditEvent]]:
    cols, calls = sql(f"""SELECT call_date, call_type, amount_usd
                          FROM {CONFIG.table('lp_capital_calls')}
                          WHERE account_id='{account_id}' AND call_date <= DATE'{CONFIG.period_end}'
                          ORDER BY call_date""")
    ccols, dists = sql(f"""SELECT distribution_date, distribution_type, amount_usd
                           FROM {CONFIG.table('lp_distributions')}
                           WHERE account_id='{account_id}' AND distribution_date <= DATE'{CONFIG.period_end}'
                           ORDER BY distribution_date""")
    return ({"calls": rows_as_dicts(cols, calls),
             "distributions": rows_as_dicts(ccols, dists)},
            [AuditEvent("capital_account_agent", "table_read", CONFIG.table("lp_capital_calls")),
             AuditEvent("capital_account_agent", "table_read", CONFIG.table("lp_distributions"))])


# ---------------------------------------------------------------- format
def get_template(account_id: str) -> tuple[dict, list[AuditEvent]]:
    cols, rows = sql(f"""SELECT account_id, template, frequency, delivery_channel
                         FROM {CONFIG.table('lp_report_templates')} WHERE account_id='{account_id}'""")
    d = rows_as_dicts(cols, rows)
    tmpl = d[0] if d else {"template": "ILPA_v2.0"}
    return tmpl, [AuditEvent("format_agent", "template_applied", tmpl.get("template", "ILPA_v2.0"))]


def get_schedule_of_investments(fund_id: str) -> tuple[list[dict], list[AuditEvent]]:
    cols, rows = sql(f"""SELECT company_name, sector, security_type, entry_date,
                                cost_usd, fair_value_usd, realized_proceeds_usd,
                                ownership_pct, moic, status
                         FROM {CONFIG.table('vw_schedule_of_investments')}
                         WHERE fund_id='{fund_id}' ORDER BY fair_value_usd DESC""")
    return rows_as_dicts(cols, rows), [AuditEvent("format_agent", "table_read",
                                                  CONFIG.table("vw_schedule_of_investments"))]


# ---------------------------------------------------------------- regulatory
def get_regulatory_obligations(account_id: str) -> tuple[list[dict], list[AuditEvent]]:
    cols, rows = sql(f"""SELECT obligation, jurisdiction, status
                         FROM {CONFIG.table('lp_regulatory_obligations')}
                         WHERE account_id='{account_id}' ORDER BY obligation""")
    d = rows_as_dicts(cols, rows)
    ev = [AuditEvent("regulatory_agent", "disclosure_appended",
                     ",".join(x["obligation"] for x in d) or "none")]
    return d, ev


# ---------------------------------------------------------------- audit sink
def persist_audit(artifact_id: str, account_id: str, events: list[AuditEvent]) -> int:
    if not events:
        return 0
    # Idempotent: clear any prior rows for this artifact so re-running assembly
    # (or setup) never accumulates duplicate chain-of-custody events. A demo that
    # shows 22 events for one report because it was assembled twice looks broken.
    sql(f"DELETE FROM {CONFIG.table('audit_chain_of_custody')} WHERE artifact_id = '{artifact_id}'")
    vals = []
    for i, e in enumerate(events, 1):
        mv = "NULL" if not e.model_version else "'" + e.model_version.replace("'", "''") + "'"
        vals.append(
            f"('EV-{artifact_id}-{i:03d}', '{artifact_id}', '{account_id}', "
            f"'{e.actor}', '{e.action}', '{e.object_ref.replace(chr(39), chr(39)*2)}', "
            f"TIMESTAMP'{e.occurred_at.replace('T', ' ').replace('+00:00','')}', {mv})")
    sql(f"""INSERT INTO {CONFIG.table('audit_chain_of_custody')}
            (event_id, artifact_id, account_id, actor, action, object_ref, occurred_at, model_version)
            VALUES {', '.join(vals)}""")
    return len(events)
