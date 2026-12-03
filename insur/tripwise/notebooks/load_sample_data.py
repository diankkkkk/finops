# Databricks notebook source
# TripWise demo parameters -- supplied by the DABs bundle / job (defaults = standard demo values).
dbutils.widgets.text("catalog", "financial_services", "UC catalog")
dbutils.widgets.text("schema", "insurance_trip_wise", "UC schema")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
# COMMAND ----------
# MAGIC %md
# MAGIC # Load Sample Data for Embedded Insurance Demo
# MAGIC Creates data for: policies, dim_drivers, trips, fact_offers, fact_conversions

# COMMAND ----------

from pyspark.sql.types import *
from pyspark.sql import functions as F
from datetime import datetime, timedelta
from decimal import Decimal
import random
import builtins

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration - 7 Drivers

# COMMAND ----------

NUM_DRIVERS = 7
TRIP_COUNTS = [1, 3, 5, 8, 10, 12, 15]  # Distributed 1-15 trips per driver
NAMES = ["Alice Johnson", "Bob Smith", "Carol Davis", "Dan Wilson", "Eva Martinez", "Frank Lee", "Grace Kim"]
VEHICLES = ["2022 Toyota Camry", "2021 Honda Accord", "2023 Ford F-150", "2020 Tesla Model 3", "2022 Chevy Malibu", "2021 BMW 3 Series", "2023 Hyundai Sonata"]
CARRIERS = ["StateFarm", "Allstate", "Progressive", "Geico", "Liberty", "Farmers", "USAA"]

BASE_PRODUCTS = [
    ("prod-001", "Safe Driver Liability", "liability", 89.99),
    ("prod-002", "Collision Coverage", "collision", 125.00),
    ("prod-003", "Comprehensive Bundle", "comprehensive", 175.00)
]

EMBEDDED_PRODUCTS = [
    ("prod-005", "Trip Shield", "trip_coverage", 2.99, "hard_brake"),
    ("prod-006", "Weather Protection", "trip_coverage", 1.49, "inclement_weather"),
    ("prod-007", "Speed Guard", "trip_coverage", 1.99, "speeding"),
    ("prod-008", "Zone Shield", "trip_coverage", 2.49, "bad_neighborhood")
]

# Pre-calculate first trip ID for each driver
def get_first_trip_id(driver_idx):
    return sum(TRIP_COUNTS[:driver_idx]) + 1

# Pre-calculate offer count per driver (min of 2 or trip count)
def get_offer_count(driver_idx):
    return min(2, TRIP_COUNTS[driver_idx])

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Create Policies (7 drivers x 2 policies = 14)

# COMMAND ----------

policies_schema = StructType([
    StructField("policy_id", StringType()),
    StructField("device_id", StringType()),
    StructField("product_id", StringType()),
    StructField("product_name", StringType()),
    StructField("product_type", StringType()),
    StructField("policy_type", StringType()),
    StructField("carrier_name", StringType()),
    StructField("trip_id", StringType()),
    StructField("offer_id", StringType()),
    StructField("premium_amount", FloatType()),
    StructField("premium_period", StringType()),
    StructField("discount_pct", FloatType()),
    StructField("coverage_level", StringType()),
    StructField("effective_timestamp", LongType()),
    StructField("expiration_timestamp", LongType()),
    StructField("effective_date", DateType()),
    StructField("status", StringType()),
    StructField("driving_score_at_signup", FloatType()),
    StructField("trips_completed_at_signup", IntegerType()),
    StructField("policy_duration_days", IntegerType()),
    StructField("is_active", BooleanType())
])

policies_data = []
base_ts = int(datetime(2024, 1, 1).timestamp())
exp_ts = int(datetime(2024, 12, 31).timestamp())
offer_counter = 1

