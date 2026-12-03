"""
Grant Unity Catalog permissions to the Databricks App service principal.

Run this AFTER deploying the bundle (databricks bundle deploy).

Usage:
    python grant_permissions.py --host https://your-workspace.cloud.databricks.com \
                                --catalog your_catalog \
                                --schema your_schema \
                                --endpoint-name your-ka-endpoint-name \
                                --profile your-profile-name
"""

import argparse
from databricks.sdk import WorkspaceClient


def parse_args():
    parser = argparse.ArgumentParser(
        description="Grant UC permissions to the Databricks App service principal"
    )
    parser.add_argument("--host", required=True, help="Databricks workspace URL")
    parser.add_argument("--catalog", required=True, help="Unity Catalog catalog name")
    parser.add_argument("--schema", required=True, help="Unity Catalog schema name")
    parser.add_argument("--endpoint-name", required=True, help="Knowledge Assistant serving endpoint name")
    parser.add_argument(
        "--vs-endpoint",
        default="loan-doc-vs-endpoint",
        help="Name of the Vector Search endpoint the index is on (best-effort grant).",
    )
    parser.add_argument("--profile", default=None, help="Databricks CLI profile (optional)")
    return parser.parse_args()


def get_app_sp_client_id(client):
    """Look up the service principal client ID for the deployed app."""
    print("Looking up app service principal...")
    app = client.apps.get("investment-doc-assistant")
    sp_id = app.service_principal_client_id
    if not sp_id:
        raise ValueError(
            "Could not find service principal for app 'investment-doc-assistant'. "
            "Make sure the bundle has been deployed first."
        )
    print(f"  Found SP client ID: {sp_id}")
    return sp_id


def grant_permissions(client, warehouse_id, catalog, schema, sp_client_id):
    """Grant required UC permissions to the app service principal."""
    print(f"\nGranting permissions to {sp_client_id}...")

    grants = [
        (f"GRANT USE CATALOG ON CATALOG {catalog} TO `{sp_client_id}`", f"USE CATALOG on {catalog}"),
        (f"GRANT USE SCHEMA ON SCHEMA {catalog}.{schema} TO `{sp_client_id}`", f"USE SCHEMA on {catalog}.{schema}"),
        (f"GRANT READ VOLUME ON VOLUME {catalog}.{schema}.loan_documents TO `{sp_client_id}`", "READ VOLUME"),
        (f"GRANT WRITE VOLUME ON VOLUME {catalog}.{schema}.loan_documents TO `{sp_client_id}`", "WRITE VOLUME"),
        (f"GRANT SELECT ON TABLE {catalog}.{schema}.loan_chunks TO `{sp_client_id}`", "SELECT on loan_chunks"),
        (f"GRANT MODIFY ON TABLE {catalog}.{schema}.loan_chunks TO `{sp_client_id}`", "MODIFY on loan_chunks"),
    ]

    for sql, description in grants:
        client.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=sql,
            wait_timeout="30s",
        )
        print(f"  Granted: {description}")


def grant_job_permission(client, sp_client_id):
    """Grant CAN_MANAGE_RUN on the ingestion job to the app service principal."""
    print("\nGranting job run permission...")
    jobs = list(client.jobs.list(name="loan-doc-ingestion"))
    if not jobs:
        raise ValueError("Job 'loan-doc-ingestion' not found. Make sure the bundle has been deployed.")
    job_id = jobs[0].job_id

    from databricks.sdk.service.jobs import JobAccessControlRequest, JobPermissionLevel
    client.jobs.update_permissions(
        job_id=job_id,
        access_control_list=[
            JobAccessControlRequest(
                service_principal_name=sp_client_id,
                permission_level=JobPermissionLevel.CAN_MANAGE_RUN,
            )
        ],
    )
    print(f"  Granted CAN_MANAGE_RUN on job {job_id}")


def grant_vs_endpoint_permission(client, sp_client_id, vs_endpoint_name="loan-doc-vs-endpoint"):
    """Grant CAN_MANAGE on the Vector Search endpoint to the app service principal.

    Best-effort: skipped with a warning if the endpoint is not found or cannot be
    granted on (e.g. a shared endpoint in a shared workspace that the caller does
    not own). The app queries the Knowledge Assistant, not the Vector Search
    endpoint directly, so this grant is not required for the app to function."""
    print("\nGranting Vector Search endpoint permission...")
    try:
        ep = client.vector_search_endpoints.get_endpoint(vs_endpoint_name)
        from databricks.sdk.service.iam import AccessControlRequest, PermissionLevel
        client.permissions.update(
            request_object_type="vector-search-endpoints",
            request_object_id=ep.id,
            access_control_list=[
                AccessControlRequest(
                    service_principal_name=sp_client_id,
                    permission_level=PermissionLevel.CAN_MANAGE,
                )
            ],
        )
        print(f"  Granted CAN_MANAGE on VS endpoint {vs_endpoint_name}")
    except Exception as e:
        print(f"  [WARNING] Skipped VS endpoint grant for '{vs_endpoint_name}': {e}")


