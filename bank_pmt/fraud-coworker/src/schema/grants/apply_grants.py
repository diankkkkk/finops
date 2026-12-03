"""Job task apply_grants_gate2 (FR-12): create the gate 2 governance tables, apply the UC and Lakebase
grants from the versioned files in this directory, then verify the result equals the files exactly.

Runs as the deployer. The principals come in as job parameters; nothing here names one. After applying,
the task fails (non-zero exit) when any of these hold, so a drifted workspace is never reported as applied:

- a grant in a file is missing, or one of the four gate 2 principals holds a grant the files do not declare;
- anyone but the approvers group holds MODIFY on fraud.rule_version, directly or through the catalog or
  schema (an inherited ALL PRIVILEGES counts as MODIFY, skill U1), except the grants declared `expect:`;
- the agent SP or the app SP can MODIFY a `fraud` table, directly or through any of its groups (R2, R4,
  parent note 7), or the app SP is a member of the approvers group;
- fraud.rule_version is owned by the app SP or the agent SP;
- any Lakebase role but the approvers group role (and the table owner) can write routing.segment_routing_active,
  or a service principal role can write routing or approvals (lane gov V1: the approver's OBO role upserts);
- fraud_ops.routing_proposal does not have Change Data Feed on (P10: the attestor reads the insert commit);
- a principal in warehouse_permissions.yml does not hold its declared level on the SQL warehouse (when
  --warehouse-id is given).

Re-run after any table recreate: a recreated table loses its grants (gate 1 lesson).
"""
import re
import sys
from collections import namedtuple
from pathlib import Path

if __name__ == "__main__":
    # spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
    ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(ROOT))
else:
    ROOT = Path(__file__).resolve().parents[3]

from src.common import config  # noqa: E402
from src.schema.grants import team_grants  # noqa: E402

HERE = ROOT / "src" / "schema" / "grants"
UC_FILE = HERE / "gate2_grants.sql"
LAKEBASE_FILE = HERE / "gate2_lakebase_grants.sql"
DDL_FILE = ROOT / "src" / "schema" / "ddl" / "gate2_governance.sql"
AUDITOR_FILE = HERE / "gate2_auditor_grants.sql"  # CS-10, applied only once the auditors group exists
GATEWAY_FILE = HERE / "gate2_gateway_grants.sql"  # Rev 3 F8, each grant pending until its model service exists
WAREHOUSE_FILE = HERE / "warehouse_permissions.yml"  # warehouse ACL entries, PATCHed and verified

PRINCIPAL_KEYS = ("approvers_group", "readers_group", "agent_sp", "app_sp")
# Workspace group names, emails and application ids. No quotes, backticks or whitespace can reach the SQL.
PRINCIPAL = re.compile(r"^[A-Za-z0-9@._+-]{1,128}$")
PLACEHOLDER = re.compile(r"\$\{(\w+)\}")
MODIFYING = frozenset({"MODIFY", "ALL PRIVILEGES"})
TABLE_PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE")
SCHEMA_PRIVILEGES = ("USAGE", "CREATE")

Grant = namedtuple("Grant", "object_type object_key principal privilege")
PgGrant = namedtuple("PgGrant", "role object privilege")  # object: `schema` or `schema.table`


# --- the files ---

def render(text, values):
    """Substitute ${name} from values. Every placeholder must be bound and every principal well formed."""
    for key in PRINCIPAL_KEYS + ("deployer", "scoring_sp", "auditors_group"):
        if key in values and not PRINCIPAL.match(str(values[key])):
            raise ValueError(f"{key} {values[key]!r} is not a principal name")
    missing = sorted({m for m in PLACEHOLDER.findall(text) if m not in values})
    if missing:
        raise ValueError(f"unbound placeholders: {', '.join(missing)}")
    return PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), text)


def statements(text):
    """SQL statements, each ending in `;` at the end of a line. Whole-line `--` comments are dropped."""
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
    return [s.strip() for s in re.split(r";[ \t]*$", body, flags=re.M) if s.strip()]


def _key(quoted):
    return ".".join(p.strip("`") for p in quoted.split("."))


