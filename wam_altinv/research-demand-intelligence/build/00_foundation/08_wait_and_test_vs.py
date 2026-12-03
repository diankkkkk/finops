#!/usr/bin/env python3
"""Poll the VS index until ready, then run a sample retrieval with citations.

A freshly-provisioned Vector Search endpoint can take 10-20+ minutes before its
delta-sync index finishes its initial sync, so we wait patiently and never fail
the build on the sample query (the index keeps warming in the background)."""
import time, os
from databricks.sdk import WorkspaceClient

PROFILE = os.environ.get("APP_PROFILE", "DEFAULT")
CATALOG = os.environ.get("APP_CATALOG", "ray_serverless_catalog")
SCHEMA = os.environ.get("APP_SCHEMA", "research_demand_intelligence")
INDEX = f"{CATALOG}.{SCHEMA}.filing_chunks_vs_index"
w = WorkspaceClient(profile=PROFILE)

deadline = time.time() + 60 * 30   # up to 30 min for a brand-new endpoint's first sync
last = None
ready = False
while time.time() < deadline:
    st = w.vector_search_indexes.get_index(INDEX).status
    ready = bool(getattr(st, "ready", False))
    rowcnt = getattr(st, "indexed_row_count", None)
    msg = f"ready={ready} indexed_rows={rowcnt} msg={getattr(st,'message','')}"
    if msg != last:
        print(msg); last = msg
    if ready:
        break
    time.sleep(20)

if not ready:
    print("Index not ready within the wait window — it will keep syncing in the "
          "background; downstream VS-dependent steps may need a re-run.")

print("\n--- sample query: covenant / leverage ---")
try:
    res = w.vector_search_indexes.query_index(
        index_name=INDEX,
        columns=["ticker", "doc_title", "paragraph_idx", "content"],
        query_text="total debt to EBITDA leverage covenant and available borrowing capacity",
        num_results=3,
    )
    for row in (res.result.data_array or []):
        tk, title, pidx, content = row[0], row[1], row[2], row[3]
        print(f"\n[{tk}] {title} ¶{pidx}\n  {content[:240]}...")
except Exception as e:  # noqa: BLE001 — non-fatal: index may still be warming
    print("sample query skipped (index still warming up):", type(e).__name__, str(e)[:120])
