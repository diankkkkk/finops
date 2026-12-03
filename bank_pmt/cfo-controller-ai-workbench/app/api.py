"""FastAPI backend for the RWA Reconciliation Dashboard.

Architecture:
  - Unity Catalog (acme_rwa_catalog.rwa.*): immutable facts
      * gl_positions, risk_positions
      * reconciliation_breaks, reconciliation_break_trend
  - Lakebase (Postgres): mutable workflow state + maker-checker FSM
      * break_current_state: current phase + metadata per break
      * break_transitions: append-only transition history
      * comments: free-form discussion
"""
from __future__ import annotations

import json
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import psycopg
from psycopg.rows import dict_row

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("rwa")

# ---------- Config ----------
UC_CATALOG = os.environ.get("UC_CATALOG", "acme_rwa_catalog")
UC_SCHEMA = os.environ.get("UC_SCHEMA", "rwa")
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "baaa70b3a1760612")
PG_HOST = os.environ.get("PGHOST")  # If unset, looked up from Lakebase instance below
PG_DATABASE = os.environ.get("PGDATABASE", "databricks_postgres")
PG_USER = os.environ.get("PGUSER") or os.environ.get("DATABRICKS_CLIENT_ID")
PG_INSTANCE_NAME = os.environ.get("PG_INSTANCE_NAME", "rwa-recon-lakebase")
PG_SCHEMA = os.environ.get("PG_SCHEMA", "rwa_recon")
APPROVER_THRESHOLD_GBP = float(os.environ.get("APPROVER_THRESHOLD_GBP", "50000000"))
DIST_DIR = Path(__file__).resolve().parent / "dist"

# ---------- Databricks SDK clients ----------
_wsclient: WorkspaceClient | None = None
_pg_token_cache = {"token": None, "expires_at": 0.0}


def ws() -> WorkspaceClient:
    global _wsclient
    if _wsclient is None:
        _wsclient = WorkspaceClient()
    return _wsclient


def pg_host() -> str:
    """Resolve the Lakebase Postgres host: env override -> SDK lookup of instance read endpoint."""
    global PG_HOST
    if PG_HOST:
        return PG_HOST
    try:
        inst = ws().database.get_database_instance(name=PG_INSTANCE_NAME)
        # SDK returns read_write_dns for primary endpoint
        host = getattr(inst, "read_write_dns", None) or getattr(inst, "read_only_dns", None)
        if not host:
            raise RuntimeError(f"Lakebase instance '{PG_INSTANCE_NAME}' has no read endpoint")
        PG_HOST = host
        return host
    except Exception as e:
        raise HTTPException(500,
            f"Cannot resolve Postgres host for Lakebase instance '{PG_INSTANCE_NAME}': {e}. "
            f"Set PGHOST env var or provision the Lakebase instance.")


def pg_password() -> str:
    now = time.time()
    if _pg_token_cache["token"] and _pg_token_cache["expires_at"] - now > 60:
        return _pg_token_cache["token"]
    cred = ws().database.generate_database_credential(
        request_id=f"rwa-recon-{int(now)}",
        instance_names=[PG_INSTANCE_NAME],
    )
    token = cred.token
    _pg_token_cache["token"] = token
    _pg_token_cache["expires_at"] = now + 45 * 60
    return token


def pg_conn() -> psycopg.Connection:
    return psycopg.connect(
        host=pg_host(), dbname=PG_DATABASE, user=PG_USER, password=pg_password(),
        sslmode="require", row_factory=dict_row, autocommit=True,
    )


# ---------- UC query (SDK Statement Execution) ----------
def uc_query(sql: str, params: dict | None = None) -> list[dict]:
    if params:
        for k, v in params.items():
            sql = sql.replace(f"%({k})s", "'" + str(v).replace("'", "''") + "'" if isinstance(v, str) else str(v))
    resp = ws().statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID, statement=sql,
        catalog=UC_CATALOG, schema=UC_SCHEMA, wait_timeout="30s",
    )
    sid = resp.statement_id
    while resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(1)
        resp = ws().statement_execution.get_statement(sid)
    if resp.status.state != StatementState.SUCCEEDED:
        err = getattr(resp.status.error, "message", str(resp.status))
        raise HTTPException(500, f"UC query failed: {err}")
    schema = resp.manifest.schema
    cols = [c.name for c in schema.columns] if schema else []
    data = (resp.result.data_array if resp.result else None) or []

    def tname(c):
        n = getattr(c, "type_name", None)
        return getattr(n, "value", None) or getattr(n, "name", None) or str(n)

    int_types = {"INT", "LONG", "SHORT", "BYTE", "BIGINT", "SMALLINT", "TINYINT"}
    float_types = {"DOUBLE", "FLOAT", "DECIMAL", "REAL"}
    bool_types = {"BOOLEAN", "BOOL"}

    out = []
    for row in data:
        d = dict(zip(cols, row))
        for c in schema.columns:
            v = d.get(c.name)
            if v is None or not isinstance(v, str):
                continue
            t = tname(c)
            try:
                if t in int_types:
                    d[c.name] = int(v)
                elif t in float_types:
                    d[c.name] = float(v)
                elif t in bool_types:
                    d[c.name] = v.lower() == "true"
            except (ValueError, TypeError):
                pass
        out.append(d)
    return out


# ---------- Lakebase migrations ----------
MIGRATION_SQL = f"""
CREATE SCHEMA IF NOT EXISTS {PG_SCHEMA};

CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.break_current_state (
    break_id                TEXT PRIMARY KEY,
    state                   TEXT NOT NULL,
    assignee                TEXT,
    reviewer                TEXT,
    approver                TEXT,
    target_resolution_date  DATE,
    hold_reason             TEXT,
    unblock_date            DATE,
    root_cause              TEXT,
    proposed_action         TEXT,
    expected_rwa_change_gbp DOUBLE PRECISION,
    external_ticket_ref     TEXT,
    rwa_released_gbp        DOUBLE PRECISION,
    closure_note            TEXT,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_by              TEXT
);

CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.break_transitions (
    id         BIGSERIAL PRIMARY KEY,
    break_id   TEXT NOT NULL,
    from_state TEXT,
    to_state   TEXT NOT NULL,
    action     TEXT NOT NULL,
    actor      TEXT NOT NULL,
    ts         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    payload    JSONB
);
CREATE INDEX IF NOT EXISTS idx_transitions_break ON {PG_SCHEMA}.break_transitions(break_id, ts DESC);

CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.comments (
    id       BIGSERIAL PRIMARY KEY,
    break_id TEXT NOT NULL,
    ts       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    author   TEXT NOT NULL,
    body     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_comments_break ON {PG_SCHEMA}.comments(break_id, ts DESC);

-- Users + DoA (Delegation of Authority) matrix. Source of truth for who can
-- act on a break and what their approval ceiling is. Replaces the static
-- ACTOR_ROLES / ACTION_ROLES maps that used to live in code.
CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.users (
    email               TEXT PRIMARY KEY,
    display_name        TEXT NOT NULL,
    role                TEXT NOT NULL,         -- analyst / lead
    team                TEXT,
    approval_limit_gbp  DOUBLE PRECISION,      -- retained column; NULL = unlimited (leads have no cap)
    active              BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_name ON {PG_SCHEMA}.users(display_name);

CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.role_permissions (
    role    TEXT NOT NULL,
    action  TEXT NOT NULL,
    PRIMARY KEY (role, action)
);

-- AI-suggested reconciliation proposals
CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.ai_proposals (
    id                        BIGSERIAL PRIMARY KEY,
    break_id                  TEXT NOT NULL,
    model                     TEXT NOT NULL,
    proposed_action           TEXT NOT NULL,
    expected_rwa_recovery_gbp DOUBLE PRECISION,
    confidence                DOUBLE PRECISION,
    reasoning                 TEXT,
    regulatory_reference      TEXT,
    similar_breaks_count      INT,
    status                    TEXT NOT NULL DEFAULT 'pending',  -- pending/accepted/rejected
    created_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at                TIMESTAMPTZ,
    decided_by                TEXT,
    latency_ms                INT,
    prompt_tokens             INT,
    completion_tokens         INT
);
CREATE INDEX IF NOT EXISTS idx_ai_proposals_break ON {PG_SCHEMA}.ai_proposals(break_id, created_at DESC);

-- Persist the live retrieval context so the proposal renders the same full
-- "Grounded on" + matched-examples view on first load as on regenerate.
ALTER TABLE {PG_SCHEMA}.ai_proposals ADD COLUMN IF NOT EXISTS matched_examples JSONB;
ALTER TABLE {PG_SCHEMA}.ai_proposals ADD COLUMN IF NOT EXISTS retrieval        JSONB;

-- Resolution routing: a proposed fix is either a source-data correction
-- (realign Risk to golden, executed via Fix-at-source) OR an external
-- remediation handed to another team (e.g. Data Engineering upstream feed fix,
-- manual journal). External resolutions close WITHOUT a source write.
ALTER TABLE {PG_SCHEMA}.break_current_state ADD COLUMN IF NOT EXISTS resolution_type TEXT;   -- 'data_fix' | 'external'
ALTER TABLE {PG_SCHEMA}.break_current_state ADD COLUMN IF NOT EXISTS owner_team      TEXT;   -- team owning an external remediation
ALTER TABLE {PG_SCHEMA}.break_current_state ADD COLUMN IF NOT EXISTS resolution_note TEXT;   -- rationale for the chosen resolution

-- AI advisor recommendations to the human approver
CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.ai_advice_log (
    id                BIGSERIAL PRIMARY KEY,
    break_id          TEXT NOT NULL,
    proposed_action   TEXT,
    recommendation    TEXT NOT NULL,  -- approve / hold / reject
    confidence        DOUBLE PRECISION,
    reasoning         TEXT,
    risks             TEXT,
    similar_resolved  INT,
    model             TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    latency_ms        INT
);
CREATE INDEX IF NOT EXISTS idx_ai_advice_break ON {PG_SCHEMA}.ai_advice_log(break_id, created_at DESC);

-- Excel upload provenance (one row per uploaded file batch)
CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.excel_uploads (
    batch_id     TEXT PRIMARY KEY,
    file_name    TEXT NOT NULL,
    feed_type    TEXT NOT NULL,  -- gl / risk / collateral / lei_master / unknown
    row_count    INT NOT NULL,
    column_count INT NOT NULL,
    uploaded_by  TEXT NOT NULL,
    uploaded_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status       TEXT NOT NULL DEFAULT 'parsed',   -- parsed / committed / failed
    committed_at TIMESTAMPTZ,
    target_table        TEXT,
    related_break_ids   TEXT[],
    issues       JSONB,
    sample_rows  JSONB,
    full_rows    JSONB
);

-- Detection job runs (audit + history of the "nightly" detection)
CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.detection_runs (
    run_id              TEXT PRIMARY KEY,
    started_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at         TIMESTAMPTZ,
    status              TEXT NOT NULL DEFAULT 'running', -- running / succeeded / failed
    breaks_detected     INT,
    breaks_new          INT,
    breaks_resolved     INT,
    total_rwa_excess_gbp DOUBLE PRECISION,
    triggered_by        TEXT,
    error               TEXT,
    latency_ms          INT
);
CREATE INDEX IF NOT EXISTS idx_detection_runs_started ON {PG_SCHEMA}.detection_runs(started_at DESC);
"""


def run_migrations():
    log.info("Running Lakebase migrations...")
    try:
        with pg_conn() as conn, conn.cursor() as cur:
            cur.execute(MIGRATION_SQL)
        seed_users_and_permissions()
        _refresh_caches(force=True)
    except Exception as e:
        log.exception("Migration failed: %s", e)
        raise
    log.info("Migrations complete.")


# ---------- Finite-State Machine ----------
STATES = {
    "Open", "Investigating", "On Hold", "Resolution Proposed",
    "Approved", "Applied", "Verified", "Closed",
    "Escalated", "False Positive",
    "Auto-Resolved (Data Corrected)",
}
TERMINAL_STATES = {"Closed", "False Positive", "Auto-Resolved (Data Corrected)"}

# (from_state, action) -> to_state
FSM: dict[tuple[str, str], str] = {
    ("Open", "triage"):                   "Investigating",
    ("Investigating", "hold"):            "On Hold",
    ("Investigating", "propose"):         "Resolution Proposed",
    ("Investigating", "escalate"):        "Escalated",
    ("Investigating", "false_positive"):  "False Positive",
    ("On Hold", "unhold"):                "Investigating",
    ("On Hold", "escalate"):              "Escalated",
    ("Resolution Proposed", "approve"):   "Approved",
    ("Resolution Proposed", "reject"):    "Investigating",
    ("Resolution Proposed", "escalate"):  "Escalated",
    ("Approved", "apply"):                "Applied",
    # External-remediation resolutions (owned by another team, no source write):
    # hand off to a NON-terminal holding state. Capital stays trapped until the
    # external team confirms the fix — closing at hand-off would free capital
    # prematurely. Close only once remediation is confirmed complete.
    ("Approved", "handoff"):              "Pending External Remediation",
    ("Pending External Remediation", "close"):     "Closed",
    ("Pending External Remediation", "reassign"):  "Investigating",
    ("Applied", "verify"):                "Verified",
    ("Verified", "close"):                "Closed",
    ("Escalated", "reassign"):            "Investigating",
    # Reopen from terminal is not allowed; keep clean lifecycle.
}


# ---------- Role-based action authorisation ----------
# Source of truth is Lakebase: rwa_recon.users + rwa_recon.role_permissions.
# We seed them on first start, then cache reads for a few seconds to avoid
# hammering Postgres on every transition.

# Two generic personas only:
#   • analyst — works breaks: triage, investigate, propose the fix (AI-assisted)
#   • lead    — Lead Controller: everything, incl. approve/apply/verify/close.
# Maker-checker is still enforced (approver must differ from the proposer/assignee),
# but there are no £ approval tiers — the Lead Controller signs off on any size.
EXPECTED_ROLES = {"analyst", "lead"}

# Two Lead Controllers so maker-checker always has a valid approver (the approver
# must differ from whoever worked the break — with a single lead that deadlocks).
SEED_USERS: list[dict] = [
    {"name": "S. Chen",    "role": "analyst", "team": "Finance Analyst",       "approval_limit_gbp": None},
    {"name": "L. Brennan", "role": "lead",    "team": "Lead Controller",       "approval_limit_gbp": None},
    {"name": "T. Okonkwo", "role": "lead",    "team": "Lead Controller",       "approval_limit_gbp": None},
]

SEED_PERMISSIONS: list[tuple[str, str]] = [
    # analyst — works the break up to proposing a fix; can record the external hand-off
    ("analyst", "triage"), ("analyst", "hold"), ("analyst", "unhold"),
    ("analyst", "propose"), ("analyst", "apply"), ("analyst", "escalate"),
    ("analyst", "handoff"),
    # lead controller — every action (approve/apply/verify/close/handoff/etc.)
    *(("lead", a) for a in ("triage", "hold", "unhold", "propose", "apply",
                            "escalate", "reassign", "approve", "reject",
                            "verify", "close", "false_positive", "handoff")),
]


def _email_from_name(name: str) -> str:
    """S. Chen -> s.chen@acmebank.example  (demo identities only)."""
    return name.replace(" ", "").replace(".", ".").lower().replace("..", ".") + "@acmebank.example"


