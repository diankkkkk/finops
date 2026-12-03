# Databricks notebook source
# MAGIC %md
# MAGIC # Sync property ERP data
# MAGIC Agent: `property_data_sync` — step `01_sync_erp`
# MAGIC
# MAGIC This notebook is the scheduled-job entry point for one step of the
# MAGIC **property_data_sync** workflow. The full agent logic lives in `agents/property_data_sync.py`;
# MAGIC the in-app trigger and this job share the same implementation.

# COMMAND ----------
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.getcwd()))))

# COMMAND ----------
try:
    import agents
    run_id = agents.trigger_agent("property_data_sync", {"triggered_by": "job:01_sync_erp"})
    print("Triggered property_data_sync ->", run_id)
    print(agents.get_agent_status(run_id))
except Exception as e:
    print("Step 01_sync_erp note:", e)