for i in range(NUM_DRIVERS):
    device_id = f"DEV{i+1:03d}"
    score = builtins.round(random.uniform(65, 95), 1)
    trips = TRIP_COUNTS[i]
    first_trip_id = get_first_trip_id(i)

    # Existing/Full term policy
    bp = BASE_PRODUCTS[i % 3]
    policy_type = "existing" if i % 2 == 0 else "full_term"
    carrier = CARRIERS[i] if policy_type == "existing" else None
    policies_data.append((
        f"POL{2*i+1:03d}", device_id, bp[0], bp[1], bp[2], policy_type, carrier,
        None, None, bp[3], "monthly", float(random.randint(10, 30)), "standard",
        base_ts, exp_ts, datetime(2024, 1, 1).date(), "active", score, trips, 365, True
    ))

    # Embedded policy - references actual first trip and offer
    ep = EMBEDDED_PRODUCTS[i % 4]
    trip_id = f"TRIP{first_trip_id:03d}"
    offer_id = f"OFF{offer_counter:03d}"
    eff_date = datetime(2024, 1, 1) + timedelta(days=i*2)
    policies_data.append((
        f"POL{2*i+2:03d}", device_id, ep[0], ep[1], ep[2], "embedded_trip", None,
        trip_id, offer_id, ep[3], "trip", float(random.randint(10, 25)), "standard",
        int(eff_date.timestamp()), int((eff_date + timedelta(days=1)).timestamp()),
        eff_date.date(), "active", score, trips, 1, True
    ))
    offer_counter += get_offer_count(i)

policies_df = spark.createDataFrame(policies_data, policies_schema)
policies_df.write.mode("overwrite").saveAsTable(f"{CATALOG}.{SCHEMA}.policies")
print(f"Inserted {policies_df.count()} policies")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Create Drivers (7 drivers)

# COMMAND ----------

drivers_schema = StructType([
    StructField("device_id", StringType()),
    StructField("driver_name", StringType()),
    StructField("vehicle_info", StringType()),
    StructField("policy_number", StringType()),
    StructField("registration_date", DateType()),
    StructField("current_driving_score", FloatType()),
    StructField("total_trips", IntegerType()),
    StructField("total_miles", FloatType()),
    StructField("risk_tier", StringType()),
    StructField("status", StringType()),
    StructField("has_embedded_policy", BooleanType()),
    StructField("embedded_policy_product", StringType())
])

drivers_data = []
for i in range(NUM_DRIVERS):
    device_id = f"DEV{i+1:03d}"
    score = builtins.round(random.uniform(65, 95), 1)
    risk = "low" if score >= 85 else ("medium" if score >= 70 else "high")
    ep = EMBEDDED_PRODUCTS[i % 4]
    drivers_data.append((
        device_id, NAMES[i], VEHICLES[i], f"POL{2*i+1:03d}",
        datetime(2024, 1, 1).date(), score, TRIP_COUNTS[i],
        builtins.round(TRIP_COUNTS[i] * random.uniform(8, 25), 1), risk, "active", True, ep[1]
    ))

drivers_df = spark.createDataFrame(drivers_data, drivers_schema)
drivers_df.write.mode("overwrite").option("mergeSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.dim_drivers")
print(f"Inserted {drivers_df.count()} drivers")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Create Trips (54 total based on driver trip counts)

# COMMAND ----------

trips_schema = StructType([
    StructField("trip_id", StringType()),
    StructField("device_id", StringType()),
    StructField("zone_key", LongType()),
    StructField("start_timestamp", LongType()),
    StructField("end_timestamp", LongType()),
    StructField("duration_seconds", IntegerType()),
    StructField("trip_date", DateType()),
    StructField("distance_miles", FloatType()),
    StructField("start_latitude", DoubleType()),
    StructField("start_longitude", DoubleType()),
    StructField("end_latitude", DoubleType()),
    StructField("end_longitude", DoubleType()),
    StructField("avg_speed_mph", FloatType()),
    StructField("max_speed_mph", FloatType()),
    StructField("trip_score", FloatType()),
    StructField("hard_brake_count", IntegerType()),
    StructField("rapid_accel_count", IntegerType()),
    StructField("sharp_turn_count", IntegerType()),
    StructField("speeding_count", IntegerType()),
    StructField("night_driving_pct", FloatType()),
    StructField("high_risk_area_pct", FloatType()),
    StructField("inclement_weather_pct", FloatType()),
    StructField("offers_shown", IntegerType()),
    StructField("offers_clicked", IntegerType()),
    StructField("did_convert", BooleanType()),
    StructField("converting_trigger", StringType()),
    StructField("status", StringType())
])

triggers = ["hard_brake", "inclement_weather", "speeding", "bad_neighborhood"]
trips_data = []
trip_counter = 1

