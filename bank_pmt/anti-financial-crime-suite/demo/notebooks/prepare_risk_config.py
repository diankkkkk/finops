# Databricks notebook source
# MAGIC %md
# MAGIC # Publish the demo controls-quality assessment
# MAGIC Publishes a new effective-dated methodology version when the catalog still has the legacy
# MAGIC composite-only baseline. Existing versions remain immutable except for closing their validity.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_demo", "Demo catalog")
catalog = dbutils.widgets.get("catalog").strip()
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
_single = (dbutils.widgets.get("schema_mode").strip() or "multi") == "single"
_demo_schema = dbutils.widgets.get("demo_schema").strip()
import os as _os
_os.environ["SCHEMA_MODE"] = dbutils.widgets.get("schema_mode").strip() or "multi"
_os.environ["DEMO_SCHEMA"] = _demo_schema
if _single and not _demo_schema:
    raise ValueError("schema_mode=single requires demo_schema")
_PREFIX = {"silver": "silver_", "gold": "gold_", "reference": "reference_", "audit": "audit_",
           "reporting": "reporting_", "governance": "governance_", "agent_ledger": "agent_ledger_"}
def _fq(schema, table):
    """Single-mode-aware fully-qualified name (mirrors agent_framework.schema.fq)."""
    if _single:
        return f"{catalog}.{_demo_schema}.{_PREFIX[schema]}{table}"
    return f"{catalog}.{schema}.{table}"
if not catalog:
    raise RuntimeError("catalog is required")

# COMMAND ----------
from decimal import Decimal
from pyspark.sql import functions as F

methodology_version = "2026.08-v4-investigations-preserve-onboarding"
baseline_methodology_version = "2026.07-v1"
category_weights = {
    "retail_sme": {"customer": "0.30", "product": "0.15", "channel": "0.15", "geography": "0.40"},
    "wealth": {"customer": "0.40", "product": "0.15", "channel": "0.15", "geography": "0.30"},
    "corporate": {"customer": "0.30", "product": "0.25", "channel": "0.15", "geography": "0.30"},
}
methodology_exists = spark.sql(
    f"SELECT count(*) AS count FROM {_fq('reference', 'risk_factor_versions')} "
    f"WHERE risk_factors_version = '{methodology_version}'"
).first()["count"]
if methodology_exists == 0:
    spark.createDataFrame(
        [(methodology_version,
          "Added evidence-derived investigation factors without changing onboarding scores",
          "accelerator")],
        ["risk_factors_version", "change_description", "published_by"],
    ).withColumn("effective_from", F.current_timestamp()).withColumn(
        "effective_to", F.lit(None).cast("timestamp")
    ).writeTo(f"{_fq('reference', 'risk_factor_versions')}").append()

base_factor_count = spark.sql(
    f"SELECT count(*) AS count FROM {_fq('reference', 'risk_factors')} "
    f"WHERE risk_factors_version = '{methodology_version}' "
    "AND factor_name NOT LIKE 'investigation_%'"
).first()["count"]
if base_factor_count == 0:
    baseline_count = spark.sql(
        f"SELECT count(*) AS count FROM {_fq('reference', 'risk_factor_versions')} "
        f"WHERE risk_factors_version = '{baseline_methodology_version}'"
    ).first()["count"]
    if baseline_count != 1:
        raise RuntimeError(f"Required onboarding baseline {baseline_methodology_version} is missing")
    spark.sql(f"""
INSERT INTO {_fq('reference', 'risk_factors')}
SELECT concat(risk_factor_id, '-202608v3inv'), '{methodology_version}', segment, factor_category,
       factor_name, factor_weight, scoring_logic
FROM {_fq('reference', 'risk_factors')}
WHERE risk_factors_version = '{baseline_methodology_version}'
""")