def seed_users_and_permissions():
    """Populate users + role_permissions. Re-seeds when the stored roles don't
    match the current persona model (so redeploys that change the personas take
    effect instead of being skipped because the tables are non-empty)."""
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT display_name, role, team FROM {PG_SCHEMA}.users")
        stored = cur.fetchall()
        stored_roles = {r["role"] for r in stored}
        stored_names = {r["display_name"] for r in stored}
        stored_by_name = {r["display_name"]: r for r in stored}
        expected_names = {u["name"] for u in SEED_USERS}
        # Detect drift in an existing persona's role/team (e.g. a designation
        # change) so an edit to SEED_USERS re-applies instead of being skipped.
        persona_drift = any(
            u["name"] in stored_by_name and (
                stored_by_name[u["name"]]["role"] != u["role"]
                or (stored_by_name[u["name"]].get("team") or None) != (u["team"] or None)
            )
            for u in SEED_USERS
        )
        # Also compare the stored PERMISSION set — so adding a new action (e.g.
        # 'handoff') triggers a re-seed even when roles/users are unchanged.
        cur.execute(f"SELECT role, action FROM {PG_SCHEMA}.role_permissions")
        stored_perms = {(r["role"], r["action"]) for r in cur.fetchall()}
        expected_perms = set(SEED_PERMISSIONS)
        # Re-seed if: empty, OR a stored role is outside the model (legacy tiers),
        # OR the seeded user set doesn't fully match (e.g. we added a 2nd lead),
        # OR the expected permissions aren't all present (e.g. new action added).
        needs_reseed = (
            not stored_roles
            or not stored_roles.issubset(EXPECTED_ROLES)
            or not expected_names.issubset(stored_names)
            or not expected_perms.issubset(stored_perms)
            or persona_drift
        )
        if needs_reseed:
            log.info("Re-seeding personas (stored %s → %s)", stored_names or stored_roles, expected_names)
            cur.execute(f"DELETE FROM {PG_SCHEMA}.role_permissions")
            # Remove any users no longer in the model (legacy personas), keep FKs clean.
            cur.execute(f"DELETE FROM {PG_SCHEMA}.users WHERE display_name <> ALL(%s)", (list(expected_names),))
            for u in SEED_USERS:
                cur.execute(
                    f"INSERT INTO {PG_SCHEMA}.users "
                    f"(email, display_name, role, team, approval_limit_gbp, active) "
                    f"VALUES (%s,%s,%s,%s,%s,TRUE) ON CONFLICT (email) DO UPDATE SET "
                    f"role=EXCLUDED.role, team=EXCLUDED.team, approval_limit_gbp=EXCLUDED.approval_limit_gbp, active=TRUE",
                    (_email_from_name(u["name"]), u["name"], u["role"], u["team"], u["approval_limit_gbp"]),
                )
            for role, action in SEED_PERMISSIONS:
                cur.execute(
                    f"INSERT INTO {PG_SCHEMA}.role_permissions (role, action) "
                    f"VALUES (%s,%s) ON CONFLICT DO NOTHING",
                    (role, action),
                )
            log.info("Seeded %d users, %d permissions", len(SEED_USERS), len(SEED_PERMISSIONS))


# In-memory cache (60 s) so every transition isn't a fresh DB hit.
_users_cache: dict = {"ts": 0.0, "by_name": {}, "by_email": {}}
_perms_cache: dict = {"ts": 0.0, "by_role": {}}


def _refresh_caches(force: bool = False):
    now = time.time()
    if not force and now - _users_cache["ts"] < 60 and _users_cache["by_name"]:
        return
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"SELECT email, display_name, role, team, approval_limit_gbp, active "
            f"FROM {PG_SCHEMA}.users WHERE active = TRUE"
        )
        users = cur.fetchall()
        cur.execute(f"SELECT role, action FROM {PG_SCHEMA}.role_permissions")
        perms_rows = cur.fetchall()
    _users_cache["by_name"]  = {u["display_name"]: u for u in users}
    _users_cache["by_email"] = {u["email"]: u for u in users}
    _users_cache["ts"]       = now
    by_role: dict[str, set[str]] = {}
    for r in perms_rows:
        by_role.setdefault(r["role"], set()).add(r["action"])
    _perms_cache["by_role"] = by_role
    _perms_cache["ts"]      = now


def get_actor(name_or_email: str) -> dict | None:
    _refresh_caches()
    return _users_cache["by_name"].get(name_or_email) or _users_cache["by_email"].get(name_or_email)


def actor_role(name_or_email: str) -> str | None:
    u = get_actor(name_or_email)
    return u["role"] if u else None


def role_allowed(role: str, action: str) -> bool:
    _refresh_caches()
    return action in _perms_cache["by_role"].get(role, set())


def approval_limit(name_or_email: str) -> float | None:
    """Returns the user's approval ceiling in GBP, or None if unlimited."""
    u = get_actor(name_or_email)
    return None if u is None else u.get("approval_limit_gbp")


# ---------- Models ----------
class TransitionRequest(BaseModel):
    action: str
    actor: str
    # Action-specific payload fields (all optional; validated per action below)
    assignee: str | None = None
    severity: str | None = None
    target_resolution_date: str | None = None
    hold_reason: str | None = None
    unblock_date: str | None = None
    root_cause: str | None = None
    proposed_action: str | None = None
    expected_rwa_change_gbp: float | None = None
    resolution_type: str | None = None   # 'data_fix' | 'external'
    owner_team: str | None = None        # team owning an external remediation
    resolution_note: str | None = None   # rationale for the resolution
    reviewer: str | None = None
    approver: str | None = None
    rationale: str | None = None
    rejection_reason: str | None = None
    external_ticket_ref: str | None = None
    rwa_released_gbp: float | None = None
    closure_note: str | None = None
    lessons_learned: str | None = None
    reason: str | None = None
    justification: str | None = None


class CommentCreate(BaseModel):
    author: str
    body: str


# ---------- Helpers ----------
def _require(body: TransitionRequest, fields: list[str]):
    missing = [f for f in fields if getattr(body, f, None) in (None, "")]
    if missing:
        raise HTTPException(400, f"Missing required fields: {missing}")


def _fetch_break_fact(break_id: str) -> dict:
    """Fetch the full break record. Used by FSM validation (which only needs a few fields)
    AND by AI endpoints (which need everything). Cheap enough to always SELECT *."""
    rows = uc_query(
        f"SELECT * FROM {UC_CATALOG}.{UC_SCHEMA}.reconciliation_breaks WHERE break_id = %(id)s",
        {"id": break_id},
    )
    if not rows:
        raise HTTPException(404, f"break {break_id} not found")
    return rows[0]


def _get_current_state(cur, break_id: str) -> dict | None:
    cur.execute(
        f"SELECT * FROM {PG_SCHEMA}.break_current_state WHERE break_id = %s",
        (break_id,),
    )
    return cur.fetchone()


def _upsert_state(cur, break_id: str, state: str, actor: str, _clear: set | None = None, **fields):
    # Upsert with dynamic column list so different transitions can set different subsets.
    # `_clear` names columns to force to NULL even when the value passed is None
    # (normal None values are skipped so a transition only touches what it sets).
    allowed = {
        "assignee", "reviewer", "approver",
        "target_resolution_date", "hold_reason", "unblock_date",
        "root_cause", "proposed_action", "expected_rwa_change_gbp",
        "external_ticket_ref", "rwa_released_gbp", "closure_note",
        "resolution_type", "owner_team", "resolution_note",
    }
    _clear = _clear or set()
    cols = ["break_id", "state", "updated_by"]
    vals = [break_id, state, actor]
    for k, v in fields.items():
        if k in allowed and (v is not None or k in _clear):
            cols.append(k)
            vals.append(v)
    placeholders = ",".join(["%s"] * len(cols))
    set_clause = ",".join(f"{c}=EXCLUDED.{c}" for c in cols if c != "break_id")
    cur.execute(
        f"INSERT INTO {PG_SCHEMA}.break_current_state ({','.join(cols)}, updated_at) "
        f"VALUES ({placeholders}, NOW()) "
        f"ON CONFLICT (break_id) DO UPDATE SET {set_clause}, updated_at=NOW()",
        vals,
    )


def _record_transition(cur, break_id: str, from_state: str | None, to_state: str, action: str, actor: str, payload: dict):
    cur.execute(
        f"INSERT INTO {PG_SCHEMA}.break_transitions "
        f"(break_id, from_state, to_state, action, actor, payload) "
        f"VALUES (%s, %s, %s, %s, %s, %s::jsonb)",
        (break_id, from_state, to_state, action, actor, json.dumps(payload)),
    )


# ---------- Lifespan ----------
@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        run_migrations()
    except Exception as e:
        log.exception("Migration on startup failed: %s", e)
    yield


app = FastAPI(title="RWA Reconciliation API", lifespan=lifespan)

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-cfo-controller-ai-workbench", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    log.warning("dbdemos tracker not enabled: %s", e)


# ---------- Data composition ----------
def fetch_breaks() -> list[dict]:
    rows = uc_query(
        f"SELECT * FROM {UC_CATALOG}.{UC_SCHEMA}.reconciliation_breaks ORDER BY rwa_excess DESC"
    )
    for r in rows:
        at = r.get("audit_trail_json")
        if isinstance(at, str):
            try:
                r["audit_trail"] = json.loads(at)
            except Exception:
                r["audit_trail"] = []
        else:
            r["audit_trail"] = []
        r.pop("audit_trail_json", None)
    return rows


def merge_live_state(breaks: list[dict]) -> list[dict]:
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT * FROM {PG_SCHEMA}.break_current_state")
        state_map = {r["break_id"]: r for r in cur.fetchall()}
        cur.execute(
            f"SELECT break_id, from_state, to_state, action, actor, ts, payload "
            f"FROM {PG_SCHEMA}.break_transitions ORDER BY ts ASC"
        )
        trans_map: dict[str, list] = {}
        for r in cur.fetchall():
            trans_map.setdefault(r["break_id"], []).append({
                "ts": r["ts"].isoformat() if hasattr(r["ts"], "isoformat") else str(r["ts"]),
                "from_state": r["from_state"],
                "to_state": r["to_state"],
                "action": r["action"],
                "actor": r["actor"],
                "payload": r.get("payload"),
            })

    for b in breaks:
        bid = b["break_id"]
        live = state_map.get(bid)
        if live:
            b["state"] = live["state"]
            b["assignee"] = live.get("assignee")
            b["reviewer"] = live.get("reviewer")
            b["approver"] = live.get("approver")
            b["target_resolution_date"] = _iso(live.get("target_resolution_date"))
            b["hold_reason"] = live.get("hold_reason")
            b["unblock_date"] = _iso(live.get("unblock_date"))
            b["root_cause"] = live.get("root_cause")
            b["proposed_action"] = live.get("proposed_action")
            b["expected_rwa_change_gbp"] = live.get("expected_rwa_change_gbp")
            b["external_ticket_ref"] = live.get("external_ticket_ref")
            b["rwa_released_gbp"] = live.get("rwa_released_gbp")
            b["closure_note"] = live.get("closure_note")
            b["resolution_type"] = live.get("resolution_type")
            b["owner_team"] = live.get("owner_team")
            b["resolution_note"] = live.get("resolution_note")
        else:
            # Map UC default_status to new state taxonomy for presentation
            ds = b.get("default_status", "Open")
            b["state"] = {
                "Open": "Open",
                "Under Investigation": "Investigating",
                "Escalated": "Escalated",
                "Resolved": "Closed",
            }.get(ds, "Open")
            b["assignee"] = b.get("default_assignee")
        b.pop("default_status", None)
        b.pop("default_assignee", None)
        # Keep legacy `status` field for any old consumers
        b["status"] = b["state"]
        # Attach live transitions on top of the synthetic audit trail
        live_events = trans_map.get(bid, [])
        b["transitions"] = live_events
    return breaks


def _iso(dt):
    if dt is None:
        return None
    if hasattr(dt, "isoformat"):
        return dt.isoformat()
    return str(dt)


# ---------- Routes ----------
@app.get("/api/health")
def health():
    return {"ok": True, "ts": datetime.now(timezone.utc).isoformat()}


@app.get("/api/capital")
def capital():
    return {
        "cet1_capital_gbp": 41_200_000_000,
        "rwa_baseline_clean_gbp": 284_000_000_000,
        "total_exposure_gbp": 720_000_000_000,
        "cet1_target_ratio": 0.145,
        "cet1_regulatory_minimum": 0.11,
        "approver_threshold_gbp": APPROVER_THRESHOLD_GBP,
    }


@app.get("/api/trend")
def trend():
    return uc_query(
        f"SELECT * FROM {UC_CATALOG}.{UC_SCHEMA}.reconciliation_break_trend ORDER BY "
        f"CASE month WHEN 'Nov 2025' THEN 1 WHEN 'Dec 2025' THEN 2 WHEN 'Jan 2026' THEN 3 "
        f"WHEN 'Feb 2026' THEN 4 WHEN 'Mar 2026' THEN 5 WHEN 'Apr 2026' THEN 6 ELSE 99 END"
    )


@app.get("/api/positions")
def positions():
    gl = uc_query(f"SELECT * FROM {UC_CATALOG}.{UC_SCHEMA}.gl_positions")
    risk = uc_query(f"SELECT * FROM {UC_CATALOG}.{UC_SCHEMA}.risk_positions")
    return {"gl": gl, "risk": risk}


@app.get("/api/breaks")
def breaks():
    rows = fetch_breaks()
    return merge_live_state(rows)


@app.get("/api/breaks/{break_id}")
def break_detail(break_id: str):
    rows = uc_query(
        f"SELECT * FROM {UC_CATALOG}.{UC_SCHEMA}.reconciliation_breaks WHERE break_id = %(id)s",
        {"id": break_id},
    )
    if not rows:
        raise HTTPException(404, f"break {break_id} not found")
    for r in rows:
        at = r.get("audit_trail_json")
        r["audit_trail"] = json.loads(at) if isinstance(at, str) else []
        r.pop("audit_trail_json", None)
    return merge_live_state(rows)[0]


@app.get("/api/breaks/{break_id}/transitions")
def list_transitions(break_id: str):
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"SELECT id, break_id, from_state, to_state, action, actor, ts, payload "
            f"FROM {PG_SCHEMA}.break_transitions WHERE break_id = %s ORDER BY ts ASC",
            (break_id,),
        )
        rows = cur.fetchall()
    for r in rows:
        r["ts"] = r["ts"].isoformat() if hasattr(r["ts"], "isoformat") else str(r["ts"])
    return rows


