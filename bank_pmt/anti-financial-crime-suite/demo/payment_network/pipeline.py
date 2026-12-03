# Databricks notebook source
"""Scene 2 — Payment Network: the live payment stream that never stops moving.

Real-Time Mode (RTM) Structured Streaming job. Generates the bank's book-level payment
flow as STANDARDS-COMPLIANT payment messages (ISO 20022 pacs.008 / SWIFT MT103 / Nacha
ACH, per rail), screens each one in-stream across the five demo dimensions, and upserts
to Lakebase so the Scene 2 app renders genuine live movement (tile-grid map shading, TPS
counters, the STREAMING indicator) rather than a static JSON.

Source is `rate` today, standing in for the Kafka ingestion topic the bank's payment rail
will publish to (build spec §3 / Scene 2). Swapping it is a single change to `read_source()`.

Payment-message realism (build spec §5.1 "a compliance officer will scan for exactly these"):
  - Valid 9-digit ABA routing numbers (real, check-digit-valid) + real-format bank BICs, each
    tied to a US home state, so origin_state / dest_state are derived from the banks, not random.
  - Rail-appropriate message standard + identifiers: ISO 20022 pacs.008 EndToEndId for wire/
    instant rails, SWIFT MT103 sender reference, Nacha SEC codes (PPD/CCD/WEB) for ACH.
  - Amounts, currency (USD-dominant), remittance text.

Determinism reconciliation (spec §1.4 / §10 vs "show live movement"): the BOOK stream is
genuinely live (this job); the SUBJECT (CUST-US-4471902, 1,284 payments, 6 states, ZERO hits)
is a fixed scripted overlay written once by `seed_subject.py`. This job screens only book-level
payments and never contradicts the subject rows.

Screening dimensions (Scene 2 filter chips), each a score in [0,1] vs a pinned threshold:
  high_value · low_value · aml · sanctions   (fraud is out of the demo message — speaker-notes only)
Sanctions/AML name matching calls the `afc-name-screening` endpoint via a row-based UDF; the
other dimensions are inline scores over the payment's own features. Each payment also carries a
`party_type` (B2B / C2B / C2C) correlated to its rail so the high-value / low-value filters are
consistent with a realistic wire-vs-bill-pay mix.

Sink: native format("postgresql") Lakebase sink (DBR 18.3+/19), upsert on payment_id.
RTM cluster: DBR 19, Photon/spot/autoscaling OFF,
  spark.databricks.streaming.realTimeMode.enabled=true, Dedicated access mode.
"""
from __future__ import annotations

from pyspark.sql import functions as F
from pyspark.sql.types import StructType, StructField, StringType, DoubleType

# COMMAND ----------
# MAGIC %md ## Parameters

# COMMAND ----------
dbutils.widgets.text("catalog",            "afc_demo")                       # noqa: F821
dbutils.widgets.text("rows_per_second",    "40")
dbutils.widgets.text("num_partitions",     "8")
dbutils.widgets.text("lakebase_endpoint",  "afc-screening-rt.production")   # project_id.branch_id
dbutils.widgets.text("lakebase_database",  "afc_demo")
dbutils.widgets.text("lakebase_table",     "payments_live")
dbutils.widgets.text("screening_endpoint", "afc-name-screening")
dbutils.widgets.text("secret_scope",       "afc_screening")
dbutils.widgets.text("batch_duration",     "1 minute")
dbutils.widgets.text("checkpoint_path",    "/Volumes/anti_financial_crime_catalog/silver/_checkpoints/payment_network/payments_live")   # dev default (owned volume)
dbutils.widgets.text("schema_mode",        "multi")   # multi | single
dbutils.widgets.text("demo_schema",        "")        # single-mode physical schema

catalog          = dbutils.widgets.get("catalog")             # noqa: F821
rows_per_second  = int(dbutils.widgets.get("rows_per_second"))
num_partitions   = int(dbutils.widgets.get("num_partitions"))
lb_endpoint      = dbutils.widgets.get("lakebase_endpoint")
lb_database      = dbutils.widgets.get("lakebase_database")
lb_table         = dbutils.widgets.get("lakebase_table")
endpoint_name    = dbutils.widgets.get("screening_endpoint")
secret_scope     = dbutils.widgets.get("secret_scope")
batch_duration   = dbutils.widgets.get("batch_duration")

