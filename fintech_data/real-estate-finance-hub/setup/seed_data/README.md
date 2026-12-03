# Seed data — bundled star schema

These four parquet files are the **source of truth** for the app. Everything the
app reads (`monthly_financials`, `expense_transactions`, `property_master`,
`acquisition_pipeline`, …) is *derived* from them by `setup/01_build_data.py`.

| File | Rows | Role |
|------|------|------|
| `ft_gl_detail.parquet` | 65,520 | property GL fact table (posted transactions) |
| `dim_property.parquet` | 90 | Property dimension |
| `dim_geography.parquet` | 8 | Market / region dimension |
| `account_hierarchy.parquet` | 14 | Chart of accounts (revenue/expense mapping) |

They are committed **on purpose** (the repo's `.gitignore` excludes `*.parquet`
everywhere else) so the asset bundle is fully self-contained: deploying into a
brand-new workspace needs no connection back to the source workspace or any
pre-existing catalog.

`setup/01_build_data.py` stages these into a Volume, loads them into
`<catalog>.<schema>`, and then runs the derivation SQL. Re-running is idempotent.
