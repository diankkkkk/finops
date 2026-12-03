#!/usr/bin/env bash
# Upload the synthetic source documents to the UC Volume.
#
# The Lakeflow ingestion pipeline (resources/ingestion_pipeline.yml) reads from
# these volume paths via Auto Loader. Re-runnable: --overwrite replaces files.
# Source of truth is resources/demo_snapshot/volume_files/source_docs.
#
# Usage: bash scripts/upload_docs.sh --config <deploy.config>
set -euo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/scripts/lib/config.sh"
CONFIG=""; while [ $# -gt 0 ]; do case "$1" in --config) CONFIG="$2"; shift 2;; *) shift;; esac; done
[ -n "$CONFIG" ] || { echo "ERROR: --config required"; exit 2; }
load_config "$CONFIG"; require_vars DATABRICKS_PROFILE VOLUME_PATH || exit 1
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VOL="dbfs:$VOLUME_PATH/source_docs"
SRC="$ROOT/resources/demo_snapshot/volume_files/source_docs"
if [ ! -d "$SRC" ] || [ -z "$(find "$SRC" -type f 2>/dev/null)" ]; then
  SRC="$ROOT/data/source_docs"   # snapshot empty -> upload the committed source docs
fi

n_files=$(find "$SRC" -type f | wc -l | tr -d ' ')
echo "Uploading $n_files files from $SRC -> $VOL ..."

dbx fs cp --recursive --overwrite "$SRC" "$VOL"

echo "Done. Verify with:"
echo "  databricks fs ls $VOL --profile $DATABRICKS_PROFILE"
