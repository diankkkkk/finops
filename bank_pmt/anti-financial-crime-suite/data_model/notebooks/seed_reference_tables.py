# Databricks notebook source
# MAGIC %md
# MAGIC # Ship default methodology / config (reference layer)
# MAGIC Populates the platform `reference` tables the accelerator SHIPS as sensible defaults, which the
# MAGIC bank's compliance function then calibrates. This is deliberately SEPARATE from the synthetic
# MAGIC `afc_synthetic_seed` job (which fills silver only) — reference is config, not bank-supplied input.
# MAGIC
# MAGIC **Idempotent + non-destructive by design.** Each table is written ONLY if it is currently
# MAGIC empty. Once the bank has calibrated (added rows / new effective-dated versions), re-running
# MAGIC this notebook SKIPS that table — it never overwrites the bank's methodology. To reset a table
# MAGIC to shipped defaults, the bank truncates it first, deliberately.
# MAGIC
# MAGIC The content below is a shipped DEFAULT snapshot (dated). The EU high-risk-third-country list and
# MAGIC FATF grey/black lists change over time — the bank must review and maintain them; these defaults
# MAGIC exist so a fresh clone runs out-of-the-box and the compliance guards (e.g. eu_listed_not_low)
# MAGIC actually bite.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
catalog = dbutils.widgets.get("catalog")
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
from pyspark.sql import functions as F
from datetime import date

VERSION = "2026.07-v1"           # the shipped-default version label
print("config catalog:", catalog, "| default version:", VERSION)


def ship(table, rows, cols):
    """Write default rows into reference.<table> only if it is empty (never clobber bank calibration)."""
    fqn = f"{_fq('reference', table)}"
    existing = spark.table(fqn).count()
    if existing:
        print(f"  SKIP  {fqn}: {existing} rows already present — leaving the bank's config untouched")
        return
    df = spark.createDataFrame(rows, cols)
    df.writeTo(fqn).append()
    print(f"  SHIP  {fqn}: {df.count()} default rows")

# COMMAND ----------
# MAGIC %md ### Country designations — published EU/FATF facts (shipped default snapshot, 2026-07)
# MAGIC Black = FATF call-for-action; grey = FATF increased-monitoring; EU high-risk mirrors these plus
# MAGIC a few. This is a default the bank MUST keep current — the lists are revised several times a year.

# COMMAND ----------
NOW = F.current_timestamp()
# (country_code, sanctions_status, eu_high_risk, fatf_grey, fatf_black)
FATF_BLACK = ["KP", "IR", "MM"]                          # DPRK, Iran, Myanmar
FATF_GREY = ["VN", "PH", "NG", "TR", "PA", "AE", "ZA"]   # shipped-default grey snapshot — bank maintains
EU_EXTRA  = ["SY"]                                        # EU high-risk beyond FATF (default)

_desig = []
for cc in FATF_BLACK:
    _desig.append((f"CD-{cc}", cc, "comprehensive", True, False, True, date(2026, 1, 1)))
for cc in FATF_GREY:
    _desig.append((f"CD-{cc}", cc, "partial", True, True, False, date(2026, 1, 1)))
for cc in EU_EXTRA:
    _desig.append((f"CD-{cc}", cc, "comprehensive", True, False, False, date(2026, 1, 1)))

desig_rows = spark.createDataFrame(
    _desig, ["country_designation_id", "country_code", "sanctions_status",
             "eu_high_risk_listed", "on_fatf_grey_list", "on_fatf_black_list", "designation_date"]
).withColumn("effective_from", NOW).withColumn("effective_to", F.lit(None).cast("timestamp"))
if spark.table(f"{_fq('reference', 'country_designations')}").count() == 0:
    desig_rows.writeTo(f"{_fq('reference', 'country_designations')}").append()
    print(f"  SHIP  country_designations: {desig_rows.count()} default rows")
else:
    print("  SKIP  country_designations: already populated")

