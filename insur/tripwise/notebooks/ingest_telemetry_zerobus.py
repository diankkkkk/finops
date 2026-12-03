# Databricks notebook source
# TripWise demo parameters -- supplied by the DABs bundle / job (defaults = standard demo values).
dbutils.widgets.text("catalog", "financial_services", "UC catalog")
dbutils.widgets.text("schema", "insurance_trip_wise", "UC schema")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
# COMMAND ----------
# MAGIC %md
# MAGIC # Zerobus Telemetry Ingestion
# MAGIC Ingests simulated telematics data into Delta table `${catalog}.${schema}.brickwise_device_data` via Zerobus streaming.
# MAGIC
# MAGIC **Parameters:**
# MAGIC - `num_records` (default: 5000) — total number of telemetry records to ingest
# MAGIC - `num_devices` (default: 10) — number of distinct devices to cycle through
# MAGIC - `start_device_index` (default: 1) — starting DEV#### index
# MAGIC - `num_days` (default: 10) — number of days to spread trips across
# MAGIC
# MAGIC **Trip generation:**
# MAGIC - Trip IDs use `TRIP{counter:05d}` format matching load_data_v4
# MAGIC - Locations drawn from US_REGIONS matching agg_location states
# MAGIC - Coordinates interpolated along trip path between start/end locations
# MAGIC - Time-of-day: peak morning (7-9am), regular noon (11am-2pm), dip at night (10pm-5am)
# MAGIC
# MAGIC **Zerobus Connection:**
# MAGIC - Endpoint: Databricks Zerobus streaming ingest
# MAGIC - Table: `${catalog}.${schema}.brickwise_device_data`
# MAGIC - Auth: Service principal OAuth (client credentials)

# COMMAND ----------

# MAGIC %pip install "databricks-zerobus-ingest-sdk==0.2.0" nest_asyncio --quiet

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

import asyncio
import json
import math
import os
import random
import time
import uuid
from datetime import datetime, timedelta

from zerobus.sdk.aio import ZerobusSdk
from zerobus.sdk.shared import RecordType, StreamConfigurationOptions, TableProperties

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration

# COMMAND ----------

dbutils.widgets.text("num_records", "5000", "Total telemetry records")
dbutils.widgets.text("num_devices", "10", "Number of devices to cycle")
dbutils.widgets.text("start_device_index", "1", "Starting DEV index")
dbutils.widgets.text("num_days", "10", "Number of days to spread trips")

NUM_RECORDS = int(dbutils.widgets.get("num_records"))
NUM_DEVICES = int(dbutils.widgets.get("num_devices"))
START_DEVICE_INDEX = int(dbutils.widgets.get("start_device_index"))
NUM_DAYS = int(dbutils.widgets.get("num_days"))

# Zerobus configuration — retrieve from Databricks secrets
INGEST_URL = dbutils.secrets.get(scope="zerobus", key="ingest_url")
WORKSPACE_URL = dbutils.secrets.get(scope="zerobus", key="workspace_url")
CLIENT_ID = dbutils.secrets.get(scope="zerobus", key="client_id")
CLIENT_SECRET = dbutils.secrets.get(scope="zerobus", key="client_secret")

TABLE_NAME = f"{CATALOG}.{SCHEMA}.brickwise_device_data"

