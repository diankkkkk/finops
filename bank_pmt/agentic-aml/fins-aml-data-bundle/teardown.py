"""Tear down the FINS-AML demo's non-DAB resources from a target workspace.

This is the inverse of the data bundle's provisioning step. It removes the
resources that `databricks bundle destroy` CANNOT reach because they are
created at pipeline-run time via REST / the Vector Search client rather than
declared in the bundle:

  - Multi-Agent Supervisor (MAS)          — created by provision_agents.py
  - 3 Knowledge Assistants (KAs)          — created by provision_agents.py
  - 2 Genie spaces (data-rooms)           — created by provision_agents.py
  - You.com MCP UC connection             — created by provision_agents.py
  - Vector Search index + endpoint        — created by provision_graph_index.py
  - The UC schema (tables/views/volumes)  — created by notebooks 01-04

The DAB-managed resources (the data-generation Job, the executive Dashboard,
and the App) are removed separately by `databricks bundle destroy` — see
../setup/teardown.sh, which calls this script first and then destroys both
bundles.

This script is wired into the bundle as the on-demand `aml_teardown` job
(see databricks.yml), so it can also be run with:
    databricks bundle run aml_teardown --profile <p> \\
        --var catalog=<c> --var schema=<s> --var warehouse_id=<w>

Resource NAMES are derived from the same ./agents/*.json specs that
provision_agents.py reads, so the two scripts can never drift apart.

Dry-run by default. Pass --apply to actually delete. Idempotent: anything
already gone is logged as [skip] and never errors the run.

Usage (from a workstation):
    python teardown.py \\
        --profile <target-profile> \\
        --catalog fins_aml \\
        --schema data_generation \\
        --warehouse-id <warehouse_id> \\
        --apply
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import DatabricksError

# The exported agent specs live next to this script (./agents/). When run as a
# Databricks spark_python_task, __file__ may be unset — fall back to cwd, where
# the bundle uploader places the agents/ folder next to this file.
try:
    DEFAULT_AGENTS_DIR = Path(__file__).resolve().parent / "agents"
except NameError:
    DEFAULT_AGENTS_DIR = Path.cwd() / "agents"

VS_ENDPOINT_DEFAULT = "fins-aml-vs-endpoint"


def log(msg: str) -> None:
    print(msg, flush=True)


def _load_jsons(agents_dir: Path, subdir: str) -> list[dict]:
    path = agents_dir / subdir
    if not path.exists():
        return []
    return [json.loads(p.read_text()) for p in sorted(path.glob("*.json"))]


def _is_not_found(e: Exception) -> bool:
    s = str(e).lower()
    return "not exist" in s or "not found" in s or "does not" in s or "no such" in s


# ---------------------------------------------------------------------------
# Lookups (mirror provision_agents.py so names always match)
# ---------------------------------------------------------------------------

def find_tile_by_name(w: WorkspaceClient, name: str, tile_type: str) -> dict | None:
    try:
        res = w.api_client.do("GET", f"/api/2.0/tiles?tile_type={tile_type}")
    except DatabricksError as e:
        log(f"    [warn] could not list {tile_type} tiles: {e}")
        return None
    for tile in res.get("tiles", []):
        if tile.get("name") == name:
            return tile
    return None


def find_data_room_by_name(w: WorkspaceClient, display_name: str) -> dict | None:
    try:
        res = w.api_client.do("GET", "/api/2.0/data-rooms")
    except DatabricksError as e:
        log(f"    [warn] could not list data-rooms: {e}")
        return None
    for room in res.get("data_rooms", []):
        if room.get("display_name") == display_name:
            return room
    return None


# ---------------------------------------------------------------------------
# Deletes (inverse of provision_agents.py / provision_graph_index.py)
# ---------------------------------------------------------------------------

def _delete_tile(w: WorkspaceClient, path: str, tile_id: str, label: str, apply: bool) -> None:
    log(f"  [delete] {label} (tile_id={tile_id})")
    if not apply:
        return
    try:
        w.api_client.do("DELETE", f"{path}/{tile_id}")
    except DatabricksError as e:
        if _is_not_found(e):
            log(f"    [skip] already gone")
            return
        # Fall back to the generic tiles endpoint if the typed one rejects DELETE.
        try:
            w.api_client.do("DELETE", f"/api/2.0/tiles/{tile_id}")
        except DatabricksError as e2:
            log(f"    [warn] delete failed ({e}); tiles fallback also failed ({e2}) — remove manually")


def teardown_mas(w: WorkspaceClient, agents_dir: Path, apply: bool) -> None:
    log("Step 1: Multi-Agent Supervisor")
    mas_path = agents_dir / "mas.json"
    if not mas_path.exists():
        log("  [skip] no mas.json"); return
    name = json.loads(mas_path.read_text())["multi_agent_supervisor"]["tile"]["name"]
    tile = find_tile_by_name(w, name, "MAS")
    if not tile:
        log(f"  [skip] MAS '{name}' not found"); return
    _delete_tile(w, "/api/2.0/multi-agent-supervisors", tile["tile_id"], f"MAS '{name}'", apply)


def teardown_kas(w: WorkspaceClient, agents_dir: Path, apply: bool) -> None:
    log("\nStep 2: Knowledge Assistants")
    specs = _load_jsons(agents_dir, "kas")
    if not specs:
        log("  [skip] no KA specs"); return
    for spec in specs:
        name = spec["name"]
        tile = find_tile_by_name(w, name, "KA")
        if not tile:
            log(f"  [skip] KA '{name}' not found"); continue
        # Deleting the KA tile removes its auto-created serving endpoint too.
        _delete_tile(w, "/api/2.0/knowledge-assistants", tile["tile_id"], f"KA '{name}'", apply)


def teardown_genies(w: WorkspaceClient, agents_dir: Path, apply: bool) -> None:
    log("\nStep 3: Genie spaces")
    specs = _load_jsons(agents_dir, "genies")
    if not specs:
        log("  [skip] no Genie specs"); return
    for spec in specs:
        display_name = spec["data_room"]["display_name"]
        room = find_data_room_by_name(w, display_name)
        if not room:
            log(f"  [skip] Genie '{display_name}' not found"); continue
        space_id = room["space_id"]
        log(f"  [delete] Genie '{display_name}' (space_id={space_id})")
        if not apply:
            continue
        try:
            w.api_client.do("DELETE", f"/api/2.0/data-rooms/{space_id}")
        except DatabricksError as e:
            log(f"    [skip] already gone" if _is_not_found(e) else f"    [warn] delete failed: {e}")


def teardown_mcp(w: WorkspaceClient, agents_dir: Path, apply: bool) -> None:
    log("\nStep 4: MCP UC connections")
    specs = _load_jsons(agents_dir, "mcp")
    if not specs:
        log("  [skip] no MCP specs"); return
    for spec in specs:
        name = spec["connection_name"]
        log(f"  [delete] connection '{name}'")
        if not apply:
            continue
        try:
            w.api_client.do("DELETE", f"/api/2.1/unity-catalog/connections/{name}")
        except DatabricksError as e:
            log(f"    [skip] already gone" if _is_not_found(e) else f"    [warn] delete failed: {e}")


def teardown_vector_search(w: WorkspaceClient, catalog: str, schema: str,
                           vs_endpoint: str, apply: bool) -> None:
    log("\nStep 5: Vector Search index + endpoint")
    index_name = f"{catalog}.{schema}.graph_node_embeddings_index"
    try:
        from databricks.vector_search.client import VectorSearchClient
    except ImportError:
        log("  [warn] databricks-vectorsearch not installed — skipping VS teardown "
            "(remove index/endpoint manually or run the aml_teardown job)")
        return
    try:
        vsc = VectorSearchClient(disable_notice=True)
    except Exception as e:
        log(f"  [warn] could not init VectorSearchClient: {e} — skipping VS teardown")
        return

    log(f"  [delete] index '{index_name}'")
    if apply:
        try:
            vsc.delete_index(endpoint_name=vs_endpoint, index_name=index_name)
        except Exception as e:
            log(f"    [skip] already gone" if _is_not_found(e) else f"    [warn] delete failed: {e}")

    log(f"  [delete] endpoint '{vs_endpoint}'")
    if apply:
        try:
            vsc.delete_endpoint(name=vs_endpoint)
        except Exception as e:
            log(f"    [skip] already gone" if _is_not_found(e) else f"    [warn] delete failed: {e}")


def teardown_schema(w: WorkspaceClient, catalog: str, schema: str,
                    warehouse_id: str, apply: bool) -> None:
    log("\nStep 6: UC schema (drops all tables, views, and volumes)")
    fqn = f"`{catalog}`.`{schema}`"
    stmt = f"DROP SCHEMA IF EXISTS {fqn} CASCADE"
    log(f"  [drop] {fqn} CASCADE")
    if not apply:
        return
    if not warehouse_id:
        log("  [warn] --warehouse-id not provided — cannot drop schema. "
            "Re-run with --warehouse-id, or drop it manually.")
        return
    try:
        resp = w.statement_execution.execute_statement(
            warehouse_id=warehouse_id, statement=stmt, wait_timeout="50s"
        )
        state = resp.status.state.value if resp.status and resp.status.state else "?"
        log(f"         schema drop statement state={state}")
        # PENDING/RUNNING is not a failure — the drop continues server-side.
        if state in ("FAILED", "CANCELED"):
            err = resp.status.error.message if resp.status and resp.status.error else "unknown"
            log(f"    [warn] drop reported {state}: {err}")
    except DatabricksError as e:
        log(f"    [skip] already gone" if _is_not_found(e) else f"    [warn] drop failed: {e}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--profile", help="Databricks CLI profile (omit if running in-workspace)")
    p.add_argument("--catalog", required=True)
    p.add_argument("--schema", required=True)
    p.add_argument("--warehouse-id", default="", help="Warehouse for the DROP SCHEMA statement")
    p.add_argument("--vs-endpoint", default=VS_ENDPOINT_DEFAULT)
    p.add_argument("--agents-dir", default=str(DEFAULT_AGENTS_DIR),
                   help="Directory of exported agent specs (default: ./agents)")
    p.add_argument("--keep-agents", action="store_true", help="Do not remove MAS/KAs/Genie/MCP")
    p.add_argument("--keep-vector-search", action="store_true", help="Do not remove the VS index/endpoint")
    p.add_argument("--keep-data", action="store_true", help="Do not drop the UC schema/tables/volumes")
    p.add_argument("--apply", action="store_true", help="Actually delete (default: dry-run)")
    args = p.parse_args()

    agents_dir = Path(args.agents_dir)
    # Route BOTH the SDK and the VectorSearchClient (which uses the default auth
    # chain, not the profile= arg) at the chosen profile.
    if args.profile:
        import os
        os.environ["DATABRICKS_CONFIG_PROFILE"] = args.profile
    w = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()

    if not args.apply:
        log("=== DRY RUN === (pass --apply to actually delete resources)\n")
    log(f"Target: catalog={args.catalog} schema={args.schema} vs_endpoint={args.vs_endpoint}")
    log(f"Agent specs: {agents_dir}\n")

    if not args.keep_agents:
        # Order matters: the MAS references the KAs/Genie/MCP, so remove it first.
        teardown_mas(w, agents_dir, args.apply)
        teardown_kas(w, agents_dir, args.apply)
        teardown_genies(w, agents_dir, args.apply)
        teardown_mcp(w, agents_dir, args.apply)
    else:
        log("(--keep-agents: leaving MAS/KAs/Genie/MCP in place)")

    if not args.keep_vector_search:
        teardown_vector_search(w, args.catalog, args.schema, args.vs_endpoint, args.apply)
    else:
        log("\n(--keep-vector-search: leaving VS index/endpoint in place)")

    if not args.keep_data:
        teardown_schema(w, args.catalog, args.schema, args.warehouse_id, args.apply)
    else:
        log("\n(--keep-data: leaving the UC schema in place)")

    log("\nDone.")
    if not args.apply:
        log("Re-run with --apply to execute. Then run `databricks bundle destroy` on both "
            "bundles (or use ../setup/teardown.sh) to remove the Job, Dashboard, and App.")


if __name__ == "__main__":
    # Not sys.exit(main()) — provision_agents.py notes SystemExit is reported as a
    # task failure by the serverless runner even on success.
    main()