# COMMAND ----------
# MAGIC %md ### Country risk TIER — the bank's default calibration (AMLR Arts. 29-31)
# MAGIC A defensible default: FATF-black -> prohibited, EU-high-risk/FATF-grey -> high, established
# MAGIC markets -> low, and a MEDIUM tier for the rest. The tier table must cover every country a
# MAGIC customer can be resident in — the Risk Engine fails CLOSED on a country with no tier (it will
# MAGIC not guess), so an unrated country is a coverage gap, not a soft default. The MEDIUM set below
# MAGIC mirrors the synthetic seed's own country universe (generate_world.py country_tier) so config
# MAGIC and seed cannot drift and leave customers unscoreable. The bank recalibrates all tiers.

# COMMAND ----------
LOW = ["NL", "DE", "FR", "BE", "ES", "IT", "SE", "DK", "FI", "IE", "AT", "PT", "LU",
       "US", "GB", "CA", "AU", "JP", "CH", "NO", "NZ", "SG"]
# Emerging/other markets the seed places customers in but that are not FATF/EU-listed — neutral
# medium default. Kept in step with generate_world.py country_tier 'medium' set (+ AE_HR, the
# synthetic high-risk-UAE variant the seed uses to plant a high-risk population).
MEDIUM = ["PL", "CZ", "HU", "RO", "GR", "AE", "BR", "IN", "MX", "ZA"]
HIGH_EXTRA = ["AE_HR"]
tier = {}
for cc in LOW:                              tier[cc] = "low"
for cc in MEDIUM:                           tier[cc] = "medium"
for cc in FATF_GREY + EU_EXTRA + HIGH_EXTRA: tier[cc] = "high"
for cc in FATF_BLACK:                       tier[cc] = "prohibited"
risk_rows = spark.createDataFrame(
    [(f"CR-{cc}", cc, lvl) for cc, lvl in tier.items()],
    ["country_risk_id", "country_code", "risk_level"]
).withColumn("effective_from", NOW).withColumn("effective_to", F.lit(None).cast("timestamp"))
if spark.table(f"{_fq('reference', 'country_risk')}").count() == 0:
    risk_rows.writeTo(f"{_fq('reference', 'country_risk')}").append()
    print(f"  SHIP  country_risk: {risk_rows.count()} default rows")
else:
    print("  SKIP  country_risk: already populated")

# COMMAND ----------
# MAGIC %md ### Risk-factor configuration (AMLA RTS Annex I) — version header + weighted factors

# COMMAND ----------
if spark.table(f"{_fq('reference', 'risk_factor_versions')}").count() == 0:
    spark.createDataFrame(
        [(VERSION, "Shipped default weights (accelerator baseline)", "accelerator")],
        ["risk_factors_version", "change_description", "published_by"]
    ).withColumn("effective_from", NOW).withColumn("effective_to", F.lit(None).cast("timestamp")) \
     .writeTo(f"{_fq('reference', 'risk_factor_versions')}").append()
    print("  SHIP  risk_factor_versions: 1 default version")
else:
    print("  SKIP  risk_factor_versions: already populated")

SEGMENTS = ("retail_sme", "wealth", "corporate")

