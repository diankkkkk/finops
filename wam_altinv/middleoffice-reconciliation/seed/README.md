# Seed data

Everything in this folder is synthetic: a generated book of 30,000 trades for one trading
day (2026-09-11), the eight external feeds reconciled against it, failure-rate history,
settlement readiness, a break playbook, FIX execution reports, and a frozen end-of-day
snapshot. There is no customer, market or personal data, and nothing is downloaded at
deploy time.

The deploy's bootstrap run (`pipeline/bootstrap.py`) copies each file into a Unity
Catalog volume and creates a table in the demo's schema: `<key>__<table>.parquet`
becomes `<catalog>.<schema>.<table>`, and the `eod` files become `eod_<table>` so the
frozen end-of-day snapshot can sit beside the live tables of the same name. The producer
job then replays the book and the feeds onto the current date in real time, so the live
tables regenerate every day from these files. The files themselves never change at
runtime, and they are versioned with the code, so every workspace gets identical data.

| File | Rows | What it is |
|---|---:|---|
| `stream__book_seed.parquet` | 30,000 | Our booked trades; the producer replays them onto each day |
| `rt__src_accounting.parquet` | 30,000 | Accounting feed (internal front-to-back check) |
| `rt__src_custodian_positions.parquet` | 30,000 | Custodian positions feed |
| `rt__src_margin_collateral.parquet` | 30,000 | Counterparty margin and collateral feed |
| `rt__src_nostro_cash.parquet` | 30,000 | Nostro cash statement feed |
| `rt__src_nyfix_matching.parquet` | 30,000 | NYFIX matching and confirmation feed |
| `rt__src_reg_reporting.parquet` | 30,000 | Regulatory reporting feed |
| `rt__src_settlement.parquet` | 30,000 | Settlement agent feed |
| `rt__src_valuation_pnl.parquet` | 30,000 | Independent pricing (valuation and P&L) feed |
| `rt__break_detail.parquet` | 1,255 | Field-level detail behind breaks |
| `rt__daily_failure_history.parquet` | 60 | Daily settlement failure rate across the book |
| `rt__fact_readiness_check.parquet` | 95,326 | Settlement readiness per trade and resource |
| `rt__pod_daily_failure.parquet` | 3,360 | Daily settlement failure rate per pod |
| `recon__break_playbook.parquet` | 29 | Remediation guidance per root-cause code |
| `recon__bronze_fix_execution_reports.parquet` | 1,222 | FIX execution reports behind orders |
| `eod__trade_recon_summary.parquet` | 30,000 | End-of-day snapshot: one row per trade |
| `eod__recon_results.parquet` | 270,000 | End-of-day snapshot: one row per trade per check |
| `eod__break_detail.parquet` | 1,255 | End-of-day snapshot: break detail |
| `eod__daily_failure_history.parquet` | 60 | End-of-day snapshot: failure-rate history |
| `eod__fact_readiness_check.parquet` | 95,326 | End-of-day snapshot: settlement readiness |
| `eod__pod_daily_failure.parquet` | 3,360 | End-of-day snapshot: failure rate per pod |
