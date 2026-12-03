#!/usr/bin/env python3
"""Investment Research & Demand Intelligence — teardown of the non-bundle resources setup created.

Removes, idempotently (safe to re-run, no error if already gone):
  - the Vector Search index + endpoint,
  - any Genie spaces whose ids are passed in GENIE_SPACE_IDS,
  - the single demo Unity Catalog schema (force = cascade: tables, views,
    volumes, functions, and models inside it all go).

The bundle-managed resources (the two jobs + the app) are torn down separately
by `databricks bundle destroy` — see teardown.sh, which calls that first and
then runs this script. Splitting it this way keeps each tool doing what it owns.

Env:
  APP_PROFILE        CLI profile (default: DEFAULT). Ignored inside Apps runtime.
  APP_CATALOG        catalog holding the demo schema (default: ray_serverless_catalog)
  APP_SCHEMA         the single demo schema (default: research_demand_intelligence)
  APP_VS_ENDPOINT    Vector Search endpoint name (default: research-vs-endpoint)
  GENIE_SPACE_IDS    optional comma-separated Genie space ids to delete
"""
import os
import sys

from databricks.sdk import WorkspaceClient

CATALOG = os.environ.get("APP_CATALOG", "ray_serverless_catalog")
SCHEMA = os.environ.get("APP_SCHEMA", "research_demand_intelligence")
VS_ENDPOINT = os.environ.get("APP_VS_ENDPOINT", "research-vs-endpoint")
VS_INDEX = f"{CATALOG}.{SCHEMA}.filing_chunks_vs_index"
# The whole demo lives in one schema now; dropping it (cascade) removes every table,
# view, volume, and function it created.
SCHEMAS = [SCHEMA]
GENIE_SPACE_IDS = [s.strip() for s in os.environ.get("GENIE_SPACE_IDS", "").split(",") if s.strip()]


def _client() -> WorkspaceClient:
    if os.environ.get("DATABRICKS_APP_NAME"):
        return WorkspaceClient()
    return WorkspaceClient(profile=os.environ.get("APP_PROFILE", "DEFAULT"))


def _ok(msg: str) -> None:
    print(f"  ✓ {msg}")


def _skip(msg: str) -> None:
    print(f"  · {msg}")


def teardown_vector_search(w: WorkspaceClient) -> None:
    print("Vector Search:")
    # Index first (it lives on the endpoint).
    try:
        w.vector_search_indexes.delete_index(index_name=VS_INDEX)
        _ok(f"deleted index {VS_INDEX}")
    except Exception as e:  # noqa: BLE001 — idempotent: fine if it's already gone
        _skip(f"index {VS_INDEX} not deleted ({type(e).__name__}: already gone or absent)")
    # Endpoint.
    try:
        existing = {e.name for e in (w.vector_search_endpoints.list_endpoints() or [])}
        if VS_ENDPOINT in existing:
            w.vector_search_endpoints.delete_endpoint(endpoint_name=VS_ENDPOINT)
            _ok(f"deleted endpoint {VS_ENDPOINT}")
        else:
            _skip(f"endpoint {VS_ENDPOINT} absent")
    except Exception as e:  # noqa: BLE001
        _skip(f"endpoint {VS_ENDPOINT} not deleted ({type(e).__name__})")


def teardown_genie(w: WorkspaceClient) -> None:
    print("Genie spaces:")
    if not GENIE_SPACE_IDS:
        _skip("no GENIE_SPACE_IDS provided — pass them to delete (setup prints the ids it creates)")
        return
    api = w.api_client
    for sid in GENIE_SPACE_IDS:
        try:
            api.do("DELETE", f"/api/2.0/genie/spaces/{sid}")
            _ok(f"deleted Genie space {sid}")
        except Exception as e:  # noqa: BLE001
            _skip(f"Genie space {sid} not deleted ({type(e).__name__}) — remove in the UI if it lingers")


def teardown_schemas(w: WorkspaceClient) -> None:
    print(f"Unity Catalog schemas in {CATALOG} (force = cascade):")
    for schema in SCHEMAS:
        full = f"{CATALOG}.{schema}"
        try:
            w.schemas.delete(full_name=full, force=True)
            _ok(f"dropped {full}")
        except Exception as e:  # noqa: BLE001 — idempotent: fine if it never existed
            _skip(f"{full} not dropped ({type(e).__name__}: already gone or absent)")


def main() -> int:
    w = _client()
    print(f"== Investment Research & Demand Intelligence teardown ==  catalog={CATALOG}  vs_endpoint={VS_ENDPOINT}")
    print()
    teardown_vector_search(w)
    teardown_genie(w)
    teardown_schemas(w)
    print()
    print("== Non-bundle teardown complete ==")
    print("Bundle-managed jobs + app are removed by `databricks bundle destroy`")
    print("(teardown.sh runs that for you before calling this script).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