# Base within-category factor weights (factor_category, factor_name, weight, scoring_logic) — the
# default set, applied to every segment UNLESS overridden below. Ownership opacity (AMLR Arts. 51-68) is
# three governed factors the Risk Engine weights from the raw facts KYC supplies (has_nominees /
# has_indirect_control / bo_count).
BASE_FACTORS = [
    ("customer", "pep_status", 0.30, "PEP or PEP-linked customer (AMLR Art. 46) -> elevated"),
    ("customer", "adverse_media", 0.20, "Negative-news matches on the customer or its UBOs"),
    ("customer", "ownership_nominees", 0.06, "Nominee shareholders/directors present — true owner may be obscured (AMLR Arts. 51-68)"),
    ("customer", "ownership_indirect_control", 0.045, "Control held through intermediate entities/layers rather than directly"),
    ("customer", "ownership_breadth", 0.045, "Many beneficial owners — structural breadth raises opacity"),
    ("customer", "sanctions_proximity", 0.35, "Customer or related party near a sanctions match"),
    ("product", "product_risk", 0.55, "Inherent risk of the requested product/service (1-4 from the onboarding application), normalized"),
    ("product", "cash_intensity", 0.45, "Cash-heavy product usage (set at monitoring time from the cash ratio; absent at onboarding)"),
    ("product", "trade_finance", 0.30, "Trade-finance exposure (TBML risk)"),
    ("channel", "non_face_to_face", 0.40, "Remote onboarding without in-person verification"),
    ("channel", "third_party_introduced", 0.30, "Introduced via an intermediary"),
    ("channel", "correspondent_banking", 0.30, "Correspondent / nested relationships (AMLA RTS §13.3 delivery-channel factor)"),
    ("geography", "country_of_residence", 0.50, "Resolved via country_risk tier of residence/creation"),
    ("geography", "transaction_geography", 0.50, "Exposure to high-risk jurisdictions in flows"),
]
# Per-segment factor-weight OVERRIDES (segment, factor_name) -> weight. The corporate lane weights
# ownership opacity far more heavily than the flat default — a nominee/indirect/broad-ownership
# structure is a primary corporate-risk signal — with sanctions/pep/adverse trimmed so the customer
# category still sums to 1.00. (Retail/wealth keep the base weights; the compliance function tunes.)
FACTOR_OVERRIDES = {
    ("corporate", "ownership_nominees"): 0.20,
    ("corporate", "ownership_indirect_control"): 0.15,
    ("corporate", "ownership_breadth"): 0.15,
    ("corporate", "pep_status"): 0.20,
    ("corporate", "adverse_media"): 0.10,
    ("corporate", "sanctions_proximity"): 0.20,
}
factor_tuples = []
for seg in SEGMENTS:
    for cat, name, w, logic in BASE_FACTORS:
        weight = FACTOR_OVERRIDES.get((seg, name), w)
        factor_tuples.append((f"RF-{seg}-{cat}-{name}", VERSION, seg, cat, name, float(weight), logic))
factor_rows = spark.createDataFrame(
    factor_tuples,
    ["risk_factor_id", "risk_factors_version", "segment", "factor_category", "factor_name", "factor_weight", "scoring_logic"]
)
if spark.table(f"{_fq('reference', 'risk_factors')}").count() == 0:
    factor_rows.writeTo(f"{_fq('reference', 'risk_factors')}").append()
    print(f"  SHIP  risk_factors: {factor_rows.count()} default factors ({len(SEGMENTS)} segments)")
else:
    print("  SKIP  risk_factors: already populated")

# COMMAND ----------
# MAGIC %md ### Per-segment inter-category weights (AMLA RTS step 1) — how the four categories combine
# MAGIC Segment-aware: geography dominates for retail, the customer category (PEP / source-of-
# MAGIC wealth) for wealth, and product (trade-finance / correspondent exposure) for corporate. Each
# MAGIC lane's four weights sum to 1.00. Same version header as the factor weights, so the whole scoring
# MAGIC tree is pinned and owned by compliance, not code. The bank recalibrates by publishing a new version.

