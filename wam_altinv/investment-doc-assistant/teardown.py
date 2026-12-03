"""
Teardown script for Loan Document Knowledge Assistant.

Removes the Databricks resources created by setup.py, in reverse dependency
order, leaving no orphans. Safe to run repeatedly (idempotent): resources that
are already gone are skipped.

Removed:
    - Vector Search index  <catalog>.<schema>.loan_chunks_index
    - Vector Search endpoint  loan-doc-vs-endpoint  (only if setup created it)
    - Delta table  <catalog>.<schema>.loan_chunks
    - UC volume  <catalog>.<schema>.loan_documents
    - Schema  <catalog>.<schema>  (only if empty / with --drop-schema)
    - SQL warehouse  loan-doc-assistant-warehouse  (only with --drop-warehouse)
    - Knowledge Assistant serving endpoint (only with --drop-ka --ka-endpoint;
      created manually in the UI, so its name must be supplied explicitly)

NOT removed by default:
    - The catalog (may be shared / pre-existing)
    - Any pre-existing SQL warehouse that setup.py reused rather than created
    - The Knowledge Assistant serving endpoint, unless --drop-ka is passed with
      its endpoint name (see MANUAL_DEPLOY.md / Installation_README.md)

Usage:
    python teardown.py --host https://your-workspace.cloud.databricks.com \
                       --catalog your_catalog \
                       --schema your_schema \
                       [--drop-schema] [--drop-warehouse] \
                       [--drop-ka --ka-endpoint ka-xxxxxxxx-endpoint] \
                       [--profile your-profile]

Prerequisites:
    - Databricks CLI configured with authentication (~/.databrickscfg)
    - databricks-sdk installed (pip install databricks-sdk)
"""

import argparse
from databricks.sdk import WorkspaceClient

# Names setup.py uses when it creates (rather than reuses) resources.
CREATED_WAREHOUSE_NAME = "loan-doc-assistant-warehouse"
CREATED_VS_ENDPOINT_NAME = "loan-doc-vs-endpoint"


def parse_args():
    parser = argparse.ArgumentParser(
        description="Tear down Databricks resources for Loan Doc Knowledge Assistant"
    )
    parser.add_argument("--host", required=True, help="Databricks workspace URL")
    parser.add_argument("--catalog", required=True, help="Unity Catalog catalog name")
    parser.add_argument("--schema", required=True, help="Unity Catalog schema name")
    parser.add_argument(
        "--drop-schema",
        action="store_true",
        help="Also drop the schema after removing its objects",
    )
    parser.add_argument(
        "--drop-warehouse",
        action="store_true",
        help=f"Also drop the '{CREATED_WAREHOUSE_NAME}' warehouse if setup.py created it",
    )
    parser.add_argument(
        "--drop-ka",
        action="store_true",
        help="Also delete the Knowledge Assistant serving endpoint named by --ka-endpoint",
    )
    parser.add_argument(
        "--ka-endpoint",
        default=None,
        help="Name of the Knowledge Assistant serving endpoint to delete "
             "(e.g. ka-xxxxxxxx-endpoint); required when --drop-ka is passed",
    )
    parser.add_argument("--profile", default=None, help="Databricks CLI profile (optional)")
    return parser.parse_args()


def get_warehouse_id(client):
    """Find a warehouse to execute SQL. Returns None if none available."""
    warehouses = list(client.warehouses.list())
    if not warehouses:
        return None
    for wh in warehouses:
        if wh.enable_serverless_compute:
            return wh.id
    return warehouses[0].id


def delete_vector_search_index(client, catalog, schema):
    """Delete the Vector Search index. Must happen before dropping the table."""
    index_name = f"{catalog}.{schema}.loan_chunks_index"
    print(f"[1/6] Deleting Vector Search index {index_name}...")
    try:
        client.vector_search_indexes.get_index(index_name=index_name)
    except Exception:
        print("  Index not found. Skipping.")
        return
    try:
        client.vector_search_indexes.delete_index(index_name=index_name)
        print("  Index deleted.")
    except Exception as e:
        print(f"  [WARNING] Could not delete index: {e}")


def delete_vector_search_endpoint(client):
    """Delete the VS endpoint only if it matches the name setup.py creates."""
    print(f"[2/6] Deleting Vector Search endpoint {CREATED_VS_ENDPOINT_NAME}...")
    try:
        client.vector_search_endpoints.get_endpoint(endpoint_name=CREATED_VS_ENDPOINT_NAME)
    except Exception:
        print("  Endpoint not found (or was a reused/shared endpoint). Skipping.")
        return
    try:
        client.vector_search_endpoints.delete_endpoint(endpoint_name=CREATED_VS_ENDPOINT_NAME)
        print("  Endpoint deleted.")
    except Exception as e:
        print(f"  [WARNING] Could not delete endpoint: {e}")