for i in range(NUM_DRIVERS):
    device_id = f"DEV{i+1:03d}"
    tc = TRIP_COUNTS[i]
    offers_for_driver = get_offer_count(i)

    for j in range(tc):
        trip_id = f"TRIP{trip_counter:03d}"
        trip_date = datetime(2024, 1, 1) + timedelta(days=j*2)
        duration = random.randint(600, 3600)
        start_ts = int(trip_date.timestamp()) + random.randint(28800, 72000)
        distance = builtins.round(random.uniform(5, 50), 1)

        # First 1-2 trips get embedded insurance (based on offers_for_driver)
        has_embedded = j < offers_for_driver
        trigger = triggers[(i + j) % 4] if has_embedded else None

        trips_data.append((
            trip_id, device_id, i % 5 + 1, start_ts, start_ts + duration, duration,
            trip_date.date(), distance,
            41.8781 + random.uniform(-0.1, 0.1), -87.6298 + random.uniform(-0.1, 0.1),
            41.8781 + random.uniform(-0.1, 0.1), -87.6298 + random.uniform(-0.1, 0.1),
            builtins.round(distance / (duration / 3600), 1), builtins.round(random.uniform(45, 75), 1),
            builtins.round(random.uniform(70, 100), 1),
            random.randint(0, 3), random.randint(0, 2), random.randint(0, 2), random.randint(0, 4),
            builtins.round(random.uniform(0, 30), 1), builtins.round(random.uniform(0, 25), 1), builtins.round(random.uniform(0, 40), 1),
            1 if has_embedded else 0, 1 if has_embedded else 0, has_embedded, trigger, "completed"
        ))
        trip_counter += 1

trips_df = spark.createDataFrame(trips_data, trips_schema)
trips_df.write.mode("overwrite").saveAsTable(f"{CATALOG}.{SCHEMA}.trips")
print(f"Inserted {trips_df.count()} trips")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Create Offers (13 total - based on actual trips per driver)

# COMMAND ----------

offers_schema = StructType([
    StructField("offer_id", StringType()),
    StructField("device_id", StringType()),
    StructField("trip_id", StringType()),
    StructField("product_name", StringType()),
    StructField("offered_at", TimestampType()),
    StructField("offer_date", DateType()),
    StructField("offer_trigger", StringType()),
    StructField("trip_phase", StringType()),
    StructField("trip_elapsed_pct", FloatType()),
    StructField("driver_score_at_offer", FloatType()),
    StructField("driver_score_band", StringType()),
    StructField("discount_pct", FloatType()),
    StructField("premium_monthly", DecimalType(10, 2)),
    StructField("was_clicked", BooleanType()),
    StructField("did_sign_up", BooleanType()),
    StructField("time_to_response_seconds", IntegerType())
])

products_map = {
    "hard_brake": ("Trip Shield", Decimal("2.99")),
    "inclement_weather": ("Weather Protection", Decimal("1.49")),
    "speeding": ("Speed Guard", Decimal("1.99")),
    "bad_neighborhood": ("Zone Shield", Decimal("2.49"))
}
phases = ["start", "middle", "end"]

offers_data = []
offer_counter = 1
trip_counter = 1

for i in range(NUM_DRIVERS):
    device_id = f"DEV{i+1:03d}"
    tc = TRIP_COUNTS[i]
    offers_for_driver = get_offer_count(i)
    score = builtins.round(random.uniform(65, 95), 1)
    score_band = "excellent" if score >= 90 else ("good" if score >= 70 else "fair")

    for j in range(tc):
        trip_id = f"TRIP{trip_counter:03d}"
        trip_date = datetime(2024, 1, 1) + timedelta(days=j*2)

        # Only create offers for first 1-2 trips (based on offers_for_driver)
        if j < offers_for_driver:
            trigger = triggers[(i + j) % 4]
            prod = products_map[trigger]
            phase = phases[j % 3]
            elapsed = 0.15 if phase == "start" else (0.55 if phase == "middle" else 0.85)

            offers_data.append((
                f"OFF{offer_counter:03d}", device_id, trip_id, prod[0],
                datetime.combine(trip_date.date(), datetime.min.time().replace(hour=12)),
                trip_date.date(), trigger, phase, elapsed, score, score_band,
                float(random.randint(10, 25)), prod[1], True, True, random.randint(5, 60)
            ))
            offer_counter += 1
        trip_counter += 1

