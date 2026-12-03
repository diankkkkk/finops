#!/usr/bin/env python3
"""
Phase 1 / M0.4 + US-C1 -- chunk the RAG corpus by clause and load it, then create
a Vector Search endpoint and indexes.

Clause-level chunking matters here: the demo's credibility rests on citing an
exact clause (EOW 2.1, THF 2.3, VUL 5.3), so each chunk is one clause with its
identifier preserved rather than a fixed-size window.

Usage:
    python3 scripts/02_deploy_rag.py
"""

import os
import re
import sys
import time

from db import schema_fqn, tfqn
from db import (CATALOG, SCHEMA_PREFIX as SP, api, cli, esc, insert_rows, ok,
                sql, step, warn)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORDINGS = os.path.join(ROOT, "data", "policy_wordings")
PLAYBOOKS = os.path.join(ROOT, "data", "claims_playbooks")

VS_ENDPOINT = os.environ.get("VS_ENDPOINT", "callcentre-vs")
DOC_INDEX = f"{tfqn('rag', 'policy_documents_index')}"
PROD_INDEX = f"{tfqn('rag', 'product_catalog_index')}"
EMBED_MODEL = os.environ.get("EMBED_MODEL", "databricks-gte-large-en")

# Clause identifiers look like "EOW 1.2", "THF 6.4", "VUL 5.3", "FRD 3.1",
# "STM 1.1" -- a 3-letter section code plus a dotted number.
CLAUSE_RE = re.compile(r"^\*\*([A-Z]{3}\s+\d+(?:\.\d+)*)\*\*\s*$", re.M)
HEADING_RE = re.compile(r"^###\s+([A-Z]{3}\s+\d+)\s*[—-]\s*(.+?)\s*$", re.M)


