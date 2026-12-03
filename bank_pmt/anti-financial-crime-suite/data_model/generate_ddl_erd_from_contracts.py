#!/usr/bin/env python3
"""Generate the SHIPPABLE, bank-facing contract artifacts from the contract YAMLs.

Source of truth: data_model/contracts/*.yaml. This script emits:
  - data_model/ddl/NN_<domain>.py         per-domain DDL notebooks (table-per-cell + reconcile)
    + 98_constraints.py + 99_views.py     FK constraints + current-state/handshake views
  - data_model/erd/erd.html               self-contained ERD review page (PK/FK, enums, kinds)

These are the schema artifacts a deploying bank runs. The (internal-only) synthetic-seed notebooks
are generated separately by internal/synthetic_data/tools/generate_seed.py. All are GENERATED —
never hand-edit them. Change the contract and re-run:
  python3 data_model/generate_ddl_erd_from_contracts.py
"""
from __future__ import annotations

import html
import inspect
import re
import sys
import types
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ROOT / "data_model" / "contracts"
DDL_OUT = ROOT / "data_model" / "ddl"
ERD_OUT = ROOT / "data_model" / "erd" / "erd.html"

KIND_LABELS = {
    "state": ("STATE", "mutable, single writer"),
    "event": ("EVENT", "append-only, never UPDATE"),
    "scd2": ("SCD2", "versioned history; every change closes the version and inserts a new one; join via the _current view"),
    "reference": ("REFERENCE", "static reference data"),
    "reference_effective": ("REFERENCE · EFFECTIVE-DATED", "append-only versions, effective_from/to"),
}

DOMAIN_COLORS = {
    "customers": "#1565C0", "screening": "#2E7D32",
    "transactions": "#6A1B9A", "cases": "#C62828", "audit": "#37474F",
    "reference": "#E65100", "reporting": "#4E342E", "agent_ledger": "#455A64",
    "governance": "#5D4037",
}


def load_contracts(contracts_dir: Path = CONTRACTS) -> list[dict]:
    contracts = []
    for path in sorted(contracts_dir.glob("*.yaml")):
        with open(path) as f:
            c = yaml.safe_load(f)
        c["_file"] = path.name
        c["_order"] = path.name.split("_")[0]
        contracts.append(c)
    if not contracts:
        sys.exit(f"FATAL: no contracts found in {contracts_dir}")
    return contracts


def all_tables(contracts: list[dict]) -> dict[str, dict]:
    """table_name -> {domain, schema, meta} across all contracts; fail loud on dupes."""
    tables = {}
    for c in contracts:
        for tname, meta in c["tables"].items():
            if tname in tables:
                sys.exit(f"FATAL: duplicate table {tname} in {c['_file']}")
            meta["_schema_default"] = c["schema"]   # so table_ddl can resolve the schema
            tables[tname] = {"domain": c["domain"], "schema": meta.get("schema", c["schema"]), "meta": meta}
    return tables


# Columns that signal an AUTOMATED result (what the machine found) vs. a HUMAN disposition
# (what a person decided about it). The two must never sit on the same table — see the two
# modeling invariants in CLAUDE.md ("choose the shape"). A machine result and its review are
# different events by different writers; recording the review on the result row means UPDATE,
# which destroys the as-found record AMLR requires. The dedicated decision table (its own PK,
# an FK back to the result) legitimately carries the human columns — that is not a co-occurrence.
MACHINE_OUTPUT_COLUMNS = {
    "match_score", "match_status", "match_method", "matched_name", "screening_verdict",
    "model_score", "risk_score", "auto_cleared",
    # BWRA firm-level machine scores (governance.bwra_assessments) — the computed exposure snapshot.
    # These make invariant A fire if a future edit fuses the computed snapshot with the authored
    # publication (which carries published_by, below). customer_risk_profiles overloads the single
    # `risk_score` name for its one machine score; BWRA has three distinct scores that cannot share it.
    "overall_inherent_risk_score", "overall_controls_quality", "overall_residual",
}
HUMAN_DISPOSITION_COLUMNS = {
    "reviewed_by", "review_decision", "review_date", "review_notes", "whitelist_justification",
    "cleared_by", "approved_by", "disposition_outcome",
    # BWRA MLRO sign-off (governance.bwra_publications) — the human ratification of a computed
    # snapshot. Backward-compat verified: the three reference_effective tables already carrying
    # published_by (risk_factor_versions, controls_quality, policies) hold NO machine-output column,
    # so invariant A does not retro-fire on them.
    "published_by",
}
# Mutation / effective-dating columns that only belong on a versioned surface. A plain
# `reference` table carrying these means it mutates in place — a past decision can no longer be
# tied to the list/config version that produced it. Effective-dated data uses kind
# reference_effective (which has effective_from/effective_to by design), never a mutated row.
MUTATION_COLUMNS = {"is_active", "is_current", "updated_at", "deleted_at", "effective_from", "effective_to"}

# Allowed `writer:` tokens — who populates a table (see CLAUDE.md). `integration` = the deploying
# institution's source feeds; `platform` = accelerator-shipped calibrated methodology; the rest are
# the accelerator's own operational modules. A table may declare a LIST of writers when it is
# genuinely populated by more than one module through a shared write path (e.g. alerts, raised by
# screening/monitoring/kyc via one create-alert routine).
ALLOWED_WRITERS = {
    "integration", "platform",
    "kyc", "screening", "monitoring", "investigations", "reporting", "risk_engine", "agent_ledger",
}


def writer_display(writer) -> str:
    """Render a writer (a single token or a list of tokens) to a display string."""
    if isinstance(writer, (list, tuple)):
        return ", ".join(writer)
    return str(writer)


# A DECIMAL column whose name contains one of these is money and needs a currency column beside it
# (rule 10). Ratios/scores/weights/percentages are DECIMAL too but are NOT money — excluded by name.
MONEY_NAME_HINTS = ("amount", "cost", "balance", "volume", "fee", "price", "dollars", "_eur", "value")


def validate(contracts: list[dict], tables: dict) -> None:
    """Fail loud on broken FK targets, missing PKs, or violations of the modeling invariants."""
    errors = []
    for tname, t in tables.items():
        cols = t["meta"]["columns"]
        names = {c["name"] for c in cols}
        kind = t["meta"].get("kind", "state")
        # An ADOPTED table (external: true) is defined by an upstream component (e.g. the Agent
        # Ledger), not designed to AFC's modeling invariants — see
        # docs/decisions/2026-07-28-contracts-central-vs-federated.md. It is still DECLARED here so it appears
        # in the ERD and its DDL is generated, and its FKs are STILL validated (the integration
        # guarantee is exactly what central contracts are for). But the suite's INTERNAL-design
        # rules (single PK, machine/human split, dedup-key, effective-dating) do not apply — the
        # table follows its own designer's rules.
        external = bool(t["meta"].get("external"))

        # FK targets are validated for EVERY table, external or not — this is the cross-module
        # integration check that must never be skipped.
        for col in cols:
            fk = col.get("fk")
            if fk:
                ref_table, _, ref_col = fk.partition(".")
                if ref_table not in tables:
                    errors.append(f"{tname}.{col['name']}: FK target table '{ref_table}' does not exist")
                elif ref_col not in [c["name"] for c in tables[ref_table]["meta"]["columns"]]:
                    errors.append(f"{tname}.{col['name']}: FK target column '{fk}' does not exist")

        if external:
            continue  # adopted table: skip the internal-design invariants below

        pks = [c["name"] for c in cols if c.get("pk")]
        if len(pks) != 1:
            errors.append(f"{tname}: expected exactly 1 pk column, found {pks}")

        # Invariant A — one row = one actor/moment: a machine result and a human's disposition
        # of it never share a table. Flag the co-occurrence, not the columns individually.
        machine = names & MACHINE_OUTPUT_COLUMNS
        human = names & HUMAN_DISPOSITION_COLUMNS
        if machine and human:
            errors.append(
                f"{tname}: mixes machine-output {sorted(machine)} with human-disposition "
                f"{sorted(human)} on one table — the review must be a separate append-only "
                f"table linked by FK (see CLAUDE.md invariant A)")

        # Invariant B — reference data a decision is made against must be immutable-as-of-then:
        # a plain `reference` table must not carry mutation/effective columns (use reference_effective).
        if kind == "reference":
            mut = names & MUTATION_COLUMNS
            if mut:
                errors.append(
                    f"{tname}: reference table carries mutation/effective columns {sorted(mut)} "
                    f"— versioned reference data uses kind reference_effective (see CLAUDE.md invariant B)")

        # Invariant C — writer must be a known token (or list of known tokens). Catches jammed
        # composites like 'screening_monitoring_kyc' and typos; a genuine multi-writer table
        # declares a list [screening, monitoring, kyc], not a concatenation.
        writers = t["meta"].get("writer")
        wlist = writers if isinstance(writers, (list, tuple)) else [writers]
        bad = [w for w in wlist if w not in ALLOWED_WRITERS]
        if bad:
            errors.append(
                f"{tname}: unknown writer token(s) {bad} — must be from {sorted(ALLOWED_WRITERS)}; "
                f"a multi-writer table declares a LIST, never a concatenated token")

        # Invariant D — money needs a currency beside it, and time columns are typed by suffix
        # (rule 10). A DECIMAL money column must have a *_currency column somewhere in the table;
        # a _at column is TIMESTAMP; a _date column is DATE.
        for col in cols:
            nm, ty = col["name"], str(col.get("type", ""))
            if "DECIMAL" in ty and any(h in nm.lower() for h in MONEY_NAME_HINTS):
                if not any("currency" in n.lower() for n in names):
                    errors.append(
                        f"{tname}.{nm}: money column (DECIMAL) has no currency column in the table "
                        f"— add an adjacent <name>_currency (rule 10)")
            if nm.endswith("_at") and ty != "TIMESTAMP":
                errors.append(f"{tname}.{nm}: a _at column must be TIMESTAMP, found {ty} (rule 10)")
            if nm.endswith("_date") and ty != "DATE":
                errors.append(f"{tname}.{nm}: a _date column must be DATE, found {ty} (rule 10)")

        # Invariant E — event tables state their dedup key in the description (rule 8): append-only
        # tables need a documented natural key so re-ingest can't silently double-write.
        if kind == "event":
            desc = (t["meta"].get("description") or "").lower()
            if "dedup key" not in desc:
                errors.append(
                    f"{tname}: event table description must state its 'Dedup key (…)' (rule 8)")

    if errors:
        sys.exit("FATAL: contract validation failed:\n  " + "\n  ".join(errors))