offers_df = spark.createDataFrame(offers_data, offers_schema)
offers_df.write.mode("overwrite").saveAsTable(f"{CATALOG}.{SCHEMA}.fact_offers")
print(f"Inserted {offers_df.count()} offers")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Create Conversions (13 total - all offers converted)

# COMMAND ----------

conversions_schema = StructType([
    StructField("policy_id", StringType()),
    StructField("device_id", StringType()),
    StructField("product_name", StringType()),
    StructField("signed_up_at", TimestampType()),
    StructField("signup_date", DateType()),
    StructField("converting_offer_id", StringType()),
    StructField("converting_trigger", StringType()),
    StructField("trip_phase_at_conversion", StringType()),
    StructField("driving_score", FloatType()),
    StructField("trips_before_signup", IntegerType()),
    StructField("days_since_registration", IntegerType()),
    StructField("premium_monthly", DecimalType(10, 2)),
    StructField("discount_pct", FloatType())
])

conversions_data = []
offer_counter = 1
policy_counter = 100
trip_counter = 1

for i in range(NUM_DRIVERS):
    device_id = f"DEV{i+1:03d}"
    tc = TRIP_COUNTS[i]
    offers_for_driver = get_offer_count(i)
    score = builtins.round(random.uniform(65, 95), 1)

    for j in range(tc):
        # Only create conversions for trips that had offers
        if j < offers_for_driver:
            trigger = triggers[(i + j) % 4]
            prod = products_map[trigger]
            phase = phases[j % 3]
            signup_date = datetime(2024, 1, 1) + timedelta(days=j*2)

            conversions_data.append((
                f"CPOL{policy_counter:03d}", device_id, prod[0],
                datetime.combine(signup_date.date(), datetime.min.time().replace(hour=12, minute=30)),
                signup_date.date(), f"OFF{offer_counter:03d}", trigger, phase,
                score, j, j*2, prod[1], float(random.randint(10, 25))
            ))
            offer_counter += 1
            policy_counter += 1
        trip_counter += 1

conversions_df = spark.createDataFrame(conversions_data, conversions_schema)
conversions_df.write.mode("overwrite").saveAsTable(f"{CATALOG}.{SCHEMA}.fact_conversions")
print(f"Inserted {conversions_df.count()} conversions")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Summary

# COMMAND ----------

print("=== Data Load Complete ===")
print(f"Policies: {spark.table(f'{CATALOG}.{SCHEMA}.policies').count()} (expected: 14)")
print(f"Drivers: {spark.table(f'{CATALOG}.{SCHEMA}.dim_drivers').count()} (expected: 7)")
print(f"Trips: {spark.table(f'{CATALOG}.{SCHEMA}.trips').count()} (expected: 54)")
print(f"Offers: {spark.table(f'{CATALOG}.{SCHEMA}.fact_offers').count()} (expected: 13)")
print(f"Conversions: {spark.table(f'{CATALOG}.{SCHEMA}.fact_conversions').count()} (expected: 13)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Verify Referential Integrity

# COMMAND ----------

# Check that all offer trip_ids exist in trips table
print("Checking offer -> trip references...")
offers_trips = spark.sql(f"""
    SELECT o.offer_id, o.trip_id, t.trip_id as trip_exists
    FROM {CATALOG}.{SCHEMA}.fact_offers o
    LEFT JOIN {CATALOG}.{SCHEMA}.trips t ON o.trip_id = t.trip_id
    WHERE t.trip_id IS NULL
""")
if offers_trips.count() == 0:
    print("✓ All offer trip_ids exist in trips table")
else:
    print("✗ Missing trip references:")
    offers_trips.show()

# Check that all policy trip_ids (for embedded) exist
print("\nChecking embedded policy -> trip references...")
policy_trips = spark.sql(f"""
    SELECT p.policy_id, p.trip_id, t.trip_id as trip_exists
    FROM {CATALOG}.{SCHEMA}.policies p
    LEFT JOIN {CATALOG}.{SCHEMA}.trips t ON p.trip_id = t.trip_id
    WHERE p.trip_id IS NOT NULL AND t.trip_id IS NULL
""")
if policy_trips.count() == 0:
    print("✓ All embedded policy trip_ids exist in trips table")
else:
    print("✗ Missing trip references:")
    policy_trips.show()

print("\nData integrity verified!")