def chunk_document(path, doc_type):
    """Split a policy document into clause-level chunks."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()

    title_match = re.search(r"^#\s+(.+?)$", text, re.M)
    subtitle_match = re.search(r"^##\s+(.+?)$", text, re.M)
    doc_title = title_match.group(1).strip() if title_match else os.path.basename(path)
    if subtitle_match:
        doc_title += " — " + subtitle_match.group(1).strip()

    rel_path = os.path.relpath(path, os.path.join(ROOT, "data"))

    # Map section codes to their heading text, for context on each chunk.
    section_titles = {}
    for m in HEADING_RE.finditer(text):
        section_titles[m.group(1)] = m.group(2)

    chunks = []
    matches = list(CLAUSE_RE.finditer(text))
    for idx, m in enumerate(matches):
        clause_id = m.group(1).strip()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[start:end].strip()

        # Trim a trailing markdown heading that belongs to the next section.
        body = re.split(r"\n#{2,3}\s+", body)[0].strip()
        if not body:
            continue

        section_code = clause_id.split()[0] + " " + clause_id.split()[1].split(".")[0]
        clause_title = section_titles.get(section_code, "")

        # Embed the clause id and doc title into the text so retrieval can match
        # on "what is trace and access" as well as on "EOW 2.1".
        content = f"[{clause_id}] {doc_title}"
        if clause_title:
            content += f" — {clause_title}"
        content += f"\n\n{body}"

        chunks.append({
            "doc_id": f"{os.path.splitext(os.path.basename(path))[0]}::{clause_id.replace(' ', '_')}",
            "doc_path": rel_path,
            "doc_title": doc_title,
            "clause_id": clause_id,
            "clause_title": clause_title,
            "content": content,
            "doc_type": doc_type,
        })
    return chunks


def load_corpus():
    step("Chunking RAG corpus by clause")
    chunks = []
    for folder, doc_type in [(WORDINGS, "policy_wording"), (PLAYBOOKS, "claims_playbook")]:
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".md"):
                continue
            got = chunk_document(os.path.join(folder, name), doc_type)
            print(f"    {name:<42} {len(got):>3} clauses")
            chunks.extend(got)

    if not chunks:
        raise RuntimeError("no clauses extracted -- check CLAUSE_RE against the corpus")

    step(f"Loading {len(chunks)} clauses into {tfqn('rag', 'policy_documents')}")
    sql(f"DELETE FROM {tfqn('rag', 'policy_documents')}")
    cols = ["doc_id", "doc_path", "doc_title", "clause_id", "clause_title",
            "content", "doc_type"]
    insert_rows(f"{tfqn('rag', 'policy_documents')}", cols, chunks,
                batch_size=25, label="clauses")

    # Spot-check the clauses the scripts actually depend on.
    step("Verifying script-critical clauses are present")
    required = ["EOW 1.2", "EOW 2.1", "EOW 4.2", "EOW 5.2", "STM 1.3", "STM 2.2",
                "STM 1.4", "THF 2.3", "THF 3.2", "THF 6.2", "THF 7.1",
                "VUL 5.3", "VUL 6.1", "FRD 3.1"]
    rows = sql(f"SELECT clause_id FROM {tfqn('rag', 'policy_documents')}")
    present = {r[0] for r in rows}
    missing = [c for c in required if c not in present]
    for c in required:
        print(f"    {'OK ' if c in present else '!! '} {c}")
    if missing:
        warn(f"missing clauses: {missing}")
    return len(chunks), missing


def enable_cdf():
    """Vector Search delta-sync indexes require Change Data Feed."""
    step("Enabling Change Data Feed on source tables")
    for name in ["policy_documents", "product_catalog"]:
        sql(f"ALTER TABLE {tfqn('rag', name)} "
            f"SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")
        ok(f"rag.{name}")


def ensure_vs_endpoint():
    step(f"Vector Search endpoint: {VS_ENDPOINT}")
    try:
        res = api("GET", f"/api/2.0/vector-search/endpoints/{VS_ENDPOINT}")
        state = res.get("endpoint_status", {}).get("state", "?")
        ok(f"exists, state={state}")
        return state
    except Exception:
        pass

    try:
        api("POST", "/api/2.0/vector-search/endpoints", {
            "name": VS_ENDPOINT,
            "endpoint_type": "STANDARD",
        })
        ok("creation requested")
    except Exception as exc:
        warn(f"create failed: {str(exc)[:200]}")
        return None

    # Provisioning takes a few minutes.
    for attempt in range(40):
        time.sleep(15)
        try:
            res = api("GET", f"/api/2.0/vector-search/endpoints/{VS_ENDPOINT}")
            state = res.get("endpoint_status", {}).get("state", "?")
            print(f"    [{attempt + 1}] state={state}", flush=True)
            if state == "ONLINE":
                ok("endpoint ONLINE")
                return state
            if state in ("OFFLINE", "FAILED"):
                warn(f"endpoint {state}")
                return state
        except Exception as exc:
            print(f"    poll error: {str(exc)[:100]}", flush=True)
    warn("endpoint did not reach ONLINE in time")
    return None


def create_index(index_name, source_table, pk, embed_col):
    step(f"Index: {index_name}")
    try:
        res = api("GET", f"/api/2.0/vector-search/indexes/{index_name}")
        ok(f"exists, state={res.get('status', {}).get('detailed_state', '?')}")
        return True
    except Exception:
        pass

    payload = {
        "name": index_name,
        "endpoint_name": VS_ENDPOINT,
        "primary_key": pk,
        "index_type": "DELTA_SYNC",
        "delta_sync_index_spec": {
            "source_table": source_table,
            "pipeline_type": "TRIGGERED",
            "embedding_source_columns": [{
                "name": embed_col,
                "embedding_model_endpoint_name": EMBED_MODEL,
            }],
        },
    }
    try:
        api("POST", "/api/2.0/vector-search/indexes", payload)
        ok("creation requested")
        return True
    except Exception as exc:
        warn(f"create failed: {str(exc)[:250]}")
        return False


def wait_for_index(index_name, minutes=10):
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        try:
            res = api("GET", f"/api/2.0/vector-search/indexes/{index_name}")
            st = res.get("status", {})
            state = st.get("detailed_state", "?")
            ready = st.get("ready", False)
            count = st.get("indexed_row_count", 0)
            print(f"    {index_name.split('.')[-1]}: {state} ready={ready} rows={count}",
                  flush=True)
            if ready:
                return True
            if "FAILED" in str(state).upper():
                return False
        except Exception as exc:
            print(f"    poll error: {str(exc)[:100]}", flush=True)
        time.sleep(20)
    return False


def main():
    print("=" * 64)
    print("DEPLOY: RAG corpus + Vector Search")
    print("=" * 64)

    n, missing = load_corpus()
    enable_cdf()

    state = ensure_vs_endpoint()
    if state != "ONLINE":
        warn("endpoint not ONLINE -- indexes will be created but may lag")

    made_docs = create_index(DOC_INDEX, f"{tfqn('rag', 'policy_documents')}",
                             "doc_id", "content")
    made_prod = create_index(PROD_INDEX, f"{tfqn('rag', 'product_catalog')}",
                             "product_id", "text")

    if made_docs or made_prod:
        step("Waiting for indexes to become ready")
        if made_docs:
            wait_for_index(DOC_INDEX)
        if made_prod:
            wait_for_index(PROD_INDEX)

    print("\n" + "=" * 64)
    print(f"RAG DEPLOYMENT COMPLETE -- {n} clauses indexed")
    if missing:
        print(f"WARNING: missing clauses {missing}")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
