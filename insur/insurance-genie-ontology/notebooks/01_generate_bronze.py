# Databricks notebook source
# MAGIC %md
# MAGIC # U2 — Synthetic P&C bronze layer
# MAGIC
# MAGIC **Acme Mutual P&C Genie Ontology demo** · four lines of business (ADR-0001) · deterministic (NFR-09)
# MAGIC
# MAGIC ## The one design rule that matters
# MAGIC
# MAGIC **Losses are generated from frequency × severity × development, never back-solved from a target
# MAGIC loss ratio.** Back-solving produces data that is internally inconsistent — triangles that do not
# MAGIC tie to the loss ratios, development factors that wobble, severity distributions that do not match
# MAGIC their own claims — and an actuary spots that in about thirty seconds. Every loss ratio in this demo
# MAGIC is an *emergent property* of the generated claims, which is also why the numbers are allowed to be
# MAGIC slightly untidy.
# MAGIC
# MAGIC ## What makes the central demo question answerable
# MAGIC
# MAGIC The demo turns on *"what was our loss ratio for Commercial General Liability, accident year 2025?"*
# MAGIC having a materially different answer on a paid basis versus an ultimate basis. That requires
# MAGIC short-tail and long-tail business in **one book**, with genuinely different payout patterns:
# MAGIC
# MAGIC | Tail class | Lines | Paid @12mo | Incurred @12mo | 12mo→ult LDF |
# MAGIC | --- | --- | --- | --- | --- |
# MAGIC | `SHORT` | Auto collision/comp/PD, home property | 0.99 | 1.00 | 1.01 |
# MAGIC | `MEDIUM` | Farm property, BOP property, comm. auto PD | 0.90 | 0.98 | 1.02 |
# MAGIC | `LONG` | Auto BI, home liability, Workers Comp | 0.34 | 0.66 | 1.52 |
# MAGIC | `VERY_LONG` | **Commercial General Liability** | **0.20** | **0.52** | **1.92** |
# MAGIC
# MAGIC GL paying only 20% of ultimate at 12 months is what makes a paid-basis answer wrong rather than
# MAGIC merely incomplete. FR-1 requires that ratio to land in 0.15–0.30; it is 0.20 by construction.
# MAGIC
# MAGIC ## Determinism
# MAGIC
# MAGIC Spark's `rand(seed)` is only stable for a fixed partitioning, which we cannot guarantee across
# MAGIC serverless runs. So all randomness is derived from `xxhash64(stable_key, salt)` mapped into
# MAGIC `[0,1)` — identical results regardless of partition count, cluster size, or execution order.
# MAGIC Normals come from Box–Muller on two such uniforms.
# MAGIC
# MAGIC ## Actuarial assumptions live in Delta, not in this file
# MAGIC
# MAGIC Frequency, severity, development patterns, and large-loss thresholds are written to
# MAGIC `ref_*` parameter tables. Downstream notebooks and the demo app read them from there rather than
# MAGIC redeclaring them, so there is exactly one source of truth for every assumption — and the app can
# MAGIC show a viewer the assumptions behind any number it displays.
# MAGIC
# MAGIC > Synthetic, illustrative data. Not actuarial work product; no reserve opinion. No PII.

# COMMAND ----------

# MAGIC %md ## Parameters

# COMMAND ----------

dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")
dbutils.widgets.text("data_seed", "20260922")
dbutils.widgets.text("policy_terms", "120000", "Target policy-term count (120000 = the validated demo size)")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")

import re