def sql_literal(s: str) -> str:
    return s.replace("'", "''")


def _reconcile_comment(col: dict) -> str:
    """The same comment string table_ddl builds for a column (comment + enum + PII), so a
    reconcile-added column carries the identical documentation a freshly-created one would."""
    bits = []
    if col.get("comment"):
        bits.append(col["comment"])
    if col.get("enum"):
        bits.append("one of: " + ", ".join(col["enum"]))
    if col.get("pii"):
        bits.append("PII")
    return "; ".join(bits)


def schema_diff(expected: list[dict], actual: dict) -> tuple[list[dict], list[str], list[tuple]]:
    """Pure diff of a contract's expected columns against a live table's actual columns.

    `expected`: list of {name, type, not_null, comment}. `actual`: {col_name: data_type} as read
    from DESCRIBE. Returns (added, dropped, retyped):
      added   — expected columns absent from the live table (safe to ADD if nullable / empty table)
      dropped — live columns the contract no longer declares (BREAKING: rename/drop)
      retyped — columns whose type changed (BREAKING)
    Types are normalized (lowercased, spaces stripped) so DECIMAL(3,2) == decimal(3,2). No I/O —
    unit-tested directly; the reconcile step below wraps it with the Spark calls.
    """
    def norm(t):
        # Canonicalize to the form DESCRIBE TABLE returns, so an alias in the contract never reads as
        # drift against the live table. Spark stores several type ALIASES under one canonical name:
        # LONG→bigint, INTEGER→int, NUMERIC→decimal, REAL→float. Without this, a contract column typed
        # `LONG` (valid SQL) diffs against the stored `bigint` and the reconcile wrongly refuses the
        # deploy as BREAKING. Substring-safe: no canonical Spark type name contains these as a
        # substring, and it also rewrites nested types (e.g. array<long> → array<bigint>).
        t = t.lower().replace(" ", "")
        for alias, canon in (("long", "bigint"), ("integer", "int"), ("numeric", "decimal"), ("real", "float")):
            t = t.replace(alias, canon)
        return t
    actual_n = {k.lower(): norm(v) for k, v in actual.items()}
    exp_types = {c["name"].lower(): norm(c["type"]) for c in expected}
    added = [c for c in expected if c["name"].lower() not in actual_n]
    dropped = [a for a in actual_n if a not in exp_types]
    retyped = [(n, actual_n[n], exp_types[n]) for n in exp_types
               if n in actual_n and actual_n[n] != exp_types[n]]
    return added, dropped, retyped


def _check_expressions(checks: list[str]) -> dict[str, str]:
    """``{constraint_name: expression}`` from the emitted ``ALTER … ADD CONSTRAINT … CHECK (…)`` statements.

    The statements carry both halves already; this is the point where the reconcile's own vocabulary — a
    name and the expression it should enforce — is separated out of them.
    """
    out: dict[str, str] = {}
    for chk in checks:
        m = re.search(r"ADD CONSTRAINT\s+(\S+)\s+CHECK\s*\((.*)\)\s*$", chk.strip(), re.DOTALL)
        if not m:
            raise ValueError(f"could not read a constraint name + expression out of: {chk!r}")
        out[m.group(1)] = m.group(2).strip()
    return out


def _live_check_constraints(spark, fqn: str) -> dict[str, str]:
    """The CHECK constraints the live table actually enforces: ``{name: expression}``.

    Delta exposes each one as a table property named ``delta.constraints.<name>``, so what is enforced can
    be compared with the contract rather than assumed.
    """
    prefix = "delta.constraints."
    return {r["key"][len(prefix):]: (r["value"] or "").strip()
            for r in spark.sql(f"SHOW TBLPROPERTIES {fqn}").collect()
            if (r["key"] or "").startswith(prefix)}


def _normalise_check(expr: str) -> str:
    """A CHECK expression reduced to what it MEANS, for comparison.

    Delta echoes an expression back with its own spacing and casing, so a literal compare would report a
    difference on every constraint and every deploy would rewrite all of them. Collapsing whitespace and
    case leaves a form in which a difference is a real difference — the only kind worth acting on.
    """
    return re.sub(r"\s+", " ", (expr or "")).strip().lower()


def reconcile_constraints(spark, catalog: str, schema: str, table: str,
                          expected: dict[str, str]) -> dict:
    """Reconcile the live CHECK constraints to the contract. Returns what changed.

    ``expected`` is ``{constraint_name: expression}`` from the contract. A constraint is rewritten only where
    the enforced expression differs, and the result is READ BACK to confirm the change took.

    ``ADD CONSTRAINT`` fails when the constraint already exists, so DDL that merely tolerates that failure
    freezes the FIRST version ever applied: widening an enum then does nothing, and the table goes on
    rejecting values the contract accepts, citing a rule the contract no longer contains. Comparing against
    what is live — in the one place that already reconciles columns — removes the guess. The contract states
    what a table enforces and the table is made to match it, or the deploy fails naming the constraint it
    could not move. A constraint absent from the contract is DROPPED, because the contract is the whole
    statement of what a table enforces.
    """
    fqn = f"`{catalog}`.`{schema}`.`{table}`"
    live = _live_check_constraints(spark, fqn)
    changed, added, removed = [], [], []
    for name, expr in expected.items():
        if name in live and _normalise_check(live[name]) == _normalise_check(expr):
            continue                                    # already enforcing exactly this
        if name in live:
            spark.sql(f"ALTER TABLE {fqn} DROP CONSTRAINT {name}")
            changed.append(name)
        else:
            added.append(name)
        spark.sql(f"ALTER TABLE {fqn} ADD CONSTRAINT {name} CHECK ({expr})")
    for name in live:
        if name not in expected:
            spark.sql(f"ALTER TABLE {fqn} DROP CONSTRAINT {name}")
            removed.append(name)
    # An ALTER that reported success but left the old rule enforced is precisely the failure this exists to
    # catch, so the outcome is confirmed rather than assumed.
    if changed or added or removed:
        now = _live_check_constraints(spark, fqn)
        stale = [n for n, e in expected.items()
                 if n not in now or _normalise_check(now[n]) != _normalise_check(e)]
        lingering = [n for n in removed if n in now]
        if stale or lingering:
            raise Exception(
                f"CONSTRAINT drift on {fqn}: {stale + lingering} do not match the contract after "
                f"reconciling. The table enforces rules the contract does not describe, so writes will be "
                f"rejected for reasons no contract explains.")
        print(f"  constraints {schema}.{table}: changed={changed} added={added} removed={removed}")
    return {"table": f"{schema}.{table}", "changed": changed, "added": added, "removed": removed}


def reconcile_table(spark, catalog: str, schema: str, table: str, expected: list[dict]) -> dict:
    """Reconcile a live table to its contract — additive changes applied, breaking changes refused.

    Runs AFTER `CREATE TABLE IF NOT EXISTS` (which builds a fresh table but silently ignores an
    existing one — the drift trap). On a fresh table this is a no-op; on an existing table it applies
    the difference:
      * new NULLABLE column          -> ALTER ADD COLUMN (invisible to existing readers; safe)
      * new NOT NULL column, empty    -> ADD COLUMN then SET NOT NULL (no rows to violate)
      * new NOT NULL column, populated-> FAIL LOUD (Delta cannot backfill; needs a reviewed migration)
      * dropped / renamed / retyped   -> FAIL LOUD (breaking; use expand->migrate->contract, never a
                                         routine deploy — see docs/decisions/2026-07-22-schema-evolution.md)
    Column-mapping mode 'name' (set on every table) is what makes the additive ALTERs metadata-only.
    Fail-closed by design: it refuses a destructive change rather than guessing.

    CHECK constraints are reconciled the same way, by :func:`reconcile_constraints`.
    """
    fqn = f"`{catalog}`.`{schema}`.`{table}`"
    actual = {}
    for r in spark.sql(f"DESCRIBE TABLE {fqn}").collect():
        cn = (r["col_name"] or "").strip()
        if cn == "" or cn.startswith("#"):
            break  # DESCRIBE appends a partition/detail section after a blank line
        actual[cn] = r["data_type"]
    added, dropped, retyped = schema_diff(expected, actual)
    if dropped or retyped:
        raise Exception(
            f"BREAKING schema drift on {fqn}: dropped/renamed={dropped}; retyped={retyped}. "
            f"Additive reconcile refuses destructive changes — if intended, use the explicit "
            f"expand->migrate->contract path (docs/decisions/2026-07-22-schema-evolution.md), never a routine deploy.")
    if not added:
        return {"table": f"{schema}.{table}", "added": []}
    nonempty = len(spark.sql(f"SELECT 1 FROM {fqn} LIMIT 1").take(1)) > 0
    for c in added:
        nn = bool(c.get("not_null"))
        if nn and nonempty:
            raise Exception(
                f"BREAKING: contract adds NOT NULL column '{c['name']}' to non-empty {fqn} — Delta "
                f"cannot backfill a value. Add it nullable, backfill, then enforce NOT NULL as a "
                f"reviewed migration (docs/decisions/2026-07-22-schema-evolution.md).")
        comment = (" COMMENT '" + c["comment"].replace("'", "''") + "'") if c.get("comment") else ""
        spark.sql(f"ALTER TABLE {fqn} ADD COLUMNS ({c['name']} {c['type']}{comment})")
        if nn:  # empty table -> safe to enforce immediately
            spark.sql(f"ALTER TABLE {fqn} ALTER COLUMN {c['name']} SET NOT NULL")
    names = [c["name"] for c in added]
    print(f"  reconciled {schema}.{table}: added {names}")
    return {"table": f"{schema}.{table}", "added": names}


