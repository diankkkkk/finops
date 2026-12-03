# Databricks notebook source
# MAGIC %md
# MAGIC # KYC — sweep the conversations that went quiet without a verdict
# MAGIC
# MAGIC An applicant can stop mid-onboarding for reasons the service cannot tell apart: the agent finished
# MAGIC its work and failed to conclude, a turn errored, or they closed the browser. In every case somebody
# MAGIC applied and **nothing was recorded**, so they sit in no review queue and nobody will contact them.
# MAGIC
# MAGIC This job asks the intake app to put those conversations into human review. It runs as a scheduled job
# MAGIC rather than a timer inside the app so that a sweep that stops happening is VISIBLE — a failed run
# MAGIC alerts and appears in the run history, where a background task dying silently would not.
# MAGIC
# MAGIC The work itself has to happen inside the app: it reads the app's Lakebase session tables and replays
# MAGIC each dead conversation through the LangGraph checkpointer to persist what the review established.
# MAGIC Reimplementing that here would build a second, subtly different reviewer — so this job calls the
# MAGIC app's endpoint and reports what it did.
# MAGIC
# MAGIC ## ⚠️ This notebook currently fails with HTTP 401
# MAGIC
# MAGIC A Databricks App sits behind an auth proxy that requires a token carrying the **app's own** OAuth
# MAGIC scope. The ambient token this notebook runs with is deliberately narrower — workspace APIs only — so
# MAGIC the call is rejected before the app sees it. The same request from a laptop works, because an
# MAGIC interactive login yields `scope: all-apis`.
# MAGIC
# MAGIC Until an app-scoped credential is provisioned (see `docs/BACKLOG.md`), abandoned conversations are
# MAGIC recovered only by calling the endpoint by hand. The failure below is deliberate and loud: reporting a
# MAGIC successful sweep that reached no app would leave everyone believing applicants were being recovered.

# COMMAND ----------
dbutils.widgets.text("app_name", "afc-kyc-intake", "Intake app name")
dbutils.widgets.text("idle_minutes", "", "Idle minutes before a conversation is swept (blank = app default)")

app_name = dbutils.widgets.get("app_name").strip()
idle_minutes_arg = dbutils.widgets.get("idle_minutes").strip()

if not app_name:
    raise ValueError("app_name is required — without it there is no app to sweep")

# COMMAND ----------
import json
import urllib.error
import urllib.request

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

# Resolve the app's URL from the workspace rather than carrying it in config: an app redeployed under a
# new URL would otherwise leave this job posting into nothing, and a sweep that reaches no app looks
# exactly like a sweep that found nobody.
app = w.apps.get(name=app_name)
base_url = (app.url or "").rstrip("/")
if not base_url:
    raise RuntimeError(
        f"app {app_name!r} reports no URL (compute state: "
        f"{getattr(app.compute_status, 'state', 'unknown')}) — cannot sweep. Start the app first.")

print(f"Sweeping via {base_url}")

# COMMAND ----------
url = f"{base_url}/api/kyc/sweep-undecided"
if idle_minutes_arg:
    url += f"?idle_minutes={int(idle_minutes_arg)}"

# The app authenticates the caller as this job's identity; the SDK's own credential strategy supplies the
# header, so the token is never written down here.
headers = {"Content-Type": "application/json"}
headers.update(w.config.authenticate())

request = urllib.request.Request(url, data=b"", headers=headers, method="POST")
try:
    with urllib.request.urlopen(request, timeout=600) as response:
        body = response.read().decode("utf-8")
        status = response.status
except urllib.error.HTTPError as exc:            # fail loud: a refused sweep must turn the run red
    detail = exc.read().decode("utf-8", "replace")[:2000]
    raise RuntimeError(
        f"sweep-undecided returned HTTP {exc.code}: {detail} — conversations that went quiet are still "
        f"unrecorded, so nobody is reviewing those applicants") from exc
except urllib.error.URLError as exc:
    raise RuntimeError(
        f"sweep-undecided could not be reached at {url}: {exc.reason} — the app may be stopped. The "
        f"applicants behind any quiet conversation remain in no queue") from exc

result = json.loads(body)
swept = result.get("swept", 0)
print(f"HTTP {status} — swept {swept} conversation(s) at idle_minutes={result.get('idle_minutes')}")
for session_id in result.get("session_ids", []):
    print(f"  → {session_id} put into human review")

# COMMAND ----------
# Surface the count as the task's output so a run tells its story without opening the logs. Zero is the
# healthy steady state, not a failure: it means every conversation reached a verdict.
dbutils.notebook.exit(json.dumps({"swept": swept, "idle_minutes": result.get("idle_minutes")}))