@app.post("/api/breaks/{break_id}/transition")
def transition(break_id: str, body: TransitionRequest):
    fact = _fetch_break_fact(break_id)
    rwa_excess = float(fact.get("rwa_excess") or 0)

    action = body.action
    actor = body.actor

    # Role-based authorisation — source of truth is Lakebase rwa_recon.users
    # and rwa_recon.role_permissions. Cached for 60 s.
    actor_record = get_actor(actor)
    if actor_record is None:
        raise HTTPException(403, f"Unknown actor {actor!r}; not in rwa_recon.users.")
    role = actor_record["role"]
    if not role_allowed(role, action):
        allowed = sorted(_perms_cache["by_role"].get(role, set()))
        raise HTTPException(
            403,
            f"{actor} ({role}) is not allowed to perform '{action}'. "
            f"Actions permitted for this role: {allowed}.",
        )

    with pg_conn() as conn, conn.cursor() as cur:
        current = _get_current_state(cur, break_id)
        # Initialize from UC default if not yet tracked
        if current is None:
            default_state = {
                "Open": "Open",
                "Under Investigation": "Investigating",
                "Escalated": "Escalated",
                "Resolved": "Closed",
            }.get(fact.get("default_status", "Open"), "Open")
            from_state = default_state
            cur_assignee = None
            cur_reviewer = None
        else:
            from_state = current["state"]
            cur_assignee = current.get("assignee")
            cur_reviewer = current.get("reviewer")

        if from_state in TERMINAL_STATES:
            raise HTTPException(400, f"break is in terminal state {from_state}; no further transitions")

        if (from_state, action) not in FSM:
            raise HTTPException(
                400,
                f"action '{action}' is not valid from state '{from_state}'. "
                f"Allowed actions: {sorted([a for (s, a) in FSM if s == from_state])}",
            )

        to_state = FSM[(from_state, action)]
        payload: dict[str, Any] = {}
        patch: dict[str, Any] = {}
        clear_cols: set[str] = set()   # columns to force to NULL (see _upsert_state)

        if action == "triage":
            _require(body, ["assignee"])
            patch["assignee"] = body.assignee
            payload["assignee"] = body.assignee
            if body.target_resolution_date:
                patch["target_resolution_date"] = body.target_resolution_date
                payload["target_resolution_date"] = body.target_resolution_date
            if body.severity:
                payload["severity_confirmed"] = body.severity
        elif action == "hold":
            _require(body, ["hold_reason"])
            patch["hold_reason"] = body.hold_reason
            patch["unblock_date"] = body.unblock_date
            payload["hold_reason"] = body.hold_reason
            payload["unblock_date"] = body.unblock_date
        elif action == "unhold":
            patch["hold_reason"] = None
            patch["unblock_date"] = None
        elif action == "propose":
            _require(body, ["root_cause", "proposed_action"])
            # Resolution routing: 'data_fix' (realign Risk to golden via
            # Fix-at-source) or 'external' (handed to another team, e.g. Data
            # Engineering — closes without a source write). Default data_fix for
            # back-compat with existing proposals.
            rtype = (body.resolution_type or "data_fix").lower()
            if rtype not in ("data_fix", "external"):
                raise HTTPException(400, "resolution_type must be 'data_fix' or 'external'")
            if rtype == "external":
                _require(body, ["owner_team"])
            patch["root_cause"] = body.root_cause
            patch["proposed_action"] = body.proposed_action
            patch["expected_rwa_change_gbp"] = body.expected_rwa_change_gbp or rwa_excess
            patch["resolution_type"] = rtype
            patch["owner_team"] = body.owner_team if rtype == "external" else None
            patch["resolution_note"] = body.resolution_note
            payload.update({
                "root_cause": body.root_cause,
                "proposed_action": body.proposed_action,
                "expected_rwa_change_gbp": patch["expected_rwa_change_gbp"],
                "resolution_type": rtype,
                "owner_team": patch["owner_team"],
                "resolution_note": body.resolution_note,
            })
        elif action == "approve":
            # Maker-checker: a Lead Controller signs off, and must be a
            # different person from whoever worked/proposed the break. No £
            # approval tiers — the Lead Controller approves any size.
            _require(body, ["reviewer", "rationale"])
            if body.reviewer == cur_assignee:
                raise HTTPException(403, "approver must differ from the analyst who worked the break (maker-checker)")
            patch["reviewer"] = body.reviewer
            payload.update({
                "reviewer": body.reviewer,
                "rationale": body.rationale,
            })
        elif action == "reject":
            _require(body, ["rejection_reason"])
            # Clear proposal fields, back to investigating (force NULL via _clear).
            patch.update({"proposed_action": None, "root_cause": None, "expected_rwa_change_gbp": None,
                          "resolution_type": None, "owner_team": None, "resolution_note": None})
            clear_cols |= {"proposed_action", "root_cause", "expected_rwa_change_gbp",
                           "resolution_type", "owner_team", "resolution_note"}
            payload["rejection_reason"] = body.rejection_reason
            if body.reviewer:
                if body.reviewer == cur_assignee:
                    raise HTTPException(403, "reviewer must differ from assignee")
                patch["reviewer"] = body.reviewer
                payload["reviewer"] = body.reviewer
        elif action == "apply":
            _require(body, ["external_ticket_ref"])
            patch["external_ticket_ref"] = body.external_ticket_ref
            payload["external_ticket_ref"] = body.external_ticket_ref
        elif action == "verify":
            payload["verified_by"] = actor
        elif action == "handoff":
            # Approved external resolution → hand off to the owning team. NON-terminal:
            # the break parks in "Pending External Remediation" and its RWA stays
            # trapped (capital is NOT released) until the team confirms the fix.
            rtype = (current or {}).get("resolution_type") if current else None
            if rtype != "external":
                raise HTTPException(
                    400,
                    "Hand-off is only for external-remediation resolutions. A source-data fix "
                    "is applied via Fix-at-source (apply → verify → close).",
                )
            payload.update({
                "owner_team": (current or {}).get("owner_team") if current else None,
                "external_ticket_ref": body.external_ticket_ref or ((current or {}).get("external_ticket_ref") if current else None),
                "note": body.reason or body.resolution_note,
            })
            if body.external_ticket_ref:
                patch["external_ticket_ref"] = body.external_ticket_ref
        elif action == "close":
            _require(body, ["closure_note"])
            # `close` is only reachable from `Verified` (data-fix chain) or
            # `Pending External Remediation` (external team confirmed the fix).
            # In BOTH cases the underlying data is actually corrected now, so it
            # is correct to release the capital here — never at hand-off time.
            patch["closure_note"] = body.closure_note
            patch["rwa_released_gbp"] = body.rwa_released_gbp if body.rwa_released_gbp is not None else rwa_excess
            payload.update({
                "closure_note": body.closure_note,
                "rwa_released_gbp": patch["rwa_released_gbp"],
                "resolution_type": (current or {}).get("resolution_type") if current else None,
                "owner_team": (current or {}).get("owner_team") if current else None,
                "lessons_learned": body.lessons_learned,  # captured into the KB for future AI grounding
            })
        elif action == "escalate":
            _require(body, ["reason"])
            payload["reason"] = body.reason
        elif action == "reassign":
            _require(body, ["assignee"])
            patch["assignee"] = body.assignee
            payload["assignee"] = body.assignee
        elif action == "false_positive":
            _require(body, ["justification", "reviewer"])
            if body.reviewer == cur_assignee:
                raise HTTPException(403, "reviewer must differ from assignee")
            patch["reviewer"] = body.reviewer
            patch["closure_note"] = body.justification
            payload.update({
                "justification": body.justification,
                "reviewer": body.reviewer,
            })
        else:
            raise HTTPException(400, f"unknown action '{action}'")

        _upsert_state(cur, break_id, to_state, actor, _clear=clear_cols, **patch)
        _record_transition(cur, break_id, from_state, to_state, action, actor, payload)

    # On terminal close, feed the resolution into the Vector Search KB so
    # future proposals get smarter from real data, not just curated seeds.
    if action == "close":
        # Pull merged context from latest transitions so root cause / action
        # text from the propose step are preserved into the KB record.
        try:
            with pg_conn() as conn, conn.cursor() as cur:
                cur.execute(
                    f"SELECT payload FROM {PG_SCHEMA}.break_transitions "
                    f"WHERE break_id=%s AND action='propose' ORDER BY ts DESC LIMIT 1",
                    (break_id,),
                )
                row = cur.fetchone()
                propose_payload = (row or {}).get("payload") or {}
            merged = {**propose_payload, **payload}  # close payload overrides
            _capture_resolved_break_into_kb(break_id, merged, resolved_by=actor)
        except Exception as e:
            log.warning("KB capture failed for %s: %s", break_id, e)

    return {"ok": True, "break_id": break_id, "from_state": from_state, "to_state": to_state}


@app.get("/api/breaks/{break_id}/comments")
def list_comments(break_id: str):
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"SELECT id, break_id, ts, author, body FROM {PG_SCHEMA}.comments "
            f"WHERE break_id = %s ORDER BY ts ASC",
            (break_id,),
        )
        rows = cur.fetchall()
    for r in rows:
        r["ts"] = r["ts"].isoformat() if hasattr(r["ts"], "isoformat") else str(r["ts"])
    return rows


@app.post("/api/breaks/{break_id}/comments")
def add_comment(break_id: str, body: CommentCreate):
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO {PG_SCHEMA}.comments (break_id, author, body) "
            f"VALUES (%s, %s, %s) RETURNING id, ts",
            (break_id, body.author, body.body),
        )
        row = cur.fetchone()
    return {"ok": True, "id": row["id"], "ts": row["ts"].isoformat()}


@app.get("/api/fsm")
def fsm_spec():
    """Expose the FSM + role map to the frontend so actions can be shown contextually."""
    _refresh_caches()
    by_state: dict[str, list[dict]] = {}
    for (state, action), to in FSM.items():
        by_state.setdefault(state, []).append({"action": action, "to_state": to})
    actor_roles = {u["display_name"]: u["role"] for u in _users_cache["by_name"].values()}
    action_roles = {a: sorted(rs) for a, rs in
                    _invert(_perms_cache["by_role"]).items()}
    return {
        "states": sorted(STATES),
        "terminal": sorted(TERMINAL_STATES),
        "transitions_by_state": by_state,
        "approver_threshold_gbp": APPROVER_THRESHOLD_GBP,
        "root_cause_options": [
            "DATA_FEED_FAILURE", "MASTER_DATA_STALE", "CONFIG_DIVERGENCE",
            "MANUAL_ERROR", "REGULATORY_CHANGE", "SYSTEM_MAPPING",
        ],
        "actor_roles": actor_roles,
        "action_roles": action_roles,
    }


def _invert(by_role: dict[str, set[str]]) -> dict[str, set[str]]:
    """{ role -> {actions} } -> { action -> {roles} }."""
    out: dict[str, set[str]] = {}
    for role, actions in by_role.items():
        for a in actions:
            out.setdefault(a, set()).add(role)
    return out


@app.get("/api/users")
def list_users():
    """Return active users + their role + approval limit. Source of the
    'Acting As' dropdown and the Users tab."""
    _refresh_caches()
    return [
        {
            "email":              u["email"],
            "display_name":       u["display_name"],
            "role":               u["role"],
            "team":               u.get("team"),
            "approval_limit_gbp": u.get("approval_limit_gbp"),
        }
        for u in sorted(_users_cache["by_name"].values(),
                        key=lambda x: ({"analyst":0,"reviewer":1,"approver":2,"cro":3}.get(x["role"], 9),
                                       x["display_name"]))
    ]


@app.get("/api/permissions")
def list_permissions():
    """Full role→action matrix for display in the Users tab."""
    _refresh_caches()
    by_role = {r: sorted(a) for r, a in _perms_cache["by_role"].items()}
    return {
        "by_role":   by_role,
        "by_action": {a: sorted(rs) for a, rs in _invert(_perms_cache["by_role"]).items()},
    }


# =============================================================================
# AI-assisted reconciliation + Excel ingestion
# =============================================================================

import hashlib
import re
import urllib.request
import urllib.error
import io as _io
import uuid

AI_MODEL = os.environ.get("AI_MODEL", "databricks-claude-sonnet-4-5")


def _serving_endpoint_url(model: str) -> str:
    # WorkspaceClient.config.host has the workspace base URL
    base = ws().config.host.rstrip("/")
    return f"{base}/serving-endpoints/{model}/invocations"


def ai_call(messages: list[dict], max_tokens: int = 800, temperature: float = 0.6) -> dict:
    """Call the Foundation Model API. Returns dict with content, raw, latency_ms, prompt/completion tokens."""
    payload: dict = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    # Note: Claude on Databricks doesn't currently support response_format=json_object.
    # We rely on system-prompt instructions for JSON output and parse defensively.
    body = json.dumps(payload).encode()
    headers = {
        "Authorization": f"Bearer {ws().config.authenticate()['Authorization'].split(' ',1)[1]}",
        "Content-Type": "application/json",
    }
    req = urllib.request.Request(_serving_endpoint_url(AI_MODEL), data=body, headers=headers, method="POST")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise HTTPException(502, f"FMA call failed: HTTP {e.code} {e.read().decode()[:500]}")
    except Exception as e:
        raise HTTPException(502, f"FMA call failed: {e}")
    latency_ms = int((time.time() - t0) * 1000)
    content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    usage = data.get("usage", {})
    return {
        "content": content,
        "raw": data,
        "latency_ms": latency_ms,
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
    }


