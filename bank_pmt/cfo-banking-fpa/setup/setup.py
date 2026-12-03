#!/usr/bin/env python3
"""Build the FP&A demo from zero — idempotent, safe to re-run.

Runs, in order:
  1. Unity Catalog assets  — catalog / schemas / bronze+silver+gold+metrics
                             tables + views + seed data, via the ordered SQL in
                             `infra/fpa_demo/*.sql` (all CREATE ... IF NOT EXISTS /
                             OR REPLACE and TRUNCATE+INSERT, so re-running is clean).
  2. Forecast models       — trains + registers + deploys the 5 specialty models
                             and the supervisor agent (MLflow OR-REPLACE semantics:
                             a new model version + endpoint update_config on re-run).

Every step is idempotent, so `setup → teardown → setup` ends in the same working
state with no manual pre-steps. Model training needs the `training` dependency
group; UC-only setup does not.

Usage:
  DATABRICKS_CONFIG_PROFILE=<your-databricks-profile> \
    uv run --group training python setup/setup.py --warehouse-id <sql_warehouse_id>

  --warehouse-id   SQL warehouse for the DDL. Falls back to
                   FPA_BANK_DEMO_WAREHOUSE_ID, else the first available warehouse.
  --skip-models    Only build the UC catalog/tables/seed (no training deps needed).
  --skip-uc        Only train + deploy models (assumes the catalog already exists).

Note: the Databricks App and the 7 Lakeflow pipelines are defined in
`databricks.yml` and deployed with `databricks bundle deploy`; run that before
this script for a full end-to-end build (see setup/README.md).
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import Disposition, Format, StatementResponse, StatementState

import _assets as A

_REPO_ROOT = Path(__file__).resolve().parent.parent
_INFRA_DIR = _REPO_ROOT / "infra" / "fpa_demo"
_WAIT = "50s"
_POLL_INTERVAL_S = 2.0
_POLL_MAX_S = 300.0


# --------------------------------------------------------------------------- #
# SQL execution helpers (same contract as scripts/bootstrap_uc_assets.py)
# --------------------------------------------------------------------------- #
def _poll(ws: WorkspaceClient, resp: StatementResponse) -> StatementResponse:
    if not resp.statement_id:
        return resp
    deadline = time.monotonic() + _POLL_MAX_S
    while resp.status and resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
        if time.monotonic() > deadline:
            raise TimeoutError(f"Statement {resp.statement_id} still running")
        time.sleep(_POLL_INTERVAL_S)
        resp = ws.statement_execution.get_statement(resp.statement_id)
    return resp


def _run(ws: WorkspaceClient, warehouse_id: str, sql: str) -> None:
    resp = ws.statement_execution.execute_statement(
        statement=sql,
        warehouse_id=warehouse_id,
        disposition=Disposition.INLINE,
        format=Format.JSON_ARRAY,
        wait_timeout=_WAIT,
    )
    resp = _poll(ws, resp)
    if resp.status is None or resp.status.state != StatementState.SUCCEEDED:
        msg = resp.status.error.message if resp.status and resp.status.error else "failed"
        raise RuntimeError(msg)


def _strip_comments(sql: str) -> str:
    return "\n".join(ln for ln in sql.split("\n") if not ln.strip().startswith("--"))


def _split_statements(sql: str) -> list[str]:
    """Split on `;` outside single-quoted strings (Spark SQL `''` escape)."""
    statements: list[str] = []
    buf: list[str] = []
    i, n, in_str = 0, len(sql), False
    while i < n:
        c = sql[i]
        if in_str:
            buf.append(c)
            if c == "'":
                if i + 1 < n and sql[i + 1] == "'":
                    buf.append(sql[i + 1])
                    i += 2
                    continue
                in_str = False
            i += 1
            continue
        if c == "'":
            in_str = True
            buf.append(c)
            i += 1
            continue
        if c == ";":
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def _resolve_warehouse(ws: WorkspaceClient, warehouse_id: str | None) -> str | None:
    if warehouse_id:
        return warehouse_id
    env = os.environ.get("FPA_BANK_DEMO_WAREHOUSE_ID")
    if env:
        return env
    try:
        for wh in ws.warehouses.list():
            if wh.id:
                return wh.id
    except Exception:
        pass
    return None


# --------------------------------------------------------------------------- #
# 1. Unity Catalog assets
# --------------------------------------------------------------------------- #
def setup_uc(ws: WorkspaceClient, warehouse_id: str) -> None:
    print(f"[1/2] Unity Catalog assets (catalog: {A.CATALOG})")
    ordered = sorted(_INFRA_DIR.glob("[0-9][0-9]_*.sql"), key=lambda p: p.name)
    if not ordered:
        raise SystemExit(f"No numbered SQL files under {_INFRA_DIR}")
    for path in ordered:
        statements = _split_statements(_strip_comments(path.read_text()))
        print(f"  {path.name} ({len(statements)} statements)")
        for stmt in statements:
            compact = re.sub(r"\s+", " ", stmt).strip()
            if len(compact) < 8:
                continue
            _run(ws, warehouse_id, stmt)
    print("  ✓ UC catalog / schemas / tables / views / seed created (idempotent)")


# --------------------------------------------------------------------------- #
# 2. Forecast models + supervisor agent
# --------------------------------------------------------------------------- #
def setup_models() -> None:
    print("[2/2] Forecast models + supervisor agent")
    # Reuse the exact training logic + FEATURES/TARGETS from scripts/ so setup
    # can never drift from the standalone train scripts. Imported lazily so
    # --skip-models needs no training deps. Reading module-level FEATURES/TARGETS
    # does NOT trigger training (each script guards it behind __main__).
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))
    from _panel import generate_panel  # noqa: E402
    from _train_helper import train_and_deploy  # noqa: E402

    panel = generate_panel()

    # NCO has its own self-contained main(); the other 4 share train_and_deploy.
    import train_acquisition_model
    import train_nco_model
    import train_nim_model
    import train_rewards_model
    import train_spend_model

    # model_name -> its train module (features/targets live there, single source).
    sibling_modules = {
        "nim_forecast": train_nim_model,
        "acquisition_forecast": train_acquisition_model,
        "spend_forecast": train_spend_model,
        "rewards_forecast": train_rewards_model,
    }
    # Endpoint names come from the shared inventory (also used by teardown).
    endpoint_for = {model: endpoint for model, endpoint in A.MODELS}

    train_nco_model.main()  # nco_forecast + fpa-bank-nco-forecast
    for model_name, module in sibling_modules.items():
        train_and_deploy(
            panel=panel,
            features=module.FEATURES,
            targets=module.TARGETS,
            model_name=model_name,
            endpoint_name=endpoint_for[model_name],
        )

    # Supervisor agent — its own deploy routine.
    import deploy_supervisor_agent

    deploy_supervisor_agent.main()
    print("  ✓ 5 forecast models + supervisor agent registered and deployed")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build all FP&A demo assets (idempotent).")
    parser.add_argument("--warehouse-id", default=None, help="SQL warehouse id for the DDL.")
    parser.add_argument("--skip-models", action="store_true", help="UC assets only (no training deps).")
    parser.add_argument("--skip-uc", action="store_true", help="Models only (catalog must already exist).")
    args = parser.parse_args()

    ws = WorkspaceClient()
    print(f"=== Building FP&A demo (catalog: {A.CATALOG}) ===")

    if not args.skip_uc:
        wh = _resolve_warehouse(ws, args.warehouse_id)
        if not wh:
            raise SystemExit(
                "No SQL warehouse available. Pass --warehouse-id or set "
                "FPA_BANK_DEMO_WAREHOUSE_ID (or use --skip-uc)."
            )
        setup_uc(ws, wh)
    else:
        print("[1/2] Unity Catalog assets — skipped (--skip-uc)")

    if not args.skip_models:
        setup_models()
    else:
        print("[2/2] Forecast models — skipped (--skip-models)")

    print("\n✓ Setup complete. Re-running is safe (idempotent).")


if __name__ == "__main__":
    main()