_schema_mode = dbutils.widgets.get("schema_mode").strip() or "multi"
_demo_schema = dbutils.widgets.get("demo_schema").strip()
# The Structured Streaming checkpoint needs a writable UC Volume. In single-schema mode the per-layer
# `silver`/`gold` schema volumes do not exist — every volume folds into the one physical schema, so the
# checkpoint lands in that schema's gold `artifacts` volume (physical name `gold_artifacts`). A passed
# checkpoint_path that still points at a per-layer volume is overridden here. No-op in multi mode.
if _schema_mode == "single":
    if not _demo_schema:
        raise ValueError("schema_mode=single requires demo_schema")   # noqa: F821
    CHECKPOINT = f"/Volumes/{catalog}/{_demo_schema}/gold_artifacts/_checkpoints/payment_network/{lb_table}"
else:
    CHECKPOINT = dbutils.widgets.get("checkpoint_path") or f"/Volumes/{catalog}/gold/_checkpoints/payment_network/{lb_table}"  # noqa: F821
print(f"catalog={catalog}  rps={rows_per_second}  parts={num_partitions}")
print(f"lakebase={lb_endpoint}/{lb_database}.{lb_table}  checkpoint={CHECKPOINT}")

spark.conf.set("spark.sql.execution.sortBeforeRepartition", "false")  # noqa: F821  RTM

# COMMAND ----------
# MAGIC %md ## 1. Source — `rate` (stand-in for the Kafka ingestion topic)

# COMMAND ----------
def read_source():
    return (
        spark.readStream.format("rate")            # noqa: F821
        .option("rowsPerSecond", rows_per_second)
        .option("numPartitions", num_partitions)
        .load()
    )

# COMMAND ----------
# MAGIC %md ## 2. Payment-message generator — ISO 20022 pacs.008 / SWIFT MT103 / Nacha ACH
# MAGIC A pool of US banks, each with a REAL check-digit-valid ABA routing number, a real-format
# MAGIC BIC and a home state. A payment picks a debtor bank and a creditor bank; origin/dest state
# MAGIC and the routing/BIC identifiers come from those banks. Everything is value-derived and
# MAGIC deterministic (RTM-safe projections, no generation UDF).

# COMMAND ----------
# (bank_name, BIC, ABA routing [valid check digit], home_state) — public, real-format identifiers.
BANKS = [
    ("JPMorgan Chase",     "CHASUS33", "021000021", "NY"),
    ("Bank of America",    "BOFAUS3N", "026009593", "NC"),
    ("Wells Fargo",        "WFBIUS6S", "121000248", "CA"),
    ("Citibank",           "CITIUS33", "021000089", "NY"),
    ("U.S. Bank",          "USBKUS44", "091000022", "MN"),
    ("PNC Bank",           "PNCCUS33", "043000096", "PA"),
    ("TD Bank",            "NRThUS33", "031201360", "NJ"),
    ("Truist Bank",        "BRBTUS33", "061000104", "GA"),
    ("Capital One",        "NFBKUS33", "051405515", "VA"),
    ("Fifth Third Bank",   "FTBCUS3C", "042000314", "OH"),
    ("Regions Bank",       "UPNBUS44", "062000019", "AL"),
    ("KeyBank",            "KEYBUS33", "041001039", "OH"),
    ("Comerica Bank",      "MNBDUS33", "072000096", "TX"),
    ("Zions Bank",         "ZFNBUS55", "124000054", "UT"),
    ("First Republic",     "FRBBUS6S", "321081669", "CA"),
    ("Silicon Valley Bank","SVBKUS6S", "121140399", "CA"),
]
BANK_NAMES    = [b[0] for b in BANKS]
BANK_BICS     = [b[1] for b in BANKS]
BANK_ABAS     = [b[2] for b in BANKS]
BANK_STATES   = [b[3] for b in BANKS]

