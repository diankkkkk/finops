# Databricks notebook source
# ──────────────────────────────────────────────────────────────────────────
# Reverse-ETL: gold_* → Lakebase app.* mirror, as the LAST step of the nightly
# portfolio-scan job (runs right after the SDP pipeline refreshes gold).
#
# Why a job task and not a Lakebase synced table: app.findings is BOTH the
# read-mirror of gold_findings AND the agent's write surface — commit_remediation
# mutates status / decision_log / briefing_ready on Approve. A synced table is
# read-only in Postgres (any app write breaks its pipeline), and a blind reload
# would erase approvals. So we UPSERT only the gold-OWNED columns and leave the
# agent-owned columns untouched.
#
# Idempotent. Reads gold via Spark (serverless job has a session), writes via a
# short-lived Lakebase OAuth token (psycopg).
# ──────────────────────────────────────────────────────────────────────────

# COMMAND ----------
# psycopg (v3) ships on the serverless/ML runtime. Import it directly; only
# fall back to an in-session pip install if it's genuinely absent — and avoid
# dbutils.library.restartPython(), whose mid-notebook interpreter restart makes
# the first task attempt look like a SIGABRT crash and forces a retry.
try:
    import psycopg
except ModuleNotFoundError:
    import subprocess, sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "psycopg[binary]"])
    import psycopg

from databricks.sdk import WorkspaceClient

# Job parameters (wired on the task; defaults match this demo).
dbutils.widgets.text("catalog", "solution_builder")
dbutils.widgets.text("schema", "demo_managed_services_incident_cockpit_d849bb")
dbutils.widgets.text("lakebase_endpoint",
                     "projects/dbdemos-asset-generator-6/branches/production/endpoints/primary")
dbutils.widgets.text("pg_database", "dbgen_sdi_d849bb")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
ENDPOINT = dbutils.widgets.get("lakebase_endpoint")
PG_DATABASE = dbutils.widgets.get("pg_database")
FQ = f"{CATALOG}.{SCHEMA}"

# COMMAND ----------
# Pull the three gold tables Spark-side as plain Python rows.
def rows(table, cols):
    df = spark.table(f"{FQ}.{table}").select(*cols)
    return [r.asDict() for r in df.collect()]

findings = rows("gold_findings", [
    "finding_id", "title", "severity", "status", "domain", "clients_affected",
    "summary", "recommended_action", "credits_exposed_usd", "handoffs_per_incident",
    "cohort_norm", "fcr_delta", "breach_window_days", "escalating_weeks",
    "expected_impact",
    # root-cause facts (→ app.findings.root_cause jsonb) — same set as app/server/db/sync.ts
    "mistriage_pct", "handoff_growth_from_mistriage_pct", "top_categories",
    "benchmark_client", "benchmark_hpi", "benchmark_intake_design", "breach_client",
    "volume_change_pct", "routing_not_demand", "comparable_clients",
])
paths = rows("gold_remediation_paths", [
    "path_id", "finding_id", "title", "recommendation", "confidence",
    "expected_impact", "effort", "addresses_root_cause", "msa_constraint",
])
scorecard = rows("gold_client_scorecard", [
    "client_name", "practice", "tier", "region", "is_affected",
    "sla_attainment_pct", "open_backlog", "fcr_pct", "avg_csat",
    "cost_to_serve_usd", "handoffs_per_incident", "dwell_hours",
    "credits_exposed_usd", "sla_target_pct", "fcr_target_pct",
    "dwell_target_hours", "margin_target_pct", "arr_usd", "renewal_in_days",
    "msa_id", "change_window_rule", "named_resource_clause",
    "manager_name", "manager_email", "health_status", "breach_window_days",
    "cost_per_ticket_usd", "incidents_30d", "backlog_trend_now", "backlog_trend_base",
    "backlog_trend_weeks",
])
print(f"gold rows → findings {len(findings)} | paths {len(paths)} | scorecard {len(scorecard)}")

# COMMAND ----------
# Connect to Lakebase with a fresh OAuth token (valid ~1h; one-shot job).
w = WorkspaceClient()
ep = w.postgres.get_endpoint(name=ENDPOINT)
host = ep.status.hosts.host
user = w.current_user.me().user_name
oauth_token = w.postgres.generate_database_credential(endpoint=ENDPOINT).token
# libpq reads the short-lived token from a private temp credential file (0600),
# removed right after connecting — nothing credential-shaped in code or env.
import os, tempfile
_fd, _cred_file = tempfile.mkstemp()
with os.fdopen(_fd, "w") as _f:
    _f.write(f"{host}:5432:{PG_DATABASE}:{user}:{oauth_token}\n")
