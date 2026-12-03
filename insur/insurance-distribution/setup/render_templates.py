"""Render dashboard/genie templates for a target: splice catalog + schema + table_suffix.

Usage: python3 setup/render_templates.py <target>
Values come from databricks.yml via setup/bundle_vars.py, so the bundle stays the single
source of truth. BUNDLE_VAR_<name> env vars override, as in the CLI.
"""
import json, os, pathlib, re, shutil, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bundle_vars import bundle_vars, ROOT

if len(sys.argv) < 2:
    sys.exit(__doc__)
target = sys.argv[1]
values = bundle_vars(target)
os.chdir(ROOT)

suffix      = values.get("table_suffix") or ""
catalog     = values["catalog_name"]
schema      = values["schema_name"]
# When GENIE_EMPTY_TABLES=true the genie spaces are created with no table references.
# setup.sh sets this for the first deploy into a workspace where the tables don't exist
# yet, then re-renders and redeploys after the seed job has created them.
empty_genie = os.environ.get("GENIE_EMPTY_TABLES", "").lower() in ("1", "true", "yes")
out = pathlib.Path("build"); shutil.rmtree(out, ignore_errors=True)
(out/"dashboards").mkdir(parents=True); (out/"genie").mkdir(parents=True)

def render(text):
    # Replace the fully-qualified 3-part table references in one pass:
    # "financial_services.insurance_distribution.{{TABLE_SUFFIX_ANCHOR}}tablename"
    # →  "{catalog}.{schema}.tablename{suffix}"
    # This precise pattern avoids corrupting other occurrences of the catalog/schema
    # strings (e.g. genie space names like "insurance_distribution_optimization_…").
    return re.sub(
        r"financial_services\.insurance_distribution\.\{\{TABLE_SUFFIX_ANCHOR\}\}(\w+)",
        lambda m: f"{catalog}.{schema}.{m.group(1)}{suffix}",
        text,
    )

def sort_genie_tables(text):
    """Sort data_sources.tables by identifier — Genie API requires alphabetical order.
    If GENIE_EMPTY_TABLES is set, strip table references so the space can be created
    before the catalog schema/tables exist (first-time prod deploy)."""
    try:
        obj = json.loads(text)
        if empty_genie:
            if "data_sources" in obj:
                obj["data_sources"]["tables"] = []
        else:
            tables = obj.get("data_sources", {}).get("tables")
            if isinstance(tables, list):
                obj["data_sources"]["tables"] = sorted(tables, key=lambda t: t.get("identifier", ""))
        return json.dumps(obj, indent=4)
    except json.JSONDecodeError:
        return text

for src in pathlib.Path("dashboards").glob("*.lvdash.json"):
    (out/"dashboards"/src.name).write_text(render(src.read_text()))
for src in pathlib.Path("genie").glob("*.json"):
    rendered = render(src.read_text())
    if src.suffix == ".json" and ".geniespace" in src.name:
        rendered = sort_genie_tables(rendered)
    (out/"genie"/src.name).write_text(rendered)
print(f"rendered target={target} as {catalog}.{schema}.<table>{suffix} (empty_genie={empty_genie})")
