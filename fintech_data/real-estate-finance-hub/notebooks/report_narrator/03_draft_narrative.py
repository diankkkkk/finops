# Databricks notebook source
# MAGIC %md
# MAGIC # Draft executive narrative
# MAGIC Agent: `report_narrator` — step `03_draft_narrative`
# MAGIC
# MAGIC This notebook is the scheduled-job entry point for one step of the
# MAGIC **report_narrator** workflow. The full agent logic lives in `agents/report_narrator.py`;
# MAGIC the in-app trigger and this job share the same implementation.

# COMMAND ----------
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.getcwd()))))

# COMMAND ----------
try:
    import agents
    run_id = agents.trigger_agent("report_narrator", {"triggered_by": "job:03_draft_narrative"})
    print("Triggered report_narrator ->", run_id)
    print(agents.get_agent_status(run_id))
except Exception as e:
    print("Step 03_draft_narrative note:", e)
