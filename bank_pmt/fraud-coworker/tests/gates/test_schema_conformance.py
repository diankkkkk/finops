"""AC-3: the 11 base tables match the upstream DDL pinned in UPSTREAM.json, and E1 to E3 exist
in idm_ext with comments. Run after the create_tables job.
"""
import json
import re

from src.schema import vendor_ddl
from tests.gates.conftest import REPO

DDL = REPO / "src" / "schema" / "ddl"
COLUMN_LINE = re.compile(r"^\s+`(\w+)`\s+([A-Z]+(?:\([0-9, ]+\)|<[^>]+>)?)")
CREATE_LINE = re.compile(r"^CREATE (?:OR REPLACE TABLE|TABLE IF NOT EXISTS) `\$\{catalog\}`\.`(\w+)`\.`(\w+)`")


def ddl_columns(path):
    """{(schema, table): [(column, type)]} from a DDL file, in declared order."""
    out, current = {}, None
    for line in path.read_text().splitlines():
        m = CREATE_LINE.match(line)
        if m:
            current = out.setdefault(m.groups(), [])
        elif line.startswith(")"):
            current = None
        elif current is not None and (c := COLUMN_LINE.match(line)):
            current.append((c.group(1), c.group(2).lower().replace(" ", "")))
    return out


def live_columns(sql, catalog, schemas):
    rows = sql(f"""SELECT table_schema, table_name, column_name, full_data_type FROM `{catalog}`.information_schema.columns
                   WHERE table_schema IN ({', '.join(f"'{s}'" for s in schemas)}) ORDER BY table_schema, table_name, ordinal_position""")
    out = {}
    for r in rows:
        out.setdefault((r["table_schema"], r["table_name"]), []).append(
            (r["column_name"], r["full_data_type"].lower().replace(" ", "")))
    return out


def test_tables_match_pinned_upstream_ddl(sql, catalog):
    upstream = json.loads((DDL / "UPSTREAM.json").read_text())
    assert upstream["sha"] == vendor_ddl.PINNED_SHA

    # The committed files are exactly what vendoring at the pinned SHA produces.
    for schema in vendor_ddl.TABLES:
        expected, _ = vendor_ddl.vendor(schema, vendor_ddl.fetch(schema, upstream["sha"]))
        assert (DDL / f"{schema}.sql").read_text() == expected, f"{schema}.sql drifted from upstream at {upstream['sha']}"

    declared = {}
    for schema in vendor_ddl.TABLES:
        declared.update(ddl_columns(DDL / f"{schema}.sql"))
    assert sorted(declared) == sorted((s, t) for s, ts in upstream["tables"].items() for t in ts)
    assert len(declared) == 11

    live = live_columns(sql, catalog, list(vendor_ddl.TABLES))
    for key, cols in declared.items():
        assert key in live, f"{key} not created"
        assert live[key] == cols, f"{key}: live columns differ from pinned DDL"

    ext = ddl_columns(DDL / "idm_ext.sql")
    assert sorted(t for _, t in ext) == ["auth_ground_truth", "authorization_ext", "score_event_ext"]
    live_ext = live_columns(sql, catalog, ["idm_ext"])
    comments = {r["table_name"]: r["comment"] or "" for r in sql(
        f"SELECT table_name, comment FROM `{catalog}`.information_schema.tables WHERE table_schema = 'idm_ext'")}
    for key, cols in ext.items():
        assert live_ext.get(key) == cols, f"{key} missing or differs"
        assert "Gap:" in comments[key[1]] and "routed upstream" in comments[key[1]], f"{key} comment"