def drop_table(client, warehouse_id, catalog, schema):
    """Drop the chunks Delta table."""
    table = f"{catalog}.{schema}.loan_chunks"
    print(f"[3/6] Dropping table {table}...")
    try:
        client.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=f"DROP TABLE IF EXISTS {table}",
            wait_timeout="30s",
        )
        print("  Table dropped.")
    except Exception as e:
        print(f"  [WARNING] Could not drop table: {e}")


def drop_volume(client, warehouse_id, catalog, schema):
    """Drop the UC volume used for document uploads."""
    volume = f"{catalog}.{schema}.loan_documents"
    print(f"[4/6] Dropping volume {volume}...")
    try:
        client.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=f"DROP VOLUME IF EXISTS {volume}",
            wait_timeout="30s",
        )
        print("  Volume dropped.")
    except Exception as e:
        print(f"  [WARNING] Could not drop volume: {e}")


def drop_schema(client, warehouse_id, catalog, schema, enabled):
    """Drop the schema (opt-in). Uses RESTRICT so leftover objects surface."""
    print(f"[5/6] Dropping schema {catalog}.{schema}...")
    if not enabled:
        print("  Skipped (pass --drop-schema to remove the schema).")
        return
    try:
        client.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=f"DROP SCHEMA IF EXISTS {catalog}.{schema} RESTRICT",
            wait_timeout="30s",
        )
        print("  Schema dropped.")
    except Exception as e:
        print(f"  [WARNING] Could not drop schema (objects may remain): {e}")


def drop_warehouse(client, enabled):
    """Drop the warehouse only if setup.py created it (opt-in, matched by name)."""
    print(f"[6/6] Dropping warehouse {CREATED_WAREHOUSE_NAME}...")
    if not enabled:
        print("  Skipped (pass --drop-warehouse to remove a setup-created warehouse).")
        return
    matches = [wh for wh in client.warehouses.list() if wh.name == CREATED_WAREHOUSE_NAME]
    if not matches:
        print("  No setup-created warehouse found. Skipping.")
        return
    for wh in matches:
        try:
            client.warehouses.delete(id=wh.id)
            print(f"  Warehouse {wh.name} ({wh.id}) deleted.")
        except Exception as e:
            print(f"  [WARNING] Could not delete warehouse {wh.id}: {e}")


def delete_knowledge_assistant(client, enabled, ka_endpoint):
    """Delete the Knowledge Assistant serving endpoint (opt-in, name required).

    The KA endpoint is created manually in the workspace UI, so its name is not
    known to this script and must be supplied via --ka-endpoint. Only runs when
    --drop-ka is passed, keeping this destructive step explicit and safe.
    """
    print("Deleting Knowledge Assistant serving endpoint...")
    if not enabled:
        print("  Skipped (pass --drop-ka --ka-endpoint <name> to remove it).")
        return
    if not ka_endpoint:
        print("  [WARNING] --drop-ka was passed but --ka-endpoint is missing. Skipping.")
        return
    try:
        client.serving_endpoints.delete(name=ka_endpoint)
        print(f"  Knowledge Assistant endpoint {ka_endpoint} deleted.")
    except Exception as e:
        print(f"  [WARNING] Could not delete KA endpoint {ka_endpoint}: {e}")


def main():
    args = parse_args()

    print(f"\nConnecting to {args.host}...")
    client_kwargs = {"host": args.host}
    if args.profile:
        client_kwargs["profile"] = args.profile
    client = WorkspaceClient(**client_kwargs)
    print(f"  Authenticated as: {client.current_user.me().user_name}\n")

    warehouse_id = get_warehouse_id(client)
    if warehouse_id is None:
        print("  [WARNING] No SQL warehouse available. Table/volume/schema drops will be skipped.")

    # Reverse dependency order: index -> endpoint -> table -> volume -> schema -> warehouse
    delete_vector_search_index(client, args.catalog, args.schema)
    delete_vector_search_endpoint(client)
    if warehouse_id is not None:
        drop_table(client, warehouse_id, args.catalog, args.schema)
        drop_volume(client, warehouse_id, args.catalog, args.schema)
        drop_schema(client, warehouse_id, args.catalog, args.schema, args.drop_schema)
    drop_warehouse(client, args.drop_warehouse)
    delete_knowledge_assistant(client, args.drop_ka, args.ka_endpoint)

    print("\n" + "=" * 60)
    print("  TEARDOWN COMPLETE")
    print("=" * 60)
    print(f"  Workspace:  {args.host}")
    print(f"  Catalog:    {args.catalog}")
    print(f"  Schema:     {args.catalog}.{args.schema}")
    if not args.drop_ka:
        print()
        print("  Reminder: the Knowledge Assistant endpoint was NOT removed.")
        print("  Re-run with --drop-ka --ka-endpoint <name> to delete it, or")
        print("  delete it manually in the workspace UI if no longer needed.")
    print("=" * 60)


if __name__ == "__main__":
    main()
