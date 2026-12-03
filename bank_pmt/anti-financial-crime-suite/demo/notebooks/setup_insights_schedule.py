"""Give the AFC Insights dashboard an hourly refresh schedule so it never reads "hours ago" stale
during a demo. The DABs dashboard resource does not accept a schedule in the current CLI, so this
sets it through the Lakeview schedules API. Idempotent: reuses the schedule if one already exists.

Run:  python demo/notebooks/setup_insights_schedule.py --profile fevm-afc --dashboard-name "AFC Insights"
"""
from __future__ import annotations

import argparse
import json
import subprocess

CRON = "0 0 * * * ?"          # top of every hour
TIMEZONE = "America/New_York"
DISPLAY = "Hourly refresh"
_PROFILE = "afc"


def api(method: str, path: str, body: dict | None = None) -> dict:
    args = ["databricks", "api", method, path, "-p", _PROFILE]
    if body is not None:
        args += ["--json", json.dumps(body)]
    p = subprocess.run(args, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"API {method} {path} failed:\n{p.stderr}\n{p.stdout}")
    return json.loads(p.stdout) if p.stdout.strip() else {}


def resolve_dashboard_id(name: str) -> str:
    token = None
    while True:
        q = f"?page_size=100" + (f"&page_token={token}" if token else "")
        body = api("get", f"/api/2.0/lakeview/dashboards{q}")
        for dash in body.get("dashboards", []):
            if dash.get("display_name") == name and dash.get("lifecycle_state") != "TRASHED":
                return dash["dashboard_id"]
        token = body.get("next_page_token")
        if not token:
            raise SystemExit(f"dashboard {name!r} not found")


def main():
    global _PROFILE
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=_PROFILE)
    ap.add_argument("--dashboard-name", default="AFC Insights")
    a = ap.parse_args()
    _PROFILE = a.profile

    did = resolve_dashboard_id(a.dashboard_name)
    schedule = {"cron_schedule": {"quartz_cron_expression": CRON, "timezone_id": TIMEZONE},
                "display_name": DISPLAY, "pause_status": "UNPAUSED"}

    existing = api("get", f"/api/2.0/lakeview/dashboards/{did}/schedules").get("schedules", [])
    mine = next((s for s in existing if s.get("display_name") == DISPLAY), None)
    if mine:
        api("patch", f"/api/2.0/lakeview/dashboards/{did}/schedules/{mine['schedule_id']}", schedule)
        print(f"updated schedule {mine['schedule_id']} on {did} ({CRON} {TIMEZONE})")
    else:
        r = api("post", f"/api/2.0/lakeview/dashboards/{did}/schedules", schedule)
        print(f"created schedule {r.get('schedule_id')} on {did} ({CRON} {TIMEZONE})")


if __name__ == "__main__":
    main()