def _fma_raw(payload: dict) -> dict:
    """Low-level FMA POST returning the raw response dict (supports tools)."""
    body = json.dumps(payload).encode()
    headers = {
        "Authorization": f"Bearer {ws().config.authenticate()['Authorization'].split(' ',1)[1]}",
        "Content-Type": "application/json",
    }
    req = urllib.request.Request(_serving_endpoint_url(AI_MODEL), data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise HTTPException(502, f"FMA call failed: HTTP {e.code} {e.read().decode()[:500]}")
    except Exception as e:
        raise HTTPException(502, f"FMA call failed: {e}")


# ---------------------------------------------------------------------------
# Evidence tools — the agentic advisor calls these to VERIFY a proposal against
# real data (payments, counterparty status, GL entries, collateral, FX) rather
# than just noting evidence is missing. Every break type has something to check.
# ---------------------------------------------------------------------------
EVIDENCE_TOOLS = [
    {"type": "function", "function": {
        "name": "get_payment_history",
        "description": "Recent monthly payment/arrears history for an asset — dates, amounts, days_past_due, status. Use to verify whether an obligor is actually performing (e.g. to confirm/deny a 'Past Due' classification).",
        "parameters": {"type": "object", "properties": {"asset_id": {"type": "string"}}, "required": ["asset_id"]}}},
    {"type": "function", "function": {
        "name": "get_counterparty_status",
        "description": "Credit status of a counterparty — performing flag, watchlist, days_past_due, last review date, outlook, plus KYC master LEI/sector/country/rating. Use for MISCLASSIFICATION, LEI_MAPPING_GAP, or any obligor-quality question.",
        "parameters": {"type": "object", "properties": {"counterparty": {"type": "string"}}, "required": ["counterparty"]}}},
    {"type": "function", "function": {
        "name": "get_gl_entries",
        "description": "GL journal entries for an asset — origination, postings. Use to cite booked amount / exposure class evidence.",
        "parameters": {"type": "object", "properties": {"asset_id": {"type": "string"}}, "required": ["asset_id"]}}},
    {"type": "function", "function": {
        "name": "get_facility_terms",
        "description": "Facility agreement terms for an asset — CONTRACTUAL maturity, amortization type, extension option, and amendment/restructure history (last_amendment_date + note). This is the authoritative source for MATURITY_MISMATCH: it proves the correct maturity AND explains why the two systems diverge (e.g. Risk holds a pre-amendment date). Also confirms legal terms for CRM eligibility.",
        "parameters": {"type": "object", "properties": {"asset_id": {"type": "string"}}, "required": ["asset_id"]}}},
    {"type": "function", "function": {
        "name": "get_collateral",
        "description": "Collateral register record — value, haircut, valuation date/appraiser/MtM, PLUS CRR eligibility criteria: collateral_type, valuation_age_days, legally_enforceable, eligibility_reason (the specific CRR article basis). Use for COLLATERAL_GAP (does it exist & count?) and CRM_INELIGIBLE (WHY is it eligible/ineligible?).",
        "parameters": {"type": "object", "properties": {"asset_id": {"type": "string"}}, "required": ["asset_id"]}}},
    {"type": "function", "function": {
        "name": "get_golden_fx",
        "description": "Authoritative Treasury COB FX rate for a currency from fx_rates. Use for FX_MISMATCH to confirm the correct rate.",
        "parameters": {"type": "object", "properties": {"currency": {"type": "string"}}, "required": ["currency"]}}},
]


def _run_evidence_tool(name: str, args: dict) -> dict:
    """Execute an evidence tool against UC. Returns a compact JSON-able result."""
    C, S = UC_CATALOG, UC_SCHEMA
    try:
        if name == "get_payment_history":
            aid = args.get("asset_id")
            rows = uc_query(f"SELECT payment_date, amount_gbp, days_past_due, status "
                            f"FROM {C}.{S}.payment_history WHERE asset_id = %(a)s ORDER BY payment_date DESC LIMIT 12", {"a": aid})
            late = [r for r in rows if (r.get("days_past_due") or 0) > 0]
            return {"asset_id": aid, "payments_reviewed": len(rows),
                    "late_payments": len(late), "max_days_past_due": max([r.get("days_past_due") or 0 for r in rows], default=0),
                    "verdict": "performing — all payments current" if not late else f"{len(late)} late payment(s) found",
                    "rows": rows}
        if name == "get_counterparty_status":
            cp = args.get("counterparty")
            st = uc_query(f"SELECT * FROM {C}.{S}.counterparty_credit_status WHERE counterparty = %(c)s", {"c": cp})
            km = uc_query(f"SELECT lei, sector, country, rating FROM {C}.{S}.counterparty_master WHERE counterparty = %(c)s", {"c": cp})
            s0 = st[0] if st else {}
            lei_status = s0.get("lei_registration_status")
            return {"counterparty": cp, "credit_status": s0 or None, "kyc_master": km[0] if km else None,
                    "lei_registration_status": lei_status,
                    "lei_verdict": (f"KYC LEI is {lei_status} (verified {s0.get('lei_last_verified')})"
                                    if lei_status else None)}
        if name == "get_gl_entries":
            aid = args.get("asset_id")
            rows = uc_query(f"SELECT entry_date, entry_type, amount_gbp, narrative FROM {C}.{S}.gl_entries WHERE asset_id = %(a)s ORDER BY entry_date", {"a": aid})
            return {"asset_id": aid, "entries": rows}
        if name == "get_facility_terms":
            aid = args.get("asset_id")
            rows = uc_query(f"SELECT * FROM {C}.{S}.facility_terms WHERE asset_id = %(a)s", {"a": aid})
            ft = rows[0] if rows else None
            verdict = None
            if ft:
                if ft.get("last_amendment_date"):
                    verdict = (f"Contractual maturity {ft.get('contractual_maturity')} per {ft.get('source_document')}; "
                               f"amended {ft.get('last_amendment_date')} — {ft.get('amendment_note')}")
                else:
                    verdict = f"Contractual maturity {ft.get('contractual_maturity')} per {ft.get('source_document')}; no amendments"
            return {"asset_id": aid, "facility_terms": ft, "verdict": verdict}
        if name == "get_collateral":
            aid = args.get("asset_id")
            rows = uc_query(f"SELECT * FROM {C}.{S}.collateral_register WHERE asset_id = %(a)s", {"a": aid})
            c0 = rows[0] if rows else None
            verdict = None
            if c0:
                verdict = (f"{c0.get('collateral_type')} valued £{round((c0.get('value_gbp') or 0)/1e6,1)}m, "
                           f"valuation {c0.get('valuation_age_days')}d old, "
                           f"legally_enforceable={c0.get('legally_enforceable')}, mtm_confirmed={c0.get('mtm_confirmed')}, "
                           f"{'ELIGIBLE' if c0.get('eligible') else 'INELIGIBLE'} — {c0.get('eligibility_reason')}")
            return {"asset_id": aid, "collateral": c0, "found": bool(rows), "verdict": verdict}
        if name == "get_golden_fx":
            ccy = args.get("currency")
            rows = uc_query(f"SELECT currency, rate_date, rate_to_gbp, source FROM {C}.{S}.fx_rates WHERE currency = %(c)s ORDER BY rate_date DESC LIMIT 1", {"c": ccy})
            return {"currency": ccy, "golden_rate": rows[0] if rows else None}
        return {"error": f"unknown tool {name}"}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def ai_investigate(system: str, user: str, max_rounds: int = 4, max_tokens: int = 700) -> dict:
    """Agentic tool-use loop: the model investigates via EVIDENCE_TOOLS, then
    returns a final JSON answer. Captures the investigation trail for the UI."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    trail = []          # [{tool, args, result_summary}]
    t0 = time.time()
    rounds = 0
    while rounds < max_rounds:
        rounds += 1
        data = _fma_raw({"messages": messages, "tools": EVIDENCE_TOOLS,
                         "max_tokens": max_tokens, "temperature": 0.4})
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message", {}) or {}
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            content = msg.get("content", "") or ""
            return {"content": content, "trail": trail, "rounds": rounds,
                    "latency_ms": int((time.time() - t0) * 1000)}
        # Echo the assistant turn (with its tool calls) then answer each tool call.
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tool_calls})
        for tc in tool_calls:
            fn = tc.get("function", {})
            name = fn.get("name")
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except Exception:
                args = {}
            res = _run_evidence_tool(name, args)
            trail.append({"tool": name, "args": args,
                          "summary": res.get("verdict") or res.get("error") or "retrieved"})
            messages.append({"role": "tool", "tool_call_id": tc.get("id"),
                             "content": json.dumps(res, default=str)[:4000]})
    # Ran out of rounds — force a final answer without tools.
    data = _fma_raw({"messages": messages + [{"role": "user",
                     "content": "Stop investigating. Return your final JSON answer now."}],
                     "max_tokens": max_tokens, "temperature": 0.4})
    content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "") or ""
    return {"content": content, "trail": trail, "rounds": rounds,
            "latency_ms": int((time.time() - t0) * 1000)}


def _parse_ai_json(content: str) -> dict:
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        # Try to extract JSON from inside ```json fences
        i, j = content.find("{"), content.rfind("}")
        if i >= 0 and j > i:
            try:
                return json.loads(content[i:j+1])
            except json.JSONDecodeError:
                pass
        raise HTTPException(502, f"AI returned non-JSON: {content[:300]}")


def _similar_resolved_breaks(break_type: str, limit: int = 5) -> list[dict]:
    """Pull recent resolved breaks of same type from Lakebase transition log
    for AI grounding. break_type isn't stored on the transition row (it's a
    fact about the break), so we cross-reference UC reconciliation_breaks for
    type-matching break_ids first, then pull their transition history."""
    try:
        ids = uc_query(
            f"SELECT break_id FROM {UC_CATALOG}.{UC_SCHEMA}.reconciliation_breaks "
            f"WHERE break_type = %(bt)s",
            {"bt": break_type},
        )
        candidate_ids = tuple(r["break_id"] for r in ids)
        if not candidate_ids:
            return []
        with pg_conn() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT bt.break_id, bt.to_state, bt.action, bt.payload, bt.ts "
                f"FROM {PG_SCHEMA}.break_transitions bt "
                f"WHERE bt.action IN ('apply','verify','close','propose') "
                f"  AND bt.break_id = ANY(%s) "
                f"ORDER BY bt.ts DESC LIMIT %s",
                (list(candidate_ids), limit),
            )
            return [
                {"break_id": r["break_id"], "to_state": r["to_state"],
                 "action": r["action"], "payload": r.get("payload"),
                 "ts": str(r["ts"])}
                for r in cur.fetchall()
            ]
    except Exception as e:
        log.warning("Lakebase keyed similar-resolutions lookup failed: %s", e)
        return []


# ---------- Vector Search retrieval ----------
# Single index: the resolution knowledge base that grounds AI proposals in
# past resolved breaks (semantic retrieval in ai_propose).
VS_INDEX_NAME = os.environ.get(
    "VS_INDEX_NAME",
    f"{UC_CATALOG}.{UC_SCHEMA}.resolved_break_kb_idx",
)


def _semantic_similar_resolutions(query_text: str, break_type: str | None = None,
                                  k: int = 4) -> list[dict]:
    """Query the Vector Search index for semantically-similar resolved breaks.

    Hits the raw REST endpoint directly to avoid SDK-version drift in how it
    serialises the QueryVectorIndex request. Soft-fails to [] but logs.
    """
    host = ws().config.host.rstrip("/")
    url  = f"{host}/api/2.0/vector-search/indexes/{VS_INDEX_NAME}/query"
    payload: dict = {
        "query_text": query_text,
        "columns": ["id", "break_type", "asset_type", "counterparty", "search_text",
                    "proposed_action", "root_cause", "regulatory_reference",
                    "rwa_recovered_gbp", "source", "source_break_id"],
        "num_results": k,
    }
    # Filter is optional — cosine similarity ranks same-break-type rows highly
    # anyway. Including a filter when it doesn't match anything is a common
    # gotcha that silently returns 0 hits, so we keep it OFF by default and
    # only narrow when explicitly asked.
    if break_type:
        payload["filters_json"] = json.dumps({"break_type": break_type})

    body = json.dumps(payload).encode()
    headers = {
        "Authorization": f"Bearer {ws().config.authenticate()['Authorization'].split(' ',1)[1]}",
        "Content-Type": "application/json",
    }
    try:
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body_txt = ""
        try:
            body_txt = e.read().decode()[:300]
        except Exception:
            pass
        log.warning("VS query HTTP %s on %s: %s", e.code, VS_INDEX_NAME, body_txt)
        return []
    except Exception as e:
        log.warning("VS query failed on %s: %s", VS_INDEX_NAME, e)
        return []

    cols = [c.get("name") for c in data.get("manifest", {}).get("columns", []) or []]
    rows = data.get("result", {}).get("data_array", []) or []
    if not rows:
        log.info("VS returned 0 rows for break_type=%s query=%r", break_type, query_text[:80])

    out = []
    for row in rows[:k]:
        d = dict(zip(cols, row))
        out.append({
            "break_type":           d.get("break_type"),
            "asset_type":           d.get("asset_type"),
            "counterparty":         d.get("counterparty"),
            "summary":              d.get("search_text"),
            "proposed_action":      d.get("proposed_action"),
            "root_cause":           d.get("root_cause"),
            "regulatory_reference": d.get("regulatory_reference"),
            "rwa_recovered_gbp":    d.get("rwa_recovered_gbp"),
            "source":               d.get("source"),
            "source_break_id":      d.get("source_break_id"),
            "score":                d.get("score"),
        })
    return out


def _capture_resolved_break_into_kb(break_id: str, payload: dict, resolved_by: str | None = None):
    """When a break is closed, capture the resolution into the UC KB so future
    Vector Search retrievals get smarter. Folds the lessons-learned note into
    the embedded search_text so semantic matches surface it.
    Fire-and-forget; failures shouldn't block the user."""
    try:
        b = _fetch_break_fact(break_id)
        action  = payload.get("proposed_action") or payload.get("closure_note") or ""
        rc      = payload.get("root_cause")
        rwa     = payload.get("rwa_released_gbp") or b.get("rwa_excess")
        lessons = payload.get("lessons_learned")

        # Bake the lessons-learned + closure note into the embedded text so
        # semantic retrieval can match on phrases like "feed timing issue with
        # the collateral master batch on bank-holiday Mondays".
        text_parts = [
            f"{b.get('break_type','?')} on {b.get('asset_type','?')} for "
            f"{b.get('counterparty','?')} ({b.get('country','?')}): "
            f"{b.get('description','')[:240]}"
        ]
        if action:  text_parts.append(f"Action: {action[:240]}")
        if lessons: text_parts.append(f"Lessons learned: {lessons[:400]}")
        search_text = " | ".join(text_parts)

        def q(v):
            if v is None: return "NULL"
            if isinstance(v, (int, float)): return str(v)
            return "'" + str(v).replace("'", "''") + "'"
        uc_query(
            f"INSERT INTO {UC_CATALOG}.{UC_SCHEMA}.resolved_break_kb "
            f"(source, break_type, asset_type, counterparty, sector, country, "
            f" search_text, proposed_action, root_cause, regulatory_reference, "
            f" rwa_recovered_gbp, severity_at_resolution, source_break_id, "
            f" resolved_at, lessons_learned, resolved_by) "
            f"VALUES ('live_lakebase', {q(b.get('break_type'))}, {q(b.get('asset_type'))}, "
            f"{q(b.get('counterparty'))}, {q(b.get('sector'))}, {q(b.get('country'))}, "
            f"{q(search_text)}, {q(action)}, {q(rc)}, NULL, "
            f"{q(rwa)}, {q(b.get('severity'))}, {q(break_id)}, current_timestamp(), "
            f"{q(lessons)}, {q(resolved_by)})"
        )

        # Nudge the Vector Search Delta-Sync pipeline so the new row gets
        # embedded immediately (otherwise it waits for the next scheduled run).
        try:
            ws().vector_search_indexes.sync_index(index_name=VS_INDEX_NAME)
        except Exception as e:
            log.info("VS sync trigger soft-failed (will catch up on next schedule): %s", e)
    except Exception as e:
        log.warning("Could not capture %s into KB: %s", break_id, e)


# ---------- AI proposal endpoint ----------
class AIProposeRequest(BaseModel):
    actor: str | None = None


# =============================================================================
# Data-awareness context for the AI: schema (live, from UC) + flow (curated).
# Cached for 1h so we don't hammer the warehouse on every proposal.
# =============================================================================
_schema_cache  = {"ts": 0.0, "text": ""}
_dataflow_cache = {"ts": 0.0, "text": ""}

_CANONICAL_TABLES_FOR_CONTEXT = [
    ("reconciliation_breaks", "the disagreement output — one row per detected break"),
    ("gl_positions",          "GL daily snapshot (finance source of truth)"),
    ("risk_positions",        "Risk-engine daily snapshot (regulatory-reporting source)"),
    ("resolved_break_kb",     "knowledge base of resolved breaks — backs the VS index"),
]

def _get_uc_schema_context() -> str:
    """Return a compact 'columns + comments' block for the canonical UC tables.
    Pulled live from DESCRIBE TABLE so it stays in sync with ALTER COLUMN comments."""
    now = time.time()
    if _schema_cache["text"] and now - _schema_cache["ts"] < 3600:
        return _schema_cache["text"]

    blocks: list[str] = []
    for tbl, role in _CANONICAL_TABLES_FOR_CONTEXT:
        try:
            rows = uc_query(f"DESCRIBE TABLE {UC_CATALOG}.{UC_SCHEMA}.{tbl}")
        except Exception as e:
            log.warning("DESCRIBE failed for %s: %s", tbl, e)
            continue
        lines = [f"{UC_CATALOG}.{UC_SCHEMA}.{tbl}  — {role}"]
        for r in rows:
            name    = (r.get("col_name") or "").strip()
            dtype   = (r.get("data_type") or "").strip()
            comment = (r.get("comment") or "").strip()
            if not name or name.startswith("#"):
                break
            if comment:
                lines.append(f"  {name:24} {dtype:10} -- {comment}")
            else:
                lines.append(f"  {name:24} {dtype}")
        blocks.append("\n".join(lines))
    text = "\n\n".join(blocks)
    _schema_cache.update({"ts": now, "text": text})
    return text