def table_ddl(tname: str, meta: dict, tables: dict) -> dict:
    """Structured DDL pieces for one table (used by both the .sql and notebook emitters):
      create   : the CREATE TABLE statement (PK inline; no FKs)
      checks   : list of ALTER ... ADD CONSTRAINT CHECK statements
      fks      : list of ALTER ... ADD CONSTRAINT FOREIGN KEY statements (run after all creates)
      bk_notes : list of business-key reference note strings (informational)
    """
    schema = meta.get("schema", meta["_schema_default"])
    kind = meta.get("kind", "state")
    external = bool(meta.get("external"))
    cols_sql, checks, fks, bk_notes = [], [], [], []
    pk_col = None
    has_default = False
    for col in meta["columns"]:
        parts = [f"  {col['name']} {col['type']}"]
        if col.get("not_null") or col.get("pk"):
            parts.append("NOT NULL")
        # A column DEFAULT (e.g. current_timestamp()) — only external/adopted tables use this today;
        # the suite's own tables set every column explicitly on write. Requires the
        # allowColumnDefaults table feature, added to TBLPROPERTIES below when any column has one.
        if col.get("default") is not None:
            parts.append(f"DEFAULT {col['default']}")
            has_default = True
        comment_bits = []
        if col.get("comment"):
            comment_bits.append(col["comment"])
        if col.get("enum"):
            comment_bits.append("one of: " + ", ".join(col["enum"]))
        if col.get("pii"):
            comment_bits.append("PII")
        if comment_bits:
            parts.append(f"COMMENT '{sql_literal('; '.join(comment_bits))}'")
        cols_sql.append(" ".join(parts))
        if col.get("pk"):
            pk_col = col["name"]
        if col.get("enum"):
            vals = ", ".join(f"'{v}'" for v in col["enum"])
            null_ok = "" if (col.get("not_null") or col.get("pk")) else f"{col['name']} IS NULL OR "
            checks.append(f"ALTER TABLE {{catalog}}.{schema}.{tname} ADD CONSTRAINT "
                          f"chk_{tname}_{col['name']} CHECK ({null_ok}{col['name']} IN ({vals}))")
        if col.get("fk"):
            ref_table, _, ref_col = col["fk"].partition(".")
            ref_schema = tables[ref_table]["schema"]
            ref_pk = next(c["name"] for c in tables[ref_table]["meta"]["columns"] if c.get("pk"))
            if ref_col == ref_pk:
                fks.append(
                    f"ALTER TABLE {{catalog}}.{schema}.{tname} ADD CONSTRAINT "
                    f"fk_{tname}_{col['name']} FOREIGN KEY ({col['name']}) "
                    f"REFERENCES {{catalog}}.{ref_schema}.{ref_table} ({ref_col}) NOT ENFORCED")
            else:
                bk_notes.append(f"business-key reference: {tname}.{col['name']} -> "
                                f"{ref_schema}.{ref_table}.{ref_col} (join via the _current view)")
    for chk in meta.get("checks", []):
        checks.append(f"ALTER TABLE {{catalog}}.{schema}.{tname} ADD CONSTRAINT "
                      f"chk_{tname}_{chk['name']} CHECK ({chk['expr']})")
    tblprops = ["'delta.columnMapping.mode' = 'name'"]
    if meta.get("cdf"):
        tblprops.append("'delta.enableChangeDataFeed' = 'true'")
    if has_default:
        tblprops.append("'delta.feature.allowColumnDefaults' = 'supported'")
    # A PK constraint is emitted only when the table declares one. AFC's own tables always do
    # (enforced by validate()); an adopted external table legitimately may not — its uniqueness is
    # guaranteed by its own writer, not a (NOT ENFORCED, informational) Delta PK.
    pk_line = [f"  CONSTRAINT pk_{tname} PRIMARY KEY ({pk_col}) NOT ENFORCED"] if pk_col else []
    body = ",\n".join(cols_sql + pk_line)
    cluster = f"\nCLUSTER BY ({', '.join(meta['cluster_by'])})" if meta.get("cluster_by") else ""
    kind_note = KIND_LABELS[kind][1]
    tblcomment = (f"{meta['description']} [{kind.upper()}: {kind_note}. "
                  f"Writer: {writer_display(meta['writer'])}. Readers: {', '.join(meta.get('readers', [])) or 'none'}]")
    create = (f"CREATE TABLE IF NOT EXISTS {{catalog}}.{schema}.{tname} (\n{body}\n)"
              f"{cluster}\nCOMMENT '{sql_literal(tblcomment)}'"
              f"\nTBLPROPERTIES ({', '.join(tblprops)})")
    return {"create": create, "checks": checks, "fks": fks, "bk_notes": bk_notes,
            "schema": schema, "kind": kind}


# ---- Databricks notebook emitters (source .py format) ----------------------
_CELL = "\n\n# COMMAND ----------\n\n"


def _sql_cell(stmt: str, label: str = "") -> str:
    """A cell that runs one SQL statement with {catalog} substituted from the widget. The emitted call
    is a plain triple-quoted string + .replace("{catalog}", catalog) — NOT an f-string — so a literal
    brace in a column/table COMMENT (e.g. a JSON example) is never parsed as an f-string placeholder."""
    hdr = f"# {label}\n" if label else ""
    return (f'{hdr}spark.sql("""\n{stmt}\n""".replace("{{catalog}}", catalog))')


def _md(text: str) -> str:
    return "# MAGIC %md\n" + "\n".join(
        f"# MAGIC {ln}" if ln else "# MAGIC" for ln in text.splitlines()
    )


# The exact source of the reconcile helpers, inlined verbatim into every generated DDL notebook so
# it is self-contained (no import from the tools package at runtime). Sourced via inspect so the
# inlined copy can never drift from the tested functions above.
_RECONCILE_FUNCS = (schema_diff, reconcile_table,
                    _live_check_constraints, _normalise_check, reconcile_constraints)


def _inlined_helpers_cell() -> str:
    """The reconcile helpers, with the imports they need, as one notebook cell.

    The imports are DERIVED from the inlined source rather than listed: a helper that starts using another
    stdlib module would otherwise fail at deploy time with a NameError, on a notebook nobody edited, because
    the module it needs was never named here. Deriving them means adding a helper cannot leave the generated
    notebook missing an import.
    """
    src = "\n\n".join(inspect.getsource(f) for f in _RECONCILE_FUNCS)
    # Every module this generator imports is a candidate; the ones the inlined source actually references
    # are emitted. Reading the candidates from the live module means the set cannot fall behind the code.
    candidates = {n for n, v in globals().items() if isinstance(v, types.ModuleType)}
    needed = sorted(m for m in candidates if re.search(rf"(?<![\w.]){m}\.", src))
    return ("\n".join(f"import {m}" for m in needed) + ("\n\n" if needed else "")) + src


def emit_ddl_notebook(contract: dict, tables: dict) -> str:
    """One notebook per domain: a markdown header + one CREATE-TABLE cell per table, then
    a cell for that table's CHECK constraints. FKs are NOT here (they run in the constraints
    notebook after every table exists). Each cell is independently runnable and its failure
    points at exactly one table."""
    domain = contract["domain"]
    # Every schema any table lands in — derived from the contracts so it never drifts (silver
    # for the integration/ingestion contract, gold for module output, reference/audit/reporting).
    all_schemas = sorted({t["schema"] for t in tables.values()})
    schemas_tuple = ", ".join(repr(s) for s in all_schemas)
    cells = [
        "# Databricks notebook source",
        _md(f"# {domain} — DDL\n"
            f"GENERATED from `contracts/{contract['_file']}` — do not hand-edit; "
            f"regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.\n\n"
            f"One CREATE TABLE per cell (with column/table comments, PK, CHECK constraints), then a "
            f"reconcile call that ALTERs an EXISTING table up to the contract (adds new nullable "
            f"columns; fails loud on breaking drift) — so re-deploying over a live catalog picks up "
            f"additive contract changes instead of silently ignoring them. Foreign keys are added by "
            f"the `98_constraints` notebook after all tables exist."),
        'dbutils.widgets.text("catalog", "afc_suite", "Target catalog")\n'
        'dbutils.widgets.text("table_names", "", "Comma-separated tables; empty means all")\n'
        'catalog = dbutils.widgets.get("catalog")\n'
        'selected_tables = {name.strip() for name in dbutils.widgets.get("table_names").split(",") if name.strip()}\n'
        '# The catalog is a deploy prerequisite the institution provisions (+ grants the deploy identity\n'
        '# MANAGE); the suite owns only what is INSIDE it. We do NOT CREATE CATALOG (fails opaquely on a\n'
        '# default-storage metastore) — CREATE SCHEMA below fails loud if the catalog is absent. See README.\n'
        f'for s in ({schemas_tuple}):\n'
        '    spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{s}`")\n'
        'print("catalog:", catalog)',
        # Inline the reconcile helpers so the generated notebook is self-contained (matches how the
        # seed notebooks embed their logic). Source of truth is generate_ddl_erd_from_contracts.py::schema_diff/reconcile_table.
        _inlined_helpers_cell(),
    ]
    for tname, meta in contract["tables"].items():
        d = table_ddl(tname, meta, tables)
        head = (f"## `{d['schema']}.{tname}`  ({d['kind'].upper()} · writer: {writer_display(meta['writer'])})\n\n"
                f"{meta['description']}")
        if d["bk_notes"]:
            head += "\n\n**Business-key references:** " + "; ".join(d["bk_notes"])
        cells.append(_md(head))
        body = _sql_cell(d["create"], f"create {tname}")
        # after CREATE (no-op if fresh), reconcile an EXISTING table to the contract's columns
        expected = [{"name": c["name"], "type": c["type"], "not_null": bool(c.get("not_null") or c.get("pk")),
                     "comment": _reconcile_comment(c)} for c in meta["columns"]]
        body += (f"\nreconcile_table(spark, catalog, {d['schema']!r}, {tname!r}, "
                 f"{expected!r})")
        # CHECK constraints go through the same reconcile as the columns: compare what the table enforces
        # with what the contract says, change only what differs, read back to confirm it took.
        checks = _check_expressions(d["checks"])
        if checks:
            body += (f"\nreconcile_constraints(spark, catalog, {d['schema']!r}, {tname!r}, "
                     f"{checks!r})")
        indented = "\n".join(f"    {line}" if line else "" for line in body.splitlines())
        cells.append(f"if not selected_tables or {tname!r} in selected_tables:\n{indented}\nelse:\n    print('skipped table: {tname}')")
    return _CELL.join(cells) + "\n"


# PII column masking (rule 9 — UC column masks are the NATIVE mechanism; we do not hand-roll
# redaction in module code). Every column tagged `pii: true` in a contract gets a Unity Catalog
# column mask applied here, generated straight from the tags so masking can never drift from the
# model: add a PII column and it is masked on the next generate+deploy, no per-column hand-work.
# A mask function must return the column's own type, so we ship one masker per PII type. The reader
# group `afc_pii_reader` sees cleartext; everyone else sees a redacted form (compliance/AML analysts
# are added to the group; the mask is defence-in-depth over UC grants, not a substitute for them).
PII_READER_GROUP = "afc_pii_reader"

