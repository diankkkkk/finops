# Databricks notebook source
# MAGIC %md
# MAGIC # KYC — keep the reviewer's queue instant
# MAGIC
# MAGIC A case pack is assembled from eight Unity Catalog tables on the SQL warehouse. That read is correct
# MAGIC and it is slow: ~2.4 seconds server-side even with the queries issued concurrently, because the
# MAGIC warehouse's per-query floor is hundreds of milliseconds and no amount of parallelism removes it.
# MAGIC Cached in Lakebase the same pack returns in single-digit milliseconds.
# MAGIC
# MAGIC The facts in a pack are SETTLED — screens that ran, a document that was parsed, a tier that was
# MAGIC scored do not change while the case waits for somebody to decide it — so caching them is safe. What
# MAGIC does change is a colleague acting on the case, and that invalidates the pack at the moment it
# MAGIC happens (the decide endpoint drops it).
# MAGIC
# MAGIC This job warms the cases nearest the front of the queue, so a reviewer starting work does not pay
# MAGIC the first-open cost on any of them. Missing a run costs latency on the first open of a case and
# MAGIC nothing else: the reader falls back to Unity Catalog, which is always authoritative.

# COMMAND ----------
dbutils.widgets.text("app_name", "afc-kyc-intake", "Intake app name")
dbutils.widgets.text("limit", "50", "How many of the longest-waiting cases to warm")

app_name = dbutils.widgets.get("app_name").strip()
limit = int(dbutils.widgets.get("limit").strip() or "50")

# COMMAND ----------
import json
import urllib.error
import urllib.request

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

# Resolved from the workspace rather than configured, so an app redeployed under a new URL does not leave
# this job posting into nothing — a warm that reaches no app looks exactly like a warm that found nothing
# to do.
app = w.apps.get(name=app_name)
base_url = (app.url or "").rstrip("/")
if not base_url:
    raise RuntimeError(
        f"app {app_name!r} reports no URL (compute state: "
        f"{getattr(app.compute_status, 'state', 'unknown')}) — cannot warm the review packs")

url = f"{base_url}/api/kyc/reviews/warm?limit={limit}"
headers = {"Content-Type": "application/json"}
headers.update(w.config.authenticate())

# COMMAND ----------
try:
    with urllib.request.urlopen(
            urllib.request.Request(url, data=b"", headers=headers, method="POST"), timeout=1800) as resp:
        result = json.loads(resp.read().decode("utf-8"))
except urllib.error.HTTPError as exc:
    detail = exc.read().decode("utf-8", "replace")[:2000]
    raise RuntimeError(
        f"pack warming returned HTTP {exc.code}: {detail} — reviewers will pay the full Unity Catalog read "
        f"on the first open of each case (correct, just slow)") from exc
except urllib.error.URLError as exc:
    raise RuntimeError(
        f"pack warming could not reach {url}: {exc.reason} — the app may be stopped") from exc

print(f"warmed {result['warmed']} · already cached {result['already_cached']} · failed {result['failed']}")

# A pack that cannot be built is worth knowing about: it means a reviewer opening that case gets an error
# rather than a slow page, so it is a defect in the pack query, not a performance matter.
if result["failed"]:
    raise RuntimeError(
        f"{result['failed']} case pack(s) could not be assembled — a reviewer opening those cases will see "
        f"an error, not a slow load. Check the app logs for the failing cdd_id.")

dbutils.notebook.exit(json.dumps(result))
