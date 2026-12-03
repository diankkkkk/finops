"""Seed Phase 2 — Regulatory Liquidity Reporting + Operational Risk.

Bank-level. The regulatory liquidity tables encode Fed FR 2052a / OSFI LAR
daily submission schedule line items. The submission status table drives the
sticky lifecycle banner on the `/regulatory` page.

Tables created (7):
  Regulatory liquidity (FR 2052a / OSFI LAR):
    - regulatory_liquidity_daily   (90 days of Fed-schedule line items)
    - funding_concentrations       (top 15 counterparties, snapshot)
    - regulatory_intraday_supp     (30d × 24h × 4 payment systems = 2,880 rows)
    - regulatory_submission_status (11 days of submission lifecycle records)
  Operational Risk:
    - op_loss_events               (33 Basel 7 loss events over 2 years)
    - key_risk_indicators          (12 KRIs with amber/red thresholds)
    - op_risk_capital              (BIA + SMA per business line)

Idempotent. Re-run any time.

Usage:
  python seed_regulatory_op_risk.py
"""
from __future__ import annotations
import json, random, subprocess

from pyspark.sql import SparkSession
_spark = SparkSession.builder.getOrCreate()

def _spark_exec(sql: str) -> dict:
    """Run a single SQL statement via Spark and return a response dict
    shaped like the /api/2.0/sql/statements API (JSON_ARRAY format) so the
    rest of this script is unchanged."""
    df = _spark.sql(sql)
    cols = list(df.columns)
    if cols:
        data = [[None if v is None else str(v) for v in row]
                for row in df.collect()]
    else:
        data = []
    return {
        "status": {"state": "SUCCEEDED"},
        "manifest": {"schema": {"columns": [{"name": c} for c in cols]}},
        "result": {"data_array": data},
        "statement_id": "spark-local",
    }

random.seed(11)

PROFILE   = "fevm-suresh"
WAREHOUSE = "cf2f0bfeff1b2c61"
CATALOG   = "serverless_stable_suresh_catalog.cro_demo"


def exec_sql(sql: str, wait: str = "50s") -> None:
    out = _spark_exec(sql)
    if out.get("status", {}).get("state") != "SUCCEEDED":
        msg = out.get("status", {}).get("error", {}).get("message", "")
        raise RuntimeError(f"SQL failed: {msg[:300]}\nSQL: {sql[:300]}")


def esc(s: str) -> str:
    return s.replace("'", "''")


