#!/usr/bin/env python3
"""Tear down every asset the FP&A demo creates — idempotent, no orphans.

Removes (in dependency-safe order):
  1. Serving endpoints        (6 — the 5 forecast models + supervisor agent)
  2. Registered UC models     (6 — under {CATALOG}.models)
  3. Lakeflow DLT pipelines   (7 — by name, catches bundle + orphaned ones)
  4. MLflow experiments       (6 — under the caller's /Users home)
  5. Unity Catalog catalog    (DROP CATALOG ... CASCADE → all schemas/tables/views/seed)

Safe to re-run: anything already gone is treated as success (idempotent).
Every asset name comes from `setup/_assets.py`, the shared inventory shared
with `setup.py`, so teardown can never drift from what setup builds.

Usage:
  DATABRICKS_CONFIG_PROFILE=<your-databricks-profile> \
    uv run --group training python setup/teardown.py [--warehouse-id <id>] [--keep-pipelines]

  --warehouse-id  SQL warehouse for the DROP CATALOG statement. Falls back to
                  FPA_BANK_DEMO_WAREHOUSE_ID, else the first available warehouse.
  --keep-pipelines  Skip pipeline deletion (use when `databricks bundle destroy`
                    already removed them and you only want the UC + ML cleanup).
"""

from __future__ import annotations

import argparse
import os
import sys
import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import Disposition, Format, StatementState

import _assets as A

_POLL_INTERVAL_S = 2.0
_POLL_MAX_S = 300.0


def _ok(msg: str) -> None:
    print(f"  ✓ {msg}")


def _skip(msg: str) -> None:
    print(f"  · {msg}")


def _is_not_found(e: Exception) -> bool:
    """True when the error means the asset is already gone (idempotent-safe)."""
    from databricks.sdk.errors import NotFound, ResourceDoesNotExist

    if isinstance(e, (NotFound, ResourceDoesNotExist)):
        return True
    text = str(e).lower()
    return any(s in text for s in ("does not exist", "not found", "no such", "resource_does_not_exist"))


# --------------------------------------------------------------------------- #
# 1. Serving endpoints
# --------------------------------------------------------------------------- #
def teardown_endpoints(ws: WorkspaceClient) -> None:
    print("[1/5] Serving endpoints")
    for name in A.SERVING_ENDPOINTS:
        try:
            ws.serving_endpoints.delete(name=name)
            _ok(f"deleted endpoint {name}")
        except Exception as e:
            if _is_not_found(e):
                _skip(f"endpoint {name} already gone")
            else:
                print(f"  ! endpoint {name}: {e}", file=sys.stderr)


# --------------------------------------------------------------------------- #
# 2. Registered UC models
# --------------------------------------------------------------------------- #
def teardown_models(ws: WorkspaceClient) -> None:
    print("[2/5] Registered models")
    for full_name in A.registered_model_names():
        try:
            ws.registered_models.delete(full_name=full_name)
            _ok(f"deleted model {full_name}")
        except Exception as e:
            if _is_not_found(e):
                _skip(f"model {full_name} already gone")
            else:
                print(f"  ! model {full_name}: {e}", file=sys.stderr)


# --------------------------------------------------------------------------- #
# 3. Lakeflow (DLT) pipelines — by name, so we catch orphans too
# --------------------------------------------------------------------------- #
def teardown_pipelines(ws: WorkspaceClient) -> None:
    print("[3/5] Lakeflow pipelines")
    wanted = set(A.PIPELINE_NAMES)
    try:
        existing = {p.name: p.pipeline_id for p in ws.pipelines.list_pipelines() if p.name in wanted}
    except Exception as e:
        print(f"  ! could not list pipelines: {e}", file=sys.stderr)
        existing = {}
    for name in A.PIPELINE_NAMES:
        pid = existing.get(name)
        if not pid:
            _skip(f"pipeline {name} already gone")
            continue
        try:
            ws.pipelines.delete(pipeline_id=pid)
            _ok(f"deleted pipeline {name} ({pid})")
        except Exception as e:
            if _is_not_found(e):
                _skip(f"pipeline {name} already gone")
            else:
                print(f"  ! pipeline {name}: {e}", file=sys.stderr)


