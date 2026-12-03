"""
Setup script for Loan Document Knowledge Assistant.

Creates all required Databricks resources for the Loan Document Knowledge Assistant.

Usage:
    python setup.py --host https://your-workspace.cloud.databricks.com \
                    --catalog your_catalog \
                    --schema your_schema

Prerequisites:
    - Databricks CLI configured with authentication (~/.databrickscfg)
    - databricks-sdk installed (pip install databricks-sdk)
    - Access to create resources in the target workspace
"""

import argparse
import time
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import (
    CreateWarehouseRequestWarehouseType,
    SpotInstancePolicy,
    Channel,
    ChannelName,
)
from databricks.sdk.service.catalog import VolumeType


def parse_args():
    parser = argparse.ArgumentParser(
        description="Setup Databricks resources for Loan Doc Knowledge Assistant"
    )
    parser.add_argument(
        "--host", required=True, help="Databricks workspace URL"
    )
    parser.add_argument(
        "--catalog", required=True, help="Unity Catalog catalog name"
    )
    parser.add_argument(
        "--schema", required=True, help="Unity Catalog schema name"
    )
    parser.add_argument(
        "--vs-endpoint",
        default=None,
        help="Name of an existing Vector Search endpoint to use. If omitted, "
             "reuses the first available endpoint or creates 'loan-doc-vs-endpoint'.",
    )
    parser.add_argument(
        "--profile", default=None, help="Databricks CLI profile (optional)"
    )
    return parser.parse_args()


def get_or_create_warehouse(client):
    """Find an existing serverless warehouse or create one."""
    print("[1/5] Setting up SQL warehouse...")

    # Check for existing warehouses (prefer serverless, accept any)
    warehouses = list(client.warehouses.list())
    for wh in warehouses:
        if wh.enable_serverless_compute:
            print(f"  Found existing serverless warehouse: {wh.name} ({wh.id})")
            return wh.id

    # Fall back to any existing warehouse
    if warehouses:
        wh = warehouses[0]
        print(f"  Found existing warehouse: {wh.name} ({wh.id})")
        return wh.id

    # Create a new serverless warehouse
    print("  No warehouse found. Creating one...")
    warehouse = client.warehouses.create(
        name="loan-doc-assistant-warehouse",
        cluster_size="2X-Small",
        max_num_clusters=1,
        warehouse_type=CreateWarehouseRequestWarehouseType.PRO,
        enable_serverless_compute=True,
        auto_stop_mins=10,
        channel=Channel(name=ChannelName.CHANNEL_NAME_CURRENT),
    )
    print(f"  Created warehouse: {warehouse.id}")
    return warehouse.id


def create_schema(client, warehouse_id, catalog, schema):
    """Create schema if it doesn't exist."""
    print(f"[2/5] Creating schema {catalog}.{schema}...")

    client.statement_execution.execute_statement(
        warehouse_id=warehouse_id,
        statement=f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}",
        wait_timeout="30s",
    )
    print(f"  Schema {catalog}.{schema} ready.")


def create_table(client, warehouse_id, catalog, schema):
    """Create the chunks Delta table if it doesn't exist."""
    print(f"[3/5] Creating table {catalog}.{schema}.loan_chunks...")

    client.statement_execution.execute_statement(
        warehouse_id=warehouse_id,
        statement=f"""
            CREATE TABLE IF NOT EXISTS {catalog}.{schema}.loan_chunks (
                chunk_id STRING NOT NULL,
                chunk_text STRING NOT NULL,
                issuer STRING NOT NULL,
                doc_type STRING NOT NULL,
                source_file STRING NOT NULL,
                doc_uri STRING,
                created_at TIMESTAMP
            )
            TBLPROPERTIES (delta.enableChangeDataFeed = true)
        """,
        wait_timeout="30s",
    )
    # Ensure Change Data Feed is enabled (required for Vector Search Delta Sync)
    client.statement_execution.execute_statement(
        warehouse_id=warehouse_id,
        statement=f"""
            ALTER TABLE {catalog}.{schema}.loan_chunks
            SET TBLPROPERTIES (delta.enableChangeDataFeed = true)
        """,
        wait_timeout="30s",
    )
    print(f"  Table {catalog}.{schema}.loan_chunks ready (CDF enabled).")


def create_volume(client, warehouse_id, catalog, schema):
    """Create UC volume for document uploads."""
    print(f"[4/5] Creating volume {catalog}.{schema}.loan_documents...")

    client.statement_execution.execute_statement(
        warehouse_id=warehouse_id,
        statement=f"""
            CREATE VOLUME IF NOT EXISTS {catalog}.{schema}.loan_documents
        """,
        wait_timeout="30s",
    )
    print(f"  Volume {catalog}.{schema}.loan_documents ready.")