DDLS = [
    f"""CREATE OR REPLACE TABLE {CATALOG}.regulatory_liquidity_daily (
  report_date DATE, entity STRING,
  cash_fed_reserve DOUBLE, ust_securities DOUBLE, agency_securities DOUBLE, agency_mbs DOUBLE,
  foreign_sovereign DOUBLE, corp_ig_l2b DOUBLE, equities_l2b DOUBLE,
  hqla_l1_total DOUBLE, hqla_l2a_total DOUBLE, hqla_l2b_total DOUBLE, hqla_total DOUBLE,
  retail_outflows DOUBLE, smb_outflows DOUBLE, operational_outflows DOUBLE,
  nonop_wholesale_outflows DOUBLE, unsecured_wholesale_outflows DOUBLE, secured_outflows DOUBLE,
  other_outflows DOUBLE, total_outflows_30d DOUBLE,
  inflows_secured DOUBLE, inflows_unsecured DOUBLE, total_inflows_30d DOUBLE,
  net_outflows_30d DOUBLE, lcr DOUBLE,
  updated_at TIMESTAMP)
COMMENT 'Daily Regulatory Liquidity Report schedule (FR 2052a / OSFI LAR). HQLA broken out by underlying asset class; outflows by counterparty type.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.funding_concentrations (
  report_date DATE, entity STRING,
  counterparty_name STRING, counterparty_type STRING,
  unsecured_notional DOUBLE, secured_notional DOUBLE, collateral_type STRING,
  rank_overall INT, pct_of_total_unsecured DOUBLE,
  updated_at TIMESTAMP)
COMMENT 'Top counterparty funding concentrations for regulatory reporting.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.regulatory_intraday_supp (
  obs_date DATE, hour_of_day INT, payment_system STRING,
  peak_inbound DOUBLE, peak_outbound DOUBLE, peak_net_gap DOUBLE,
  count_payments INT, average_settlement_time_minutes DOUBLE,
  updated_at TIMESTAMP)
COMMENT 'Intraday liquidity supplemental data by payment system (Fedwire/CHIPS/ACH/SWIFT).'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.regulatory_submission_status (
  as_of_date DATE, entity STRING, regulator STRING, report_name STRING,
  filing_category STRING, cadence STRING,
  filing_deadline TIMESTAMP, deadline_business_days INT, status STRING,
  prepared_by STRING, prepared_at TIMESTAMP,
  approved_by STRING, approved_at TIMESTAMP,
  filed_by STRING, filed_at TIMESTAMP,
  schema_version STRING, submission_channel STRING,
  late_flag BOOLEAN, line_items_reconciled INT, line_items_total INT,
  validation_errors INT, notes STRING, updated_at TIMESTAMP)
COMMENT 'Daily regulatory submission status tracker. Status lifecycle: Data Capture → In Reconciliation → Approved → Filed.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.op_loss_events (
  event_id STRING, event_date DATE, business_line STRING, basel_event_type STRING,
  description STRING, gross_loss_usd DOUBLE, recovery_usd DOUBLE, net_loss_usd DOUBLE,
  severity STRING, status STRING, reported_to_regulator BOOLEAN,
  root_cause STRING, updated_at TIMESTAMP)
COMMENT 'Operational risk loss event log. Basel 7 event types: Internal Fraud, External Fraud, Employment Practices, Clients Products & Business Practices, Damage to Physical Assets, BCP/System Failures, Execution Delivery & Process Mgmt.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.key_risk_indicators (
  kri_id STRING, kri_name STRING, business_line STRING, kri_category STRING,
  current_value DOUBLE, unit STRING, threshold_amber DOUBLE, threshold_red DOUBLE,
  trend_30d STRING, breach_count_ytd INT, last_breach_date DATE, updated_at TIMESTAMP)
COMMENT 'Operational risk Key Risk Indicators with amber/red thresholds.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.op_risk_capital (
  business_line STRING, calc_date DATE,
  business_indicator_usd DOUBLE, bia_capital_usd DOUBLE,
  loss_component_usd DOUBLE, ilm DOUBLE, sma_capital_usd DOUBLE,
  rwa_op_risk_usd DOUBLE, updated_at TIMESTAMP)
COMMENT 'Operational risk capital under Basel BIA (15% × BI) and SMA (BIC × ILM).'""",
]