# COMMAND ----------
# segment -> {category: weight} (each column sums to 1.00)
CATEGORY_WEIGHTS_BY_SEGMENT = {
    "retail_sme": {"customer": 0.30, "product": 0.15, "channel": 0.15, "geography": 0.40},
    "wealth":     {"customer": 0.40, "product": 0.15, "channel": 0.15, "geography": 0.30},
    "corporate":  {"customer": 0.30, "product": 0.25, "channel": 0.15, "geography": 0.30},
}
catweight_tuples = [
    (f"RCW-{seg}-{cat}", VERSION, seg, cat, float(w))
    for seg, cats in CATEGORY_WEIGHTS_BY_SEGMENT.items() for cat, w in cats.items()
]
catweight_rows = spark.createDataFrame(
    catweight_tuples,
    ["risk_category_weights_version", "risk_factors_version", "segment", "factor_category", "category_weight"]
)
if spark.table(f"{_fq('reference', 'risk_category_weights')}").count() == 0:
    catweight_rows.writeTo(f"{_fq('reference', 'risk_category_weights')}").append()
    print(f"  SHIP  risk_category_weights: {catweight_rows.count()} rows ({len(SEGMENTS)} segments)")
else:
    print("  SKIP  risk_category_weights: already populated")

# COMMAND ----------
# MAGIC %md ### Controls-quality assessment (AMLA RTS step 2)
# MAGIC Seven governed domain scores produce the effective-dated composite. Lower scores mean more
# MAGIC effective controls. The bank recalibrates by publishing a new header and seven immutable rows.

# COMMAND ----------
CONTROL_COMPONENTS = [
    ("governance", 2.20, 0.15),
    ("cdd_policies", 2.40, 0.20),
    ("transaction_monitoring", 2.80, 0.20),
    ("suspicious_activity_reporting", 2.60, 0.15),
    ("record_keeping", 2.30, 0.10),
    ("staff_training", 2.50, 0.10),
    ("internal_audit", 2.70, 0.10),
]
CONTROLS_QUALITY_DEFAULT = round(sum(score * weight for _, score, weight in CONTROL_COMPONENTS), 2)
if spark.table(f"{_fq('reference', 'controls_quality')}").count() == 0:
    spark.createDataFrame(
        [(VERSION, float(CONTROLS_QUALITY_DEFAULT),
          "Shipped default controls-quality baseline (accelerator; un-assessed)", "accelerator")],
        ["controls_quality_version", "controls_quality_score", "change_description", "published_by"]
    ).withColumn("effective_from", NOW).withColumn("effective_to", F.lit(None).cast("timestamp")) \
     .writeTo(f"{_fq('reference', 'controls_quality')}").append()
    print(f"  SHIP  controls_quality: 1 default version (score {CONTROLS_QUALITY_DEFAULT})")
else:
    print("  SKIP  controls_quality: already populated")

if spark.table(f"{_fq('reference', 'controls_quality_components')}").count() == 0:
    spark.createDataFrame(
        [(f"CQC-{index:02d}-{VERSION}", VERSION, domain, score, weight)
         for index, (domain, score, weight) in enumerate(CONTROL_COMPONENTS, start=1)],
        ["controls_quality_component_id", "controls_quality_version", "control_domain",
         "control_domain_score", "control_domain_weight"],
    ).writeTo(f"{_fq('reference', 'controls_quality_components')}").append()
    print("  SHIP  controls_quality_components: 7 governed domain rows")
else:
    print("  SKIP  controls_quality_components: already populated")

# COMMAND ----------
# MAGIC %md ### Typologies — default ML/TF/sanctions/fraud definitions (bank calibrates detection)

