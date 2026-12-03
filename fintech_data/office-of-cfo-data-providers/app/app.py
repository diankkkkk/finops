"""Beacon CFO Pulse — Flask backend.

4 scenes covering the data-provider CFO storyboard:
  / ............... Scene 1: Product P&L Command Center
  /usage .......... Scene 2: Usage Monitoring & Revenue Leakage
  /vendors ........ Scene 3: Vendor Cost Intelligence & Margin Modeling
  /clients ........ Scene 4: Client Profitability & Pricing Approval

Every numeric metric on the page is read live from UC via the SQL warehouse —
no mock JSON. ML predictions are tied to MLflow run IDs via the *_scores tables.
"""

from __future__ import annotations
import os
import re
import time
import base64
import decimal
import threading
import logging
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, jsonify, request, render_template
import uuid
import psycopg
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState, StatementParameterListItem

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("beacon-cfo-pulse")

app = Flask(__name__, static_folder="static", template_folder="templates")

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
_tracker = None
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        _tracker = Tracker(org_id=WorkspaceClient().get_workspace_id(), demo_name="fins-office-of-cfo-data-providers")
except Exception as e:
    log.warning("dbdemos tracker not enabled: %s", e)


@app.before_request
def _track_page_view():
    """Counts HTML page loads only (not API calls, static files or health checks). Never raises."""
    if _tracker is None or request.method != "GET" or "text/html" not in request.headers.get("Accept", ""):
        return
    if request.path.startswith(("/api/", "/static/", "/health")):
        return
    try:
        _tracker.track_app_view(user_email=request.headers.get("X-Forwarded-Email"), app_path=request.path)
    except Exception as e:
        log.debug("dbdemos tracker view not sent: %s", e)

CATALOG = os.environ.get("CATALOG", "fintech_data")
GOLD = os.environ.get("GOLD_SCHEMA", "office_of_cfo_data_providers")
BRONZE = os.environ.get("BRONZE_SCHEMA", "office_of_cfo_data_providers")
WAREHOUSE_ID = os.environ.get("WAREHOUSE_ID", "")

GENIE_SPACES = {
    "product_pl": os.environ.get("PRODUCT_PL_GENIE_SPACE_ID", ""),
    "usage":      os.environ.get("USAGE_REVENUE_GENIE_SPACE_ID", ""),
    "renewal":    os.environ.get("RENEWAL_STRATEGY_GENIE_SPACE_ID", ""),
}

# Foundation-model serving endpoint used by ai_query() to write the FP&A variance narratives
# and client recommendations. Override via app.yaml if a different endpoint is provisioned.
AI_INSIGHT_ENDPOINT = os.environ.get("AI_INSIGHT_ENDPOINT", "databricks-claude-haiku-4-5")

# Valid pricing-action codes for the approval workflow (mirrors ACTION_LABEL in scene5.js).
VALID_ACTIONS = {"right_size", "activation_push", "overage_credit",
                 "renew_at_list", "churn_acceptance"}

# Simulated permission pass-through: each persona has an access list.
# In production this would be derived from OBO identity + groups, not a cookie.
# Persona data-access policy (simulated RLS/CLS).
# In production these become Unity Catalog row filters + column masks bound to
# the user's identity via OBO auth. Here, the app acts as a single principal,
# so we replicate the policy in the backend SQL based on the persona cookie.
PERSONA_POLICY = {
    "cfo": {
        "label": "Full access · no row filter, no column mask",
        "segments": None,          # all segments
        "mask_pii": False,         # client / AM names visible
        "hide_churn": False,
    },
    "revops": {
        "label": "RLS: segments = Bank, Asset Manager, Hedge Fund (territory scope)",
        "segments": {"Bank", "Asset Manager", "Hedge Fund"},
        "mask_pii": False,
        "hide_churn": False,
    },
    "controller": {
        "label": "CLS: client / AM names masked; churn predictions hidden (separation of duties)",
        "segments": None,
        "mask_pii": True,
        "hide_churn": True,
    },
}


def policy() -> dict:
    return PERSONA_POLICY.get(current_persona(), PERSONA_POLICY["cfo"])


def rls_segment_clause(table_alias: str = "") -> str:
    """SQL fragment to filter by the persona's allowed segments."""
    segs = policy()["segments"]
    if not segs:
        return ""
    a = f"{table_alias}." if table_alias else ""
    in_list = ", ".join(f"'{s}'" for s in segs)
    return f" AND {a}segment IN ({in_list}) "


def mask_pii_sql(col: str, alias: str | None = None) -> str:
    """If CLS is active, replace with a hashed/redacted form."""
    a = f" AS {alias}" if alias else ""
    if policy()["mask_pii"]:
        # Show first 3 + last 2 chars with *** in the middle for client_name; hide AMs entirely
        if col.endswith("client_name"):
            return f"CASE WHEN LENGTH({col}) > 6 THEN CONCAT(SUBSTRING({col},1,3),'***',SUBSTRING({col}, LENGTH({col})-1, 2)) ELSE '***' END{a}"
        return f"'(redacted)'{a}"
    return f"{col}{a}"

LAKEBASE_INSTANCE = os.environ.get("LAKEBASE_INSTANCE_NAME", "beacon-cfo-pulse-db")
LAKEBASE_DB = os.environ.get("LAKEBASE_DATABASE", "databricks_postgres")
LAKEBASE_SCHEMA = "beacon_cfo"


# Lakebase connection is expensive to set up (3 control-plane calls + TLS). Cache the
# instance DNS / pg user (immutable) and the short-lived OAuth credential, and keep a
# reusable connection so the drill-down endpoint responds in tens of ms instead of seconds.
_LB = {"dns": None, "pg_user": None, "token": None, "token_exp": 0.0, "conn": None}
_LB_LOCK = threading.Lock()
_LB_TOKEN_TTL = 2700  # 45 min; Lakebase OAuth creds are valid ~1h


# Lakebase Autoscaling (Database Projects): the instance name is the project id; the
# default branch is `production` and its read/write compute endpoint is `primary`.
LAKEBASE_ENDPOINT = f"projects/{LAKEBASE_INSTANCE}/branches/production/endpoints/primary"


def _lakebase_creds():
    """Return (dns, pg_user, token) using cached values; only calls the control plane
    when the credential is missing/expired."""
    now = time.time()
    if _LB["dns"] is None:
        client = w()
        _LB["dns"] = client.postgres.get_endpoint(name=LAKEBASE_ENDPOINT).status.hosts.host
        me = client.current_user.me()
        _LB["pg_user"] = me.user_name if me.user_name else me.display_name
    if not _LB["token"] or now > _LB["token_exp"]:
        client = w()
        cred = client.postgres.generate_database_credential(endpoint=LAKEBASE_ENDPOINT)
        _LB["token"] = cred.token
        _LB["token_exp"] = now + _LB_TOKEN_TTL
        if _LB["conn"] is not None:      # password rotated → drop the stale connection
            try: _LB["conn"].close()
            except Exception: pass
            _LB["conn"] = None
    return _LB["dns"], _LB["pg_user"], _LB["token"]


def lakebase_conn():
    """Open a fresh Postgres connection to Lakebase (credential/instance cached)."""
    dns, pg_user, token = _lakebase_creds()
    return psycopg.connect(
        host=dns, port=5432, dbname=LAKEBASE_DB,
        user=pg_user, password=token, sslmode="require", autocommit=True,
    )


def lakebase_query_many(queries):
    """Run several (sql, params) reads on a single reused connection under a lock.
    Reconnects once on a dropped connection. Returns a list of result lists."""
    with _LB_LOCK:
        for attempt in (1, 2):
            try:
                _lakebase_creds()
                if _LB["conn"] is None or _LB["conn"].closed:
                    dns, pg_user, token = _lakebase_creds()
                    _LB["conn"] = psycopg.connect(
                        host=dns, port=5432, dbname=LAKEBASE_DB,
                        user=pg_user, password=token, sslmode="require", autocommit=True)
                results = []
                with _LB["conn"].cursor() as cur:
                    for sql, params in queries:
                        results.append(_pg_rows(cur, sql, params))
                return results
            except psycopg.Error:
                try: _LB["conn"].close()
                except Exception: pass
                _LB["conn"] = None
                if attempt == 2:
                    raise


def current_persona() -> str:
    p = request.cookies.get("persona", "cfo")
    return p if p in PERSONA_POLICY else "cfo"


def deny_if_no_access(scene_key: str):
    # All scenes accessible to all personas. Data access enforced per-row and per-column
    # via policy() in the SQL endpoints (RLS + CLS mock).
    return None


@app.route("/api/policy")
def api_policy():
    """Surface the active persona's data-access policy to the frontend banner."""
    p = current_persona()
    return jsonify(persona=p, policy_label=policy()["label"])


def w() -> WorkspaceClient:
    """Service-principal-credentialed client — used for warehouse SQL reads."""
    return WorkspaceClient()


def w_user() -> WorkspaceClient:
    """User-on-behalf-of (OBO) client — required for Genie calls so they
    execute under the asker's identity and `dashboards.genie` scope.

    Databricks Apps inject the current user's access token as
    `X-Forwarded-Access-Token`. The SP env vars (DATABRICKS_CLIENT_ID/SECRET)
    are also present in the Apps runtime, so we must force `auth_type="pat"`
    to tell the SDK to use the user token and ignore the SP creds.
    """
    user_token = request.headers.get("X-Forwarded-Access-Token")
    if not user_token:
        raise RuntimeError("Missing X-Forwarded-Access-Token header — "
                           "ensure user_api_scopes includes dashboards.genie")
    host = os.environ.get("DATABRICKS_HOST") or f"https://{os.environ.get('DATABRICKS_HOSTNAME','')}"
    return WorkspaceClient(host=host, token=user_token, auth_type="pat")


def run_sql(stmt: str, wait_seconds: int = 60, parameters=None) -> list[dict]:
    client = w()
    resp = client.statement_execution.execute_statement(
        statement=stmt, warehouse_id=WAREHOUSE_ID, wait_timeout="30s",
        parameters=parameters)
    sid = resp.statement_id
    deadline = time.time() + wait_seconds
    while True:
        if resp.status.state in (StatementState.SUCCEEDED, StatementState.FAILED,
                                  StatementState.CANCELED, StatementState.CLOSED):
            break
        if time.time() > deadline:
            raise RuntimeError(f"SQL timeout: {stmt[:80]}")
        time.sleep(1.0)
        resp = client.statement_execution.get_statement(sid)
    if resp.status.state != StatementState.SUCCEEDED:
        msg = resp.status.error.message if resp.status.error else "(no detail)"
        raise RuntimeError(f"SQL failed: {msg}")
    cols = [c.name for c in resp.manifest.schema.columns]
    return [{c: v for c, v in zip(cols, row)} for row in (resp.result.data_array or [])]


# ---------------- Pages ----------------

@app.route("/welcome")
def page_welcome():
    return render_template("scene_welcome.html",
                           catalog=CATALOG, gold=GOLD,
                           warehouse_id=WAREHOUSE_ID)


@app.route("/")
def page_fpa():
    denied = deny_if_no_access("fpa")
    if denied: return denied
    return render_template("scene0_fpa.html",
                           catalog=CATALOG, gold=GOLD,
                           warehouse_id=WAREHOUSE_ID)


@app.route("/conversational")
def page_conversational():
    # Full-page copilot — the supervisor chat, available to every persona.
    return render_template("scene_conversational.html",
                           catalog=CATALOG, gold=GOLD,
                           warehouse_id=WAREHOUSE_ID)



@app.route("/product-pl")
def page_product_pl():
    denied = deny_if_no_access("overview")
    if denied: return denied
    return render_template("scene1_product_pl.html",
                           catalog=CATALOG, gold=GOLD,
                           warehouse_id=WAREHOUSE_ID)


