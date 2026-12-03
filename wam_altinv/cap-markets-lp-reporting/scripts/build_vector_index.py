#!/usr/bin/env python3
"""
build_vector_index.py -- chunk side letters by clause and build the VS index.

Chunking by CLAUSE (not fixed tokens) is deliberate: the Side Letter Agent needs
to cite "clause 3.2", so retrieval must return a clause, not a window that
straddles two. Each chunk carries account_id so retrieval is scoped per LP --
governance designed in, not bolted on.

  python scripts/build_vector_index.py            # chunk + create/sync index
  python scripts/build_vector_index.py --chunk-only
"""
from __future__ import annotations

import argparse, json, os, re, subprocess, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from config.demo_config import CONFIG  # noqa: E402

PROFILE = os.environ.get("LPR_PROFILE", "DEFAULT")
BATCH = 100


def sql(stmt: str):
    payload = json.dumps({"warehouse_id": CONFIG.warehouse_id, "statement": stmt, "wait_timeout": "50s"})
    out = subprocess.check_output(
        ["databricks", "api", "post", "/api/2.0/sql/statements", "-p", PROFILE, "--json", payload],
        stderr=subprocess.STDOUT, timeout=300).decode()
    d = json.loads(out)
    st = d.get("status", {}).get("state")
    if st != "SUCCEEDED":
        raise RuntimeError(f"{st}: {str(d.get('status', {}).get('error', ''))[:300]}")
    return d.get("result", {}).get("data_array") or []


CLAUSE_RX = re.compile(r"^(\d+\.\d+)\s+(.*)$")


def chunk_letter(text: str) -> list[tuple[str, str]]:
    """Split into (clause_ref, chunk_text). Numbered clauses become their own chunk;
    the preamble and execution block are kept as labelled chunks so nothing is lost."""
    chunks: list[tuple[str, str]] = []
    cur_ref, cur_lines = "preamble", []
    for line in text.splitlines():
        m = CLAUSE_RX.match(line.strip())
        if m:
            if cur_lines and "".join(cur_lines).strip():
                chunks.append((cur_ref, "\n".join(cur_lines).strip()))
            cur_ref, cur_lines = m.group(1), [line.strip()]
        else:
            if line.strip().startswith("EXECUTED"):
                if cur_lines and "".join(cur_lines).strip():
                    chunks.append((cur_ref, "\n".join(cur_lines).strip()))
                cur_ref, cur_lines = "execution", [line.strip()]
            else:
                cur_lines.append(line.rstrip())
    if cur_lines and "".join(cur_lines).strip():
        chunks.append((cur_ref, "\n".join(cur_lines).strip()))
    return [(r, t) for r, t in chunks if len(t) > 20]


def build_chunks() -> int:
    rows = sql(f"""SELECT s.side_letter_id, s.account_id, s.fund_id, s.investor_id,
                          i.investor_name, s.document_text
                   FROM {CONFIG.table('lp_side_letters')} s
                   JOIN {CONFIG.table('lp_investors')} i USING (investor_id)""")
    out = []
    for slid, acct, fund, inv, name, text in rows:
        for n, (ref, body) in enumerate(chunk_letter(text), 1):
            out.append({
                "chunk_id": f"{slid}-{n:02d}", "side_letter_id": slid, "account_id": acct,
                "fund_id": fund, "investor_id": inv, "investor_name": name,
                "clause_ref": ref, "chunk_text": body,
            })
    fq = CONFIG.table("side_letter_chunks")
    sql(f"DELETE FROM {fq} WHERE true")
    cols = ["chunk_id", "side_letter_id", "account_id", "fund_id", "investor_id",
            "investor_name", "clause_ref", "chunk_text"]
    for i in range(0, len(out), BATCH):
        vals = ",\n".join(
            "(" + ", ".join("'" + str(r[c]).replace("\\", "\\\\").replace("'", "''") + "'" for c in cols) + ")"
            for r in out[i:i + BATCH])
        sql(f"INSERT INTO {fq} ({', '.join(cols)}) VALUES\n{vals}")
    return len(out)


def cli(args: list[str]) -> tuple[bool, str]:
    try:
        return True, subprocess.check_output(["databricks", *args, "-p", PROFILE],
                                             stderr=subprocess.STDOUT, timeout=180).decode()
    except subprocess.CalledProcessError as e:
        return False, e.output.decode()[:400]


def ensure_index() -> str:
    """Create the Delta Sync index if absent. The CLI takes the whole request body
    via --json (the named --delta-sync-index-spec flag does not exist)."""
    name = CONFIG.fq_vs_index
    ok, _ = cli(["vector-search-indexes", "get-index", name])
    if ok:
        return f"exists: {name}"
    body = {
        "name": name,
        "endpoint_name": CONFIG.vs_endpoint,
        "primary_key": "chunk_id",
        "index_type": "DELTA_SYNC",
        "delta_sync_index_spec": {
            "source_table": CONFIG.table("side_letter_chunks"),
            "pipeline_type": "TRIGGERED",
            "embedding_source_columns": [{
                "name": "chunk_text",
                "embedding_model_endpoint_name": CONFIG.embedding_model,
            }],
        },
    }
    # --json carries every field; positional args are not allowed alongside it.
    ok, out = cli(["vector-search-indexes", "create-index", "--json", json.dumps(body)])
    return f"created: {name}" if ok else f"FAILED: {out[:400]}"


def sync_index() -> str:
    ok, out = cli(["vector-search-indexes", "sync-index", CONFIG.fq_vs_index])
    return "sync triggered" if ok else f"sync failed: {out[:200]}"


def index_state() -> str:
    ok, out = cli(["vector-search-indexes", "get-index", CONFIG.fq_vs_index, "-o", "json"])
    if not ok:
        return "absent"
    try:
        d = json.loads(out)
        st = d.get("status", {}) or {}
        return (f"ready={st.get('ready')} "
                f"indexed={st.get('indexed_row_count')} "
                f"msg={str(st.get('detailed_state') or st.get('message') or '')[:60]}")
    except Exception:
        return "unparseable"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunk-only", action="store_true")
    args = ap.parse_args()
    print(f"build_vector_index.py  endpoint={CONFIG.vs_endpoint}  model={CONFIG.embedding_model}\n")
    n = build_chunks()
    print(f"  chunked {n} clause-level chunks from side letters")
    if args.chunk_only:
        return 0
    print(f"  index: {ensure_index()}")
    print(f"  {sync_index()}")
    print(f"  state: {index_state()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