def _q(name: str) -> str:
    """Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen)."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"

if not CATALOG or not SCHEMA:
    raise ValueError("The `catalog` and `schema` widgets are required (the bundle variables supply them).")
FQ = f"{_q(CATALOG)}.{_q(SCHEMA)}"
SEED = int(dbutils.widgets.get("data_seed"))
N_TERMS = int(dbutils.widgets.get("policy_terms"))

# Valuation date. Everything is generated as-of this date, so partially developed accident years are
# partially developed *for the right reason* rather than by truncation.
DATA_AS_OF = "2026-08-31"
INCEPT_FROM = "2022-01-01"   # gives AY2022-2025 real maturity for triangles, AY2026 partial

spark.sql(f"USE CATALOG {_q(CATALOG)}")
spark.sql(f"USE SCHEMA {_q(SCHEMA)}")
spark.conf.set("spark.sql.shuffle.partitions", "auto")

print(f"{FQ} · seed={SEED} · target terms={N_TERMS:,} · as-of {DATA_AS_OF}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Deterministic randomness helpers
# MAGIC
# MAGIC `u(key, salt)` → uniform `[0,1)`. `norm(key, s1, s2)` → standard normal via Box–Muller.
# MAGIC `lognorm(...)` → lognormal with a given mean and sigma, parameterised so the **mean** is the input
# MAGIC (not the median), because severity assumptions are quoted as means.

# COMMAND ----------

from pyspark.sql import functions as F, Window as W
from pyspark.sql.types import (StructType, StructField, StringType, IntegerType,
                               DoubleType, DateType, LongType)
import math

def u(key, salt: int):
    """Uniform [0,1) from a stable key. Partition-independent, so fully reproducible."""
    k = F.concat_ws("|", F.col(key) if isinstance(key, str) else key, F.lit(f"{SEED}:{salt}"))
    # xxhash64 can be negative; abs of the low 52 bits keeps it well inside double precision.
    return (F.abs(F.xxhash64(k)) % F.lit(1 << 52)) / F.lit(float(1 << 52))

def norm(key, salt: int):
    """Standard normal via Box-Muller on two independent uniforms."""
    u1 = F.greatest(u(key, salt), F.lit(1e-12))       # guard log(0)
    u2 = u(key, salt + 7919)                           # prime offset -> independent stream
    return F.sqrt(-2.0 * F.log(u1)) * F.cos(2.0 * math.pi * u2)

def lognorm(key, salt: int, mean_col, sigma_col):
    """Lognormal with the given ARITHMETIC MEAN and sigma.

    mu = ln(mean) - sigma^2/2 so that E[X] = mean. Severity is always quoted as a mean, and
    treating a quoted mean as a median would understate every severity by roughly exp(sigma^2/2)
    (about 50% at sigma=0.95) - a large and silent error.
    """
    mu = F.log(mean_col) - (sigma_col * sigma_col) / 2.0
    return F.exp(mu + sigma_col * norm(key, salt))

def pick(key, salt: int, choices):
    """Weighted categorical pick. `choices` = [(value, weight), ...].

    Builds a cumulative-weight ladder of when/otherwise. Weights need not sum to 1 - they are
    normalised by their own total, so shares can be edited above without rebalancing by hand.
    """
    total = float(sum(w for _, w in choices))
    r = u(key, salt) * F.lit(total)
    out, acc = None, 0.0
    for i, (val, w) in enumerate(choices):
        acc += w
        if i == len(choices) - 1:                      # last branch catches the remainder
            out = out.otherwise(F.lit(val))
        elif out is None:
            out = F.when(r < F.lit(acc), F.lit(val))
        else:
            out = out.when(r < F.lit(acc), F.lit(val))
    return out

print("helpers ready")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Reference data — the actuarial assumptions
# MAGIC
# MAGIC Every number here is an input we can defend, and every one is written to a `ref_` table so the
# MAGIC validation report and the app read the same values this generator used.

# COMMAND ----------

# --- Lines of business. `exposure_unit` is the natural denominator for frequency and pure premium;
# --- using policy count instead is the classic error the Earned Exposure Page warns about.
# ---
# --- `target_loss_ratio` is the PERMISSIBLE loss ratio: the share of premium expected to pay
# --- indemnity, i.e. 1 - expense ratio - profit provision. Rates are DERIVED from it further down
# --- rather than hand-picked, which is both how real pricing works and self-calibrating: change a
# --- frequency or severity assumption and premium follows automatically.
LOBS = [
    # lob, sub_lob, exposure_unit, share, target_loss_ratio, cat_load, large_loss_threshold
    ("Personal Auto",     "Private Passenger Auto", "car_year",        0.400, 0.68, 0.00,   100_000),
    ("Homeowners",        "Homeowners",             "house_year",      0.270, 0.62, 0.14,   250_000),
    ("Farm & Ag",         "Farm & Ranch",           "farm_policy_year",0.090, 0.63, 0.16,   500_000),
    ("Commercial Lines",  "Businessowners (BOP)",   "bop_policy_year", 0.085, 0.58, 0.07,   500_000),
    ("Commercial Lines",  "Commercial Auto",        "comm_car_year",   0.060, 0.66, 0.00,   500_000),
    ("Commercial Lines",  "General Liability",      "gl_receipts_k",   0.055, 0.60, 0.00, 1_000_000),
    ("Commercial Lines",  "Workers Compensation",   "payroll_hundreds",0.040, 0.65, 0.00, 1_000_000),
]

# Share of reported claims that close with NO indemnity payment, by tail class. Liability claims close
# at zero far more often than property claims. Used both when generating claims and when deriving
# rates, so the two stay consistent.
CWP_RATE = {"SHORT": 0.072, "MEDIUM": 0.072, "LONG": 0.185, "VERY_LONG": 0.185}

# --- Perils, with frequency (per exposure unit), severity mean, lognormal sigma, and tail class.
# --- Liability perils carry higher sigma (fatter tail) and longer development. These two facts
# --- together are what make the long-tail trap real rather than asserted.
PERILS = [
    # sub_lob, peril, freq_per_unit, sev_mean, sigma, tail_class, alae_load
    ("Private Passenger Auto", "Collision",              0.0295,  5_600,  0.95, "SHORT",     0.04),
    ("Private Passenger Auto", "Comprehensive",          0.0180,  2_900,  1.15, "SHORT",     0.03),
    ("Private Passenger Auto", "Property Damage Liab",    0.0155,  4_900,  1.00, "SHORT",     0.06),
    ("Private Passenger Auto", "Bodily Injury Liab",      0.0062, 23_500,  1.45, "LONG",      0.22),
    ("Private Passenger Auto", "Uninsured Motorist",      0.0021, 18_200,  1.40, "LONG",      0.18),
    ("Homeowners",             "Wind & Hail",             0.0205, 12_400,  1.25, "SHORT",     0.04),
    ("Homeowners",             "Water & Freezing",        0.0142,  9_800,  1.10, "MEDIUM",    0.05),
    ("Homeowners",             "Fire & Lightning",        0.0038, 46_000,  1.35, "MEDIUM",    0.06),
    ("Homeowners",             "Theft & Vandalism",       0.0061,  4_600,  1.05, "SHORT",     0.04),
    ("Homeowners",             "Personal Liability",      0.0018, 19_500,  1.50, "LONG",      0.24),
    ("Farm & Ranch",           "Farm Structures",         0.0210, 29_500,  1.30, "MEDIUM",    0.05),
    ("Farm & Ranch",           "Livestock Mortality",     0.0165,  6_700,  1.15, "SHORT",     0.03),
    ("Farm & Ranch",           "Farm Machinery",          0.0148, 22_800,  1.20, "MEDIUM",    0.05),
    ("Farm & Ranch",           "Farm Liability",          0.0032, 26_500,  1.50, "LONG",      0.25),
    ("Businessowners (BOP)",   "Commercial Property",     0.0295, 18_600,  1.30, "MEDIUM",    0.06),
    ("Businessowners (BOP)",   "Business Interruption",   0.0072, 31_000,  1.25, "MEDIUM",    0.08),
    ("Commercial Auto",        "Comm Auto Physical Dmg",  0.0420,  9_100,  1.05, "MEDIUM",    0.05),
    ("Commercial Auto",        "Comm Auto Liability",     0.0210, 34_000,  1.55, "LONG",      0.26),
    # GL and WC frequencies are per unit of a MONETARY exposure base, so they are orders of magnitude
    # smaller than a per-vehicle or per-dwelling frequency. GL units are $1,000 of receipts (mean 2,400
    # units = $2.4M); WC units are $100 of payroll (mean 9,500 units = $950K). Quoting a
    # per-car-year-sized frequency against those bases implies dozens of claims per policy - the exact
    # error the Earned Exposure Page warns about, in reverse.
    ("General Liability",      "Premises Liability",   0.000125, 38_500,  1.60, "VERY_LONG", 0.30),
    ("General Liability",      "Products Liability",   0.0000417,62_000,  1.75, "VERY_LONG", 0.34),
    ("Workers Compensation",   "WC Medical",           0.000116, 14_200,  1.30, "LONG",      0.09),
    ("Workers Compensation",   "WC Indemnity",         0.0000421,33_500,  1.45, "LONG",      0.12),
]

ref_peril = spark.createDataFrame(
    PERILS,
    "sub_lob string, peril string, freq_per_unit double, severity_mean double, "
    "severity_sigma double, tail_class string, alae_load double",
)

# --- Derive the rate per exposure unit from expected pure premium.
#
#     pure premium per unit = SUM over perils of  frequency x severity x (1 - CWP rate)
#     rate per unit         = pure premium / target loss ratio, grossed up for the cat load
#
# This is the direction real pricing runs, and it is the OPPOSITE of back-solving losses from a
# target loss ratio (which NFR-04 forbids, because it makes the data internally inconsistent).
# Losses stay a pure consequence of frequency x severity x development; only PRICE is derived.
#
# Realised loss ratios will scatter around the target rather than hitting it exactly, because of
# catastrophes, the reserve-strengthening drift, the mix-shift uplift, lognormal noise and
# development. That scatter is desirable - a book that hits its target loss ratio precisely in every
# segment is a book nobody believes.
_pp = {}
for sub_lob, peril, freq, sev, sigma, tail, alae in PERILS:
    _pp[sub_lob] = _pp.get(sub_lob, 0.0) + freq * sev * (1.0 - CWP_RATE[tail])

RATES = {}
for lob, sub_lob, unit, share, target_lr, cat_load, thresh in LOBS:
    RATES[sub_lob] = (_pp[sub_lob] / target_lr) * (1.0 + cat_load)

print("derived rates (pure premium -> rate per exposure unit):")
for lob, sub_lob, unit, share, target_lr, cat_load, thresh in LOBS:
    print(f"  {sub_lob:26} pure premium {_pp[sub_lob]:>10.2f} / target LR {target_lr:.2f} "
          f"x cat load {1 + cat_load:.2f}  ->  rate {RATES[sub_lob]:>10.2f} per {unit}")

ref_lob = spark.createDataFrame(
    [(l, s, e, sh, RATES[s], tlr, cl, th) for l, s, e, sh, tlr, cl, th in LOBS],
    "lob string, sub_lob string, exposure_unit string, portfolio_share double, "
    "base_rate_per_unit double, target_loss_ratio double, cat_load double, large_loss_threshold int",
)

# --- Development patterns: cumulative % of ULTIMATE paid / incurred at each development age (months).
# --- Incurred always runs ahead of paid (adjusters reserve before they pay), and both converge to 1.0.
# --- The gap between them at a given age IS the case reserve.
DEV = {
    "SHORT":     {"paid": [(0,0.45),(3,0.82),(6,0.93),(9,0.97),(12,0.99),(15,1.0)],
                  "incurred": [(0,0.88),(3,0.96),(6,0.99),(9,1.0)]},
    "MEDIUM":    {"paid": [(0,0.25),(3,0.55),(6,0.72),(9,0.83),(12,0.90),(18,0.96),(24,0.99),(30,1.0)],
                  "incurred": [(0,0.70),(3,0.85),(6,0.92),(9,0.96),(12,0.98),(18,1.0)]},
    "LONG":      {"paid": [(0,0.06),(6,0.18),(12,0.34),(18,0.48),(24,0.60),(30,0.70),(36,0.79),
                           (42,0.86),(48,0.91),(54,0.95),(60,0.97),(72,0.99),(84,1.0)],
                  "incurred": [(0,0.35),(6,0.52),(12,0.66),(18,0.76),(24,0.83),(30,0.88),(36,0.92),
                               (42,0.95),(48,0.97),(54,0.98),(60,0.99),(72,1.0)]},
    "VERY_LONG": {"paid": [(0,0.03),(6,0.10),(12,0.20),(18,0.29),(24,0.39),(30,0.48),(36,0.57),
                           (42,0.65),(48,0.73),(54,0.79),(60,0.85),(66,0.89),(72,0.93),(78,0.96),
                           (84,0.98),(96,1.0)],
                  "incurred": [(0,0.22),(6,0.38),(12,0.52),(18,0.62),(24,0.70),(30,0.77),(36,0.82),
                               (42,0.86),(48,0.90),(54,0.93),(60,0.95),(66,0.96),(72,0.98),
                               (84,0.99),(96,1.0)]},
}

dev_rows = []
for tc, pats in DEV.items():
    ages = sorted({a for k in pats for a, _ in pats[k]})
    for age in ages:
        def interp(series, x):
            # step-and-linear interpolation, clamped to 1.0 at the tail
            pts = sorted(series)
            if x <= pts[0][0]:
                return pts[0][1]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                if x0 <= x <= x1:
                    return y0 + (y1 - y0) * ((x - x0) / (x1 - x0) if x1 != x0 else 0)
            return 1.0
        dev_rows.append((tc, age, round(interp(pats["paid"], age), 4),
                         round(interp(pats["incurred"], age), 4)))

ref_dev = spark.createDataFrame(
    dev_rows, "tail_class string, dev_age_months int, cum_paid_pct double, cum_incurred_pct double")

# --- States. Ohio weighted heaviest (Acme Mutual's home state).
STATES = [("OH",0.20),("TX",0.11),("PA",0.08),("IN",0.07),("IL",0.07),("NC",0.06),("VA",0.06),
          ("TN",0.05),("GA",0.05),("MO",0.05),("IA",0.045),("KS",0.04),("KY",0.04),("SC",0.035),
          ("WV",0.025),("NE",0.025)]
ref_state = spark.createDataFrame(
    [(s, w, round(0.86 + 0.44 * ((i * 7919) % 97) / 97.0, 4)) for i, (s, w) in enumerate(STATES)],
    "state string, portfolio_share double, state_rate_factor double")

# --- Named CATASTROPHE events. Fictional by requirement (NFR-05): a real PCS event name would
# --- imply real loss data. Storm Corwin is the demo's headline cat (planted insight #1).
CATS = [
    # code, name, peril, start, end, states, event_intensity, claim_severity_mult
    #
    # TWO separate dials, because they do different jobs and conflating them produced an 858% quarterly
    # loss ratio in an earlier run:
    #   event_intensity     - how WIDELY the event hits; drives the share of exposed risks damaged.
    #   claim_severity_mult - how HARD it hits each one. A hail claim is a roof replacement: dearer than
    #                         an average wind claim, but not five times dearer.
    # A single 4.6x multiplier used for both meant Storm Corwin damaged 16% of every exposed policy at
    # 4.6x severity - a loss twelve times the affected lines' quarterly premium, i.e. an event that ends
    # the company rather than one that makes a demo point.
    ("CAT-2023-014", "Storm Ashlin",     "Wind & Hail",      "2023-05-08", "2023-05-11", "OH,IN,KY",    0.52, 1.40),
    ("CAT-2024-007", "Winter Storm Brann","Water & Freezing","2024-01-14", "2024-01-19", "OH,PA,WV,IN", 0.45, 1.30),
    ("CAT-2025-009", "Storm Corwin",     "Wind & Hail",      "2025-05-14", "2025-05-18", "OH,TX",       1.00, 1.95),
    ("CAT-2025-017", "Hurricane Delwyn", "Wind & Hail",      "2025-09-02", "2025-09-07", "NC,SC,VA",    0.70, 1.85),
    ("CAT-2026-004", "Storm Emrys",      "Wind & Hail",      "2026-04-22", "2026-04-25", "IA,NE,KS,MO", 0.60, 1.45),
]
# Dates are declared as STRING here and cast afterwards. Arrow backs a `date` column with int32
# (days since epoch), so handing a date string straight into a `date` column fails with
# "object of type str cannot be converted to int" - and a post-hoc withColumn is too late.
ref_cat = spark.createDataFrame(
    CATS, "cat_event_code string, cat_event_name string, primary_peril string, "
          "event_start string, event_end string, affected_states string, "
          "event_intensity double, claim_severity_mult double") \
    .withColumn("event_start", F.to_date("event_start")) \
    .withColumn("event_end", F.to_date("event_end"))

# --- Distribution channels. Digital Direct is the fast-growing channel that hides a deteriorating
# --- segment behind a stable blended loss ratio (planted insight #5).
CHANNELS = [("Independent Agent",0.46,0.155),("Exclusive Agent",0.31,0.120),
            ("Direct",0.14,0.085),("Digital Direct",0.09,0.060)]
ref_channel = spark.createDataFrame(
    CHANNELS, "distribution_channel string, portfolio_share double, expense_ratio double")

# --- Reinsurance. The per-risk XOL and the cat treaty are what make gross and net diverge exactly
# --- in a cat quarter (planted insight #4).
TREATIES = [
    ("TR-QS-PL","Quota Share","Personal Auto",       0,          0, 0.10, 2022, 2026),
    ("TR-XOL-PR","Per Risk XOL","Homeowners",        500_000, 4_500_000, 0.95, 2022, 2026),
    ("TR-XOL-FM","Per Risk XOL","Farm & Ag",         750_000, 9_250_000, 0.95, 2022, 2026),
    ("TR-XOL-CL","Per Risk XOL","Commercial Lines",1_000_000,14_000_000, 0.95, 2022, 2026),
    ("TR-CAT-AGG","Cat Aggregate XOL","All Lines", 25_000_000,175_000_000,0.90, 2022, 2026),
]
ref_treaty = spark.createDataFrame(
    TREATIES, "treaty_id string, treaty_type string, lob_scope string, attachment_point long, "
              "limit_amount long, cession_pct double, effective_year int, expiry_year int")

for name, df in [("ref_line_of_business", ref_lob), ("ref_peril", ref_peril),
                 ("ref_development_pattern", ref_dev), ("ref_state", ref_state),
                 ("ref_cat_event", ref_cat), ("ref_distribution_channel", ref_channel),
                 ("ref_reinsurance_treaty", ref_treaty)]:
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(name)
    print(f"  {name:28} {df.count():>5} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Rate level index
# MAGIC
# MAGIC Rate change by line and quarter, so the book has a rate history rather than a flat price. This is
# MAGIC what makes written-vs-earned rate change (and its lag) demonstrable: earned rate change trails
# MAGIC written by roughly half a policy term, so a rate increase does not relieve the loss ratio when the
# MAGIC written number says it should.
# MAGIC
# MAGIC Personal Auto carries the largest increases, reflecting the severity inflation that also drives
# MAGIC the reserve-strengthening story in bodily injury.

# COMMAND ----------

RATE_WAVES = {   # sub_lob -> annualised written rate change by calendar year
    "Private Passenger Auto": {2022: 0.032, 2023: 0.118, 2024: 0.142, 2025: 0.086, 2026: 0.041},
    "Homeowners":             {2022: 0.045, 2023: 0.092, 2024: 0.115, 2025: 0.098, 2026: 0.062},
    "Farm & Ranch":           {2022: 0.028, 2023: 0.051, 2024: 0.074, 2025: 0.068, 2026: 0.045},
    "Businessowners (BOP)":   {2022: 0.021, 2023: 0.043, 2024: 0.062, 2025: 0.055, 2026: 0.038},
    "Commercial Auto":        {2022: 0.048, 2023: 0.081, 2024: 0.096, 2025: 0.089, 2026: 0.071},
    "General Liability":      {2022: 0.019, 2023: 0.034, 2024: 0.058, 2025: 0.072, 2026: 0.065},
    "Workers Compensation":   {2022:-0.021, 2023:-0.014, 2024: 0.008, 2025: 0.026, 2026: 0.034},
}

rate_rows = []
for sub_lob, waves in RATE_WAVES.items():
    idx = 1.0
    for yr in sorted(waves):
        for q in range(1, 5):
            idx *= (1.0 + waves[yr]) ** 0.25
            rate_rows.append((sub_lob, yr, q, round(idx, 6), round(waves[yr], 4)))

ref_rate = spark.createDataFrame(
    rate_rows, "sub_lob string, rate_year int, rate_quarter int, rate_level_index double, "
               "annual_written_rate_change double")
ref_rate.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("ref_rate_level")
print(f"ref_rate_level {ref_rate.count()} rows")

# COMMAND ----------

# MAGIC %md ## Agencies

# COMMAND ----------

N_AGENCY = 900
agency = (
    spark.range(N_AGENCY).withColumnRenamed("id", "n")
    .withColumn("agency_id", F.concat(F.lit("AGY-"), F.lpad((F.col("n") + 10001).cast("string"), 6, "0")))
    .withColumn("distribution_channel", pick("agency_id", 11, [(c, w) for c, w, _ in CHANNELS]))
    .withColumn("state", pick("agency_id", 12, STATES))
    # Synthetic agency names assembled from fictional components - never a real agency (NFR-05).
    .withColumn("agency_name", F.concat_ws(" ",
        pick("agency_id", 13, [("Buckeye",1),("Cardinal",1),("Heartland",1),("Keystone",1),
                               ("Meridian",1),("Northstar",1),("Riverbend",1),("Summit",1),
                               ("Trillium",1),("Westgate",1)]),
        pick("agency_id", 14, [("Insurance",3),("Risk",2),("Coverage",1),("Assurance",1)]),
        pick("agency_id", 15, [("Group",3),("Partners",2),("Agency",3),("Advisors",1)])))
    .withColumn("agency_tier", pick("agency_id", 16, [("Platinum",0.12),("Gold",0.25),
                                                     ("Silver",0.38),("Bronze",0.25)]))
    .drop("n")
)
agency.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("brz_agency")
print(f"brz_agency {agency.count():,}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Policy terms
# MAGIC
# MAGIC One row per annual (or semi-annual) coverage term. Written premium is built up the way a real
# MAGIC premium is — `base rate × exposure × state factor × tier factor × rate level` — so premium
# MAGIC responds to rate history and exposure rather than being drawn from a distribution.

# COMMAND ----------

lob_choices = [(f"{lob}||{sub_lob}", share) for lob, sub_lob, _u, share, _t, _c, _th in LOBS]
state_choices = STATES

terms = (
    spark.range(N_TERMS).withColumnRenamed("id", "n")
    .withColumn("policy_term_id", F.concat(F.lit("PT-"), F.lpad((F.col("n") + 1).cast("string"), 9, "0")))
    # A policy holds several sequential terms; ~2.6 terms per policy on average.
    .withColumn("policy_id", F.concat(F.lit("POL-"),
                F.lpad(((F.col("n") / F.lit(2.6)).cast("long") + 1).cast("string"), 9, "0")))
    .withColumn("_lobkey", pick("policy_id", 21, lob_choices))
    .withColumn("lob", F.split("_lobkey", "\\|\\|").getItem(0))
    .withColumn("sub_lob", F.split("_lobkey", "\\|\\|").getItem(1))
    .withColumn("state", pick("policy_id", 22, state_choices))
    .withColumn("agency_id", F.concat(F.lit("AGY-"),
                F.lpad(((u("policy_id", 23) * N_AGENCY).cast("long") + 10001).cast("string"), 6, "0")))
    # Term length: personal auto is commonly 6 months; everything else annual.
    .withColumn("term_months", F.when(F.col("sub_lob") == "Private Passenger Auto",
                                      F.when(u("policy_term_id", 24) < 0.55, F.lit(6)).otherwise(F.lit(12)))
                                .otherwise(F.lit(12)))
    .withColumn("_span_days", F.datediff(F.to_date(F.lit(DATA_AS_OF)), F.to_date(F.lit(INCEPT_FROM))))
    .withColumn("term_effective_date",
                F.date_add(F.to_date(F.lit(INCEPT_FROM)),
                           (u("policy_term_id", 25) * F.col("_span_days")).cast("int")))
    .withColumn("term_expiration_date", F.add_months("term_effective_date", F.col("term_months")))
    .withColumn("new_or_renewal", F.when(u("policy_term_id", 26) < 0.22, F.lit("New"))
                                   .otherwise(F.lit("Renewal")))
    .withColumn("underwriting_tier", pick("policy_term_id", 27,
                [("Preferred",0.30),("Standard",0.42),("Non-Standard",0.20),("High Risk",0.08)]))
)

# Exposure units, in each line's natural basis.
terms = (
    terms
    .withColumn("exposure_units", F.round(
        F.when(F.col("sub_lob") == "Private Passenger Auto", F.lit(1.0) + F.floor(u("policy_term_id", 31) * 2.6))
         .when(F.col("sub_lob") == "Homeowners", F.lit(1.0))
         .when(F.col("sub_lob") == "Farm & Ranch", F.lit(1.0))
         .when(F.col("sub_lob") == "Businessowners (BOP)", F.lit(1.0))
         .when(F.col("sub_lob") == "Commercial Auto", F.lit(1.0) + F.floor(u("policy_term_id", 32) * 5))
         # GL receipts in $000s; WC payroll in hundreds. Lognormal - business size is right-skewed.
         #
         # These means are deliberately SMALL-COMMERCIAL. An earlier version used $2.4M of receipts and
         # $950K of payroll, i.e. mid-market accounts. Because the LOB shares above are shares of POLICY
         # COUNT rather than premium, those large average premiums made commercial lines about 75% of
         # total premium and left Homeowners plus Farm at only 10% - wrong for a personal-lines-led
         # carrier, and it made any catastrophe look apocalyptic against a tiny property denominator.
         .when(F.col("sub_lob") == "General Liability",
               F.greatest(F.lit(25.0), lognorm("policy_term_id", 33, F.lit(450.0), F.lit(1.1))))
         .otherwise(F.greatest(F.lit(60.0), lognorm("policy_term_id", 34, F.lit(2200.0), F.lit(1.0)))), 2))
    .withColumn("coverage_a_limit", F.when(F.col("lob") == "Homeowners",
                    F.round(lognorm("policy_term_id", 35, F.lit(385_000.0), F.lit(0.45)), -3))
                .when(F.col("lob") == "Farm & Ag",
                    F.round(lognorm("policy_term_id", 36, F.lit(920_000.0), F.lit(0.60)), -3))
                .otherwise(F.lit(None).cast("double")))
    .withColumn("deductible", pick("policy_term_id", 37,
                [(500,0.28),(1000,0.42),(2500,0.20),(5000,0.10)]))
)

# Written premium = base rate x exposure x state x tier x rate level, with modest dispersion.
tier_factor = (F.when(F.col("underwriting_tier") == "Preferred", 0.84)
                .when(F.col("underwriting_tier") == "Standard", 1.0)
                .when(F.col("underwriting_tier") == "Non-Standard", 1.34)
                .otherwise(1.86))

# Digital Direct competes on price. This discount is the OTHER half of planted insight #5: the
# channel is not merely writing worse risks, it is writing them too cheaply. Without it, tier pricing
# correctly charges more for Non-Standard and High Risk business and almost entirely offsets the loss
# uplift - the segment's loss ratio barely moves, and the "mix shift is hiding a problem" story does
# not land. Under-pricing a fast-growing channel is also the more realistic failure mode.
channel_price_factor = F.when(F.col("distribution_channel") == "Digital Direct", F.lit(0.86)) \
                        .when(F.col("distribution_channel") == "Direct", F.lit(0.94)) \
                        .otherwise(F.lit(1.0))

terms = (
    terms
    .withColumn("rate_year", F.year("term_effective_date"))
    .withColumn("rate_quarter", F.quarter("term_effective_date"))
    .join(ref_lob.select("sub_lob", "base_rate_per_unit", "exposure_unit"), "sub_lob", "left")
    .join(ref_state.select("state", "state_rate_factor"), "state", "left")
    .join(ref_rate.select("sub_lob", "rate_year", "rate_quarter", "rate_level_index"),
          ["sub_lob", "rate_year", "rate_quarter"], "left")
    # Channel is on brz_agency, so bring it in before pricing.
    .join(spark.table("brz_agency").select("agency_id", "distribution_channel"), "agency_id", "left")
    .withColumn("written_premium", F.round(
        F.col("base_rate_per_unit") * F.col("exposure_units") * F.col("state_rate_factor")
        * tier_factor * F.coalesce(F.col("rate_level_index"), F.lit(1.0))
        * channel_price_factor
        * (F.lit(0.88) + u("policy_term_id", 41) * 0.24)
        * (F.col("term_months") / F.lit(12.0)), 2))
    .drop("_lobkey", "_span_days", "n", "base_rate_per_unit", "state_rate_factor",
          "distribution_channel")
)

terms.write.mode("overwrite").option("overwriteSchema", "true").partitionBy("lob").saveAsTable("brz_policy_term")
print(f"brz_policy_term {terms.count():,}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Claims
# MAGIC
# MAGIC Expected claim count per term is `frequency × earned exposure`, then Poisson-thinned. Accident
# MAGIC date falls inside the coverage period; report lag is longer for liability perils, which is part of
# MAGIC why those lines carry more IBNR.
# MAGIC
# MAGIC **Planted insight #1 and #4 — catastrophes.** Terms exposed in an affected state during an event
# MAGIC window get a burst of additional claims at elevated severity, tagged with the event code.
# MAGIC
# MAGIC **Planted insight #5 — mix shift.** Digital Direct in the High Risk tier carries a frequency and
# MAGIC severity uplift, so that segment deteriorates while the blended book looks steady.

# COMMAND ----------

terms_r = spark.table("brz_policy_term").join(
    spark.table("brz_agency").select("agency_id", "distribution_channel", "agency_tier"),
    "agency_id", "left")

# Fan each term out to its perils, then draw a claim count per (term, peril).
tp = (terms_r.join(ref_peril, "sub_lob", "how" if False else "left")
      .withColumn("_key", F.concat_ws(":", "policy_term_id", "peril")))

# Mix-shift uplift: concentrated, not global, so the blended number stays believable.
mix_uplift = F.when((F.col("distribution_channel") == "Digital Direct")
                    & (F.col("underwriting_tier").isin("Non-Standard", "High Risk"))
                    & (F.year("term_effective_date") >= 2024), F.lit(1.38)).otherwise(F.lit(1.0))

# Claim counts are drawn as Binomial(n_slots, lambda/n_slots), which converges to Poisson(lambda)
# for n_slots >> lambda. Each term x peril is exploded into candidate claim slots and each slot is
# accepted independently, so a policy CAN produce many claims where the exposure justifies it.
#
# An earlier version used a two-stage Bernoulli, which silently capped every policy at 2 claims and
# therefore understated frequency for any line with expected claims above 2 - invisible in aggregate
# loss ratios but badly wrong per exposure unit.
tp = (tp
    .withColumn("term_years", F.col("term_months") / F.lit(12.0))
    .withColumn("expected_claims",
                F.col("freq_per_unit") * F.col("exposure_units") * F.col("term_years") * mix_uplift)
    .filter(F.col("expected_claims") > 0)
    .withColumn("n_slots",
                F.greatest(F.lit(2), F.ceil(F.col("expected_claims") * F.lit(2.0) + F.lit(2.0))).cast("int"))
    .withColumn("slot_p", F.col("expected_claims") / F.col("n_slots"))
)

claims = (
    tp.withColumn("_seq", F.explode(F.sequence(F.lit(1), F.col("n_slots"))))
    .withColumn("claim_key", F.concat_ws(":", "policy_term_id", "peril", "_seq"))
    .filter(u("claim_key", 51) < F.col("slot_p"))
    .withColumn("accident_date", F.date_add("term_effective_date",
                (u("claim_key", 53) * F.col("term_months") * 30.4).cast("int")))
    .filter(F.col("accident_date") <= F.to_date(F.lit(DATA_AS_OF)))
    # Report lag: short for property, long and skewed for liability -> more pure IBNR.
    .withColumn("report_lag_days", F.when(F.col("tail_class") == "SHORT",
                    (u("claim_key", 54) * 12).cast("int"))
                .when(F.col("tail_class") == "MEDIUM", (u("claim_key", 54) * 45).cast("int"))
                .when(F.col("tail_class") == "LONG", (lognorm("claim_key", 55, F.lit(95.0), F.lit(0.9))).cast("int"))
                .otherwise((lognorm("claim_key", 56, F.lit(210.0), F.lit(1.0))).cast("int")))
    .withColumn("report_date", F.date_add("accident_date", F.col("report_lag_days")))
    .filter(F.col("report_date") <= F.to_date(F.lit(DATA_AS_OF)))
)

# Attritional (non-catastrophe) claims. Catastrophe claims are generated separately below.
claims = (claims
    .withColumn("cat_event_code", F.lit(None).cast("string"))
    .withColumn("is_catastrophe", F.lit(False))
    .withColumn("cat_sev_mult", F.lit(1.0)))

BASE_CLAIM_COLS = [
    "claim_key", "policy_term_id", "policy_id", "lob", "sub_lob", "state", "agency_id",
    "distribution_channel", "underwriting_tier", "term_effective_date", "peril", "tail_class",
    "severity_mean", "severity_sigma", "alae_load", "accident_date", "report_lag_days",
    "report_date", "cat_event_code", "is_catastrophe", "cat_sev_mult",
]
claims = claims.select(*BASE_CLAIM_COLS)

# COMMAND ----------

# MAGIC %md
# MAGIC ### Catastrophe claims — generated as a burst, not found by coincidence
# MAGIC
# MAGIC A catastrophe is not "the usual claims, on unlucky dates." A hailstorm damages a large share of the
# MAGIC roofs in its footprint **simultaneously**.
# MAGIC
# MAGIC The first version of this notebook tagged a claim as catastrophe when its accident date happened to
# MAGIC land inside an event window. With annual frequency spread uniformly over the year, a five-day window
# MAGIC produced about **three** claims for Storm Corwin — no cat signature at all, and two of the five
# MAGIC planted insights silently dead.
# MAGIC
# MAGIC So catastrophe claims are generated additively: every in-force exposed policy in an affected state
# MAGIC is hit with probability `0.038 x event_intensity` (Storm Corwin ≈ 3.8%), at `claim_severity_mult`
# MAGIC times normal severity. Intensity and per-claim severity are separate dials: conflating them into a
# MAGIC single multiplier produced an 858% quarterly loss ratio, which is company-ending rather than
# MAGIC instructive.
# MAGIC That produces the real cat signature — a spike concentrated in days, in specific states, on
# MAGIC property perils — which is what makes calendar-year and accident-year results diverge.

# COMMAND ----------

# Which peril a given event expresses as, per sub-line. A hail event damages dwellings, farm
# structures and commercial property - it does not cause auto bodily injury.
CAT_PERIL_MAP = [
    ("Wind & Hail",       "Homeowners",           "Wind & Hail"),
    ("Wind & Hail",       "Farm & Ranch",         "Farm Structures"),
    ("Wind & Hail",       "Businessowners (BOP)", "Commercial Property"),
    ("Water & Freezing",  "Homeowners",           "Water & Freezing"),
    ("Water & Freezing",  "Farm & Ranch",         "Farm Structures"),
    ("Water & Freezing",  "Businessowners (BOP)", "Commercial Property"),
]
# Column names are deliberately distinct from ref_cat's so the join below cannot go ambiguous on
# `primary_peril`.
cat_map = spark.createDataFrame(
    CAT_PERIL_MAP, "map_event_peril string, map_sub_lob string, cat_peril string")

exposed = (
    terms_r.alias("t").crossJoin(F.broadcast(ref_cat).alias("e"))
    # In force for the whole event, in an affected state, and an exposed sub-line.
    .filter((F.col("t.term_effective_date") <= F.col("e.event_start"))
            & (F.col("t.term_expiration_date") > F.col("e.event_end"))
            & F.expr("array_contains(split(e.affected_states, ','), t.state)"))
    .join(F.broadcast(cat_map),
          (F.col("e.primary_peril") == F.col("map_event_peril"))
          & (F.col("t.sub_lob") == F.col("map_sub_lob")), "inner")
    .withColumn("_ck", F.concat_ws(":", "t.policy_term_id", "e.cat_event_code"))
    # Share of exposed risks damaged, driven by event INTENSITY (not by per-claim severity).
    # Storm Corwin at intensity 1.00 damages ~3.8% of exposed risks in its footprint.
    .withColumn("hit_rate", F.least(F.lit(0.12), F.lit(0.038) * F.col("e.event_intensity")))
    .filter(u("_ck", 81) < F.col("hit_rate"))
)

cat_claims = (
    exposed
    .withColumn("peril", F.col("cat_peril"))
    .join(ref_peril.select("sub_lob", "peril", "severity_mean", "severity_sigma",
                           "tail_class", "alae_load"),
          ["sub_lob", "peril"], "left")
    .withColumn("claim_key", F.concat_ws(":", F.col("_ck"), F.lit("cat")))
    .withColumn("_span", F.datediff(F.col("event_end"), F.col("event_start")) + F.lit(1))
    .withColumn("accident_date",
                F.date_add(F.col("event_start"), (u("claim_key", 82) * F.col("_span")).cast("int")))
    # Cat claims are reported fast - the insured knows immediately - which is itself part of the
    # signature: a cat quarter shows a reporting spike, not a slow bleed.
    .withColumn("report_lag_days", (u("claim_key", 83) * 21).cast("int"))
    .withColumn("report_date", F.date_add("accident_date", F.col("report_lag_days")))
    .withColumn("is_catastrophe", F.lit(True))
    .withColumn("cat_sev_mult", F.col("claim_severity_mult"))
    .filter(F.col("report_date") <= F.to_date(F.lit(DATA_AS_OF)))
    .select(*BASE_CLAIM_COLS)
)

print(f"attritional claims {claims.count():,} · catastrophe claims {cat_claims.count():,}")
claims = claims.unionByName(cat_claims)

# Reserve strengthening (planted insight #3): Personal Auto bodily injury in OH/TX/GA deteriorates
# for later accident periods. Severity drifts up beyond the rate increases, so paid stays flat early
# while case-incurred climbs at successive valuations.
strengthen = F.when(
    (F.col("sub_lob") == "Private Passenger Auto")
    & (F.col("peril").isin("Bodily Injury Liab", "Uninsured Motorist"))
    & (F.col("state").isin("OH", "TX", "GA")),
    F.lit(1.0) + F.greatest(F.lit(0.0),
        (F.months_between(F.col("accident_date"), F.to_date(F.lit("2024-01-01"))) / F.lit(12.0)) * F.lit(0.155))
).otherwise(F.lit(1.0))

claims = (
    claims
    # claim_id is derived AFTER the attritional/catastrophe union so both streams get it, and from
    # claim_key so it stays deterministic across runs.
    .withColumn("claim_id", F.concat(F.lit("CLM-"), F.upper(F.substring(F.md5(F.col("claim_key")), 1, 12))))
    .withColumn("severity_mult", F.col("cat_sev_mult") * strengthen
                * F.when((F.col("distribution_channel") == "Digital Direct")
                         & (F.col("underwriting_tier").isin("Non-Standard", "High Risk")), F.lit(1.22))
                  .otherwise(F.lit(1.0)))
    .withColumn("ultimate_loss", F.round(F.greatest(F.lit(50.0),
        lognorm("claim_key", 57, F.col("severity_mean") * F.col("severity_mult"), F.col("severity_sigma"))), 2))
    .withColumn("ultimate_alae", F.round(F.col("ultimate_loss") * F.col("alae_load")
                * (F.lit(0.6) + u("claim_key", 58) * 0.8), 2))
    # Closed without payment - real, and it shapes both frequency and severity (see the CWP Page).
    .withColumn("closed_without_payment",
                u("claim_key", 59) < F.when(F.col("tail_class").isin("LONG", "VERY_LONG"), F.lit(0.185))
                                      .otherwise(F.lit(0.072)))
    .withColumn("ultimate_loss", F.when(F.col("closed_without_payment"), F.lit(0.0))
                                  .otherwise(F.col("ultimate_loss")))
    .withColumn("claimant_ref", F.concat(F.lit("CLMT-"), F.upper(F.substring(F.md5(F.concat(
                F.col("claim_key"), F.lit("clmt"))), 1, 10))))
    .withColumn("litigation_flag", u("claim_key", 61) <
                F.when(F.col("tail_class") == "VERY_LONG", F.lit(0.34))
                 .when(F.col("tail_class") == "LONG", F.lit(0.19)).otherwise(F.lit(0.02)))
    .withColumn("reopened_flag", u("claim_key", 62) < F.lit(0.028))
    .withColumn("dev_age_now_months",
                F.floor(F.months_between(F.to_date(F.lit(DATA_AS_OF)), F.col("accident_date"))).cast("int"))
    .select("claim_id", "claim_key", "policy_term_id", "policy_id", "lob", "sub_lob", "state",
            "agency_id", "distribution_channel", "underwriting_tier", "peril", "tail_class",
            "accident_date", "report_date", "report_lag_days", "cat_event_code", "is_catastrophe",
            "claimant_ref", "litigation_flag", "reopened_flag", "closed_without_payment",
            "ultimate_loss", "ultimate_alae", "dev_age_now_months")
)

claims.write.mode("overwrite").option("overwriteSchema", "true").partitionBy("lob").saveAsTable("brz_claim")
n_claims = spark.table("brz_claim").count()
print(f"brz_claim {n_claims:,}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Claim transactions — the development engine
# MAGIC
# MAGIC This cell is what makes triangles and development factors **derived rather than asserted**, and it
# MAGIC is the reason the demo can survive an actuary.
# MAGIC
# MAGIC Each claim is crossed with the development ages that have actually elapsed as of the valuation
# MAGIC date. At each age we read cumulative paid % and cumulative incurred % from the pattern, then take
# MAGIC first differences to get that period's transactions:
# MAGIC
# MAGIC - **paid** delta → a loss payment
# MAGIC - **incurred** delta − paid delta → a case reserve movement
# MAGIC
# MAGIC The case reserve at any age is therefore `cumulative incurred − cumulative paid`, which is the
# MAGIC definition, not an approximation. Because only elapsed ages are generated, an immature accident
# MAGIC year is immature for the right reason.

# COMMAND ----------

clm = spark.table("brz_claim").filter(~F.col("closed_without_payment"))
dev_b = F.broadcast(spark.table("ref_development_pattern"))

txn_base = (
    clm.join(dev_b, "tail_class", "inner")
    .filter(F.col("dev_age_months") <= F.col("dev_age_now_months"))
    .withColumn("valuation_date", F.add_months("accident_date", F.col("dev_age_months")))
    .filter(F.col("valuation_date") <= F.to_date(F.lit(DATA_AS_OF)))
)

wspec = W.partitionBy("claim_id").orderBy("dev_age_months")
txn_base = (
    txn_base
    .withColumn("prev_paid_pct", F.coalesce(F.lag("cum_paid_pct").over(wspec), F.lit(0.0)))
    .withColumn("prev_inc_pct", F.coalesce(F.lag("cum_incurred_pct").over(wspec), F.lit(0.0)))
    .withColumn("paid_delta_pct", F.col("cum_paid_pct") - F.col("prev_paid_pct"))
    .withColumn("inc_delta_pct", F.col("cum_incurred_pct") - F.col("prev_inc_pct"))
)

pay = (txn_base
    .filter(F.col("paid_delta_pct") > 0)
    .withColumn("transaction_type", F.lit("PAYMENT_LOSS"))
    .withColumn("amount", F.round(F.col("ultimate_loss") * F.col("paid_delta_pct"), 2)))

alae = (txn_base
    .filter((F.col("paid_delta_pct") > 0) & (F.col("ultimate_alae") > 0))
    .withColumn("transaction_type", F.lit("PAYMENT_ALAE"))
    .withColumn("amount", F.round(F.col("ultimate_alae") * F.col("paid_delta_pct"), 2)))

resv = (txn_base
    .withColumn("transaction_type", F.lit("RESERVE_CHANGE_LOSS"))
    .withColumn("amount", F.round(F.col("ultimate_loss") * (F.col("inc_delta_pct") - F.col("paid_delta_pct")), 2))
    .filter(F.abs(F.col("amount")) >= 0.01))

# Recoveries arrive well after payment - understated in immature periods, exactly as the
# Subrogation & Salvage Page describes. Applied to the perils where they actually occur.
recov = (txn_base
    .filter((F.col("dev_age_months") >= 6)
            & (F.col("peril").isin("Collision", "Property Damage Liab", "Comp Auto Physical Dmg",
                                   "Comm Auto Physical Dmg", "Water & Freezing", "Fire & Lightning"))
            & (u("claim_key", 71) < F.lit(0.21)))
    .withColumn("transaction_type", F.when(F.col("peril").isin("Collision", "Comm Auto Physical Dmg"),
                                           F.lit("RECOVERY_SALVAGE")).otherwise(F.lit("RECOVERY_SUBRO")))
    .withColumn("amount", F.round(-1.0 * F.col("ultimate_loss") * F.col("paid_delta_pct")
                                  * (F.lit(0.10) + u("claim_key", 72) * 0.24), 2))
    .filter(F.col("amount") < -0.01))

COLS = ["claim_id", "claim_key", "policy_term_id", "lob", "sub_lob", "state", "peril", "tail_class",
        "accident_date", "cat_event_code", "dev_age_months", "valuation_date",
        "transaction_type", "amount"]

txns = (pay.select(*COLS).unionByName(alae.select(*COLS))
        .unionByName(resv.select(*COLS)).unionByName(recov.select(*COLS))
        .withColumn("transaction_id", F.concat(F.lit("TXN-"), F.upper(F.substring(F.md5(F.concat_ws(
            ":", "claim_id", "transaction_type", F.col("dev_age_months").cast("string"))), 1, 14))))
        .withColumn("transaction_date", F.col("valuation_date")))

(txns.write.mode("overwrite").option("overwriteSchema", "true")
     .partitionBy("lob").saveAsTable("brz_claim_transaction"))
print(f"brz_claim_transaction {spark.table('brz_claim_transaction').count():,}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Sanity check
# MAGIC
# MAGIC Not the validation gate — that is notebook 03, which is the blocking one (FR-6). This is a fast
# MAGIC look at whether the shape is right before spending time downstream. The two lines to read are
# MAGIC **General Liability**, whose paid-to-ultimate should sit near 0.20, and **Personal Auto**
# MAGIC collision/comp, which should be near fully paid.

# COMMAND ----------

summary = spark.sql("""
WITH tx AS (
  SELECT lob, sub_lob, tail_class,
         SUM(CASE WHEN transaction_type = 'PAYMENT_LOSS' THEN amount ELSE 0 END) AS paid_loss,
         SUM(CASE WHEN transaction_type IN ('PAYMENT_LOSS','RESERVE_CHANGE_LOSS') THEN amount ELSE 0 END) AS case_incurred
  FROM brz_claim_transaction GROUP BY 1,2,3
), ult AS (
  SELECT lob, sub_lob, tail_class, SUM(ultimate_loss) AS ultimate_loss, COUNT(*) AS claims
  FROM brz_claim WHERE NOT closed_without_payment GROUP BY 1,2,3
), prem AS (
  SELECT lob, sub_lob, SUM(written_premium) AS written_premium, SUM(exposure_units) AS exposure
  FROM brz_policy_term GROUP BY 1,2
)
SELECT u.sub_lob, u.tail_class, u.claims,
       ROUND(p.written_premium/1e6, 1)                     AS wp_m,
       ROUND(u.ultimate_loss/1e6, 1)                       AS ult_loss_m,
       ROUND(t.paid_loss / u.ultimate_loss, 3)             AS paid_to_ultimate,
       ROUND(t.case_incurred / u.ultimate_loss, 3)         AS incurred_to_ultimate,
       ROUND(100 * u.ultimate_loss / p.written_premium, 1) AS ult_lr_on_written
FROM ult u JOIN tx t USING (lob, sub_lob, tail_class) JOIN prem p USING (lob, sub_lob)
ORDER BY u.tail_class, u.sub_lob
""")
display(summary)

print("\nCat events — claim counts (Storm Corwin drives planted insight #1):")
display(spark.sql("""
SELECT c.cat_event_code, e.cat_event_name, e.affected_states, COUNT(*) AS claims,
       ROUND(SUM(c.ultimate_loss)/1e6, 1) AS ult_loss_m
FROM brz_claim c JOIN ref_cat_event e USING (cat_event_code)
GROUP BY 1,2,3 ORDER BY 1
"""))

print(f"\nbrz_policy_term {spark.table('brz_policy_term').count():,} · "
      f"brz_claim {spark.table('brz_claim').count():,} · "
      f"brz_claim_transaction {spark.table('brz_claim_transaction').count():,}")
print("\nNext: notebook 02 (silver/gold), then notebook 03 — the blocking validation gate.")