def _get_dataflow_context() -> str:
    """Curated upstream/downstream blueprint. UC's lineage API isn't available
    on this workspace tier, so we encode the canonical flow here. Cached too."""
    now = time.time()
    if _dataflow_cache["text"] and now - _dataflow_cache["ts"] < 3600:
        return _dataflow_cache["text"]
    text = (
        "Config / reference tables are the GOLDEN SOURCE. Detection reconciles the\n"
        "positions (gl_positions ⨝ risk_positions) against them:\n"
        "  • fx_rates            (Treasury / ECB COB)  — currency,rate_date → rate_to_gbp   [golden FX]\n"
        "  • counterparty_master (KYC / GLEIF)         — counterparty → lei,sector,country,rating  [golden LEI/rating]\n"
        "  • risk_weight_config  (Reg policy)          — risk_category,rating → risk_weight_pct     [golden class→weight]\n"
        "  • collateral_register (CMS)                 — collateral_id → value,haircut,eligible     [golden collateral]\n"
        "\n"
        "Positions:\n"
        "  • gl_positions   — GL system (Oracle/SAP) daily snapshot (finance source of truth)\n"
        "  • risk_positions — Risk engine (Algo/internal) daily snapshot (regulatory reporting)\n"
        "\n"
        "Reconciliation pipeline (detection.py SQL job):\n"
        "  positions vs config golden source  →  6 rule families  →  reconciliation_breaks (MERGE, idempotent).\n"
        "  A break = a position value diverging from config (or gl↔risk for maturity).\n"
        "  Disappeared breaks auto-transition to 'Auto-Resolved (Data Corrected)' on next run.\n"
        "\n"
        "Two correction levers:\n"
        "  1. Config Excel upload — fixes the golden reference itself (the rate/rule/master was wrong or changed).\n"
        "  2. Fix-at-source (per break) — re-syncs the divergent POSITION row to the golden config value.\n"
        "\n"
        "Workflow (Lakebase Postgres, schema rwa_recon):\n"
        "  break_current_state / break_transitions / ai_proposals — FSM + audit + AI history.\n"
        "\n"
        "Correction levers by break type — target the right golden source:\n"
        "  • FX_MISMATCH      → fx_rates (Treasury COB) — re-sync risk fx_rate to golden\n"
        "  • LEI_MAPPING_GAP  → counterparty_master (KYC/GLEIF) — refresh risk LEI\n"
        "  • MISCLASSIFICATION→ risk_weight_config (reg policy) — apply golden class→weight\n"
        "  • COLLATERAL_GAP   → collateral_register (CMS) — attach registered collateral in risk\n"
        "  • CRM_INELIGIBLE   → collateral_register eligibility flag — apply in risk CRM treatment\n"
        "  • MATURITY_MISMATCH→ GL facility master — reconcile risk maturity to GL\n"
    )
    _dataflow_cache.update({"ts": now, "text": text})
    return text


BREAK_TYPE_GUIDANCE = {
    "COLLATERAL_GAP": (
        "The risk system is missing or mis-attaching collateral that the GL has recorded. "
        "Standard remediation: re-ingest the specific `collateral_id` from the collateral master "
        "into the risk system's collateral table, then re-run the secured-exposure RWA calculation "
        "for this asset. After the fix, the risk_weight drops from the unsecured weight back to the "
        "secured weight (e.g. 35% for secured mortgages under CRR Art 125). Common regulatory anchor: "
        "CRR2 Articles 192–207 (CRM eligibility & treatment)."
    ),
    "FX_MISMATCH": (
        "GL and Risk are using different FX rates or different FX-rate dates for the same non-GBP "
        "position. Standard remediation: align both systems to the same authoritative source "
        "(typically the bank's official COB ECB / Refinitiv fixing) and rate date; rebuild that "
        "asset's notional_gbp in the risk system. Reg anchor: PRA SS9/17 / CRR Article 92(3)(a) on "
        "consistent FX treatment for capital calculation."
    ),
    "MISCLASSIFICATION": (
        "The risk system has the wrong exposure class for this asset (different `risk_category` from "
        "GL). Standard remediation: update the risk system's asset metadata to match GL (the GL "
        "category is canonical for finance reporting), then recompute the risk_weight band. "
        "Reg anchor: CRR Articles 111–134 (standardised approach exposure classes)."
    ),
    "CRM_INELIGIBLE": (
        "Both systems agree there is collateral, but the CRM eligibility flag / haircut treatment "
        "differs. Standard remediation: push the master CRM record (eligibility + applicable haircut) "
        "from collateral master into the risk feed, then recalculate the post-CRM exposure. "
        "Reg anchor: CRR Articles 197 (eligibility), 224 (volatility haircuts)."
    ),
    "MATURITY_MISMATCH": (
        "The maturity_date in the risk system differs from GL — this drifts the IRB M-factor and "
        "therefore the RWA. Standard remediation: re-sync `maturity_date` from the GL master into "
        "the risk position record. Reg anchor: CRR Article 162 (effective maturity for IRB)."
    ),
    "LEI_MAPPING_GAP": (
        "The LEI in the risk system doesn't match the GL / KYC LEI, breaking single-obligor "
        "aggregation. Standard remediation: refresh the LEI mapping from the KYC master into the "
        "risk system's counterparty reference. Reg anchor: CRR Article 395 (large-exposure limits), "
        "BCBS standards for unique counterparty identification."
    ),
}


@app.post("/api/breaks/{break_id}/ai-propose")
def ai_propose(break_id: str, body: AIProposeRequest):
    """Generate an AI proposal for a break: structured fix + confidence + regulatory reference."""
    b = _fetch_break_fact(break_id)
    bt = (b.get("break_type") or "").upper()
    # Build a natural-language query so the embedding model can semantically
    # match — counterparty/asset_type/RWA scale all matter, not just break_type.
    query_text = (
        f"{bt} on {b.get('asset_type','')} for {b.get('counterparty','')} "
        f"({b.get('sector','')}, {b.get('country','')}). "
        f"GL says {b.get('gl_value','')!r}, Risk says {b.get('risk_value','')!r}. "
        f"RWA excess £{b.get('rwa_excess')}. {b.get('description','')[:300]}"
    )
    semantic = _semantic_similar_resolutions(query_text, break_type=bt, k=4)
    # Lakebase-keyed fallback (and supplement) — live transition history
    keyed = _similar_resolved_breaks(bt, limit=3)
    # Combine, semantic first (these are typically higher-quality grounding)
    similar = semantic + keyed
    guidance = BREAK_TYPE_GUIDANCE.get(bt, "")

    schema_block   = _get_uc_schema_context()
    dataflow_block = _get_dataflow_context()
    system = (
        "You are a senior Risk Reconciliation Analyst at a Tier-1 bank. For each break you first "
        "INVESTIGATE the evidence, then produce a SPECIFIC, ACTIONABLE corrective proposal naming the "
        "exact system, table, field, and value to change.\n\n"
        "INVESTIGATE FIRST — use the tools to gather evidence before proposing (don't guess). Call the "
        "tools relevant to this break type (usually 1–3), and make sure the evidence actually SETTLES the question:\n"
        "  • MISCLASSIFICATION → the RIGHT evidence depends on WHICH way it's misclassified (see the GL vs Risk category in the break):\n"
        "        – Risk shows 'Past Due' but GL shows a performing class → get_payment_history (+ get_counterparty_status). Settled by: payments current, 0 DPD, obligor performing ⇒ Past Due is unsupported.\n"
        "        – Risk shows 'Corporate' but GL shows 'Bank'/'Sovereign' → get_counterparty_status (KYC master sector/rating). Settled by: KYC sector = Banking/Sovereign ⇒ the lower bank/sovereign risk-weight class is correct.\n"
        "        – Risk shows 'Corporate' but GL shows 'Secured Mortgage' → get_collateral (+ get_facility_terms). Settled by: eligible residential-real-estate security exists ⇒ the 35% secured-mortgage weight applies, not 100%.\n"
        "  • FX_MISMATCH       → get_golden_fx (correct Treasury COB rate)\n"
        "  • COLLATERAL_GAP    → get_collateral (does the collateral exist, valued, MtM-confirmed, eligible? — then Risk must recognise it)\n"
        "  • CRM_INELIGIBLE    → get_collateral (cite the SPECIFIC CRR eligibility criterion that FAILS — collateral_type, valuation_age_days, legally_enforceable, mtm_confirmed, eligibility_reason — e.g. Art 194 enforceability or Art 208 stale valuation, not just a flag)\n"
        "  • LEI_MAPPING_GAP   → get_counterparty_status (authoritative KYC LEI AND its GLEIF registration status). If status is LAPSED the fix is to RE-REGISTER/renew with GLEIF before remapping; if ISSUED it's a straight refresh of the risk LEI from KYC master.\n"
        "  • MATURITY_MISMATCH → get_facility_terms (CONTRACTUAL maturity from the facility agreement AND the amendment record explaining why Risk holds a different date — the origination journal alone is NOT sufficient)\n"
        "Your proposal MUST be justified by the evidence you retrieve — cite concrete numbers.\n\n"
        "Rules:\n"
        "• Be break-specific — quote the asset_id, counterparty, and the specific field that differs.\n"
        "• Be system-specific — name the source system to update. Use the DATA FLOW block to pick the upstream.\n"
        "• Reference exact UC tables/columns from the SCHEMA block — don't invent names.\n"
        "• No generic 'investigate methodology / review controls' filler.\n"
        "• Be conservative on RWA recovery — never understate exposure.\n\n"
        "SCHEMA (live from Unity Catalog; columns + their meaning):\n"
        f"{schema_block}\n\n"
        "DATA FLOW (canonical upstream/downstream and correction levers):\n"
        f"{dataflow_block}\n\n"
        f"For this break type ({bt}), the standard remediation pattern is:\n{guidance}\n\n"
        "After investigating, return STRICT JSON ONLY (no markdown, no commentary):\n"
        "  proposed_action          (string, <=140 chars, ONE imperative sentence — start with a verb, "
        "name the field + corrected value. No filler, no second sentence.)\n"
        "  expected_rwa_recovery_gbp (number, conservative)\n"
        "  confidence               (number 0..1 — higher when evidence strongly supports the fix)\n"
        "  reasoning                (string, <=260 chars — cite the EVIDENCE you retrieved, e.g. '12/12 "
        "payments current, 0 DPD → Past Due wrong'. Reference concrete numbers.)\n"
        "  evidence_checked         (array of short strings — one per tool finding, e.g. 'payments: 12 paid, 0 late')\n"
        "  regulatory_reference     (string — ONE primary CRR/Basel article)\n"
        "  suggested_root_cause     (REQUIRED — exactly one of: DATA_FEED_FAILURE, MASTER_DATA_STALE, "
        "CONFIG_DIVERGENCE, MANUAL_ERROR, REGULATORY_CHANGE, SYSTEM_MAPPING. Never null.)"
    )

    user = (
        f"Break {b['break_id']} ({bt}) on asset {b.get('asset_id')} — counterparty {b.get('counterparty')} "
        f"({b.get('sector')}, {b.get('country')}). Asset type: {b.get('asset_type')}, "
        f"currency {b.get('currency')}, notional £{b.get('notional_gbp')}.\n\n"
        f"OBSERVED MISMATCH:\n"
        f"  GL/golden says:    {b.get('gl_value')!r}\n"
        f"  Risk system says:  {b.get('risk_value')!r}\n"
        f"  GL risk category:  {b.get('gl_risk_category')}  (risk weight {b.get('gl_risk_weight')}%)\n"
        f"  Risk risk category:{b.get('risk_risk_category')}  (risk weight {b.get('risk_risk_weight')}%)\n"
        f"  Current RWA:       £{b.get('rwa_current')}\n"
        f"  Correct RWA:       £{b.get('rwa_correct')}\n"
        f"  RWA EXCESS:        £{b.get('rwa_excess')}  ← what we can recover\n"
        f"  Severity:          {b.get('severity')}\n"
        f"  Original detection note: {b.get('description')}\n\n"
        f"Past resolutions of similar {bt} breaks (for grounding): {json.dumps(similar, default=str) if similar else 'none'}\n\n"
        "Investigate with the tools, then produce the JSON proposal. Be specific to THIS break."
    )

    inv = ai_investigate(system, user, max_rounds=4, max_tokens=800)
    result = {"content": inv["content"], "latency_ms": inv["latency_ms"],
              "prompt_tokens": None, "completion_tokens": None}
    parsed = _parse_ai_json(result["content"])
    _propose_trail = inv["trail"]

    # Root cause is required for the propose form. If the model omitted it or
    # returned something off-enum, fall back to the most likely cause for this
    # break type so the chip + form pre-fill are never empty.
    RC_ENUM = {"DATA_FEED_FAILURE", "MASTER_DATA_STALE", "CONFIG_DIVERGENCE",
               "MANUAL_ERROR", "REGULATORY_CHANGE", "SYSTEM_MAPPING"}
    RC_DEFAULT_BY_TYPE = {
        "COLLATERAL_GAP":    "DATA_FEED_FAILURE",
        "MISCLASSIFICATION": "MASTER_DATA_STALE",
        "FX_MISMATCH":       "CONFIG_DIVERGENCE",
        "MATURITY_MISMATCH": "MASTER_DATA_STALE",
        "LEI_MAPPING_GAP":   "SYSTEM_MAPPING",
        "CRM_INELIGIBLE":    "MASTER_DATA_STALE",
    }
    if parsed.get("suggested_root_cause") not in RC_ENUM:
        parsed["suggested_root_cause"] = RC_DEFAULT_BY_TYPE.get(bt, "MASTER_DATA_STALE")

    # Persist (store suggested_root_cause inside reasoning prefix to avoid schema change here;
    # production: add a dedicated column). We store JSON metadata for forward compat.
    suggested_rc = parsed.get("suggested_root_cause")
    reasoning_with_rc = parsed.get("reasoning") or ""
    if suggested_rc:
        reasoning_with_rc = f"[ROOT_CAUSE:{suggested_rc}] " + reasoning_with_rc

    # Build the "matched examples" list — these are what grounded the proposal.
    # Computed BEFORE the insert so we can persist them alongside the row, which
    # means the full "Grounded on" + matches view renders on every subsequent
    # load, not just immediately after Generate.
    matched_examples = [
        {
            "source":               m.get("source"),
            "break_type":           m.get("break_type"),
            "asset_type":           m.get("asset_type"),
            "counterparty":         m.get("counterparty"),
            "summary":              (m.get("summary") or "")[:280],
            "proposed_action":      m.get("proposed_action"),
            "root_cause":           m.get("root_cause"),
            "regulatory_reference": m.get("regulatory_reference"),
            "rwa_recovered_gbp":    m.get("rwa_recovered_gbp"),
            "score":                m.get("score"),
        }
        for m in semantic
    ]
    # Evidence the analyst AI actually investigated (tool findings).
    evidence_checked = parsed.get("evidence_checked") or [
        f"{t['tool']}: {t['summary']}" for t in _propose_trail
    ]
    retrieval_meta = {
        "semantic_count":   len(semantic),
        "lakebase_count":   len(keyed),
        "index_name":       VS_INDEX_NAME,
        "schema_grounded":  [f"{UC_CATALOG}.{UC_SCHEMA}.{t}" for t, _ in _CANONICAL_TABLES_FOR_CONTEXT],
        "dataflow_grounded": True,
        "evidence_checked": evidence_checked,
        "tools_used":       len(_propose_trail),
        # Full tool-call trace (tool + args + verdict) so the UI can show HOW the
        # AI investigated — persisted so it re-renders on reload, not just live.
        "investigation_trail": _propose_trail,
    }

    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            INSERT INTO {PG_SCHEMA}.ai_proposals
                (break_id, model, proposed_action, expected_rwa_recovery_gbp, confidence,
                 reasoning, regulatory_reference, similar_breaks_count, status,
                 latency_ms, prompt_tokens, completion_tokens,
                 matched_examples, retrieval)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'pending',%s,%s,%s, %s::jsonb, %s::jsonb)
            RETURNING id, created_at
        """, (
            break_id, AI_MODEL,
            parsed.get("proposed_action", ""),
            parsed.get("expected_rwa_recovery_gbp"),
            parsed.get("confidence"),
            reasoning_with_rc,
            parsed.get("regulatory_reference"),
            len(similar),
            result["latency_ms"],
            result["prompt_tokens"],
            result["completion_tokens"],
            json.dumps(matched_examples),
            json.dumps(retrieval_meta),
        ))
        row = cur.fetchone()

    return {
        "proposal_id": row["id"],
        "created_at": row["created_at"].isoformat(),
        "break_id": break_id,
        "model": AI_MODEL,
        "proposed_action": parsed.get("proposed_action"),
        "expected_rwa_recovery_gbp": parsed.get("expected_rwa_recovery_gbp"),
        "confidence": parsed.get("confidence"),
        "reasoning": parsed.get("reasoning"),
        "regulatory_reference": parsed.get("regulatory_reference"),
        "suggested_root_cause": parsed.get("suggested_root_cause"),
        "similar_breaks_count": len(similar),
        "matched_examples": matched_examples,
        "retrieval": retrieval_meta,
        "evidence_checked": evidence_checked,
        "investigation_trail": _propose_trail,
        "tools_used": len(_propose_trail),
        "latency_ms": result["latency_ms"],
        "status": "pending",
    }


_RC_PREFIX_RE = re.compile(r"^\[ROOT_CAUSE:([A-Z_]+)\]\s?")


def _split_root_cause(reasoning: str | None) -> tuple[str | None, str]:
    if not reasoning:
        return None, ""
    m = _RC_PREFIX_RE.match(reasoning)
    if m:
        return m.group(1), _RC_PREFIX_RE.sub("", reasoning)
    return None, reasoning


@app.get("/api/breaks/{break_id}/ai-proposals")
def list_ai_proposals(break_id: str):
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            SELECT id, model, proposed_action, expected_rwa_recovery_gbp, confidence,
                   reasoning, regulatory_reference, similar_breaks_count, status,
                   created_at, decided_at, decided_by, latency_ms,
                   matched_examples, retrieval
            FROM {PG_SCHEMA}.ai_proposals
            WHERE break_id = %s ORDER BY created_at DESC
        """, (break_id,))
        rows = cur.fetchall()
    out = []
    for r in rows:
        d = dict(r)
        rc, clean = _split_root_cause(d.get("reasoning"))
        d["suggested_root_cause"] = rc
        d["reasoning"] = clean
        d["created_at"] = d["created_at"].isoformat() if d.get("created_at") else None
        d["decided_at"] = d["decided_at"].isoformat() if d.get("decided_at") else None
        # psycopg returns JSONB as already-decoded python dicts/lists
        if d.get("matched_examples") is None: d["matched_examples"] = []
        if d.get("retrieval") is None: d["retrieval"] = {}
        # Surface investigated evidence (persisted inside retrieval JSON) at top level.
        d["evidence_checked"] = (d.get("retrieval") or {}).get("evidence_checked") or []
        d["tools_used"] = (d.get("retrieval") or {}).get("tools_used") or 0
        d["investigation_trail"] = (d.get("retrieval") or {}).get("investigation_trail") or []
        out.append(d)
    return out