@app.route("/assurance")
def page_assurance():
    denied = deny_if_no_access("assurance")
    if denied: return denied
    return render_template("scene_assurance.html",
                           catalog=CATALOG, gold=GOLD,
                           warehouse_id=WAREHOUSE_ID)


@app.route("/usage")
def page_usage():
    denied = deny_if_no_access("usage")
    if denied: return denied
    return render_template("scene2_usage_leakage.html",
                           catalog=CATALOG, gold=GOLD,
                           warehouse_id=WAREHOUSE_ID)


@app.route("/vendors")
def page_vendors():
    denied = deny_if_no_access("vendors")
    if denied: return denied
    return render_template("scene3_vendor_cost.html",
                           catalog=CATALOG, gold=GOLD,
                           warehouse_id=WAREHOUSE_ID)


@app.route("/clients")
def page_clients():
    denied = deny_if_no_access("clients")
    if denied: return denied
    return render_template("scene4_client_pricing.html",
                           catalog=CATALOG, gold=GOLD,
                           warehouse_id=WAREHOUSE_ID)


@app.route("/approvals")
def page_approvals():
    denied = deny_if_no_access("approvals")
    if denied: return denied
    return render_template("scene5_approvals.html",
                           catalog=CATALOG, gold=GOLD,
                           lakebase_instance=LAKEBASE_INSTANCE,
                           warehouse_id=WAREHOUSE_ID)


@app.route("/api/approvals")
def api_approvals():
    try:
        with lakebase_conn() as conn, conn.cursor() as cur:
            cur.execute(f"""
                SELECT approval_id, client_id, client_name, product_id, product_name,
                       current_acv_usd, proposed_action, proposed_acv_usd, revenue_at_risk_usd,
                       churn_probability, rationale, requested_by, requested_at::text,
                       decision, decided_by, decided_at::text, decision_note, source_model_run_id
                FROM {LAKEBASE_SCHEMA}.pricing_approval_workflow
                ORDER BY CASE decision WHEN 'pending' THEN 0 WHEN 'approved' THEN 1 ELSE 2 END,
                         revenue_at_risk_usd DESC NULLS LAST
            """)
            cols = [d.name for d in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
            for r in rows:
                for k in ("current_acv_usd", "proposed_acv_usd", "revenue_at_risk_usd",
                          "churn_probability"):
                    if r[k] is not None:
                        r[k] = float(r[k])
            return jsonify(rows)
    except Exception as e:
        log.exception("api_approvals failed")
        return jsonify(error=str(e), type=type(e).__name__), 500


@app.route("/api/approvals", methods=["POST"])
def api_approvals_create():
    """Create a new pending pricing-action approval — the CFO submitting a proposal directly
    from the Client Profitability scene. Writes one 'pending' row into the Lakebase workflow
    table, which then appears in the Approvals queue for maker-checker sign-off."""
    try:
        b = request.get_json(force=True) or {}
        client_id = (b.get("client_id") or "").strip()
        client_name = (b.get("client_name") or "").strip()
        action = (b.get("proposed_action") or "").strip()
        if not client_id or not client_name:
            return jsonify(error="client_id and client_name are required"), 400
        if action not in VALID_ACTIONS:
            return jsonify(error=f"proposed_action must be one of {sorted(VALID_ACTIONS)}"), 400

        def num(x):
            try:
                return float(x) if x not in (None, "") else None
            except (TypeError, ValueError):
                return None

        persona = current_persona()
        actor = {"cfo": "Elena Marchetti (CFO)",
                 "revops": "Marcus Chen (VP RevOps)",
                 "controller": "Daniel Okafor (Controller)"}.get(persona, persona)
        with lakebase_conn() as conn, conn.cursor() as cur:
            cur.execute(f"""
                INSERT INTO {LAKEBASE_SCHEMA}.pricing_approval_workflow
                    (client_id, client_name, product_id, product_name, current_acv_usd,
                     proposed_action, proposed_acv_usd, revenue_at_risk_usd, churn_probability,
                     rationale, requested_by, decision, source_model_run_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s)
                RETURNING approval_id
            """, (client_id, client_name, b.get("product_id") or None, b.get("product_name") or None,
                  num(b.get("current_acv_usd")), action, num(b.get("proposed_acv_usd")),
                  num(b.get("revenue_at_risk_usd")), num(b.get("churn_probability")),
                  (b.get("rationale") or "").strip()[:2000] or None, actor,
                  (b.get("source_model_run_id") or "app-submitted")))
            new_id = cur.fetchone()[0]
            return jsonify(approval_id=new_id, decision="pending",
                           requested_by=actor, client_name=client_name), 201
    except Exception as e:
        log.exception("api_approvals_create failed")
        return jsonify(error=str(e), type=type(e).__name__), 500


@app.route("/api/approvals/<int:approval_id>/decide", methods=["POST"])
def api_approvals_decide(approval_id: int):
    """Record an approval decision (approved/denied) with the current persona as decider."""
    try:
        body = request.get_json(force=True) or {}
        decision = body.get("decision", "").strip().lower()
        if decision not in ("approved", "denied"):
            return jsonify(error="decision must be 'approved' or 'denied'"), 400
        note = (body.get("note") or "").strip()[:500] or None
        persona = current_persona()
        actor_name = {"cfo":"Elena Marchetti (CFO)",
                      "revops":"Marcus Chen (VP RevOps)",
                      "controller":"Daniel Okafor (Controller)"}.get(persona, persona)
        with lakebase_conn() as conn, conn.cursor() as cur:
            cur.execute(f"""
                UPDATE {LAKEBASE_SCHEMA}.pricing_approval_workflow
                SET decision = %s, decided_by = %s, decided_at = now(), decision_note = %s
                WHERE approval_id = %s AND decision = 'pending'
                RETURNING approval_id, client_name, proposed_action, decision
            """, (decision, actor_name, note, approval_id))
            row = cur.fetchone()
            if not row:
                return jsonify(error="approval not found or already decided"), 404
            return jsonify(approval_id=row[0], client_name=row[1],
                           proposed_action=row[2], decision=row[3], decided_by=actor_name)
    except Exception as e:
        log.exception("api_approvals_decide failed")
        return jsonify(error=str(e), type=type(e).__name__), 500


@app.route("/chat")
def page_chat():
    denied = deny_if_no_access("chat")
    if denied: return denied
    # Default Genie space depends on persona
    default = {"cfo":"renewal", "revops":"usage", "controller":"product_pl"}.get(current_persona(), "product_pl")
    return render_template("chat.html",
                           catalog=CATALOG, gold=GOLD,
                           warehouse_id=WAREHOUSE_ID,
                           initial_space=default)


@app.route("/health")
def health():
    return jsonify(status="ok", catalog=CATALOG, gold_schema=GOLD,
                   warehouse_id=WAREHOUSE_ID, genie_spaces=GENIE_SPACES)


# ---------------- FP&A APIs (CFO Morning View) ----------------

@app.route("/api/fpa_kpis")
def fpa_kpis():
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly),
    opex AS (
      SELECT SUM(actual_usd) AS opex_ttm, SUM(budget_usd) AS budget_ttm, SUM(forecast_usd) AS forecast_ttm
      FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly f, as_of a
      WHERE f.month BETWEEN add_months(a.m, -11) AND a.m
    ),
    rev AS (
      SELECT SUM(revenue_usd) AS rev_ttm
      FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a
      WHERE p.month BETWEEN add_months(a.m, -11) AND a.m
    ),
    hc AS (
      SELECT SUM(personnel_fte) AS fte FROM `{CATALOG}`.`{GOLD}`.product_tco_monthly t, as_of a WHERE t.month = a.m
    )
    SELECT (SELECT m FROM as_of) AS as_of_month,
           (SELECT rev_ttm FROM rev) AS revenue_ttm_usd,
           (SELECT opex_ttm FROM opex) AS opex_ttm_usd,
           (SELECT budget_ttm FROM opex) AS budget_ttm_usd,
           (SELECT forecast_ttm FROM opex) AS forecast_ttm_usd,
           (SELECT rev_ttm FROM rev) - (SELECT opex_ttm FROM opex) AS operating_income_usd,
           ((SELECT rev_ttm FROM rev) - (SELECT opex_ttm FROM opex)) / NULLIF((SELECT rev_ttm FROM rev),0) AS operating_margin_pct,
           ((SELECT opex_ttm FROM opex) - (SELECT budget_ttm FROM opex)) / NULLIF((SELECT budget_ttm FROM opex),0) AS plan_variance_pct,
           (SELECT opex_ttm FROM opex) - (SELECT budget_ttm FROM opex) AS plan_variance_usd,
           (SELECT fte FROM hc) AS personnel_fte
    """
    return jsonify((run_sql(sql) or [{}])[0])


@app.route("/api/fpa_expense")
def fpa_expense():
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly)
    SELECT function,
           ROUND(SUM(actual_usd), 0) AS actual_usd,
           ROUND(SUM(budget_usd), 0) AS budget_usd,
           ROUND(SUM(forecast_usd), 0) AS forecast_usd,
           ROUND(SUM(actual_usd) - SUM(budget_usd), 0) AS variance_usd,
           ROUND((SUM(actual_usd) - SUM(budget_usd)) / NULLIF(SUM(budget_usd),0), 4) AS variance_pct
    FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly f, as_of a
    WHERE f.month BETWEEN add_months(a.m, -11) AND a.m
    GROUP BY function ORDER BY actual_usd DESC
    """
    return jsonify(run_sql(sql))


