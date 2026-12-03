"""Resolve a target's bundle variables from databricks.yml for the setup/teardown scripts.

Usage: python3 setup/bundle_vars.py <target> --shell   # prints NAME='value' lines for eval
Values are variable defaults overlaid with targets.<target>.variables; BUNDLE_VAR_<name>
env vars override, matching the Databricks CLI. "${bundle.target}" is substituted.
"""
import os, pathlib, sys
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent

def bundle_vars(target, required=("catalog_name", "schema_name")):
    cfg = yaml.safe_load((ROOT / "databricks.yml").read_text())
    if target not in cfg.get("targets", {}):
        sys.exit(f"unknown target {target!r}; expected one of {list(cfg['targets'])}")
    values = {k: (v or {}).get("default") for k, v in cfg.get("variables", {}).items()}
    values.update(cfg["targets"][target].get("variables") or {})
    for k in values:
        values[k] = os.environ.get(f"BUNDLE_VAR_{k}", values[k])
        if isinstance(values[k], str):
            values[k] = values[k].replace("${bundle.target}", target)
    missing = [k for k in required if values.get(k) in (None, "")]
    if missing:
        sys.exit(f"target {target!r} is missing values for: {', '.join(missing)} "
                 f"(set them in databricks.yml or export BUNDLE_VAR_<name>)")
    return values

def resolve_warehouse_id(target, profile):
    """Warehouse ID as the CLI resolves it (lookup by name, or BUNDLE_VAR_warehouse_id)."""
    import json, subprocess
    r = subprocess.run(["databricks", "bundle", "validate", "-t", target, "-p", profile, "-o", "json"],
                       capture_output=True, text=True, cwd=ROOT)
    try:
        return json.loads(r.stdout)["variables"]["warehouse_id"]["value"]
    except (ValueError, KeyError):
        sys.exit(f"could not resolve warehouse_id for target {target!r}: {r.stderr.strip()}")

def table_names():
    """Tables setup creates: one per DDL file in data/ddl."""
    return sorted(p.stem for p in (ROOT / "data" / "ddl").glob("*.sql"))

if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[2] != "--shell":
        sys.exit(__doc__)
    for k, v in bundle_vars(sys.argv[1]).items():
        if not isinstance(v, dict):  # lookups (e.g. warehouse_id) are resolved by the CLI
            print(f"{k.upper()}='{'' if v is None else v}'")