# Payment geography is drawn from a broad, roughly population-weighted 50-state (+DC) pool so the
# whole tile-grid map lights up — decoupled from the small bank pool (which only spans ~12 states).
STATE_POOL = (
    ["CA"] * 12 + ["TX"] * 9 + ["FL"] * 7 + ["NY"] * 6 + ["PA"] * 4 + ["IL"] * 4 + ["OH"] * 4 +
    ["GA"] * 3 + ["NC"] * 3 + ["MI"] * 3 + ["NJ"] * 3 + ["VA"] * 3 + ["WA"] * 3 + ["AZ"] * 3 +
    ["TN"] * 2 + ["IN"] * 2 + ["MA"] * 2 + ["MO"] * 2 + ["MD"] * 2 + ["WI"] * 2 + ["CO"] * 2 +
    ["MN"] * 2 + ["SC"] * 2 + ["AL"] * 2 + ["LA"] * 2 + ["KY"] * 2 + ["OR"] * 2 + ["OK"] * 2 +
    ["CT", "UT", "IA", "NV", "AR", "MS", "KS", "NM", "NE", "ID", "WV", "HI", "NH", "ME", "MT",
     "RI", "DE", "SD", "ND", "AK", "VT", "WY", "DC"]
)

# Rail mix per §5.1: ACH 44%, card 27%, RTP/FedNow 14%, Zelle 8%, Fedwire/CHIPS 5%, cash 2%.
RAILS = (["ACH"] * 44 + ["CARD"] * 27 + ["RTP"] * 9 + ["FEDNOW"] * 5 + ["ZELLE"] * 8 +
         ["FEDWIRE"] * 3 + ["CHIPS"] * 2 + ["CASH"] * 2)
SEC_CODES  = ["PPD", "CCD", "WEB"]                     # Nacha ACH standard entry class codes
CURRENCIES = ["USD"] * 96 + ["EUR", "GBP", "MXN", "CAD"]
REMITTANCE = ["INVOICE PAYMENT", "PAYROLL", "VENDOR SETTLEMENT", "REFUND", "SUBSCRIPTION",
              "INTERCOMPANY", "LOAN REPAYMENT", "RENT", "CONSULTING FEE", "GOODS PURCHASE"]
# Consumer counterparties (individuals) — used for the consumer side of C2B / C2C payments.
CLEAN_NAMES = [
    "James Wilson", "Mary Johnson", "Robert Davis", "Patricia Miller", "Michael Brown",
    "Jennifer Garcia", "William Martinez", "Linda Rodriguez", "David Anderson", "Barbara Taylor",
    "Richard Thomas", "Susan Hernandez", "Joseph Moore", "Karen Jackson", "Christopher Lee",
    "Nancy White", "Daniel Harris", "Betty Clark", "Matthew Lewis", "Sandra Walker",
]
# Business counterparties (legal entities) — the B2B side of wire flow and the payee side of bill pay.
BUSINESS_NAMES = [
    "Meridian Logistics LLC", "Cascade Manufacturing Inc.", "Summit Freight Corp",
    "Blue Ridge Wholesale LLC", "Pioneer Steel & Supply Inc.", "Harbor Point Trading Co",
    "Evergreen Distribution Inc.", "Ironwood Construction LLC", "Cedar Valley Foods Corp",
    "Atlas Industrial Partners LLC", "Northstar Energy Corp", "Granite Peak Holdings Inc.",
    "Silverline Technologies Inc.", "Redwood Property Group LLC", "Cobalt Materials Corp",
    "Vanguard Freight Systems Inc.", "Keystone Utilities Corp", "Brightwater Services LLC",
    "Sterling Insurance Group Inc.", "Copperfield Retail Corp",
]
SANCTIONED_NAMES = ["Ramzan Kadyrov", "Viktor Bout"]   # planted — trip sanctions; kept RARE (~2%)

