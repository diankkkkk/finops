import subprocess, sys, os, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from materialize_schema import materialize

def test_replaces_token():
    assert materialize("FROM {{SCHEMA_FQN}}.t", "demo", "wealth_advisor") == "FROM demo.wealth_advisor.t"

def test_bare_schema_ref():
    assert materialize("CREATE SCHEMA IF NOT EXISTS {{SCHEMA_FQN}}", "demo", "wealth_advisor") == "CREATE SCHEMA IF NOT EXISTS demo.wealth_advisor"

def test_idempotent_no_token():
    assert materialize("FROM demo.wealth_advisor.t", "demo", "wealth_advisor") == "FROM demo.wealth_advisor.t"

def test_multiple_occurrences():
    assert materialize("{{SCHEMA_FQN}}.a {{SCHEMA_FQN}}.b", "c", "s") == "c.s.a c.s.b"
