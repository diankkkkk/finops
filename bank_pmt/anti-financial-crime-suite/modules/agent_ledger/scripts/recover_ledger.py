"""
One-shot recovery for the agent_ledger after a setup re-run wiped the data tables
(CREATE OR REPLACE emptied agent_summary/agent_steps/agent_decisions on 2026-06-29).

Restores the Delta tables from time-travel (no re-extraction needed), then triggers
the Lakebase synced-table pipelines and verifies row counts in both Delta and Postgres.

Run as yourself (bypasses the agent auto-mode guard):
  DATABRICKS_CONFIG_PROFILE=e2-azure uv run --with databricks-sdk --with 'psycopg[binary]' \
    python3 scripts/recover_ledger.py
"""
import time, uuid, psycopg
from psycopg.rows import dict_row
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
CAT = "michael_uryukin"
FQN = f"{CAT}.agent_ledger"

# Agent Ledger SQL warehouse (for RESTORE / DESCRIBE HISTORY)
wh = next(x for x in w.warehouses.list() if x.name == "Agent Ledger Warehouse")
print(f"warehouse: {wh.name} ({wh.id})")

def sql(q):
    r = w.statement_execution.execute_statement(warehouse_id=wh.id, statement=q, wait_timeout="50s")
    st = r.status.state.value if r.status and r.status.state else "?"
    rows = r.result.data_array if (r.result and r.result.data_array) else []
    return st, rows

def latest_data_version_before_wipe(tbl):
    """Find the version just before the most recent CREATE OR REPLACE TABLE."""
    _, rows = sql(f"SELECT version, operation FROM (DESCRIBE HISTORY {FQN}.{tbl}) ORDER BY version DESC LIMIT 20")
    for i, (ver, op) in enumerate(rows):
        if op == "CREATE OR REPLACE TABLE":
            # the next row (older) is the last pre-wipe version
            if i + 1 < len(rows):
                return int(rows[i + 1][0])
    return None

# Confirmed targets from history; agent_decisions resolved dynamically.
targets = {"agent_summary": 2316, "agent_steps": 313}
for t in ["agent_decisions"]:
    v = latest_data_version_before_wipe(t)
    if v is not None:
        targets[t] = v

for tbl, ver in targets.items():
    _, cnt_now = sql(f"SELECT count(*) FROM {FQN}.{tbl}")
    _, cnt_tgt = sql(f"SELECT count(*) FROM {FQN}.{tbl} VERSION AS OF {ver}")
    n_now, n_tgt = int(cnt_now[0][0]), int(cnt_tgt[0][0])
    if n_now >= n_tgt and n_tgt > 0:
        print(f"{tbl}: current {n_now} >= target v{ver} {n_tgt} — skip restore")
        continue
    if n_tgt == 0:
        print(f"{tbl}: target v{ver} also empty — skip")
        continue
    print(f"{tbl}: restoring {n_now} -> v{ver} ({n_tgt} rows)...")
    state, _ = sql(f"RESTORE TABLE {FQN}.{tbl} TO VERSION AS OF {ver}")
    _, after = sql(f"SELECT count(*) FROM {FQN}.{tbl}")
    print(f"  restore {state}; now {int(after[0][0])} rows")

# Trigger Lakebase sync
print("\n-- triggering Lakebase sync --")
synced = ["agent_summary", "agent_steps", "clean_spans", "agent_decisions"]
pids = {}
for t in synced:
    stt = w.database.get_synced_database_table(name=f"{CAT}.agent_ledger_pg.{t}")
    pid = stt.data_synchronization_status.pipeline_id
    pids[t] = pid
    try:
        w.pipelines.start_update(pipeline_id=pid); print(f"triggered {t}")
    except Exception as e:
        print(f"trigger {t}: {type(e).__name__} {str(e)[:120]}")
deadline = time.time() + 540; done = set()
while time.time() < deadline and len(done) < len(synced):
    for t in synced:
        if t in done: continue
        s = str(getattr(w.database.get_synced_database_table(name=f"{CAT}.agent_ledger_pg.{t}").data_synchronization_status, "detailed_state", ""))
        if "ONLINE_NO_PENDING_UPDATE" in s: done.add(t); print(f"{t}: synced")
        elif "FAIL" in s.upper(): done.add(t); print(f"{t}: FAILED")
    if len(done) < len(synced): time.sleep(10)

# Verify Postgres
inst = w.database.get_database_instance(name="agent-ledger-db")
cred = w.database.generate_database_credential(request_id=str(uuid.uuid4()), instance_names=["agent-ledger-db"])
c = psycopg.connect(host=inst.read_write_dns, dbname="databricks_postgres",
                    user=w.current_user.me().user_name, password=cred.token,
                    sslmode="require", autocommit=True, row_factory=dict_row)
print("\n-- Postgres counts after recovery --")
for t in synced:
    with c.cursor() as cur:
        cur.execute(f"SELECT count(*) n FROM agent_ledger_pg.{t}")
        print(f"  {t}: {cur.fetchall()[0]['n']}")
c.close()
print("\nDONE — reload the app.")