# Mask function per PII column type -> (unqualified function name, SQL param type, redacted expression).
# The redacted expression must type-match the input so the mask is assignable to the column.
_PII_MASKERS = {
    "STRING":        ("mask_pii_string", "STRING",        "'***REDACTED***'"),
    "DATE":          ("mask_pii_date",   "DATE",          "NULL"),
    "ARRAY<STRING>": ("mask_pii_array",  "ARRAY<STRING>", "array('***REDACTED***')"),
    "VARIANT":       ("mask_pii_variant","VARIANT",       "parse_json('{\"redacted\":true}')"),
}


def emit_masks_notebook(contracts: list[dict], tables: dict) -> str:
    """Register the per-type PII mask functions, then ALTER every pii:true column to SET MASK.
    GENERATED from the `pii: true` tags — the one place masking is defined, always in sync with the
    contracts. Idempotent: CREATE OR REPLACE FUNCTION, and SET MASK is re-applied (a column already
    masked with the same function is a no-op / re-assert). Run after the DDL + constraints notebooks."""
    cells = [
        "# Databricks notebook source",
        _md("# PII column masks\nGENERATED from the `pii: true` contract tags — do not hand-edit; "
            "regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.\n\n"
            f"Native Unity Catalog column masks (rule 9). Members of `{PII_READER_GROUP}` read "
            "cleartext; everyone else sees a redacted value. Masking is generated straight from the "
            "tags so it never drifts from the model. Run after the per-domain DDL + constraints."),
        'dbutils.widgets.text("catalog", "afc_suite", "Target catalog")\n'
        'catalog = dbutils.widgets.get("catalog")\n'
        f'dbutils.widgets.text("pii_reader_group", "{PII_READER_GROUP}", "Group that sees unmasked PII")\n'
        'pii_reader_group = dbutils.widgets.get("pii_reader_group")',
    ]
    # The mask functions live in `reference` (platform methodology; every schema may reference them).
    fn_cells = []
    for _type, (fn, param_type, redacted) in _PII_MASKERS.items():
        stmt = (f"CREATE OR REPLACE FUNCTION {{catalog}}.reference.{fn}(val {param_type})\n"
                f"RETURNS {param_type}\n"
                f"COMMENT 'PII column mask ({param_type}): cleartext to {PII_READER_GROUP} members, "
                f"redacted otherwise. Generated from pii:true tags.'\n"
                f"RETURN CASE WHEN is_account_group_member('{{pii_reader_group}}') "
                f"THEN val ELSE {redacted} END")
        # pii_reader_group is a widget value, not {catalog}; substitute both.
        fn_cells.append(
            '# MAGIC ' + f'mask function {fn}\n'
            'spark.sql("""\n' + stmt + '\n"""'
            '.replace("{catalog}", catalog).replace("{pii_reader_group}", pii_reader_group))')
    cells.append(_md("## Mask functions (one per PII type — a mask must return the column's own type)"))
    cells.extend(fn_cells)

    # Apply SET MASK to every pii:true column, grouped per table for a readable run log.
    cells.append(_md("## Apply masks to every `pii: true` column\n\n"
        "NOTE: Unity Catalog does not allow a column mask on a table that also has CHECK constraints "
        "(`COLUMN_MASKS_FEATURE_NOT_SUPPORTED.CHECK_CONSTRAINT`). The suite's tables carry enum CHECK "
        "constraints, so on such a table the SET MASK is DEFERRED (counted + reported, not failed) — "
        "the mask functions above are still registered and ready. Masking is enforced via the "
        "`v_<table>_masked` reader views / a bank catalog without the coexistence limit. A missing "
        "table (module-output before its module runs) is tolerated too; anything else fails loud."))
    apply_lines = ["applied = deferred_checks = 0"]
    for c in contracts:
        for tname, meta in c["tables"].items():
            schema = meta.get("schema", meta["_schema_default"])
            for col in meta["columns"]:
                if not col.get("pii"):
                    continue
                masker = _PII_MASKERS.get(col["type"])
                if masker is None:
                    raise SystemExit(
                        f"FATAL: {schema}.{tname}.{col['name']} is pii:true but type {col['type']!r} "
                        f"has no mask function — add it to _PII_MASKERS")
                fn = masker[0]
                stmt = (f"ALTER TABLE {{catalog}}.{schema}.{tname} "
                        f"ALTER COLUMN {col['name']} SET MASK {{catalog}}.reference.{fn}")
                apply_lines.append(
                    'try:\n'
                    f'    spark.sql("""\n{stmt}\n""".replace("{{catalog}}", catalog))\n'
                    '    applied += 1\n'
                    'except Exception as e:\n'
                    '    msg = str(e).lower()\n'
                    # column-mask-vs-CHECK-constraint coexistence is a known UC limitation -> DEFER
                    # (functions stay registered; masking enforced via reader views). A table not yet
                    # created (module-output before its module runs) or a re-applied mask is tolerated.
                    # Anything else fails loud (rule 4).
                    '    if "column_masks_feature_not_supported" in msg:\n'
                    '        deferred_checks += 1\n'
                    '    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:\n'
                    '        pass\n'
                    '    else:\n'
                    '        raise')
    apply_lines.append('print(f"PII masks applied: {applied}; deferred (table has CHECK constraints): {deferred_checks}")')
    cells.append("\n".join(apply_lines))
    return _CELL.join(cells) + "\n"


def emit_constraints_notebook(
    contracts: list[dict], tables: dict, table_names: set[str] | None = None
) -> str:
    """Adds every FOREIGN KEY after all tables exist (handles forward + self references).
    Idempotent: a FK that already exists is tolerated."""
    cells = [
        "# Databricks notebook source",
        _md("# Foreign keys\nGENERATED — adds all informational FKs once every table exists. "
            "Run after the per-domain DDL notebooks. Idempotent (existing FKs tolerated)."),
        'dbutils.widgets.text("catalog", "afc_suite", "Target catalog")\n'
        'catalog = dbutils.widgets.get("catalog")',
    ]
    all_fks = []
    for c in contracts:
        for tname, meta in c["tables"].items():
            if table_names is not None and tname not in table_names:
                continue
            all_fks.extend(table_ddl(tname, meta, tables)["fks"])
    body = ["applied = skipped = 0"]
    for fk in all_fks:
        body.append(
            'try:\n'
            f'    spark.sql("""\n{fk}\n""".replace("{{catalog}}", catalog))\n'
            '    applied += 1\n'
            'except Exception as e:\n'
            '    if "already exists" in str(e).lower() or "already been added" in str(e).lower():\n'
            '        skipped += 1\n'
            '    else:\n'
            '        raise')
    body.append('print(f"foreign keys: {applied} applied, {skipped} already existed")')
    cells.append("\n".join(body))
    return _CELL.join(cells) + "\n"



def emit_views_notebook(view_names: set[str] | None = None) -> str:
    """The derived views (current-state readers + handshake views), one CREATE per cell."""
    view_sql = emit_views()
    # split on the CREATE OR REPLACE VIEW boundaries, keep leading -- comments with each
    import re as _re
    chunks = _re.split(r"\n(?=CREATE OR REPLACE)", view_sql)
    cells = [
        "# Databricks notebook source",
        _md("# Derived views\nGENERATED — current-state and handshake views. "
            "Run after the DDL + constraints notebooks."),
        'dbutils.widgets.text("catalog", "afc_suite", "Target catalog")\n'
        'catalog = dbutils.widgets.get("catalog")',
    ]
    for ch in chunks:
        stmt = ch.strip().rstrip(";")
        if stmt.startswith("--"):
            continue  # header-only chunk
        if "CREATE OR REPLACE" not in stmt:
            continue
        match = _re.search(r"CREATE OR REPLACE VIEW\s+\{catalog\}\.\w+\.(\w+)", stmt)
        if view_names is not None and (not match or match.group(1) not in view_names):
            continue
        cells.append('spark.sql("""\n' + stmt + '\n""".replace("{catalog}", catalog))')
    return _CELL.join(cells) + "\n"


