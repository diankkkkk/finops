# Unity Catalog `fpa_demo` (medallion)

Run against your **Databricks workspace** SQL warehouse after authenticating
(substitute your own workspace host + profile name):

```bash
databricks auth login --host https://<your-workspace>.cloud.databricks.com \
  --profile <your-databricks-profile>
```

Then execute scripts **in order** in a SQL editor (or use `python scripts/run_uc_bootstrap.py`).

| Layer   | Purpose |
|---------|---------|
| **bronze** | Synthetic “raw” extracts (processor spend, GL / P&amp;L bridge, channel acquisition). |
| **silver** | Conformed views (typing, light cleansing) over bronze. |
| **gold** | Curated tables the FP&amp;A app reads (`assumption_register`, performance, P&amp;L, channels, KPI panel). |

Grants: adjust `GRANT` statements for your groups (`account users`, analysts, service principal used by the app).
