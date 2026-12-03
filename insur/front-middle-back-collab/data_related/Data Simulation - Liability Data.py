# Databricks notebook source
import numpy as np
import pandas as pd
from datetime import datetime

# COMMAND ----------

# --- configuration ---
dbutils.widgets.text("catalog", "financial_services")
dbutils.widgets.text("schema", "front-to-back-office-collaboration")
catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
dst_schema = f"`{catalog}`.`{schema}`"

np.random.seed(123)

products = [
    {"ProductCode": "TL10", "ProductName": "Term Life 10-Year"},
    {"ProductCode": "TL20", "ProductName": "Term Life 20-Year"},
    {"ProductCode": "WL",   "ProductName": "Whole Life"},
    {"ProductCode": "ULV",  "ProductName": "Universal Life - Variable"},
    {"ProductCode": "ULF",  "ProductName": "Universal Life - Fixed"},
]

valuation_dates = [
    datetime(2025, 6, 30),
    datetime(2025, 7, 31),
]

# Choose policy counts per product (just examples)
policy_counts = {
    "TL10": 1332,
    "TL20": 373,
    "WL":   2992,
    "ULV":  4932,
    "ULF":  1800,
}

def simulate_seriatim_for_date(val_date):
    rows = []
    for p in products:
        code = p["ProductCode"]
        name = p["ProductName"]
        n = policy_counts[code]

        # Simple synthetic assumptions – replace with your own
        ages = np.random.randint(25, 75, size=n)
        durations = np.random.uniform(0.5, 15, size=n)
        issue_ages = np.maximum(ages - durations.astype(int), 18)

        # Face amounts vary by product
        if code.startswith("TL"):
            face = np.random.choice([100_000, 250_000, 500_000, 1_000_000], size=n)
        elif code == "WL":
            face = np.random.choice([50_000, 100_000, 250_000], size=n)
        else:  # UL
            face = np.random.choice([100_000, 200_000, 400_000], size=n)

        # Premium simple heuristic (illustrative only)
        annual_premium = face * (0.002 + 0.0001 * np.random.rand(n))

        # Reserve as a % of face that increases with duration
        reserve_factor = 0.05 + 0.01 * np.minimum(durations, 20) / 20
        reserves = face * reserve_factor

        # Policy status
        status = np.random.choice(
            ["Active", "Paid-Up", "Reduced", "Lapsed"],
            size=n,
            p=[0.85, 0.05, 0.05, 0.05],
        )

        # Policy IDs unique per product
        policy_ids = [f"{code}-{i+1:07d}" for i in range(n)]

        df_p = pd.DataFrame({
            "PolicyID": policy_ids,
            "ProductCode": code,
            "ProductName": name,
            "ValuationDate": val_date,
            "FaceAmount": face.astype(float),
            "AnnualPremium": annual_premium.astype(float),
            "PolicyReserve": reserves.astype(float),
            "IssueAge": issue_ages.astype(int),
            "CurrentAge": ages.astype(int),
            "PolicyDuration": durations.round(2),
            "Status": status,
        })
        rows.append(df_p)

    return pd.concat(rows, ignore_index=True)

# build seriatim inforce for both valuation dates
inforce_seriatim = pd.concat(
    [simulate_seriatim_for_date(d) for d in valuation_dates],
    ignore_index=True,
)

# inspect
print(inforce_seriatim.head())


# COMMAND ----------

from dateutil.relativedelta import relativedelta  # pip install python-dateutil if needed

# Starting monthly liability CF per product (example calibration)
base_monthly_cf = {
    "TL10": 1_000_000.0,
    "TL20": 600_000.0,
    "WL":   150_000.0,
    "ULV":  250_000.0,
    "ULF":  200_000.0,
}

# Annual growth assumption (now negative)
annual_growth = {
    "TL10": -0.02,
    "TL20": -0.015,
    "WL":   -0.03,
    "ULV":  -0.025,
    "ULF":  -0.025,
}

def build_projection_for_val_date(val_date):
    records = []
    n_months = 360

    for p in products:
        code = p["ProductCode"]
        start_cf = base_monthly_cf[code]
        g = annual_growth[code]
        monthly_growth = (1 + g) ** (1/12) - 1

        cf = start_cf
        proj_date = val_date

        for m in range(1, n_months + 1):
            proj_date = proj_date + relativedelta(months=+1)
            # Add some noise (e.g., normal with mean 0, std 0.5% of CF)
            noise = np.random.normal(0, 0.005 * cf)
            records.append({
                "ProductCode": code,
                "ValuationDate": val_date,
                "ProjectionDate": proj_date,
                "LiabilityCashFlow": float(cf + noise),
            })
            cf *= (1 + monthly_growth)

    return pd.DataFrame(records)

# build projections for each valuation date
proj_tables = [build_projection_for_val_date(d) for d in valuation_dates]
projected_cashflows = pd.concat(proj_tables, ignore_index=True)

print(projected_cashflows.head())
print(projected_cashflows.tail())

# COMMAND ----------

# Convert pandas DataFrames to Spark DataFrames
inforce_seriatim_spark = spark.createDataFrame(inforce_seriatim)
projected_cashflows_spark = spark.createDataFrame(projected_cashflows)

# Save to Unity Catalog tables
inforce_seriatim_spark.write.mode("overwrite").saveAsTable(f"{dst_schema}.liability_inforce")
projected_cashflows_spark.write.mode("overwrite").saveAsTable(f"{dst_schema}.liability_cashflow")