def _privilege(p):
    return " ".join(p.replace("_", " ").upper().split())


_UC_GRANT = re.compile(r"^GRANT (?P<privs>[A-Z ,]+?) ON (?P<type>CATALOG|SCHEMA|TABLE|FUNCTION|MODEL SERVICE) (?P<obj>`[^`]+`(?:\.`[^`]+`)*) TO `(?P<who>[^`]+)`$")
_EXPECT = re.compile(r"^-- expect: (?P<type>CATALOG|SCHEMA|TABLE) (?P<obj>\S+) (?P<who>\S+) (?P<priv>[A-Z_]+)$")


def uc_grants(rendered):
    """The GRANT statements of a rendered UC file, one Grant per privilege."""
    out = set()
    for stmt in statements(rendered):
        m = _UC_GRANT.match(" ".join(stmt.split()))
        if not m:
            raise ValueError(f"not a single-securable GRANT: {stmt[:120]}")
        for priv in m["privs"].split(","):
            out.add(Grant(m["type"], _key(m["obj"]), m["who"], _privilege(priv)))
    return out


def uc_expected_existing(rendered):
    """Grants the file declares as already there and not its to make (`-- expect:` lines)."""
    return {Grant(m["type"], _key(m["obj"]), m["who"], _privilege(m["priv"]))
            for m in (_EXPECT.match(line.strip()) for line in rendered.splitlines()) if m}


def uc_securables(grants):
    return sorted({(g.object_type, g.object_key) for g in grants})


def show_grants_rows(rows):
    """SHOW GRANTS rows (Principal, ActionType, ObjectType, ObjectKey) to Grants. A table's SHOW GRANTS also
    lists what it inherits from its schema and catalog, under their own ObjectType and ObjectKey."""
    return {Grant(str(r["ObjectType"]).upper(), _key(str(r["ObjectKey"])), str(r["Principal"]), _privilege(str(r["ActionType"])))
            for r in rows}


def uc_drift(declared, existing, actual, principals):
    """(missing, extra). Missing: declared grants not in actual. Extra: grants held by the gate 2 principals that
    no file line declares. Grants of other principals are judged by modify_violations, not here."""
    missing = declared - actual
    extra = {g for g in actual if g.principal in principals and g not in declared and g not in existing}
    return missing, extra


def modify_holders(actual, catalog, schema, table):
    """Principals that can MODIFY catalog.schema.table through a grant on it, its schema or its catalog."""
    keys = {("CATALOG", catalog), ("SCHEMA", f"{catalog}.{schema}"), ("TABLE", f"{catalog}.{schema}.{table}")}
    return {g.principal for g in actual if (g.object_type, g.object_key) in keys and g.privilege in MODIFYING}


# What an auditor may hold: reach the record and read it. Anything else (MODIFY, ALL PRIVILEGES, CREATE, ...) breaks
# CS-10's separation of duties, wherever it is granted.
AUDITOR_ALLOWED = frozenset({"USE CATALOG", "USE SCHEMA", "SELECT", "BROWSE"})


def auditor_violations(actual, auditors_group):
    """Every grant the auditors group holds beyond reading, on any securable read (a table's SHOW GRANTS includes what
    it inherits from its schema and catalog)."""
    if not auditors_group:
        return []
    return [f"auditors group {auditors_group} holds {g.privilege} on {g.object_type} {g.object_key}"
            for g in sorted(actual) if g.principal == auditors_group and g.privilege not in AUDITOR_ALLOWED]


def group_in_workspace(w, name):
    """True when the (account) group is visible to this workspace, so UC can grant to it."""
    return bool(name) and any(True for _ in w.groups.list(filter=f'displayName eq "{name}"'))


def auditor_grants(w, values):
    """(rendered auditor grants, status). Status: `off` (no auditors_group), `pending` (the group is not assigned to
    this workspace yet), or `on`."""
    group = values.get("auditors_group") or ""
    if not group:
        return "", "off"
    if not group_in_workspace(w, group):
        return "", "pending"
    return render(AUDITOR_FILE.read_text(), values), "on"


# --- SQL warehouse permissions (warehouse_permissions.yml) ---

