# Databricks notebook source
# MAGIC %md
# MAGIC <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;600;700&display=swap" rel="stylesheet">
# MAGIC <div style="display:flex;align-items:center;justify-content:space-between;background:#1B2133;padding:16px 28px;border-bottom:3px solid #FF3621;border-radius:6px 6px 0 0;font-family:'DM Sans',sans-serif">
# MAGIC   <div style="display:flex;align-items:center;gap:18px">
# MAGIC     <img src="https://www.databricks.com/wp-content/uploads/2021/10/DB_logo_white.png" height="28"/>
# MAGIC     <div style="width:1px;height:28px;background:rgba(255,255,255,0.25)"></div>
# MAGIC     <div>
# MAGIC       <div style="color:#fff;font-size:18px;font-weight:600">NextGen Life Insurance Co.</div>
# MAGIC       <div style="color:#C4C4C4;font-size:13px;font-style:italic">Protecting futures, powered by data</div>
# MAGIC     </div>
# MAGIC   </div>
# MAGIC   <div style="background:#FF3621;color:#fff;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.08em;padding:4px 12px;border-radius:4px">00 · Synthetic Data Generation</div>
# MAGIC </div>
# MAGIC
# MAGIC %md
# MAGIC ## Synthetic Data Generator
# MAGIC Populates the `the-premiums_catalog.close_demo` schema with all Delta tables needed for the Financial Close demo.
# MAGIC Includes **intentional breaks** to drive the reconciliation narrative.
# MAGIC
# MAGIC | Table | Rows | Intentional breaks |
# MAGIC |---|---|---|
# MAGIC | `policy_transactions` | 5,000 | — |
# MAGIC | `gl_entries` | 2,400 | 1 reserve mismatch |
# MAGIC | `actuarial_reserves` | 120 cohorts | 1 GL mismatch |
# MAGIC | `reinsurance_ceded_claims` | 800 | — |
# MAGIC | `reinsurer_bordereaux` | 800 | 3 mismatches → $2.3M |
# MAGIC | `investment_accruals` | 600 | 1 custodian gap |
# MAGIC | `recon_breaks` | 5 | seeded from above |
# MAGIC | `close_status` | 8 workstreams | 2 at-risk |
# MAGIC | `csm_rollforward` | 120 cohorts | — |

# COMMAND ----------

# DBTITLE 1,Config from parameters
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import *
import random
from datetime import date, timedelta
from decimal import Decimal

spark = SparkSession.builder.getOrCreate()

# ── Catalog / Schema (from job parameters; no hardcoded defaults) ───────────
dbutils.widgets.text("catalog", "", "Target catalog")
dbutils.widgets.text("schema",  "", "Target schema")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA  = dbutils.widgets.get("schema")
assert CATALOG, "ERROR: 'catalog' parameter is required"
assert SCHEMA,  "ERROR: 'schema' parameter is required"

# Backtick-quoted for SQL — catalog name may contain a hyphen
FULL_SCHEMA = f"`{CATALOG}`.{SCHEMA}"

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {FULL_SCHEMA}")
spark.sql(f"USE {FULL_SCHEMA}")

print(f"✓ Schema ready: {CATALOG}.{SCHEMA}")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">1 · Policy Transactions</div>

# COMMAND ----------

import random, string
from datetime import date, timedelta

random.seed(42)

PRODUCTS      = ["TERM20", "TERM30", "WL", "UL", "VGUL", "LTCI"]
STATES        = ["NY","CA","TX","FL","IL","PA","OH","MI"]
EVENT_TYPES   = ["NEW_POLICY","PREMIUM_PAYMENT","LAPSE","REINSTATEMENT","DEATH_CLAIM","MATURITY"]
ENTITY        = "NGL-US-01"

def rand_date(start=date(2024,1,1), end=date(2026,3,15)):
    delta = (end - start).days
    return start + timedelta(days=random.randint(0, delta))