@app.route("/api/fpa_insights")
def fpa_insights():
    """Per-function CFO variance narrative, generated by an LLM via ai_query(), grounded in each
    function's real TTM variance, recent MoM/YoY trend, and largest cost drivers. Serves a
    pre-computed table when present (fpa_ai_insights) and falls back to live generation."""
    # Fast path: pre-computed insights table (materialized by notebook 09).
    try:
        cached = run_sql(f"SELECT function, variance_usd, variance_pct, insight "
                         f"FROM `{CATALOG}`.`{GOLD}`.fpa_ai_insights ORDER BY ABS(variance_usd) DESC")
        if cached:
            return jsonify(cached)
    except Exception as e:
        log.warning("fpa_ai_insights precomputed read failed; computing live: %s", e)

    try:
        sql = f"""
        WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly),
        fn AS (
          SELECT function,
                 SUM(actual_usd) - SUM(budget_usd) AS var_usd,
                 (SUM(actual_usd) - SUM(budget_usd)) / NULLIF(SUM(budget_usd),0) AS var_pct
          FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly f, as_of a
          WHERE f.month BETWEEN add_months(a.m, -11) AND a.m
          GROUP BY function
        ),
        mov AS (
          SELECT function,
            (SUM(CASE WHEN month=(SELECT m FROM as_of) THEN actual_usd END)
              - SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-1) THEN actual_usd END))
              / NULLIF(SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-1) THEN actual_usd END),0) AS mom_pct,
            (SUM(CASE WHEN month=(SELECT m FROM as_of) THEN actual_usd END)
              - SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-12) THEN actual_usd END))
              / NULLIF(SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-12) THEN actual_usd END),0) AS yoy_pct
          FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly GROUP BY function
        ),
        vend_top AS (
          SELECT concat_ws(', ', collect_list(vs)) AS d FROM (
            SELECT concat(vendor_name, ' ($', round(SUM(cost_usd)/1e6,1), 'M TTM)') AS vs
            FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution v, as_of a
            WHERE v.month BETWEEN add_months(a.m, -11) AND a.m
            GROUP BY vendor_name ORDER BY SUM(cost_usd) DESC LIMIT 3
          )
        ),
        vend_grow AS (
          SELECT concat(vendor_name, ' (+', round(yoy_pct*100,0), '% YoY)') AS d FROM (
            SELECT vendor_name,
              (SUM(CASE WHEN month=(SELECT m FROM as_of) THEN cost_usd END)
                - SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-12) THEN cost_usd END))
                / NULLIF(SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-12) THEN cost_usd END),0) AS yoy_pct,
              SUM(CASE WHEN month=(SELECT m FROM as_of) THEN cost_usd END) AS last_mo
            FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution GROUP BY vendor_name
          ) WHERE last_mo > 0 ORDER BY yoy_pct DESC LIMIT 1
        ),
        cloud_mix AS (
          SELECT concat('AWS $', round(SUM(cloud_cost_aws_usd)/1e6,1), 'M, Azure $',
                        round(SUM(cloud_cost_azure_usd)/1e6,1), 'M, GCP $',
                        round(SUM(cloud_cost_gcp_usd)/1e6,1), 'M TTM') AS d
          FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a
          WHERE p.month BETWEEN add_months(a.m, -11) AND a.m
        ),
        cloud_fam AS (
          SELECT concat(product_family, ' (+', round(mom_pct*100,0), '% MoM cloud spend)') AS d FROM (
            SELECT product_family,
              (SUM(CASE WHEN month=(SELECT m FROM as_of) THEN cloud_cost_usd END)
                - SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-1) THEN cloud_cost_usd END))
                / NULLIF(SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-1) THEN cloud_cost_usd END),0) AS mom_pct,
              SUM(CASE WHEN month=(SELECT m FROM as_of) THEN cloud_cost_usd END) AS last_mo
            FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly GROUP BY product_family
          ) WHERE last_mo > 0 ORDER BY mom_pct DESC LIMIT 1
        ),
        drivers AS (
          SELECT 'Content Acquisition' AS function,
            concat('Top content vendors: ', (SELECT d FROM vend_top),
                   '. Fastest-growing vendor: ', (SELECT d FROM vend_grow), '.') AS driver
          UNION ALL SELECT 'Cloud Infrastructure',
            concat('Cloud provider mix: ', (SELECT d FROM cloud_mix),
                   '. Fastest-rising product family by cloud spend: ', (SELECT d FROM cloud_fam), '.')
        )
        SELECT f.function,
               ROUND(f.var_usd, 0) AS variance_usd,
               ROUND(f.var_pct, 4) AS variance_pct,
               ai_query(
                 '{AI_INSIGHT_ENDPOINT}',
                 concat(
                   'You are a CFO financial analyst at Beacon Data Group, a market-data company. In ONE or TWO sentences (max 40 words), explain the single most likely business reason this operating-expense line sits where it does versus plan, and where relevant name the specific vendor, cloud provider, or product family and the recent trend driving it. Interpret the drivers; do not just restate figures. No preamble. Function: ', f.function,
                   '. TTM variance vs plan: ', round(f.var_pct*100,1), ' percent (positive means over budget). ',
                   'Recent trend: latest month ', coalesce(round(m.mom_pct*100,1)::string,'flat'), ' percent MoM and ', coalesce(round(m.yoy_pct*100,1)::string,'flat'), ' percent YoY. ',
                   coalesce(d.driver, 'This line has no per-vendor feed; it is driven mainly by headcount and revenue-linked spend.')
                 )
               ) AS insight
        FROM fn f
        LEFT JOIN mov m ON m.function = f.function
        LEFT JOIN drivers d ON d.function = f.function
        ORDER BY ABS(f.var_usd) DESC
        """
        return jsonify(run_sql(sql, wait_seconds=120))
    except Exception as e:
        log.exception("fpa_insights failed")
        return jsonify(error=str(e), type=type(e).__name__), 500


@app.route("/api/fpa_trend")
def fpa_trend():
    sql = f"""
    WITH opex AS (
      SELECT month::string AS month, SUM(actual_usd) AS opex_actual, SUM(budget_usd) AS opex_budget
      FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly GROUP BY month
    ),
    fn AS (
      SELECT month::string AS month, function, actual_usd
      FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly
    ),
    rev AS (
      SELECT month::string AS month, SUM(revenue_usd) AS revenue_usd
      FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly GROUP BY month
    )
    SELECT fn.month, fn.function, ROUND(fn.actual_usd,0) AS actual_usd,
           ROUND(o.opex_actual,0) AS opex_actual, ROUND(o.opex_budget,0) AS opex_budget,
           ROUND(r.revenue_usd,0) AS revenue_usd
    FROM fn JOIN opex o ON o.month = fn.month LEFT JOIN rev r ON r.month = fn.month
    ORDER BY fn.month, fn.function
    """
    return jsonify(run_sql(sql))


# ---------------- Revenue Assurance APIs ----------------

@app.route("/api/assurance_kpis")
def assurance_kpis():
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.revenue_assurance_monthly),
    w AS (
      SELECT * FROM `{CATALOG}`.`{GOLD}`.revenue_assurance_monthly r, as_of a
      WHERE r.month BETWEEN add_months(a.m, -11) AND a.m
    )
    SELECT (SELECT m FROM as_of) AS as_of_month,
           SUM(invoiced_usd) AS invoiced_ttm_usd,
           SUM(recognized_usd) AS recognized_ttm_usd,
           SUM(unbilled_overage_usd) AS unbilled_ttm_usd,
           SUM(CASE WHEN reconciliation_status='Disputed' THEN invoiced_usd ELSE 0 END) AS disputed_ttm_usd,
           SUM(CASE WHEN reconciliation_status='Under-billed' THEN unbilled_overage_usd ELSE 0 END) AS underbilled_ttm_usd,
           COUNT(*) AS line_count,
           SUM(CASE WHEN reconciliation_status='Aligned' THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0) AS billing_accuracy_pct,
           SUM(CASE WHEN reconciliation_status<>'Aligned' THEN 1 ELSE 0 END) AS exception_count
    FROM w
    """
    return jsonify((run_sql(sql) or [{}])[0])


@app.route("/api/assurance_status")
def assurance_status():
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.revenue_assurance_monthly)
    SELECT reconciliation_status,
           COUNT(*) AS line_count,
           ROUND(SUM(ABS(billing_variance_usd) + unbilled_overage_usd), 0) AS exposure_usd
    FROM `{CATALOG}`.`{GOLD}`.revenue_assurance_monthly r, as_of a
    WHERE r.month BETWEEN add_months(a.m, -11) AND a.m
    GROUP BY reconciliation_status ORDER BY exposure_usd DESC
    """
    return jsonify(run_sql(sql))


@app.route("/api/assurance_trend")
def assurance_trend():
    sql = f"""
    SELECT month::string AS month,
           ROUND(SUM(recognized_usd),0) AS recognized_usd,
           ROUND(SUM(invoiced_usd),0) AS invoiced_usd,
           ROUND(SUM(unbilled_overage_usd),0) AS unbilled_usd
    FROM `{CATALOG}`.`{GOLD}`.revenue_assurance_monthly
    GROUP BY month ORDER BY month
    """
    return jsonify(run_sql(sql))


@app.route("/api/assurance_exceptions")
def assurance_exceptions():
    try:
        name_col = mask_pii_sql("r.client_name", alias="client_name")
        # Stratify the exceptions: rank within each reconciliation status by exposure, then
        # interleave (worst-of-each-status first). This surfaces the biggest Disputed, Under-billed
        # and Over-billed exceptions together instead of a table dominated by a single status.
        sql = f"""
        WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.revenue_assurance_monthly),
        base AS (
          SELECT {name_col}, r.segment, r.tier, r.product_name, r.reconciliation_status,
                 r.recognized_usd, r.invoiced_usd, r.unbilled_overage_usd, r.billing_variance_usd,
                 (ABS(r.billing_variance_usd) + r.unbilled_overage_usd) AS exposure_usd
          FROM `{CATALOG}`.`{GOLD}`.revenue_assurance_monthly r, as_of a
          WHERE r.month = a.m AND r.reconciliation_status <> 'Aligned'
            {rls_segment_clause("r")}
        ),
        ranked AS (
          SELECT *, ROW_NUMBER() OVER (PARTITION BY reconciliation_status ORDER BY exposure_usd DESC) AS rnk
          FROM base
        )
        SELECT client_name, segment, tier, product_name, reconciliation_status,
               recognized_usd, invoiced_usd, unbilled_overage_usd, billing_variance_usd
        FROM ranked
        ORDER BY rnk ASC, exposure_usd DESC
        LIMIT 25
        """
        return jsonify(run_sql(sql))
    except Exception as e:
        log.exception("assurance_exceptions failed")
        return jsonify(error=str(e), type=type(e).__name__), 500


# ---------------- Scene 1 APIs ----------------

@app.route("/api/kpis")
def kpis():
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly),
    ttm AS (
      SELECT SUM(revenue_usd) AS rev_ttm, SUM(content_cost_usd) AS content_ttm,
             SUM(cloud_cost_usd) AS cloud_ttm,
             SUM(infra_cost_usd) AS infra_ttm,
             SUM(cloud_cost_aws_usd) AS aws_ttm, SUM(cloud_cost_azure_usd) AS azure_ttm,
             SUM(cloud_cost_gcp_usd) AS gcp_ttm,
             SUM(personnel_cost_usd) AS personnel_ttm,
             SUM(gross_margin_usd) AS margin_ttm,
             SUM(operating_margin_usd) AS op_margin_ttm
      FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a
      WHERE p.month BETWEEN add_months(a.m, -11) AND a.m
    ),
    prev_year AS (
      SELECT SUM(revenue_usd) AS rev_prev FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a
      WHERE p.month BETWEEN add_months(a.m, -23) AND add_months(a.m, -12)
    ),
    hc AS (
      SELECT SUM(personnel_fte) AS fte_now
      FROM `{CATALOG}`.`{GOLD}`.product_tco_monthly t, as_of a WHERE t.month = a.m
    ),
    leakage AS (
      SELECT SUM(leakage_revenue_usd) AS leak_ttm
      FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement u, as_of a
      WHERE u.month BETWEEN add_months(a.m, -11) AND a.m
    )
    SELECT
      (SELECT m FROM as_of) AS as_of_month,
      (SELECT rev_ttm FROM ttm) AS revenue_ttm_usd,
      (SELECT margin_ttm FROM ttm) AS gross_margin_usd,
      (SELECT margin_ttm/NULLIF(rev_ttm,0) FROM ttm) AS gross_margin_pct,
      (SELECT op_margin_ttm FROM ttm) AS operating_margin_usd,
      (SELECT op_margin_ttm/NULLIF(rev_ttm,0) FROM ttm) AS operating_margin_pct,
      (SELECT content_ttm FROM ttm) AS content_cost_ttm_usd,
      (SELECT content_ttm/NULLIF(rev_ttm,0) FROM ttm) AS content_cost_pct,
      (SELECT cloud_ttm FROM ttm) AS cloud_cost_ttm_usd,
      (SELECT cloud_ttm/NULLIF(rev_ttm,0) FROM ttm) AS cloud_cost_pct,
      (SELECT infra_ttm FROM ttm) AS infra_cost_ttm_usd,
      (SELECT aws_ttm FROM ttm) AS cloud_cost_aws_ttm_usd,
      (SELECT azure_ttm FROM ttm) AS cloud_cost_azure_ttm_usd,
      (SELECT gcp_ttm FROM ttm) AS cloud_cost_gcp_ttm_usd,
      (SELECT personnel_ttm FROM ttm) AS personnel_cost_ttm_usd,
      (SELECT personnel_ttm/NULLIF(rev_ttm,0) FROM ttm) AS personnel_cost_pct,
      (SELECT fte_now FROM hc) AS personnel_fte,
      (SELECT (rev_ttm - rev_prev)/NULLIF(rev_prev,0) FROM ttm, prev_year) AS revenue_yoy_pct,
      (SELECT COUNT(DISTINCT product_id) FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a WHERE p.month = a.m AND revenue_usd > 0) AS active_products,
      (SELECT COUNT(*) FROM `{CATALOG}`.`{GOLD}`.client_profitability WHERE account_status != 'Churned') AS active_clients,
      (SELECT leak_ttm FROM leakage) AS revenue_leakage_ttm_usd
    """
    return jsonify((run_sql(sql) or [{}])[0])


@app.route("/api/product_pl")
def product_pl():
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly),
    ttm AS (
      SELECT p.product_id, p.product_name, p.product_family,
             SUM(p.revenue_usd) AS revenue_ttm_usd,
             SUM(p.content_cost_usd) AS content_cost_ttm_usd,
             SUM(p.infra_cost_usd) AS infra_cost_ttm_usd,
             SUM(p.cloud_cost_usd) AS cloud_cost_ttm_usd,
             SUM(p.cloud_cost_aws_usd) AS cloud_cost_aws_ttm_usd,
             SUM(p.cloud_cost_azure_usd) AS cloud_cost_azure_ttm_usd,
             SUM(p.cloud_cost_gcp_usd) AS cloud_cost_gcp_ttm_usd,
             SUM(p.personnel_cost_usd) AS personnel_cost_ttm_usd,
             SUM(p.gross_margin_usd) AS margin_ttm_usd,
             SUM(p.gross_margin_usd)/NULLIF(SUM(p.revenue_usd),0) AS margin_pct,
             SUM(p.operating_margin_usd) AS operating_margin_ttm_usd,
             SUM(p.operating_margin_usd)/NULLIF(SUM(p.revenue_usd),0) AS operating_margin_pct
      FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a
      WHERE p.month BETWEEN add_months(a.m, -11) AND a.m
      GROUP BY p.product_id, p.product_name, p.product_family
    ),
    last3 AS (
      -- Trailing 3 months ending at as_of
      SELECT p.product_id, SUM(p.revenue_usd) AS rev_last3
      FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a
      WHERE p.month BETWEEN add_months(a.m, -2) AND a.m
      GROUP BY p.product_id
    ),
    prior3 AS (
      -- Previous 3 months (months -5 through -3)
      SELECT p.product_id, SUM(p.revenue_usd) AS rev_prior3
      FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a
      WHERE p.month BETWEEN add_months(a.m, -5) AND add_months(a.m, -3)
      GROUP BY p.product_id
    )
    SELECT t.*,
           l.rev_last3 AS revenue_last3mo_usd,
           pr.rev_prior3 AS revenue_prior3mo_usd,
           CASE WHEN pr.rev_prior3 IS NULL OR pr.rev_prior3 = 0 THEN NULL
                ELSE (l.rev_last3 - pr.rev_prior3) / pr.rev_prior3 END AS mom_pct_change
    FROM ttm t
    LEFT JOIN last3 l   ON l.product_id  = t.product_id
    LEFT JOIN prior3 pr ON pr.product_id = t.product_id
    ORDER BY t.revenue_ttm_usd DESC
    """
    return jsonify(run_sql(sql))


