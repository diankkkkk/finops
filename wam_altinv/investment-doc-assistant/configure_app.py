"""
Configure app.yaml for the Loan Document Knowledge Assistant.

Run this AFTER creating the Knowledge Assistant in the workspace UI.
Looks up the warehouse ID and job ID automatically.

Usage:
    python configure_app.py --host https://your-workspace.cloud.databricks.com \
                            --catalog your_catalog \
                            --schema your_schema \
                            --ka-endpoint https://your-workspace.cloud.databricks.com/serving-endpoints/ka-xxxxx-endpoint/invocations \
                            --profile your-profile-name
"""

import argparse
from databricks.sdk import WorkspaceClient


def parse_args():
    parser = argparse.ArgumentParser(
        description="Write app.yaml configuration for the Loan Doc Knowledge Assistant"
    )
    parser.add_argument("--host", required=True, help="Databricks workspace URL")
    parser.add_argument("--catalog", required=True, help="Unity Catalog catalog name")
    parser.add_argument("--schema", required=True, help="Unity Catalog schema name")
    parser.add_argument("--ka-endpoint", required=True, help="Knowledge Assistant endpoint URL")
    parser.add_argument("--profile", default=None, help="Databricks CLI profile (optional)")
    return parser.parse_args()


def get_warehouse_id(client):
    """Find an existing warehouse."""
    warehouses = list(client.warehouses.list())
    if not warehouses:
        raise ValueError("No SQL warehouse found. Run setup.py first.")
    for wh in warehouses:
        if wh.enable_serverless_compute:
            return wh.id
    return warehouses[0].id


def get_job_id(client):
    """Find the ingestion job ID. Returns 'TBD' if not yet deployed."""
    jobs = list(client.jobs.list(name="loan-doc-ingestion"))
    if jobs:
        return str(jobs[0].job_id)
    return "TBD"


def write_app_yaml(host, catalog, schema, warehouse_id, ka_endpoint, job_id):
    """Write resource IDs to app.yaml."""
    content = f"""command:
  - streamlit
  - run
  - app/main.py

env:
  - name: DATABRICKS_HOST
    value: {host}
  - name: CATALOG
    value: {catalog}
  - name: SCHEMA
    value: {schema}
  - name: KNOWLEDGE_ASSISTANT_ENDPOINT
    value: {ka_endpoint}
  - name: DATABRICKS_JOB_ID
    value: "{job_id}"
  - name: UC_VOLUME_PATH
    value: /Volumes/{catalog}/{schema}/loan_documents
  - name: UC_TABLE_NAME
    value: {catalog}.{schema}.loan_chunks
  - name: UC_INDEX_NAME
    value: {catalog}.{schema}.loan_chunks_index
  - name: DATABRICKS_SQL_WAREHOUSE_ID
    value: "{warehouse_id}"
"""

    with open("app.yaml", "w") as f:
        f.write(content)


def main():
    args = parse_args()

    print(f"\nConnecting to {args.host}...")
    client_kwargs = {"host": args.host}
    if args.profile:
        client_kwargs["profile"] = args.profile
    client = WorkspaceClient(**client_kwargs)
    print(f"  Authenticated as: {client.current_user.me().user_name}\n")

    warehouse_id = get_warehouse_id(client)
    print(f"  Warehouse ID: {warehouse_id}")

    job_id = get_job_id(client)
    print(f"  Job ID: {job_id}")

    write_app_yaml(args.host, args.catalog, args.schema, warehouse_id, args.ka_endpoint, job_id)

    print("\n" + "=" * 60)
    print("  APP CONFIGURED")
    print("=" * 60)
    print(f"  Workspace:    {args.host}")
    print(f"  Catalog:      {args.catalog}")
    print(f"  Schema:       {args.schema}")
    print(f"  Warehouse:    {warehouse_id}")
    print(f"  KA Endpoint:  {args.ka_endpoint}")
    print(f"  Job ID:       {job_id}")
    print()
    print("  app.yaml has been written.")
    print()
    print("  Next steps:")
    print("    1. Run: databricks bundle deploy -t dev")
    print("    2. Run: databricks apps deploy loan-doc-assistant \\")
    print("         --source-code-path /Workspace/Users/<your-email>/.bundle/loan-doc-assistant/dev/files \\")
    print("         --profile your-profile-name")
    print("    3. Run: python grant_permissions.py ...")
    print("=" * 60)


if __name__ == "__main__":
    main()
