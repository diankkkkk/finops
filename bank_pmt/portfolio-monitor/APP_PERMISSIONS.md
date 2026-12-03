# App Permissions

Use `ensure_app_permissions.py` to verify or repair the Ironshore demo app service principal access.

Verify only:

```bash
python3 ensure_app_permissions.py --profile ironshore-capital
```

Verify and repair:

```bash
python3 ensure_app_permissions.py --profile ironshore-capital --apply
```

What it enforces:

- The app service principal for `ironshore-portfolio-monitor` is in the workspace `admins` group.
- The app service principal can use the demo SQL warehouse.
- The app service principal can trigger the two demo jobs.
- The app service principal can query the two serving endpoints used by the app.
- The app service principal has the Unity Catalog access the app actually needs:
  - `ironshore_capital_catalog.gold`
  - `ironshore_capital_catalog.ml`
  - `ironshore_capital_catalog.document_intelligence`
  - `ironshore_capital_catalog.document_intelligence.quarterly_packages`
  - `ironshore_capital_catalog.legacy_dw`

Notes:

- Workspace-admin style access helps for workspace objects, but it does not replace Unity Catalog grants.
- The script checks the live app service principal discovered from the deployed Databricks app, so it stays valid across redeploys.