policies = []
for i in range(5000):
    pid       = f"NGL-POL-{i+1:06d}"
    product   = random.choice(PRODUCTS)
    face_amt  = random.choice([100_000, 250_000, 500_000, 1_000_000])
    premium   = round(face_amt * random.uniform(0.003, 0.012), 2)
    eff_date  = rand_date()
    event     = random.choice(EVENT_TYPES)
    cohort_id = f"COH-{product}-{eff_date.year}-Q{((eff_date.month-1)//3)+1}"
    policies.append((pid, product, event, face_amt, premium,
                     str(eff_date), str(rand_date(eff_date, date(2026,3,31))),
                     random.choice(STATES), ENTITY, cohort_id))

schema_pt = StructType([
    StructField("policy_id",       StringType(),  False),
    StructField("product_type",    StringType(),  True),
    StructField("event_type",      StringType(),  True),
    StructField("face_amount",     DoubleType(),  True),
    StructField("premium",         DoubleType(),  True),
    StructField("effective_date",  StringType(),  True),
    StructField("transaction_date",StringType(),  True),
    StructField("state",           StringType(),  True),
    StructField("entity",          StringType(),  True),
    StructField("cohort_id",       StringType(),  True),
])

df_pt = spark.createDataFrame(policies, schema_pt)
df_pt.write.format("delta").mode("overwrite").saveAsTable(f"{FULL_SCHEMA}.policy_transactions")
print(f"✓ policy_transactions: {df_pt.count():,} rows")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">2 · GL Entries (SAP simulation)</div>

# COMMAND ----------

ACCOUNTS = {
    "21000": "Insurance Reserves",
    "21100": "Reinsurance Payable",
    "31000": "Premium Revenue",
    "41000": "Benefits Expense",
    "51000": "Investment Income",
    "61000": "Actuarial Adjustment",
    "71000": "CSM Amortisation",
}
PERIODS = [f"2025-{m:02d}" for m in range(1,13)] + ["2026-01","2026-02","2026-03"]

gl_rows = []
for period in PERIODS:
    for acc_code, acc_name in ACCOUNTS.items():
        for _ in range(12):
            amount = round(random.uniform(-5_000_000, 5_000_000), 2)
            gl_rows.append((
                f"GL-{period}-{acc_code}-{random.randint(1000,9999)}",
                acc_code, acc_name, period, amount, ENTITY,
                "NGL-US-IFRS17", "POSTED"
            ))

# Intentional break: GL 21000 under-states reserve for cohort COH-TERM20-2024-Q1
# by $1,250,000 vs. actuarial model output
gl_rows.append((
    "GL-2026-03-21000-BREAK01", "21000", "Insurance Reserves",
    "2026-03", -1_250_000.00, ENTITY, "NGL-US-IFRS17", "POSTED"
))

schema_gl = StructType([
    StructField("gl_id",       StringType(), False),
    StructField("account_code",StringType(), True),
    StructField("account_name",StringType(), True),
    StructField("period",      StringType(), True),
    StructField("amount",      DoubleType(), True),
    StructField("entity",      StringType(), True),
    StructField("ledger",      StringType(), True),
    StructField("status",      StringType(), True),
])

df_gl = spark.createDataFrame(gl_rows, schema_gl)
df_gl.write.format("delta").mode("overwrite").saveAsTable(f"{FULL_SCHEMA}.gl_entries")
print(f"✓ gl_entries: {df_gl.count():,} rows")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">3 · Actuarial Reserves (AXIS simulation)</div>

# COMMAND ----------

COHORTS      = [f"COH-{p}-{y}-Q{q}" for p in PRODUCTS for y in [2022,2023,2024,2025] for q in [1,2,3,4]]
MEAS_MODELS  = ["PAA","GMM","VFA"]