@app.route("/api/revenue_trend")
def revenue_trend():
    sql = f"""
    SELECT month::string AS month,
           ROUND(SUM(revenue_usd), 0) AS revenue_usd,
           ROUND(SUM(gross_margin_usd), 0) AS margin_usd,
           ROUND(SUM(gross_margin_usd)/NULLIF(SUM(revenue_usd),0), 4) AS margin_pct,
           ROUND(SUM(operating_margin_usd)/NULLIF(SUM(revenue_usd),0), 4) AS operating_margin_pct
    FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly
    GROUP BY month ORDER BY month
    """
    return jsonify(run_sql(sql))


@app.route("/api/tco")
def tco():
    """Total Cost of Ownership — TTM waterfall totals, cloud provider mix, and headcount."""
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.product_tco_monthly),
    ttm AS (
      SELECT SUM(revenue_usd) AS revenue_usd,
             SUM(content_cost_usd) AS content_cost_usd,
             SUM(cloud_cost_usd) AS cloud_cost_usd,
             SUM(cloud_cost_aws_usd) AS cloud_cost_aws_usd,
             SUM(cloud_cost_azure_usd) AS cloud_cost_azure_usd,
             SUM(cloud_cost_gcp_usd) AS cloud_cost_gcp_usd,
             SUM(personnel_cost_usd) AS personnel_cost_usd,
             SUM(total_tco_usd) AS total_tco_usd,
             SUM(gross_margin_usd) AS gross_margin_usd,
             SUM(operating_margin_usd) AS operating_margin_usd
      FROM `{CATALOG}`.`{GOLD}`.product_tco_monthly t, as_of a
      WHERE t.month BETWEEN add_months(a.m, -11) AND a.m
    ),
    fte AS (
      SELECT SUM(personnel_fte) AS fte_now
      FROM `{CATALOG}`.`{GOLD}`.product_tco_monthly t, as_of a WHERE t.month = a.m
    )
    SELECT (SELECT m FROM as_of) AS as_of_month, ttm.*, fte.fte_now AS personnel_fte,
           ttm.gross_margin_usd/NULLIF(ttm.revenue_usd,0) AS gross_margin_pct,
           ttm.operating_margin_usd/NULLIF(ttm.revenue_usd,0) AS operating_margin_pct
    FROM ttm, fte
    """
    return jsonify((run_sql(sql) or [{}])[0])


def _pg_rows(cur, sql, params):
    """Run a Postgres query and return list[dict] with JSON-safe values."""
    cur.execute(sql, params)
    cols = [d.name for d in cur.description]
    out = []
    for row in cur.fetchall():
        d = {}
        for c, v in zip(cols, row):
            if isinstance(v, decimal.Decimal):
                v = float(v)
            elif hasattr(v, "isoformat"):
                v = v.isoformat()
            d[c] = v
        out.append(d)
    return out


@app.route("/api/product_tco/<product_id>")
def product_tco_detail(product_id):
    """Per-product TCO drill-down: TTM totals, cost-component breakdown, and monthly trend.

    Reads pre-materialized serving tables from Lakebase Postgres for low latency; falls back
    to the SQL warehouse (gold tables) if the serving tables aren't available.
    """
    pid = re.sub(r"[^A-Za-z0-9_]", "", product_id)[:32]
    if not pid:
        return jsonify(error="invalid product_id"), 400

    # Fast path — Lakebase Postgres serving tables (synced by notebook 08), one reused connection
    try:
        tot, comps, trend = lakebase_query_many([
            (f"SELECT * FROM {LAKEBASE_SCHEMA}.serving_product_tco WHERE product_id = %s", (pid,)),
            (f"""SELECT cost_category, component, service_group, cost_usd, fte
                 FROM {LAKEBASE_SCHEMA}.serving_product_cost_components
                 WHERE product_id = %s ORDER BY cost_category, cost_usd DESC""", (pid,)),
            (f"""SELECT month, revenue_usd, content_cost_usd, cloud_cost_usd,
                        personnel_cost_usd, operating_margin_usd
                 FROM {LAKEBASE_SCHEMA}.serving_product_tco_trend
                 WHERE product_id = %s ORDER BY month""", (pid,)),
        ])
        if tot:
            return jsonify(product_id=pid, source="lakebase",
                           totals=tot[0], components=comps, trend=trend)
    except Exception as e:
        log.warning("Lakebase TCO read failed, falling back to warehouse: %s", e)

    return _product_tco_from_warehouse(pid)


def _product_tco_from_warehouse(pid):
    totals_sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.product_tco_monthly)
    SELECT ANY_VALUE(product_name) AS product_name, ANY_VALUE(product_family) AS product_family,
           SUM(revenue_usd) AS revenue_ttm_usd,
           SUM(content_cost_usd) AS content_cost_ttm_usd,
           SUM(cloud_cost_usd) AS cloud_cost_ttm_usd,
           SUM(cloud_cost_aws_usd) AS cloud_cost_aws_ttm_usd,
           SUM(cloud_cost_azure_usd) AS cloud_cost_azure_ttm_usd,
           SUM(cloud_cost_gcp_usd) AS cloud_cost_gcp_ttm_usd,
           SUM(personnel_cost_usd) AS personnel_cost_ttm_usd,
           SUM(total_tco_usd) AS total_tco_ttm_usd,
           SUM(gross_margin_usd) AS gross_margin_ttm_usd,
           SUM(operating_margin_usd) AS operating_margin_ttm_usd,
           SUM(gross_margin_usd)/NULLIF(SUM(revenue_usd),0) AS gross_margin_pct,
           SUM(operating_margin_usd)/NULLIF(SUM(revenue_usd),0) AS operating_margin_pct
    FROM `{CATALOG}`.`{GOLD}`.product_tco_monthly t, as_of a
    WHERE t.product_id = '{pid}' AND t.month BETWEEN add_months(a.m, -11) AND a.m
    """
    fte_sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.product_tco_monthly)
    SELECT personnel_fte FROM `{CATALOG}`.`{GOLD}`.product_tco_monthly t, as_of a
    WHERE t.product_id = '{pid}' AND t.month = a.m
    """
    components_sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.product_cost_detail_monthly)
    SELECT cost_category, component, service_group,
           ROUND(SUM(cost_usd), 0) AS cost_usd,
           ROUND(SUM(fte), 1) AS fte
    FROM `{CATALOG}`.`{GOLD}`.product_cost_detail_monthly d, as_of a
    WHERE d.product_id = '{pid}' AND d.month BETWEEN add_months(a.m, -11) AND a.m
    GROUP BY cost_category, component, service_group
    HAVING SUM(cost_usd) > 0
    ORDER BY cost_category, cost_usd DESC
    """
    trend_sql = f"""
    SELECT month::string AS month,
           ROUND(revenue_usd, 0) AS revenue_usd,
           ROUND(content_cost_usd, 0) AS content_cost_usd,
           ROUND(cloud_cost_usd, 0) AS cloud_cost_usd,
           ROUND(personnel_cost_usd, 0) AS personnel_cost_usd,
           ROUND(operating_margin_usd, 0) AS operating_margin_usd
    FROM `{CATALOG}`.`{GOLD}`.product_tco_monthly
    WHERE product_id = '{pid}' ORDER BY month
    """
    totals = (run_sql(totals_sql) or [{}])[0]
    fte_rows = run_sql(fte_sql) or []
    totals["personnel_fte"] = fte_rows[0]["personnel_fte"] if fte_rows else None
    return jsonify(product_id=pid, source="warehouse", totals=totals,
                   components=run_sql(components_sql), trend=run_sql(trend_sql))


@app.route("/api/vendor_costs")
def vendor_costs():
    sql = f"""
    SELECT month::string AS month, vendor_name, ROUND(SUM(cost_usd), 0) AS cost_usd
    FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution
    GROUP BY month, vendor_name ORDER BY month, vendor_name
    """
    return jsonify(run_sql(sql))


@app.route("/api/top_anomalies")
def top_anomalies():
    try:
        name_col = mask_pii_sql("u.client_name", alias="client_name")
        sql = f"""
        WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement)
        SELECT
          {name_col}, u.segment, u.tier, u.product_name, u.renewal_status,
          u.utilization_pct, u.overage_calls, u.leakage_revenue_usd,
          CASE
            WHEN u.utilization_pct >= 1.0  THEN 'Overage'
            WHEN u.utilization_pct < 0.05  THEN 'Inactive'
            WHEN u.utilization_pct < 0.5   THEN 'Under-utilized'
            ELSE 'Normal'
          END AS status,
          o.anomaly_score, o.model_run_id
        FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement u
        JOIN `{CATALOG}`.`{GOLD}`.overage_anomaly_scores o
          ON u.client_id=o.client_id AND u.product_id=o.product_id AND u.month=o.month
        , as_of a
        WHERE u.month = a.m AND o.is_anomaly = TRUE
          {rls_segment_clause("u")}
        ORDER BY o.anomaly_score DESC LIMIT 10
        """
        return jsonify(run_sql(sql))
    except Exception as e:
        log.exception("top_anomalies failed")
        return jsonify(error=str(e), type=type(e).__name__), 500


