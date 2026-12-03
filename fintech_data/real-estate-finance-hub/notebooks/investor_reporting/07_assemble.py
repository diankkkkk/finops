# Databricks notebook source
# MAGIC %md
# MAGIC # Assemble PDF package
# MAGIC Agent: `investor_reporting_agent` — step `07_assemble`
# MAGIC
# MAGIC This notebook is the scheduled-job entry point for one step of the
# MAGIC **investor_reporting_agent** workflow. The full agent logic lives in `agents/investor_reporting_agent.py`;
# MAGIC the in-app trigger and this job share the same implementation.

# COMMAND ----------
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.getcwd()))))

# COMMAND ----------
try:
    import agents
    run_id = agents.trigger_agent("investor_reporting_agent", {"triggered_by": "job:07_assemble"})
    print("Triggered investor_reporting_agent ->", run_id)
    print(agents.get_agent_status(run_id))
except Exception as e:
    print("Step 07_assemble note:", e)
