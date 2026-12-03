# /// script
# requires-python = ">=3.10"
# dependencies = ["databricks-sdk==0.146.0"]
# ///
"""Give colleagues access to a Helix install so they can open and use the app.

The app reads some data with the VIEWER's own identity (on-behalf-of-user) and embeds dashboards
with viewer SSO, so each person needs more than app access. For each email this grants:
  workspace user (added if missing) · CAN_USE on the app · USE CATALOG / USE SCHEMA / SELECT on the
  demo schema · CAN_USE on the warehouse and the Vector Search endpoint · CAN_RUN on the 4 Genie
  spaces · CAN_READ on the 4 dashboards

Idempotent; only adds, never removes. Usage:
  uv run -q scripts/share_app.py someone@databricks.com [other@databricks.com ...]
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import helix_env  # noqa: E402

from databricks.sdk import WorkspaceClient  # noqa: E402
from databricks.sdk.service.sql import StatementState  # noqa: E402


def main(emails: list[str]) -> int:
    env = helix_env.resolve(helix_env.read_config())
    w = WorkspaceClient(profile=env["HELIX_PROFILE"])
    cat, sch, wh, app = env["HELIX_CATALOG"], env["HELIX_SCHEMA"], env["HELIX_WAREHOUSE_ID"], env["HELIX_APP_NAME"]
    print(f"sharing {app} ({w.apps.get(app).url}) on {env['HELIX_HOST']}")
    for email in emails:
        print(f"\n{email}")
        if not list(w.users.list(filter=f'userName eq "{email}"')):
            w.users.create(user_name=email)
            print("  added to workspace")
        else:
            print("  already a workspace user")
        w.api_client.do("PATCH", f"/api/2.0/permissions/apps/{app}", body={"access_control_list": [
            {"user_name": email, "permission_level": "CAN_USE"}]})
        print("  app: CAN_USE")
        for g in (f"GRANT USE CATALOG ON CATALOG `{cat}` TO `{email}`",
                  f"GRANT USE SCHEMA, SELECT ON SCHEMA `{cat}`.`{sch}` TO `{email}`"):
            r = w.statement_execution.execute_statement(warehouse_id=wh, statement=g, wait_timeout="50s")
            while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
                time.sleep(1)
                r = w.statement_execution.get_statement(r.statement_id)
            if r.status.state != StatementState.SUCCEEDED:
                raise RuntimeError(r.status.error.message)
        print(f"  data: USE CATALOG {cat}, USE SCHEMA + SELECT {cat}.{sch}")
        w.api_client.do("PATCH", f"/api/2.0/permissions/sql/warehouses/{wh}", body={"access_control_list": [
            {"user_name": email, "permission_level": "CAN_USE"}]})
        print("  warehouse: CAN_USE")
        ep = w.api_client.do("GET", f"/api/2.0/vector-search/endpoints/{env['HELIX_VS_ENDPOINT']}")
        if ep.get("id"):
            w.api_client.do("PATCH", f"/api/2.0/permissions/vector-search-endpoints/{ep['id']}", body={
                "access_control_list": [{"user_name": email, "permission_level": "CAN_USE"}]})
            print(f"  Vector Search endpoint {env['HELIX_VS_ENDPOINT']}: CAN_USE")
        for uc in helix_env.USE_CASES:
            if gid := env.get(f"HELIX_GENIE_{uc}"):
                w.api_client.do("PATCH", f"/api/2.0/permissions/genie/{gid}", body={"access_control_list": [
                    {"user_name": email, "permission_level": "CAN_RUN"}]})
            if did := env.get(f"HELIX_DASHBOARD_{uc}"):
                w.api_client.do("PATCH", f"/api/2.0/permissions/dashboards/{did}", body={"access_control_list": [
                    {"user_name": email, "permission_level": "CAN_READ"}]})
        print("  Genie spaces: CAN_RUN; dashboards: CAN_READ")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