class AIDecideRequest(BaseModel):
    proposal_id: int
    actor: str
    decision: str  # 'accept' or 'reject'


@app.post("/api/breaks/{break_id}/ai-decide")
def ai_decide(break_id: str, body: AIDecideRequest):
    if body.decision not in ("accept", "reject"):
        raise HTTPException(400, "decision must be 'accept' or 'reject'")
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            UPDATE {PG_SCHEMA}.ai_proposals
            SET status = %s, decided_at = NOW(), decided_by = %s
            WHERE id = %s AND break_id = %s
            RETURNING proposed_action, expected_rwa_recovery_gbp, regulatory_reference, reasoning
        """, (body.decision + "ed", body.actor, body.proposal_id, break_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "AI proposal not found")
    rc, _ = _split_root_cause(row.get("reasoning"))
    return {"status": body.decision + "ed", "break_id": break_id, "proposal_id": body.proposal_id,
            "proposed_action": row["proposed_action"],
            "expected_rwa_recovery_gbp": row["expected_rwa_recovery_gbp"],
            "regulatory_reference": row["regulatory_reference"],
            "suggested_root_cause": rc}


# ---------- AI advisor (on approval) ----------
@app.get("/api/breaks/{break_id}/ai-advice")
def ai_advice(break_id: str):
    """Generate an approver-facing recommendation for the currently-proposed fix."""
    b = _fetch_break_fact(break_id)
    # Get current state to find the proposed action
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT * FROM {PG_SCHEMA}.break_current_state WHERE break_id = %s", (break_id,))
        live = cur.fetchone() or {}
    proposed_action = live.get("proposed_action") or ""
    if not proposed_action:
        return {"recommendation": "n/a", "reasoning": "No proposed action to review.", "risks": ""}

    similar = _similar_resolved_breaks(b.get("break_type", ""))

    system = (
        "You are a senior Risk Approver / Quality Reviewer at a Tier-1 bank. A reconciliation "
        "analyst has proposed a fix for a specific break. Before deciding APPROVE / HOLD / REJECT, "
        "you INVESTIGATE the proposal against real bank data using the tools provided — do NOT just "
        "note that evidence is missing; go and get it.\n\n"
        "Tools: get_payment_history, get_counterparty_status (credit + KYC LEI + GLEIF registration status), "
        "get_gl_entries, get_facility_terms (contractual maturity + amendment history), get_collateral "
        "(value/MtM + CRR eligibility criteria), get_golden_fx.\n\n"
        "Investigation guidance by break type (call the RELEVANT tools, usually 1–3), and cite what SETTLES it:\n"
        "  • MISCLASSIFICATION → depends on the direction (check GL vs Risk category):\n"
        "        – Risk 'Past Due' vs GL performing → get_payment_history + get_counterparty_status. Settled by: payments current, 0 DPD, performing ⇒ Past Due unsupported.\n"
        "        – Risk 'Corporate' vs GL 'Bank'/'Sovereign' → get_counterparty_status. Settled by: KYC sector = Banking/Sovereign ⇒ lower class correct.\n"
        "        – Risk 'Corporate' vs GL 'Secured Mortgage' → get_collateral (+ get_facility_terms). Settled by: eligible RRE security exists ⇒ 35% secured weight, not 100%.\n"
        "  • FX_MISMATCH       → get_golden_fx. Settled by: the authoritative COB rate.\n"
        "  • COLLATERAL_GAP    → get_collateral. Settled by: collateral exists, valued, MtM-confirmed, eligible.\n"
        "  • CRM_INELIGIBLE    → get_collateral. Settled by: the SPECIFIC CRR criterion that FAILS (collateral_type, valuation_age_days, legally_enforceable, mtm_confirmed, eligibility_reason) — cite the Article (e.g. 194 enforceability, 208 stale valuation), not just a flag.\n"
        "  • LEI_MAPPING_GAP   → get_counterparty_status. Settled by: the authoritative KYC LEI AND its GLEIF registration status. LAPSED ⇒ must re-register with GLEIF before remap; ISSUED ⇒ straight refresh from KYC master.\n"
        "  • MATURITY_MISMATCH → get_facility_terms. Settled by: the CONTRACTUAL maturity in the facility agreement AND the amendment record that explains why the two systems diverge (e.g. Risk holds the pre-amendment date). Do NOT rely on the origination journal alone.\n\n"
        "After investigating, return STRICT JSON ONLY (no markdown):\n"
        "  recommendation : 'approve' | 'hold' | 'reject'\n"
        "  confidence     : number 0..1\n"
        "  reasoning      : string <= 500 chars — cite the SPECIFIC EVIDENCE you found (e.g. '12/12 "
        "payments current, 0 DPD; counterparty performing, outlook Stable → Past Due classification "
        "unsupported, reclassification to Corporate justified'). Reference concrete numbers you retrieved.\n"
        "  evidence_checked : array of short strings — one per tool finding (e.g. 'payment_history: 12 paid, 0 late').\n"
        "  risks          : string <= 300 chars — 1–2 concrete residual risks, or 'None identified.'"
    )
    user = (
        f"Break {b['break_id']} ({b.get('break_type')}) — counterparty {b.get('counterparty')}, "
        f"asset {b.get('asset_id')}, currency {b.get('currency')}, £{b.get('notional_gbp')} notional, "
        f"RWA excess £{b.get('rwa_excess')}, severity {b.get('severity')}.\n"
        f"Observed mismatch: GL/golden={b.get('gl_value')!r}, Risk={b.get('risk_value')!r}.\n\n"
        f"ANALYST'S PROPOSAL: {proposed_action!r}\n"
        f"Expected RWA change (£): {live.get('expected_rwa_change_gbp')}\n"
        f"Proposer (assignee): {live.get('assignee')}\n\n"
        f"Past resolutions of similar {b.get('break_type')} breaks: "
        f"{json.dumps(similar, default=str) if similar else 'none in audit log'}\n\n"
        "Investigate with the tools, then return your JSON verdict."
    )

    inv = ai_investigate(system, user, max_rounds=4, max_tokens=700)
    parsed = _parse_ai_json(inv["content"])
    evidence_checked = parsed.get("evidence_checked") or [t["tool"] + ": " + t["summary"] for t in inv["trail"]]

    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            INSERT INTO {PG_SCHEMA}.ai_advice_log
                (break_id, proposed_action, recommendation, confidence, reasoning,
                 risks, similar_resolved, model, latency_ms)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (break_id, proposed_action, parsed.get("recommendation", "hold"),
              parsed.get("confidence"), parsed.get("reasoning"), parsed.get("risks"),
              len(similar), AI_MODEL, inv["latency_ms"]))

    return {
        "break_id": break_id,
        "recommendation": parsed.get("recommendation"),
        "confidence": parsed.get("confidence"),
        "reasoning": parsed.get("reasoning"),
        "risks": parsed.get("risks"),
        "evidence_checked": evidence_checked,
        "investigation_trail": inv["trail"],
        "tools_used": len(inv["trail"]),
        "similar_resolved": len(similar),
        "model": AI_MODEL,
        "latency_ms": inv["latency_ms"],
    }


# =============================================================================
# Excel ingestion
# =============================================================================

REQUIRED_GL_COLUMNS = {"asset_id", "counterparty", "notional_gbp"}
REQUIRED_RISK_COLUMNS = {"asset_id", "counterparty", "risk_weight_pct"}


def _detect_feed_type(columns: list[str]) -> str:
    cols = {c.lower().strip().replace(" ", "_") for c in columns}
    # Config / reference tables first (small, distinctive schemas)
    if "rate_to_gbp" in cols or ("currency" in cols and "rate_date" in cols):
        return "fx_rates"
    if "collateral_id" in cols or "haircut_pct" in cols or "eligible" in cols:
        return "collateral_register"
    if "risk_weight_pct" in cols and ("rating" in cols or "exposure_class" in cols) and "asset_id" not in cols:
        return "risk_weight_config"
    if "counterparty" in cols and "lei" in cols and "asset_id" not in cols:
        return "counterparty_master"
    # Position tables
    if "risk_weight_pct" in cols or "rwa_amount" in cols:
        return "risk"
    if "notional_gbp" in cols or "notional" in cols or "exposure" in cols:
        return "gl"
    return "unknown"


def _normalize_cols(cols: list[str]) -> list[str]:
    return [c.strip().lower().replace(" ", "_").replace("-", "_") for c in cols]


def _parse_excel(file_bytes: bytes, file_name: str) -> dict:
    try:
        import pandas as pd  # lazy import to avoid boot dependency
    except Exception as e:
        raise HTTPException(500, f"pandas not available: {e}")
    bio = _io.BytesIO(file_bytes)
    # Read all sheets and concat or pick first non-empty
    try:
        xl = pd.read_excel(bio, sheet_name=None, dtype=object)  # all sheets
    except Exception as e:
        raise HTTPException(400, f"Could not parse Excel file: {e}")
    if not xl:
        raise HTTPException(400, "Excel file contains no sheets")
    # Use the largest sheet
    sheet_name = max(xl.keys(), key=lambda k: len(xl[k]))
    df = xl[sheet_name]
    df.columns = _normalize_cols(list(df.columns))
    feed_type = _detect_feed_type(list(df.columns))
    issues = []
    if df.duplicated(subset=["asset_id"]).any() if "asset_id" in df.columns else False:
        issues.append({"severity": "warn", "message": "Duplicate asset_id rows detected"})
    if feed_type == "gl":
        missing = REQUIRED_GL_COLUMNS - set(df.columns)
        if missing:
            issues.append({"severity": "error", "message": f"Missing required GL columns: {sorted(missing)}"})
    elif feed_type == "risk":
        missing = REQUIRED_RISK_COLUMNS - set(df.columns)
        if missing:
            issues.append({"severity": "error", "message": f"Missing required Risk columns: {sorted(missing)}"})
    elif feed_type == "unknown":
        issues.append({"severity": "warn", "message": "Feed type not auto-detected; please tag manually."})

    sample = df.head(10).where(df.notnull(), None).to_dict(orient="records")
    all_rows = df.where(df.notnull(), None).to_dict(orient="records")
    return {
        "file_name": file_name,
        "sheet_name": sheet_name,
        "row_count": len(df),
        "column_count": len(df.columns),
        "columns": list(df.columns),
        "feed_type": feed_type,
        "issues": issues,
        "sample_rows": sample,
        "all_rows": all_rows,
    }


# Alias kept for naming clarity
_parse_excel_full = _parse_excel


from fastapi import UploadFile, File, Form


@app.post("/api/uploads/excel")
async def upload_excel(file: UploadFile = File(...), actor: str = Form("anonymous")):
    try:
        return _do_upload_excel(await file.read(), file.filename or "upload.xlsx", actor)
    except HTTPException:
        raise
    except Exception as e:
        log.exception("upload_excel failed")
        raise HTTPException(500, f"upload failed: {type(e).__name__}: {e}")


def _do_upload_excel(raw: bytes, filename: str, actor: str):
    parsed = _parse_excel_full(raw, filename)
    batch_id = f"BATCH-{uuid.uuid4().hex[:12]}"
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            INSERT INTO {PG_SCHEMA}.excel_uploads
                (batch_id, file_name, feed_type, row_count, column_count, uploaded_by,
                 status, issues, sample_rows, full_rows)
            VALUES (%s,%s,%s,%s,%s,%s,'parsed',%s,%s,%s)
        """, (batch_id, parsed["file_name"], parsed["feed_type"], parsed["row_count"],
              parsed["column_count"], actor, json.dumps(parsed["issues"]),
              json.dumps(parsed["sample_rows"], default=str),
              json.dumps(parsed["all_rows"], default=str)))
    # Don't echo all_rows back; the preview uses sample_rows
    parsed.pop("all_rows", None)
    return {"batch_id": batch_id, **parsed, "status": "parsed", "uploaded_by": actor}