# ---------------- Scene 2 APIs (Usage & Leakage) ----------------

@app.route("/api/usage_kpis")
def usage_kpis():
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement),
    ttm AS (
      SELECT
        SUM(leakage_revenue_usd) AS leak_ttm,
        COUNT(DISTINCT CASE WHEN usage_status='Overage' THEN client_id END) AS over_clients,
        COUNT(DISTINCT CASE WHEN usage_status='Under-utilized' THEN client_id END) AS under_clients,
        COUNT(DISTINCT client_id) AS total_clients
      FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement u, as_of a
      WHERE u.month BETWEEN add_months(a.m, -11) AND a.m
    ),
    ml AS (
      SELECT COUNT(*) AS n_flagged FROM `{CATALOG}`.`{GOLD}`.overage_anomaly_scores
      WHERE is_anomaly = TRUE
    )
    SELECT
      (SELECT m FROM as_of) AS as_of_month,
      (SELECT leak_ttm FROM ttm) AS leakage_ttm_usd,
      (SELECT over_clients FROM ttm) AS clients_in_overage,
      (SELECT under_clients FROM ttm) AS clients_under_utilized,
      (SELECT total_clients FROM ttm) AS clients_total,
      (SELECT n_flagged FROM ml) AS ml_flagged_rows
    """
    return jsonify((run_sql(sql) or [{}])[0])


@app.route("/api/leakage_by_segment")
def leakage_by_segment():
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement)
    SELECT segment,
           SUM(leakage_revenue_usd) AS leakage_usd,
           COUNT(DISTINCT client_id) AS clients,
           AVG(utilization_pct) AS avg_util
    FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement u, as_of a
    WHERE u.month BETWEEN add_months(a.m, -11) AND a.m
    GROUP BY segment
    ORDER BY leakage_usd DESC
    """
    return jsonify(run_sql(sql))


@app.route("/api/top_leakers")
def top_leakers():
    try:
        name_col = mask_pii_sql("u.client_name", alias="client_name")
        sql = f"""
        WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement)
        SELECT {name_col}, u.segment, u.tier, u.product_name,
               u.utilization_pct, u.overage_calls, u.leakage_revenue_usd,
               u.usage_status, u.renewal_status,
               o.anomaly_score, o.is_anomaly, o.model_run_id
        FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement u
        LEFT JOIN `{CATALOG}`.`{GOLD}`.overage_anomaly_scores o
          ON u.client_id=o.client_id AND u.product_id=o.product_id AND u.month=o.month
        , as_of a
        WHERE u.month = a.m AND u.leakage_revenue_usd > 0
          {rls_segment_clause("u")}
        ORDER BY u.leakage_revenue_usd DESC LIMIT 20
        """
        return jsonify(run_sql(sql))
    except Exception as e:
        log.exception("top_leakers failed")
        return jsonify(error=str(e), type=type(e).__name__), 500


@app.route("/api/utilization_distribution")
def utilization_distribution():
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement),
    bucketed AS (
      SELECT
        CASE
          WHEN utilization_pct < 0.25 THEN '< 25%'
          WHEN utilization_pct < 0.50 THEN '25–50%'
          WHEN utilization_pct < 0.75 THEN '50–75%'
          WHEN utilization_pct < 1.00 THEN '75–100%'
          WHEN utilization_pct < 1.25 THEN '100–125%'
          ELSE '125%+'
        END AS bucket
      FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement u, as_of a
      WHERE u.month = a.m
    )
    SELECT bucket, COUNT(*) AS n FROM bucketed
    GROUP BY bucket
    ORDER BY CASE bucket
      WHEN '< 25%'    THEN 1 WHEN '25–50%' THEN 2 WHEN '50–75%' THEN 3
      WHEN '75–100%' THEN 4 WHEN '100–125%' THEN 5 ELSE 6 END
    """
    return jsonify(run_sql(sql))


# ---------------- Scene 3 APIs (Vendor Cost) ----------------

@app.route("/api/vendor_kpis")
def vendor_kpis():
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution),
    ttm AS (
      SELECT SUM(cost_usd) AS spend_ttm, COUNT(DISTINCT vendor_name) AS n_vendors
      FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution v, as_of a
      WHERE v.month BETWEEN add_months(a.m, -11) AND a.m
    ),
    rev AS (
      SELECT SUM(revenue_usd) AS rev_ttm FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a
      WHERE p.month BETWEEN add_months(a.m, -11) AND a.m
    ),
    last_3 AS (
      SELECT SUM(cost_usd) AS last3 FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution v, as_of a
      WHERE v.month BETWEEN add_months(a.m, -2) AND a.m
    ),
    prior_3 AS (
      SELECT SUM(cost_usd) AS prior3 FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution v, as_of a
      WHERE v.month BETWEEN add_months(a.m, -5) AND add_months(a.m, -3)
    )
    SELECT
      (SELECT m FROM as_of) AS as_of_month,
      (SELECT spend_ttm FROM ttm) AS vendor_spend_ttm_usd,
      (SELECT n_vendors FROM ttm) AS active_vendors,
      (SELECT spend_ttm/NULLIF(rev_ttm,0) FROM ttm, rev) AS spend_pct_of_revenue,
      (SELECT (last3 - prior3)/NULLIF(prior3,0) FROM last_3, prior_3) AS spend_qoq_pct,
      (SELECT last3 FROM last_3) AS spend_last3_usd
    """
    return jsonify((run_sql(sql) or [{}])[0])


@app.route("/api/vendor_share")
def vendor_share():
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution)
    SELECT vendor_name, vendor_type,
           SUM(cost_usd) AS cost_ttm,
           COUNT(DISTINCT product_family) AS families_supported
    FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution v, as_of a
    WHERE v.month BETWEEN add_months(a.m, -11) AND a.m
    GROUP BY vendor_name, vendor_type
    ORDER BY cost_ttm DESC
    """
    return jsonify(run_sql(sql))


@app.route("/api/vendor_forecast")
def vendor_forecast():
    sql = f"""
    SELECT vendor_name, month::string AS month,
           forecast_cost_usd, forecast_lower_usd, forecast_upper_usd, model_run_id
    FROM `{CATALOG}`.`{GOLD}`.vendor_cost_forecast
    ORDER BY vendor_name, month
    """
    return jsonify(run_sql(sql))


@app.route("/api/repricing_scenario")
def repricing_scenario():
    """What-if: vendor X's cost shifts by Y%. Show margin impact on each affected product family."""
    vendor = request.args.get("vendor", "GlobalMarket Data Feed")
    pct_str = request.args.get("pct", "10")
    try:
        pct = float(pct_str) / 100.0
    except ValueError:
        return jsonify(error="invalid pct"), 400
    sql = f"""
    WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution),
    families_hit AS (
      SELECT product_family, SUM(cost_usd) AS vendor_cost_ttm
      FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution v, as_of a
      WHERE v.vendor_name = '{vendor.replace("'", "''")}'
        AND v.month BETWEEN add_months(a.m, -11) AND a.m
      GROUP BY product_family
    ),
    family_pl AS (
      SELECT p.product_family,
             SUM(p.revenue_usd) AS rev_ttm,
             SUM(p.content_cost_usd) AS content_ttm,
             SUM(p.gross_margin_usd) AS margin_ttm
      FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a
      WHERE p.month BETWEEN add_months(a.m, -11) AND a.m
      GROUP BY p.product_family
    )
    SELECT f.product_family,
           p.rev_ttm AS revenue_ttm,
           p.content_ttm AS content_cost_ttm,
           p.margin_ttm AS margin_ttm,
           p.margin_ttm/NULLIF(p.rev_ttm,0) AS margin_pct,
           f.vendor_cost_ttm AS vendor_cost_ttm,
           f.vendor_cost_ttm * {pct} AS cost_uplift_usd,
           (p.margin_ttm - f.vendor_cost_ttm * {pct}) AS margin_after_uplift,
           (p.margin_ttm - f.vendor_cost_ttm * {pct})/NULLIF(p.rev_ttm,0) AS margin_pct_after
    FROM families_hit f
    LEFT JOIN family_pl p ON p.product_family = f.product_family
    ORDER BY cost_uplift_usd DESC
    """
    return jsonify({"vendor": vendor, "uplift_pct": pct, "rows": run_sql(sql)})


@app.route("/api/whatif_options")
def whatif_options():
    """Dropdown options for the multi-factor what-if: content vendors (by TTM spend) and the
    cloud service categories available to model."""
    vendors = run_sql(f"""
      WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution)
      SELECT vendor_name, SUM(cost_usd) AS c
      FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution v, as_of a
      WHERE v.month BETWEEN add_months(a.m, -11) AND a.m
      GROUP BY vendor_name ORDER BY c DESC""")
    services = run_sql(f"""
      SELECT DISTINCT service_group
      FROM `{CATALOG}`.`{GOLD}`.product_cost_detail_monthly
      WHERE cost_category = 'Cloud' AND service_group IS NOT NULL
      ORDER BY service_group""")
    return jsonify({"vendors": [v["vendor_name"] for v in vendors],
                    "cloud_services": [s["service_group"] for s in services]})


