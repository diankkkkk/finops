#!/usr/bin/env python3
"""Verify and optionally repair Databricks App service principal access for the Ironshore demo."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass

from databricks import sql


# All values env-overridable; defaults match the demo workspace.
WORKSPACE_HOST = os.getenv("DATABRICKS_HOST", "fevm-ironshore-capital.cloud.databricks.com").removeprefix("https://")
DEFAULT_PROFILE = os.getenv("DATABRICKS_PROFILE", "ironshore-capital")
DEFAULT_APP_NAME = os.getenv("DATABRICKS_APP_NAME", "ironshore-portfolio-monitor")
ADMINS_GROUP_ID = os.getenv("ADMINS_GROUP_ID", "87475103566645")
WAREHOUSE_ID = os.getenv("SQL_WAREHOUSE_ID", "c0ec05bd6714e7be")
JOB_IDS = {
    "batch-scoring": 49128429545984,
    "quant-analytics": 767646168432583,
}
SERVING_ENDPOINTS = {
    "ironshore-credit-risk-scorer": None,
    "ironshore-portfolio-supervisor": None,
}


@dataclass
class AppPrincipal:
    app_name: str
    sp_id: str
    client_id: str
    display_name: str


def run_cli(args: list[str], profile: str, parse_json: bool = True):
    cmd = ["databricks", *args, "--profile", profile]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "CLI command failed")
    if not parse_json:
        return result.stdout
    if not result.stdout.strip():
        return None
    return json.loads(result.stdout)


def get_access_token(profile: str) -> str:
    data = run_cli(["auth", "token"], profile)
    return data["access_token"]


def get_app_principal(app_name: str, profile: str) -> AppPrincipal:
    data = run_cli(["apps", "get", app_name, "--output", "json"], profile)
    return AppPrincipal(
        app_name=app_name,
        sp_id=str(data["service_principal_id"]),
        client_id=data["service_principal_client_id"],
        display_name=data["service_principal_name"],
    )


def get_service_principal(sp_id: str, profile: str) -> dict:
    return run_cli(["service-principals", "get", sp_id, "--output", "json"], profile)


def get_permissions(object_type: str, object_id: str, profile: str) -> dict:
    return run_cli(["permissions", "get", object_type, object_id, "--output", "json"], profile)


def update_permissions(object_type: str, object_id: str, acl: list[dict], profile: str) -> dict:
    return run_cli(
        [
            "permissions",
            "update",
            object_type,
            object_id,
            "--json",
            json.dumps({"access_control_list": acl}),
            "--output",
            "json",
        ],
        profile,
    )


def list_serving_endpoints(profile: str) -> list[dict]:
    return run_cli(["serving-endpoints", "list", "--output", "json"], profile)


def ensure_admins_group_membership(principal: AppPrincipal, profile: str, apply: bool) -> bool:
    sp = get_service_principal(principal.sp_id, profile)
    for group in sp.get("groups", []):
        if group.get("value") == ADMINS_GROUP_ID:
            return True
    if not apply:
        return False
    payload = {
        "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
        "Operations": [{"op": "add", "path": "members", "value": [{"value": principal.sp_id}]}],
    }
    run_cli(
        ["groups", "patch", ADMINS_GROUP_ID, "--json", json.dumps(payload), "--output", "json"],
        profile,
        parse_json=False,
    )
    return True


def principal_has_permission(permission_doc: dict, principal: AppPrincipal, levels: set[str]) -> bool:
    for ace in permission_doc.get("access_control_list", []):
        direct_match = ace.get("service_principal_name") == principal.client_id
        admin_group = ace.get("group_name") == "admins"
        if not direct_match and not admin_group:
            continue
        for perm in ace.get("all_permissions", []):
            if perm.get("permission_level") in levels:
                return True
    return False


def sql_conn(profile: str):
    token = get_access_token(profile)
    return sql.connect(
        server_hostname=WORKSPACE_HOST,
        http_path=f"/sql/1.0/warehouses/{WAREHOUSE_ID}",
        access_token=token,
    )


def fetch_principal_grants(principal_client_id: str, statements: list[tuple[str, str]], profile: str) -> dict[str, set[str]]:
    results: dict[str, set[str]] = {}
    with sql_conn(profile) as conn:
        with conn.cursor() as cursor:
            for object_type, object_name in statements:
                key = f"{object_type} {object_name}"
                cursor.execute(f"SHOW GRANTS ON {object_type} {object_name}")
                grants = set()
                for row in cursor.fetchall():
                    if row.Principal == principal_client_id:
                        grants.add(row.ActionType)
                results[key] = grants
    return results


def apply_sql(statements: list[str], profile: str) -> None:
    with sql_conn(profile) as conn:
        with conn.cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)


def required_sql_grants(principal: AppPrincipal) -> list[str]:
    p = f"`{principal.client_id}`"
    return [
        f"GRANT USE CATALOG ON CATALOG ironshore_capital_catalog TO {p}",
        f"GRANT USE SCHEMA, SELECT ON SCHEMA ironshore_capital_catalog.gold TO {p}",
        f"GRANT USE SCHEMA, SELECT ON SCHEMA ironshore_capital_catalog.ml TO {p}",
        f"GRANT USE SCHEMA, READ VOLUME ON SCHEMA ironshore_capital_catalog.document_intelligence TO {p}",
        f"GRANT USE SCHEMA, SELECT ON SCHEMA ironshore_capital_catalog.legacy_dw TO {p}",
    ]


def verify(profile: str, app_name: str, apply: bool) -> int:
    principal = get_app_principal(app_name, profile)
    endpoint_lookup = {
        item["name"]: item["id"]
        for item in list_serving_endpoints(profile)
        if item.get("name") and item.get("id")
    }
    admins_membership = ensure_admins_group_membership(principal, profile, apply)

    workspace_checks = []

    warehouse_perms = get_permissions("warehouses", WAREHOUSE_ID, profile)
    if not principal_has_permission(warehouse_perms, principal, {"CAN_USE", "CAN_MANAGE"}):
        if apply:
            update_permissions(
                "warehouses",
                WAREHOUSE_ID,
                [{"service_principal_name": principal.client_id, "permission_level": "CAN_USE"}],
                profile,
            )
            warehouse_perms = get_permissions("warehouses", WAREHOUSE_ID, profile)
        workspace_checks.append(
            ("warehouse", principal_has_permission(warehouse_perms, principal, {"CAN_USE", "CAN_MANAGE"}))
        )
    else:
        workspace_checks.append(("warehouse", True))

    for label, job_id in JOB_IDS.items():
        job_perms = get_permissions("jobs", str(job_id), profile)
        ok = principal_has_permission(job_perms, principal, {"CAN_MANAGE_RUN", "CAN_MANAGE"})
        if not ok and apply:
            update_permissions(
                "jobs",
                str(job_id),
                [{"service_principal_name": principal.client_id, "permission_level": "CAN_MANAGE_RUN"}],
                profile,
            )
            job_perms = get_permissions("jobs", str(job_id), profile)
            ok = principal_has_permission(job_perms, principal, {"CAN_MANAGE_RUN", "CAN_MANAGE"})
        workspace_checks.append((f"job:{label}", ok))

    for name in SERVING_ENDPOINTS:
        endpoint_id = endpoint_lookup.get(name)
        if not endpoint_id:
            workspace_checks.append((f"serving:{name}", False))
            continue
        perms = get_permissions("serving-endpoints", endpoint_id, profile)
        ok = principal_has_permission(perms, principal, {"CAN_QUERY", "CAN_MANAGE"})
        workspace_checks.append((f"serving:{name}", ok))

    sql_objects = [
        ("CATALOG", "ironshore_capital_catalog"),
        ("SCHEMA", "ironshore_capital_catalog.gold"),
        ("SCHEMA", "ironshore_capital_catalog.ml"),
        ("SCHEMA", "ironshore_capital_catalog.document_intelligence"),
        ("VOLUME", "ironshore_capital_catalog.document_intelligence.quarterly_packages"),
        ("SCHEMA", "ironshore_capital_catalog.legacy_dw"),
    ]
    grants = fetch_principal_grants(principal.client_id, sql_objects, profile)

    sql_checks = [
        ("catalog:ironshore_capital_catalog", "USE CATALOG" in grants["CATALOG ironshore_capital_catalog"]),
        (
            "schema:ironshore_capital_catalog.gold",
            {"USE SCHEMA", "SELECT"}.issubset(grants["SCHEMA ironshore_capital_catalog.gold"]),
        ),
        (
            "schema:ironshore_capital_catalog.ml",
            {"USE SCHEMA", "SELECT"}.issubset(grants["SCHEMA ironshore_capital_catalog.ml"]),
        ),
        (
            "schema:ironshore_capital_catalog.document_intelligence",
            {"USE SCHEMA", "READ VOLUME"}.issubset(grants["SCHEMA ironshore_capital_catalog.document_intelligence"]),
        ),
        (
            "volume:ironshore_capital_catalog.document_intelligence.quarterly_packages",
            "READ VOLUME" in grants["VOLUME ironshore_capital_catalog.document_intelligence.quarterly_packages"],
        ),
        (
            "schema:ironshore_capital_catalog.legacy_dw",
            {"USE SCHEMA", "SELECT"}.issubset(grants["SCHEMA ironshore_capital_catalog.legacy_dw"]),
        ),
    ]

    if apply and not all(ok for _, ok in sql_checks):
        apply_sql(required_sql_grants(principal), profile)
        grants = fetch_principal_grants(principal.client_id, sql_objects, profile)
        sql_checks = [
            ("catalog:ironshore_capital_catalog", "USE CATALOG" in grants["CATALOG ironshore_capital_catalog"]),
            (
                "schema:ironshore_capital_catalog.gold",
                {"USE SCHEMA", "SELECT"}.issubset(grants["SCHEMA ironshore_capital_catalog.gold"]),
            ),
            (
                "schema:ironshore_capital_catalog.ml",
                {"USE SCHEMA", "SELECT"}.issubset(grants["SCHEMA ironshore_capital_catalog.ml"]),
            ),
            (
                "schema:ironshore_capital_catalog.document_intelligence",
                {"USE SCHEMA", "READ VOLUME"}.issubset(grants["SCHEMA ironshore_capital_catalog.document_intelligence"]),
            ),
            (
                "volume:ironshore_capital_catalog.document_intelligence.quarterly_packages",
                "READ VOLUME" in grants["VOLUME ironshore_capital_catalog.document_intelligence.quarterly_packages"],
            ),
            (
                "schema:ironshore_capital_catalog.legacy_dw",
                {"USE SCHEMA", "SELECT"}.issubset(grants["SCHEMA ironshore_capital_catalog.legacy_dw"]),
            ),
        ]

    print(f"App: {principal.app_name}")
    print(f"Service principal: {principal.display_name}")
    print(f"Service principal id: {principal.sp_id}")
    print(f"Service principal client id: {principal.client_id}")
    print(f"Admins group membership: {'OK' if admins_membership else 'MISSING'}")
    print()
    print("Workspace object access")
    for label, ok in workspace_checks:
        print(f"  [{'OK' if ok else 'MISSING'}] {label}")
    print()
    print("Unity Catalog access")
    for label, ok in sql_checks:
        print(f"  [{'OK' if ok else 'MISSING'}] {label}")

    all_ok = admins_membership and all(ok for _, ok in workspace_checks) and all(ok for _, ok in sql_checks)
    print()
    print("Result:", "PASS" if all_ok else "FAIL")
    return 0 if all_ok else 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default=DEFAULT_PROFILE)
    parser.add_argument("--app-name", default=DEFAULT_APP_NAME)
    parser.add_argument("--apply", action="store_true", help="Repair missing permissions in place.")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    try:
        raise SystemExit(verify(args.profile, args.app_name, args.apply))
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
