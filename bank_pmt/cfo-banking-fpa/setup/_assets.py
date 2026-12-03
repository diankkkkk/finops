"""Single source of truth for every asset the demo creates.

Both `setup.py` and `teardown.py` import from here so the two can never drift:
whatever setup builds, teardown removes. Names mirror `databricks.yml`
(pipelines), the `scripts/train_*.py` + `deploy_supervisor_agent.py`
(models + serving endpoints), and `infra/fpa_demo/*.sql` (the catalog).

Catalog is overridable so setup/teardown can target any workspace:
  FPA_BANK_DEMO_UC_CATALOG=<catalog>  (defaults to the demo catalog)
"""

from __future__ import annotations

import os

# --- Unity Catalog -----------------------------------------------------------
# Everything the SQL DDL creates lives under one catalog, so a single
# `DROP CATALOG ... CASCADE` removes all schemas / tables / views / seed rows.
CATALOG = os.environ.get("FPA_BANK_DEMO_UC_CATALOG", "fpa_demo_v2")
SCHEMAS = ["bronze", "silver", "gold", "metrics", "models"]

# --- MLflow models + serving endpoints --------------------------------------
# (registered_model_name under {CATALOG}.models, serving endpoint name).
# Mirrors scripts/train_*.py and scripts/deploy_supervisor_agent.py.
MODELS: list[tuple[str, str]] = [
    ("nco_forecast", "fpa-bank-nco-forecast"),
    ("nim_forecast", "fpa-bank-nim-forecast"),
    ("acquisition_forecast", "fpa-bank-acquisition-forecast"),
    ("spend_forecast", "fpa-bank-spend-forecast"),
    ("rewards_forecast", "fpa-bank-rewards-forecast"),
    ("supervisor_agent", "fpa-bank-supervisor-agent"),
]

SERVING_ENDPOINTS: list[str] = [endpoint for _model, endpoint in MODELS]


def registered_model_names() -> list[str]:
    """Fully-qualified UC model names, e.g. fpa_demo_v2.models.nco_forecast."""
    return [f"{CATALOG}.models.{model}" for model, _endpoint in MODELS]


# --- Lakeflow (DLT) pipelines -----------------------------------------------
# The `name:` of each pipeline in databricks.yml. These are created by
# `databricks bundle deploy` and destroyed by `databricks bundle destroy`;
# teardown also deletes any left behind (orphans) by name as a safety net.
PIPELINE_NAMES: list[str] = [
    "fpa-bank-medallion-pipeline",
    "fpa-bank-channel-alerts-pipeline",
    "fpa-bank-nco-forecast-refresh",
    "fpa-bank-nim-forecast-refresh",
    "fpa-bank-acquisition-forecast-refresh",
    "fpa-bank-spend-forecast-refresh",
    "fpa-bank-rewards-forecast-refresh",
]

# --- MLflow experiments ------------------------------------------------------
# Created under the caller's /Users home by scripts/train_*.py +
# deploy_supervisor_agent.py (experiment_root(ws) + these leaf names).
EXPERIMENT_LEAF_NAMES: list[str] = [
    "fpa-bank-demo-v2-nco-forecast",
    "fpa-bank-demo-v2-nim-forecast",
    "fpa-bank-demo-v2-acquisition-forecast",
    "fpa-bank-demo-v2-spend-forecast",
    "fpa-bank-demo-v2-rewards-forecast",
    "fpa-bank-demo-v2-supervisor-agent",
]