WAREHOUSE_LEVELS = ("CAN_VIEW", "CAN_MONITOR", "CAN_USE", "CAN_MANAGE", "IS_OWNER")
WAREHOUSE_KINDS = ("group_name", "service_principal_name", "user_name")
WarehouseEntry = namedtuple("WarehouseEntry", "kind name level")


def warehouse_entries(text, values):
    """Declared entries with principals rendered; an entry whose principal is empty (variable unset) is skipped."""
    import yaml

    out = []
    for e in (yaml.safe_load(text) or {}).get("entries") or []:
        kinds = [k for k in WAREHOUSE_KINDS if k in e]
        if len(kinds) != 1 or e.get("level") not in WAREHOUSE_LEVELS:
            raise ValueError(f"bad warehouse entry {e}")
        name = PLACEHOLDER.sub(lambda m: values.get(m.group(1)) or "", str(e[kinds[0]])).strip()
        if not name:
            continue
        if not PRINCIPAL.match(name):
            raise ValueError(f"unsafe principal {name!r} in warehouse entry")
        out.append(WarehouseEntry(kinds[0], name, e["level"]))
    return out


def warehouse_acl(w, warehouse_id):
    """{(kind, name): highest level held, direct or inherited} from the warehouse's permissions."""
    res = w.api_client.do("GET", f"/api/2.0/permissions/sql/warehouses/{warehouse_id}")
    held = {}
    for a in res.get("access_control_list") or []:
        kind = next((k for k in WAREHOUSE_KINDS if a.get(k)), None)
        if kind is None:
            continue
        levels = [p.get("permission_level") for p in a.get("all_permissions") or [] if p.get("permission_level") in WAREHOUSE_LEVELS]
        if levels:
            held[(kind, a[kind])] = max(levels, key=WAREHOUSE_LEVELS.index)
    return held


def warehouse_missing(entries, held):
    """Entries not held at least at their declared level."""
    return [e for e in entries if (e.kind, e.name) not in held
            or WAREHOUSE_LEVELS.index(held[(e.kind, e.name)]) < WAREHOUSE_LEVELS.index(e.level)]


def apply_warehouse(w, warehouse_id, missing):
    """PATCH adds the missing entries and leaves every other principal as it is (PUT would replace the ACL)."""
    if missing:
        w.api_client.do("PATCH", f"/api/2.0/permissions/sql/warehouses/{warehouse_id}",
                        body={"access_control_list": [{e.kind: e.name, "permission_level": e.level} for e in missing]})


def modify_violations(actual, existing, catalog, approvers_group, agent_sp, agent_groups, fraud_tables,
                      app_sp=None, app_groups=()):
    """What breaks D13 layer two: MODIFY on fraud.rule_version for anyone but the approvers group and the
    `expect:` grants, and any MODIFY on a fraud table for the agent SP or the app SP or a group either belongs to.
    The app SP in the approvers group is a violation on its own (parent note 7): the approver writes under OBO."""
    allowed = {approvers_group} | {g.principal for g in existing if g.privilege in MODIFYING}
    bad = [f"MODIFY on fraud.rule_version held by {p}"
           for p in sorted(modify_holders(actual, catalog, "fraud", "rule_version") - allowed)]
    sps = [("agent SP", agent_sp, agent_groups)] + ([("app SP", app_sp, app_groups)] if app_sp else [])
    for label, sp, groups in sps:
        holders = {sp, *groups}
        for t in sorted(fraud_tables):
            for p in sorted(modify_holders(actual, catalog, "fraud", t) & holders):
                via = "" if p == sp else f" through group {p}"
                bad.append(f"{label} can MODIFY fraud.{t}{via}")
    if app_sp and approvers_group in app_groups:
        bad.append(f"app SP is a member of {approvers_group}")
    return bad


_PG_GRANT = re.compile(r'^GRANT (?P<privs>[A-Z ,]+?) ON (?P<obj>SCHEMA \w+|ALL TABLES IN SCHEMA \w+|\w+\.\w+) TO "(?P<role>[^"]+)"$')