@app.get("/api/uploads")
def list_uploads():
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            SELECT batch_id, file_name, feed_type, row_count, column_count,
                   uploaded_by, uploaded_at, status, committed_at, issues
            FROM {PG_SCHEMA}.excel_uploads ORDER BY uploaded_at DESC LIMIT 50
        """)
        rows = cur.fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for k in ("uploaded_at", "committed_at"):
            if d.get(k):
                d[k] = d[k].isoformat()
        out.append(d)
    return out


class CommitRequest(BaseModel):
    actor: str = "anonymous"
    target_table: str | None = None   # gl_positions / risk_positions / collateral_register / lei_master
    related_break_ids: list[str] = []  # optional — which break(s) this upload is fixing
    run_detection: bool = False        # if True, kick off detection job after the MERGE


# Upload targets. Position tables (gl/risk) are corrected via the Fix-at-source
# workflow; Excel uploads are primarily for maintaining the CONFIG / reference
# tables (the golden sources detection reconciles against). The user picks the
# target explicitly in the UI.
VALID_TARGETS = {
    "gl_positions", "risk_positions",
    "fx_rates", "counterparty_master", "risk_weight_config", "collateral_register",
}
# Composite-key tables use a compound merge condition (see _merge_condition).
MERGE_KEYS = {
    "gl_positions": "asset_id", "risk_positions": "asset_id",
    "fx_rates": "currency,rate_date",
    "counterparty_master": "counterparty",
    "risk_weight_config": "risk_category,rating",
    "collateral_register": "collateral_id",
}

# Human-friendly labels + which break type each config drives (for the UI).
CONFIG_TARGET_META = {
    "fx_rates":            {"label": "FX Rates (Treasury / Market Data)",   "fixes": "FX_MISMATCH"},
    "counterparty_master": {"label": "Counterparty Master (KYC / GLEIF)",    "fixes": "LEI_MAPPING_GAP"},
    "risk_weight_config":  {"label": "Risk-Weight Config (Reg Policy)",      "fixes": "MISCLASSIFICATION"},
    "collateral_register": {"label": "Collateral Register (CMS)",            "fixes": "COLLATERAL_GAP / CRM_INELIGIBLE"},
    "gl_positions":        {"label": "GL Positions (Finance)",               "fixes": "position-level"},
    "risk_positions":      {"label": "Risk Positions (Risk Engine)",         "fixes": "position-level"},
}


@app.get("/api/config-tables")
def config_tables():
    """List the config/reference tables an Excel upload can maintain, with a
    live row count + preview so the UI can build the 'what am I uploading' picker."""
    out = []
    for tbl in ("fx_rates", "counterparty_master", "risk_weight_config", "collateral_register"):
        meta = CONFIG_TARGET_META.get(tbl, {})
        try:
            cnt = uc_query(f"SELECT COUNT(*) AS n FROM {UC_CATALOG}.{UC_SCHEMA}.{tbl}")[0]["n"]
            sample = uc_query(f"SELECT * FROM {UC_CATALOG}.{UC_SCHEMA}.{tbl} LIMIT 5")
            columns = list(sample[0].keys()) if sample else []
        except Exception as e:
            cnt, sample, columns = 0, [], []
            log.warning("config-tables: %s not readable: %s", tbl, e)
        out.append({
            "table": tbl,
            "label": meta.get("label", tbl),
            "fixes": meta.get("fixes"),
            "merge_key": MERGE_KEYS.get(tbl),
            "row_count": cnt,
            "columns": columns,
            "sample_rows": sample,
        })
    return out


@app.post("/api/uploads/{batch_id}/commit")
def commit_upload(batch_id: str, body: CommitRequest):
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT * FROM {PG_SCHEMA}.excel_uploads WHERE batch_id = %s", (batch_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "Upload batch not found")
    target = body.target_table
    if not target:
        target = {"gl": "gl_positions", "risk": "risk_positions",
                  "fx_rates": "fx_rates", "counterparty_master": "counterparty_master",
                  "risk_weight_config": "risk_weight_config",
                  "collateral_register": "collateral_register"}.get(row["feed_type"])
    if target not in VALID_TARGETS:
        raise HTTPException(400, f"target_table must be one of {sorted(VALID_TARGETS)}, got {target!r}")
    key_cols = MERGE_KEYS[target].split(",")   # supports composite keys (e.g. fx_rates)

    rows = row.get("full_rows") or row.get("sample_rows") or []
    if not rows:
        raise HTTPException(400, "Nothing to commit (no parsed rows)")

    cols = list(rows[0].keys())
    missing = [k for k in key_cols if k not in cols]
    if missing:
        raise HTTPException(400, f"Upload is missing merge key column(s) {missing} for target '{target}'.")

    full_table = f"{UC_CATALOG}.{UC_SCHEMA}.{target}"
    # Build a VALUES staging block, MERGE into target
    def quote(v):
        if v is None or v == "":
            return "NULL"
        s = str(v).replace("'", "''")
        return f"'{s}'"

    values_rows = []
    for r in rows:
        vals = ", ".join(quote(r.get(c)) for c in cols)
        values_rows.append(f"({vals})")

    select_cast = ", ".join(f"`{c}`" for c in cols)
    upsert_set = ", ".join(f"target.`{c}` = source.`{c}`" for c in cols if c not in key_cols)
    on_clause = " AND ".join(f"target.`{k}` = source.`{k}`" for k in key_cols)

    merge_sql = f"""
    MERGE INTO {full_table} AS target
    USING (
      SELECT {select_cast} FROM (VALUES {",".join(values_rows)}) AS staged({select_cast})
    ) AS source
    ON {on_clause}
    WHEN MATCHED THEN UPDATE SET {upsert_set or on_clause}
    WHEN NOT MATCHED THEN INSERT ({', '.join(f'`{c}`' for c in cols)}) VALUES ({', '.join(f'source.`{c}`' for c in cols)})
    """
    uc_query(merge_sql)

    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            UPDATE {PG_SCHEMA}.excel_uploads
            SET status='committed', committed_at=NOW(),
                target_table=%s, related_break_ids=%s
            WHERE batch_id=%s
        """, (target, body.related_break_ids or None, batch_id))

    result = {
        "batch_id": batch_id, "status": "committed",
        "target_table": full_table, "rows_merged": len(values_rows),
        "merge_key": ",".join(key_cols),
        "related_break_ids": body.related_break_ids,
    }
    if body.run_detection:
        result["detection"] = run_detection(triggered_by=f"upload:{batch_id}:{body.actor}")
    return result


# =============================================================================
# Detection job — derives breaks from real UC data, MERGE INTO reconciliation_breaks
# =============================================================================

from detection import detection_sql


def run_detection(triggered_by: str = "manual") -> dict:
    """Production detection job. Idempotent. Stable break_ids. Auto-resolves disappeared breaks."""
    run_id = uuid.uuid4().hex[:12]
    t0 = time.time()

    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            INSERT INTO {PG_SCHEMA}.detection_runs (run_id, status, triggered_by) VALUES (%s,'running',%s)
        """, (run_id, triggered_by))

    try:
        # 1. Run the detection SQL and capture rows
        sql = detection_sql(UC_CATALOG, UC_SCHEMA)
        detected = uc_query(sql)
        detected_ids = {r["break_id"] for r in detected}
        total_excess = sum(float(r.get("rwa_excess") or 0) for r in detected)

        # 2. What breaks did we know about before? (for diff)
        prev = uc_query(f"SELECT break_id FROM {UC_CATALOG}.{UC_SCHEMA}.reconciliation_breaks")
        prev_ids = {r["break_id"] for r in prev}
        new_ids = detected_ids - prev_ids
        resolved_ids = prev_ids - detected_ids

        # 3. MERGE the detected breaks into reconciliation_breaks
        # Build a VALUES INSERT then MERGE pattern
        # For simplicity, we use INSERT OVERWRITE TABLE for the active rows + keep historical rows
        # by inserting only those whose state is not terminal.
        # The cleanest production approach is INSERT OVERWRITE with a temp table, but for our scale,
        # delete-then-insert per detection is fine.

        # Build the column list and values
        cols = [
            "break_id","asset_id","counterparty","lei","sector","country","booking_entity",
            "book","currency","asset_type","notional_gbp","break_type","description",
            "gl_value","risk_value","gl_risk_category","risk_risk_category",
            "gl_risk_weight","risk_risk_weight","gl_notional_gbp","risk_notional_gbp",
            "rwa_current","rwa_correct","rwa_excess",
            "default_status","default_assignee","resolution_path","detected_date","severity",
            "sla_days","days_outstanding","sla_breached","audit_trail_json","crm_reason",
            "aggregated_exposure_gbp",
        ]

        def esc(v):
            if v is None: return "NULL"
            if isinstance(v, bool): return "TRUE" if v else "FALSE"
            if isinstance(v, (int, float)): return str(v)
            s = str(v).replace("'", "''")
            return f"'{s}'"

        # Use MERGE INTO for upsert (no deletes — resolved breaks stay in UC table,
        # they get marked Auto-Resolved via Lakebase state below)
        if detected:
            values = []
            today = time.strftime("%Y-%m-%d")
            for r in detected:
                payload = {
                    "break_id": r["break_id"], "asset_id": r["asset_id"], "counterparty": r["counterparty"],
                    "lei": r["lei"], "sector": r["sector"], "country": r["country"],
                    "booking_entity": r["booking_entity"], "book": r["book"], "currency": r["currency"],
                    "asset_type": r["asset_type"], "notional_gbp": r["notional_gbp"],
                    "break_type": r["break_type"], "description": r["description"],
                    "gl_value": r["gl_value"], "risk_value": r["risk_value"],
                    "gl_risk_category": r.get("gl_risk_category"), "risk_risk_category": r.get("risk_risk_category"),
                    "gl_risk_weight": r.get("gl_risk_weight"), "risk_risk_weight": r.get("risk_risk_weight"),
                    "gl_notional_gbp": r.get("gl_notional_gbp"), "risk_notional_gbp": r.get("risk_notional_gbp"),
                    "rwa_current": r.get("rwa_current"), "rwa_correct": r.get("rwa_correct"),
                    "rwa_excess": r.get("rwa_excess"),
                    "default_status": "Open", "default_assignee": None,
                    "resolution_path": r.get("resolution_path"), "detected_date": today,
                    "severity": r.get("severity"), "sla_days": r.get("sla_days"),
                    "days_outstanding": 0, "sla_breached": False,
                    "audit_trail_json": json.dumps([
                        {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ"), "actor": "system",
                         "event": "DETECTED", "note": f"Detection run {run_id}"}]),
                    "crm_reason": r.get("crm_reason"),
                    "aggregated_exposure_gbp": r.get("aggregated_exposure_gbp"),
                }
                vals_sql = ", ".join(esc(payload.get(c)) for c in cols)
                values.append(f"({vals_sql})")

            select_list = ", ".join(f"`{c}`" for c in cols)
            update_set = ", ".join(f"target.`{c}` = source.`{c}`" for c in cols if c != "break_id")
            insert_cols = ", ".join(f"`{c}`" for c in cols)
            insert_vals = ", ".join(f"source.`{c}`" for c in cols)
            merge_sql = f"""
            MERGE INTO {UC_CATALOG}.{UC_SCHEMA}.reconciliation_breaks AS target
            USING (
              SELECT {select_list} FROM (VALUES {",".join(values)}) AS staged({select_list})
            ) AS source
            ON target.break_id = source.break_id
            WHEN MATCHED THEN UPDATE SET {update_set}
            WHEN NOT MATCHED THEN INSERT ({insert_cols}) VALUES ({insert_vals})
            """
            uc_query(merge_sql)

        # 4. For resolved breaks (in prev but not detected), insert an Auto-Resolved
        #    Lakebase transition if not already terminal.
        if resolved_ids:
            with pg_conn() as conn, conn.cursor() as cur:
                for bid in sorted(resolved_ids):
                    cur.execute(f"SELECT state FROM {PG_SCHEMA}.break_current_state WHERE break_id = %s", (bid,))
                    row = cur.fetchone()
                    cur_state = row["state"] if row else "Open"
                    if cur_state in {"Closed", "False Positive", "Auto-Resolved (Data Corrected)"}:
                        continue
                    # Append transition
                    cur.execute(f"""
                        INSERT INTO {PG_SCHEMA}.break_transitions
                          (break_id, from_state, to_state, action, actor, payload)
                        VALUES (%s, %s, 'Auto-Resolved (Data Corrected)', 'auto_resolve', 'system', %s::jsonb)
                    """, (bid, cur_state, json.dumps({"run_id": run_id, "reason": "Break no longer detected after data correction"})))
                    cur.execute(f"""
                        INSERT INTO {PG_SCHEMA}.break_current_state (break_id, state, updated_by)
                        VALUES (%s, 'Auto-Resolved (Data Corrected)', 'system')
                        ON CONFLICT (break_id) DO UPDATE SET state=EXCLUDED.state, updated_by=EXCLUDED.updated_by, updated_at=NOW()
                    """, (bid,))

        latency_ms = int((time.time() - t0) * 1000)
        with pg_conn() as conn, conn.cursor() as cur:
            cur.execute(f"""
                UPDATE {PG_SCHEMA}.detection_runs
                SET finished_at = NOW(), status='succeeded',
                    breaks_detected = %s, breaks_new = %s, breaks_resolved = %s,
                    total_rwa_excess_gbp = %s, latency_ms = %s
                WHERE run_id = %s
            """, (len(detected_ids), len(new_ids), len(resolved_ids), total_excess, latency_ms, run_id))

        return {
            "run_id": run_id, "status": "succeeded",
            "breaks_detected": len(detected_ids),
            "breaks_new": len(new_ids),
            "breaks_resolved": len(resolved_ids),
            "total_rwa_excess_gbp": total_excess,
            "latency_ms": latency_ms,
            "new_break_ids": sorted(new_ids)[:20],
            "resolved_break_ids": sorted(resolved_ids)[:20],
        }
    except Exception as e:
        latency_ms = int((time.time() - t0) * 1000)
        log.exception("Detection run failed")
        with pg_conn() as conn, conn.cursor() as cur:
            cur.execute(f"""
                UPDATE {PG_SCHEMA}.detection_runs
                SET finished_at = NOW(), status='failed', error=%s, latency_ms=%s WHERE run_id = %s
            """, (str(e)[:500], latency_ms, run_id))
        raise HTTPException(500, f"Detection run failed: {e}")


class DetectionRequest(BaseModel):
    triggered_by: str = "manual"


@app.post("/api/detect-breaks")
def detect_breaks_endpoint(body: DetectionRequest):
    return run_detection(triggered_by=body.triggered_by)


@app.get("/api/detection-runs")
def detection_runs():
    with pg_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            SELECT run_id, started_at, finished_at, status, breaks_detected, breaks_new,
                   breaks_resolved, total_rwa_excess_gbp, triggered_by, latency_ms, error
            FROM {PG_SCHEMA}.detection_runs ORDER BY started_at DESC LIMIT 20
        """)
        rows = cur.fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for k in ("started_at", "finished_at"):
            if d.get(k): d[k] = d[k].isoformat()
        out.append(d)
    return out


# =============================================================================
# Apply-fix-to-source — re-sync the divergent risk_positions row to the GOLDEN
# CONFIG value so the break auto-resolves on the next detection run.
#
# Config tables (fx_rates, counterparty_master, risk_weight_config,
# collateral_register) are the source of truth. Each break type maps to the
# risk_positions column(s) that diverged from config; the fix sets them to the
# golden value. After the UPDATE we re-run detection: the divergence is gone,
# the break drops out, and an Auto-Resolved transition is stamped with run_id.
# (Config uploads are the OTHER lever — they fix the golden reference itself.)
# =============================================================================

