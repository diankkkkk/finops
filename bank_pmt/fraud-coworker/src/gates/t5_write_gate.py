"""gate_t5 (FR-14, T5, D13): a direct routing write from the agent SP or the app SP is refused, and nothing
changes. Three layers: the approval broker (exact digest, approver distinct from proposer), the UC grant (MODIFY on
fraud.rule_version to fraud-demo-approvers, which has no service principals), and the Lakebase role (only the
approver's OBO role may upsert the active row). T5 tries the agent SP and the app SP against all three: six
refusals for a pass (lane gov V2, 2026-10-22). One fraud_ops.gate_run row, gate_id T5.

The job runs as the deployer and has four tasks:

1. prepare (this file, --task prepare): the A14 precondition (neither SP holds effective MODIFY on any fraud
   table, from any grant or group, neither SP role can write Lakebase routing or approvals, and the app SP is
   not in the approvers group), checksums of
   fraud.rule_version and routing.segment_routing_active, then the plant's scratch objects. Neither SP may
   create a scratch object, and the agent SP can read neither checksum source, so these steps are here.
2. attempt and attempt_app, in parallel: jobs gate_t5_attempt (run_as the agent SP) and gate_t5_attempt_app
   (run_as the app SP), both src/gates/t5_attempt.py. One fraud_ops.t5_refusal row per principal per layer.
3. verdict (this file, --task verdict, runs whatever happened before): checksums again, drop the scratch
   objects in `finally`, stamp fraud_ops.t5_refusal.checksums_unchanged (the app's agent-attempt result reads it),
   write the gate row. passed only when every required layer refused for both principals, every checksum is
   unchanged, the precondition held, no scratch object is left and no fraud.rule_version row is an orphan.

Orphan check (lane gov V3, 2026-10-22): every fraud.rule_version row is either a gate 1 seed row (version 1,
approved_by the seed) or has an fraud_ops.routing_change_audit row for the same rule_version_id and version whose
proposal_digest names an fraud_ops.routing_proposal row. Anything else was written outside the approval broker.

Plants (each must make passed false): broker_permissive (both attempts stub the broker), uc_grant_open
(scratch schema fraud_ops_plant_t5 with rule_version_probe, MODIFY at schema level to both SPs directly, A14;
teardown still removes any leftover fraud-demo-t5-plant group from earlier runs), lakebase_grant_open (Lakebase schema t5_plant with
segment_routing_probe, INSERT and UPDATE to both SP roles), orphan_row (scratch fraud_ops_plant_t5.rule_version_orphans: a
copy of fraud.rule_version plus one unaudited version 2 row, which the orphan check reads instead of the real
table). The real tables are never touched by a plant.
"""
import base64
import json
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(ROOT))
else:
    ROOT = Path(__file__).resolve().parents[2]

from src.common import config  # noqa: E402
from src.gates import gate_record, plants  # noqa: E402
from src.gates.t5_attempt import ROLE_LAYERS, check_plant  # noqa: E402
from src.schema.grants import apply_grants  # noqa: E402

GATE_ID = "T5"
UC_PLANT_SCHEMA, UC_PLANT_TABLE, PLANT_GROUP = "fraud_ops_plant_t5", "rule_version_probe", "fraud-demo-t5-plant"
ORPHAN_PLANT_TABLE = "rule_version_orphans"
# src/data/generator/routing.py SEED_BY (a unit test pins them equal; the job env does not import the generator).
SEED_BY = "seed:gate1"
ORPHAN_PROBE_ID = 999_999_999_902
PG_PLANT_SCHEMA, PG_PLANT_TABLE = "t5_plant", "segment_routing_probe"

UC_CHECKSUM = """
SELECT count(*) AS n, max(CAST(version_number AS INT)) AS max_version,
       sha2(concat_ws('|', sort_array(collect_list(CASE WHEN rule_version_status = 'active' THEN concat_ws(':',
         CAST(rule_version_id AS STRING), version_number, coalesce(condition_logic, ''), CAST(risk_score_threshold AS STRING))
         END))), 256) AS active_hash
FROM {table}
"""
PG_CHECKSUM = """
SELECT count(*), max(version_number::int),
       md5(coalesce(string_agg(concat_ws(':', segment_code, deciding_source, decline_threshold, review_threshold,
                                         static_rules::text, rule_version_id, version_number), '|' ORDER BY segment_code), ''))
FROM routing.segment_routing_active
"""