@app.route("/api/whatif_scenario")
def whatif_scenario():
    """Multi-factor what-if: model content/vendor, cloud (by service), and company-wide
    personnel cost changes together, and recompute product-level operating income/margin (TTM).

    Params: vendor, vendor_pct, cloud_service, cloud_pct, personnel_pct
    (vendor/cloud_service default to 'ALL' = the whole content / cloud base.)
    """
    def _pct(name):
        try:
            return float(request.args.get(name, "0")) / 100.0
        except ValueError:
            return 0.0
    vendor = request.args.get("vendor", "ALL")
    cloud_service = request.args.get("cloud_service", "ALL")
    vendor_pct, cloud_pct, personnel_pct = _pct("vendor_pct"), _pct("cloud_pct"), _pct("personnel_pct")

    base = (run_sql(f"""
      WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly)
      SELECT SUM(revenue_usd) AS rev, SUM(content_cost_usd) AS content,
             SUM(cloud_cost_usd) AS cloud, SUM(personnel_cost_usd) AS personnel
      FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a
      WHERE p.month BETWEEN add_months(a.m, -11) AND a.m""") or [{}])[0]
    rev = float(base.get("rev") or 0); content = float(base.get("content") or 0)
    cloud = float(base.get("cloud") or 0); personnel = float(base.get("personnel") or 0)

    # Lever bases: a specific vendor / cloud service, or the whole content / cloud base for 'ALL'.
    if vendor and vendor != "ALL":
        vb = run_sql(f"""
          WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution)
          SELECT SUM(cost_usd) AS c FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution v, as_of a
          WHERE v.vendor_name = :vn AND v.month BETWEEN add_months(a.m, -11) AND a.m""",
          parameters=[StatementParameterListItem(name="vn", value=vendor)])
        vendor_base = float((vb[0]["c"] if vb and vb[0].get("c") is not None else 0))
    else:
        vendor_base = content

    if cloud_service and cloud_service != "ALL":
        cb = run_sql(f"""
          WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.product_cost_detail_monthly)
          SELECT SUM(cost_usd) AS c FROM `{CATALOG}`.`{GOLD}`.product_cost_detail_monthly d, as_of a
          WHERE d.cost_category = 'Cloud' AND d.service_group = :sg
            AND d.month BETWEEN add_months(a.m, -11) AND a.m""",
          parameters=[StatementParameterListItem(name="sg", value=cloud_service)])
        cloud_base = float((cb[0]["c"] if cb and cb[0].get("c") is not None else 0))
    else:
        cloud_base = cloud

    d_content = vendor_base * vendor_pct
    d_cloud = cloud_base * cloud_pct
    d_personnel = personnel * personnel_pct
    op_before = rev - content - cloud - personnel
    op_after = op_before - d_content - d_cloud - d_personnel

    # Per-product impact: which products actually move under this scenario, and by how much.
    # Content is attributed by vendor and Cloud by service via product_cost_detail_monthly
    # (both at product grain); personnel scales each product's allocated personnel cost.
    content_where = "d.cost_category = 'Content'"
    cloud_where = "d.cost_category = 'Cloud'"
    prod_params = []
    if vendor and vendor != "ALL":
        content_where += " AND d.component = :vn"
        prod_params.append(StatementParameterListItem(name="vn", value=vendor))
    if cloud_service and cloud_service != "ALL":
        cloud_where += " AND d.service_group = :sg"
        prod_params.append(StatementParameterListItem(name="sg", value=cloud_service))

    prod_rows = run_sql(f"""
      WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly),
      win AS (SELECT add_months((SELECT m FROM as_of), -11) AS lo, (SELECT m FROM as_of) AS hi),
      base AS (
        SELECT product_id, product_name, product_family,
               SUM(revenue_usd) AS rev, SUM(content_cost_usd) AS content,
               SUM(cloud_cost_usd) AS cloud, SUM(personnel_cost_usd) AS personnel
        FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, win w
        WHERE p.month BETWEEN w.lo AND w.hi
        GROUP BY product_id, product_name, product_family
      ),
      vend AS (
        SELECT product_id, SUM(cost_usd) AS c
        FROM `{CATALOG}`.`{GOLD}`.product_cost_detail_monthly d, win w
        WHERE {content_where} AND d.month BETWEEN w.lo AND w.hi GROUP BY product_id
      ),
      cld AS (
        SELECT product_id, SUM(cost_usd) AS c
        FROM `{CATALOG}`.`{GOLD}`.product_cost_detail_monthly d, win w
        WHERE {cloud_where} AND d.month BETWEEN w.lo AND w.hi GROUP BY product_id
      )
      SELECT b.product_name, b.product_family, b.rev AS revenue_ttm,
             (b.rev - b.content - b.cloud - b.personnel) AS op_before,
             COALESCE(v.c, 0) * {vendor_pct} AS content_delta,
             COALESCE(cl.c, 0) * {cloud_pct} AS cloud_delta,
             b.personnel * {personnel_pct} AS personnel_delta
      FROM base b
      LEFT JOIN vend v ON v.product_id = b.product_id
      LEFT JOIN cld cl ON cl.product_id = b.product_id
    """, parameters=prod_params or None)

    products = []
    for r in prod_rows:
        rv = float(r.get("revenue_ttm") or 0)
        opb = float(r.get("op_before") or 0)
        cd = float(r.get("content_delta") or 0)
        cld_d = float(r.get("cloud_delta") or 0)
        pd = float(r.get("personnel_delta") or 0)
        total_d = cd + cld_d + pd
        if abs(total_d) < 1:
            continue                              # unaffected by this scenario
        opa = opb - total_d
        products.append({
            "product_name": r.get("product_name"), "product_family": r.get("product_family"),
            "revenue_ttm": rv, "op_income_before": opb, "op_income_after": opa,
            "op_margin_before": (opb / rv if rv else 0), "op_margin_after": (opa / rv if rv else 0),
            "content_delta": cd, "cloud_delta": cld_d, "personnel_delta": pd, "cost_delta": total_d,
        })
    products.sort(key=lambda x: x["cost_delta"], reverse=True)

    return jsonify({
        "revenue_ttm": rev, "content_ttm": content, "cloud_ttm": cloud, "personnel_ttm": personnel,
        "operating_income_before": op_before,
        "operating_margin_before": (op_before / rev if rev else 0),
        "levers": [
            {"name": "Content / vendor", "target": (vendor if vendor != "ALL" else "All content vendors"),
             "base": vendor_base, "pct": vendor_pct, "impact": d_content},
            {"name": "Cloud", "target": (cloud_service if cloud_service != "ALL" else "All cloud services"),
             "base": cloud_base, "pct": cloud_pct, "impact": d_cloud},
            {"name": "Personnel", "target": "Company-wide", "base": personnel,
             "pct": personnel_pct, "impact": d_personnel},
        ],
        "total_cost_delta": d_content + d_cloud + d_personnel,
        "operating_income_after": op_after,
        "operating_margin_after": (op_after / rev if rev else 0),
        "products": products,
        "products_affected": len(products),
    })


# ---------------- Scene 4 APIs (Client Profitability) ----------------

@app.route("/api/client_kpis")
def client_kpis():
    sql = f"""
    WITH base AS (
      SELECT cp.*, cps.churn_probability, cps.risk_band
      FROM `{CATALOG}`.`{GOLD}`.client_profitability cp
      LEFT JOIN `{CATALOG}`.`{GOLD}`.client_propensity_scores cps ON cp.client_id = cps.client_id
    )
    SELECT
      COUNT(*) AS total_clients,
      SUM(revenue_ttm_usd) AS revenue_ttm_usd,
      AVG(net_margin_pct) AS avg_net_margin_pct,
      SUM(CASE WHEN risk_band IN ('High','Critical') THEN 1 ELSE 0 END) AS high_risk_clients,
      SUM(CASE WHEN net_margin_usd < 0 THEN 1 ELSE 0 END) AS unprofitable_clients,
      SUM(net_margin_usd) AS total_net_margin_usd
    FROM base
    """
    return jsonify((run_sql(sql) or [{}])[0])


@app.route("/api/client_propensity")
def client_propensity():
    try:
        pol = policy()
        name_col = mask_pii_sql("cp.client_name", alias="client_name")
        am_col   = mask_pii_sql("cp.account_manager", alias="account_manager")
        if pol["hide_churn"]:
            churn_cols = "CAST(NULL AS DOUBLE) AS churn_probability, '(restricted)' AS risk_band, '(restricted)' AS recommended_action, CAST(NULL AS DOUBLE) AS avg_utilization, CAST(NULL AS DOUBLE) AS share_overage, CAST(NULL AS STRING) AS model_run_id"
            order = "cp.revenue_ttm_usd DESC, cp.client_id"
        else:
            churn_cols = "cps.churn_probability, cps.risk_band, cps.recommended_action, cps.avg_utilization, cps.share_overage, cps.model_run_id"
            order = "cps.churn_probability DESC NULLS LAST, cp.client_id"
        sql = f"""
        SELECT cp.client_id, {name_col}, cp.segment, cp.tier, cp.region, {am_col},
               cp.revenue_ttm_usd, cp.net_margin_usd, cp.net_margin_pct,
               {churn_cols}
        FROM `{CATALOG}`.`{GOLD}`.client_profitability cp
        LEFT JOIN `{CATALOG}`.`{GOLD}`.client_propensity_scores cps ON cp.client_id = cps.client_id
        WHERE 1=1 {rls_segment_clause("cp")}
        ORDER BY {order}
        LIMIT 25
        """
        return jsonify(run_sql(sql))
    except Exception as e:
        log.exception("client_propensity failed")
        return jsonify(error=str(e), type=type(e).__name__), 500


@app.route("/api/client_recommendations")
def client_recommendations():
    """Live AI next-best-action per client, grounded in the client's real consumption (utilization,
    overage), profitability and churn risk. Serves the same top-25 the table shows; reads a
    pre-computed table (client_ai_recommendations) when present, else generates live via ai_query."""
    try:
        pol = policy()
        if pol["hide_churn"]:
            return jsonify([])
        # Fast path: precomputed recommendations joined to the same top-25 the table shows.
        try:
            fast = run_sql(f"""
                WITH base AS (
                  SELECT cp.client_id
                  FROM `{CATALOG}`.`{GOLD}`.client_profitability cp
                  LEFT JOIN `{CATALOG}`.`{GOLD}`.client_propensity_scores cps ON cp.client_id = cps.client_id
                  WHERE 1=1 {rls_segment_clause("cp")}
                  ORDER BY cps.churn_probability DESC NULLS LAST, cp.client_id
                  LIMIT 25
                )
                SELECT b.client_id, r.ai_action
                FROM base b
                LEFT JOIN `{CATALOG}`.`{GOLD}`.client_ai_recommendations r ON r.client_id = b.client_id
            """)
            if fast:
                return jsonify(fast)
        except Exception as e:
            log.warning("client_ai_recommendations precomputed read failed; computing live: %s", e)

        sql = f"""
        WITH uas AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement),
        base AS (
          SELECT cp.client_id, cp.segment, cp.tier,
                 cp.revenue_ttm_usd, cp.net_margin_pct,
                 cps.churn_probability, cps.avg_utilization, cps.share_overage
          FROM `{CATALOG}`.`{GOLD}`.client_profitability cp
          LEFT JOIN `{CATALOG}`.`{GOLD}`.client_propensity_scores cps ON cp.client_id = cps.client_id
          WHERE 1=1 {rls_segment_clause("cp")}
          ORDER BY cps.churn_probability DESC NULLS LAST, cp.client_id
          LIMIT 25
        ),
        use_ranked AS (
          SELECT u.client_id, u.product_name, u.utilization_pct, u.overage_calls,
                 u.leakage_revenue_usd, u.renewal_status,
                 ROW_NUMBER() OVER (PARTITION BY u.client_id ORDER BY
                   CASE WHEN u.leakage_revenue_usd > 0 THEN 0 ELSE 1 END,
                   u.leakage_revenue_usd DESC, u.utilization_pct ASC, u.product_name) AS rnk
          FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement u, uas a
          WHERE u.month = a.m
        ),
        ctx AS (
          SELECT client_id,
                 MAX(CASE WHEN rnk=1 THEN product_name END)    AS top_product,
                 MAX(CASE WHEN rnk=1 THEN utilization_pct END) AS top_util,
                 MAX(CASE WHEN rnk=1 THEN renewal_status END)  AS renewal_status,
                 ROUND(SUM(leakage_revenue_usd), 0)            AS total_leakage,
                 COUNT(DISTINCT product_name)                  AS n_products
          FROM use_ranked GROUP BY client_id
        )
        SELECT b.client_id,
               ai_query(
                 '{AI_INSIGHT_ENDPOINT}',
                 concat(
                   'You are a customer-success and renewal strategist at Beacon Data Group, a market-data company. Recommend the single best next action for this client as ONE short imperative phrase of at most 12 words. Where it sharpens the action, name the specific product. No preamble, no trailing period, do not restate the raw numbers. Fit the play to the pattern: very low utilization signals an adoption/value gap (drive activation or right-size); usage above entitlement or high overage signals expansion (upsell or move to a usage/overage tier); negative or thin margin signals renegotiate or restructure; strong margin with healthy usage signals expand or maintain. Do NOT default to a generic executive renewal review — use that phrase only if TTM revenue exceeds 8 million USD; otherwise lead with the specific product play and name the focus product. Vary how the recommendations begin. ',
                   'Segment ', coalesce(b.segment,'Unknown'), ', tier ', coalesce(b.tier,'Unknown'),
                   '. TTM revenue ', coalesce(round(b.revenue_ttm_usd/1e6,2)::string,'unknown'), 'M USD. ',
                   'Net margin ', coalesce(round(b.net_margin_pct*100,0)::string,'unknown'), ' percent. ',
                   'Churn probability ', coalesce(round(b.churn_probability*100,0)::string,'unknown'), ' percent. ',
                   'Average utilization ', coalesce(round(b.avg_utilization*100,0)::string,'unknown'), ' percent. ',
                   'Share of months in overage ', coalesce(round(b.share_overage*100,0)::string,'unknown'), ' percent. ',
                   'Subscribes to ', coalesce(c.n_products::string,'0'), ' products; focus product ', coalesce(c.top_product,'their main product'),
                   ' at ', coalesce(round(c.top_util*100,0)::string,'unknown'), ' percent utilization',
                   CASE WHEN c.renewal_status IS NOT NULL THEN concat(', renewal status ', c.renewal_status) ELSE '' END,
                   '. Annual unbilled overage/leakage ', coalesce(c.total_leakage::string,'0'), ' USD.'
                 )
               ) AS ai_action
        FROM base b
        LEFT JOIN ctx c ON c.client_id = b.client_id
        """
        return jsonify(run_sql(sql, wait_seconds=180))
    except Exception as e:
        log.exception("client_recommendations failed")
        return jsonify(error=str(e), type=type(e).__name__), 500