def pg_grants(rendered, tables_in_schema):
    """Expected effective Lakebase privileges per role. `ALL TABLES IN SCHEMA s` expands to the tables
    tables_in_schema(s) lists at verify time."""
    out = set()
    for stmt in statements(rendered):
        stmt = " ".join(stmt.split())
        if not stmt.startswith("GRANT "):
            continue
        m = _PG_GRANT.match(stmt)
        if not m:
            raise ValueError(f"not a recognised Lakebase GRANT: {stmt[:120]}")
        obj = m["obj"]
        if obj.startswith("ALL TABLES IN SCHEMA "):
            objects = [f"{obj.split()[-1]}.{t}" for t in tables_in_schema(obj.split()[-1])]
        elif obj.startswith("SCHEMA "):
            objects = [obj.split()[1]]
        else:
            objects = [obj]
        for o in objects:
            for priv in m["privs"].split(","):
                out.add(PgGrant(m["role"], o, priv.strip()))
    return out


def pg_drift(expected, actual):
    return expected - actual, actual - expected


ROUTING_ACTIVE = "routing.segment_routing_active"
PG_WRITES = frozenset({"INSERT", "UPDATE", "DELETE", "TRUNCATE"})
# Lakebase's built-in admin role (the project owner is a member) holds every table right by design and cannot be
# revoked (10/22 live run). It is the platform admin path, not an app or agent path, so it is exempt like the owner.
PLATFORM_ADMIN_ROLES = frozenset({"databricks_superuser"})


def pg_write_violations(actual, routing_grantees, approvers_role, sp_roles, owner, team_roles=()):
    """What breaks the Lakebase layer (V1). `actual` is the effective privileges of the declared roles;
    `routing_grantees` is every (grantee, privilege) on the active routing table, so an undeclared role is seen too."""
    bad = [f"service principal role {g.role} can {g.privilege} {g.object}" for g in sorted(actual)
           if g.role in sp_roles and g.privilege in PG_WRITES and g.object.split(".")[0] in ("routing", "approvals")]
    bad += [f"role {who} can {priv} {ROUTING_ACTIVE}" for who, priv in sorted(set(routing_grantees))
            if priv in PG_WRITES and who not in (approvers_role, owner, *team_roles) and who not in sp_roles
            and who not in PLATFORM_ADMIN_ROLES]
    if not {"INSERT", "UPDATE"} <= {g.privilege for g in actual if g.role == approvers_role and g.object == ROUTING_ACTIVE}:
        bad.append(f"approvers role {approvers_role} cannot upsert {ROUTING_ACTIVE}")
    return bad


# --- the workspace ---

def _spark_rows(spark, stmt):
    return [r.asDict() for r in spark.sql(stmt).collect()]


def apply_uc(spark, rendered_ddl, rendered_grants):
    for stmt in statements(rendered_ddl):
        spark.sql(stmt)
    for stmt in statements(rendered_grants):
        spark.sql(stmt)


_ON_OBJECT = re.compile(r"ON (TABLE|VIEW|FUNCTION|MODEL SERVICE) `([^`]+)`\.`([^`]+)`\.`([^`]+)`")


def model_service_exists(spark, parts):
    """An AI Gateway model service has no catalog API from Spark; SHOW GRANTS on it fails while it does not exist."""
    try:
        _spark_rows(spark, "SHOW GRANTS ON MODEL SERVICE " + ".".join(f"`{p}`" for p in parts))
        return True
    except Exception:  # noqa: BLE001 (any failure reads as not created yet: pending, never drift)
        return False


def split_pending(spark, rendered_grants):
    """(grants on objects that exist, pending object names). Tables and functions a later component creates (the feed
    simulator's fraud_ops.feed_event and fraud_ops.injector_pick, fraud.segment_metrics, the agent's UC tool functions) are
    pending, not drift; re-run after they exist."""
    kept, pending = [], set()
    for line in rendered_grants.splitlines():
        m = _ON_OBJECT.search(line)
        if m and line.lstrip().upper().startswith(("GRANT", "REVOKE")):
            # Quoted: a name with a hyphen (the AI Gateway <service>_payload tables) is not a bare identifier (10/27).
            kind, name = m.group(1), ".".join(f"`{p}`" for p in m.groups()[1:])
            exists = (model_service_exists(spark, m.groups()[1:]) if kind == "MODEL SERVICE"
                      else spark.catalog.functionExists(name) if kind == "FUNCTION" else spark.catalog.tableExists(name))
            if not exists:
                pending.add(".".join(m.groups()[2:]))
                continue
        kept.append(line)
    return "\n".join(kept), sorted(pending)