def emit_views() -> str:
    """Derived views that are part of the contract (handshake + current-state readers)."""
    return """-- GENERATED derived views — part of the contract, DO NOT EDIT.

-- Unified current customer: supertype + person/entity subtype satellites + current risk
-- (from latest risk profile — no risk denorm on the tables, rescoring touches none of them).
-- display_name and risk_country resolve the subtype split for generic consumers (screening).
CREATE OR REPLACE VIEW {catalog}.gold.v_customers_current AS
SELECT
  c.*,
  COALESCE(p.full_name, e.legal_name)                 AS display_name,
  COALESCE(p.country_of_residence, e.country_of_creation) AS risk_country,
  p.full_name, p.place_of_birth, p.date_of_birth, p.nationalities,
  p.special_status, p.national_id_number, p.residence_address, p.country_of_residence,
  e.legal_name, e.legal_form, e.registered_office_address, e.principal_place_of_business,
  e.country_of_creation, e.registration_number, e.lei,
  e.legal_representatives, e.nominee_shareholders, e.nominee_directors,
  r.risk_score, r.risk_classification, r.scored_at AS risk_scored_at
FROM {catalog}.silver.customers c
LEFT JOIN {catalog}.silver.customers_individuals p
  ON p.customer_id = c.customer_id AND c.customer_type = 'individual'   -- typed join: wrong-type satellite rows cannot leak in
LEFT JOIN {catalog}.silver.customers_legal_entities e
  ON e.customer_id = c.customer_id AND c.customer_type = 'legal_entity'
LEFT JOIN (
  SELECT customer_id, risk_score, risk_classification, scored_at,
         ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY scored_at DESC, risk_profile_id DESC) AS rn
  FROM {catalog}.gold.customer_risk_profiles
  WHERE scoring_role = 'champion'   -- the official score; shadow challenger rows never drive reads
) r ON r.customer_id = c.customer_id AND r.rn = 1;

-- Latest CDD record per customer — the ONE canonical "current CDD". The perpetual-KYC
-- job, stale-detection, and the "no open review in flight" guard all read THIS view for a single definition. Tie-break on cdd_id (a real ULID) so
-- same-day completed_at ties resolve to the genuine latest, not an arbitrary row.
--
-- ``effective_decision`` is the verdict that ACTUALLY STANDS on the customer: the human's where a reviewer
-- concluded the case, the machine's otherwise. Both are exposed because they answer different questions and
-- a reader must choose. ``cdd_decision`` is the as-found MACHINE verdict an auditor reconstructs the
-- automated decision from, and is never rewritten — the human's conclusion lives on cdd_dispositions, not on
-- the machine's row. ``effective_decision`` is what the bank's position on this customer now IS. Anything
-- asking "is this customer onboarded?" — a list-change refresh, a periodic-review cohort — must read the
-- second: a customer a reviewer cleared still reads 'review' in the first, so a filter written on it matches
-- neither the cleared nor the open branch and the customer drops silently out of every downstream sweep.
CREATE OR REPLACE VIEW {catalog}.gold.v_cdd_current AS
SELECT * EXCEPT(rn) FROM (
  SELECT c.*,
         coalesce(d.human_decision, c.cdd_decision) AS effective_decision,
         d.disposition_outcome AS effective_decision_source,
         -- Qualified on c: the disposition join carries its own cdd_id, so an unqualified reference is
         -- ambiguous and the view will not even compile.
         ROW_NUMBER() OVER (PARTITION BY c.customer_id
                            ORDER BY c.completed_at DESC NULLS LAST, c.cdd_id DESC) AS rn
  FROM {catalog}.gold.cdd_records c
  LEFT JOIN (
    -- The latest CONCLUDING disposition per verdict. A reroute or a request for more evidence concludes
    -- nothing, so neither changes what stands; and where a senior signature follows a first-line conclusion
    -- both carry the same verdict, so taking the latest is not a choice between two answers.
    SELECT cdd_id, human_decision, disposition_outcome,
           ROW_NUMBER() OVER (PARTITION BY cdd_id
                              ORDER BY reviewed_at DESC, disposition_id DESC) AS drn
    FROM {catalog}.gold.cdd_dispositions
    WHERE disposition_outcome IN ('concur', 'override', 'senior_approval')
  ) d ON d.cdd_id = c.cdd_id AND d.drn = 1
) WHERE rn = 1;

-- Customers whose current CDD is overdue for periodic review (AMLR Art. 26 ongoing monitoring, KYC-042):
-- a completed CDD whose risk-calibrated next_review_date has passed. An in-progress review (NULL
-- next_review_date) is not stale — it is already being worked.
CREATE OR REPLACE VIEW {catalog}.gold.v_cdd_stale AS
SELECT customer_id, cdd_id, cdd_type, cdd_decision, next_review_date, completed_at
FROM {catalog}.gold.v_cdd_current
WHERE cdd_status = 'complete' AND next_review_date IS NOT NULL
  AND next_review_date < current_date();

-- Current beneficial-owner versions + latest verification outcome (verification lives in
-- beneficial_owner_verifications — same data-vs-verification split as customer identities).
CREATE OR REPLACE VIEW {catalog}.gold.v_beneficial_owners_current AS
SELECT b.*, v.verification_method, v.verification_outcome, v.verified_at
FROM {catalog}.gold.beneficial_owners b
LEFT JOIN (
  SELECT beneficial_owner_id, verification_method, verification_outcome, verified_at,
         ROW_NUMBER() OVER (PARTITION BY beneficial_owner_id ORDER BY verified_at DESC, verification_id DESC) AS rn
  FROM {catalog}.gold.beneficial_owner_verifications
) v ON v.beneficial_owner_id = b.beneficial_owner_id AND v.rn = 1
WHERE b.effective_to IS NULL;

-- Latest ultimate-beneficial-owner resolution per customer: pick the newest
-- resolution_id (ULIDs are time-sortable), then return ALL edges of that run.
CREATE OR REPLACE VIEW {catalog}.gold.v_ownership_structures_current AS
SELECT u.* FROM {catalog}.gold.ownership_structures u
JOIN (
  SELECT legal_entity_customer_id, MAX(resolution_id) AS latest_resolution_id
  FROM {catalog}.gold.ownership_structures GROUP BY legal_entity_customer_id
) latest ON latest.legal_entity_customer_id = u.legal_entity_customer_id
        AND u.resolution_id = latest.latest_resolution_id;

-- Alert->case membership: derived from alerts.case_id (single source of truth).
CREATE OR REPLACE VIEW {catalog}.gold.v_case_alerts AS
SELECT case_id, alert_id, alert_type, alert_score, typology_version_id, created_at
FROM {catalog}.gold.alerts WHERE case_id IS NOT NULL;

-- Current-state readers for effective-dated reference data.
CREATE OR REPLACE VIEW {catalog}.reference.v_typologies_current AS
SELECT * FROM {catalog}.reference.typologies WHERE effective_to IS NULL;

CREATE OR REPLACE VIEW {catalog}.reference.v_policies_current AS
SELECT * FROM {catalog}.reference.policies WHERE effective_to IS NULL;

CREATE OR REPLACE VIEW {catalog}.reference.v_country_risk_current AS
SELECT * FROM {catalog}.reference.country_risk WHERE effective_to IS NULL;

CREATE OR REPLACE VIEW {catalog}.reference.v_country_designations_current AS
SELECT * FROM {catalog}.reference.country_designations WHERE effective_to IS NULL;

CREATE OR REPLACE VIEW {catalog}.reference.v_risk_factors_current AS
SELECT f.* FROM {catalog}.reference.risk_factors f
JOIN {catalog}.reference.risk_factor_versions v ON v.risk_factors_version = f.risk_factors_version
WHERE v.effective_to IS NULL;

CREATE OR REPLACE VIEW {catalog}.reference.v_controls_quality_current AS
SELECT * FROM {catalog}.reference.controls_quality WHERE effective_to IS NULL;

-- The labelled training set a future ML risk-scoring challenger learns from. Each CHAMPION
-- score's feature snapshot is joined to the FIRST realized adverse AML outcome that followed it within
-- an observation window — a filed SAR or an adverse case disposition (file_sar / exit_relationship) on
-- the same customer. This is a VIEW, not a write path — the engine stays single-writer; labels are
-- derived from investigations/reporting output, empty until those modules run.
-- Correctness the challenger depends on:
--   * ONE adverse event per customer (the earliest) — the two sources (dispositions, SAR filings) are
--     collapsed and deduped to the first per customer, so a customer with both a file_sar disposition
--     and its linked SAR (and any amended dispositions) yields exactly one label, not fan-out.
--   * FORWARD + BOUNDED window (0, LABEL_WINDOW_DAYS] after the score — strict > prevents leakage; the
--     upper bound stops an outcome years later labelling an unrelated earlier snapshot.
--   * label_adverse=1 only when such an outcome exists in-window for THAT score; else 0.
CREATE OR REPLACE VIEW {catalog}.gold.v_risk_training_labels AS
WITH adverse_all AS (
  SELECT c.customer_id, d.disposition_outcome AS outcome, d.approved_at AS outcome_at
  FROM {catalog}.gold.case_dispositions d
  JOIN {catalog}.gold.cases c ON c.case_id = d.case_id
  WHERE d.disposition_outcome IN ('file_sar', 'exit_relationship') AND c.customer_id IS NOT NULL
  UNION ALL
  SELECT s.customer_id, 'sar_filed' AS outcome, s.filed_at AS outcome_at
  FROM {catalog}.reporting.sar_reports s
  WHERE s.sar_status = 'filed' AND s.filed_at IS NOT NULL
),
-- earliest adverse event per customer (dedup across both sources + amended dispositions)
adverse AS (
  SELECT customer_id, outcome, outcome_at FROM (
    SELECT customer_id, outcome, outcome_at,
           ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY outcome_at ASC) AS rn
    FROM adverse_all
  ) WHERE rn = 1
)
SELECT
  p.risk_profile_id, p.customer_id, p.scored_at,
  p.segment_scored, p.nationalities_scored, p.country_of_residence_scored,
  p.product_risk_scored, p.pep_status_scored,
  p.inherent_risk, p.controls_quality, p.residual_risk, p.risk_classification,
  p.risk_factors_version, p.risk_category_weights_version, p.controls_quality_version,
  p.scoring_model_version, p.score_completeness,
  CASE WHEN a.customer_id IS NOT NULL THEN 1 ELSE 0 END AS label_adverse,
  a.outcome AS outcome_type, a.outcome_at
FROM {catalog}.gold.customer_risk_profiles p
LEFT JOIN adverse a
  ON a.customer_id = p.customer_id
  AND a.outcome_at > p.scored_at
  AND a.outcome_at <= p.scored_at + INTERVAL 540 DAYS   -- ~18-month observation horizon
WHERE p.scoring_role = 'champion';

-- List current-state views live in silver, next to the ingested lists they read.
CREATE OR REPLACE VIEW {catalog}.silver.v_sanctions_current AS
SELECT e.* FROM {catalog}.silver.sanctions_lists e
JOIN {catalog}.silver.sanctions_list_versions v ON v.list_version = e.list_version
WHERE v.effective_to IS NULL;

CREATE OR REPLACE VIEW {catalog}.silver.v_watchlists_current AS
SELECT * FROM {catalog}.silver.watchlists WHERE effective_to IS NULL;

CREATE OR REPLACE VIEW {catalog}.silver.v_pep_current AS
SELECT * FROM {catalog}.silver.pep_lists WHERE effective_to IS NULL;

-- Current firm-wide risk assessment of record (governance.bwra_publications). Only approved rows are
-- ever inserted, so the standard effective_to IS NULL test = current with no approval filter needed.
CREATE OR REPLACE VIEW {catalog}.governance.v_bwra_current AS
SELECT * FROM {catalog}.governance.bwra_publications WHERE effective_to IS NULL;
"""


