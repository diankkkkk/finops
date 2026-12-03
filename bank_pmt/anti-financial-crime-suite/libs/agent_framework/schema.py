"""Physical schema layout resolver — one logical model, two physical layouts.

The suite models data in logical schemas: the core UC schemas ``silver``, ``gold``,
``reference``, ``audit``, ``reporting``, ``governance``, ``agent_ledger``; the demo-only
scene schemas ``investigations_demo`` and ``reporting_demo``; and the Lakebase mirror
``agent_ledger_pg``.

Some workspaces give the demo exactly ONE writable schema and no permission to create more.
``SCHEMA_MODE=single`` folds every logical schema into that one physical schema, turning the
logical schema into a table-name prefix: ``silver.transactions`` becomes
``<DEMO_SCHEMA>.silver_transactions``. The default ``multi`` mode keeps each logical schema as
its own UC schema and changes nothing.

Env contract (fail-loud — no silent defaults for the physical schema):
  SCHEMA_MODE  ``multi`` (default) | ``single``
  DEMO_SCHEMA  the single physical schema; required when SCHEMA_MODE=single
"""
from __future__ import annotations

import os
import re

# Logical schema -> table-name prefix used in single mode. The demo/Lakebase schemas take a
# short prefix; the core UC schemas prefix with their own name so a reader still sees the layer.
PREFIXES = {
    "silver": "silver_",
    "gold": "gold_",
    "reference": "reference_",
    "audit": "audit_",
    "reporting": "reporting_",
    "governance": "governance_",
    "agent_ledger": "agent_ledger_",
    "investigations_demo": "inv_",
    "reporting_demo": "rep_",
    "agent_ledger_pg": "pg_",
}

# The core UC schemas the generated DDL notebooks create and qualify in SQL text. remap_sql only
# rewrites references to these; the demo/Lakebase schemas are resolved through fq() in code.
CORE_SCHEMAS = ("agent_ledger", "audit", "gold", "governance", "reference", "reporting", "silver")


def _src(env):
    return env if env is not None else os.environ


def schema_mode(env=None) -> str:
    return (_src(env).get("SCHEMA_MODE") or "multi").strip() or "multi"


def is_single(env=None) -> bool:
    return schema_mode(env) == "single"


def demo_schema(env=None) -> str:
    """The single physical schema. Fail loud in single mode if it is not set."""
    value = (_src(env).get("DEMO_SCHEMA") or "").strip()
    if is_single(env) and not value:
        raise RuntimeError("SCHEMA_MODE=single requires DEMO_SCHEMA to be set")
    return value


def physical_schema(logical: str, env=None) -> str:
    """The physical UC schema a logical schema lands in."""
    return demo_schema(env) if is_single(env) else logical


def physical_table(logical: str, table: str, env=None) -> str:
    """The physical table name for a logical (schema, table) — prefixed in single mode."""
    if not is_single(env):
        return table
    if logical not in PREFIXES:
        raise KeyError(f"unknown logical schema {logical!r} — add it to PREFIXES")
    return PREFIXES[logical] + table


def fq(catalog: str, logical: str, table: str | None = None, env=None) -> str:
    """Fully-qualified name for a logical (schema[, table]).

    ``fq(cat, "silver", "transactions")`` -> ``cat.silver.transactions`` (multi) or
    ``cat.<DEMO_SCHEMA>.silver_transactions`` (single). ``table=None`` gives the schema.
    """
    ps = physical_schema(logical, env)
    if table is None:
        return f"{catalog}.{ps}"
    return f"{catalog}.{ps}.{physical_table(logical, table, env)}"


def remap_sql(sql: str, catalog: str, env=None) -> str:
    """Rewrite ``catalog.<core_schema>.<table>`` references in a SQL string for single mode.

    For SQL whose ``{catalog}`` placeholder is already substituted (the form the generated DDL
    notebooks run). No-op in multi mode. Matches optionally back-quoted identifiers and rewrites
    to the back-quoted single-schema form. Only the CORE_SCHEMAS are rewritten — a bare
    ``silver.x`` with no catalog prefix (e.g. inside a comment) is left untouched.
    """
    if not is_single(env):
        return sql
    ds = demo_schema(env)
    alt = "|".join(CORE_SCHEMAS)
    pattern = re.compile(rf"`?{re.escape(catalog)}`?\.`?({alt})`?\.`?(\w+)`?")
    return pattern.sub(lambda m: f"`{catalog}`.`{ds}`.`{m.group(1)}_{m.group(2)}`", sql)
