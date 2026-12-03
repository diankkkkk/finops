"""Which seed the history in the catalog came from, and whether its test window is a fresh holdout (D1, D3).

generate_history stamps transaction.authorization with the config seed. T4 compares that stamp with the
config: history from the configured fresh seed is `fresh`; anything else (history generated before the
stamp existed, or from an older seed) is the window the knob, the margin and the cohort were tuned on,
`reused_after_tuning`. The config alone cannot say this, since it changes before the regenerate runs.
"""
SEED_PROPERTY = "fraud_demo.generator_seed"
FRESH = "fresh"
REUSED = "reused_after_tuning"


def status(cfg, data_seed):
    """holdout_status for fraud_ops.gate_run; data_seed is the stamped seed (str or int) or None."""
    fresh = cfg.get("holdout", {}).get("status") == "fresh_seed"
    return FRESH if fresh and data_seed is not None and int(data_seed) == int(cfg["seed"]) else REUSED


def read_seed(spark, table):
    """The stamped seed on `table`, or None."""
    rows = [r for r in spark.sql(f"SHOW TBLPROPERTIES {table}").collect() if r["key"] == SEED_PROPERTY]
    return rows[0]["value"] if rows else None