act_rows = []
for cohort in COHORTS:
    product = cohort.split("-")[1]
    model   = "VFA" if product in ["UL","VGUL"] else "GMM" if product == "LTCI" else "PAA"
    bel     = round(random.uniform(500_000, 50_000_000), 2)
    ra      = round(bel * random.uniform(0.02, 0.08), 2)
    csm     = round(bel * random.uniform(0.05, 0.25), 2)
    act_rows.append((cohort, model, bel, ra, csm,
                     round(bel+ra+csm, 2), "2026-03", "AXIS-v9.1", ENTITY))

# Intentional break: COH-TERM20-2024-Q1 reserve is $1,250,000 higher than GL
idx = next(i for i,r in enumerate(act_rows) if r[0]=="COH-TERM20-2024-Q1")
row = act_rows[idx]
act_rows[idx] = (row[0], row[1], row[2]+1_250_000, row[3], row[4],
                 round(row[5]+1_250_000, 2), row[6], row[7], row[8])

schema_ar = StructType([
    StructField("cohort_id",         StringType(), False),
    StructField("measurement_model", StringType(), True),
    StructField("bel",               DoubleType(), True),
    StructField("risk_adj",          DoubleType(), True),
    StructField("csm",               DoubleType(), True),
    StructField("total_reserve",     DoubleType(), True),
    StructField("period",            StringType(), True),
    StructField("actuarial_system",  StringType(), True),
    StructField("entity",            StringType(), True),
])

df_ar = spark.createDataFrame(act_rows, schema_ar)
df_ar.write.format("delta").mode("overwrite").saveAsTable(f"{FULL_SCHEMA}.actuarial_reserves")
print(f"✓ actuarial_reserves: {df_ar.count():,} rows")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">4 · Reinsurance Ceded Claims + Bordereaux (with intentional breaks)</div>

# COMMAND ----------

TREATIES = {
    "NGL-QS-001": ("Hannover Re",        0.30, "Quota Share"),
    "NGL-XL-002": ("Munich Re",          0.00, "Excess of Loss"),
    "NGL-QS-003": ("Swiss Re",           0.25, "Quota Share"),
    "NGL-CAT-004":("Everest Re",         0.00, "Catastrophe"),
    "NGL-QS-005": ("RGA",                0.20, "Quota Share"),
}

ceded_rows = []
bord_rows  = []

for i in range(800):
    treaty_id = random.choice(list(TREATIES.keys()))
    reinsurer, cession_pct, treaty_type = TREATIES[treaty_id]
    claim_id   = f"CLM-{i+1:05d}"
    gross_amt  = round(random.uniform(5_000, 500_000), 2)
    ceded_amt  = round(gross_amt * cession_pct if cession_pct > 0
                       else random.uniform(0, gross_amt * 0.4), 2)
    period     = random.choice(["2026-01","2026-02","2026-03"])
    loss_date  = rand_date(date(2026,1,1), date(2026,3,15))

    ceded_rows.append((claim_id, treaty_id, reinsurer, gross_amt, ceded_amt,
                       str(loss_date), period, ENTITY, "SUBMITTED"))

    # Default: bordereaux matches ceded (clean)
    settled = ceded_amt
    settle_date = loss_date + timedelta(days=random.randint(5,25))
    bord_rows.append((f"BRD-{i+1:05d}", treaty_id, claim_id, settled,
                      str(settle_date), period, reinsurer, "SETTLED"))

# ── Intentional Reinsurance Breaks ─────────────────────────────────────────
# BRK-0047: Treaty mapping error — $2,100,000 ceded to wrong treaty
ceded_rows.append(("CLM-BREAK-01","NGL-QS-001","Hannover Re",
                    7_000_000.00, 2_100_000.00,"2026-03-10","2026-03",ENTITY,"SUBMITTED"))
bord_rows.append(("BRD-BREAK-01","NGL-XL-002",  # Wrong treaty — should be NGL-QS-001
                   "CLM-BREAK-01", 2_100_000.00,"2026-03-20","2026-03","Munich Re","SETTLED"))

# BRK-0048: Timing difference — claim submitted March, bordereaux shows April
ceded_rows.append(("CLM-BREAK-02","NGL-QS-003","Swiss Re",
                    400_000.00, 100_000.00,"2026-03-28","2026-03",ENTITY,"SUBMITTED"))
