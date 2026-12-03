# Databricks notebook source
# MAGIC %md
# MAGIC # S3 · AltSig Champion model — inference test
# MAGIC Loads `state_street_demo_catalog.fi_demo.fi_altsig_factor_model@Champion` and scores two
# MAGIC contrasting issuers to confirm the model behaves sensibly (credit stress → higher predicted OAS).

# COMMAND ----------

# MAGIC %pip install -q mlflow==2.19.0
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

import json
import pandas as pd
import mlflow

mlflow.set_registry_uri("databricks-uc")
MODEL = "state_street_demo_catalog.fi_demo.fi_altsig_factor_model@Champion"

champion = mlflow.pyfunc.load_model(f"models:/{MODEL}")

# Two contrasting rows: a Boeing-style BBB- industrial under credit stress vs a benign IG name.
cases = pd.DataFrame([
    {  # Boeing-style: covenant compressed, tone negative, spread momentum widening
        "rating_level": 8.0, "sector": 4.0, "macro_bbb_oas": 145.0,
        "covenant_zscore": -1.8, "mgmt_tone": -0.6, "oas_momentum_7d": 22.0,
        "cross_source_agreement": 0.9,
    },
    {  # Benign IG: healthy covenant headroom, positive tone, flat spread
        "rating_level": 3.0, "sector": 4.0, "macro_bbb_oas": 145.0,
        "covenant_zscore": 1.5, "mgmt_tone": 0.4, "oas_momentum_7d": 0.0,
        "cross_source_agreement": 0.2,
    },
])

preds = champion.predict(cases)
stress_oas = float(preds.iloc[0])
benign_oas = float(preds.iloc[1])

result = {
    "model": MODEL,
    "stress_pred_oas_bps": round(stress_oas, 2),
    "benign_pred_oas_bps": round(benign_oas, 2),
    "stress_minus_benign_bps": round(stress_oas - benign_oas, 2),
    "sanity_stress_wider": stress_oas > benign_oas,
}
print(json.dumps(result, indent=2))
dbutils.notebook.exit(json.dumps(result))
