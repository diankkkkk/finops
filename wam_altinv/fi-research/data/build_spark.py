#!/usr/bin/env python3
"""Spark-native build of the fi-research demo SQL layers (DAB job task).

Faithful on-platform equivalent of the local ``run_sql.py`` flow: it reads the
same ``data/sql/d*.sql`` generators, applies the same ``{{ns}}`` / ``{{vol}}`` /
``{{demo_as_of}}`` / ``{{start_date}}`` placeholder substitution from
``config.py``, executes every statement through ``spark.sql`` in dependency
order (D1 -> D10), then runs the story-check assertion gate and fails the task
if any assertion reports FAIL.

The local, human-verified rebuild path is still ``setup.sh`` (run_sql.py via the
SQL Statement API); this module is the version the ``fi_research_data_build``
bundle job runs on serverless compute.

Parameters (task ``parameters`` -- all optional, fall back to config defaults):
  --catalog X --schema Y --demo_as_of YYYY-MM-DD --start_date YYYY-MM-DD
"""
import os
import sys

# Map CLI params -> FI_* env vars BEFORE importing config (config reads env at
# import time to build the placeholder substitution map).
_ARGMAP = {
    "--catalog": "FI_CATALOG",
    "--schema": "FI_SCHEMA",
    "--demo_as_of": "FI_DEMO_AS_OF",
    "--start_date": "FI_START_DATE",
}
_it = iter(sys.argv[1:])
for _k in _it:
    if _k in _ARGMAP:
        os.environ[_ARGMAP[_k]] = next(_it)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402
from run_sql import split_statements  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

spark = SparkSession.builder.getOrCreate()
SQL_DIR = os.path.join(HERE, "sql")

# Generators in strict dependency order (mirrors setup.sh / INSTALLATION.md).
BUILD_ORDER = [
    "d1_dim_issuer", "d1_dim_bond", "d1_dim_date", "d1_dim_strategy_benchmark",
    "d2_bronze_macro_daily", "d2_bronze_fomc",
    "d3_silver_issuer_spread_daily", "d3_bronze_fundamentals_quarterly",
    "d3_rating_actions_case_studies", "d3_supporting",
    "d4_bronze_documents",
    "d5_extracted_sentiment", "d5_events_agreement_features",
    "d6_factor_model", "d6_watchlist_backtest",
    "d7_experiments",
    "d8_strategy_book", "d8_metrics_drift",
    "d9_inputs", "d9_optimizer",
    "d10_narrative", "d10_alerts_citations",
]
CHECKS = [f"d{i}_story_checks" for i in range(1, 11)] + ["story_assertions"]


def _statements(name):
    with open(os.path.join(SQL_DIR, name + ".sql")) as f:
        return split_statements(config.apply(f.read()))


def main():
    print(f"Building {config.NS} (demo_as_of={config.DEMO_AS_OF})")
    for name in BUILD_ORDER:
        print(f"  build -> {name}")
        for stmt in _statements(name):
            spark.sql(stmt)

    print("Running story-check gate ...")
    failures = 0
    for chk in CHECKS:
        for stmt in _statements(chk):
            for row in spark.sql(stmt).collect():
                vals = [str(v) for v in row.asDict().values()]
                if any("FAIL" in v for v in vals):
                    failures += 1
                    print("  FAIL: " + " | ".join(vals))
    if failures:
        raise SystemExit(f"story-check gate failed: {failures} assertion(s)")
    print("story-check gate passed")


if __name__ == "__main__":
    main()
