# Databricks notebook source
# MAGIC %md
# MAGIC # Monte Carlo sensitivity sweep
# MAGIC Agent: `scenario_agent` — step `04_monte_carlo`
# MAGIC
# MAGIC This notebook is the scheduled-job entry point for one step of the
# MAGIC **scenario_agent** workflow. The full agent logic lives in `agents/scenario_agent.py`;
# MAGIC the in-app trigger and this job share the same implementation.

# COMMAND ----------
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.getcwd()))))

# COMMAND ----------
try:
    import agents
    run_id = agents.trigger_agent("scenario_agent", {"triggered_by": "job:04_monte_carlo"})
    print("Triggered scenario_agent ->", run_id)
    print(agents.get_agent_status(run_id))
except Exception as e:
    print("Step 04_monte_carlo note:", e)