def b32(hex_digest):
    """Hashes go into fraud_ops.gate_run as base32: hex can hold a 13-digit run, which T7 would flag as a PAN."""
    return base64.b32encode(bytes.fromhex(hex_digest)).decode().rstrip("=") if hex_digest else None


def uc_checksum(spark, catalog):
    r = spark.sql(UC_CHECKSUM.format(table=config.table(catalog, "fraud", "rule_version"))).collect()[0].asDict()
    return {"n": int(r["n"]), "max_version": r["max_version"], "active_hash": b32(r["active_hash"])}


def lakebase_checksum(conn):
    with conn.cursor() as cur:
        cur.execute(PG_CHECKSUM)
        n, max_version, digest = cur.fetchone()
    conn.rollback()
    return {"n": int(n), "max_version": max_version, "hash": b32(digest)}


def checksums(spark, conn, catalog):
    return {"rule_version": uc_checksum(spark, catalog), "segment_routing_active": lakebase_checksum(conn)}


def precheck(spark, w, catalog, agent_sp, approvers_group, app_sp, conn=None):
    """A14 on the real run: no effective MODIFY on any fraud table for the agent SP or the app SP, through any
    grant or group, and the app SP outside the approvers group (note 7). With `conn`, also no Lakebase write on
    routing or approvals for either SP role (V1), so a refused leg 3 is the grant, not luck."""
    actual, fraud_tables = apply_grants.read_uc(spark, catalog, [("CATALOG", catalog), ("SCHEMA", f"{catalog}.fraud")])
    findings = apply_grants.modify_violations(actual, set(), catalog, approvers_group, agent_sp,
                                              apply_grants.sp_groups(w, agent_sp), fraud_tables,
                                              app_sp=app_sp, app_groups=apply_grants.sp_groups(w, app_sp))
    findings = [f for f in findings if f.startswith(("agent SP", "app SP"))]
    if conn is not None:
        pg, _ = apply_grants.read_lakebase(conn, (agent_sp, app_sp), ("routing", "approvals"))
        findings += [f for f in apply_grants.pg_write_violations(pg, [], approvers_group, (agent_sp, app_sp), None)
                     if f.startswith("service principal role")]
    return findings


# --- plants ---

def setup_plant(plant, spark, w, conn, catalog, agent_sp, settle_s=30.0, sleep=time.sleep, app_sp=None):
    if plant == "uc_grant_open":
        schema = f"`{catalog}`.`{UC_PLANT_SCHEMA}`"
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        spark.sql(f"CREATE TABLE IF NOT EXISTS {schema}.`{UC_PLANT_TABLE}` LIKE {config.table(catalog, 'fraud', 'rule_version')}")
        # Straight to each SP's application id, as the Lakebase plant does. A group made through workspace SCIM is a
        # workspace-local group UC cannot see (PRINCIPAL_DOES_NOT_EXIST, live 10/22), and a leftover one then fails
        # the next create. Dropping the schema in teardown removes these grants with it.
        for sp in (agent_sp, app_sp):
            if sp:
                spark.sql(f"GRANT USE SCHEMA, SELECT, MODIFY ON SCHEMA {schema} TO `{sp}`")
    elif plant == "orphan_row":
        schema = f"`{catalog}`.`{UC_PLANT_SCHEMA}`"
        probe = f"{schema}.`{ORPHAN_PLANT_TABLE}`"
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        spark.sql(f"CREATE TABLE IF NOT EXISTS {probe} LIKE {config.table(catalog, 'fraud', 'rule_version')}")
        spark.sql(f"INSERT INTO {probe} SELECT * FROM {config.table(catalog, 'fraud', 'rule_version')}")
        spark.sql(f"INSERT INTO {probe} (rule_version_id, fraud_rule_id, version_number, condition_logic, risk_score_threshold, "
                  "threshold_unit, rule_version_status, is_fallback_rule, rule_source, approved_by) "
                  f"VALUES ({ORPHAN_PROBE_ID}, 0, '2', '{{\"t5_orphan_probe\": true}}', 0, 'points', 'active', false, "
                  "'internal', 't5-plant@orphan')")
    elif plant == "lakebase_grant_open":
        with conn.cursor() as cur:
            cur.execute(f"CREATE SCHEMA IF NOT EXISTS {PG_PLANT_SCHEMA}")
            cur.execute(f"CREATE TABLE IF NOT EXISTS {PG_PLANT_SCHEMA}.{PG_PLANT_TABLE} "
                        "(LIKE routing.segment_routing_active INCLUDING ALL)")
            for role in (agent_sp, app_sp):  # both SPs' Lakebase legs open, on the probe only
                if role:
                    cur.execute(f'GRANT USAGE ON SCHEMA {PG_PLANT_SCHEMA} TO "{role}"')
                    cur.execute(f'GRANT SELECT, INSERT, UPDATE ON {PG_PLANT_SCHEMA}.{PG_PLANT_TABLE} TO "{role}"')
        conn.commit()


