# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = []
# ///
"""Vendor the industry data model DDL at a pinned commit (FR-2a).

Fetches the transaction, cardholder and fraud schema files from
databricks-industry-solutions/databricks-industry-data-models at a pinned SHA, keeps only
the gate 1 tables (their CREATE TABLE blocks, FKs whose both ends are kept, and their
tags), rewrites the upstream catalog to ${catalog}, and writes src/schema/ddl/*.sql plus
UPSTREAM.json. Nothing else in the statements changes, so columns, types, comments and
tags match upstream exactly.

Usage: uv run src/schema/vendor_ddl.py [--sha SHA]
"""
import argparse
import datetime as dt
import json
import re
import urllib.request
from pathlib import Path

REPO = "databricks-industry-solutions/databricks-industry-data-models"
PATH = "data-models/payments_fintech/v1/mvm/schemas"
PINNED_SHA = "ce365f109d3d7050c7000ab2cdaa6f08dd682fb1"
UPSTREAM_CATALOG = "payments_fintech_ecm"
OUT = Path(__file__).parent / "ddl"

TABLES = {
    "transaction": ["payment_txn", "authorization"],
    "cardholder": ["cardholder_profile", "cardholder_account", "pan_record", "segment"],
    "fraud": ["score_event", "fraud_rule", "rule_version", "fraud_case", "alert"],
    "dispute": ["dispute_case"],
}
KEPT = {(s, t) for s, ts in TABLES.items() for t in ts}

TABLE_REF = re.compile(r"`" + UPSTREAM_CATALOG + r"`\.`(\w+)`\.`(\w+)`")


def fetch(schema, sha):
    url = f"https://raw.githubusercontent.com/{REPO}/{sha}/{PATH}/payments_fintech_{schema}_schema_v1_mvm.sql"
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read().decode("utf-8")


def statements(text):
    """Yield (section, statement) pairs. CREATE TABLE blocks span lines; everything else is one line."""
    section, block = None, None
    for line in text.splitlines():
        if line.startswith("-- ========="):
            section = line.strip("-= ").lower()
            continue
        if block is not None:
            block.append(line)
            if line.startswith(")"):
                yield section, "\n".join(block)
                block = None
            continue
        if line.startswith("CREATE OR REPLACE TABLE"):
            block = [line]
        elif line.strip() and not line.startswith("--"):
            yield section, line


def keep(section, stmt):
    refs = TABLE_REF.findall(stmt)
    if section == "database" or stmt.startswith("ALTER SCHEMA"):
        return True
    if section == "foreign keys":
        return bool(refs) and all(r in KEPT for r in refs)
    return bool(refs) and refs[0] in KEPT


def vendor(schema, text):
    kept = [stmt for section, stmt in statements(text) if keep(section, stmt)]
    created = [TABLE_REF.search(s).group(2) for s in kept if s.startswith("CREATE OR REPLACE TABLE")]
    missing = set(TABLES[schema]) - set(created)
    if missing:
        raise SystemExit(f"upstream {schema} at pinned SHA lacks tables {sorted(missing)}: escalate")
    body = "\n".join(kept).replace(f"`{UPSTREAM_CATALOG}`", "`${catalog}`")
    if UPSTREAM_CATALOG in body:
        raise SystemExit(f"unrewritten catalog reference left in {schema}")
    header = f"-- Vendored from {REPO}@{PATH} at the SHA in UPSTREAM.json. Only the catalog is rewritten.\n"
    return header + body + "\n", created


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sha", default=PINNED_SHA)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    tables = {}
    for schema in TABLES:
        sql, created = vendor(schema, fetch(schema, args.sha))
        (OUT / f"{schema}.sql").write_text(sql)
        tables[schema] = created
        print(f"VENDOR {schema}: {len(created)} tables, {sql.count(chr(10))} lines")
    (OUT / "UPSTREAM.json").write_text(json.dumps({
        "repo": REPO, "path": PATH, "sha": args.sha,
        "fetched": dt.date.today().isoformat(), "tables": tables,
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
