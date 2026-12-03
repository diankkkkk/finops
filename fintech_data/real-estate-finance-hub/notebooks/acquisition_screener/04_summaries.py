# Databricks notebook source
# MAGIC %md
# MAGIC # Generate underwriting summaries
# MAGIC Agent: `acquisition_screener` — step `04_summaries`
# MAGIC
# MAGIC This notebook is the scheduled-job entry point for one step of the
# MAGIC **acquisition_screener** workflow. The full agent logic lives in `agents/acquisition_screener.py`;
# MAGIC the in-app trigger and this job share the same implementation.

# COMMAND ----------
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.getcwd()))))

# COMMAND ----------
try:
    import agents
    run_id = agents.trigger_agent("acquisition_screener", {"triggered_by": "job:04_summaries"})
    print("Triggered acquisition_screener ->", run_id)
    print(agents.get_agent_status(run_id))
except Exception as e:
    print("Step 04_summaries note:", e)