DIAGRAM_TEMPLATE = r"""
  <details class="diagram" open>
    <summary>Relationship diagram</summary>
    <div class="erd-legend">
      <span><svg width="34" height="10"><line x1="2" y1="5" x2="32" y2="5" stroke="#8899aa" stroke-width="2"/></svg> foreign key (physical constraint, points at a primary key)</span>
      <span><svg width="34" height="10"><line x1="2" y1="5" x2="32" y2="5" stroke="#8899aa" stroke-width="2" stroke-dasharray="5,4"/></svg> business-key reference</span>
      <span>🔑 primary key</span>
      <span>→ foreign-key column</span>
      <span>○ stable business key</span>
      <span style="color:#e65100">▬ selected relation</span>
    </div>
    <div class="erd-legend hints">
      <span>click the diagram once, then wheel = zoom (blue outline = active; Esc or click outside releases it) · +/− buttons zoom too · drag tables · drag background = pan · click table/edge/key = details · double-click = open card</span>
    </div>
    <div id="erd-wrap" style="position:relative">
      <svg id="erdsvg" width="100%" height="540" style="cursor:grab"></svg>
      <div style="position:absolute;top:8px;left:8px;display:flex;gap:6px">
        <button id="erd-fit" class="erd-btn">Fit to screen</button>
        <button id="erd-zin" class="erd-btn" style="width:30px">+</button>
        <button id="erd-zout" class="erd-btn" style="width:30px">−</button>
      </div>
      <div id="erd-info" style="position:absolute;top:8px;right:8px;max-width:340px;display:none;background:#1a1a2e;color:#fff;border-radius:8px;padding:10px 14px;font-size:12.5px;box-shadow:0 2px 8px rgba(0,0,0,.3)"></div>
    </div>
  </details>
  <script>
  (function () {
    const DATA = __DATA__;
    const svg = document.getElementById("erdsvg"), info = document.getElementById("erd-info");
    const NS = "http://www.w3.org/2000/svg";
    const nodes = DATA.nodes, edges = DATA.edges;
    const byId = {}; nodes.forEach(n => byId[n.id] = n);
    const neighbors = {};
    edges.forEach(e => {
      (neighbors[e.s] = neighbors[e.s] || []).push(e.t);
      (neighbors[e.t] = neighbors[e.t] || []).push(e.s);
    });

    // --- layout: one column per domain; barycenter sweeps order rows to cut crossings
    const domains = [...new Set(nodes.map(n => n.domain))];
    nodes.forEach(n => {
      n.w = Math.max(150, 8.2 * n.id.length + 34);
      n.h = 26 + 15 * n.keys.length;
    });
    const COL_GAP = 110, ROW_GAP = 30, TOP = 120;   // TOP leaves lanes for long edges
    const cols = domains.map(d => nodes.filter(n => n.domain === d));
    const stack = () => {
      let colX = 40;
      cols.forEach((members, ci) => {
        const colW = Math.max(...members.map(n => n.w));
        let y = TOP;
        members.forEach(n => {
          n.col = ci; n.colL = colX; n.colR = colX + colW;
          n.x = colX + colW / 2; n.y = y + n.h / 2; y += n.h + ROW_GAP;
        });
        colX += colW + COL_GAP;
      });
      return colX;
    };
    stack();
    for (let sweep = 0; sweep < 4; sweep++) {           // barycenter row ordering
      cols.forEach(members => {
        members.sort((a, b) => {
          const bary = n => {
            const nb = (neighbors[n.id] || []).map(id => byId[id].y);
            return nb.length ? nb.reduce((s, v) => s + v, 0) / nb.length : n.y;
          };
          return bary(a) - bary(b);
        });
      });
      stack();
    }
    const CW = stack(), CH = Math.max(...nodes.map(n => n.y + n.h / 2)) + 60;
    // corridor x-centers between/around columns (index = left of column i)
    const corridors = [];
    for (let i = 0; i <= cols.length; i++) {
      const left = i === 0 ? 0 : Math.max(...cols[i - 1].map(n => n.colR));
      const right = i === cols.length ? CW : Math.min(...cols[i].map(n => n.colL));
      corridors.push((left + right) / 2);
    }
    // per-corridor and top-lane slot counters so parallel edges don't overlap
    const corridorSlots = {}, laneSlots = { n: 0 };
    edges.forEach(e => {
      const span = Math.abs(byId[e.s].col - byId[e.t].col);
      e.slotOffsets = {};
      if (span > 1) e.lane = 16 + (laneSlots.n++ % 10) * 9;   // y of the top routing lane
      [Math.min(byId[e.s].col, byId[e.t].col) + 1, Math.max(byId[e.s].col, byId[e.t].col)]
        .forEach(ci => {
          corridorSlots[ci] = (corridorSlots[ci] || 0) + 1;
          e.slotOffsets[ci] = ((corridorSlots[ci] % 9) - 4) * 7;
        });
    });

    // --- orthogonal path around boxes ------------------------------------------
    const portY = (n, colName) => {                     // y of the FK row inside the box
      const i = n.keys.findIndex(k => k.name === colName);
      return n.y - n.h / 2 + (i >= 0 ? 30 + i * 15 : 13);
    };
    const edgePath = e => {
      const a = byId[e.s], b = byId[e.t];
      const y1 = portY(a, e.col), y2 = b.y - b.h / 2 + 13;   // child FK row -> parent header
      if (a.col === b.col) {                                  // same column: loop via left corridor
        const cx = corridors[a.col] + (e.slotOffsets[a.col + 1] || 0);
        return `M ${a.x - a.w / 2} ${y1} H ${cx} V ${y2} H ${b.x - b.w / 2}`;
      }
      const ltr = b.col > a.col;
      const x1 = ltr ? a.x + a.w / 2 : a.x - a.w / 2;
      const x2 = ltr ? b.x - b.w / 2 : b.x + b.w / 2;
      const cA = ltr ? a.col + 1 : a.col, cB = ltr ? b.col : b.col + 1;
      const cxA = corridors[cA] + (e.slotOffsets[cA] || 0);
      if (Math.abs(a.col - b.col) === 1)                       // adjacent: Z through shared corridor
        return `M ${x1} ${y1} H ${cxA} V ${y2} H ${x2}`;
      const cxB = corridors[cB] + (e.slotOffsets[cB] || 0);    // long: over the top lane
      return `M ${x1} ${y1} H ${cxA} V ${e.lane} H ${cxB} V ${y2} H ${x2}`;
    };

    // --- render ------------------------------------------------------------------
    let vb = { x: 0, y: 0, w: CW, h: CH };
    const setVB = () => svg.setAttribute("viewBox", `${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
    const fit = () => {
      const x0 = Math.min(...nodes.map(n => n.x - n.w / 2)) - 30;
      const y0 = Math.min(0, Math.min(...nodes.map(n => n.y - n.h / 2)) - 30);
      const x1 = Math.max(...nodes.map(n => n.x + n.w / 2)) + 30;
      const y1 = Math.max(...nodes.map(n => n.y + n.h / 2)) + 30;
      vb = { x: x0, y: y0, w: x1 - x0, h: y1 - y0 }; setVB();
    };
    document.getElementById("erd-fit").addEventListener("click", ev => { ev.stopPropagation(); fit(); });
    fit();
    const gE = document.createElementNS(NS, "g"), gN = document.createElementNS(NS, "g");
    svg.appendChild(gE); svg.appendChild(gN);

    edges.forEach(e => {
      const mk = (stroke, width) => {
        const p = document.createElementNS(NS, "path");
        p.setAttribute("fill", "none"); p.setAttribute("stroke", stroke);
        p.setAttribute("stroke-width", width); p.setAttribute("stroke-linejoin", "round");
        p.style.cursor = "pointer";
        p.addEventListener("click", ev => { ev.stopPropagation(); selectEdge(e); });
        gE.appendChild(p); return p;
      };
      e.hit = mk("transparent", 12);
      e.el = mk("#8899aa", 1.6);
      if (e.bk) e.el.setAttribute("stroke-dasharray", "5,4");
    });

    nodes.forEach(n => {
      const grp = document.createElementNS(NS, "g");
      grp.style.cursor = "move";
      const r = document.createElementNS(NS, "rect");
      r.setAttribute("width", n.w); r.setAttribute("height", n.h);
      r.setAttribute("rx", 6); r.setAttribute("fill", "#ffffff");
      r.setAttribute("stroke", n.color); r.setAttribute("stroke-width", "2");
      grp.appendChild(r);
      const hdr = document.createElementNS(NS, "rect");
      hdr.setAttribute("width", n.w); hdr.setAttribute("height", 20);
      hdr.setAttribute("rx", 6); hdr.setAttribute("fill", n.color);
      grp.appendChild(hdr);
      const title = document.createElementNS(NS, "text");
      title.setAttribute("x", n.w / 2); title.setAttribute("y", 14);
      title.setAttribute("text-anchor", "middle"); title.setAttribute("fill", "#fff");
      title.setAttribute("font-size", "12"); title.setAttribute("font-weight", "700");
      title.textContent = n.id; grp.appendChild(title);
      n.keys.forEach((k, i) => {
        const kt = document.createElementNS(NS, "text");
        kt.setAttribute("x", 8); kt.setAttribute("y", 34 + i * 15);
        kt.setAttribute("font-size", "11");
        kt.setAttribute("fill", k.kind === "pk" ? "#b8860b" : k.kind === "fk" ? "#0d47a1" : "#555");
        kt.textContent = (k.kind === "pk" ? "\u{1F511} " : k.kind === "fk" ? "\u2192 " : "\u25cb ") + k.name;
        kt.style.cursor = "pointer";
        kt.addEventListener("click", ev => { ev.stopPropagation(); selectKey(n, k); });
        grp.appendChild(kt);
      });
      grp.addEventListener("click", ev => { ev.stopPropagation(); selectNode(n); });
      grp.addEventListener("dblclick", () => { location.hash = "#t-" + n.id; });
      grp.addEventListener("mousedown", ev => startDrag(ev, n));
      n.el = grp; gN.appendChild(grp);
    });

    const update = () => {
      nodes.forEach(n => n.el.setAttribute("transform", `translate(${n.x - n.w / 2},${n.y - n.h / 2})`));
      edges.forEach(e => { const d = edgePath(e); e.el.setAttribute("d", d); e.hit.setAttribute("d", d); });
    };
    update();

    // --- interactions --------------------------------------------------------------
    const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
    const showInfo = html => { info.innerHTML = html; info.style.display = "block"; };
    const clear = () => {
      info.style.display = "none";
      edges.forEach(e => { e.el.setAttribute("stroke", "#8899aa"); e.el.setAttribute("stroke-width", "1.6"); });
      nodes.forEach(n => n.el.setAttribute("opacity", "1"));
    };
    const highlight = keep => nodes.forEach(n => n.el.setAttribute("opacity", keep.has(n.id) ? "1" : "0.15"));
    function selectNode(n) {
      clear();
      const keep = new Set([n.id]); const rel = [];
      edges.forEach(e => {
        if (e.s === n.id || e.t === n.id) {
          keep.add(e.s); keep.add(e.t);
          e.el.setAttribute("stroke", "#e65100"); e.el.setAttribute("stroke-width", "3");
          rel.push(`${esc(e.s)}.<b>${esc(e.col)}</b> \u2192 ${esc(e.t)}.<b>${esc(e.ref)}</b>${e.bk ? " <i>(business key)</i>" : ""}`);
        }
      });
      highlight(keep);
      showInfo(`<b>${esc(n.schema)}.${esc(n.id)}</b> <span style="opacity:.7">(${esc(n.domain)})</span><br>` +
               (rel.length ? rel.join("<br>") : "no relations") +
               `<br><a href="#t-${n.id}" style="color:#9cf">open table card \u2193</a>`);
    }
    function selectEdge(e) {
      clear();
      e.el.setAttribute("stroke", "#e65100"); e.el.setAttribute("stroke-width", "3.5");
      highlight(new Set([e.s, e.t]));
      showInfo(`<b>${esc(e.s)}.${esc(e.col)}</b> \u2192 <b>${esc(e.t)}.${esc(e.ref)}</b>` +
               (e.bk ? "<br><i>business-key reference (no physical FK constraint \u2014 target is not the PK)</i>" : "<br>foreign key") +
               `<br><a href="#t-${e.s}" style="color:#9cf">${esc(e.s)} \u2193</a> \u00b7 <a href="#t-${e.t}" style="color:#9cf">${esc(e.t)} \u2193</a>`);
    }
    function selectKey(n, k) {
      if (k.kind === "fk" || k.kind === "bk") {
        const e = edges.find(e => e.s === n.id && e.col === k.name);
        if (e) return selectEdge(e);
      }
      clear(); highlight(new Set([n.id]));
      showInfo(`<b>${esc(n.id)}.${esc(k.name)}</b><br>` +
               (k.kind === "pk" ? "primary key (ULID row key)" : "stable business key \u2014 referenced by other tables"));
    }
    svg.addEventListener("click", clear);

    // pan / zoom / drag
    const pt = svg.createSVGPoint();
    const toSvg = ev => { pt.x = ev.clientX; pt.y = ev.clientY; return pt.matrixTransform(svg.getScreenCTM().inverse()); };
    let dragN = null, panFrom = null;
    function startDrag(ev, n) { dragN = n; ev.preventDefault(); }
    svg.addEventListener("mousedown", ev => { if (!dragN) { panFrom = toSvg(ev); svg.style.cursor = "grabbing"; } });
    window.addEventListener("mousemove", ev => {
      if (dragN) { const p = toSvg(ev); dragN.x = p.x; dragN.y = p.y; update(); }
      else if (panFrom) {
        const p = toSvg(ev); vb.x -= p.x - panFrom.x; vb.y -= p.y - panFrom.y; setVB();
      }
    });
    window.addEventListener("mouseup", () => { dragN = null; panFrom = null; svg.style.cursor = "grab"; });
    // click-to-activate: active diagram owns the wheel; otherwise the page scrolls
    let active = false;
    const setActive = v => { active = v; svg.classList.toggle("active", v); };
    svg.addEventListener("mousedown", () => setActive(true));
    document.addEventListener("mousedown", ev => { if (!svg.contains(ev.target)) setActive(false); });
    document.addEventListener("keydown", ev => { if (ev.key === "Escape") { setActive(false); clear(); } });
    const zoomAt = (p, f) => {
      vb = { x: p.x - (p.x - vb.x) * f, y: p.y - (p.y - vb.y) * f, w: vb.w * f, h: vb.h * f };
      setVB();
    };
    svg.addEventListener("wheel", ev => {
      if (!active && !ev.ctrlKey && !ev.metaKey) return;   // inactive: page scrolls
      ev.preventDefault();
      zoomAt(toSvg(ev), Math.exp(Math.max(-80, Math.min(80, ev.deltaY)) * 0.005));
    }, { passive: false });
    const center = () => ({ x: vb.x + vb.w / 2, y: vb.y + vb.h / 2 });
    document.getElementById("erd-zin").addEventListener("click", ev => { ev.stopPropagation(); zoomAt(center(), 0.75); });
    document.getElementById("erd-zout").addEventListener("click", ev => { ev.stopPropagation(); zoomAt(center(), 1.33); });
  })();
  </script>
"""