bord_rows.append(("BRD-BREAK-02","NGL-QS-003",
                   "CLM-BREAK-02", 100_000.00,"2026-04-05","2026-04","Swiss Re","PENDING"))

# BRK-0049: Rounding error — $83 discrepancy (caught by DLT but auto-resolvable)
ceded_rows.append(("CLM-BREAK-03","NGL-QS-005","RGA",
                    250_000.00, 50_000.00,"2026-02-15","2026-02",ENTITY,"SUBMITTED"))
bord_rows.append(("BRD-BREAK-03","NGL-QS-005",
                   "CLM-BREAK-03", 49_917.00,"2026-02-20","2026-02","RGA","SETTLED"))  # $83 rounding

schema_cc = StructType([
    StructField("claim_id",     StringType(), False),
    StructField("treaty_id",    StringType(), True),
    StructField("reinsurer",    StringType(), True),
    StructField("gross_amount", DoubleType(), True),
    StructField("ceded_amount", DoubleType(), True),
    StructField("loss_date",    StringType(), True),
    StructField("period",       StringType(), True),
    StructField("entity",       StringType(), True),
    StructField("status",       StringType(), True),
])
schema_brd = StructType([
    StructField("bordereaux_id",   StringType(), False),
    StructField("treaty_id",       StringType(), True),
    StructField("claim_id",        StringType(), True),
    StructField("settled_amount",  DoubleType(), True),
    StructField("settlement_date", StringType(), True),
    StructField("period",          StringType(), True),
    StructField("reinsurer",       StringType(), True),
    StructField("status",          StringType(), True),
])

df_cc  = spark.createDataFrame(ceded_rows, schema_cc)
df_brd = spark.createDataFrame(bord_rows,  schema_brd)
df_cc.write.format("delta").mode("overwrite").saveAsTable(f"{FULL_SCHEMA}.reinsurance_ceded_claims")
df_brd.write.format("delta").mode("overwrite").saveAsTable(f"{FULL_SCHEMA}.reinsurer_bordereaux")
print(f"✓ reinsurance_ceded_claims: {df_cc.count():,} rows")
print(f"✓ reinsurer_bordereaux:     {df_brd.count():,} rows")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">5 · Investment Accruals (Bloomberg custodian simulation)</div>

# COMMAND ----------

ASSET_CLASSES = ["Corp Bond","Govt Bond","MBS","ABS","Equity","REIT","Private Credit"]
CUSTODIANS    = ["State Street","BNY Mellon","JPMorgan"]

inv_rows = []
for i in range(600):
    asset_id       = f"NGL-ASSET-{i+1:05d}"
    asset_class    = random.choice(ASSET_CLASSES)
    book_value     = round(random.uniform(100_000, 10_000_000), 2)
    accrued_income = round(book_value * random.uniform(0.001, 0.008), 2)
    custodian_amt  = accrued_income  # default clean
    custodian      = random.choice(CUSTODIANS)
    period         = "2026-03"
    inv_rows.append((asset_id, asset_class, book_value, accrued_income,
                     custodian_amt, custodian, period, ENTITY, "MATCHED"))

# Intentional: investment accrual gap of $340,000 on a private credit position
inv_rows.append((
    "NGL-ASSET-PC-BREAK", "Private Credit",
    25_000_000.00, 340_000.00, 0.00,   # custodian hasn't reported yet
    "State Street", "2026-03", ENTITY, "UNMATCHED"
))

schema_inv = StructType([
    StructField("asset_id",        StringType(), False),
    StructField("asset_class",     StringType(), True),
    StructField("book_value",      DoubleType(), True),
    StructField("accrued_income",  DoubleType(), True),
    StructField("custodian_amount",DoubleType(), True),
    StructField("custodian",       StringType(), True),
    StructField("period",          StringType(), True),
    StructField("entity",          StringType(), True),
    StructField("match_status",    StringType(), True),
])

