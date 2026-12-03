# Databricks notebook source
# MAGIC %md
# MAGIC # Pull actuals vs budgets
# MAGIC Agent: `budget_watchdog` — step `01_pull_actuals`
# MAGIC
# MAGIC This notebook is the scheduled-job entry point for one step of the
# MAGIC **budget_watchdog** workflow. The full agent logic lives in `agents/budget_watchdog.py`;
# MAGIC the in-app trigger and this job share the same implementation.

# COMMAND ----------
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.getcwd()))))

# COMMAND ----------
try:
    import agents
    run_id = agents.trigger_agent("budget_watchdog", {"triggered_by": "job:01_pull_actuals"})
    print("Triggered budget_watchdog ->", run_id)
    print(agents.get_agent_status(run_id))
except Exception as e:
    print("Step 01_pull_actuals note:", e)