def emit_diagram(contracts: list[dict], tables: dict) -> str:
    """Interactive SVG relationship explorer — self-contained, no external libraries.

    Nodes show keys only (PK / FK / business key); full columns live in the cards.
    """
    import json
    nodes, edges = [], []
    for c in contracts:
        for tname, meta in c["tables"].items():
            keys = []
            for col in meta["columns"]:
                if col.get("pk"):
                    keys.append({"name": col["name"], "kind": "pk"})
                elif col.get("fk"):
                    keys.append({"name": col["name"], "kind": "fk"})
                elif "business key" in str(col.get("comment", "")).lower():
                    keys.append({"name": col["name"], "kind": "bk"})
            nodes.append({"id": tname, "domain": c["domain"],
                          "schema": tables[tname]["schema"],
                          "color": DOMAIN_COLORS.get(c["domain"], "#555"), "keys": keys})
    for c in contracts:
        for tname, meta in c["tables"].items():
            for col in meta["columns"]:
                fk = col.get("fk")
                if not fk:
                    continue
                ref_table, _, ref_col = fk.partition(".")
                ref_pk = next(x["name"] for x in tables[ref_table]["meta"]["columns"] if x.get("pk"))
                edges.append({"s": tname, "t": ref_table, "col": col["name"],
                              "ref": ref_col, "bk": ref_col != ref_pk})
    return DIAGRAM_TEMPLATE.replace("__DATA__", json.dumps({"nodes": nodes, "edges": edges}))