# risk_positions columns each break type re-syncs to the golden value.
FIX_FIELD_MAP = {
    "COLLATERAL_GAP":     ["collateral_id", "collateral_value_gbp", "is_secured",
                           "risk_category", "exposure_class", "risk_weight_pct"],
    "MISCLASSIFICATION":  ["risk_category", "exposure_class", "risk_weight_pct"],
    "FX_MISMATCH":        ["fx_rate", "notional_gbp"],
    "MATURITY_MISMATCH":  ["maturity_date", "maturity_years"],
    "LEI_MAPPING_GAP":    ["lei"],
    "CRM_INELIGIBLE":     ["is_secured"],  # drop CRM benefit: treat as unsecured until eligibility reinstated
}


def _sql_lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return repr(v)
    s = str(v).replace("'", "''")
    return f"'{s}'"


def _positions_pair(asset_id: str) -> tuple[dict, dict]:
    gl = uc_query(f"SELECT * FROM {UC_CATALOG}.{UC_SCHEMA}.gl_positions   WHERE asset_id = %(id)s", {"id": asset_id})
    rk = uc_query(f"SELECT * FROM {UC_CATALOG}.{UC_SCHEMA}.risk_positions WHERE asset_id = %(id)s", {"id": asset_id})
    if not gl or not rk:
        raise HTTPException(404, f"positions for asset {asset_id} not found")
    return gl[0], rk[0]


def _golden_targets(bt: str, gl: dict, rk: dict) -> dict:
    """Corrected value per fixable field, sourced from the golden CONFIG tables
    (falling back to the GL position where the field is intrinsic)."""
    aid = gl["asset_id"]
    def one(sql, params=None):
        rows = uc_query(sql, params); return rows[0] if rows else {}

    if bt == "FX_MISMATCH":
        fx = one(f"SELECT rate_to_gbp FROM {UC_CATALOG}.{UC_SCHEMA}.fx_rates "
                 f"WHERE currency = %(c)s ORDER BY rate_date DESC LIMIT 1", {"c": gl.get("currency")})
        rate = fx.get("rate_to_gbp")
        notional_gbp = round((rk.get("notional_local") or 0) * rate) if rate else rk.get("notional_gbp")
        return {"fx_rate": rate, "notional_gbp": notional_gbp}

    if bt == "LEI_MAPPING_GAP":
        cm = one(f"SELECT lei FROM {UC_CATALOG}.{UC_SCHEMA}.counterparty_master "
                 f"WHERE counterparty = %(cp)s", {"cp": gl.get("counterparty")})
        return {"lei": cm.get("lei")}

    if bt == "MISCLASSIFICATION":
        rwc = one(f"SELECT risk_weight_pct, exposure_class FROM {UC_CATALOG}.{UC_SCHEMA}.risk_weight_config "
                  f"WHERE risk_category = %(rc)s AND rating = %(rt)s",
                  {"rc": gl.get("risk_category"), "rt": gl.get("rating")})
        return {"risk_category": gl.get("risk_category"),
                "exposure_class": rwc.get("exposure_class") or gl.get("exposure_class"),
                "risk_weight_pct": rwc.get("risk_weight_pct")}

    if bt == "COLLATERAL_GAP":
        cr = one(f"SELECT value_gbp FROM {UC_CATALOG}.{UC_SCHEMA}.collateral_register "
                 f"WHERE collateral_id = %(cid)s", {"cid": gl.get("collateral_id")})
        rwc = one(f"SELECT risk_weight_pct, exposure_class FROM {UC_CATALOG}.{UC_SCHEMA}.risk_weight_config "
                  f"WHERE risk_category = %(rc)s AND rating = %(rt)s",
                  {"rc": gl.get("risk_category"), "rt": gl.get("rating")})
        return {"collateral_id": gl.get("collateral_id"),
                "collateral_value_gbp": cr.get("value_gbp") or gl.get("collateral_value_gbp"),
                "is_secured": True, "risk_category": gl.get("risk_category"),
                "exposure_class": rwc.get("exposure_class") or gl.get("exposure_class"),
                "risk_weight_pct": rwc.get("risk_weight_pct") or gl.get("risk_weight_pct")}

    if bt == "CRM_INELIGIBLE":
        return {"is_secured": False}

    # MATURITY_MISMATCH — intrinsic facility attr, reconcile risk to GL master
    return {"maturity_date": gl.get("maturity_date"), "maturity_years": gl.get("maturity_years")}


def _fix_diff(b: dict) -> dict:
    """Compute the concrete before/after patch (risk vs golden) that resolves this break."""
    bt = (b.get("break_type") or "").upper()
    fields = FIX_FIELD_MAP.get(bt, [])
    result = {
        "break_id": b["break_id"], "break_type": bt, "asset_id": b.get("asset_id"),
        "target_table": "risk_positions", "merge_key": "asset_id",
        "fixable": bool(fields), "diff": [],
    }
    if not fields:
        result["reason"] = "No automated position fix for this break type."
        return result
    gl, rk = _positions_pair(b["asset_id"])
    golden = _golden_targets(bt, gl, rk)
    for f in fields:
        cur, corrected = rk.get(f), golden.get(f)
        result["diff"].append({
            "field": f,
            "current_risk": cur,
            "corrected_to": corrected,
            "changed": cur != corrected,
        })
    return result


# =============================================================================
# Reset demo — restore the app to its pristine "first fire-up" state so it can
# be re-shown to a fresh audience. Reverses every applied fix by re-injecting
# the ORIGINAL divergent values into risk_positions (these are preserved in
# reconciliation_breaks, which detection MERGEs into but never deletes), clears
# the Lakebase workflow/AI state, then re-runs detection so all breaks return
# as Open. Golden config + evidence tables are left as-is (they are reference
# data, not part of any per-break "fix").
# =============================================================================
class ResetDemoRequest(BaseModel):
    actor: str = "system"
    confirm: bool = True


@app.post("/api/reset-demo")
def reset_demo(body: ResetDemoRequest):
    if not body.confirm:
        raise HTTPException(400, "reset requires confirm=true")
    C, S = UC_CATALOG, UC_SCHEMA
    B = f"{C}.{S}.reconciliation_breaks"
    R = f"{C}.{S}.risk_positions"
    steps: list[str] = []

    def merge(where_type: str, set_clause: str, select_cols: str):
        # Dedup to ONE source row per asset_id — an asset can carry duplicate
        # break rows (legacy + sha1 twins), and Delta MERGE errors if more than
        # one source row matches a target row.
        uc_query(f"""
            MERGE INTO {R} AS r
            USING (
              SELECT * FROM (
                SELECT {select_cols},
                       ROW_NUMBER() OVER (PARTITION BY asset_id ORDER BY asset_id) AS _rn
                FROM {B} WHERE break_type = '{where_type}'
              ) WHERE _rn = 1
            ) AS s
            ON r.asset_id = s.asset_id
            WHEN MATCHED THEN UPDATE SET {set_clause}
        """)

    # 1. Re-inject the original divergence per break type (reverses apply-fix).
    #    MISCLASSIFICATION: risk weight/category diverge from reg-policy golden.
    merge("MISCLASSIFICATION",
          "r.risk_category = s.rc, r.risk_weight_pct = s.rw, "
          "r.rwa_amount = ROUND(r.notional_gbp * s.rw / 100.0, 0)",
          "asset_id, risk_risk_category AS rc, risk_risk_weight AS rw")
    steps.append("misclassification")

    #    COLLATERAL_GAP: risk dropped the collateral attachment (unsecured, 100%).
    merge("COLLATERAL_GAP",
          "r.collateral_id = NULL, r.collateral_value_gbp = 0, r.is_secured = FALSE, "
          "r.risk_category = s.rc, r.risk_weight_pct = s.rw, "
          "r.rwa_amount = ROUND(r.notional_gbp * s.rw / 100.0, 0)",
          "asset_id, risk_risk_category AS rc, risk_risk_weight AS rw")
    steps.append("collateral_gap")

    #    FX_MISMATCH: risk holds the wrong FX rate (risk_value) → wrong notional.
    merge("FX_MISMATCH",
          "r.fx_rate = s.fx, r.notional_gbp = s.ngbp, "
          "r.rwa_amount = ROUND(s.ngbp * s.rw / 100.0, 0)",
          "asset_id, CAST(risk_value AS DOUBLE) AS fx, risk_notional_gbp AS ngbp, risk_risk_weight AS rw")
    steps.append("fx_mismatch")

    #    MATURITY_MISMATCH: risk holds the pre-amendment (divergent) maturity date.
    merge("MATURITY_MISMATCH",
          "r.maturity_date = s.risk_value",
          "asset_id, risk_value")
    steps.append("maturity_mismatch")

    #    LEI_MAPPING_GAP: risk holds the placeholder/wrong LEI.
    merge("LEI_MAPPING_GAP",
          "r.lei = s.risk_value",
          "asset_id, risk_value")
    steps.append("lei_mapping_gap")

    #    CRM_INELIGIBLE: risk still treats the (ineligible) collateral as CRM-applied.
    merge("CRM_INELIGIBLE",
          "r.is_secured = TRUE",
          "asset_id")
    steps.append("crm_ineligible")

    # 1b. Restore the golden CONFIG tables from their pristine seed snapshots, so
    #     any Excel config upload (fx_rates / counterparty_master / risk_weight_config
    #     / collateral_register) is reversed too. Seeds are created once from the
    #     baseline; if a seed is missing we skip that table (reset still succeeds).
    config_restored = []
    for tbl in ("fx_rates", "counterparty_master", "risk_weight_config", "collateral_register"):
        seed = f"{C}.{S}.{tbl}_seed"
        try:
            uc_query(f"INSERT OVERWRITE {C}.{S}.{tbl} SELECT * FROM {seed}")
            config_restored.append(tbl)
        except Exception as e:
            log.warning("reset-demo: could not restore %s from seed: %s", tbl, e)

    # 2. Clear all mutable workflow + AI state in Lakebase (fresh slate; keep users).
    cleared = {}
    with pg_conn() as conn, conn.cursor() as cur:
        for tbl in ("break_transitions", "break_current_state", "comments",
                    "ai_proposals", "ai_advice_log", "detection_runs"):
            cur.execute(f"DELETE FROM {PG_SCHEMA}.{tbl}")
            cleared[tbl] = cur.rowcount

    # 3. Re-run detection so every break is re-derived fresh and Open.
    det = run_detection(triggered_by=f"reset-demo:{body.actor}")

    return {
        "ok": True,
        "reversed_fixes_for": steps,
        "config_restored": config_restored,
        "lakebase_cleared": cleared,
        "detection": {"run_id": det.get("run_id"),
                      "breaks_detected": det.get("breaks_detected"),
                      "total_rwa_excess_gbp": det.get("total_rwa_excess_gbp")},
    }


@app.get("/api/breaks/{break_id}/fix-preview")
def fix_preview(break_id: str):
    """Return the concrete data patch (before/after per field) that would clear this break.
    Read-only — nothing is written. The UI shows this diff for human confirmation."""
    b = _fetch_break_fact(break_id)
    return _fix_diff(b)


class ApplyFixRequest(BaseModel):
    actor: str
    confirm: bool = True


@app.post("/api/breaks/{break_id}/apply-fix")
def apply_fix(break_id: str, body: ApplyFixRequest):
    """Correct the underlying risk_positions row to match GL, then re-run detection.
    The break should drop out of the detected set and be auto-resolved with the run_id."""
    if not body.confirm:
        raise HTTPException(400, "apply-fix requires confirm=true")
    b = _fetch_break_fact(break_id)
    patch = _fix_diff(b)
    if not patch["fixable"]:
        raise HTTPException(400, patch.get("reason", "no automated data fix for this break type"))

    # Control gate: the source-data correction is only permitted once the
    # proposed resolution has been signed off (maker-checker). This is the
    # "apply the approved fix" step — it must not be reachable before approval.
    with pg_conn() as conn, conn.cursor() as cur:
        st = _get_current_state(cur, break_id)
    cur_state = st["state"] if st else "Open"
    if cur_state != "Approved":
        raise HTTPException(
            400,
            f"Fix can only be applied to an Approved break (current state: {cur_state}). "
            f"Route it through triage → propose → approve first.",
        )

    asset_id = b["asset_id"]
    gl, rk = _positions_pair(asset_id)
    fields = FIX_FIELD_MAP[patch["break_type"]]
    golden = _golden_targets(patch["break_type"], gl, rk)
    set_clause = ", ".join(f"`{f}` = {_sql_lit(golden.get(f))}" for f in fields)
    # Keep the derived RWA on the risk row consistent with its (now corrected) inputs.
    set_clause += ", `rwa_amount` = ROUND(`notional_gbp` * `risk_weight_pct` / 100.0, 0)"
    uc_query(
        f"UPDATE {UC_CATALOG}.{UC_SCHEMA}.risk_positions SET {set_clause} "
        f"WHERE asset_id = %(id)s", {"id": asset_id}
    )

    # Audit the correction in Lakebase WITHOUT moving the break to a terminal state,
    # so the subsequent detection run is what auto-resolves it (clean audit story:
    # data corrected by <actor> → detection run <run_id> confirmed resolution).
    with pg_conn() as conn, conn.cursor() as cur:
        st = _get_current_state(cur, break_id)
        from_state = st["state"] if st else "Open"
        cur.execute(f"""
            INSERT INTO {PG_SCHEMA}.break_transitions
              (break_id, from_state, to_state, action, actor, payload)
            VALUES (%s, %s, %s, 'apply_fix', %s, %s::jsonb)
        """, (break_id, from_state, from_state, body.actor, json.dumps({
            "target_table": "risk_positions", "asset_id": asset_id,
            "corrected_fields": [d for d in patch["diff"] if d["changed"]],
        }, default=str)))

    # Re-run the real detection job — this is what makes the break disappear for good.
    det = run_detection(triggered_by=f"apply-fix:{break_id}:{body.actor}")

    # Confirm final state + pull the full run row for the UI's "job that did the fix" card.
    with pg_conn() as conn, conn.cursor() as cur:
        st = _get_current_state(cur, break_id)
        final_state = st["state"] if st else "Open"
        cur.execute(f"""
            SELECT run_id, started_at, finished_at, status, breaks_detected, breaks_new,
                   breaks_resolved, total_rwa_excess_gbp, triggered_by, latency_ms
            FROM {PG_SCHEMA}.detection_runs WHERE run_id = %s
        """, (det["run_id"],))
        run_row = cur.fetchone()
    if run_row:
        run_row = dict(run_row)
        for k in ("started_at", "finished_at"):
            if run_row.get(k):
                run_row[k] = run_row[k].isoformat()

    return {
        "break_id": break_id,
        "asset_id": asset_id,
        "applied_fields": [d for d in patch["diff"] if d["changed"]],
        "auto_resolved": final_state == "Auto-Resolved (Data Corrected)",
        "final_state": final_state,
        "detection_run": run_row or {"run_id": det["run_id"]},
        "detection": det,
    }


# ---------- Static bundle ----------
if DIST_DIR.exists():
    assets_dir = DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/", include_in_schema=False)
    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str = ""):
        if path.startswith("api/"):
            raise HTTPException(404)
        file = DIST_DIR / path
        if file.is_file():
            return FileResponse(file)
        return FileResponse(DIST_DIR / "index.html")