def read_uc(spark, catalog, securables):
    """SHOW GRANTS on every declared securable and on every table in schema fraud."""
    fraud_tables = [r["tableName"] for r in _spark_rows(spark, f"SHOW TABLES IN `{catalog}`.`fraud`") if not r.get("isTemporary")]
    targets = set(securables) | {("TABLE", f"{catalog}.fraud.{t}") for t in fraud_tables}
    actual = set()
    for kind, key in sorted(targets):
        quoted = ".".join(f"`{p}`" for p in key.split("."))
        actual |= show_grants_rows(_spark_rows(spark, f"SHOW GRANTS ON {kind} {quoted}"))
    return actual, fraud_tables


def table_owner(spark, catalog, schema, table):
    rows = _spark_rows(spark, f"DESCRIBE TABLE EXTENDED `{catalog}`.`{schema}`.`{table}`")
    return next((r["data_type"] for r in rows if r["col_name"] == "Owner"), None)


def cdf_enabled(spark, catalog):
    rows = _spark_rows(spark, f"SHOW TBLPROPERTIES `{catalog}`.`fraud_ops`.`routing_proposal` ('delta.enableChangeDataFeed')")
    return bool(rows) and str(rows[0]["value"]).lower() == "true"


# The approval record: proposals and the audit are append-only in Delta itself, so a grant that covers UPDATE or
# DELETE (approvers' MODIFY on the audit, the agent's MODIFY on proposals) cannot rewrite or erase a row (review
# H1, H2). CREATE TABLE IF NOT EXISTS does not change a table made before the property, so the DDL also sets it.
APPEND_ONLY_TABLES = ("routing_proposal", "routing_change_audit", "demo_run", "demo_reset_request", "ai_spend", "ai_budget_events",
                      "routing_override")


def append_only_missing(spark, catalog):
    out = []
    for t in APPEND_ONLY_TABLES:
        rows = _spark_rows(spark, f"SHOW TBLPROPERTIES `{catalog}`.`fraud_ops`.`{t}` ('delta.appendOnly')")
        if not (rows and str(rows[0]["value"]).lower() == "true"):
            out.append(t)
    return out


def sp_groups(w, application_id):
    """Display names of the groups (workspace and account) a service principal belongs to."""
    sps = list(w.service_principals.list(filter=f'applicationId eq "{application_id}"'))
    if len(sps) != 1:
        raise SystemExit(f"service principal {application_id} not found in the workspace")
    return sorted(g.display for g in (sps[0].groups or []) if g.display)


def apply_lakebase(conn, rendered):
    with conn.cursor() as cur:
        for stmt in statements(rendered):
            cur.execute(stmt)
    conn.commit()


def read_lakebase(conn, roles, schemas):
    """Effective privileges (ownership and membership included) of each role on each schema and table."""
    actual, tables = set(), {}
    with conn.cursor() as cur:
        for s in schemas:
            cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = %s ORDER BY tablename", (s,))
            tables[s] = [r[0] for r in cur.fetchall()]
        for role in roles:
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
            if cur.fetchone() is None:
                continue
            for s in schemas:
                for p in SCHEMA_PRIVILEGES:
                    cur.execute("SELECT has_schema_privilege(%s, %s, %s)", (role, s, p))
                    if cur.fetchone()[0]:
                        actual.add(PgGrant(role, s, p))
                for t in tables[s]:
                    for p in TABLE_PRIVILEGES:
                        cur.execute("SELECT has_table_privilege(%s, %s, %s)", (role, f"{s}.{t}", p))
                        if cur.fetchone()[0]:
                            actual.add(PgGrant(role, f"{s}.{t}", p))
    return actual, tables