def seed_reg_daily():
    rows = []
    hqla_l1, hqla_l2a, hqla_l2b = 7_700_000_000, 1_600_000_000, 440_000_000
    for d in range(90):
        drift = random.gauss(0, 0.008)
        l1, l2a, l2b = hqla_l1 * (1 + drift), hqla_l2a * (1 + drift), hqla_l2b * (1 + drift)
        cash, ust = l1 * 0.18, l1 * 0.42
        agency_secs, agency_mbs, foreign = l1 * 0.15, l1 * 0.10, l1 * 0.15
        corp_ig, equities = l2b * 0.70, l2b * 0.30
        hqla_total = l1 + 0.85 * l2a + 0.50 * l2b
        retail = 1_100_000_000 * (1 + random.gauss(0, 0.05))
        smb    = 450_000_000   * (1 + random.gauss(0, 0.06))
        op     = 800_000_000   * (1 + random.gauss(0, 0.04))
        nonop  = 2_100_000_000 * (1 + random.gauss(0, 0.07))
        unsec  = 1_800_000_000 * (1 + random.gauss(0, 0.06))
        sec    = 950_000_000   * (1 + random.gauss(0, 0.05))
        other  = 400_000_000   * (1 + random.gauss(0, 0.08))
        total_out = retail + smb + op + nonop + unsec + sec + other
        in_sec   = 350_000_000 * (1 + random.gauss(0, 0.06))
        in_unsec = 380_000_000 * (1 + random.gauss(0, 0.06))
        total_in = in_sec + in_unsec
        capped_in = min(total_in, 0.75 * total_out)
        net_out = total_out - capped_in
        lcr = hqla_total / net_out * 100
        rows.append(
            f"(date_sub(current_date(), {89 - d}), 'BANK_TREASURY', "
            f"{cash:.0f}, {ust:.0f}, {agency_secs:.0f}, {agency_mbs:.0f}, {foreign:.0f}, "
            f"{corp_ig:.0f}, {equities:.0f}, {l1:.0f}, {l2a:.0f}, {l2b:.0f}, {hqla_total:.0f}, "
            f"{retail:.0f}, {smb:.0f}, {op:.0f}, {nonop:.0f}, {unsec:.0f}, {sec:.0f}, {other:.0f}, {total_out:.0f}, "
            f"{in_sec:.0f}, {in_unsec:.0f}, {total_in:.0f}, {net_out:.0f}, {lcr:.4f}, current_timestamp())"
        )
    for chunk in range(0, len(rows), 30):
        exec_sql(f"INSERT INTO {CATALOG}.regulatory_liquidity_daily (report_date, entity, cash_fed_reserve, ust_securities, agency_securities, agency_mbs, foreign_sovereign, corp_ig_l2b, equities_l2b, hqla_l1_total, hqla_l2a_total, hqla_l2b_total, hqla_total, retail_outflows, smb_outflows, operational_outflows, nonop_wholesale_outflows, unsecured_wholesale_outflows, secured_outflows, other_outflows, total_outflows_30d, inflows_secured, inflows_unsecured, total_inflows_30d, net_outflows_30d, lcr, updated_at) VALUES " + ",".join(rows[chunk:chunk + 30]))


def seed_concentrations():
    concs = [
        ('Goldman Sachs',           'Bank',              1_850_000_000, 950_000_000,  'UST'),
        ('JPMorgan Chase',          'Bank',              1_620_000_000, 720_000_000,  'UST'),
        ('PIMCO Money Market Fund', 'Money Market Fund', 1_400_000_000, 0,            None),
        ('BlackRock Cash MMF',      'Money Market Fund', 1_180_000_000, 0,            None),
        ('Morgan Stanley',          'Bank',              980_000_000,   620_000_000,  'Agency MBS'),
        ('Vanguard Treasury MMF',   'Money Market Fund', 850_000_000,   0,            None),
        ('Citigroup',               'Bank',              720_000_000,   480_000_000,  'UST'),
        ('Fidelity Cash Reserves',  'Money Market Fund', 680_000_000,   0,            None),
        ('Bank of America',         'Bank',              640_000_000,   520_000_000,  'Agency MBS'),
        ('Deutsche Bank',           'Bank',              510_000_000,   180_000_000,  'Sovereign'),
        ('Federal Home Loan Bank',  'GSE',               0,             2_500_000_000,'Agency'),
        ('Bank of Nova Scotia',     'Bank',              420_000_000,   0,            None),
        ('Royal Bank of Canada',    'Bank',              380_000_000,   0,            None),
        ('Wells Fargo',             'Bank',              340_000_000,   0,            None),
        ('TD Securities',           'Bank',              290_000_000,   0,            None),
    ]
    total = sum(c[2] for c in concs)
    rows = []
    for rank, (name, ctype, unsec, sec, coll) in enumerate(sorted(concs, key=lambda x: -x[2]), 1):
        pct = unsec / total * 100 if total else 0
        coll_sql = f"'{coll}'" if coll else "NULL"
        rows.append(f"(current_date(), 'BANK_TREASURY', '{name}', '{ctype}', {unsec}, {sec}, {coll_sql}, {rank}, {pct:.4f}, current_timestamp())")
    exec_sql(f"INSERT INTO {CATALOG}.funding_concentrations (report_date, entity, counterparty_name, counterparty_type, unsecured_notional, secured_notional, collateral_type, rank_overall, pct_of_total_unsecured, updated_at) VALUES " + ",".join(rows))


