#!/usr/bin/env bash
# Create a Genie space for the isolated instance by cloning the serialized
# structure of a known-good template space and re-pointing its table
# identifiers at $CATALOG.$SCHEMA. Idempotent: reuses an existing space with
# the same title. Captures GENIE_SPACE_ID back into the config.
#
# Usage: bash scripts/provision_genie.sh --config <deploy.config>
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/scripts/lib/config.sh"
CONFIG=""; while [ $# -gt 0 ]; do case "$1" in --config) CONFIG="$2"; shift 2;; *) shift;; esac; done
[ -n "$CONFIG" ] || { echo "ERROR: --config required"; exit 2; }
load_config "$CONFIG"
require_vars DATABRICKS_PROFILE SQL_WAREHOUSE_ID CATALOG SCHEMA GENIE_SPACE_NAME GENIE_TEMPLATE_SPACE_ID || exit 1

# The template space's serialized structure references helper views (advisor
# wallet growth / projection / ranked NBAs). Create them first from
# scripts/genie_views.sql so the clone doesn't fail with "table does not exist".
# Idempotent (CREATE OR REPLACE). Runs via a Python block (brace-safe, immune to
# bash 3.2's nested-quote command-substitution bug) using --json @tmpfile.
echo "== genie helper views -> $CATALOG.$SCHEMA (from scripts/genie_views.sql) =="
GV_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
AWM_PROFILE="$DATABRICKS_PROFILE" AWM_WAREHOUSE="$SQL_WAREHOUSE_ID" AWM_CATALOG="$CATALOG" AWM_SCHEMA="$SCHEMA" \
  python3 - "$GV_ROOT/scripts/genie_views.sql" <<'PYVIEWS' || { echo "ERROR: genie helper views failed"; exit 1; }
import os, sys, json, subprocess, tempfile
profile=os.environ["AWM_PROFILE"]; wh=os.environ["AWM_WAREHOUSE"]
catalog=os.environ["AWM_CATALOG"]; schema=os.environ["AWM_SCHEMA"]
src=open(sys.argv[1], encoding="utf-8").read().replace("{{SCHEMA_FQN}}", f"{catalog}.{schema}")
stmts=[s.strip() for s in src.split(";") if "CREATE" in s.upper()]
for i, raw in enumerate(stmts, 1):
    stmt="\n".join(l for l in raw.splitlines() if not l.strip().startswith("--")).strip()
    if not stmt: continue
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump({"warehouse_id": wh, "statement": stmt, "wait_timeout": "50s"}, f); tmp=f.name
    r=subprocess.run(["databricks","api","post","/api/2.0/sql/statements","--json",f"@{tmp}","-p",profile],
                     capture_output=True, text=True)
    os.unlink(tmp)
    try: st=json.loads(r.stdout).get("status",{}).get("state","?")
    except Exception: st="PARSE_ERR"
    head=next((l for l in stmt.splitlines() if l.strip()), "")[:70]
    print(f"  [{i}] {st}  {head}")
    if st!="SUCCEEDED":
        sys.stderr.write((r.stdout or "")+"\n"+(r.stderr or "")+"\n"); sys.exit(1)
PYVIEWS

# Idempotent: reuse existing space with this title.
existing=$(dbx genie list-spaces -o json 2>/dev/null | python3 -c "
import sys,json
raw=sys.stdin.read().strip(); d=json.loads(raw) if raw else {}
items=d.get('spaces',d) if isinstance(d,dict) else d
print(next((s.get('space_id','') for s in items if isinstance(s,dict) and s.get('title')=='$GENIE_SPACE_NAME'),''))" 2>/dev/null || true)
if [ -n "$existing" ]; then
  echo "== reusing Genie space $existing =="
  set_config_var GENIE_SPACE_ID "$existing"; exit 0
fi

echo "== cloning template space $GENIE_TEMPLATE_SPACE_ID -> new space over $CATALOG.$SCHEMA =="
serialized=$(dbx genie get-space "$GENIE_TEMPLATE_SPACE_ID" --include-serialized-space -o json 2>/dev/null | python3 -c "
import sys,json
d=json.load(sys.stdin)
s=d.get('serialized_space')
if not s: sys.exit('no serialized_space on template')
# re-point any demo.awm.* identifiers at the target schema
s=s.replace('demo.awm.', '$CATALOG.$SCHEMA.').replace('demo.awm', '$CATALOG.$SCHEMA')
print(s)")
[ -n "$serialized" ] || { echo "ERROR: could not build serialized_space"; exit 1; }

new_id=$(dbx genie create-space "$SQL_WAREHOUSE_ID" "$serialized" --title "$GENIE_SPACE_NAME" -o json 2>/dev/null \
  | python3 -c "import sys,json;print(json.load(sys.stdin).get('space_id',''))")
[ -n "$new_id" ] || { echo "ERROR: create-space returned no space_id"; exit 1; }
echo "   created Genie space $new_id"
set_config_var GENIE_SPACE_ID "$new_id"