def grant_serving_endpoint_permission(client, endpoint_name, sp_client_id):
    """Grant CAN_QUERY on the KA serving endpoint to the app service principal."""
    print("\nGranting serving endpoint permission...")
    endpoint = client.serving_endpoints.get(endpoint_name)
    from databricks.sdk.service.serving import ServingEndpointAccessControlRequest, ServingEndpointPermissionLevel
    client.serving_endpoints.update_permissions(
        serving_endpoint_id=endpoint.id,
        access_control_list=[
            ServingEndpointAccessControlRequest(
                service_principal_name=sp_client_id,
                permission_level=ServingEndpointPermissionLevel.CAN_QUERY,
            )
        ],
    )
    print(f"  Granted CAN_QUERY on endpoint {endpoint_name}")


def tag_serving_endpoint(client, endpoint_name):
    """Apply Demo Guild tags to the KA serving endpoint."""
    print("\nTagging serving endpoint...")
    tags = {
        "industry_vertical": "wam_altinv",
        "demo_name": "investment_doc_assistant",
        "builders": "patrick.chan",
        "core_products": "AgentBricks",
    }
    from databricks.sdk.service.serving import EndpointTag
    endpoint_tags = [EndpointTag(key=k, value=v) for k, v in tags.items()]
    client.serving_endpoints.patch(
        name=endpoint_name,
        add_tags=endpoint_tags,
    )
    print(f"  Tagged endpoint {endpoint_name}")


def tag_vs_endpoint(client, vs_endpoint_name="loan-doc-vs-endpoint"):
    """Apply Demo Guild tags to the Vector Search endpoint (if supported)."""
    print("\nTagging Vector Search endpoint...")
    tags = {
        "industry_vertical": "wam_altinv",
        "demo_name": "investment_doc_assistant",
        "builders": "patrick.chan",
        "core_products": "AgentBricks",
    }
    from databricks.sdk.service.vectorsearch import CustomTag
    custom_tags = [CustomTag(key=k, value=v) for k, v in tags.items()]
    try:
        client.vector_search_endpoints.update_endpoint_custom_tags(
            endpoint_name=vs_endpoint_name,
            custom_tags=custom_tags,
        )
        print(f"  Tagged VS endpoint {vs_endpoint_name}")
    except Exception as e:
        print(f"  [WARNING] Could not tag VS endpoint {vs_endpoint_name}: {e}")


def get_warehouse_id(client):
    """Find an existing warehouse to execute grant statements."""
    warehouses = list(client.warehouses.list())
    if not warehouses:
        raise ValueError("No SQL warehouse found. Run setup.py first.")
    for wh in warehouses:
        if wh.enable_serverless_compute:
            return wh.id
    return warehouses[0].id


def main():
    args = parse_args()

    print(f"\nConnecting to {args.host}...")
    client_kwargs = {"host": args.host}
    if args.profile:
        client_kwargs["profile"] = args.profile
    client = WorkspaceClient(**client_kwargs)
    print(f"  Authenticated as: {client.current_user.me().user_name}\n")

    sp_client_id = get_app_sp_client_id(client)
    warehouse_id = get_warehouse_id(client)
    grant_permissions(client, warehouse_id, args.catalog, args.schema, sp_client_id)
    grant_job_permission(client, sp_client_id)
    grant_vs_endpoint_permission(client, sp_client_id, args.vs_endpoint)
    grant_serving_endpoint_permission(client, args.endpoint_name, sp_client_id)
    tag_serving_endpoint(client, args.endpoint_name)
    tag_vs_endpoint(client, args.vs_endpoint)

    print("\n" + "=" * 60)
    print("  PERMISSIONS GRANTED AND TAGS APPLIED")
    print("=" * 60)
    print(f"  SP Client ID: {sp_client_id}")
    print(f"  Catalog:      {args.catalog}")
    print(f"  Schema:       {args.catalog}.{args.schema}")
    print()
    print("  Next step: Upload documents via the app UI")
    print("=" * 60)


if __name__ == "__main__":
    main()
