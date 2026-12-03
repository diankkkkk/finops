#!/usr/bin/env bash
# Teardown for the Acme Mutual P&C Genie Ontology demo.
#
# This is a MANDATORY artifact, not a convenience (NFR-06). The demo writes into a shared account:
# domains, subdomains, governed tag policies and Genie Agents are ACCOUNT-level objects that sit next to
# other teams' demos, and the schema is PROVISIONED OUTSIDE this demo and may hold other things. This
# script removes exactly what we created and nothing else.
#
# What it will NOT touch, ever:
#   - The schema itself. It is provisioned elsewhere; we drop only the objects we created inside it,
#     matched by an explicit name allowlist (never `DROP SCHEMA`, never CASCADE).
#   - The shared parent domain (ADR-0008) — another team owns it. We only created subdomains UNDER it.
#   - Any domain, tag or asset whose name is not one of ours.
#
# The job and the dashboard are bundle resources: `databricks bundle destroy` removes them. The app is
# ALSO a bundle resource (resources/app.yml), so `bundle destroy` removes it too; this script deletes it
# explicitly as well, so a teardown is complete even when the app was deployed some other way.
#
# Configuration (environment; nothing is hard-coded):
#   DEMO_CATALOG        required  the provisioned catalog
#   DEMO_SCHEMA         required  the provisioned schema
#   DEMO_RAW_PREFIX     optional  prefix of the ungoverned twin tables        (default: raw_)
#   DEMO_VOLUME_NAME    optional  volume that stages the Pages source material (default: ontology_sources)
#   APP_NAME            optional  Databricks App name                          (default: insurance-genie-ontology)
#   PARENT_TAG          optional  shared parent domain                         (default: Acme Mutual)
#   SUB_PREFIX          optional  subdomain prefix                             (default: P&C)
#   DATABRICKS_PROFILE  optional  CLI profile
#
# Usage:
#   scripts/teardown.sh                       # dry run — prints what WOULD be deleted, deletes nothing
#   scripts/teardown.sh --apply               # actually delete
#   scripts/teardown.sh --apply --keep-data   # remove account-level objects and the app, keep the tables
#
# Order matters: Genie Agents first (they reference the tables), then subdomains, then tag policies
# (a tag policy cannot be dropped while a domain still uses it), then our objects in the schema, then
# the app.

set -euo pipefail

CATALOG="${DEMO_CATALOG:?DEMO_CATALOG is required (the provisioned catalog)}"
SCHEMA="${DEMO_SCHEMA:?DEMO_SCHEMA is required (the provisioned schema)}"
RAW_PREFIX="${DEMO_RAW_PREFIX:-raw_}"
VOLUME_NAME="${DEMO_VOLUME_NAME:-ontology_sources}"
APP_NAME="${APP_NAME:-insurance-genie-ontology}"
PARENT_TAG="${PARENT_TAG:-Acme Mutual}"
SUB_PREFIX="${SUB_PREFIX:-P&C}"
PROFILE="${DATABRICKS_PROFILE:-}"
PROFILE_FLAG="${PROFILE:+--profile $PROFILE}"

SUBDOMAINS=()
for n in Underwriting Claims Actuarial Reinsurance; do
  SUBDOMAINS+=("${PARENT_TAG}/${SUB_PREFIX} ${n}")
done

# Everything this demo creates inside the schema. Anything not matching is left alone.
OWN_PREFIXES="brz_ slv_ gld_ ref_ ontology_ _stg_ ${RAW_PREFIX}"
OWN_EXACT="validation_result loss_ratio_v1 mv_loss_ratio mv_underwriting_performance mv_claims_performance mv_reserve_development mv_combined_ratio"
OWN_FUNCTIONS="mask_claimant_ref rls_midwest_states"

# Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen).
qid() { if [[ "$1" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then printf '%s' "$1"; else printf '`%s`' "$1"; fi; }
FQ="$(qid "$CATALOG").$(qid "$SCHEMA")"

APPLY=false
KEEP_DATA=false
for arg in "$@"; do
  case "$arg" in
    --apply) APPLY=true ;;
    --keep-data) KEEP_DATA=true ;;
    *) echo "unknown arg: $arg"; exit 1 ;;
  esac
done

q() { databricks experimental aitools tools query "$1" $PROFILE_FLAG 2>&1; }
api() { databricks api "$1" "$2" $PROFILE_FLAG 2>&1; }
sql_cmd() { echo "databricks experimental aitools tools query '$1' $PROFILE_FLAG"; }

banner() { echo; echo "======================================================================"; echo "$1"; echo "======================================================================"; }
act() { # act "<description>" "<command...>"
  if $APPLY; then echo "  [APPLY] $1"; shift; eval "$1" >/dev/null 2>&1 && echo "         ok" || echo "         (already gone or failed — continuing)"
  else echo "  [dry-run] would: $1"; fi
}