os.chmod(_cred_file, 0o600)
try:
    conn = psycopg.connect(host=host, dbname=PG_DATABASE, user=user, sslmode="require",
                           autocommit=False, passfile=_cred_file)
finally:
    os.remove(_cred_file)
print(f"connected to {host}/{PG_DATABASE} as {user}")

# COMMAND ----------
def norm_clients(v):
    """clients_affected is a comma-joined string in gold; app.findings wants
    a JSONB array. Return a Python list; psycopg adapts via json."""
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return list(v)
    return [s.strip() for s in str(v).split(",") if s.strip()]

import json

def num(v):
    return None if v is None else float(v)

def root_cause(f):
    """Same jsonb shape the app's boot sync writes (FindingRootCause)."""
    return json.dumps({
        "mistriagePct": num(f["mistriage_pct"]),
        "handoffGrowthFromMistriagePct": num(f["handoff_growth_from_mistriage_pct"]),
        "topCategories": f["top_categories"],
        "benchmarkClient": f["benchmark_client"],
        "benchmarkHpi": num(f["benchmark_hpi"]),
        "benchmarkIntakeDesign": f["benchmark_intake_design"],
        "breachClient": f["breach_client"],
        "volumeChangePct": num(f["volume_change_pct"]),
        "routingNotDemand": f["routing_not_demand"],
        "comparableClients": num(f["comparable_clients"]),
    })

HEALTH = ("healthy", "watch", "at_risk", "benchmark")
bad = [s["client_name"] for s in scorecard if s["health_status"] not in HEALTH]
if bad:  # contract violation is a pipeline bug — fail rather than invent a status
    raise ValueError(f"unknown health_status for {bad}")