def seed_intraday_supp():
    psys = {'Fedwire': 1.0, 'CHIPS': 0.7, 'ACH': 0.4, 'SWIFT': 0.3}
    rows = []
    for d in range(30):
        for hour in range(24):
            active = 0.3
            if hour in (9, 10, 13, 14): active = 1.8
            elif hour in (8, 11, 12, 15): active = 1.4
            elif hour in (7, 16): active = 1.0
            for ps, m in psys.items():
                mult = m * active
                inb = 600_000_000 * mult * (1 + random.gauss(0, 0.12))
                outb = 590_000_000 * mult * (1 + random.gauss(0, 0.12))
                gap = max(50_000_000 * mult, abs(outb - inb) * (1 + random.gauss(0, 0.2)))
                cnt = int(800 * mult * (1 + random.gauss(0, 0.15)))
                avg = (15 if ps == 'Fedwire' else 8 if ps == 'CHIPS' else 60 if ps == 'ACH' else 120) * (1 + random.gauss(0, 0.1))
                rows.append(f"(date_sub(current_date(), {29 - d}), {hour}, '{ps}', {inb:.0f}, {outb:.0f}, {gap:.0f}, {cnt}, {avg:.2f}, current_timestamp())")
    for chunk in range(0, len(rows), 80):
        exec_sql(f"INSERT INTO {CATALOG}.regulatory_intraday_supp (obs_date, hour_of_day, payment_system, peak_inbound, peak_outbound, peak_net_gap, count_payments, average_settlement_time_minutes, updated_at) VALUES " + ",".join(rows[chunk:chunk + 80]))