def pick(col, values):
    """1-based element_at over a literal array indexed by a non-negative int column."""
    a = F.array(*[F.lit(v) for v in values])
    return F.element_at(a, (col % F.lit(len(values))).cast("int") + F.lit(1))

def to_payment(df):
    v = F.col("value")
    di = v % F.lit(len(BANKS))                          # debtor bank index
    ci = (v + F.lit(3)) % F.lit(len(BANKS))             # creditor bank index (offset so it differs)
    amount = (((v * F.lit(7919)) % F.lit(48000)) + F.lit(50)).cast("decimal(18,2)")
    rail = pick(v, RAILS)
    is_wire = rail.isin("FEDWIRE", "CHIPS", "SWIFT")
    is_ach  = rail == F.lit("ACH")
    is_low  = rail.isin("ACH", "RTP", "FEDNOW", "ZELLE")
    # Party type is value-derived and correlated to the rail so the Scene 2 filters are consistent:
    #   high-value rails (Fedwire/CHIPS/SWIFT) are ~99% B2B (corporate wires);
    #   low-value rails (ACH/RTP/FedNow/Zelle) are ~75% C2B (bill pay) / ~25% C2C (P2P);
    #   everything else (card/cash) is treated as C2B.
    party_type = (
        F.when(is_wire, F.when((v % F.lit(100)) == F.lit(0), F.lit("C2B")).otherwise(F.lit("B2B")))
         .when(is_low,  F.when((v % F.lit(4))   == F.lit(0), F.lit("C2C")).otherwise(F.lit("C2B")))
         .otherwise(F.lit("C2B"))
    )
    # Debtor (originator): a business only when B2B; otherwise a consumer.
    debtor_name = F.when(party_type == F.lit("B2B"), pick(di, BUSINESS_NAMES)).otherwise(pick(v, CLEAN_NAMES))
    # Creditor (beneficiary): a business for B2B & C2B (bill pay), a consumer for C2C — with the
    # existing ~2% sanctioned-name override kept on top so book-level OFAC hits still appear.
    creditor_base = F.when(party_type.isin("B2B", "C2B"), pick(ci, BUSINESS_NAMES)).otherwise(pick(v + F.lit(1), CLEAN_NAMES))
    creditor_name = F.when((v % F.lit(50)) == F.lit(0), pick(v, SANCTIONED_NAMES)).otherwise(creditor_base)
    return df.select(
        # Random id so a fresh-checkpoint restart always INSERTs new rows (never upserts PAY-0..
        # over existing rows, which made the count look frozen). Other fields stay value-derived.
        F.concat(F.lit("PAY-"), F.expr("replace(uuid(),'-','')")).alias("payment_id"),
        F.concat(F.lit("CUST-US-"), (v % F.lit(1_000_000)).cast("string")).alias("customer_id"),
        rail.alias("rail"),
        # Message standard by rail (Fedwire/CHIPS on ISO 20022 pacs.008; SWIFT on MT103; ACH on Nacha).
        F.when(rail.isin("FEDWIRE", "CHIPS", "RTP", "FEDNOW"), F.lit("ISO20022_PACS008"))
         .when(rail == F.lit("SWIFT"), F.lit("SWIFT_MT103"))
         .when(is_ach, F.lit("NACHA_ACH"))
         .when(rail == F.lit("CARD"), F.lit("ISO8583"))
         .otherwise(F.lit("PROPRIETARY")).alias("message_standard"),
        amount.alias("amount"),
        pick(v, CURRENCIES).alias("currency"),
        party_type.alias("party_type"),
        # Debtor (originator) side — business for B2B, else a consumer
        debtor_name.alias("debtor_name"),
        pick(di, BANK_NAMES).alias("debtor_agent_name"),
        pick(di, BANK_BICS).alias("debtor_agent_bic"),
        pick(di, BANK_ABAS).alias("debtor_routing_aba"),
        F.concat(F.lit("DDA"), F.lpad(((v * F.lit(31)) % F.lit(1_0000_0000)).cast("string"), 8, "0")).alias("debtor_account"),
        pick(v, STATE_POOL).alias("origin_state"),
        # Creditor (beneficiary) side — business for B2B/C2B, consumer for C2C; ~2% sanctioned (rare hits)
        creditor_name.alias("creditor_name"),
        pick(ci, BANK_NAMES).alias("creditor_agent_name"),
        pick(ci, BANK_BICS).alias("creditor_agent_bic"),
        pick(ci, BANK_ABAS).alias("creditor_routing_aba"),
        F.concat(F.lit("DDA"), F.lpad(((v * F.lit(37)) % F.lit(1_0000_0000)).cast("string"), 8, "0")).alias("creditor_account"),
        pick(v * F.lit(13) + F.lit(5), STATE_POOL).alias("dest_state"),
        # Message identifiers
        F.concat(F.lit("E2E-"), F.upper(F.substring(F.sha2(v.cast("string"), 256), 1, 16))).alias("end_to_end_id"),
        F.when(is_ach, pick(v, SEC_CODES)).otherwise(F.lit(None)).alias("ach_sec_code"),
        # Fedwire IMAD (input message accountability data): YYYYMMDD + source + seq — plausible format.
        F.when(is_wire,
               F.concat(F.date_format(F.col("timestamp"), "yyyyMMdd"), F.lit("IMAD"),
                        F.lpad(((v) % F.lit(1_000000)).cast("string"), 6, "0"))
               ).otherwise(F.lit(None)).alias("fedwire_imad"),
        pick(v, REMITTANCE).alias("remittance_info"),
        F.col("timestamp").alias("event_ts"),
    )

