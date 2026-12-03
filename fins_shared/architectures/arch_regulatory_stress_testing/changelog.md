# Changelog — arch_regulatory_stress_testing

## v2026.06 (2026-06-08) — initial

- First authored. Anchored to Morgan Stanley CCAR Phase I (UCO `aAvVp000000UUzxKAG`) as the seed kit.
- Pattern: SAS Grid + legacy DW + custom Central Execution Service + Excel overlays → Databricks Workflows (model DAG) + Lakeflow LDP (data pipelines) + MLflow PyFunc + Unity Catalog with run-time input locking + scenario fan-out on Spark.
- Outcome Map cells served (primary): Sellside › Risk Management › Stress Testing & VaR; Sellside › Compliance & Regulatory › Regulatory Reporting (FR Y-14A pipeline).
- Created in response to arch matcher scoring all 3 prior catalog entries below 60 against MS CCAR — the matcher correctly recommended create-new.