def seed_submission_status():
    status_seq = [
        (10, 'Filed', 'priya.shankar@databricks.com',  10, 'mike.patel@databricks.com',     12, 'rachel.kim@databricks.com',    16, False, 247, 247, 0, 'Submitted on time'),
        ( 9, 'Filed', 'priya.shankar@databricks.com',  10, 'mike.patel@databricks.com',     11, 'rachel.kim@databricks.com',    15, False, 247, 247, 0, 'Submitted on time'),
        ( 8, 'Filed', 'james.okafor@databricks.com',    9, 'natalie.wu@databricks.com',     11, 'rachel.kim@databricks.com',    14, False, 247, 247, 0, 'Submitted on time'),
        ( 7, 'Filed', 'priya.shankar@databricks.com',  10, 'mike.patel@databricks.com',     14, 'rachel.kim@databricks.com',    17, True,  246, 247, 1, 'Late by 1 hr — manual reconciliation overrun on Cat IV outflow line'),
        ( 6, 'Filed', 'james.okafor@databricks.com',    9, 'natalie.wu@databricks.com',     12, 'rachel.kim@databricks.com',    15, False, 247, 247, 0, 'Submitted on time'),
        ( 5, 'Filed', 'sarah.chen@databricks.com',     10, 'mike.patel@databricks.com',     12, 'rachel.kim@databricks.com',    15, False, 247, 247, 0, 'Submitted on time'),
        ( 4, 'Filed', 'priya.shankar@databricks.com',   9, 'mike.patel@databricks.com',     11, 'rachel.kim@databricks.com',    14, False, 247, 247, 0, 'Submitted on time'),
        ( 3, 'Filed', 'james.okafor@databricks.com',   10, 'natalie.wu@databricks.com',     12, 'rachel.kim@databricks.com',    16, False, 247, 247, 0, 'Submitted on time'),
        ( 2, 'Approved - Awaiting Filing', 'priya.shankar@databricks.com', 10, 'mike.patel@databricks.com', 14, None, None, False, 247, 247, 0, 'Awaiting IESUB filing window'),
        ( 1, 'In Reconciliation', 'priya.shankar@databricks.com', 9, None, None, None, None, False, 234, 247, 2, 'Pending reconciliation: 2 validation errors on agency MBS line, 13 line items unmatched'),
        ( 0, 'Data Capture', 'priya.shankar@databricks.com', 7, None, None, None, None, False, 0, 247, 0, 'Day-T data capture in progress; cutoff at 6 PM ET'),
    ]
    rows = []
    for days_ago, status, pb, ph, ab, ah, fb, fh, late, recon, total, errs, notes in status_seq:
        pb_sql = f"'{pb}'" if pb else "NULL"
        ab_sql = f"'{ab}'" if ab else "NULL"
        fb_sql = f"'{fb}'" if fb else "NULL"
        prep_at = f"timestampadd(HOUR, {ph}, date_sub(current_date(), {days_ago}))" if pb and ph else "NULL"
        appr_at = f"timestampadd(HOUR, {ah}, date_sub(current_date(), {days_ago}))" if ab and ah else "NULL"
        file_at = f"timestampadd(HOUR, {fh}, date_sub(current_date(), {days_ago}))" if fb and fh else "NULL"
        deadline = f"timestampadd(HOUR, 16, date_sub(current_date(), {max(days_ago - 2, -2)}))"
        rows.append(
            f"(date_sub(current_date(), {days_ago}), 'BANK_TREASURY', 'US Federal Reserve', "
            f"'FR 2052a Complex Institution Liquidity Monitoring Report', 'Category I/II', 'Daily', "
            f"{deadline}, 2, '{status}', "
            f"{pb_sql}, {prep_at}, {ab_sql}, {appr_at}, {fb_sql}, {file_at}, "
            f"'v2.3 (2024-10-01)', 'IESUB', {'TRUE' if late else 'FALSE'}, {recon}, {total}, {errs}, "
            f"'{esc(notes)}', current_timestamp())"
        )
    exec_sql(f"INSERT INTO {CATALOG}.regulatory_submission_status (as_of_date, entity, regulator, report_name, filing_category, cadence, filing_deadline, deadline_business_days, status, prepared_by, prepared_at, approved_by, approved_at, filed_by, filed_at, schema_version, submission_channel, late_flag, line_items_reconciled, line_items_total, validation_errors, notes, updated_at) VALUES " + ",".join(rows))