# COMMAND ----------
# MAGIC %md ## 3. Screening — endpoint UDF DISABLED (inline test)
# MAGIC The per-record endpoint call is commented out to isolate throughput; sanctions/AML are
# MAGIC scored INLINE against a broadcast watchlist (sub-ms, no HTTP). Uncomment `screen_name` and
# MAGIC re-wire it in section 4 to compare cadence against the endpoint version.

# COMMAND ----------
SANCTIONED = ["RAMZAN KADYROV", "VIKTOR BOUT"]   # inline watchlist (broadcast); planted book-level hits

# --- DISABLED per-record endpoint UDF (suspected throughput bottleneck) ---
# _host  = dbutils.secrets.get(secret_scope, "databricks_host")
# _token = dbutils.secrets.get(secret_scope, "databricks_token")
# _url   = f"{_host}/serving-endpoints/{endpoint_name}/invocations"
# _sanctions_schema = StructType([StructField("verdict", StringType()),
#                                 StructField("score", DoubleType()),
#                                 StructField("matched", StringType())])
# @F.udf(returnType=_sanctions_schema)
# def screen_name(name):
#     import requests
#     try:
#         resp = requests.post(_url,
#             headers={"Authorization": f"Bearer {_token}", "Content-Type": "application/json"},
#             json={"dataframe_records": [{"name": name or ""}]}, timeout=20)
#         p = (resp.json().get("predictions") or [{}])[0]
#         return (p.get("verdict", "CLEAR"), float(p.get("score", 0.0) or 0.0), p.get("matched_name", ""))
#     except Exception:
#         return ("ERROR", None, None)

# COMMAND ----------
# MAGIC %md ## 4. Score the five dimensions → verdict → start the RTM query

# COMMAND ----------
HIGH_VALUE_RAILS = ["FEDWIRE", "CHIPS", "SWIFT"]
LOW_VALUE_RAILS  = ["ACH", "RTP", "FEDNOW", "ZELLE"]
TH_HIGH, TH_LOW, TH_AML, TH_FRAUD, TH_SANC = 0.80, 0.75, 0.82, 0.70, 0.85

payments = to_payment(read_source())

h = F.abs(F.hash(F.col("payment_id")))
name_u = F.upper(F.col("creditor_name"))
high_value = F.when(F.col("rail").isin(HIGH_VALUE_RAILS),
                    F.least(F.lit(1.0), F.col("amount") / F.lit(50000.0))).otherwise((h % F.lit(20)) / F.lit(100.0))
