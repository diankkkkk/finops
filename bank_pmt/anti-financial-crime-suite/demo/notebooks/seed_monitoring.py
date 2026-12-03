# Databricks notebook source
"""Seed the deterministic Walter relationship transaction history used for acceptance."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

dbutils.widgets.text("catalog", "afc_demo", "Target catalog")
catalog = dbutils.widgets.get("catalog")

# --- single-schema physical layout adapter (mirrors agent_framework.schema) -------------------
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
           "reporting": "reporting_", "governance": "governance_", "agent_ledger": "agent_ledger_",
           "agent_ledger_pg": "pg_", "investigations_demo": "inv_", "reporting_demo": "rep_"}
def _fq(schema, table):
    """Single-mode-aware fully-qualified name (mirrors agent_framework.schema.fq)."""
    if _single:
        return f"{catalog}.{_demo_schema}.{_PREFIX[schema]}{table}"
    return f"{catalog}.{schema}.{table}"

typology_version_id = "TYP-042-2026-08-V1"
spark.sql(f"""
MERGE INTO {_fq('reference', 'typologies')} t
USING (SELECT '{typology_version_id}' typology_version_id, 'TYP-042' typology_id) s
ON t.typology_version_id=s.typology_version_id
WHEN NOT MATCHED THEN INSERT (typology_version_id,typology_id,typology_name,typology_description,
 typology_category,risk_indicators,detection_rules,effective_from,effective_to)
VALUES (s.typology_version_id,s.typology_id,'Related-party round-tripping',
 'Round-tripping through a cash-intensive business and non-profit conduit','ml',
 'Closed related-party cycles; sub-threshold cash; increasing amplitude; compressed cycle time',
 'Relationship XGBoost champion over governed graph features',TIMESTAMP'2026-08-01 00:00:00',NULL)
""")

policy_id = "POL-MONITORING-DISPOSITION-2026-08"
spark.sql(f"""
MERGE INTO {_fq('reference', 'policies')} t
USING (SELECT '{policy_id}' policy_id) s ON t.policy_id=s.policy_id
WHEN NOT MATCHED THEN INSERT (policy_id,policy_type,policy_version,policy_text,published_by,effective_from,effective_to)
VALUES (s.policy_id,'approval_rules','monitoring-2026.08-v1',
 'A verified cross-entity round-tripping alert is escalated to investigations.',
 'afc.platform',TIMESTAMP'2026-08-01 00:00:00',NULL)
""")

start = datetime(2026, 5, 25, 9, tzinfo=timezone.utc)
rows = []
jitter = ["0", ".05", "-.06", ".03", "-.04", ".07", "-.02", ".04", "-.05",
          ".06", "-.03", ".02", "-.06", ".08", "-.02", ".05", "-.04", ".03", "0"]
for i in range(19):
    # Deterministic local variation avoids an implausibly perfect synthetic ramp while preserving
    # the planted first-to-last trend and 11d -> 3d compression.
    opened = start + timedelta(days=5 * i)
    duration = 11 - (8 * i / 18)
    scale = Decimal("1.0") + Decimal(i) * Decimal("0.085") + Decimal(jitter[i])
    rows.extend([
        (f"TM-WALTER-{i:02d}-A", "ORG-US-2207", "ORG-US-0417", "domestic",
         (Decimal("5350") * scale).quantize(Decimal("0.01")), "USD", "A1A Car Wash LLC",
         "Blue Sky Trust Inc.", "US", "US", "api", opened),
        (f"TM-WALTER-{i:02d}-B", "ORG-US-0417", "CUST-US-4471902", "domestic",
         (Decimal("2600") * scale).quantize(Decimal("0.01")), "USD", "Blue Sky Trust Inc.",
         "Walter Hartwell White", "US", "US", "online", opened + timedelta(days=duration / 2)),
        (f"TM-WALTER-{i:02d}-C", "CUST-US-4471902", "ORG-US-2207", "domestic",
         (Decimal("2850") * scale).quantize(Decimal("0.01")), "USD", "Walter Hartwell White",
         "A1A Car Wash LLC", "US", "US", "online", opened + timedelta(days=duration)),
    ])
for i in range(26):
    amount = Decimal("9620") + Decimal(i % 5) * Decimal("70") if i < 25 else Decimal("7200")
    rows.append((f"TM-WALTER-CASH-{i:02d}", "ORG-US-2207", None, "cash", amount, "USD",
                 "Cash depositor", "A1A Car Wash LLC", "US", "US", "branch",
                 start + timedelta(days=i * 3, hours=i % 3)))

schema = "transaction_id string, customer_id string, counterparty_customer_id string, transaction_type string, amount decimal(18,2), currency string, originator_name string, beneficiary_name string, originator_country string, beneficiary_country string, transaction_channel string, event_ts timestamp"
source = spark.createDataFrame(rows, schema=schema)
source.createOrReplaceTempView("monitoring_seed_transactions")
spark.sql(f"""
MERGE INTO {_fq('silver', 'transactions')} t USING monitoring_seed_transactions s
ON t.transaction_id=s.transaction_id
WHEN MATCHED THEN UPDATE SET t.amount=s.amount,t.event_ts=s.event_ts
WHEN NOT MATCHED THEN INSERT (transaction_id,customer_id,counterparty_customer_id,transaction_type,
 amount,currency,originator_name,beneficiary_name,originator_country,beneficiary_country,
 transaction_channel,event_ts)
VALUES (s.transaction_id,s.customer_id,s.counterparty_customer_id,s.transaction_type,s.amount,s.currency,
 s.originator_name,s.beneficiary_name,s.originator_country,s.beneficiary_country,s.transaction_channel,s.event_ts)
""")
print(f"Seeded {len(rows)} idempotent monitoring transactions")
