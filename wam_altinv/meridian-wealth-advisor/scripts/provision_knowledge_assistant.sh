#!/usr/bin/env bash
# Provision the AWM Advisor Knowledge Assistant (Agent Bricks) over the four
# Vector Search indexes, then attach it as a sub-agent of the MAS supervisor.
#
# Creates:
#   - one Knowledge Assistant  -> emits a ka-xxxxxxxx-endpoint (agent/v1/responses)
#   - four knowledge sources (type=index) over $CATALOG.$SCHEMA.vs_*:
#       vs_signals, vs_sec_filings, vs_earnings_transcripts, vs_trust_docs
#   - syncs all sources
#
# Prereq: the four vs_* indexes must be READY — run provision_vector_search.sh first.
# Re-runnable: skips creation if the KA already exists (looks it up by display name).
#
# Usage: bash scripts/provision_knowledge_assistant.sh --config <deploy.config>
set -uo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/scripts/lib/config.sh"
CONFIG=""; while [ $# -gt 0 ]; do case "$1" in --config) CONFIG="$2"; shift 2;; *) shift;; esac; done
[ -n "$CONFIG" ] || { echo "ERROR: --config required"; exit 2; }
load_config "$CONFIG"; require_vars DATABRICKS_PROFILE KA_NAME CATALOG SCHEMA || exit 1

KA_DESC="Answers advisor questions over AI signals, SEC filings, and earnings-call transcripts for the AWM book."
KA_INSTR="Always cite the source document and fiscal period. If the corpus does not contain an answer, say so rather than guessing. Prefer the most recent filing or transcript for a given company."

# Parse a list response that may be either {"knowledge_assistants":[...]} or a
# bare [...]; print the resource name whose display_name matches KA_NAME.
_find_ka='import sys,json
raw=sys.stdin.read().strip()
d=json.loads(raw) if raw else []
items=d.get("knowledge_assistants",[]) if isinstance(d,dict) else d
print(next((k.get("name","") for k in items if isinstance(k,dict) and k.get("display_name")=="'"$KA_NAME"'"), ""))'

# --- Find existing KA by display name, else create ---
parent=$(dbx knowledge-assistants list-knowledge-assistants -o json 2>/dev/null | python3 -c "$_find_ka")

if [ -z "$parent" ]; then
  echo "== creating Knowledge Assistant: $KA_NAME =="
  parent=$(dbx knowledge-assistants create-knowledge-assistant \
    "$KA_NAME" "$KA_DESC" --instructions "$KA_INSTR" -o json \
    | python3 -c "import sys,json;print(json.load(sys.stdin).get('name',''))")
else
  echo "== reusing existing Knowledge Assistant: $parent =="
fi

if [ -z "$parent" ]; then echo "ERROR: could not resolve KA resource name"; exit 1; fi
echo "   KA resource: $parent"

add_source () {
  local name="$1" desc="$2" index="$3" textcol="$4" uricol="$5"
  echo "== knowledge source: $name ($index) =="
  dbx knowledge-assistants create-knowledge-source \
    "$parent" \
    --json "{\"display_name\":\"$name\",\"description\":\"$desc\",\"source_type\":\"index\",\"index\":{\"index_name\":\"$index\",\"text_col\":\"$textcol\",\"doc_uri_col\":\"$uricol\"}}" 2>&1 \
    | grep -viE 'already exists|RESOURCE_ALREADY_EXISTS|ALREADY_EXISTS|Duplicate names' || true
}

# vs_signals embeds `rationale` and has no doc_uri column -> use signal_id as uri.
add_source "AI Signals" "AI-generated market/credit signals with analyst rationale." "$CATALOG.$SCHEMA.vs_signals" "rationale" "signal_id"
add_source "SEC Filings" "10-K/10-Q/8-K filing chunks." "$CATALOG.$SCHEMA.vs_sec_filings" "chunk_text" "doc_uri"
add_source "Earnings Transcripts" "Earnings-call transcript chunks (prepared remarks + Q&A)." "$CATALOG.$SCHEMA.vs_earnings_transcripts" "chunk_text" "doc_uri"
add_source "Trust & Estate Documents" "Synthetic trust agreements, wills, and beneficiary letters for the wealth book." "$CATALOG.$SCHEMA.vs_trust_docs" "chunk_text" "doc_uri"

echo "== syncing knowledge sources =="
dbx knowledge-assistants sync-knowledge-sources "$parent" 2>&1 | tail -2 || true

echo ""
echo "== KA endpoint (attach this to the MAS supervisor) =="
dbx knowledge-assistants list-knowledge-assistants -o json 2>/dev/null \
  | python3 -c "import sys,json
raw=sys.stdin.read().strip()
d=json.loads(raw) if raw else []
items=d.get('knowledge_assistants',[]) if isinstance(d,dict) else d
for k in items:
    if isinstance(k,dict) and k.get('display_name')=='$KA_NAME':
        print('  name       :', k.get('name'))
        print('  endpoint   :', k.get('endpoint_name'))
        print('  status     :', k.get('status', k.get('state','?')))"