print(f"Zerobus endpoint: {INGEST_URL}")
print(f"Workspace: {WORKSPACE_URL}")
print(f"Target table: {TABLE_NAME}")
print(f"Records: {NUM_RECORDS}, Devices: {NUM_DEVICES}, Days: {NUM_DAYS}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Locations & Trip Planning

# COMMAND ----------

# US regions matching agg_location states (from load_data_v4)
US_REGIONS = {
    "nyc": [
        (40.7580, -73.9855, "Times Square"), (40.7484, -73.9857, "Empire State"),
        (40.7061, -74.0089, "Wall Street"), (40.7282, -73.7949, "Queens"),
        (40.6501, -73.9496, "Brooklyn"), (40.8448, -73.8648, "Bronx"),
    ],
    "boston": [
        (42.3601, -71.0589, "Boston Common"), (42.3467, -71.0972, "Fenway Park"),
        (42.3736, -71.1097, "Harvard Square"), (42.3554, -71.0640, "Faneuil Hall"),
    ],
    "philadelphia": [
        (39.9526, -75.1652, "City Hall"), (39.9482, -75.1718, "Rittenhouse Sq"),
        (39.9496, -75.1503, "Old City"), (39.9012, -75.1720, "South Philly"),
    ],
    "dc": [
        (38.8977, -77.0365, "White House"), (38.8899, -77.0091, "US Capitol"),
        (38.9072, -77.0369, "Dupont Circle"), (38.9217, -77.0422, "Adams Morgan"),
    ],
    "miami": [
        (25.7617, -80.1918, "Downtown Miami"), (25.7907, -80.1300, "Miami Beach"),
        (25.8103, -80.1901, "Wynwood"), (25.7260, -80.2410, "Coral Gables"),
    ],
    "atlanta": [
        (33.7490, -84.3880, "Downtown Atlanta"), (33.7756, -84.2963, "Decatur"),
        (33.8486, -84.3733, "Buckhead"), (33.7577, -84.3963, "Midtown"),
    ],
    "chicago": [
        (41.8781, -87.6298, "The Loop"), (41.8827, -87.6233, "Millennium Park"),
        (41.9484, -87.6553, "Wrigleyville"), (41.8119, -87.6980, "Midway"),
        (41.9032, -87.6267, "Lincoln Park"),
    ],
    "dallas": [
        (32.7767, -96.7970, "Downtown Dallas"), (32.7555, -96.8098, "Deep Ellum"),
        (32.8143, -96.9489, "Irving"), (32.9483, -96.7299, "Plano"),
    ],
    "houston": [
        (29.7604, -95.3698, "Downtown Houston"), (29.7355, -95.3885, "Museum District"),
        (29.7519, -95.3584, "Midtown"), (29.7866, -95.3909, "Heights"),
    ],
    "phoenix": [
        (33.4484, -112.0740, "Downtown Phoenix"), (33.5092, -111.8985, "Scottsdale"),
        (33.4152, -111.8315, "Tempe"), (33.4373, -112.0078, "Central Ave"),
    ],
    "denver": [
        (39.7392, -104.9903, "Downtown Denver"), (39.7508, -104.9966, "LoDo"),
        (39.7633, -104.9994, "RiNo"), (39.6880, -104.9686, "Cherry Creek"),
    ],
    "seattle": [
        (47.6062, -122.3321, "Downtown Seattle"), (47.6205, -122.3493, "Space Needle"),
        (47.6145, -122.3440, "South Lake Union"), (47.6535, -122.3470, "Fremont"),
    ],
    "la": [
        (34.0522, -118.2437, "Downtown LA"), (34.0195, -118.4912, "Santa Monica"),
        (34.0928, -118.3287, "Hollywood"), (33.9425, -118.4081, "LAX Area"),
    ],
    "sf": [
        (37.7749, -122.4194, "Downtown SF"), (37.8083, -122.4156, "Fishermans Wharf"),
        (37.7599, -122.4148, "Mission District"), (37.7849, -122.4094, "SoMa"),
    ],
}

# Region weights matching agg_location trip_cnt distribution (Texas heaviest, then NY, CA, IL)
REGION_WEIGHTS = {
    "dallas": 0.10, "houston": 0.10,   # Texas — highest in agg_location
    "nyc": 0.12,                        # New York
    "la": 0.07, "sf": 0.07,            # California
    "chicago": 0.10,                    # Illinois
    "miami": 0.08,                      # Florida
    "atlanta": 0.07,                    # Georgia
    "denver": 0.06,                     # Colorado
    "phoenix": 0.06,                    # Arizona
    "dc": 0.05,                         # DC
    "boston": 0.05,                      # Massachusetts
    "philadelphia": 0.04,               # Pennsylvania
    "seattle": 0.03,                    # Washington
}

def interpolate_location(start_lat, start_lon, end_lat, end_lon, pct):
    lat = start_lat + (end_lat - start_lat) * pct + random.uniform(-0.002, 0.002)
    lon = start_lon + (end_lon - start_lon) * pct + random.uniform(-0.002, 0.002)
    return (lat, lon)

def pick_trip_hour():
    """Pick hour of day with realistic driving distribution.
    Peak: 7-9am (morning commute), regular: 11am-2pm, dip: 10pm-5am."""
    # Hourly weights — index = hour of day
    weights = [
        1, 1, 0.5, 0.5, 0.5, 1,      # 0-5am: night dip
        3, 8, 9, 6, 5, 6,             # 6-11am: morning ramp + peak at 7-8
        7, 7, 6, 5, 6, 8,             # 12-5pm: regular afternoon + evening commute start
        7, 5, 4, 3, 2, 1,             # 6-11pm: evening taper
    ]
    hour = random.choices(range(24), weights=weights, k=1)[0]
    return hour

# COMMAND ----------

# MAGIC %md
# MAGIC ## Build Trip Plan

# COMMAND ----------

# Pre-generate all trips across devices and days
random.seed(42)
base_date = datetime(2026, 3, 1)

region_names = list(REGION_WEIGHTS.keys())
region_wts = [REGION_WEIGHTS[r] for r in region_names]

# Assign each device a home region
device_regions = {}
for d in range(NUM_DEVICES):
    device_id = f"DEV{START_DEVICE_INDEX + d:04d}"
    device_regions[device_id] = random.choices(region_names, weights=region_wts, k=1)[0]

# Plan trips: each device gets 2-5 trips per day
trips = []
trip_counter = 1

for day in range(NUM_DAYS):
    trip_date = base_date + timedelta(days=day)
    for d in range(NUM_DEVICES):
        device_id = f"DEV{START_DEVICE_INDEX + d:04d}"
        region = device_regions[device_id]
        locs = US_REGIONS[region]

        num_trips_today = random.randint(2, 5)
        for _ in range(num_trips_today):
            trip_id = f"TRIP{trip_counter:05d}"
            trip_counter += 1

            start_loc = random.choice(locs)
            end_loc = random.choice(locs)
            while end_loc == start_loc and len(locs) > 1:
                end_loc = random.choice(locs)

            hour = pick_trip_hour()
            minute = random.randint(0, 59)
            trip_start_time = trip_date.replace(hour=hour, minute=minute, second=0)

            # Each trip produces 5-20 telemetry records
            records_per_trip = random.randint(5, 20)

            trips.append({
                "device_id": device_id,
                "trip_id": trip_id,
                "start_loc": start_loc,
                "end_loc": end_loc,
                "trip_start_time": trip_start_time,
                "records_per_trip": records_per_trip,
                "is_night": hour >= 22 or hour < 5,
            })

# Now distribute exactly NUM_RECORDS across trips
total_planned = sum(t["records_per_trip"] for t in trips)
# Scale record counts to hit target
scale = NUM_RECORDS / total_planned
for t in trips:
    t["records_per_trip"] = max(1, round(t["records_per_trip"] * scale))

# Adjust to hit exact target
current_total = sum(t["records_per_trip"] for t in trips)
diff = NUM_RECORDS - current_total
if diff > 0:
    for i in random.sample(range(len(trips)), min(abs(diff), len(trips))):
        trips[i]["records_per_trip"] += 1
elif diff < 0:
    for i in random.sample(range(len(trips)), min(abs(diff), len(trips))):
        if trips[i]["records_per_trip"] > 1:
            trips[i]["records_per_trip"] -= 1

total_records = sum(t["records_per_trip"] for t in trips)
print(f"Planned {len(trips)} trips across {NUM_DAYS} days for {NUM_DEVICES} devices")
print(f"Total records to ingest: {total_records}")
print(f"Trip IDs: TRIP00001 - TRIP{trip_counter - 1:05d}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Record Generator

# COMMAND ----------

def generate_telemetry_record(trip, record_idx, total_in_trip):
    """Generate a telemetry record interpolated along trip path."""
    pct = record_idx / max(1, total_in_trip - 1)
    lat, lon = interpolate_location(
        trip["start_loc"][0], trip["start_loc"][1],
        trip["end_loc"][0], trip["end_loc"][1],
        pct,
    )

    ts = trip["trip_start_time"] + timedelta(seconds=record_idx * 10)

    event_roll = random.random()
    if event_roll < 0.70:
        event_type = "normal"
        event_severity = random.uniform(0.0, 0.2)
    elif event_roll < 0.80:
        event_type = "hard_brake"
        event_severity = random.uniform(0.4, 0.8)
    elif event_roll < 0.88:
        event_type = "rapid_accel"
        event_severity = random.uniform(0.3, 0.7)
    elif event_roll < 0.94:
        event_type = "sharp_turn"
        event_severity = random.uniform(0.5, 0.9)
    else:
        event_type = "speeding"
        event_severity = random.uniform(0.6, 1.0)

    return {
        "device_id": trip["device_id"],
        "timestamp": int(ts.timestamp()),
        "latitude": lat,
        "longitude": lon,
        "altitude": random.uniform(150, 300),
        "speed_mph": random.uniform(0, 75) if event_type != "speeding" else random.uniform(75, 95),
        "acceleration_x": random.uniform(-0.3, 0.5) if event_type == "normal" else random.uniform(-1.0, 1.0),
        "acceleration_y": random.uniform(-0.2, 0.2) if event_type != "sharp_turn" else random.uniform(-0.8, 0.8),
        "acceleration_z": random.uniform(-0.1, 0.1),
        "heading": random.uniform(0, 360),
        "event_type": event_type,
        "event_severity": round(event_severity, 2),
        "trip_id": trip["trip_id"],
        "is_night_driving": trip["is_night"],
        "phone_usage": random.random() < 0.05,
        "trip_distance_miles": round(pct * random.uniform(3, 25), 2),
        "trip_duration_seconds": record_idx * 10,
    }

# COMMAND ----------

# MAGIC %md
# MAGIC ## Ingest via Zerobus

# COMMAND ----------

table_properties = TableProperties(TABLE_NAME)

async def ingest():
    sdk = ZerobusSdk(INGEST_URL, WORKSPACE_URL)

    options = StreamConfigurationOptions(
        record_type=RecordType.JSON,
        max_inflight_records=50000,
        recovery=True,
        ack_callback=lambda r: None,
    )

    stream = await sdk.create_stream(CLIENT_ID, CLIENT_SECRET, table_properties, options)

    futures = []
    ingested = 0

    try:
        for trip in trips:
            n = trip["records_per_trip"]
            for j in range(n):
                record = generate_telemetry_record(trip, j, n)
                future = await stream.ingest_record(record)
                futures.append(future)
                ingested += 1

            if ingested % 500 == 0 or ingested == total_records:
                print(f"Queued {ingested}/{total_records} records ({len(trips)} trips)")

        await stream.flush()
        await asyncio.gather(*futures)

        print(f"\nSuccessfully ingested {ingested} records to {TABLE_NAME}")
        print(f"Devices: DEV{START_DEVICE_INDEX:04d} - DEV{START_DEVICE_INDEX + NUM_DEVICES - 1:04d}")
        print(f"Trips: TRIP00001 - TRIP{trip_counter - 1:05d}")

    finally:
        await stream.close()

import nest_asyncio
nest_asyncio.apply()
asyncio.run(ingest())