def read_routing_grantees(conn):
    """(grantee, privilege) for every grant on the active routing table, and the table's owner."""
    with conn.cursor() as cur:
        cur.execute("SELECT grantee, privilege_type FROM information_schema.role_table_grants "
                    "WHERE table_schema = 'routing' AND table_name = 'segment_routing_active'")
        grantees = [(r[0], r[1]) for r in cur.fetchall()]
        cur.execute("SELECT tableowner FROM pg_tables WHERE schemaname = 'routing' AND tablename = 'segment_routing_active'")
        row = cur.fetchone()
    return grantees, (row[0] if row else None)


LAKEBASE_SCHEMAS = ("routing", "features", "approvals", "agent")


def verify(spark, w, conn, args, values, uc_text=None):
    """Every finding as a sentence; empty means the workspace equals the files (pending tables excluded)."""
    uc_text = uc_text if uc_text is not None else split_pending(spark, render(UC_FILE.read_text(), values))[0]
    declared, existing = uc_grants(uc_text), uc_expected_existing(uc_text)
    actual, fraud_tables = read_uc(spark, args.catalog, uc_securables(declared | existing))
    principals = {values[k] for k in PRINCIPAL_KEYS} | ({values["auditors_group"]} if values.get("auditors_group") else set())
    missing, extra = uc_drift(declared, existing, actual, principals)
    findings = [f"missing UC grant {g.privilege} on {g.object_type} {g.object_key} to {g.principal}" for g in sorted(missing)]
    findings += [f"undeclared UC grant {g.privilege} on {g.object_type} {g.object_key} to {g.principal}" for g in sorted(extra)]
    findings += auditor_violations(actual, values.get("auditors_group"))
    findings += modify_violations(actual, existing, args.catalog, values["approvers_group"], values["agent_sp"],
                                  sp_groups(w, values["agent_sp"]), fraud_tables,
                                  app_sp=values["app_sp"], app_groups=sp_groups(w, values["app_sp"]))
    owner = table_owner(spark, args.catalog, "fraud", "rule_version")
    if owner in (values["app_sp"], values["agent_sp"]):
        findings.append(f"fraud.rule_version is owned by {owner}")
    if not cdf_enabled(spark, args.catalog):
        findings.append("fraud_ops.routing_proposal does not have delta.enableChangeDataFeed = true")
    findings += [f"fraud_ops.{t} does not have delta.appendOnly = true" for t in append_only_missing(spark, args.catalog)]
    sp_roles = (values["app_sp"], values["agent_sp"], values["scoring_sp"])
    teams_on = bool(values.get("xb_approvers_group"))
    team_roles = (values["xb_approvers_group"], values["dom_approvers_group"]) if teams_on else ()
    pg_actual, tables = read_lakebase(conn, (values["approvers_group"],) + sp_roles + team_roles, LAKEBASE_SCHEMAS)
    pg_text = render(LAKEBASE_FILE.read_text(), values)
    if teams_on:
        pg_text += "\n" + render(team_grants.LAKEBASE_FILE.read_text(), values)
    pg_expected = pg_grants(pg_text, lambda s: tables.get(s, []))
    pg_missing, pg_extra = pg_drift(pg_expected, pg_actual)
    findings += [f"missing Lakebase {g.privilege} on {g.object} to {g.role}" for g in sorted(pg_missing)]
    # The agent role owns the checkpointer tables it creates in `agent`; that is the only ownership it has.
    findings += [f"undeclared Lakebase {g.privilege} on {g.object} to {g.role}" for g in sorted(pg_extra)
                 if not (g.role == values["agent_sp"] and g.object.startswith("agent."))]
    grantees, owner = read_routing_grantees(conn)
    findings += pg_write_violations(pg_actual, grantees, values["approvers_group"], sp_roles, owner, team_roles)
    if teams_on:
        findings += team_grants.policy_findings(*team_grants.read_policies(conn), values)
        findings += team_grants.row_filter_findings(team_grants.read_row_filters(spark, args.catalog))
    if getattr(args, "warehouse_id", ""):
        entries = warehouse_entries(WAREHOUSE_FILE.read_text(), values)
        findings += [f"missing warehouse {e.level} on {args.warehouse_id} to {e.kind} {e.name}"
                     for e in warehouse_missing(entries, warehouse_acl(w, args.warehouse_id))]
    return findings


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--approvers-group", required=True)
    ap.add_argument("--readers-group", required=True)
    ap.add_argument("--agent-sp", required=True)
    ap.add_argument("--app-sp", required=True)
    ap.add_argument("--scoring-sp", required=True)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default="fraud_online")
    ap.add_argument("--auditors-group", default="", help="CS-10 auditors group; empty: no auditor grants")
    ap.add_argument("--warehouse-id", default="", help="SQL warehouse whose ACL entries warehouse_permissions.yml declares")
    for flag in ("--xb-team-group", "--dom-team-group", "--xb-approvers-group", "--dom-approvers-group"):
        ap.add_argument(flag, default="", help="teams by segment (team_*.sql); all four or none")
    ap.add_argument("--verify-only", action="store_true")
    args = ap.parse_args()
    config.check_catalog(args)

    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    from src.features.seed_online_store import connect

    spark = SparkSession.builder.getOrCreate()
    w = WorkspaceClient()
    values = {"catalog": args.catalog, "deployer": w.current_user.me().user_name, "approvers_group": args.approvers_group,
              "readers_group": args.readers_group, "agent_sp": args.agent_sp, "app_sp": args.app_sp, "scoring_sp": args.scoring_sp}
    auditor_text, auditor_status = auditor_grants(w, {**values, "auditors_group": args.auditors_group.strip()})
    if auditor_status == "on":
        values["auditors_group"] = args.auditors_group.strip()
    elif auditor_status == "pending":
        print(f"GRANTS_PENDING principal {args.auditors_group}: not assigned to this workspace yet; its grants apply "
              "when this job re-runs after the group exists")
    teams = team_grants.team_values(vars(args))
    values.update(teams)
    conn, _ = connect(args.lakebase_project, args.lakebase_database)
    try:
        if not args.verify_only:
            apply_uc(spark, render(DDL_FILE.read_text(), values), "")
        # GATEWAY_FILE (MODEL SERVICE grants) is not applied from Spark: its parser rejects the securable (invalid
        # identifier, 2026-10-27), which failed this job and demo_reset with it. Applied on a SQL warehouse instead.
        team_uc = "\n" + render(team_grants.UC_GRANTS_FILE.read_text(), values) if teams else ""
        if teams and not args.verify_only:
            for table in team_grants.apply_ddl(spark, render(team_grants.UC_DDL_FILE.read_text(), values), statements):
                print(f"GRANTS_PENDING row filter on {table}: not created yet; it applies when this job re-runs after it exists")
        uc_text, pending = split_pending(spark, render(UC_FILE.read_text(), values) + "\n" + auditor_text + team_uc)
        for table in pending:
            print(f"GRANTS_PENDING {table}: not created yet; its grants apply when this job re-runs after it exists")
        if not args.verify_only:
            apply_uc(spark, "", uc_text)
            apply_lakebase(conn, render(LAKEBASE_FILE.read_text(), values))
            if teams:
                apply_lakebase(conn, render(team_grants.LAKEBASE_FILE.read_text(), values))
            if args.warehouse_id:
                entries = warehouse_entries(WAREHOUSE_FILE.read_text(), values)
                apply_warehouse(w, args.warehouse_id, warehouse_missing(entries, warehouse_acl(w, args.warehouse_id)))
        elif not args.warehouse_id:
            print("GRANTS_PENDING warehouse: no --warehouse-id given; warehouse_permissions.yml is not checked")
        findings = verify(spark, w, conn, args, values, uc_text)
    finally:
        conn.close()
    for f in findings:
        print(f"GRANTS_DRIFT {f}")
    if findings:
        raise SystemExit(f"{len(findings)} grant findings; the workspace does not equal the gate 2 grant files")
    print("GRANTS_OK gate 2 UC and Lakebase grants equal the files")


if __name__ == "__main__":
    main()