low_value  = F.when(F.col("rail").isin(LOW_VALUE_RAILS),
                    ((h % F.lit(35)) / F.lit(100.0))).otherwise((h % F.lit(15)) / F.lit(100.0))
# Sanctions: watchlist membership → OFAC SDN hit (~2%); otherwise a low deterministic score. No HTTP.
sanc_score  = F.when(name_u.isin(SANCTIONED), F.lit(0.97)).otherwise((h % F.lit(11)) / F.lit(100.0))
# AML is an INDEPENDENT signal (name / adverse-media style), NOT tied to the sanctioned names, so the
# flow shows AML hits distinct from sanctions: ~1.5% fire a hit (≥0.82), ~4% land in the amber band
# (elevated, below threshold), the rest score low. Deterministic over the payment id hash.
aml_score   = (F.when((h % F.lit(67)) == F.lit(0), F.lit(0.88))
                .when((h % F.lit(23)) == F.lit(0), F.lit(0.62))
                .otherwise((h % F.lit(41)) / F.lit(100.0)))
fraud_score = (F.abs(F.hash(F.col("payment_id"), F.lit(7))) % F.lit(25)).cast("double") / F.lit(100.0)

result = payments.select(
    "payment_id", "customer_id", "rail", "message_standard", "amount", "currency", "party_type",
    "debtor_name", "debtor_agent_name", "debtor_agent_bic", "debtor_routing_aba", "debtor_account", "origin_state",
    "creditor_name", "creditor_agent_name", "creditor_agent_bic", "creditor_routing_aba", "creditor_account", "dest_state",
    "end_to_end_id", "ach_sec_code", "fedwire_imad", "remittance_info", "event_ts",
    F.round(high_value, 4).cast("decimal(5,4)").alias("high_value_score"),
    F.round(low_value, 4).cast("decimal(5,4)").alias("low_value_score"),
    F.round(aml_score, 4).cast("decimal(5,4)").alias("aml_score"),
    F.round(fraud_score, 4).cast("decimal(5,4)").alias("fraud_score"),
    F.round(sanc_score, 4).cast("decimal(5,4)").alias("sanctions_score"),
    # Verdict/status are AML + sanctions only — fraud is no longer a screening dimension in the demo.
    F.when((aml_score >= F.lit(TH_AML)) | (sanc_score >= F.lit(TH_SANC)), "hit")
     .otherwise("clear").alias("screening_status"),
    F.when((aml_score >= F.lit(TH_AML)) | (sanc_score >= F.lit(TH_SANC)), "hold")
     .otherwise("pass").alias("verdict"),
    F.lit(False).alias("is_subject"),
    F.current_timestamp().alias("screened_at"),
)

def start_query():
    return (
        result.writeStream
        .format("postgresql")
        .outputMode("update")
        .option("endpoint", lb_endpoint)
        .option("database", lb_database)
        .option("dbtable", lb_table)                    # upsert on PRIMARY KEY (payment_id)
        .option("batchinterval", "250 milliseconds")    # flush to Postgres frequently for a live UI ticker
        .option("batchsize", "20")                      # or every 20 rows, whichever first
        .option("checkpointLocation", CHECKPOINT)
        .trigger(realTime=batch_duration)
        .queryName("afc_demo_payment_network_rtm")
        .start()
    )

# Supervisor: a demo screen must never stop moving. The native Lakebase sink fails the query
# if a transient (e.g. an autoscaling endpoint bounce) exhausts its retries; without this the
# run lingers "RUNNING" while the query is actually dead. Restart from checkpoint on any stop,
# so the stream self-heals. (This is a job, not the interactive notebook — supervised await is
# the right pattern here.)
import time  # noqa: E402
_attempt = 0
while True:
    q = start_query()
    _attempt += 1
    print(f"RTM payment-network query started (attempt {_attempt}):", q.id)
    q.awaitTermination()
    print("query terminated; exception:", q.exception())
    time.sleep(5)   # brief backoff before resuming from checkpoint
