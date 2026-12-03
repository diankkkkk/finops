"""The Fraud tile's hats (ADR 0023 item 5): which run-branch tables each hat may read or write, as a kit HatPolicy.

The kit turns a hat into GRANTs for the person's own role on one run branch (fins_coworker.runs.hat_grant_statements).
start_run gives a run's owner the co-approver's tables, so the owner and a co-approver write exactly the same tables.
Nothing here is UPDATE on the run record: its rows are append-only. Only routing takes UPDATE (the approval locks the
active rows FOR UPDATE and upserts them).
"""
from fins_coworker.runs import Hat, HatPolicy, TableGrant

ROUTING = "routing.segment_routing_active"
# The run record (src/schema/lakebase/run_record.sql) that every hat may read.
RECORD = ("run.rule_version", "run.routing_change_audit", "run.quorum_lock", "run.approval")
# What a run's approval writes beyond routing (app live/run_record.py), insert only.
APPROVAL_WRITES = ("run.rule_version", "run.routing_change_audit", "run.quorum_lock", "run.approval",
                   "run.approval_claims", "run.approval_executions")
# What the app SP reads on a run branch (app live/run_record.py RunBook). Never the claims, never a write.
APP_SP_READS = ("run.rule_version", "run.routing_change_audit", "run.quorum_lock", "run.approval",
                "run.approval_executions", "run.hat_grant")


def _reads(*tables):
    return tuple(TableGrant(("SELECT",), t) for t in tables)


FRAUD_HAT_POLICY = HatPolicy({
    Hat.VIEWER: _reads(ROUTING, *RECORD),
    Hat.AUDITOR: _reads(ROUTING, *RECORD, "run.approval_executions", "run.hat_grant"),
    Hat.CO_APPROVER: (TableGrant(("SELECT", "INSERT", "UPDATE"), ROUTING),
                      *(TableGrant(("SELECT", "INSERT"), t) for t in APPROVAL_WRITES),
                      *_reads("run.hat_grant")),
})