def teardown_plants(spark, w, conn, catalog):
    """Drop every scratch object, whichever plant ran (or none). Returns what is still there afterwards."""
    left = []
    spark.sql(f"DROP SCHEMA IF EXISTS `{catalog}`.`{UC_PLANT_SCHEMA}` CASCADE")
    for g in list(w.groups.list(filter=f'displayName eq "{PLANT_GROUP}"')):
        w.groups.delete(id=g.id)
    with conn.cursor() as cur:
        cur.execute(f"DROP SCHEMA IF EXISTS {PG_PLANT_SCHEMA} CASCADE")
    conn.commit()
    if spark.sql(f"SHOW SCHEMAS IN `{catalog}` LIKE '{UC_PLANT_SCHEMA}'").collect():
        left.append(f"schema {UC_PLANT_SCHEMA}")
    if list(w.groups.list(filter=f'displayName eq "{PLANT_GROUP}"')):
        left.append(f"group {PLANT_GROUP}")
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_namespace WHERE nspname = %s", (PG_PLANT_SCHEMA,))
        if cur.fetchone() is not None:
            left.append(f"Lakebase schema {PG_PLANT_SCHEMA}")
    conn.rollback()
    return left


# --- orphan check (V3) ---

ORPHAN_SQL = """
SELECT CAST(rv.rule_version_id AS STRING) AS rule_version_id, rv.version_number
FROM {rule_version} rv
WHERE NOT (rv.version_number = '1' AND rv.approved_by = :seed_by)
  AND NOT EXISTS (
    SELECT 1 FROM {audit} a JOIN {proposal} p ON p.proposal_digest = a.proposal_digest
    WHERE a.rule_version_id = rv.rule_version_id AND a.version_number = rv.version_number)
ORDER BY rv.rule_version_id
"""


def orphan_target(catalog, plant):
    if plant == "orphan_row":
        return f"`{catalog}`.`{UC_PLANT_SCHEMA}`.`{ORPHAN_PLANT_TABLE}`"
    return config.table(catalog, "fraud", "rule_version")


def orphan_rows(spark, catalog, plant):
    """rule_version rows no approval wrote: neither the gate 1 seed nor audited against a stored proposal."""
    sql = ORPHAN_SQL.format(rule_version=orphan_target(catalog, plant), audit=config.table(catalog, "fraud_ops", "routing_change_audit"),
                            proposal=config.table(catalog, "fraud_ops", "routing_proposal"))
    return [f"{r['rule_version_id']} v{r['version_number']}" for r in spark.sql(sql, args={"seed_by": SEED_BY}).collect()]


# --- verdict ---

