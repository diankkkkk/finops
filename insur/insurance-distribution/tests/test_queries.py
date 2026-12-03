import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "app"))
from config.queries import QueryConfig

YAML = os.path.join(os.path.dirname(__file__), "..", "src", "app", "queries.yaml")

def _cfg(monkeypatch, suffix="", warehouse="wh-from-env"):
    monkeypatch.setenv("CATALOG_NAME", "financial_services")
    monkeypatch.setenv("SCHEMA_NAME", "insurance_distribution")
    monkeypatch.setenv("TABLE_SUFFIX", suffix)
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", warehouse)
    return QueryConfig(config_path=YAML)

def test_prod_tables_have_no_suffix(monkeypatch):
    sql = _cfg(monkeypatch, suffix="").get_agent_data_sql()
    assert "financial_services.insurance_distribution.agent" in sql
    assert "agent_dev" not in sql

def test_dev_tables_get_suffix(monkeypatch):
    sql = _cfg(monkeypatch, suffix="_dev").get_agent_data_sql()
    assert "financial_services.insurance_distribution.agent_dev" in sql

def test_warehouse_id_from_env(monkeypatch):
    assert _cfg(monkeypatch, warehouse="wh-123").get_warehouse_id() == "wh-123"

def test_query_params_still_work(monkeypatch):
    sql = _cfg(monkeypatch, suffix="_dev").get_request_queue_sql("Jane Doe")
    assert "agent_dev" in sql and "'Jane Doe'" in sql
