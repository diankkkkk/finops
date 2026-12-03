"""Tests for the physical schema layout resolver (agent_framework.schema).

Run: ``python3 -m pytest libs/tests/test_schema_resolver.py``.
"""
from __future__ import annotations

import pytest

from agent_framework import schema as s

MULTI = {"SCHEMA_MODE": "multi"}
SINGLE = {"SCHEMA_MODE": "single", "DEMO_SCHEMA": "anti_financial_crime_suite"}


def test_multi_is_default_when_unset():
    assert s.schema_mode({}) == "multi"
    assert not s.is_single({})


def test_multi_leaves_names_unchanged():
    assert s.fq("bank_pmt", "silver", "transactions", env=MULTI) == "bank_pmt.silver.transactions"
    assert s.fq("bank_pmt", "gold", env=MULTI) == "bank_pmt.gold"
    assert s.physical_schema("reference", env=MULTI) == "reference"
    assert s.physical_table("silver", "transactions", env=MULTI) == "transactions"


def test_single_folds_schema_into_prefix():
    assert (s.fq("bank_pmt", "silver", "transactions", env=SINGLE)
            == "bank_pmt.anti_financial_crime_suite.silver_transactions")
    assert (s.fq("bank_pmt", "gold", "alerts", env=SINGLE)
            == "bank_pmt.anti_financial_crime_suite.gold_alerts")
    # schema-level reference collapses to the one physical schema
    assert s.fq("bank_pmt", "reference", env=SINGLE) == "bank_pmt.anti_financial_crime_suite"


def test_single_demo_and_lakebase_prefixes():
    assert (s.fq("bank_pmt", "investigations_demo", "cases", env=SINGLE)
            == "bank_pmt.anti_financial_crime_suite.inv_cases")
    assert (s.fq("bank_pmt", "reporting_demo", "sar_filing", env=SINGLE)
            == "bank_pmt.anti_financial_crime_suite.rep_sar_filing")
    assert (s.fq("bank_pmt", "agent_ledger_pg", "agent_summary", env=SINGLE)
            == "bank_pmt.anti_financial_crime_suite.pg_agent_summary")


def test_single_requires_demo_schema():
    with pytest.raises(RuntimeError):
        s.demo_schema({"SCHEMA_MODE": "single"})
    with pytest.raises(RuntimeError):
        s.fq("bank_pmt", "silver", "transactions", env={"SCHEMA_MODE": "single"})


def test_unknown_logical_schema_fails_loud_in_single():
    with pytest.raises(KeyError):
        s.physical_table("nonesuch", "t", env=SINGLE)


def test_remap_sql_multi_is_noop():
    sql = "SELECT * FROM bank_pmt.silver.transactions"
    assert s.remap_sql(sql, "bank_pmt", env=MULTI) == sql


def test_remap_sql_rewrites_core_schema_refs():
    sql = "CREATE TABLE bank_pmt.silver.transactions (id STRING)"
    assert s.remap_sql(sql, "bank_pmt", env=SINGLE) == (
        "CREATE TABLE `bank_pmt`.`anti_financial_crime_suite`.`silver_transactions` (id STRING)")


def test_remap_sql_handles_backticked_and_multiple_refs():
    sql = ("ALTER TABLE `bank_pmt`.`gold`.`alerts` ADD CONSTRAINT fk FOREIGN KEY (case_id) "
           "REFERENCES bank_pmt.gold.cases (case_id)")
    out = s.remap_sql(sql, "bank_pmt", env=SINGLE)
    assert "`bank_pmt`.`anti_financial_crime_suite`.`gold_alerts`" in out
    assert "`bank_pmt`.`anti_financial_crime_suite`.`gold_cases`" in out


def test_remap_sql_leaves_bare_schema_in_comments_untouched():
    # a comment mentioning "silver.transactions" without the catalog prefix must not be rewritten
    sql = "CREATE TABLE bank_pmt.gold.alerts (id STRING) COMMENT 'derived from silver.transactions'"
    out = s.remap_sql(sql, "bank_pmt", env=SINGLE)
    assert "derived from silver.transactions" in out
    assert "`bank_pmt`.`anti_financial_crime_suite`.`gold_alerts`" in out


def test_remap_sql_does_not_touch_other_catalogs():
    sql = "SELECT * FROM other_cat.silver.transactions"
    assert s.remap_sql(sql, "bank_pmt", env=SINGLE) == sql