@app.route("/api/margin_distribution")
def margin_distribution():
    sql = f"""
    WITH bucketed AS (
      SELECT CASE
          WHEN net_margin_pct < 0     THEN 'Negative'
          WHEN net_margin_pct < 0.20  THEN '0–20%'
          WHEN net_margin_pct < 0.40  THEN '20–40%'
          WHEN net_margin_pct < 0.60  THEN '40–60%'
          WHEN net_margin_pct < 0.80  THEN '60–80%'
          ELSE '80%+'
        END AS bucket
      FROM `{CATALOG}`.`{GOLD}`.client_profitability
    )
    SELECT bucket, COUNT(*) AS n FROM bucketed GROUP BY bucket
    ORDER BY CASE bucket
      WHEN 'Negative' THEN 1 WHEN '0–20%' THEN 2 WHEN '20–40%' THEN 3
      WHEN '40–60%' THEN 4 WHEN '60–80%' THEN 5 ELSE 6 END
    """
    return jsonify(run_sql(sql))


@app.route("/api/risk_band_breakdown")
def risk_band_breakdown():
    sql = f"""
    SELECT risk_band, COUNT(*) AS n,
           ROUND(AVG(churn_probability),3) AS avg_churn_prob,
           SUM(revenue_ttm_usd) AS revenue_at_risk_usd
    FROM `{CATALOG}`.`{GOLD}`.client_propensity_scores
    GROUP BY risk_band
    ORDER BY avg_churn_prob DESC
    """
    return jsonify(run_sql(sql))


# ---------------- Genie proxy (multi-space) ----------------

def _genie_message_payload(ac, space_id: str, cid: str, mid: str, msg: dict) -> dict:
    """Assemble a rich, frontend-friendly payload from a completed Genie message.

    Reads the raw REST JSON (not the typed SDK, which drops query `thoughts`, `viz`, and
    `suggested_questions`) so the UI can render the agent's reasoning, charts, and follow-ups.
    """
    out = {"status": "COMPLETED", "conversation_id": cid, "message_id": mid,
           "answer_text": None, "attachments": []}
    for a in (msg.get("attachments") or []):
        aid = a.get("attachment_id") or a.get("id")
        if a.get("text"):
            t = a["text"]
            out["attachments"].append({"type": "text", "content": t.get("content"),
                                       "purpose": t.get("purpose")})
            if not out["answer_text"] and (t.get("purpose") or "").endswith("ANSWER"):
                out["answer_text"] = t.get("content")
        elif a.get("query"):
            q = a["query"]
            item = {"type": "query", "attachment_id": aid,
                    "description": q.get("description"), "sql": q.get("query"),
                    "thoughts": [{"type": (th.get("thought_type") or "").replace("THOUGHT_TYPE_", "").replace("_", " ").title(),
                                  "content": th.get("content")}
                                 for th in (q.get("thoughts") or [])],
                    "columns": [], "rows": [], "row_count": None}
            try:
                qr = ac.do("GET", f"/api/2.0/genie/spaces/{space_id}/conversations/{cid}"
                                  f"/messages/{mid}/attachments/{aid}/query-result")
                sr = (qr or {}).get("statement_response") or {}
                schema = ((sr.get("manifest") or {}).get("schema") or {})
                item["columns"] = [c.get("name") for c in (schema.get("columns") or [])]
                item["rows"] = ((sr.get("result") or {}).get("data_array") or [])[:100]
                item["row_count"] = (sr.get("result") or {}).get("row_count")
            except Exception as e:
                item["query_error"] = str(e)
            out["attachments"].append(item)
        elif a.get("viz"):
            v = {"type": "viz", "title": a["viz"].get("title"),
                 "query_attachment_id": a["viz"].get("query_attachment_id")}
            # Genie renders the chart server-side; download the PNG and inline it as a data URI.
            try:
                resp = ac.do("GET", f"/api/2.0/genie/spaces/{space_id}/conversations/{cid}"
                                    f"/messages/{mid}/attachments/{aid}/download-visualization", raw=True)
                contents = resp.get("contents") if isinstance(resp, dict) else resp
                png = contents.read() if hasattr(contents, "read") else None
                if png:
                    v["image_data_uri"] = "data:image/png;base64," + base64.b64encode(png).decode()
            except Exception as e:
                v["viz_error"] = str(e)
            out["attachments"].append(v)
        elif a.get("suggested_questions"):
            out["attachments"].append({"type": "suggested_questions",
                                       "questions": a["suggested_questions"].get("questions") or []})
    if not out["answer_text"]:
        out["answer_text"] = msg.get("content")
    return out


@app.route("/api/genie/ask", methods=["POST"])
def genie_ask():
    """Ask a Genie agent via the raw Conversation REST API so we keep the query thoughts,
    suggested visualizations, and follow-up questions the typed SDK omits. Manual polling
    surfaces failure details; a `conversation_id` in the request continues that thread.
    """
    try:
        body = request.get_json(force=True) or {}
        question = (body.get("question") or "").strip()
        space_key = (body.get("space") or "product_pl").strip()
        prev_conv_id = (body.get("conversation_id") or "").strip() or None
        space_id = GENIE_SPACES.get(space_key, "")
        if not space_id:
            return jsonify(error=f"Genie agent '{space_key}' not configured",
                           configured_spaces=list(GENIE_SPACES.keys())), 503
        if not question:
            return jsonify(error="empty question"), 400

        ac = w().api_client
        if prev_conv_id:
            started = ac.do("POST", f"/api/2.0/genie/spaces/{space_id}/conversations/"
                                    f"{prev_conv_id}/messages",
                            body={"content": question, "enable_visualization": True})
            cid = prev_conv_id
        else:
            started = ac.do("POST", f"/api/2.0/genie/spaces/{space_id}/start-conversation",
                            body={"content": question, "enable_visualization": True})
            cid = started.get("conversation_id") or (started.get("conversation") or {}).get("id")
        mid = (started.get("message_id") or (started.get("message") or {}).get("id")
               or started.get("id"))
        if not cid or not mid:
            return jsonify(error="Genie did not return a conversation/message id",
                           details=started), 502

        terminal = {"COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"}
        msg = {}
        for _ in range(120):
            msg = ac.do("GET", f"/api/2.0/genie/spaces/{space_id}/conversations/"
                               f"{cid}/messages/{mid}")
            if (msg.get("status") or "").upper() in terminal:
                break
            time.sleep(1.0)

        status = (msg.get("status") or "").upper()
        if status == "COMPLETED":
            return jsonify(_genie_message_payload(ac, space_id, cid, mid, msg))

        details = {"status": status, "conversation_id": cid, "message_id": mid,
                   "space_id": space_id, "content": msg.get("content"), "error": msg.get("error")}
        log.warning("Genie returned non-COMPLETED: %s", status)
        return jsonify(error=f"Genie status: {status or 'unknown'}", details=details), 502
    except Exception as e:
        log.exception("genie_ask failed")
        return jsonify(error=str(e), type=type(e).__name__), 500


@app.route("/api/genie/status")
def genie_status():
    try:
        cid = request.args.get("conversation_id")
        mid = request.args.get("message_id")
        space_key = request.args.get("space", "product_pl")
        space_id = GENIE_SPACES.get(space_key, "")
        if not cid or not mid or not space_id:
            return jsonify(error="conversation_id, message_id, space required"), 400
        client = w_user()
        msg = client.genie.get_message(space_id=space_id, conversation_id=cid, message_id=mid)
    except Exception as e:
        log.exception("genie_status failed")
        return jsonify(error=str(e), type=type(e).__name__), 500
    out = {"status": str(msg.status), "content": msg.content}
    if msg.attachments:
        out["attachments"] = []
        for a in msg.attachments:
            att = {"attachment_id": getattr(a, "attachment_id", None) or getattr(a, "id", None)}
            if a.text:
                att["text"] = a.text.content
            if a.query:
                att["query"] = a.query.query
                att["query_description"] = a.query.description
                try:
                    qr = client.genie.get_message_attachment_query_result(
                        space_id=space_id, conversation_id=cid, message_id=mid,
                        attachment_id=a.attachment_id)
                    if qr and qr.statement_response:
                        sr = qr.statement_response
                        cols = [c.name for c in sr.manifest.schema.columns] if sr.manifest else []
                        rows = sr.result.data_array if sr.result else []
                        att["columns"] = cols
                        att["rows"] = rows[:50]
                except Exception as e:
                    att["query_error"] = str(e)
            out["attachments"].append(att)
    return jsonify(out)


# ---------------- In-app supervisor agent ----------------
# A single conversational copilot that routes each question to the right Genie
# space(s), gathers their numbers, and synthesizes a natural-language answer with an
# opinion — so the user never has to pick an agent and never gets a bare table.

AGENT_LABELS = {"product_pl": "Product P&L",
                "usage": "Usage & Leakage",
                "renewal": "Renewal Strategy"}

_AGENT_CATALOG = """- product_pl: Product economics & Total Cost of Ownership. Revenue, content-acquisition cost, cloud infrastructure cost (AWS/Azure/GCP), personnel cost, gross margin and fully-loaded operating margin, by product, product family, region and month. Use for: product margins/profitability, highest/lowest margin products, cost drivers, cloud spend, content-vendor cost.
- usage: Usage, revenue leakage & revenue assurance (billing reconciliation). Per-client/product utilization %, overage/blocked calls, unbilled leakage $, under-utilized/upsell candidates — AND recognized-revenue-vs-invoiced reconciliation: billing variance, over-/under-billed status, and the plain-language reason for a discrepancy. Use for: utilization/adoption, under-utilized customers, upsell candidates, revenue leakage, billing discrepancies, why a client is over- or under-billed, recognized vs invoiced.
- renewal: Renewal strategy & client profitability. Client-level TTM revenue, cost breakdown, net margin, churn probability, average utilization, renewal timing. Use for: churn risk, renewals, revenue-at-risk, client-level profitability, retention actions."""


def _llm(prompt: str, wait_seconds: int = 120) -> str:
    """Single-shot LLM call via ai_query on the SQL warehouse (the path the app SP is
    already entitled to). The prompt is passed as a bound parameter so arbitrary data
    values in it can never break or inject into the SQL."""
    rows = run_sql(
        f"SELECT ai_query('{AI_INSIGHT_ENDPOINT}', :prompt) AS out",
        wait_seconds=wait_seconds,
        parameters=[StatementParameterListItem(name="prompt", value=prompt)],
    )
    return ((rows[0].get("out") if rows else "") or "").strip()


def _extract_json(text: str) -> dict:
    """Pull the first JSON object out of an LLM response (tolerating code fences/preamble)."""
    import json
    if not text:
        return {}
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except Exception:
        return {}


def _fmt_history(history, limit: int = 6) -> str:
    turns = [h for h in (history or []) if h.get("content")][-limit:]
    if not turns:
        return "(none — this is the first message)"
    return "\n".join(f"{'User' if h.get('role') == 'user' else 'Copilot'}: "
                     f"{str(h.get('content'))[:600]}" for h in turns)