if ! $APPLY; then
  banner "DRY RUN — nothing will be deleted. Re-run with --apply to execute."
fi
echo "Target: ${FQ}   (the schema itself is never dropped)"

# ---------------------------------------------------------------- 1. Genie Agents
banner "1. Genie Agents (account-level)"
AGENT_IDS=$(q "SELECT space_id FROM ${FQ}.ontology_genie_agents" \
           | python3 -c "import sys,json
try:
  for r in json.load(sys.stdin): print(r['space_id'])
except Exception: pass" 2>/dev/null || true)
if [ -z "$AGENT_IDS" ]; then echo "  (no agent registry found — nothing to remove)"; fi
for sid in $AGENT_IDS; do
  act "delete Genie Agent $sid" "databricks api delete /api/2.0/genie/spaces/$sid $PROFILE_FLAG"
done

# ---------------------------------------------------------------- 2. Subdomains
banner "2. Subdomains under the shared '$PARENT_TAG' domain (the parent is NOT touched)"
DOMAINS_JSON=$(api get "/api/2.0/domains?page_size=1000")
for tag in "${SUBDOMAINS[@]}"; do
  did=$(echo "$DOMAINS_JSON" | python3 -c "
import sys,json
tag='''$tag'''
try:
  for d in json.load(sys.stdin).get('domains',[]):
    if d.get('tag_key')==tag: print(d['domain_id']); break
except Exception: pass" 2>/dev/null || true)
  if [ -n "$did" ]; then
    act "delete subdomain '$tag' ($did)" "databricks api delete /api/2.0/domains/$did $PROFILE_FLAG"
  else
    echo "  '$tag' — not present"
  fi
done
echo "  NOTE: the parent '$PARENT_TAG' domain is deliberately left in place (ADR-0008)."

# ---------------------------------------------------------------- 3. Tag policies
banner "3. Governed tag policies (only ours — delete AFTER the subdomains that use them)"
for tag in "${SUBDOMAINS[@]}"; do
  act "delete tag policy '$tag'" "databricks tag-policies delete-tag-policy '$tag' $PROFILE_FLAG"
done

# ---------------------------------------------------------------- 4. Our objects in the schema
banner "4. Objects this demo created inside ${CATALOG}.${SCHEMA} (the schema is left in place)"
if $KEEP_DATA; then
  echo "  --keep-data set: leaving the tables, views, functions and volume in place."
else
  # Views (incl. metric views) before tables, so nothing is dropped out from under a dependent view.
  OBJECTS=$(q "SELECT table_name, table_type FROM system.information_schema.tables WHERE table_catalog = '${CATALOG}' AND table_schema = '${SCHEMA}'" \
    | OWN_PREFIXES="$OWN_PREFIXES" OWN_EXACT="$OWN_EXACT" python3 -c "
import sys, os, json
prefixes = os.environ['OWN_PREFIXES'].split()
exact = set(os.environ['OWN_EXACT'].split())
try:
    rows = json.load(sys.stdin)
except Exception:
    rows = []
own = [r for r in rows if r['table_name'] in exact or any(r['table_name'].startswith(p) for p in prefixes)]
is_view = lambda r: 'VIEW' in (r.get('table_type') or '').upper()
for r in sorted(own, key=lambda r: (not is_view(r), r['table_name'])):
    print(('VIEW' if is_view(r) else 'TABLE'), r['table_name'])
" 2>/dev/null || true)
  if [ -z "$OBJECTS" ]; then echo "  (no demo tables or views found)"; fi
  while read -r kind name; do
    [ -z "${name:-}" ] && continue
    act "drop $(echo "$kind" | tr 'A-Z' 'a-z') ${FQ}.${name}" "$(sql_cmd "DROP $kind IF EXISTS ${FQ}.${name}")"
  done <<< "$OBJECTS"
  for fn in $OWN_FUNCTIONS; do
    act "drop function ${FQ}.${fn}" "$(sql_cmd "DROP FUNCTION IF EXISTS ${FQ}.${fn}")"
  done
  act "drop volume ${FQ}.${VOLUME_NAME}" "$(sql_cmd "DROP VOLUME IF EXISTS ${FQ}.${VOLUME_NAME}")"
fi

# ---------------------------------------------------------------- 5. App
banner "5. Databricks App"
echo "  Also removed by \`databricks bundle destroy\` when deployed from the bundle (resources/app.yml)."
act "delete app '${APP_NAME}'" "databricks apps delete '${APP_NAME}' $PROFILE_FLAG"

if $APPLY; then banner "Done (applied)"; else banner "Done (dry run)"; fi
echo "The job and the dashboard are bundle resources: run \`databricks bundle destroy\` to remove them."
if ! $APPLY; then echo "This was a DRY RUN. Re-run with --apply to actually delete."; fi
