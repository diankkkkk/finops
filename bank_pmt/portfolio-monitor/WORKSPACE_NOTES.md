# Workspace Notes

- Always target the Databricks profile `ironshore-capital` for this repo (example profile name — use your own profile pointing at your demo workspace).
- Expected workspace host: the value of the `workspace_host` bundle variable in `databricks.yml` (override per environment via `--var="workspace_host=https://<your-workspace>.cloud.databricks.com"` or `DATABRICKS_HOST`).
- Do not rely on the `DEFAULT` Databricks profile in this project.
- When running CLI commands, prefer explicitly setting `--profile ironshore-capital` if there is any ambiguity.

## Current repo context

- Bundle workspace host in `Demo_Assets/databricks.yml:4` points to the Ironshore workspace.
- Local Databricks config includes a valid `ironshore-capital` profile for the same host.
- Some earlier CLI calls resolved against the bundle host, but auth fell back to `profile: default`; use `ironshore-capital` explicitly going forward.
- To verify or re-apply Databricks App service principal access for the demo, run `python3 ensure_app_permissions.py --profile ironshore-capital --apply`.
