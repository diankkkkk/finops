"""Single source of truth for the FI demo data pipeline.

Every generator and run_sql.py reads from here, so migrating to a new workspace
is a config change (or env vars), not a find/replace. Post-D11 these same values
become databricks.yml bundle variables / job parameters for `bundle deploy`.

Override any value via environment variable (FI_CATALOG, FI_SCHEMA, etc.).
"""
import os

CATALOG      = os.environ.get("FI_CATALOG", "state_street_demo_catalog")
SCHEMA       = os.environ.get("FI_SCHEMA", "fi_demo")
WAREHOUSE_ID = os.environ.get("FI_WAREHOUSE_ID", "747ac11320499d14")
PROFILE      = os.environ.get("FI_PROFILE", "state-street-demo")
DEMO_AS_OF   = os.environ.get("FI_DEMO_AS_OF", "2026-06-03")   # the demo "today"
START_DATE   = os.environ.get("FI_START_DATE", "2023-01-01")   # history start

# derived
NS  = f"{CATALOG}.{SCHEMA}"                 # fully-qualified schema, e.g. cat.fi_demo
VOL = f"/Volumes/{CATALOG}/{SCHEMA}"        # UC volume base path

# placeholder -> value map applied to SQL text by run_sql.py
SUBST = {
    "{{ns}}":         NS,
    "{{cat}}":        CATALOG,
    "{{schema}}":     SCHEMA,
    "{{vol}}":        VOL,
    "{{demo_as_of}}": DEMO_AS_OF,
    "{{start_date}}": START_DATE,
}


def apply(text: str) -> str:
    for k, v in SUBST.items():
        text = text.replace(k, v)
    return text