def seed_op_loss_events():
    EVENTS = [
        ('OLE-2024-001',  720, 'Retail Banking',      'External Fraud',                        'Card-not-present fraud wave Q1 chargebacks',     2_400_000,   850_000,  'Significant',  'Closed',  True,  'Phishing attack on retail cardholders'),
        ('OLE-2024-002',  680, 'Capital Markets',     'Execution, Delivery & Process Mgmt',    'Trade booking error on rates desk — duplicate fill', 850_000,   720_000,  'Significant',  'Closed',  False, 'OMS misconfiguration after upgrade'),
        ('OLE-2024-003',  640, 'Asset Management',    'Clients, Products & Business Practices','Settlement break with institutional client',     420_000,   0,        'Minor',        'Closed',  False, 'Mis-communication on settlement currency'),
        ('OLE-2024-004',  610, 'Treasury',            'BCP & System Failures',                 'Core banking system outage 4 hours',             3_200_000,   0,        'Major',        'Closed',  True,  'Database failover failure during patch'),
        ('OLE-2024-005',  590, 'Retail Banking',      'External Fraud',                        'ATM cash dispense fraud at 12 locations',          290_000,   180_000,  'Minor',        'Closed',  False, 'Skimmer devices'),
        ('OLE-2024-006',  570, 'Capital Markets',     'Internal Fraud',                        'Trader breach of position limit, hidden via off-system pricing', 8_400_000, 0, 'Major', 'Litigation', True,  'Bypassed pre-trade limit check'),
        ('OLE-2024-007',  540, 'Corporate Banking',   'Damage to Physical Assets',             'Branch flood — Toronto office water damage',       420_000,   320_000,  'Minor',        'Closed',  False, 'Pipe burst overnight'),
        ('OLE-2024-008',  510, 'Wealth Mgmt',         'Employment Practices & Workplace Safety','Wrongful termination settlement',                   650_000,   0,        'Significant',  'Closed',  False, 'HR process gap on PIP documentation'),
        ('OLE-2024-009',  480, 'Capital Markets',     'Execution, Delivery & Process Mgmt',    'Failed corporate action on EM bond — missed coupon', 180_000,   0,        'Minor',        'Closed',  False, 'Custodian feed dropped'),
        ('OLE-2024-010',  460, 'Retail Banking',      'External Fraud',                        'Identity theft ring — 45 fraudulent accounts',     1_240_000,   420_000,  'Significant',  'Closed',  True,  'KYC bypass via synthetic IDs'),
        ('OLE-2024-011',  430, 'Treasury',            'Clients, Products & Business Practices','Lakehouse data quality issue impacted client reporting', 110_000, 0,       'Minor',        'Closed',  False, 'Schema drift undetected'),
        ('OLE-2024-012',  410, 'Capital Markets',     'BCP & System Failures',                 'FX trading platform degraded performance 2 hours', 1_800_000,  0,        'Significant',  'Closed',  False, 'Latency on market data feed'),
        ('OLE-2024-013',  390, 'Asset Management',    'Clients, Products & Business Practices','Suitability complaint from retail advisor channel', 1_100_000, 0,       'Significant',  'Litigation', True, 'Inadequate disclosure on structured product'),
        ('OLE-2024-014',  360, 'Corporate Banking',   'External Fraud',                        'Wire fraud — business email compromise',           4_800_000, 1_200_000, 'Major',        'Closed',  True,  'CEO impersonation email'),
        ('OLE-2024-015',  340, 'Retail Banking',      'BCP & System Failures',                 'Online banking outage — peak hours',                 850_000,   0,        'Significant',  'Closed',  True,  'CDN provider incident'),
        ('OLE-2024-016',  310, 'Treasury',            'Execution, Delivery & Process Mgmt',    'Failed regulatory reporting submission',           120_000,   0,        'Minor',        'Closed',  True,  'Wrong template version uploaded'),
        ('OLE-2024-017',  280, 'Capital Markets',     'Execution, Delivery & Process Mgmt',    'Mis-booked OTC swap notional',                     680_000,   620_000,  'Significant',  'Closed',  False, 'Manual entry typo'),
        ('OLE-2024-018',  260, 'Wealth Mgmt',         'Clients, Products & Business Practices','Discretionary trading authorization dispute',      240_000,   0,        'Minor',        'Closed',  False, 'Verbal-only mandate change'),
        ('OLE-2024-019',  230, 'Retail Banking',      'External Fraud',                        'Mobile app account takeover wave',                 1_650_000,  580_000,  'Significant',  'Closed',  True,  'Sim-swap fraud'),
        ('OLE-2024-020',  210, 'Capital Markets',     'Internal Fraud',                        'Marking discrepancy on illiquid CDS',              2_100_000,  0,        'Significant',  'Litigation', True, 'Trader-friendly marks override'),
        ('OLE-2025-001',  180, 'Treasury',            'BCP & System Failures',                 'Lakehouse query degradation — risk reports delayed', 320_000,  0,        'Minor',        'Closed',  False, 'Warehouse autoscaling lag'),
        ('OLE-2025-002',  160, 'Capital Markets',     'Execution, Delivery & Process Mgmt',    'Failed settlement on CDS unwind',                  890_000,   0,        'Significant',  'Closed',  False, 'Counterparty system mismatch'),
        ('OLE-2025-003',  130, 'Asset Management',    'Internal Fraud',                        'Junior PM unauthorized OTC position',               5_400_000, 0,        'Major',        'Litigation', True, 'Pre-trade limit override using lead PM credentials'),
        ('OLE-2025-004',  110, 'Retail Banking',      'External Fraud',                        'Credit card BIN attack — fraudulent micro-charges',  620_000,   480_000,  'Minor',        'Closed',  False, 'Card-testing bot'),
        ('OLE-2025-005',   90, 'Corporate Banking',   'Clients, Products & Business Practices','Lending agreement covenant misinterpretation',     1_200_000,  0,        'Significant',  'Closed',  True,  'Doc template error'),
        ('OLE-2025-006',   75, 'Treasury',            'Execution, Delivery & Process Mgmt',    'FX hedge mis-trade — wrong notional',              450_000,   420_000,  'Minor',        'Closed',  False, 'Manual hedge upload'),
        ('OLE-2025-007',   55, 'Capital Markets',     'BCP & System Failures',                 'Risk engine outage — VaR not produced for trading day', 280_000, 0,        'Minor',        'Closed',  True,  'MLflow endpoint scale-to-zero cold start'),
        ('OLE-2025-008',   40, 'Wealth Mgmt',         'Employment Practices & Workplace Safety','Harassment complaint — formal investigation',      180_000,   0,        'Minor',        'In Progress', False, 'Manager training gap'),
        ('OLE-2025-009',   25, 'Retail Banking',      'External Fraud',                        'Card replacement fraud — synthetic ID applications', 380_000,  240_000,  'Minor',        'In Progress', False, 'New synthetic ID variant'),
        ('OLE-2025-010',   15, 'Capital Markets',     'Execution, Delivery & Process Mgmt',    'Late submission of MIFID II report',                 75_000,    0,        'Minor',        'Closed',  True,  'Holiday weekend cutover'),
        ('OLE-2025-011',    8, 'Treasury',            'BCP & System Failures',                 'Lakebase Postgres maintenance window — chat audit gap', 50_000, 0,        'Minor',        'Closed',  False, 'Scheduled maintenance unannounced'),
        ('OLE-2025-012',    3, 'Capital Markets',     'Clients, Products & Business Practices','Client complaint on structured note pricing',      210_000,   0,        'Minor',        'In Progress', False, 'Indicative vs firm pricing miscommunication'),
        ('OLE-2025-013',    1, 'Capital Markets',     'External Fraud',                        'Attempted spoofing on equity desk — flagged by surveillance', 0, 0,    'Minor',        'In Progress', True,  'Caught by EMS surveillance — no loss'),
    ]
    rows = []
    for eid, days, bl, basel, desc, gross, rec, sev, status, reported, cause in EVENTS:
        net = gross - rec
        rows.append(
            f"('{eid}', date_sub(current_date(), {days}), '{esc(bl)}', '{esc(basel)}', "
            f"'{esc(desc)}', {gross}, {rec}, {net}, '{sev}', '{status}', {'TRUE' if reported else 'FALSE'}, "
            f"'{esc(cause)}', current_timestamp())"
        )
    exec_sql(f"INSERT INTO {CATALOG}.op_loss_events (event_id, event_date, business_line, basel_event_type, description, gross_loss_usd, recovery_usd, net_loss_usd, severity, status, reported_to_regulator, root_cause, updated_at) VALUES " + ",".join(rows))


