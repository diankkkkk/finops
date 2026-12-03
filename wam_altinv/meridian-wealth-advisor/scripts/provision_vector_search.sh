#!/usr/bin/env bash
# Provision Vector Search for the AWM Advisor Knowledge Assistant.
#
# Creates one STANDARD endpoint and four Delta Sync indexes (managed
# embeddings, databricks-gte-large-en) over the chunk/signal tables:
#
#   $CATALOG.$SCHEMA.vs_signals             <- gold_unified_signals         (embed: rationale)
#   $CATALOG.$SCHEMA.vs_sec_filings         <- sec_filing_chunks_idx        (embed: chunk_text)
#   $CATALOG.$SCHEMA.vs_earnings_transcripts<- bronze_transcript_chunks_idx (embed: chunk_text)
#   $CATALOG.$SCHEMA.vs_trust_docs          <- trust_doc_chunks_idx         (embed: chunk_text)
#
# The 3 RAG indexes read from *_idx Delta copies materialized from the streaming
# chunk tables (sec_filing_chunks, bronze_transcript_chunks, trust_doc_chunks).
# This makes setup portable on workspaces where AI-Search over Streaming Tables
# is not yet enabled. Re-runnable: CREATE OR REPLACE + ALTER SET NOT NULL are both
# idempotent; create_index calls are no-ops if the resource already exists.
#
# Usage: bash scripts/provision_vector_search.sh --config <deploy.config>
set -uo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/scripts/lib/config.sh"
CONFIG=""; while [ $# -gt 0 ]; do case "$1" in --config) CONFIG="$2"; shift 2;; *) shift;; esac; done
[ -n "$CONFIG" ] || { echo "ERROR: --config required"; exit 2; }
load_config "$CONFIG"; require_vars DATABRICKS_PROFILE VS_ENDPOINT CATALOG SCHEMA SQL_WAREHOUSE_ID || exit 1

run_sql() {
  # NOTE: build the JSON into a local var first. Passing "$(python3 -c "…{…}…")"
  # directly as a command argument trips bash 3.2's nested-quote-in-command-
  # substitution parser (macOS /bin/bash), which brace-expands the dict literal
  # and yields an empty --json. Assignment-first is immune.
  local body
  body="$(python3 -c "import json,sys;print(json.dumps({'warehouse_id':sys.argv[1],'statement':sys.argv[2],'wait_timeout':'50s'}))" "$SQL_WAREHOUSE_ID" "$1")"
  dbx api post /api/2.0/sql/statements --json "$body" \
    | python3 -c "import sys,json;d=json.load(sys.stdin);st=d.get('status',{}).get('state','?');print(st);sys.exit(0 if st=='SUCCEEDED' else 1)"
}

EMB="databricks-gte-large-en"

echo "== 1. Vector Search endpoint: $VS_ENDPOINT =="
dbx vector-search-endpoints create-endpoint "$VS_ENDPOINT" STANDARD 2>&1 \
  | grep -viE 'already exists|RESOURCE_ALREADY_EXISTS' || true
echo "   waiting for endpoint ONLINE (polling get-endpoint)..."
for i in $(seq 1 60); do
  state=$(dbx vector-search-endpoints get-endpoint "$VS_ENDPOINT" -o json 2>/dev/null \
    | python3 -c "import sys,json;print(json.load(sys.stdin).get('endpoint_status',{}).get('state','?'))" 2>/dev/null || echo '?')
  echo "   [$i] state=$state"
  [ "$state" = "ONLINE" ] && break
  sleep 15
done

create_index () {
  local index="$1" source="$2" pk="$3" textcol="$4"
  echo "== index: $index (pk=$pk, embed=$textcol) =="
  dbx vector-search-indexes create-index \
    --json "{\"name\":\"$index\",\"endpoint_name\":\"$VS_ENDPOINT\",\"primary_key\":\"$pk\",\"index_type\":\"DELTA_SYNC\",\"delta_sync_index_spec\":{\"source_table\":\"$source\",\"pipeline_type\":\"TRIGGERED\",\"embedding_source_columns\":[{\"name\":\"$textcol\",\"embedding_model_endpoint_name\":\"$EMB\"}]}}" 2>&1 \
    | grep -viE 'already exists|RESOURCE_ALREADY_EXISTS' || true
}

echo "== 2. Materialize streaming chunk tables into Delta copies =="

echo "== materialize sec_filing_chunks_idx =="
run_sql "CREATE OR REPLACE TABLE $CATALOG.$SCHEMA.sec_filing_chunks_idx TBLPROPERTIES ('delta.enableChangeDataFeed'='true') AS SELECT * FROM $CATALOG.$SCHEMA.sec_filing_chunks"
run_sql "ALTER TABLE $CATALOG.$SCHEMA.sec_filing_chunks_idx ALTER COLUMN chunk_id SET NOT NULL"

echo "== materialize bronze_transcript_chunks_idx =="
run_sql "CREATE OR REPLACE TABLE $CATALOG.$SCHEMA.bronze_transcript_chunks_idx TBLPROPERTIES ('delta.enableChangeDataFeed'='true') AS SELECT * FROM $CATALOG.$SCHEMA.bronze_transcript_chunks"
run_sql "ALTER TABLE $CATALOG.$SCHEMA.bronze_transcript_chunks_idx ALTER COLUMN chunk_id SET NOT NULL"

echo "== materialize trust_doc_chunks_idx =="
run_sql "CREATE OR REPLACE TABLE $CATALOG.$SCHEMA.trust_doc_chunks_idx TBLPROPERTIES ('delta.enableChangeDataFeed'='true') AS SELECT * FROM $CATALOG.$SCHEMA.trust_doc_chunks"
run_sql "ALTER TABLE $CATALOG.$SCHEMA.trust_doc_chunks_idx ALTER COLUMN chunk_id SET NOT NULL"

echo "== 3. Create Vector Search indexes =="
create_index "$CATALOG.$SCHEMA.vs_signals"              "$CATALOG.$SCHEMA.gold_unified_signals"             "signal_id" "rationale"
create_index "$CATALOG.$SCHEMA.vs_sec_filings"          "$CATALOG.$SCHEMA.sec_filing_chunks_idx"            "chunk_id"  "chunk_text"
create_index "$CATALOG.$SCHEMA.vs_earnings_transcripts" "$CATALOG.$SCHEMA.bronze_transcript_chunks_idx"     "chunk_id"  "chunk_text"
create_index "$CATALOG.$SCHEMA.vs_trust_docs"           "$CATALOG.$SCHEMA.trust_doc_chunks_idx"             "chunk_id"  "chunk_text"

echo "== triggering sync on all four =="
for idx in "$CATALOG.$SCHEMA.vs_signals" "$CATALOG.$SCHEMA.vs_sec_filings" "$CATALOG.$SCHEMA.vs_earnings_transcripts" "$CATALOG.$SCHEMA.vs_trust_docs"; do
  dbx vector-search-indexes sync-index "$idx" 2>&1 | tail -1 || true
done

echo "Done. Check readiness with:"
echo "  databricks vector-search-indexes get-index $CATALOG.$SCHEMA.vs_sec_filings --profile $DATABRICKS_PROFILE"
