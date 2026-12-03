#!/usr/bin/env bash
# Create a Multi-Agent Supervisor for the isolated instance and attach the KA
# endpoint + Genie space as tools, then discover its serving endpoint name.
# Idempotent: reuses an existing supervisor with the same display name.
# Captures MAS_ENDPOINT_NAME back into the config.
#
# SPIKE STATUS (2026-08-19):
#   Profile 'russh-new-builder' is absent on this machine — live SPIKE was SKIPPED.
#   Error: "has no russh-new-builder profile configured"
#
# CLI SHAPES — confirmed via `databricks supervisor-agents --help` (no auth needed):
#   CONFIRMED: `supervisor-agents` group exists in this CLI version.
#   CONFIRMED: create-supervisor-agent DISPLAY_NAME [--description] [--instructions] [--json]
#   CONFIRMED: create-tool PARENT TOOL_ID TOOL_TYPE [--json]
#              PARENT format: supervisor-agents/{supervisor_agent_id}
#   CONFIRMED: list-supervisor-agents (returns list, no required args)
#   CONFIRMED: get-supervisor-agent NAME  (NAME = supervisor-agents/{id})
#   CONFIRMED: list-tools PARENT  (PARENT = supervisor-agents/{id})
#
# JSON BODY SHAPES — CONFIRMED via live `supervisor-agents list-tools` probe
#   (workspace 7405607000539014, 2026-08-20) against the existing gs-awm-mas agent:
#   KA tool:    {"knowledge_assistant":{"serving_endpoint_name":"<ka-*-endpoint>","knowledge_assistant_id":"<uuid>"}}
#   Genie tool: {"genie_space":{"id":"<space_id>"}}
#   (The earlier ASSUMED shapes endpoint_name / space_id were WRONG.)
#
# MAS ENDPOINT DISCOVERY — CONFIRMED:
#   list-supervisor-agents / get-supervisor-agent expose 'endpoint_name' (format
#   mas-<hex>-endpoint). Primary read is 'endpoint_name'; serving-endpoints scan
#   remains a fallback.
#
# Usage: bash scripts/provision_mas.sh --config <deploy.config>
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/scripts/lib/config.sh"
CONFIG=""; while [ $# -gt 0 ]; do case "$1" in --config) CONFIG="$2"; shift 2;; *) shift;; esac; done
[ -n "$CONFIG" ] || { echo "ERROR: --config required"; exit 2; }
load_config "$CONFIG"
require_vars DATABRICKS_PROFILE MAS_NAME KA_NAME GENIE_SPACE_ID || exit 1

# Resolve the KA serving endpoint + id by display name (both feed the tool spec).
ka_info=$(dbx knowledge-assistants list-knowledge-assistants -o json 2>/dev/null | python3 -c "
import sys,json
raw=sys.stdin.read().strip(); d=json.loads(raw) if raw else []
items=d.get('knowledge_assistants',[]) if isinstance(d,dict) else d
k=next((k for k in items if isinstance(k,dict) and k.get('display_name')=='$KA_NAME'),None)
print((k.get('endpoint_name','')+'|'+(k.get('id') or k.get('knowledge_assistant_id') or '')) if k else '')")
ka_ep="${ka_info%%|*}"; ka_id="${ka_info##*|}"
[ -n "$ka_ep" ] || { echo "ERROR: KA endpoint for '$KA_NAME' not found (run the \`vska\` deploy step / provision_knowledge_assistant.sh first)"; exit 1; }

# Idempotent: reuse existing supervisor with this display name.
agent=$(dbx supervisor-agents list-supervisor-agents -o json 2>/dev/null | python3 -c "
import sys,json
raw=sys.stdin.read().strip(); d=json.loads(raw) if raw else []
items=d.get('supervisor_agents',[]) if isinstance(d,dict) else d
print(next((a.get('name','') for a in items if isinstance(a,dict) and a.get('display_name')=='$MAS_NAME'),''))" 2>/dev/null || true)
if [ -z "$agent" ]; then
  echo "== creating supervisor agent: $MAS_NAME =="
  agent=$(dbx supervisor-agents create-supervisor-agent "$MAS_NAME" \
    --description "Wealth Advisor relationship-intelligence supervisor" \
    --instructions "Route trust/estate and document questions to the Knowledge Assistant; route structured data questions to the Genie space. Always cite sources." \
    -o json | python3 -c "import sys,json;print(json.load(sys.stdin).get('name',''))")
fi
[ -n "$agent" ] || { echo "ERROR: could not resolve supervisor agent resource name"; exit 1; }
echo "   supervisor: $agent"

# Attach tools. create-tool with --json takes ONLY positional PARENT + TOOL_ID;
# tool_type must live INSIDE the JSON body (confirmed live: "when --json flag is
# specified, provide only PARENT, TOOL_ID ... Provide 'tool_type' in your JSON").
# Spec sub-shapes confirmed via list-tools probe:
#   knowledge_assistant:{serving_endpoint_name, knowledge_assistant_id}; genie_space:{id}.
# Tolerate 'already exists', but surface any OTHER failure loudly.
attach_tool() {
  local tool_id="$1" tool_type="$2" json="$3" out
  if out=$(dbx supervisor-agents create-tool "$agent" "$tool_id" --json "$json" 2>&1); then
    echo "   attached $tool_type ($tool_id)"
  elif echo "$out" | grep -qiE 'already exists|ALREADY_EXISTS'; then
    echo "   $tool_type already attached ($tool_id)"
  else
    echo "ERROR attaching $tool_type ($tool_id): $out"; return 1
  fi
}
attach_tool ka_source knowledge_assistant \
  "{\"tool_type\":\"knowledge_assistant\",\"knowledge_assistant\":{\"serving_endpoint_name\":\"$ka_ep\",\"knowledge_assistant_id\":\"$ka_id\"}}" || exit 1
attach_tool genie_data genie_space \
  "{\"tool_type\":\"genie_space\",\"genie_space\":{\"id\":\"$GENIE_SPACE_ID\"}}" || exit 1

# Discover the serving endpoint name (ASSUMED field names — verify via live SPIKE).
mas_ep=$(dbx supervisor-agents get-supervisor-agent "$agent" -o json 2>/dev/null | python3 -c "
import sys,json
d=json.load(sys.stdin); print(d.get('endpoint_name') or d.get('serving_endpoint_name') or '')" 2>/dev/null || true)
if [ -z "$mas_ep" ]; then
  mas_ep=$(dbx serving-endpoints list -o json 2>/dev/null | python3 -c "
import sys,json
d=json.load(sys.stdin); eps=d.get('endpoints',d) if isinstance(d,dict) else d
print(next((e.get('name','') for e in eps if isinstance(e,dict) and e.get('name','').startswith('mas-') and e.get('name','').endswith('-endpoint')),''))" 2>/dev/null || true)
fi
[ -n "$mas_ep" ] || { echo "WARN: MAS endpoint not resolved yet (may still be provisioning). Re-run to capture."; exit 1; }
echo "   MAS endpoint: $mas_ep"
set_config_var MAS_ENDPOINT_NAME "$mas_ep"