# COMMAND ----------
# (typology_id, name, category, indicators, detection_rules)
TYPOLOGIES = [
    ("TYP-STRUCTURING", "Structuring / smurfing", "ml",
     "Many sub-threshold cash deposits across accounts/branches within a short window",
     "count(cash deposits < reporting threshold) per customer per rolling window exceeds baseline"),
    ("TYP-LAYERING", "Layering via rapid movement", "ml",
     "Funds move through multiple accounts/jurisdictions with no economic rationale",
     "chains of in/out transfers with short dwell time and high pass-through ratio"),
    ("TYP-TBML", "Trade-based money laundering", "ml",
     "Over/under-invoicing, phantom shipments, mismatched trade documents",
     "invoice value vs. market value deviation; counterparty in high-risk jurisdiction"),
    ("TYP-CHARITY-TF", "Charity/NPO diversion to high-risk jurisdiction", "tf",
     "Charity or NPO sending funds to FATF-listed jurisdictions",
     "outbound to beneficiary_country in FATF black/grey with weak SoF"),
    ("TYP-SANCTIONS-EVASION", "Sanctions evasion via intermediaries", "sanctions",
     "Use of front companies / third countries to obscure a sanctioned ultimate party",
     "counterparty ownership traces to a sanctioned entity via nominee layers"),
    ("TYP-ACCOUNT-TAKEOVER", "Account takeover / mule activity", "fraud",
     "Dormant-then-active pattern, sudden inbound then rapid outbound",
     "reactivation after dormancy followed by high-velocity outbound transfers"),
]
typ_rows = spark.createDataFrame(
    [(f"TV-{tid}", tid, name, cat, ind, det) for tid, name, cat, ind, det in TYPOLOGIES],
    ["typology_version_id", "typology_id", "typology_name", "typology_category", "risk_indicators", "detection_rules"]
).withColumn("typology_description", F.col("risk_indicators")) \
 .withColumn("effective_from", NOW).withColumn("effective_to", F.lit(None).cast("timestamp"))
# reorder to contract column order
typ_rows = typ_rows.select("typology_version_id", "typology_id", "typology_name", "typology_description",
                           "typology_category", "risk_indicators", "detection_rules", "effective_from", "effective_to")
if spark.table(f"{_fq('reference', 'typologies')}").count() == 0:
    typ_rows.writeTo(f"{_fq('reference', 'typologies')}").append()
    print(f"  SHIP  typologies: {typ_rows.count()} default typologies")
else:
    print("  SKIP  typologies: already populated")

# COMMAND ----------
# MAGIC %md ### Policies — default compliance-checker / screening-threshold / approval-rule versions

# COMMAND ----------
POLICIES = [
    ("compliance_checker", "1.0",
     "Default compliance policy: verify identity before establishing the relationship (AMLR Art. 23); "
     "escalate any sanctions hit; EDD for PEPs and high-risk-country exposure."),
    ("screening_thresholds", "1.0",
     "Default fuzzy-match threshold 0.85 for sanctions/PEP name matching; hits above threshold hold "
     "the transaction pending review; cash-structuring alert at sub-threshold deposit clustering."),
    ("approval_rules", "1.0",
     "Four-eyes required for SAR-candidate and high-risk dispositions; onboarding auto-approve only "
     "for low-risk retail with no screening hits."),
]
pol_rows = spark.createDataFrame(
    [(f"POL-{ptype}-{pver}", ptype, pver, ptext, "accelerator") for ptype, pver, ptext in POLICIES],
    ["policy_id", "policy_type", "policy_version", "policy_text", "published_by"]
).withColumn("effective_from", NOW).withColumn("effective_to", F.lit(None).cast("timestamp"))
if spark.table(f"{_fq('reference', 'policies')}").count() == 0:
    pol_rows.writeTo(f"{_fq('reference', 'policies')}").append()
    print(f"  SHIP  policies: {pol_rows.count()} default policies")
else:
    print("  SKIP  policies: already populated")

# COMMAND ----------
# MAGIC %md ### Verify the eu_listed_not_low invariant holds on the shipped defaults

# COMMAND ----------
bad = spark.sql(f"""
  SELECT count(*) AS n FROM {_fq('reference', 'country_risk')} r
  JOIN {_fq('reference', 'country_designations')} d ON d.country_code = r.country_code
  WHERE r.effective_to IS NULL AND d.effective_to IS NULL
    AND d.eu_high_risk_listed AND r.risk_level = 'low'
""").collect()[0]["n"]
assert bad == 0, f"eu_listed_not_low violated by shipped defaults: {bad} EU-listed countries rated low"
print(f"eu_listed_not_low: OK (0 violations)")
print("CONFIG DEFAULTS COMPLETE")
