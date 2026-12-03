"""
Build the unified search corpus + its Vector Search index that backs the
topbar's AI search.

One row per searchable entity (companies + research from the seeded UC tables,
products + models from the committed search_corpus_static.json), shaped to the
topbar SearchHit: id, kind, label, subtitle, href, text. The `text` blob (name +
aliases + summary) is the embedded + full-text field.

Pipeline (pure SQL warehouse + fs cp + REST — no Spark cluster):
  1. assemble rows in Python
  2. write JSONL -> upload to the seed volume
  3. CREATE OR REPLACE TABLE <catalog>.<schema>.search_corpus via read_files(json)
  4. enable Change Data Feed
  5. create a DELTA_SYNC index search_corpus_idx (embed `text`, PK `id`) on the
     endpoint, grant the app SP CAN_USE

Idempotent. Reuses the `helix_endpoint` created by vector_search.py.

Usage:
    python bundle/seed/search_corpus.py \
        --profile <profile> --warehouse <warehouse-id> \
        --endpoint helix_endpoint --app-sp <app-sp-client-id>

Env: HELIX_SEED_CATALOG, HELIX_SEED_SCHEMA (required; scripts/setup.sh sets them).

Regenerating search_corpus_static.json (only when PRODUCTS/MODELS change in
src/lib/products.ts / models.ts — the registries are the source of truth):

    node_modules/.bin/tsc src/lib/products.ts src/lib/models.ts \
      --outDir /tmp/reg --module commonjs --target es2020 --skipLibCheck --moduleResolution node
    node -e '
      const {PRODUCTS}=require("/tmp/reg/products.js");
      const {MODELS}=require("/tmp/reg/models.js");
      const rows=[];
      for(const p of PRODUCTS) rows.push({id:"product:"+p.id,kind:"product",primary:p.name,
        subtitle:"Data product · "+((p.domains&&p.domains[0])||"Helix"),href:"/products/"+p.id,
        text:[p.name,p.id,p.table,...(p.domains||[]),...(p.tags||[])].filter(Boolean).join(" ")});
      for(const m of MODELS) rows.push({id:"model:"+m.id,kind:"model",primary:m.name,
        subtitle:"Model · "+m.category,href:"/models/"+m.id,
        text:[m.name,m.id,m.category,...(m.tags||[])].filter(Boolean).join(" ")});
      require("fs").writeFileSync("bundle/seed/search_corpus_static.json",JSON.stringify(rows,null,2));
    '
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

EMBED_MODEL = "databricks-gte-large-en"
STATIC_JSON = Path(__file__).parent / "search_corpus_static.json"


def sql_rows(w: WorkspaceClient, warehouse: str, stmt: str) -> list[list]:
    r = w.statement_execution.execute_statement(warehouse_id=warehouse, statement=stmt, wait_timeout="50s")
    s = r.status.state if r.status else None
    while s in (StatementState.RUNNING, StatementState.PENDING):
        time.sleep(2)
        r = w.statement_execution.get_statement(r.statement_id)
        s = r.status.state if r.status else None
    if s != StatementState.SUCCEEDED:
        raise RuntimeError(r.status.error.message if r.status and r.status.error else f"SQL {s}")
    return (r.result.data_array if r.result else []) or []


def run_sql(w: WorkspaceClient, warehouse: str, stmt: str) -> None:
    sql_rows(w, warehouse, stmt)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", required=True)
    p.add_argument("--warehouse", required=True)
    p.add_argument("--endpoint", default="helix_endpoint")
    p.add_argument("--app-sp", required=True, help="App service principal client id")
    args = p.parse_args()

    catalog = os.environ["HELIX_SEED_CATALOG"]
    schema = os.environ["HELIX_SEED_SCHEMA"]
    fq = f"{catalog}.{schema}.search_corpus"
    index = f"{catalog}.{schema}.search_corpus_idx"
    seed_dir = f"/Volumes/{catalog}/{schema}/seed/search_corpus"
    w = WorkspaceClient(profile=args.profile)

    # ── 1. assemble rows ──────────────────────────────────────────────
    rows: list[dict] = []
    # products + models (committed static)
    for r in json.loads(STATIC_JSON.read_text()):
        rows.append({"id": r["id"], "kind": r["kind"], "label": r["primary"],
                     "subtitle": r["subtitle"], "href": r["href"], "text": r["text"]})
    # companies (mirror search-index.ts: primary=ticker, subtitle="name · sector")
    for ticker, name, sector, sub in sql_rows(
        w, args.warehouse,
        f"SELECT ticker, name, sector, sub_industry FROM {catalog}.{schema}.equity_universe_enriched"
    ):
        rows.append({
            "id": f"company:{ticker}", "kind": "company", "label": ticker,
            "subtitle": f"{name} · {sector}", "href": f"/companies/{ticker}",
            "text": " ".join(str(x) for x in [ticker, name, sector, sub] if x),
        })
    # research (primary=title; fold the summary into text for semantic depth)
    for rid, title, category, pub, summary in sql_rows(
        w, args.warehouse,
        f"SELECT report_id, title, category, CAST(published_at AS STRING), summary "
        f"FROM {catalog}.{schema}.analyst_reports"
    ):
        rows.append({
            "id": f"research:{rid}", "kind": "research", "label": title,
            "subtitle": f"{rid} · {category} · {pub}", "href": f"/research?open={rid}",
            "text": " ".join(str(x) for x in [title, summary, category, rid] if x),
        })
    print(f"[corpus] assembled {len(rows)} rows "
          f"({sum(r['kind']=='company' for r in rows)} company, "
          f"{sum(r['kind']=='research' for r in rows)} research, "
          f"{sum(r['kind']=='product' for r in rows)} product, "
          f"{sum(r['kind']=='model' for r in rows)} model)")

    # ── 2. write JSONL + upload to the seed volume ────────────────────
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
        local = f.name
    run_sql(w, args.warehouse, f"CREATE VOLUME IF NOT EXISTS {catalog}.{schema}.seed")
    # fs cp to a file path won't create the parent dir — make it first.
    subprocess.run(["databricks", "fs", "mkdirs", f"dbfs:{seed_dir}", "--profile", args.profile], check=True)
    subprocess.run(["databricks", "fs", "cp", "--overwrite", local,
                    f"dbfs:{seed_dir}/search_corpus.jsonl", "--profile", args.profile], check=True)

    # ── 3. CTAS (explicitly select the 6 cols → drops read_files' rescue col) ──
    run_sql(w, args.warehouse,
            f"CREATE OR REPLACE TABLE {fq} AS "
            f"SELECT id, kind, label, subtitle, href, text "
            f"FROM read_files('{seed_dir}/search_corpus.jsonl', format => 'json', "
            f"rescuedDataColumn => '_rescued_col')")
    n = sql_rows(w, args.warehouse, f"SELECT COUNT(*) FROM {fq}")[0][0]
    print(f"[corpus] table {fq} = {n} rows")

    # ── 4. CDF (required for DELTA_SYNC) ──────────────────────────────
    run_sql(w, args.warehouse, f"ALTER TABLE {fq} SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")

    # ── 5. index (idempotent) + grant ────────────────────────────────
    try:
        w.api_client.do("POST", "/api/2.0/vector-search/indexes", body={
            "name": index, "endpoint_name": args.endpoint, "primary_key": "id",
            "index_type": "DELTA_SYNC",
            "delta_sync_index_spec": {
                "source_table": fq, "pipeline_type": "TRIGGERED",
                "embedding_source_columns": [
                    {"name": "text", "embedding_model_endpoint_name": EMBED_MODEL}],
            },
        })
        print(f"[corpus] index {index}: created (syncing)")
    except Exception as e:
        print(f"[corpus] index {index}: exists or {str(e)[:90]}")
    ep = w.api_client.do("GET", f"/api/2.0/vector-search/endpoints/{args.endpoint}")
    eid = ep.get("id")
    if eid and args.app_sp:
        w.api_client.do("PATCH", f"/api/2.0/permissions/vector-search-endpoints/{eid}",
                        body={"access_control_list": [
                            {"service_principal_name": args.app_sp, "permission_level": "CAN_USE"}]})
    print("[corpus] done — index will finish syncing in the background")
    return 0


if __name__ == "__main__":
    sys.exit(main())
