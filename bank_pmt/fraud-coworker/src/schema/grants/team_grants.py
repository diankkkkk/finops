"""Teams by segment for apply_grants_gate2 (coworker parity, Spencer 2026-11-13): render, apply and verify
team_uc_ddl.sql, team_uc_grants.sql and team_lakebase.sql. Off unless all four team groups are set, so a target without
teams (fins, demo) is unchanged. Pure apart from the conn and spark it is given."""
import re
from collections import namedtuple
from pathlib import Path

HERE = Path(__file__).resolve().parent
UC_DDL_FILE = HERE / "team_uc_ddl.sql"
UC_GRANTS_FILE = HERE / "team_uc_grants.sql"
LAKEBASE_FILE = HERE / "team_lakebase.sql"

TEAM_KEYS = ("xb_team_group", "dom_team_group", "xb_approvers_group", "dom_approvers_group")
# Group names reach SQL string literals and quoted identifiers: no quotes, backticks or whitespace.
PRINCIPAL = re.compile(r"^[A-Za-z0-9@._+-]{1,128}$")
ROUTING = ("routing", "segment_routing_active")
ROW_FILTERED = (("fraud_ops", "feed_event", "team_response_visible"), ("fraud", "segment_metrics", "team_segment_visible"),
                ("fraud_ops", "routing_change_audit", "team_segment_visible"))

Policy = namedtuple("Policy", "name command roles using check")


OFF = "off"  # the bundle default: an app env value may not be empty, so "off" rather than "" means teams are off


def _team_value(v):
    v = (v or "").strip()
    return "" if v.lower() == OFF else v


def team_values(raw):
    """The four team groups, validated, or {} when teams are off (all four blank or "off"). Some but not all set is an
    error."""
    values = {k: _team_value(raw.get(k)) for k in TEAM_KEYS}
    if not any(values.values()):
        return {}
    missing = [k for k, v in values.items() if not v]
    if missing:
        raise ValueError(f"teams by segment needs all four groups; missing: {', '.join(missing)}")
    for k, v in values.items():
        if not PRINCIPAL.match(v):
            raise ValueError(f"{k} {v!r} is not a group name")
    if len(set(values.values())) != 4:
        raise ValueError("the four team groups must be four different groups")
    return values


def expected_policies(values):
    """The RLS policies team_lakebase.sql creates, as pg_policies reports them (roles '{public}' when no TO)."""
    xb, dom = values["xb_approvers_group"], values["dom_approvers_group"]
    x, d = "(substr(segment_code, 4, 1) = 'X'::text)", "(substr(segment_code, 4, 1) = 'D'::text)"
    return {
        Policy("routing_read", "SELECT", ("public",), "true", None),
        Policy("routing_insert_cross_border", "INSERT", (xb,), None, x),
        Policy("routing_update_cross_border", "UPDATE", (xb,), x, x),
        Policy("routing_insert_domestic", "INSERT", (dom,), None, d),
        Policy("routing_update_domestic", "UPDATE", (dom,), d, d),
    }


def _norm(expr):
    """Postgres stores a policy expression in its own form (casts, parentheses). Compare without them."""
    if expr is None:
        return None
    return re.sub(r"[()\s]|::text", "", str(expr))


def read_policies(conn):
    """RLS on/off for routing.segment_routing_active and its policies, from pg_class and pg_policies."""
    with conn.cursor() as cur:
        cur.execute("SELECT c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = %s AND c.relname = %s", ROUTING)
        row = cur.fetchone()
        cur.execute("SELECT policyname, cmd, roles, qual, with_check FROM pg_policies WHERE schemaname = %s AND tablename = %s",
                    ROUTING)
        rows = cur.fetchall()
    policies = {Policy(n, c, tuple(sorted(r)), _norm(q), _norm(w)) for n, c, r, q, w in rows}
    return (bool(row[0]) if row else False), policies


def policy_findings(enabled, actual, values):
    """Every way the routing RLS differs from team_lakebase.sql. Empty means it equals the file."""
    out = [] if enabled else ["row-level security is off on routing.segment_routing_active"]
    expected = {p._replace(roles=tuple(sorted(p.roles)), using=_norm(p.using), check=_norm(p.check))
                for p in expected_policies(values)}
    by_name = {p.name: p._replace(roles=tuple(sorted(p.roles)), using=_norm(p.using), check=_norm(p.check)) for p in actual}
    for p in sorted(expected):
        got = by_name.get(p.name)
        if got is None:
            out.append(f"RLS policy {p.name} is missing on routing.segment_routing_active")
        elif got != p:
            out.append(f"RLS policy {p.name} differs from team_lakebase.sql: {got}")
    out += [f"undeclared RLS policy {name} on routing.segment_routing_active"
            for name in sorted(set(by_name) - {p.name for p in expected})]
    return out


def read_row_filters(spark, catalog):
    """(schema, table) -> the row filter function's short name, or None, for each table team_uc_ddl.sql filters. A table
    that does not exist yet is left out (pending)."""
    out = {}
    for schema, table, _ in ROW_FILTERED:
        if not spark.catalog.tableExists(f"`{catalog}`.`{schema}`.`{table}`"):
            continue
        rows = spark.sql(f"SELECT filter_name FROM `{catalog}`.information_schema.row_filters "
                         f"WHERE table_schema = '{schema}' AND table_name = '{table}'").collect()
        out[(schema, table)] = rows[0][0].split(".")[-1] if rows else None
    return out


def row_filter_findings(actual):
    """Drift on the tables that exist (`actual` leaves out the pending ones)."""
    return [f"{schema}.{table} has row filter {actual[(schema, table)]!r}, expected {fn!r}"
            for schema, table, fn in ROW_FILTERED if (schema, table) in actual and actual[(schema, table)] != fn]


_ALTER_FILTER = re.compile(r"^ALTER TABLE `([^`]+)`\.`([^`]+)`\.`([^`]+)` SET ROW FILTER", re.I)


def apply_ddl(spark, rendered, statements):
    """Run team_uc_ddl.sql. A row filter on a table a later component creates (feed_event, segment_metrics) is pending,
    not an error: it applies when this job re-runs after the table exists. Returns the pending table names."""
    pending = []
    for stmt in statements(rendered):
        m = _ALTER_FILTER.match(" ".join(stmt.split()))
        if m and not spark.catalog.tableExists(".".join(f"`{p}`" for p in m.groups())):
            pending.append(f"{m.group(2)}.{m.group(3)}")
            continue
        spark.sql(stmt)
    return pending
