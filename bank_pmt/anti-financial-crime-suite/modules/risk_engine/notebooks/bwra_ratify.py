# Databricks notebook source
# MAGIC %md
# MAGIC # Risk Engine — RATIFY a BWRA draft into the record of account (RSK-001 / AMLR Art. 10)
# MAGIC The HUMAN half of the BWRA publication (rule-7 machine/human split). An MLRO reviews an
# MAGIC agent-drafted narrative (`audit.bwra_narrative_drafts`, from `bwra_draft.py`), completes the sections
# MAGIC the agent flagged as ungroundable (Union/National RA incorporation, inventory-level product/channel
# MAGIC risk, TFS/PF — passed here as the final `narrative`), and ratifies it into
# MAGIC `governance.bwra_publications`. That table is `reference_effective` and structurally approved-only:
# MAGIC a row here IS the sign-off, there is no persisted draft, and the supersede partitions by scope so
# MAGIC exactly one publication is current per scope. Run MANUALLY per publication — deliberately NOT a
# MAGIC downstream task of the draft job (a human gate cannot be automatic). Fail-closed on a missing draft.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
dbutils.widgets.text("draft_id", "", "audit.bwra_narrative_drafts.draft_id the MLRO reviewed")
dbutils.widgets.text("bwra_version", "", "publication version, e.g. 2026-annual-v1")
dbutils.widgets.text("published_by", "", "MLRO identity (the human sign-off)")
dbutils.widgets.text("assessment_date", "", "date the assessment reflects (YYYY-MM-DD)")
dbutils.widgets.text("next_review_date", "", "AMLR Art. 10 next-review due date (YYYY-MM-DD)")
dbutils.widgets.text("narrative", "", "FINAL narrative (agent draft + MLRO-completed gaps); blank = use the draft verbatim")
dbutils.widgets.text("union_ra_reference", "", "Union RA taken into account (AMLD6 Art. 7)")
dbutils.widgets.text("union_ra_version", "", "Union RA version")
dbutils.widgets.text("national_ra_reference", "", "National RA(s) taken into account (AMLD6 Art. 8)")
dbutils.widgets.text("national_ra_version", "", "National RA version")
dbutils.widgets.text("methodology_reference", "", "pointer to the BWRA methodology doc in force")

catalog = dbutils.widgets.get("catalog")
draft_id = dbutils.widgets.get("draft_id").strip()
bwra_version = dbutils.widgets.get("bwra_version").strip()
published_by = dbutils.widgets.get("published_by").strip()
assessment_date = dbutils.widgets.get("assessment_date").strip()
next_review_date = dbutils.widgets.get("next_review_date").strip()
narrative_override = dbutils.widgets.get("narrative").strip()


def _opt(name):
    return dbutils.widgets.get(name).strip() or None


for req_name, req_val in [("draft_id", draft_id), ("bwra_version", bwra_version),
                          ("published_by", published_by), ("assessment_date", assessment_date),
                          ("next_review_date", next_review_date)]:
    if not req_val:
        raise RuntimeError(f"bwra_ratify: {req_name} is required (a publication is a human decision)")

from risk_engine.bwra import publish

# COMMAND ----------
# Read the reviewed draft — fail-closed if it doesn't exist (no publication without a reviewed draft).
rows = spark.sql(
    f"SELECT bwra_assessment_id, scope, scope_entity_id, narrative "
    f"FROM {catalog}.audit.bwra_narrative_drafts WHERE draft_id = '{draft_id}'"
).collect()
if not rows:
    raise RuntimeError(
        f"bwra_ratify: draft_id {draft_id!r} not found in {catalog}.audit.bwra_narrative_drafts "
        f"— run bwra_draft.py first, then ratify the draft it produced (fail-closed)")
d = rows[0]
final_narrative = narrative_override or d["narrative"]
print(f"Ratifying draft {draft_id} (assessment {d['bwra_assessment_id']}, "
      f"scope={d['scope']}/{d['scope_entity_id']}) as {bwra_version} by {published_by}")

# COMMAND ----------
publish.ratify(
    spark, catalog,
    bwra_version=bwra_version,
    bwra_assessment_id=d["bwra_assessment_id"],
    scope=d["scope"], scope_entity_id=d["scope_entity_id"],
    assessment_date=assessment_date, next_review_date=next_review_date,
    narrative=final_narrative, published_by=published_by,
    union_ra_reference=_opt("union_ra_reference"), union_ra_version=_opt("union_ra_version"),
    national_ra_reference=_opt("national_ra_reference"), national_ra_version=_opt("national_ra_version"),
    methodology_reference=_opt("methodology_reference"),
)
print(f"BWRA PUBLISHED — {bwra_version} is now current for scope {d['scope']}/{d['scope_entity_id']} "
      f"(v_bwra_current resolves it; any prior current publication for this scope was superseded)")

# COMMAND ----------
dbutils.notebook.exit(bwra_version)