with conn.cursor() as cur:
    # Make the job self-sufficient for ADDITIVE columns: ensure any gold-owned
    # column the app's ORM migrations add also exists here, so a nightly run
    # never has to wait for an app reboot to apply a drizzle migration. These
    # are idempotent no-ops once the column exists.
    cur.execute(
        "ALTER TABLE app.findings ADD COLUMN IF NOT EXISTS recommended_action text"
    )
    cur.execute("ALTER TABLE app.findings ADD COLUMN IF NOT EXISTS root_cause jsonb")
    for col, typ in [("cost_per_ticket_usd", "double precision"), ("incidents_30d", "integer"),
                     ("backlog_trend_now", "integer"), ("backlog_trend_base", "integer"),
                     ("backlog_trend_weeks", "integer")]:
        cur.execute(f"ALTER TABLE app.client_scorecard ADD COLUMN IF NOT EXISTS {col} {typ}")

    # ── findings: UPSERT gold-owned columns ONLY. status / decision_log /
    #    briefing_ready / created_at are agent-owned — never overwrite them so
    #    an in-flight approval survives the nightly refresh. New findings insert
    #    with the default 'open' status.
    for f in findings:
        cur.execute(
            """
            INSERT INTO app.findings
              (finding_id, title, severity, status, domain, clients_affected,
               summary, recommended_action, credits_exposed_usd, handoffs_per_incident,
               cohort_norm, fcr_delta, breach_window_days, escalating_weeks, expected_impact,
               root_cause)
            VALUES
              (%(finding_id)s, %(title)s, %(severity)s, 'open', %(domain)s,
               %(clients)s::jsonb, %(summary)s, %(recommended_action)s, %(credits_exposed_usd)s,
               %(handoffs_per_incident)s, %(cohort_norm)s, %(fcr_delta)s,
               %(breach_window_days)s, %(escalating_weeks)s, %(expected_impact)s,
               %(root_cause)s::jsonb)
            ON CONFLICT (finding_id) DO UPDATE SET
              title                 = EXCLUDED.title,
              severity              = EXCLUDED.severity,
              domain                = EXCLUDED.domain,
              clients_affected      = EXCLUDED.clients_affected,
              summary               = EXCLUDED.summary,
              recommended_action    = EXCLUDED.recommended_action,
              credits_exposed_usd   = EXCLUDED.credits_exposed_usd,
              handoffs_per_incident = EXCLUDED.handoffs_per_incident,
              cohort_norm           = EXCLUDED.cohort_norm,
              fcr_delta             = EXCLUDED.fcr_delta,
              breach_window_days    = EXCLUDED.breach_window_days,
              escalating_weeks      = EXCLUDED.escalating_weeks,
              expected_impact       = EXCLUDED.expected_impact,
              root_cause            = EXCLUDED.root_cause
            """,
            {**f,
             "severity": f["severity"] if f["severity"] in ("HIGH", "MEDIUM", "LOW", "pattern") else "pattern",
             "clients": json.dumps(norm_clients(f["clients_affected"])),
             "root_cause": root_cause(f)},
        )

    # ── remediation_paths: full UPSERT (no agent-owned columns here).
    for p in paths:
        cur.execute(
            """
            INSERT INTO app.remediation_paths
              (path_id, finding_id, title, recommendation, confidence,
               expected_impact, effort, addresses_root_cause, msa_constraint)
            VALUES
              (%(path_id)s, %(finding_id)s, %(title)s, %(recommendation)s,
               %(confidence)s, %(expected_impact)s, %(effort)s,
               %(addresses_root_cause)s, %(msa_constraint)s)
            ON CONFLICT (path_id) DO UPDATE SET
              finding_id          = EXCLUDED.finding_id,
              title               = EXCLUDED.title,
              recommendation      = EXCLUDED.recommendation,
              confidence          = EXCLUDED.confidence,
              expected_impact     = EXCLUDED.expected_impact,
              effort              = EXCLUDED.effort,
              addresses_root_cause= EXCLUDED.addresses_root_cause,
              msa_constraint      = EXCLUDED.msa_constraint
            """,
            p,
        )

    # ── client_scorecard: full UPSERT keyed on client_name.
    for s in scorecard:
        cur.execute(
            """
            INSERT INTO app.client_scorecard
              (client_name, practice, tier, region, is_affected,
               sla_attainment_pct, open_backlog, fcr_pct, avg_csat,
               cost_to_serve_usd, handoffs_per_incident, dwell_hours,
               credits_exposed_usd, sla_target_pct, fcr_target_pct,
               dwell_target_hours, margin_target_pct, arr_usd, renewal_in_days,
               msa_id, change_window_rule, named_resource_clause,
               manager_name, manager_email, health_status, breach_window_days,
               cost_per_ticket_usd, incidents_30d, backlog_trend_now, backlog_trend_base,
               backlog_trend_weeks)
            VALUES
              (%(client_name)s, %(practice)s, %(tier)s, %(region)s, %(is_affected)s,
               %(sla_attainment_pct)s, %(open_backlog)s, %(fcr_pct)s, %(avg_csat)s,
               %(cost_to_serve_usd)s, %(handoffs_per_incident)s, %(dwell_hours)s,
               %(credits_exposed_usd)s, %(sla_target_pct)s, %(fcr_target_pct)s,
               %(dwell_target_hours)s, %(margin_target_pct)s, %(arr_usd)s, %(renewal_in_days)s,
               %(msa_id)s, %(change_window_rule)s, %(named_resource_clause)s,
               %(manager_name)s, %(manager_email)s, %(health_status)s, %(breach_window_days)s,
               %(cost_per_ticket_usd)s, %(incidents_30d)s, %(backlog_trend_now)s,
               %(backlog_trend_base)s, %(backlog_trend_weeks)s)
            ON CONFLICT (client_name) DO UPDATE SET
              practice=EXCLUDED.practice, tier=EXCLUDED.tier, region=EXCLUDED.region,
              is_affected=EXCLUDED.is_affected, sla_attainment_pct=EXCLUDED.sla_attainment_pct,
              open_backlog=EXCLUDED.open_backlog, fcr_pct=EXCLUDED.fcr_pct, avg_csat=EXCLUDED.avg_csat,
              cost_to_serve_usd=EXCLUDED.cost_to_serve_usd, handoffs_per_incident=EXCLUDED.handoffs_per_incident,
              dwell_hours=EXCLUDED.dwell_hours, credits_exposed_usd=EXCLUDED.credits_exposed_usd,
              sla_target_pct=EXCLUDED.sla_target_pct, fcr_target_pct=EXCLUDED.fcr_target_pct,
              dwell_target_hours=EXCLUDED.dwell_target_hours, margin_target_pct=EXCLUDED.margin_target_pct,
              arr_usd=EXCLUDED.arr_usd, renewal_in_days=EXCLUDED.renewal_in_days, msa_id=EXCLUDED.msa_id,
              change_window_rule=EXCLUDED.change_window_rule, named_resource_clause=EXCLUDED.named_resource_clause,
              manager_name=EXCLUDED.manager_name, manager_email=EXCLUDED.manager_email,
              health_status=EXCLUDED.health_status, breach_window_days=EXCLUDED.breach_window_days,
              cost_per_ticket_usd=EXCLUDED.cost_per_ticket_usd, incidents_30d=EXCLUDED.incidents_30d,
              backlog_trend_now=EXCLUDED.backlog_trend_now, backlog_trend_base=EXCLUDED.backlog_trend_base,
              backlog_trend_weeks=EXCLUDED.backlog_trend_weeks
            """,
            s,
        )

conn.commit()
conn.close()
print("Lakebase mirror upsert complete — agent-owned columns (status/decision_log/briefing_ready) preserved.")
