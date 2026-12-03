# Databricks notebook source
# MAGIC %md
# MAGIC # Risk Engine — DRAFT a BWRA narrative (agent-assembled, RSK-001 / AMLR Art. 10)
# MAGIC The AGENT half of the BWRA publication (the PRD's agent-assembles / human-approves pattern). Reads
# MAGIC the latest computed `governance.bwra_assessments` snapshot for a scope and calls `ai_query` to draft
# MAGIC a narrative from ONLY the groundable book data. The AMLR Art. 10 sections the snapshot cannot ground —
# MAGIC Union/National RA incorporation, inventory-level product/channel risk, TFS/PF — are returned as
# MAGIC `flagged_gaps` for the MLRO to complete, NEVER fabricated. Writes one append-only
# MAGIC `audit.bwra_narrative_drafts` row (a machine trace — NOT a publication). The MLRO ratifies a draft
# MAGIC into `governance.bwra_publications` via the SEPARATE, human-gated `bwra_ratify.py`. Fail-closed on
# MAGIC no snapshot and on an ai_query error (a fabricated narrative is worse than none).

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
dbutils.widgets.text("scope", "entity", "entity | group")
dbutils.widgets.text("scope_entity_id", "ENTITY", "opaque id of the assessed entity/group")
dbutils.widgets.text("model_endpoint", "databricks-claude-sonnet-4-5", "ai_query serving endpoint")
catalog = dbutils.widgets.get("catalog")
scope = dbutils.widgets.get("scope")
scope_entity_id = dbutils.widgets.get("scope_entity_id")
model_endpoint = dbutils.widgets.get("model_endpoint").strip()
if not model_endpoint:
    raise RuntimeError("bwra_draft: model_endpoint is required (the ai_query drafting endpoint)")

# risk_engine is provided by the afc-risk-engine wheel on this job's serverless env.
import json

from risk_engine.bwra import narrative, read, write

# COMMAND ----------
assessment = read.read_latest_assessment(spark, catalog, scope=scope, scope_entity_id=scope_entity_id)
if assessment is None:
    raise RuntimeError(
        f"bwra_draft: no computed BWRA snapshot for scope={scope}/{scope_entity_id} in "
        f"{catalog}.governance.bwra_assessments — run afc_risk_engine_bwra (compute) first (fail-closed)")

aid = assessment["bwra_assessment_id"]
prompt = narrative.build_prompt(assessment)
print(f"Drafting narrative for bwra_assessment_id={aid} "
      f"(residual={assessment['overall_residual']} {assessment['overall_classification']}, "
      f"{assessment['customers_assessed']} assessed) via {model_endpoint}")

# COMMAND ----------
# ai_query with a structured responseFormat (from narrative.RESPONSE_SCHEMA_DDL — single source) —
# failOnError omitted so a model error fails the run loud (fail-closed: no silent fallback narrative).
# The single-row temp keeps the prompt off the SQL text. ai_query allows one top-level field, so the
# payload is a single `draft` struct we unwrap.
spark.createDataFrame([(prompt,)], "prompt STRING").createOrReplaceTempView("_bwra_draft_prompt")
resp = spark.sql(f"""
    SELECT ai_query(
        '{model_endpoint}',
        prompt,
        responseFormat => '{narrative.RESPONSE_SCHEMA_DDL}',
        modelParameters => named_struct('temperature', 0.1)
    ) AS out
    FROM _bwra_draft_prompt
""").collect()[0]["out"]

# ai_query with a JSON responseFormat returns the structured result as a JSON STRING. The single-field
# `draft` wrapper the DDL requires is flattened away in the output, so narrative/flagged_gaps land at the
# top level — read defensively (unwrap `draft` if the model kept it, else read the object directly).
parsed = json.loads(resp)
draft = parsed.get("draft", parsed)
drafted_narrative = draft["narrative"]
flagged = [{"section": g["section"], "reason": g["reason"]} for g in (draft.get("flagged_gaps") or [])]
if not drafted_narrative or not drafted_narrative.strip():
    raise RuntimeError("bwra_draft: ai_query returned an empty narrative — fail-closed (no draft written)")

# COMMAND ----------
did = write.write_draft(
    spark, catalog,
    bwra_assessment_id=aid, scope=scope, scope_entity_id=scope_entity_id,
    narrative=drafted_narrative, flagged_gaps={"gaps": flagged},
    model_endpoint=model_endpoint, drafted_by="afc_risk_engine_bwra_draft",
)
print(f"BWRA DRAFT WRITTEN — draft_id={did} (assessment {aid})")
print(f"  flagged_gaps for the MLRO: {[g['section'] for g in flagged]}")
print("\n--- DRAFT NARRATIVE ---\n")
print(drafted_narrative)

# COMMAND ----------
# exit() in its OWN cell — dbutils.notebook.exit() terminates immediately and can truncate stdout from
# the cell it runs in, so the prints above must be in a PRIOR cell to be shown.
dbutils.notebook.exit(did)