def seed_kris():
    KRIS = [
        ('KRI-001', 'Trading desk daily VaR utilization',    'Capital Markets',  'Market Risk',     0.94,    'ratio',   0.80, 0.95, 'rising',     2,  10),
        ('KRI-002', 'Trade booking errors / day',            'Capital Markets',  'Op Risk',         3.2,     'count',   3.0,  6.0,  'stable',     1,  45),
        ('KRI-003', 'Failed trade settlements / week',       'Capital Markets',  'Op Risk',         12,      'count',   10,   20,   'rising',     3,  18),
        ('KRI-004', 'Risk system uptime (rolling 30d)',      'Treasury',         'Op Risk',         99.4,    'percent', 99.5, 99.0, 'declining',  1,  55),
        ('KRI-005', 'Customer complaints / day',             'Retail Banking',   'Reputational',    18,      'count',   20,   40,   'stable',     0,  None),
        ('KRI-006', 'External fraud loss MTD',               'Retail Banking',   'Op Risk',         640_000, 'USD',     500_000, 1_000_000, 'rising', 2, 28),
        ('KRI-007', 'KYC/AML SLA breaches / week',           'Compliance',       'Compliance',      4,       'count',   3,    8,    'rising',     2,  12),
        ('KRI-008', 'Cyber alerts (critical) / week',        'IT Security',      'Op Risk',         8,       'count',   10,   20,   'stable',     0,  None),
        ('KRI-009', 'Employee voluntary turnover (TTM)',     'HR',               'People',          14.2,    'percent', 12.0, 18.0, 'rising',     1,  90),
        ('KRI-010', 'Critical regulatory findings (open)',   'Compliance',       'Regulatory',      3,       'count',   2,    5,    'stable',     1,  120),
        ('KRI-011', 'OMS latency (95p, ms)',                 'Capital Markets',  'Op Risk',         85,      'ms',      100,  250,  'stable',     0,  None),
        ('KRI-012', 'Lakehouse data quality breaks / week',  'Data',             'Op Risk',         2.4,     'count',   3.0,  6.0,  'declining',  0,  None),
    ]
    rows = []
    for kid, name, bl, cat, val, unit, amber, red, trend, breaches, last in KRIS:
        last_sql = f"date_sub(current_date(), {last})" if last else "NULL"
        rows.append(f"('{kid}', '{esc(name)}', '{bl}', '{cat}', {val}, '{unit}', {amber}, {red}, '{trend}', {breaches}, {last_sql}, current_timestamp())")
    exec_sql(f"INSERT INTO {CATALOG}.key_risk_indicators (kri_id, kri_name, business_line, kri_category, current_value, unit, threshold_amber, threshold_red, trend_30d, breach_count_ytd, last_breach_date, updated_at) VALUES " + ",".join(rows))


