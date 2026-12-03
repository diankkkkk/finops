# Databricks notebook source
# MAGIC %md
# MAGIC # Isolation forest scoring
# MAGIC Agent: `anomaly_detector` — step `03_isolation_forest`
# MAGIC
# MAGIC This notebook is the scheduled-job entry point for one step of the
# MAGIC **anomaly_detector** workflow. The full agent logic lives in `agents/anomaly_detector.py`;
# MAGIC the in-app trigger and this job share the same implementation.

# COMMAND ----------
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.getcwd()))))

# COMMAND ----------
try:
    import agents
    run_id = agents.trigger_agent("anomaly_detector", {"triggered_by": "job:03_isolation_forest"})
    print("Triggered anomaly_detector ->", run_id)
    print(agents.get_agent_status(run_id))
except Exception as e:
    print("Step 03_isolation_forest note:", e)