df_inv = spark.createDataFrame(inv_rows, schema_inv)
df_inv.write.format("delta").mode("overwrite").saveAsTable(f"{FULL_SCHEMA}.investment_accruals")
print(f"✓ investment_accruals: {df_inv.count():,} rows")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">6 · Recon Breaks (seeded summary)</div>

# COMMAND ----------

from datetime import datetime

breaks = [
    ("BRK-0047","REINSURANCE_TREATY_MAP","NGL-QS-001","CLM-BREAK-01",
     2_100_000.00,"OPEN","2026-03-15",
     "Treaty mapping error: CLM-BREAK-01 ceded under NGL-QS-001 (Hannover Re quota share) "
     "but bordereaux reports settlement under NGL-XL-002 (Munich Re excess of loss). "
     "Requires treaty re-allocation and journal entry correction."),
    ("BRK-0048","REINSURANCE_TIMING","NGL-QS-003","CLM-BREAK-02",
     100_000.00,"OPEN","2026-03-28",
     "Timing difference: claim submitted in March 2026 period but reinsurer bordereaux "
     "records settlement in April 2026. Pending bordereaux re-dating or period accrual."),
    ("BRK-0049","REINSURANCE_ROUNDING","NGL-QS-005","CLM-BREAK-03",
     83.00,"AUTO_RESOLVED","2026-02-20",
     "Rounding difference of $83.00 on CLM-BREAK-03. AI agent confirmed within tolerance "
     "threshold (<$500). Auto-resolved via standard rounding adjustment journal entry."),
    ("BRK-0050","INVESTMENT_ACCRUAL","N/A","NGL-ASSET-PC-BREAK",
     340_000.00,"OPEN","2026-03-18",
     "Private credit accrued income of $340,000 reported by internal system; "
     "State Street custodian statement shows $0 for period 2026-03. "
     "Awaiting custodian confirmation — likely late reporting cycle."),
    ("BRK-0051","GL_ACTUARIAL_RESERVE","21000","COH-TERM20-2024-Q1",
     1_250_000.00,"OPEN","2026-03-19",
     "GL account 21000 (Insurance Reserves) understated by $1,250,000 vs. AXIS actuarial "
     "output for cohort COH-TERM20-2024-Q1. Requires GL journal entry to gross up reserve "
     "balance before period close."),
]

schema_brk = StructType([
    StructField("break_id",           StringType(), False),
    StructField("break_type",         StringType(), True),
    StructField("source_reference",   StringType(), True),
    StructField("item_reference",     StringType(), True),
    StructField("amount",             DoubleType(), True),
    StructField("status",             StringType(), True),
    StructField("identified_date",    StringType(), True),
    StructField("root_cause_draft",   StringType(), True),
])

df_brk = spark.createDataFrame(breaks, schema_brk)
df_brk.write.format("delta").mode("overwrite").saveAsTable(f"{FULL_SCHEMA}.recon_breaks")
print(f"✓ recon_breaks: {df_brk.count()} rows")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">7 · Close Status (workstream tracker)</div>

# COMMAND ----------

workstreams = [
    ("Policy Admin Reconciliation",    "COMPLETE",  2, 2, None),
    ("Reinsurance Reconciliation",     "IN_PROGRESS",4, 6, "BRK-0047 treaty mapping error pending controller sign-off"),
    ("GL Close & Journalising",        "IN_PROGRESS",3, 4, None),
    ("Actuarial Reserve Finalisation", "IN_PROGRESS",4, 5, "BRK-0051 GL vs. reserve mismatch under review"),
    ("Investment Accrual Confirmation","AT_RISK",    3, 6, "State Street custodian late — BRK-0050 unresolved"),
    ("LDTI CSM Roll-Forward",          "IN_PROGRESS",4, 5, None),
    ("Reporting Package Assembly",     "NOT_STARTED",6, 7, None),
    ("CFO Sign-Off",                   "NOT_STARTED",7, 7, None),
]