def get_or_create_vs_endpoint(client, preferred_name=None):
    """Use a specified Vector Search endpoint if given; otherwise reuse an
    existing one or create a default. Passing an explicit endpoint (e.g. a
    shared endpoint in a shared workspace) avoids attaching to the wrong one."""
    # If a specific endpoint was requested, verify it exists and use it.
    if preferred_name:
        try:
            client.vector_search_endpoints.get_endpoint(endpoint_name=preferred_name)
            print(f"  Using specified VS endpoint: {preferred_name}")
            return preferred_name
        except Exception:
            print(f"  [WARNING] Specified VS endpoint '{preferred_name}' not found. "
                  f"Falling back to reuse-or-create.")

    endpoint_name = "loan-doc-vs-endpoint"

    # Check if any endpoint exists
    try:
        endpoints = list(client.vector_search_endpoints.list_endpoints())
        if endpoints:
            ep = endpoints[0]
            print(f"  Found existing VS endpoint: {ep.name}")
            return ep.name
    except Exception:
        pass

    # Create one
    print(f"  Creating Vector Search endpoint: {endpoint_name}...")
    from databricks.sdk.service.vectorsearch import EndpointType
    client.vector_search_endpoints.create_endpoint(
        name=endpoint_name,
        endpoint_type=EndpointType.STANDARD,
    )
    # Wait for it to be ready
    print("  Waiting for endpoint to be ready (this may take a few minutes)...")
    for _ in range(30):
        try:
            ep = client.vector_search_endpoints.get_endpoint(endpoint_name=endpoint_name)
            if ep.endpoint_status and ep.endpoint_status.state == "ONLINE":
                print(f"  Endpoint {endpoint_name} is online.")
                return endpoint_name
        except Exception:
            pass
        time.sleep(10)

    print("  Endpoint created but may still be provisioning. Proceeding...")
    return endpoint_name


def create_vector_search_index(client, catalog, schema, endpoint_name):
    """Create Vector Search index with Delta Sync and managed embeddings."""
    print(f"[5/5] Creating Vector Search index {catalog}.{schema}.loan_chunks_index...")

    table_name = f"{catalog}.{schema}.loan_chunks"
    index_name = f"{catalog}.{schema}.loan_chunks_index"

    # Check if index already exists
    try:
        existing = client.vector_search_indexes.get_index(index_name=index_name)
        print(f"  Index already exists: {index_name}")
        return
    except Exception:
        pass

    # Create the index with Delta Sync
    try:
        from databricks.sdk.service.vectorsearch import (
            DeltaSyncVectorIndexSpecRequest,
            EmbeddingSourceColumn,
            PipelineType,
        )
        from databricks.sdk.service.vectorsearch import VectorIndexType
        client.vector_search_indexes.create_index(
            name=index_name,
            endpoint_name=endpoint_name,
            primary_key="chunk_id",
            index_type=VectorIndexType.DELTA_SYNC,
            delta_sync_index_spec=DeltaSyncVectorIndexSpecRequest(
                source_table=table_name,
                embedding_source_columns=[
                    EmbeddingSourceColumn(
                        name="chunk_text",
                        embedding_model_endpoint_name="databricks-gte-large-en",
                    )
                ],
                pipeline_type=PipelineType.CONTINUOUS,
            ),
        )
        print(f"  Index {index_name} created. Syncing will begin automatically.")
    except Exception as e:
        print(f"  [WARNING] Could not create Vector Search index: {e}")
        print("  You may need to create a Vector Search endpoint first in the workspace UI.")
        print("  Then re-run this script.")


TAGS = {
    "industry_vertical": "wam_altinv",
    "demo_name": "investment_doc_assistant",
    "builders": "patrick.chan",
    "core_products": "AgentBricks",
}


def tag_resources(client, warehouse_id, catalog, schema):
    """Apply Demo Guild tags to all UC resources and VS endpoint."""
    print("\nApplying tags to resources...")

    tag_sql = ", ".join(f"'{k}' = '{v}'" for k, v in TAGS.items())

    tag_statements = [
        (f"ALTER CATALOG {catalog} SET TAGS ({tag_sql})", f"Catalog {catalog}"),
        (f"ALTER SCHEMA {catalog}.{schema} SET TAGS ({tag_sql})", f"Schema {catalog}.{schema}"),
        (f"ALTER TABLE {catalog}.{schema}.loan_chunks SET TAGS ({tag_sql})", "Table loan_chunks"),
        (f"ALTER VOLUME {catalog}.{schema}.loan_documents SET TAGS ({tag_sql})", "Volume loan_documents"),
        (f"ALTER TABLE {catalog}.{schema}.loan_chunks_index SET TAGS ({tag_sql})", "VS Index loan_chunks_index"),
    ]

    for sql, description in tag_statements:
        try:
            client.statement_execution.execute_statement(
                warehouse_id=warehouse_id,
                statement=sql,
                wait_timeout="30s",
            )
            print(f"  Tagged: {description}")
        except Exception as e:
            print(f"  [WARNING] Could not tag {description}: {e}")


def main():
    args = parse_args()

    # Connect to workspace
    print(f"\nConnecting to {args.host}...")
    client_kwargs = {"host": args.host}
    if args.profile:
        client_kwargs["profile"] = args.profile
    client = WorkspaceClient(**client_kwargs)
    print(f"  Authenticated as: {client.current_user.me().user_name}\n")

    # Create resources
    warehouse_id = get_or_create_warehouse(client)
    create_schema(client, warehouse_id, args.catalog, args.schema)
    create_table(client, warehouse_id, args.catalog, args.schema)
    create_volume(client, warehouse_id, args.catalog, args.schema)
    vs_endpoint_name = get_or_create_vs_endpoint(client, args.vs_endpoint)
    create_vector_search_index(client, args.catalog, args.schema, vs_endpoint_name)
    tag_resources(client, warehouse_id, args.catalog, args.schema)

    print("\n" + "=" * 60)
    print("  SETUP COMPLETE")
    print("=" * 60)
    print(f"  Workspace:  {args.host}")
    print(f"  Catalog:    {args.catalog}")
    print(f"  Schema:     {args.schema}")
    print(f"  Warehouse:  {warehouse_id}")
    print()
    print("  Next step:")
    print("    Create the Knowledge Assistant in the workspace UI")
    print("    (see Installation_README.md for instructions)")
    print("=" * 60)


if __name__ == "__main__":
    main()