def emit_erd(contracts: list[dict], tables: dict) -> str:
    """Self-contained HTML review page: domain sections, table cards, PK/FK badges."""
    inbound: dict[str, list[str]] = {}
    for tname, t in tables.items():
        for col in t["meta"]["columns"]:
            if col.get("fk"):
                ref_table = col["fk"].partition(".")[0]
                inbound.setdefault(ref_table, []).append(f"{tname}.{col['name']}")

    def table_card(tname: str, t: dict) -> str:
        meta, color = t["meta"], DOMAIN_COLORS.get(t["domain"], "#555")
        kind_label = KIND_LABELS[meta.get("kind", "state")][0]
        rows = []
        for col in meta["columns"]:
            badges = []
            if col.get("pk"):
                badges.append('<span class="badge pk">PK</span>')
            if col.get("fk"):
                ref_table = col["fk"].partition(".")[0]
                badges.append(f'<a class="badge fk" href="#t-{ref_table}" title="{html.escape(col["fk"])}">FK → {html.escape(ref_table)}</a>')
            if col.get("not_null") and not col.get("pk"):
                badges.append('<span class="badge nn">NN</span>')
            if col.get("pii"):
                badges.append('<span class="badge pii">PII</span>')
            enum_txt = f'<div class="enum">{html.escape(" | ".join(col["enum"]))}</div>' if col.get("enum") else ""
            comment = f'<div class="col-comment">{html.escape(col["comment"])}</div>' if col.get("comment") else ""
            rows.append(
                f'<tr><td class="col-name">{html.escape(col["name"])}</td>'
                f'<td class="col-type">{html.escape(str(col["type"]))}</td>'
                f'<td class="col-badges">{" ".join(badges)}</td>'
                f'<td class="col-info">{enum_txt}{comment}</td></tr>'
            )
        ref_by = ""
        if tname in inbound:
            links = ", ".join(f'<a href="#t-{r.split(".")[0]}">{html.escape(r)}</a>' for r in sorted(inbound[tname]))
            ref_by = f'<div class="refby">referenced by: {links}</div>'
        ref_by_row = f"  {ref_by}\n" if ref_by else ""
        return f"""
<div class="table-card" id="t-{tname}" style="border-top-color:{color}">
  <div class="table-head">
    <span class="table-name">{html.escape(t["schema"])}.{html.escape(tname)}</span>
    <span class="badge kind">{kind_label}</span>
    <span class="badge writer">writer: {html.escape(writer_display(meta["writer"]))}</span>
    <span class="badge readers">readers: {html.escape(", ".join(meta.get("readers", [])) or "none")}</span>
  </div>
  <div class="table-desc">{html.escape(meta["description"])}</div>
  <table class="cols">{"".join(rows)}</table>
{ref_by_row}\
  <div class="totop"><a href="#top">\u2191 back to top</a></div>
</div>"""

    toc, sections = [], []
    n_tables = len(tables)
    for c in contracts:
        color = DOMAIN_COLORS.get(c["domain"], "#555")
        tlinks = " ".join(f'<a class="toc-t" href="#t-{t}">{t}</a>' for t in c["tables"])
        # A domain can span schemas (e.g. customers has silver ingestion tables + gold module
        # output), so label it with the distinct set its tables actually land in — not the
        # domain default, which would mislabel the overridden tables.
        dom_schemas = sorted({tables[t]["schema"] for t in c["tables"]})
        schema_label = " / ".join(dom_schemas)
        toc.append(f'<div class="toc-domain"><span class="dot" style="background:{color}"></span>'
                   f'<a href="#d-{c["domain"]}"><b>{c["domain"]}</b></a> <span class="muted">({schema_label})</span> {tlinks}</div>')
        cards = "".join(table_card(t, tables[t]) for t in c["tables"])
        sections.append(
            f'<section id="d-{c["domain"]}"><h2 style="color:{color}">{c["domain"]}'
            f' <span class="muted">schema: {schema_label} · owner: {html.escape(c["owner"])} · v{c["version"]} · {c["_file"]}</span></h2>{cards}</section>')

    # --- Layer-first landing map: the primary view for a module builder — "what do I read
    # (silver=bank input, reference=config) vs. what do I write (my gold tables)". Groups by
    # schema/layer, cutting across domains, since layer is the question the audience actually has.
    LAYERS = [
        ("silver", "SILVER — provided by the bank",
         "The published ingestion contract. The deploying institution's ETL fills these; every "
         "module READS them, none writes them. Versioned only for suite upgrades."),
        ("reference", "REFERENCE — accelerator config (methodology)",
         "Shipped by the suite as defaults (via a setup step), calibrated by the bank's compliance "
         "function as new effective-dated versions. Read by the scoring/screening modules."),
        ("gold", "GOLD — produced by the modules",
         "Operational output. Each module WRITES only its own tables here and reads the rest; this "
         "is the tail other apps consume. Empty until a module runs."),
        ("audit", "AUDIT — suite compliance records",
         "Append-only compliance-gate results (compliance_checks) and human overrides "
         "(override_records) written by the suite modules; read by reporting / investigations / ledger."),
        ("agent_ledger", "AGENT LEDGER — decision & trace ledger (adopted)",
         "The Agent Ledger's own output tables (agent_summary / agent_steps / agent_decisions). "
         "Declared here as EXTERNAL — designed upstream, generated + FK-validated but exempt from the "
         "suite's internal modeling invariants."),
        ("governance", "GOVERNANCE — firm-level governance artifacts",
         "Firm-wide, human-in-the-loop, effective-dated records — the Business-Wide Risk Assessment "
         "(computed exposure snapshot + the MLRO-authored publication). Written by risk_engine; read "
         "by reporting / monitoring / kyc / screening."),
        ("reporting", "REPORTING — regulatory output",
         "SAR / regulatory submissions produced by the reporting module."),
    ]
    schema_of = {t: tables[t]["schema"] for t in tables}
    writer_of = {t: writer_display(tables[t]["meta"].get("writer", "")) for t in tables}
    layer_rows = []
    for sch, title, blurb in LAYERS:
        members = sorted(t for t in tables if schema_of[t] == sch)
        if not members:
            continue
        chips = " ".join(
            f'<a class="layer-t" href="#t-{t}" title="writer: {writer_of[t]}">{t}</a>' for t in members)
        layer_rows.append(
            f'<div class="layer-row layer-{sch}"><div class="layer-h">{html.escape(title)} '
            f'<span class="muted">· {len(members)} tables · schema <code>{sch}</code></span></div>'
            f'<div class="layer-blurb">{html.escape(blurb)}</div>'
            f'<div class="layer-chips">{chips}</div></div>')
    layer_map = (
        '<div class="layermap">'
        '<div class="layermap-h">The model in one screen — by layer '
        '<span class="muted">(who fills each table). This is the map; the domain sections below are the detail.</span></div>'
        + "".join(layer_rows) + '</div>')

    diagram_html = emit_diagram(contracts, tables)
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>AFC Suite — Data Model ERD (review)</title>
<style>
  body {{ font: 14px/1.45 -apple-system, "Segoe UI", sans-serif; margin: 0; background: #f5f6f8; color: #1a1a2e; }}
  header {{ background: #1a1a2e; color: #fff; padding: 18px 28px; }}
  header h1 {{ margin: 0 0 4px; font-size: 20px; }}
  header .muted {{ color: #aab; font-size: 13px; }}
  main {{ max-width: 1080px; margin: 0 auto; padding: 20px 28px 80px; }}
  .layermap {{ background: #fff; border-radius: 8px; padding: 16px 20px; margin-bottom: 20px; box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
  .layermap-h {{ font-size: 15px; font-weight: 700; margin-bottom: 12px; }}
  .layer-row {{ border-left: 4px solid #999; padding: 8px 0 10px 12px; margin: 10px 0; }}
  .layer-silver {{ border-color: #0288d1; }}
  .layer-reference {{ border-color: #e65100; }}
  .layer-gold {{ border-color: #c9a227; }}
  .layer-audit {{ border-color: #37474f; }}
  .layer-agent_ledger {{ border-color: #455a64; }}
  .layer-governance {{ border-color: #5d4037; }}
  .layer-reporting {{ border-color: #4e342e; }}
  .layer-h {{ font-weight: 700; font-size: 13.5px; }}
  .layer-h code {{ font-size: 12px; background: #eef; padding: 1px 4px; border-radius: 3px; }}
  .layer-blurb {{ color: #556; font-size: 12.5px; margin: 3px 0 6px; }}
  .layer-chips a {{ display: inline-block; margin: 2px 6px 2px 0; padding: 2px 7px; background: #f0f2f5; border-radius: 4px; color: #345; text-decoration: none; font-size: 12px; font-family: ui-monospace, Menlo, monospace; }}
  .layer-chips a:hover {{ background: #e2e6ec; text-decoration: underline; }}
  .toc {{ background: #fff; border-radius: 8px; padding: 14px 18px; margin-bottom: 24px; box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
  .toc-domain {{ margin: 4px 0; }}
  .toc-t {{ margin-right: 8px; color: #456; text-decoration: none; font-size: 12.5px; }}
  .toc-t:hover {{ text-decoration: underline; }}
  .dot {{ display: inline-block; width: 10px; height: 10px; border-radius: 5px; margin-right: 6px; }}
  section h2 {{ margin: 28px 0 10px; font-size: 17px; }}
  .muted {{ color: #778; font-weight: normal; font-size: 12.5px; }}
  .table-card {{ background: #fff; border-radius: 8px; border-top: 4px solid #555; margin: 14px 0; padding: 12px 16px 10px; box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
  .table-head {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .table-name {{ font-weight: 700; font-size: 15px; font-family: ui-monospace, Menlo, monospace; }}
  .table-desc {{ color: #556; font-size: 13px; margin: 6px 0 10px; }}
  table.cols {{ width: 100%; border-collapse: collapse; }}
  table.cols td {{ border-top: 1px solid #eef0f3; padding: 4px 8px 4px 0; vertical-align: top; }}
  .col-name {{ font-family: ui-monospace, Menlo, monospace; font-size: 13px; white-space: nowrap; }}
  .col-type {{ color: #667; font-size: 12.5px; white-space: nowrap; }}
  .col-badges {{ white-space: nowrap; }}
  .col-info {{ font-size: 12px; color: #667; }}
  .enum {{ font-family: ui-monospace, Menlo, monospace; font-size: 11.5px; color: #086; }}
  .col-comment {{ color: #889; }}
  .badge {{ display: inline-block; font-size: 10.5px; font-weight: 700; padding: 1px 6px; border-radius: 9px; text-decoration: none; }}
  .badge.pk {{ background: #ffd54f; color: #5d4000; }}
  .badge.fk {{ background: #bbdefb; color: #0d47a1; }}
  .badge.fk:hover {{ background: #90caf9; }}
  .badge.nn {{ background: #eceff1; color: #455a64; }}
  .badge.pii {{ background: #f8bbd0; color: #880e4f; }}
  .badge.kind {{ background: #e8eaf6; color: #283593; }}
  .badge.readers {{ background: #eceff1; color: #37474f; }}
  .badge.writer {{ background: #f1f8e9; color: #33691e; }}
  .refby {{ font-size: 12px; color: #667; margin-top: 8px; }}
  .refby a {{ color: #456; }}
  .erd-legend {{ display: flex; flex-wrap: wrap; gap: 4px 18px; font-size: 12px; color: #556; margin: 8px 0 2px; align-items: center; }}
  .erd-legend svg {{ vertical-align: middle; }}
  .erd-legend.hints {{ color: #99a; font-size: 11.5px; margin: 0 0 4px; }}
  .totop {{ text-align: right; margin-top: 6px; }}
  .totop a {{ font-size: 11.5px; color: #789; text-decoration: none; }}
  .totop a:hover {{ text-decoration: underline; }}
  details.diagram {{ background: #fff; border-radius: 8px; padding: 10px 18px; margin-bottom: 18px; box-shadow: 0 1px 3px rgba(0,0,0,.08); overflow-x: auto; width: min(92vw, 1500px); margin-left: calc(50% - min(92vw, 1500px) / 2); }}
  details.diagram summary {{ cursor: pointer; font-weight: 600; color: #345; }}
  #erd-info a {{ color: #9cf; }}
  .erd-btn {{ padding: 4px 12px; border: 1px solid #8899aa; border-radius: 6px; background: #fff; color: #345; font-size: 12px; cursor: pointer; }}
  #erdsvg.active {{ outline: 2px solid #1565C0; outline-offset: -2px; border-radius: 6px; }}
  .legend span {{ margin-right: 14px; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background: #16181d; color: #dde; }}
    .toc, .table-card {{ background: #1f2229; box-shadow: none; }}
    table.cols td {{ border-top-color: #2a2e37; }}
    .toc-t, .refby a {{ color: #9ab; }}
    .table-desc, .col-type, .col-info {{ color: #99a; }}
  }}
</style></head>
<body>
<header id="top">
  <h1>AFC Suite — Data Model (contract v0.1.0)</h1>
  <div class="muted">{n_tables} tables · generated from data_model/contracts/*.yaml — review comments patch the CONTRACTS, then regenerate.
  Derived views (not tables): v_customers_current · v_cdd_current · v_cdd_stale · v_risk_training_labels · v_beneficial_owners_current · v_ownership_structures_current · v_case_alerts · v_country_risk_current · v_country_designations_current · v_risk_factors_current · v_controls_quality_current · v_typologies_current · v_policies_current · v_sanctions_current · v_watchlists_current · v_pep_current · v_bwra_current</div>
</header>
<main>
{layer_map}
{diagram_html}
  <div class="toc">
    <div class="muted" style="margin-bottom:6px">Detail — by domain (authoring view):</div>
    <div class="legend" style="margin-bottom:8px">
      <span class="badge pk">PK</span> <span class="badge fk">FK → table</span>
      <span class="badge nn">NN</span> = NOT NULL <span class="badge pii">PII</span> = UC-tagged
      <span class="badge kind">KIND</span>: STATE mutable / EVENT append-only / SCD2 versioned / REFERENCE static or effective-dated
    </div>
    {"".join(toc)}
  </div>
  {"".join(sections)}
</main>
</body></html>"""


def main() -> None:
    contracts = load_contracts()
    tables = all_tables(contracts)
    validate(contracts, tables)
    DDL_OUT.mkdir(parents=True, exist_ok=True)
    ERD_OUT.parent.mkdir(parents=True, exist_ok=True)
    # clear any stale .sql from the previous format so ddl/ holds only the notebooks
    for old in DDL_OUT.glob("*.sql"):
        old.unlink()
    # one DDL notebook per domain (table-per-cell), then constraints + views notebooks.
    for c in contracts:
        out = DDL_OUT / f"{c['_order']}_{c['domain']}.py"
        out.write_text(emit_ddl_notebook(c, tables))
        print(f"wrote {out.relative_to(ROOT)}")
    for name, text in [("98_constraints.py", emit_constraints_notebook(contracts, tables)),
                       ("99_views.py", emit_views_notebook()),
                       ("97_pii_masks.py", emit_masks_notebook(contracts, tables))]:
        (DDL_OUT / name).write_text(text)
        print(f"wrote {(DDL_OUT / name).relative_to(ROOT)}")

    # NOTE: the synthetic-seed notebooks are generated separately (internal, accelerator-team only):
    #   python3 internal/synthetic_data/tools/generate_seed.py

    ERD_OUT.write_text(emit_erd(contracts, tables))
    print(f"wrote {ERD_OUT.relative_to(ROOT)}  ({len(tables)} tables)")


if __name__ == "__main__":
    main()