def seed_op_capital():
    CAPITAL = [
        ('Capital Markets',    2_400_000_000, 1.18),
        ('Retail Banking',     1_800_000_000, 1.05),
        ('Corporate Banking',  1_100_000_000, 0.92),
        ('Asset Management',     520_000_000, 0.98),
        ('Wealth Mgmt',          420_000_000, 1.02),
        ('Treasury',             380_000_000, 1.12),
    ]
    rows = []
    for bl, bi, ilm in CAPITAL:
        bia = bi * 0.15
        bic = min(bi, 1_000_000_000) * 0.12 + max(0, min(bi, 30_000_000_000) - 1_000_000_000) * 0.15 + max(0, bi - 30_000_000_000) * 0.18
        sma = bic * ilm
        loss_comp = bi * 0.05
        rwa = sma * 12.5
        rows.append(f"('{bl}', current_date(), {bi}, {bia:.0f}, {loss_comp:.0f}, {ilm}, {sma:.0f}, {rwa:.0f}, current_timestamp())")
    exec_sql(f"INSERT INTO {CATALOG}.op_risk_capital (business_line, calc_date, business_indicator_usd, bia_capital_usd, loss_component_usd, ilm, sma_capital_usd, rwa_op_risk_usd, updated_at) VALUES " + ",".join(rows))


def main():
    print("Creating Phase 2 tables …")
    for ddl in DDLS:
        exec_sql(ddl)
    print(f"  {len(DDLS)} tables created.")
    print("Seeding regulatory liquidity (90d) + concentrations + intraday (2,880 obs) + submission status …")
    seed_reg_daily()
    seed_concentrations()
    seed_intraday_supp()
    seed_submission_status()
    print("Seeding op risk (33 loss events + 12 KRIs + 6 BL capital) …")
    seed_op_loss_events()
    seed_kris()
    seed_op_capital()
    print("Phase 2 seed complete.")


if __name__ == "__main__":
    main()
