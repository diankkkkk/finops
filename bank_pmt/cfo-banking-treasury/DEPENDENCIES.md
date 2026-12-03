# CFO Treasury Executive Dashboard - Dependencies

All Databricks resources, catalogs, schemas, tables, and external services used by this app.

## Workspace

| Property | Value |
|----------|-------|
| Workspace | `<your-workspace>` |
| Workspace ID | `<workspace-id>` |
| Host | `https://<your-workspace-host>` |
| App Name | `cfo-treasury-exec-dashboard-v2` |
| App URL | `https://cfo-treasury-exec-dashboard-v2-<workspace-id>.aws.databricksapps.com` |
| Compute Size | MEDIUM |
| Creator | `<creator-email>` |

## App Resources

| Resource | Type | ID | Permission |
|----------|------|----|------------|
| SQL Warehouse | `sql-warehouse` | `<warehouse-id>` | CAN_USE |
| Genie Space | `genie-space` (Treasury Data Hub) | `01f190f52f7c1942a4902e2730275336` | CAN_RUN |

## User Authorization Scopes

- `sql` - Query SQL warehouses
- `dashboards.genie` - Use Genie (Treasury Assistant)
- `catalog.catalogs:read`
- `catalog.schemas:read`
- `catalog.tables:read`
- `iam.current-user:read`
- `iam.access-control:read`

## Unity Catalog - `treasury_catalog`

### Schemas

| Schema | Purpose |
|--------|---------|
| `treasury_bronze` | Raw ingested data |
| `treasury_silver` | Cleaned/transformed facts and dimensions |
| `treasury_gold` | Executive KPIs, alerts, and Genie materialized views |

### Bronze Tables (`bank_pmt.treasury_bronze`)

| Table | Description |
|-------|-------------|
| `fed_account_eod_raw` | Federal Reserve account end-of-day balances |
| `bank_account_eod_raw` | Bank account end-of-day balances |
| `deposit_subledger_raw` | Deposit sub-ledger raw data |
| `securities_positions_raw` | Securities positions raw data |
| `funding_lines_raw` | Funding lines raw data |
| `account_master_raw` | Account master reference data |
| `customer_master_raw` | Customer master reference data |
| `cashflow_eod_raw` | End-of-day cashflow data |
| `loan_subledger_raw` | Loan sub-ledger raw data |

### Silver Tables (`bank_pmt.treasury_silver`)

| Table | Description |
|-------|-------------|
| `fact_account_balance` | Account balance facts |
| `fact_deposit_balance` | Deposit balance facts |
| `fact_securities_position` | Securities position facts |
| `fact_funding_position` | Funding position facts |
| `fact_loan_balance` | Loan balance facts |
| `fact_cashflow_summary_30d` | 30-day cashflow summary |
| `dim_account` | Account dimension |
| `dim_customer` | Customer dimension |

### Gold Tables (`bank_pmt.treasury_gold`)

#### Executive KPI Tables (used by backend)

| Table | Key Columns | Description |
|-------|-------------|-------------|
| `exec_fed_position_kpis` | `fed_eod_balance_amt`, `comfort_zone_high`, `comfort_zone_low`, `trigger_threshold_amt`, `as_of_date` | Fed Reserve position KPIs |
| `exec_cash_position_kpis` | `total_cash_usd_amt`, `operating_cash_usd_amt`, `correspondent_cash_usd_amt`, `sweep_cash_usd_amt`, `net_change_1d_usd_amt`, `net_change_7d_usd_amt`, `as_of_date` | Consolidated cash position KPIs |
| `exec_reg_headroom_kpis` | `lcr_pct`, `nsfr_pct`, `lcr_headroom_usd`, `ilst_survival_days`, `traffic_light_lcr`, `traffic_light_nsfr`, `as_of_date` | Regulatory headroom KPIs (LCR, NSFR, ILST) |
| `exec_deposit_stability_kpis` | `uninsured_pct`, `cost_of_funds_wac`, `total_deposits_amt`, `uninsured_deposits_amt`, `top20_concentration_pct`, `interest_bearing_pct`, `outflow_spike_flag`, `as_of_date` | Deposit stability KPIs |
| `alerts_events` | `severity`, `message`, `category`, `metric_name`, `observed_value`, `threshold`, `recommended_action`, `status`, `alert_ts`, `as_of_date` | Alert events |

#### Balance Sheet Detail Tables (used by Genie)

| Table | Description |
|-------|-------------|
| `bs_deposit_detail` | Deposit detail by segment, product type, channel, industry, geography |
| `bs_loan_summary` | Loan portfolio summary by segment with rates |
| `bs_securities_hqla_summary` | Securities and HQLA composition with valuations |
| `bs_wholesale_funding_capacity` | Wholesale funding facility capacity and utilization |

#### Metric Views (materialized views for Genie)

| Table | Description |
|-------|-------------|
| `mv_fibo_alerts` | Alert metrics view |
| `mv_fibo_fed_position` | Fed position metrics view |
| `mv_fibo_deposit_stability` | Deposit stability metrics view |
| `mv_fibo_cash_position` | Cash position metrics view |
| `mv_fibo_reg_headroom` | Regulatory headroom metrics view |

## Databricks Marketplace Data

| Catalog | Schema | Table | Description |
|---------|--------|-------|-------------|
| `fs_frb_h15_interest_rates` | `fs_federalreserveboard` | `frb_h15` | Federal Reserve H.15 Selected Interest Rates (Treasury yield curve) |

Used by `market_data.py` for yield curve visualization and rate context.

## Genie Space Configuration

| Property | Value |
|----------|-------|
| Space ID | `01f190f52f7c1942a4902e2730275336` |
| Display Name | Treasury Data Hub |
| Warehouse ID | `<warehouse-id>` |
| Tables | 14 (9 regular tables + 5 metric views) |
| Sample Questions | 15 pre-configured SQL examples |

The full serialized Genie space config is in `genie_space_config.json`.

## Python Dependencies

```
databricks-sdk~=0.33.0
databricks-sql-connector>=3.0.0
pandas~=2.2.3
flask~=3.0.3
python-dotenv~=1.2.1
```

## Frontend Dependencies

- React + TypeScript (Vite build)
- TailwindCSS
- Recharts (charting)
- Lucide React (icons)

See `frontend/package.json` for full list.

## Required Permissions (for deployment)

| Resource | Permission | Granted To |
|----------|-----------|------------|
| SQL Warehouse `<warehouse-id>` | CAN_USE | App service principal + users |
| Genie Space `01f190f52f7c1942a4902e2730275336` | CAN_RUN | App service principal |
| `treasury_catalog` | USE CATALOG | App service principal + users |
| `bank_pmt.treasury_gold` | USE SCHEMA + SELECT | App service principal + users |
| `bank_pmt.treasury_silver` | USE SCHEMA + SELECT | App service principal + users |
| `bank_pmt.treasury_bronze` | USE SCHEMA + SELECT | App service principal + users |
| `fs_frb_h15_interest_rates` | USE CATALOG + SELECT | App service principal + users |