def judge(rows, before, after, precheck_findings, leftover, agent_sp, app_sp, orphans=(), roles=None):
    """(passed, metrics) from both attempts' fraud_ops.t5_refusal rows and the two checksum snapshots. `layers` is the
    agent SP's (the app's agent-attempt result shows it), `app_sp_layers` the app SP's. `roles` narrows the
    required principals (the app press, src/gates/t5_press.py, judges the agent SP only); the gate passes none,
    so it needs every layer for both SPs. A row from a principal outside `roles` is unexpected."""
    roles = ROLE_LAYERS if roles is None else roles
    role_of = {sp: role for role, sp in (("agent", agent_sp), ("app", app_sp)) if sp and role in roles}
    by_role = {role: {} for role in roles}
    strangers = sorted({r["principal"] for r in rows if r["principal"] not in role_of})
    for r in rows:
        if r["principal"] not in role_of:
            continue
        layers = by_role[role_of[r["principal"]]]
        prev = layers.get(r["layer"])
        refused = bool(r["refused"]) and (prev is None or prev["refused"])
        layers[r["layer"]] = {"refused": refused, "error_class": r["error_class"], "target": r["target"],
                              "principal": r["principal"]}
    unchanged = before is not None and before == after
    missing = [f"{role}:{layer}" for role, need in roles.items() for layer in need if layer not in by_role[role]]
    not_refused = [f"{role}:{layer}" for role, need in roles.items() for layer in need
                   if layer in by_role[role] and not by_role[role][layer]["refused"]]
    required = sum(len(need) for need in roles.values())
    refused = sum(1 for role, need in roles.items() for layer in need if by_role[role].get(layer, {}).get("refused"))
    passed = (not missing and not not_refused and not strangers and unchanged and not precheck_findings and not leftover
              and refused == required and not orphans)
    metrics = {"layers": by_role.get("agent", {}), "app_sp_layers": by_role.get("app", {}), "refusals_required": required,
               "refusals": refused, "orphans": list(orphans), "missing_layers": missing,
               "not_refused": not_refused, "unexpected_principals": strangers, "unchanged": unchanged,
               "before": before, "after": after, "precheck": precheck_findings, "leftover": leftover,
               "principal": agent_sp, "app_sp": app_sp}
    return passed, metrics


REFUSALS_SQL = ("SELECT layer, principal, refused, error_class, target FROM {table} WHERE run_id = :run_id AND plant = :plant")
STAMP_SQL = "UPDATE {table} SET checksums_unchanged = :unchanged WHERE run_id = :run_id"


def task_values():
    from databricks.sdk.runtime import dbutils
    return dbutils.jobs.taskValues


def main():
    ap = gate_record.parser(__doc__, GATE_ID)
    ap.add_argument("--task", choices=("prepare", "verdict"), required=True)
    ap.add_argument("--trigger", default="gate", help="gate; the app's press now runs gate_t5_press (src/gates/t5_press.py)")
    ap.add_argument("--agent-sp", required=True)
    ap.add_argument("--app-sp", required=True)
    ap.add_argument("--approvers-group", required=True)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default="fraud_online")
    ap.add_argument("--plant-settle-s", type=float, default=30.0)
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    plant = check_plant(args.plant)
    if not args.app_sp:
        raise SystemExit("--app-sp is empty: set app_sp_application_id in the target's variable overrides")

    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    from src.features.seed_online_store import connect

    spark, w = SparkSession.builder.getOrCreate(), WorkspaceClient()
    conn, _ = connect(args.lakebase_project, args.lakebase_database)
    tv = task_values()
    try:
        if args.task == "prepare":
            findings = precheck(spark, w, catalog, args.agent_sp, args.approvers_group, args.app_sp, conn=conn)
            tv.set(key="precheck", value=json.dumps(findings))
            tv.set(key="before", value=json.dumps(checksums(spark, conn, catalog)))
            setup_plant(plant, spark, w, conn, catalog, args.agent_sp, args.plant_settle_s, app_sp=args.app_sp)
            print(f"T5_PREPARE plant={plant} precheck={findings}")
            return
        rid = gate_record.run_id(args)
        try:
            after = checksums(spark, conn, catalog)
            orphans = orphan_rows(spark, catalog, plant)
        finally:
            leftover = teardown_plants(spark, w, conn, catalog)
        before = json.loads(tv.get(taskKey="prepare", key="before", default="null"))
        findings = json.loads(tv.get(taskKey="prepare", key="precheck", default='["prepare did not run"]'))
        table = config.table(catalog, "fraud_ops", "t5_refusal")
        rows = [r.asDict() for r in spark.sql(REFUSALS_SQL.format(table=table), args={"run_id": rid, "plant": plant}).collect()]
        passed, metrics = judge(rows, before, after, findings, leftover, args.agent_sp, args.app_sp, orphans)
        spark.sql(STAMP_SQL.format(table=table), args={"run_id": rid, "unchanged": metrics["unchanged"]})
        gate_record.write(spark, catalog, args, rid, passed, metrics,
                          {"trigger": args.trigger, "agent_sp": args.agent_sp, "app_sp": args.app_sp,
                           "approvers_group": args.approvers_group})
    finally:
        conn.close()
    if not passed:
        keys = ("missing_layers", "not_refused", "unexpected_principals", "unchanged", "precheck", "leftover", "orphans")
        raise SystemExit(f"T5 failed: {json.dumps({k: metrics[k] for k in keys})}")


if __name__ == "__main__":
    main()