def _route(question: str, history, page: str) -> dict:
    """Ask the LLM which specialist agent(s) can answer, and reformulate a self-contained
    sub-question for each. Falls back to product_pl on any parsing failure."""
    prompt = (
        "You are the routing brain of a CFO analytics copilot for Beacon Data Group, a "
        "market-data company that sells data feeds and datasets. Decide which specialist "
        "data agents can answer the user's latest message.\n\nAvailable agents:\n"
        f"{_AGENT_CATALOG}\n\n"
        "Return ONLY a JSON object of the form:\n"
        '{\"spaces\": [\"product_pl\"], \"queries\": {\"product_pl\": \"a self-contained '
        'question for that agent\"}}\n\n'
        "Rules:\n"
        "- Pick the minimum set of agents that covers the message (usually exactly one).\n"
        "- Resolve pronouns and references like \"them\"/\"those\"/\"that product\" using the "
        "conversation so each agent question stands alone.\n"
        "- If the message asks for an opinion or recommendation about something already "
        "discussed, still route to the agent(s) whose data supports the advice so the numbers "
        "are fresh.\n"
        "- Only use agent keys product_pl, usage, renewal.\n\n"
        f"The user is currently on the '{page or 'unknown'}' page.\n\n"
        f"Conversation so far:\n{_fmt_history(history)}\n\n"
        f"User's latest message: {question}"
    )
    data = _extract_json(_llm(prompt, wait_seconds=60))
    spaces = [s for s in (data.get("spaces") or []) if s in GENIE_SPACES]
    if not spaces:
        spaces = ["product_pl"]
    queries = data.get("queries") if isinstance(data.get("queries"), dict) else {}
    return {"spaces": spaces, "queries": queries}


def _evidence_block(gathered) -> str:
    """Compact, token-bounded rendering of each agent's numbers for the synthesizer."""
    parts = []
    for sk, subq, payload in gathered:
        lines = [f"### {AGENT_LABELS.get(sk, sk)} agent — asked: {subq}"]
        if payload.get("error"):
            lines.append(f"(agent error: {payload['error']})")
        if payload.get("answer_text"):
            lines.append(str(payload["answer_text"])[:800])
        for a in payload.get("attachments", []):
            if a.get("type") != "query":
                continue
            cols = a.get("columns") or []
            rows = a.get("rows") or []
            if cols and rows:
                lines.append("Data — " + " | ".join(str(c) for c in cols))
                for r in rows[:20]:
                    lines.append("  " + " | ".join(str(c)[:60] for c in r))
        parts.append("\n".join(lines))
    return "\n\n".join(parts) if parts else "(no data returned by any agent)"


def _synthesize(question: str, history, gathered):
    """Turn the gathered agent numbers into a conversational executive answer + 2 follow-ups."""
    prompt = (
        "You are a sharp, concise CFO analytics advisor for Beacon Data Group, a market-data "
        "company that sells data feeds and datasets. You speak conversationally to a finance "
        "executive. You were given results from specialist data agents; use ONLY those numbers "
        "and name the specific products, clients, vendors and figures that matter.\n\n"
        "Guidelines:\n"
        "- Lead with the direct answer. Keep it to 2-6 short sentences or a few tight bullets.\n"
        "- No preamble like \"based on the data provided\". No dumping of full tables — the UI "
        "shows the underlying tables and charts beneath your answer.\n"
        "- When the user asks for an opinion or recommendation, take a clear point of view and "
        "give 2-3 concrete actions.\n"
        "- When margins are weak and the cost drivers are heavy cloud-infrastructure spend or "
        "aging/on-prem systems, connect it to a technology-modernization opportunity (migrating "
        "off legacy on-prem pipelines, re-architecting or right-sizing cloud workloads).\n"
        "- Do not invent numbers. If an agent returned no data, say so briefly.\n\n"
        f"User's question: {question}\n\n"
        f"Conversation so far:\n{_fmt_history(history)}\n\n"
        f"Agent results:\n{_evidence_block(gathered)}\n\n"
        "Write your answer in markdown. Then on its own line put the exact token [[FOLLOWUPS]] "
        "and, below it, exactly 2 short follow-up questions the executive is likely to ask next "
        "(one per line, each starting with \"- \")."
    )
    raw = _llm(prompt, wait_seconds=120)
    answer, followups = raw, []
    if "[[FOLLOWUPS]]" in raw:
        answer, tail = raw.split("[[FOLLOWUPS]]", 1)
        followups = [re.sub(r"^[-*]\s*", "", ln).strip()
                     for ln in tail.splitlines() if ln.strip().lstrip("-* ").strip()]
        followups = [f for f in followups if f][:2]
    return {"answer": answer.strip(), "followups": followups}


def _genie_converse(ac, space_id: str, question: str, prev_conv_id=None, poll_seconds: int = 90):
    """Start or continue a Genie conversation and poll to a terminal state. Returns
    (conversation_id, message_id, raw_message)."""
    if prev_conv_id:
        started = ac.do("POST", f"/api/2.0/genie/spaces/{space_id}/conversations/"
                                f"{prev_conv_id}/messages",
                        body={"content": question, "enable_visualization": True})
        cid = prev_conv_id
    else:
        started = ac.do("POST", f"/api/2.0/genie/spaces/{space_id}/start-conversation",
                        body={"content": question, "enable_visualization": True})
        cid = started.get("conversation_id") or (started.get("conversation") or {}).get("id")
    mid = (started.get("message_id") or (started.get("message") or {}).get("id")
           or started.get("id"))
    if not cid or not mid:
        raise RuntimeError(f"Genie did not return a conversation/message id: {started}")
    terminal = {"COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"}
    msg = {}
    for _ in range(poll_seconds):
        msg = ac.do("GET", f"/api/2.0/genie/spaces/{space_id}/conversations/{cid}/messages/{mid}")
        if (msg.get("status") or "").upper() in terminal:
            break
        time.sleep(1.0)
    return cid, mid, msg


def _supervise(question: str, history, convs, page: str) -> dict:
    """The supervisor pipeline: route -> query Genie space(s) concurrently -> synthesize a
    natural answer. Returns the frontend payload dict. Raises on hard failure.
    """
    if not any(GENIE_SPACES.values()):
        raise RuntimeError("No Genie agents configured")

    route = _route(question, history, page)
    spaces = route["spaces"]
    ac = w().api_client

    def _consult(sk):
        sid = GENIE_SPACES.get(sk)
        subq = (route["queries"].get(sk) or question).strip()
        try:
            cid, mid, msg = _genie_converse(ac, sid, subq, convs.get(sk))
            status = (msg.get("status") or "").upper()
            if status != "COMPLETED":
                return sk, subq, {"answer_text": None, "attachments": [],
                                  "conversation_id": cid,
                                  "error": f"agent status {status or 'unknown'}"}
            payload = _genie_message_payload(ac, sid, cid, mid, msg)
            payload["conversation_id"] = cid
            return sk, subq, payload
        except Exception as e:
            log.warning("supervisor sub-call to %s failed: %s", sk, e)
            return sk, subq, {"answer_text": None, "attachments": [], "error": str(e)}

    # Run the (usually 1-2) space consultations concurrently.
    results = {}
    with ThreadPoolExecutor(max_workers=min(3, len(spaces))) as ex:
        for sk, subq, payload in ex.map(_consult, spaces):
            results[sk] = (subq, payload)

    gathered, attachments, agents_used = [], [], []
    new_convs = dict(convs)
    for sk in spaces:                       # preserve routing order
        subq, payload = results[sk]
        gathered.append((sk, subq, payload))
        if payload.get("conversation_id"):
            new_convs[sk] = payload["conversation_id"]
        if not payload.get("error"):
            agents_used.append(AGENT_LABELS.get(sk, sk))
        for a in payload.get("attachments", []):
            if a.get("type") in ("query", "viz"):
                attachments.append(a)

    synth = _synthesize(question, history, gathered)
    if synth["followups"]:
        attachments.append({"type": "suggested_questions", "questions": synth["followups"]})

    return {"answer_text": synth["answer"] or "I couldn't find an answer for that.",
            "agents_used": agents_used, "attachments": attachments,
            "conversations": new_convs, "routed": spaces}


@app.route("/api/agent/ask", methods=["POST"])
def agent_ask():
    """Synchronous supervisor (kept for direct/testing use). See /api/agent/ask_async for the
    background-job flow the UI uses so slow Genie answers survive page navigation."""
    try:
        body = request.get_json(force=True) or {}
        question = (body.get("question") or "").strip()
        if not question:
            return jsonify(error="empty question"), 400
        convs = body.get("conversations") if isinstance(body.get("conversations"), dict) else {}
        return jsonify(_supervise(question, body.get("history") or [], convs,
                                  (body.get("page") or "").strip()))
    except Exception as e:
        log.exception("agent_ask failed")
        return jsonify(error=str(e), type=type(e).__name__), 500


# ---- Async supervisor jobs ----
# The supervisor can take 30-90s (Genie + two LLM hops). Running it in a background thread and
# handing back a job_id lets the chat keep working while the user navigates; the client polls
# /api/agent/result and shows the answer (and a notification) when it lands. In-memory store is
# fine: the app is a single Flask process, and unfetched results are transient.
_agent_jobs = {}
_agent_jobs_lock = threading.Lock()
_AGENT_JOB_TTL = 1800   # seconds; prune answers nobody fetched


def _prune_agent_jobs():
    cutoff = time.time() - _AGENT_JOB_TTL
    with _agent_jobs_lock:
        for jid in [j for j, v in _agent_jobs.items() if v.get("ts", 0) < cutoff]:
            _agent_jobs.pop(jid, None)


def _run_agent_job(job_id, question, history, convs, page):
    try:
        result = _supervise(question, history, convs, page)
        with _agent_jobs_lock:
            _agent_jobs[job_id] = {"status": "done", "result": result, "ts": time.time()}
    except Exception as e:
        log.exception("agent job %s failed", job_id)
        with _agent_jobs_lock:
            _agent_jobs[job_id] = {"status": "error", "error": str(e),
                                   "type": type(e).__name__, "ts": time.time()}


@app.route("/api/agent/ask_async", methods=["POST"])
def agent_ask_async():
    """Submit a supervisor question; returns {job_id} immediately. Poll /api/agent/result."""
    body = request.get_json(force=True) or {}
    question = (body.get("question") or "").strip()
    if not question:
        return jsonify(error="empty question"), 400
    _prune_agent_jobs()
    history = body.get("history") or []
    convs = body.get("conversations") if isinstance(body.get("conversations"), dict) else {}
    page = (body.get("page") or "").strip()
    job_id = uuid.uuid4().hex
    with _agent_jobs_lock:
        _agent_jobs[job_id] = {"status": "running", "ts": time.time()}
    threading.Thread(target=_run_agent_job,
                     args=(job_id, question, history, convs, page), daemon=True).start()
    return jsonify(job_id=job_id, status="running")


@app.route("/api/agent/result")
def agent_result():
    """Poll a submitted job. 404 means the job is unknown (e.g. the app restarted)."""
    job_id = request.args.get("job_id", "")
    with _agent_jobs_lock:
        job = _agent_jobs.get(job_id)
    if not job:
        return jsonify(status="unknown"), 404
    if job["status"] == "running":
        return jsonify(status="running")
    if job["status"] == "error":
        return jsonify(status="error", error=job.get("error"), type=job.get("type"))
    # Idempotent: leave the result in place (polls may repeat / another tab may read it); the
    # TTL prune frees it later.
    return jsonify(status="done", result=job["result"])

def _warm_lakebase():
    """Best-effort: prime the cached Lakebase credential + connection off the request path
    so the first product drill-down is fast too."""
    try:
        lakebase_query_many([("SELECT 1", ())])
        log.info("Lakebase connection warmed")
    except Exception as e:
        log.warning("Lakebase warmup failed (will lazy-init on first request): %s", e)


threading.Thread(target=_warm_lakebase, daemon=True).start()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
