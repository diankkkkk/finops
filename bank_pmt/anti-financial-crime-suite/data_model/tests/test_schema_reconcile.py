"""Unit tests for the schema-reconcile diff — the safety-critical logic that decides which contract
changes are auto-applied (additive) vs refused (breaking). Pure, no Spark.

The Spark side (reconcile_table) is exercised end-to-end when the DDL notebook runs on a live
catalog; these tests pin the DECISION logic that governs whether a deploy is safe.

Run: python3 tests/test_schema_reconcile.py   (or pytest)
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import generate_ddl_erd_from_contracts as generate  # noqa: E402

diff = generate.schema_diff


def _cols(*specs):
    # specs: (name, type[, not_null])
    return [{"name": n, "type": t, "not_null": (nn[0] if nn else False), "comment": ""}
            for n, t, *nn in specs]


def test_no_change_is_noop():
    exp = _cols(("id", "STRING", True), ("amount", "DECIMAL(18,2)"))
    actual = {"id": "STRING", "amount": "DECIMAL(18,2)"}
    added, dropped, retyped = diff(exp, actual)
    assert added == [] and dropped == [] and retyped == []


def test_new_column_is_additive():
    exp = _cols(("id", "STRING", True), ("new_col", "STRING"))
    actual = {"id": "STRING"}
    added, dropped, retyped = diff(exp, actual)
    assert [c["name"] for c in added] == ["new_col"]
    assert dropped == [] and retyped == []


def test_type_normalization_no_false_positive():
    # DESCRIBE returns lowercased 'decimal(3,2)'; contract has 'DECIMAL(3,2)' — must NOT flag retype
    exp = _cols(("score", "DECIMAL(3,2)", True))
    actual = {"score": "decimal(3,2)"}
    added, dropped, retyped = diff(exp, actual)
    assert added == [] and dropped == [] and retyped == []


def test_type_alias_no_false_positive():
    # Spark stores type ALIASES under a canonical name: a contract column typed LONG is stored as
    # bigint (INTEGER→int, NUMERIC→decimal, REAL→float likewise). DESCRIBE returns the canonical
    # form, so the diff must canonicalize aliases or it wrongly flags a fresh table as retyped —
    # the false-positive that failed the agent_ledger DDL job on its first run.
    exp = _cols(("total_tokens", "LONG"), ("n", "INTEGER"), ("spans", "ARRAY<LONG>"))
    actual = {"total_tokens": "bigint", "n": "int", "spans": "array<bigint>"}
    added, dropped, retyped = diff(exp, actual)
    assert added == [] and dropped == [] and retyped == []


def test_dropped_column_is_breaking():
    exp = _cols(("id", "STRING", True))
    actual = {"id": "STRING", "legacy_col": "STRING"}
    added, dropped, retyped = diff(exp, actual)
    assert dropped == ["legacy_col"]         # flagged breaking (rename/drop)
    assert added == [] and retyped == []


def test_retyped_column_is_breaking():
    exp = _cols(("amount", "DECIMAL(18,2)", True))
    actual = {"amount": "STRING"}
    added, dropped, retyped = diff(exp, actual)
    assert retyped == [("amount", "string", "decimal(18,2)")]
    assert added == [] and dropped == []


def test_rename_shows_as_drop_plus_add():
    # a rename is a drop of the old name + an add of the new — both surface, so it's caught as breaking
    exp = _cols(("id", "STRING", True), ("country_of_residence", "STRING"))
    actual = {"id": "STRING", "residence_country": "STRING"}
    added, dropped, retyped = diff(exp, actual)
    assert [c["name"] for c in added] == ["country_of_residence"]
    assert dropped == ["residence_country"]


def test_the_actual_risk_engine_change_is_purely_additive():
    # the exact change this branch made to customer_risk_profiles: 4 new columns, nothing else touched.
    # This is what makes it safe to redeploy over an existing catalog.
    old = {"risk_profile_id": "string", "customer_id": "string", "risk_score": "decimal(3,2)",
           "controls_quality": "decimal(3,2)", "scoring_model_version": "string",
           "risk_factors_version": "string", "country_risk_id": "string", "scored_at": "timestamp"}
    new = _cols(
        ("risk_profile_id", "STRING", True), ("customer_id", "STRING", True),
        ("risk_score", "DECIMAL(3,2)", True), ("controls_quality", "DECIMAL(3,2)", True),
        ("scoring_model_version", "STRING", True), ("scoring_role", "STRING", True),
        ("risk_factors_version", "STRING", True), ("risk_category_weights_version", "STRING", True),
        ("controls_quality_version", "STRING", True), ("country_risk_id", "STRING"),
        ("score_completeness", "DECIMAL(4,3)"), ("scored_at", "TIMESTAMP", True))
    added, dropped, retyped = diff(new, old)
    assert set(c["name"] for c in added) == {
        "scoring_role", "risk_category_weights_version", "controls_quality_version", "score_completeness"}
    assert dropped == [] and retyped == []    # nothing breaking — safe additive deploy


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"pass  {fn.__name__}")
    print(f"\nALL {len(fns)} SCHEMA-RECONCILE TESTS PASSED")