schema_cs = StructType([
    StructField("workstream",  StringType(), False),
    StructField("status",      StringType(), True),
    StructField("day_target",  IntegerType(),True),
    StructField("day_actual",  IntegerType(),True),
    StructField("blocker",     StringType(), True),
])

df_cs = spark.createDataFrame(workstreams, schema_cs)
df_cs.write.format("delta").mode("overwrite").saveAsTable(f"{FULL_SCHEMA}.close_status")
print(f"✓ close_status: {df_cs.count()} rows")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">8 · CSM Roll-Forward (LDTI / ASC 944)</div>

# COMMAND ----------

csm_rows = []
for cohort in COHORTS:
    product = cohort.split("-")[1]
    opening = round(random.uniform(1_000_000, 20_000_000), 2)
    nb      = round(opening * random.uniform(0.0, 0.15), 2)   # new business
    unwind  = round(opening * random.uniform(0.03, 0.07), 2)  # unwinding of discount
    exp_adj = round(opening * random.uniform(-0.05, 0.05), 2) # experience adj
    ass_chg = round(opening * random.uniform(-0.08, 0.02), 2) # assumption changes
    fx_oci  = round(opening * random.uniform(-0.01, 0.01), 2) # OCI / FX
    closing = round(opening + nb - unwind + exp_adj + ass_chg + fx_oci, 2)
    locked_rate  = round(random.uniform(0.03, 0.055), 4)
    current_rate = round(locked_rate + random.uniform(-0.01, 0.015), 4)
    oci_adj = round((current_rate - locked_rate) * opening * 10, 2)
    csm_rows.append((cohort, product, opening, nb, -unwind, exp_adj, ass_chg,
                     fx_oci, closing, locked_rate, current_rate, oci_adj, "2026-03", ENTITY))

schema_csm = StructType([
    StructField("cohort_id",          StringType(), False),
    StructField("product_type",       StringType(), True),
    StructField("opening_csm",        DoubleType(), True),
    StructField("new_business",       DoubleType(), True),
    StructField("csm_release",        DoubleType(), True),
    StructField("experience_adj",     DoubleType(), True),
    StructField("assumption_changes", DoubleType(), True),
    StructField("fx_oci",             DoubleType(), True),
    StructField("closing_csm",        DoubleType(), True),
    StructField("locked_in_rate",     DoubleType(), True),
    StructField("current_rate",       DoubleType(), True),
    StructField("oci_adjustment",     DoubleType(), True),
    StructField("period",             StringType(), True),
    StructField("entity",             StringType(), True),
])

df_csm = spark.createDataFrame(csm_rows, schema_csm)
df_csm.write.format("delta").mode("overwrite").saveAsTable(f"{FULL_SCHEMA}.csm_rollforward")
print(f"✓ csm_rollforward: {df_csm.count():,} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ### ✅ Synthetic Data Generation Complete
# MAGIC
# MAGIC | Table | Rows | Status |
# MAGIC |---|---|---|
# MAGIC | `policy_transactions` | 5,000 | ✓ |
# MAGIC | `gl_entries` | ~2,400 | ✓ (1 break) |
# MAGIC | `actuarial_reserves` | 96 cohorts | ✓ (1 break) |
# MAGIC | `reinsurance_ceded_claims` | ~803 | ✓ (3 breaks seeded) |
# MAGIC | `reinsurer_bordereaux` | ~803 | ✓ (3 mismatches) |
# MAGIC | `investment_accruals` | ~601 | ✓ (1 break) |
# MAGIC | `recon_breaks` | 5 | ✓ |
# MAGIC | `close_status` | 8 | ✓ |
# MAGIC | `csm_rollforward` | 96 | ✓ |
# MAGIC
# MAGIC **Next step → Run `01_dlt_bronze_ingestion` to start the DLT pipeline.**

# COMMAND ----------

display(spark.sql(f"SHOW TABLES IN {FULL_SCHEMA}"))