# --------------------------------------------------------------------------- #
# 4. MLflow experiments (under the caller's /Users home)
# --------------------------------------------------------------------------- #
def teardown_experiments(ws: WorkspaceClient) -> None:
    print("[4/5] MLflow experiments")
    try:
        home = f"/Users/{ws.current_user.me().user_name}"
    except Exception as e:
        print(f"  ! could not resolve user home, skipping experiments: {e}", file=sys.stderr)
        return
    for leaf in A.EXPERIMENT_LEAF_NAMES:
        path = f"{home}/{leaf}"
        try:
            exp = ws.experiments.get_by_name(path)
            exp_id = exp.experiment.experiment_id if exp and exp.experiment else None
        except Exception as e:
            if _is_not_found(e):
                _skip(f"experiment {leaf} already gone")
                continue
            exp_id = None
        if not exp_id:
            _skip(f"experiment {leaf} already gone")
            continue
        try:
            ws.experiments.delete_experiment(experiment_id=exp_id)
            _ok(f"deleted experiment {leaf}")
        except Exception as e:
            if _is_not_found(e):
                _skip(f"experiment {leaf} already gone")
            else:
                print(f"  ! experiment {leaf}: {e}", file=sys.stderr)


# --------------------------------------------------------------------------- #
# 5. Unity Catalog — DROP CATALOG ... CASCADE
# --------------------------------------------------------------------------- #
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


def teardown_catalog(ws: WorkspaceClient, warehouse_id: str | None) -> None:
    print("[5/5] Unity Catalog")
    # Prefer the SDK catalog delete (force=cascade); fall back to SQL if needed.
    try:
        ws.catalogs.delete(name=A.CATALOG, force=True)
        _ok(f"dropped catalog {A.CATALOG} (cascade)")
        return
    except Exception as e:
        if _is_not_found(e):
            _skip(f"catalog {A.CATALOG} already gone")
            return
        print(f"  · SDK catalog delete failed ({e}); trying DROP CATALOG via SQL", file=sys.stderr)

    wh = _resolve_warehouse(ws, warehouse_id)
    if not wh:
        print(
            f"  ! catalog {A.CATALOG} not dropped: no warehouse available. "
            f"Pass --warehouse-id or set FPA_BANK_DEMO_WAREHOUSE_ID.",
            file=sys.stderr,
        )
        return
    try:
        resp = ws.statement_execution.execute_statement(
            statement=f"DROP CATALOG IF EXISTS {A.CATALOG} CASCADE",
            warehouse_id=wh,
            disposition=Disposition.INLINE,
            format=Format.JSON_ARRAY,
            wait_timeout="50s",
        )
        deadline = time.monotonic() + _POLL_MAX_S
        while resp.status and resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
            if time.monotonic() > deadline:
                raise TimeoutError("DROP CATALOG still running")
            time.sleep(_POLL_INTERVAL_S)
            resp = ws.statement_execution.get_statement(resp.statement_id)
        if resp.status and resp.status.state == StatementState.SUCCEEDED:
            _ok(f"dropped catalog {A.CATALOG} (cascade, via SQL)")
        else:
            err = resp.status.error.message if resp.status and resp.status.error else "unknown error"
            print(f"  ! DROP CATALOG failed: {err}", file=sys.stderr)
    except Exception as e:
        print(f"  ! DROP CATALOG failed: {e}", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description="Tear down all FP&A demo assets (idempotent).")
    parser.add_argument("--warehouse-id", default=None, help="SQL warehouse id for DROP CATALOG.")
    parser.add_argument("--keep-pipelines", action="store_true", help="Skip pipeline deletion.")
    args = parser.parse_args()

    ws = WorkspaceClient()
    print(f"=== Tearing down FP&A demo (catalog: {A.CATALOG}) ===")

    teardown_endpoints(ws)
    teardown_models(ws)
    if args.keep_pipelines:
        print("[3/5] Lakeflow pipelines — skipped (--keep-pipelines)")
    else:
        teardown_pipelines(ws)
    teardown_experiments(ws)
    teardown_catalog(ws, args.warehouse_id)

    print("\n✓ Teardown complete. Re-running is safe (already-removed assets are skipped).")


if __name__ == "__main__":
    main()
