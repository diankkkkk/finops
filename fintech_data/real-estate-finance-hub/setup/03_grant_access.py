"""Grant the app's service principal read access to the seeded data.

A Databricks App runs as its own service principal, NOT as the user who seeded
the data — so without this step the app connects fine but every query returns
empty (no SELECT / USE grants). This looks up the app's SP and grants exactly
what the app needs: USE CATALOG/SCHEMA, SELECT, MODIFY, and READ VOLUME.

Also grants CAN_USE on the SQL warehouse (additive — it never clobbers existing
warehouse permissions).

Usage:
    python 03_grant_access.py \
        --catalog <catalog> --schema <schema> \
        --warehouse-id <id> --app-name <app-name>

Env fallbacks: RFH_CATALOG, RFH_SCHEMA, RFH_WAREHOUSE_ID, BRAND_APP_RESOURCE.
Idempotent: safe to re-run.
"""
import argparse
import os
import sys
from pathlib import Path


def _resolve():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--catalog")
    ap.add_argument("--schema")
    ap.add_argument("--warehouse-id")
    ap.add_argument("--app-name")
    a, _ = ap.parse_known_args()
    catalog = a.catalog or os.environ.get("RFH_CATALOG", "real_estate_finance_hub")
    schema = a.schema or os.environ.get("RFH_SCHEMA", "finance")
    warehouse = a.warehouse_id or os.environ.get("RFH_WAREHOUSE_ID", "")
    app = a.app_name or os.environ.get("APP_NAME", "real-estate-finance-hub")
    os.environ["RFH_CATALOG"] = catalog
    os.environ["RFH_SCHEMA"] = schema
    if warehouse:
        os.environ["RFH_WAREHOUSE_ID"] = warehouse
    return catalog, schema, warehouse, app


CATALOG, SCHEMA, WAREHOUSE, APP_NAME = _resolve()

try:
    _here = str(Path(__file__).resolve().parent)
except NameError:
    _here = os.getcwd()
sys.path.insert(0, _here)
from conn import get_connection, get_workspace_client  # noqa: E402


def app_service_principal(w, app_name):
    """Return the app's SP application (client) id."""
    app = w.apps.get(name=app_name)
    sp = getattr(app, "service_principal_client_id", None)
    if not sp:
        raise RuntimeError(f"could not resolve service principal for app '{app_name}'")
    return sp


def main():
    if not WAREHOUSE:
        raise RuntimeError("warehouse id is required — pass --warehouse-id or set RFH_WAREHOUSE_ID.")
    w = get_workspace_client()
    sp = app_service_principal(w, APP_NAME)
    print(f"App '{APP_NAME}' runs as service principal: {sp}")

    fq = f"{CATALOG}.{SCHEMA}"
    grants = [
        f"GRANT USE CATALOG ON CATALOG {CATALOG} TO `{sp}`",
        f"GRANT USE SCHEMA ON SCHEMA {fq} TO `{sp}`",
        f"GRANT SELECT ON SCHEMA {fq} TO `{sp}`",
        # MODIFY: the app writes back at runtime — agent_run_history (agent
        # triggers), saved_scenarios (Save), and audit_trail (audit log). Without
        # this those writes fail PERMISSION_DENIED and silently no-op.
        f"GRANT MODIFY ON SCHEMA {fq} TO `{sp}`",
        f"GRANT READ VOLUME ON SCHEMA {fq} TO `{sp}`",
    ]
    conn = get_connection(); cur = conn.cursor()
    try:
        for g in grants:
            print(f"  • {g}")
            cur.execute(g)
    finally:
        cur.close(); conn.close()

    # Warehouse CAN_USE — additive PATCH so we never drop existing grants.
    try:
        from databricks.sdk.service.sql import (
            WarehouseAccessControlRequest, WarehousePermissionLevel)
        w.warehouses.update_permissions(
            warehouse_id=WAREHOUSE,
            access_control_list=[WarehouseAccessControlRequest(
                service_principal_name=sp,
                permission_level=WarehousePermissionLevel.CAN_USE)])
        print(f"  • GRANT CAN_USE on warehouse {WAREHOUSE}")
    except Exception as e:  # noqa
        print(f"  ~ warehouse grant skipped: {str(e)[:140]}")

    print("\nDONE — the app SP can now read the seeded data.")


if __name__ == "__main__":
    main()