# The maximum contract-valid relative weight makes multiple confirmed findings decisive. These
# factors do not affect onboarding: every corresponding input is None and is renormalized out.
investigation_factors = [
        ("customer", "investigation_confirmed_alias", "9.9999",
         "Investigation confirmed that the subject used an undisclosed alias"),
        ("customer", "investigation_undisclosed_beneficial_owner", "9.9999",
         "Investigation established an undeclared beneficial owner"),
        ("product", "investigation_source_of_funds_variance", "9.9999",
         "Unexplained transaction flow divided by declared source-of-funds volume, capped at one"),
        ("channel", "investigation_structuring_pattern", "9.9999",
         "Monitoring confidence for repeated sub-threshold structuring, normalized zero to one"),
        ("channel", "investigation_related_party_round_tripping", "9.9999",
         "Investigation established circular flows among related parties"),
        ("geography", "investigation_related_party_network", "9.9999",
         "Investigation established a multi-account related-party payment-network nexus"),
]
investigation_factor_count = spark.sql(
    f"SELECT count(*) AS count FROM {_fq('reference', 'risk_factors')} "
    f"WHERE risk_factors_version = '{methodology_version}' AND factor_name LIKE 'investigation_%'"
).first()["count"]
if investigation_factor_count == 0:
    spark.createDataFrame(
        [(f"RF-{segment}-{category}-{name}-202608v3inv", methodology_version, segment,
          category, name, Decimal(weight), logic)
         for segment in category_weights
         for category, name, weight, logic in investigation_factors],
        ["risk_factor_id", "risk_factors_version", "segment", "factor_category",
         "factor_name", "factor_weight", "scoring_logic"],
    ).writeTo(f"{_fq('reference', 'risk_factors')}").append()
weight_count = spark.sql(
    f"SELECT count(*) AS count FROM {_fq('reference', 'risk_category_weights')} "
    f"WHERE risk_factors_version = '{methodology_version}'"
).first()["count"]
if weight_count == 0:
    spark.createDataFrame(
        [(f"RCW-{segment}-{category}-202608v3inv", methodology_version, segment, category, Decimal(weight))
         for segment, weights in category_weights.items() for category, weight in weights.items()],
        ["risk_category_weights_version", "risk_factors_version", "segment", "factor_category",
         "category_weight"],
    ).writeTo(f"{_fq('reference', 'risk_category_weights')}").append()
spark.sql(
    f"UPDATE {_fq('reference', 'risk_factor_versions')} SET effective_to = current_timestamp() "
    f"WHERE effective_to IS NULL AND risk_factors_version <> '{methodology_version}'"
)
print(f"Risk methodology {methodology_version} is complete and current")

version = "2026.08-controls-v5-investigations"
components = [
    ("governance", Decimal("2.35"), Decimal("0.15")),
    ("cdd_policies", Decimal("2.55"), Decimal("0.20")),
    ("transaction_monitoring", Decimal("3.00"), Decimal("0.20")),
    ("suspicious_activity_reporting", Decimal("2.75"), Decimal("0.15")),
    ("record_keeping", Decimal("2.45"), Decimal("0.10")),
    ("staff_training", Decimal("2.60"), Decimal("0.10")),
    ("internal_audit", Decimal("2.85"), Decimal("0.10")),
]
composite = sum((score * weight for _, score, weight in components), Decimal("0")).quantize(Decimal("0.01"))

existing = spark.sql(
    f"SELECT count(*) AS count FROM {_fq('reference', 'controls_quality_components')} "
    f"WHERE controls_quality_version = '{version}'"
).first()["count"]
if existing == 0:
    spark.sql(
        f"UPDATE {_fq('reference', 'controls_quality')} SET effective_to = current_timestamp() "
        "WHERE effective_to IS NULL"
    )
    spark.createDataFrame(
        [(version, composite,
          "Restored validated onboarding baseline while investigation evidence raises inherent risk",
          "accelerator")],
        ["controls_quality_version", "controls_quality_score", "change_description", "published_by"],
    ).withColumn("effective_from", F.current_timestamp()).withColumn(
        "effective_to", F.lit(None).cast("timestamp")
    ).writeTo(f"{_fq('reference', 'controls_quality')}").append()
    spark.createDataFrame(
        [(f"CQC-{index:02d}-{version}", version, domain, score, weight)
         for index, (domain, score, weight) in enumerate(components, start=1)],
        ["controls_quality_component_id", "controls_quality_version", "control_domain",
         "control_domain_score", "control_domain_weight"],
    ).writeTo(f"{_fq('reference', 'controls_quality_components')}").append()
    print(f"Published controls-quality version {version}: {composite}")
else:
    print(f"Controls-quality version {version} already exists")
