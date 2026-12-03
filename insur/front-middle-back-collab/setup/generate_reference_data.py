# Databricks notebook source
# MAGIC %md
# MAGIC # Generate reference data
# MAGIC Writes the demo's synthetic reference data straight to Unity Catalog Delta tables, with no files involved:
# MAGIC - `asset_holdings`: security master (40 bonds, 40 equities, cash)
# MAGIC - `portfolios`: client portfolio mandates
# MAGIC - `reconciliation_breaks` (asset management, IBOR vs ABOR) and `reconciliation_breaks_life` / `_pc` / `_reinsurance`:
# MAGIC   daily reconciliation results per industry, loaded into Lakebase for the Reconciliation app's "Switch Industry" menu
# MAGIC
# MAGIC Deterministic (fixed seed) and safe to re-run: every table is fully rewritten.

# COMMAND ----------

from datetime import date, timedelta

import numpy as np
import pandas as pd
from pyspark.sql.types import DateType, DoubleType, FloatType, StringType, StructField, StructType

dbutils.widgets.text("catalog", "financial_services")
dbutils.widgets.text("schema", "ftb_collab_dev")
catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
dst_schema = f"`{catalog}`.`{schema}`"

# COMMAND ----------

# Drop keys left by a previous run of "Add Keys" so the tables can be rewritten (that notebook re-adds them)
for tbl in ["transcations", "positions", "asset_holdings", "portfolios"]:
    if spark.catalog.tableExists(f"{dst_schema}.{tbl}"):
        spark.sql(f"ALTER TABLE {dst_schema}.{tbl} DROP PRIMARY KEY IF EXISTS CASCADE")

def write_table(rows, schema_, table):
    df = spark.createDataFrame(rows, schema_)
    df.write.option("overwriteSchema", "true").mode("overwrite").saveAsTable(f"{dst_schema}.{table}")
    print(f"✓ {dst_schema}.{table}: {df.count():,} rows")

# COMMAND ----------

# DBTITLE 1,Security master
ASSET_COLUMNS = ['AssetID', 'Asset_Class', 'Issuer', 'ISIN', 'Sector', 'IndustrySector', 'Industry', 'SubIndustry', 'Currency', 'Country', 'Rating']
ASSETS = [
    ('BD001', 'Bond', 'US Treasury 10Y', 'US0000B0016', 'Public', 'Govt Bonds', 'Treasury', 'Treasury', 'USD', 'USA', 'AAA', 8.77),
    ('BD002', 'Bond', 'German Bund 10Y', 'DE0000B0024', 'Public', 'Govt Bonds', 'Bund', 'Bund', 'EUR', 'Germany', 'AAA', 10.91),
    ('BD003', 'Bond', "Japan Gov't Bond 10Y", 'JP0000B0032', 'Public', 'Govt Bonds', 'JGB', 'JGB', 'JPY', 'Japan', 'A', 7.04),
    ('BD004', 'Bond', 'France OAT 10Y', 'FR0000B0040', 'Public', 'Govt Bonds', 'OAT', 'OAT', 'EUR', 'France', 'AA', 12.64),
    ('BD005', 'Bond', 'UK Gilt 10Y', 'GB0000B0057', 'Public', 'Govt Bonds', 'Gilt', 'Gilt', 'GBP', 'UK', 'AA', 11.62),
    ('BD006', 'Bond', "Canada Gov't Bond 10Y", 'CA0000B0065', 'Public', 'Govt Bonds', 'Canadian Gov ', 'Canadian Gov ', 'CAD', 'Canada', 'AAA', 0.39),
    ('BD007', 'Bond', 'IBM Corp Bond', 'US0000B0073', 'Public', 'Info Technology', 'Corporate Bond', 'Tech Corporate Bond', 'USD', 'USA', 'AA', 14.36),
    ('BD008', 'Bond', 'AT&T Corp Bond', 'US0000B0081', 'Public', 'Communication Services', 'Corporate Bond', 'Telecom Corporate Bond', 'USD', 'USA', 'A', 0.34),
    ('BD009', 'Bond', 'Toyota Corp Bond', 'JP0000B0099', 'Public', 'Consumer Discretionary', 'Corporate Bond', 'Auto Corporate Bond', 'JPY', 'Japan', 'AA', 10.6),
    ('BD010', 'Bond', 'Shell International Bond', 'NL0000B0107', 'Public', 'Energy', 'Corporate Bond', 'Oil Corporate Bond', 'EUR', 'Netherlands', 'AA', 0.17),
    ('BD011', 'Bond', 'HSBC Bank Bond', 'GB0000B0115', 'Public', 'Financials', 'Bank Bond', 'Bank Bond', 'GBP', 'UK', 'AA', 5.25),
    ('BD012', 'Bond', 'Nestle SA Bond', 'CH0000B0123', 'Public', 'Consumer Staples', 'Corporate Bond', 'Food Corporate Bond', 'CHF', 'Switzerland', 'AA', 2.86),
    ('BD013', 'Bond', 'Samsung Electronics Bond', 'KR0000B0131', 'Public', 'Info Technology', 'Corporate Bond', 'Tech Corporate Bond', 'KRW', 'South Korea', 'AA', 15.06),
    ('BD014', 'Bond', 'BNP Paribas Bond', 'FR0000B0149', 'Public', 'Financials', 'Bank Bond', 'Bank Bond', 'EUR', 'France', 'C', 7.87),
    ('BD015', 'Bond', 'Petrobras Bond', 'BR0000B0156', 'Public', 'Energy', 'Corporate Bond', 'Oil Corporate Bond', 'BRL', 'Brazil', 'BBB', 13.0),
    ('BD016', 'Bond', 'Sberbank Bond', 'RU0000B0164', 'Public', 'Financials', 'Bank Bond', 'Bank Bond', 'RUB', 'Russia', 'BBB', 10.75),
    ('BD017', 'Bond', 'Barclays Bank Bond', 'GB0000B0172', 'Public', 'Financials', 'Bank Bond', 'Bank Bond', 'GBP', 'UK', 'AA', 5.56),
    ('BD018', 'Bond', 'Rio Tinto PLC Bond', 'GB0000B0180', 'Public', 'Materials', 'Corporate Bond', 'Mining Corporate Bond', 'GBP', 'UK', 'AA', 16.69),
    ('BD019', 'Bond', 'GlaxoSmithKline Bond', 'GB0000B0198', 'Public', 'Health Care', 'Corporate Bond', 'Pharma Corporate Bond', 'GBP', 'UK', 'AA', 6.06),
    ('BD020', 'Bond', "China Gov't Bond", 'CN0000B0206', 'Public', 'Govt Bonds', 'China Gov Bond', 'China Gov Bond', 'CNY', 'China', 'A', 2.42),
    ('BD021', 'Bond', 'Berkshire Hathaway Bond', 'US0000B0214', 'Public', 'Financials', 'Corporate Bond', 'Diversified Financial Bond', 'USD', 'USA', 'AA', 7.78),
    ('BD022', 'Bond', 'JPMorgan Chase Bond', 'US0000B0222', 'Public', 'Financials', 'Bank Bond', 'Bank Bond', 'USD', 'USA', 'AA', 12.51),
    ('BD023', 'Bond', 'Procter & Gamble Bond', 'US0000B0230', 'Public', 'Consumer Staples', 'Corporate Bond', 'Consumer Products Bond', 'USD', 'USA', 'AAA', 0.01),
    ('BD024', 'Bond', 'ENI Spa Bond', 'IT0000B0248', 'Public', 'Energy', 'Corporate Bond', 'Oil Corporate Bond', 'EUR', 'Italy', 'A', 15.06),
    ('BD025', 'Bond', 'Lloyds Banking Grp Bond', 'GB0000B0255', 'Public', 'Financials', 'Bank Bond', 'Bank Bond', 'GBP', 'UK', 'AA', 5.58),
    ('BD026', 'Bond', 'State Bank India Bond', 'IN0000B0263', 'Public', 'Financials', 'Bank Bond', 'Bank Bond', 'INR', 'India', 'AA', 8.72),
    ('BD027', 'Bond', 'China Construction Bank', 'HK0000B0271', 'Public', 'Financials', 'Bank Bond', 'Bank Bond', 'HKD', 'China', 'AA', 6.75),
    ('BD028', 'Bond', 'Vale SA Bond', 'BR0000B0289', 'Public', 'Materials', 'Corporate Bond', 'Mining Corporate Bond', 'BRL', 'Brazil', 'C', 4.29),
    ('BD029', 'Bond', 'ArcelorMittal Bond', 'LU0000B0297', 'Public', 'Materials', 'Corporate Bond', 'Steel Corporate Bond', 'EUR', 'Luxembourg', 'C', 14.07),
    ('BD030', 'Bond', 'Sumitomo Mitsui Bond', 'JP0000B0305', 'Public', 'Financials', 'Bank Bond', 'Bank Bond', 'JPY', 'Japan', 'AA', 12.11),
    ('BD031', 'Bond', 'Intesa Sanpaolo Bond', 'IT0000B0313', 'Private', 'Financials', 'Bank Bond', 'Bank Bond', 'EUR', 'Italy', 'A', 6.21),
    ('BD032', 'Bond', 'CIBC Bond', 'CA0000B0321', 'Public', 'Financials', 'Bank Bond', 'Bank Bond', 'CAD', 'Canada', 'AA', 7.64),
    ('BD033', 'Bond', "Australia Gov't Bond", 'AU0000B0339', 'Public', 'Govt Bonds', 'Australia Gov Bond', 'Australia Gov Bond', 'AUD', 'Australia', 'AAA', 0.15),
    ('BD034', 'Bond', 'Gazprom Bond', 'RU0000B0347', 'Private', 'Energy', 'Corporate Bond', 'Gas Corporate Bond', 'RUB', 'Russia', 'BBB', 1.93),
    ('BD035', 'Bond', 'ENGIE Bond', 'FR0000B0354', 'Private', 'Utilities', 'Corporate Bond', 'Power Producer Bond', 'EUR', 'France', 'AA', 5.06),
    ('BD036', 'Bond', 'Iberdrola Bond', 'ES0000B0362', 'Private', 'Utilities', 'Corporate Bond', 'Power Producer Bond', 'EUR', 'Spain', 'AA', 13.61),
    ('BD037', 'Bond', 'Saudi Aramco Bond', 'SA0000B0370', 'Private', 'Energy', 'Corporate Bond', 'Oil Corporate Bond', 'SAR', 'Saudi Arabia', 'AA', 10.15),
    ('BD038', 'Bond', 'Enel Spa Bond', 'IT0000B0388', 'Private', 'Utilities', 'Corporate Bond', 'Power Producer Bond', 'EUR', 'Italy', 'A', 14.7),
    ('BD039', 'Bond', 'KfW Bankengruppe Bond', 'DE0000B0396', 'Public', 'Govt Bonds', 'Agency Bond', 'German Agency Bond', 'EUR', 'Germany', 'AAA', 14.9),
    ('BD040', 'Bond', 'European Investment Bank', 'EU0000B0404', 'Public', 'Govt Bonds', 'Supranational Bond', 'EU Supranational ', 'EUR', 'EU', 'AAA', 12.45),
    ('EQ001', 'Equity', 'Abbott Laboratories', 'US0000000011', 'Private', 'Health Care', 'Health Care Equipment & Supplies', 'Health Care Equipment', 'USD', 'USA', 'Buy', 25.0),
    ('EQ002', 'Equity', 'AbbVie Inc', 'US0000000029', 'Private', 'Health Care', 'Biotechnology', 'Biotechnology', 'USD', 'USA', 'Buy', 25.0),
    ('EQ003', 'Equity', 'Amazon.com Inc', 'US0000000037', 'Public', 'Retailing', 'Internet & Direct Marketing', 'Internet & Direct Marketing Retail', 'USD', 'USA', 'Buy', 25.0),
    ('EQ004', 'Equity', 'Apple Inc', 'US0000000045', 'Public', 'Consumer Discretionary', 'Tech Hardware, Storage & Periph', 'Tech Hardware, Storage & Peripherals', 'USD', 'USA', 'Hold', 25.0),
    ('EQ005', 'Equity', 'Bank of America Corp', 'US0000000052', 'Public', 'Financials', 'Commercial Banks', 'Diversified Banks', 'USD', 'USA', 'Hold', 25.0),
    ('EQ006', 'Equity', 'Boeing Co', 'US0000000060', 'Public', 'Capital Goods', 'Aerospace & Defense', 'Aerospace & Defense', 'USD', 'USA', 'Sell', 25.0),
    ('EQ007', 'Equity', 'BP PLC', 'GB0000000079', 'Public', 'Energy', 'Oil, Gas & Consumable Fuels', 'Integrated Oil & Gas', 'GBP', 'UK', 'Buy', 25.0),
    ('EQ008', 'Equity', 'Colgate-Palmolive Co', 'US0000000087', 'Private', 'Consumer Staples', 'Household Products', 'Household Products', 'USD', 'USA', 'Buy', 25.0),
    ('EQ009', 'Equity', 'GlaxoSmithKline PLC', 'GB0000000095', 'Private', 'Health Care', 'Pharmaceuticals', 'Pharmaceuticals', 'GBP', 'UK', 'Hold', 25.0),
    ('EQ010', 'Equity', 'Goldman Sachs Group', 'US0000000103', 'Public', 'Financials', 'Capital Markets', 'Investment Banking & Brokerage', 'USD', 'USA', 'Sell', 25.0),
    ('EQ011', 'Equity', 'Honda Motor Co Ltd', 'JP0000000111', 'Public', 'Consumer Discretionary', 'Automobiles', 'Automobile Manufacturers', 'JPY', 'Japan', 'Hold', 25.0),
    ('EQ012', 'Equity', 'Infosys Ltd', 'IN0000000129', 'Public', 'Info Technology', 'IT Services', 'IT Consulting & Other Services', 'INR', 'India', 'Hold', 25.0),
    ('EQ013', 'Equity', 'Johnson & Johnson', 'US0000000137', 'Public', 'Health Care', 'Pharmaceuticals', 'Pharmaceuticals', 'USD', 'USA', 'Hold', 25.0),
    ('EQ014', 'Equity', 'JPMorgan Chase & Co', 'US0000000145', 'Public', 'Financials', 'Banks', 'Diversified Banks', 'USD', 'USA', 'Buy', 25.0),
    ('EQ015', 'Equity', 'Microsoft Corp', 'US0000000152', 'Public', 'Info Technology', 'Software', 'Systems Software', 'USD', 'USA', 'Buy', 25.0),
    ('EQ016', 'Equity', 'Nestle SA', 'CH0000000160', 'Public', 'Consumer Staples', 'Food Products', 'Packaged Foods & Meats', 'CHF', 'Switzerland', 'Buy', 25.0),
    ('EQ017', 'Equity', 'Novartis AG', 'CH0000000178', 'Public', 'Health Care', 'Pharmaceuticals', 'Pharmaceuticals', 'CHF', 'Switzerland', 'Buy', 25.0),
    ('EQ018', 'Equity', 'Samsung Electronics', 'KR0000000186', 'Public', 'Consumer Discretionary', 'Tech Hardware, Storage & Periph', 'Tech Hardware, Storage & Peripherals', 'KRW', 'South Korea', 'Hold', 25.0),
    ('EQ019', 'Equity', 'Tata Consultancy Srvcs', 'IN0000000194', 'Private', 'Info Technology', 'IT Services', 'IT Consulting & Other Services', 'INR', 'India', 'Hold', 25.0),
    ('EQ020', 'Equity', 'Unilever PLC', 'GB0000000202', 'Public', 'Consumer Staples', 'Personal Products', 'Personal Products', 'GBP', 'UK', 'Sell', 25.0),
    ('EQ021', 'Equity', 'Visa Inc', 'US0000000210', 'Public', 'Info Technology', 'IT Services', 'Data Processing & Outsourced Services', 'USD', 'USA', 'Sell', 25.0),
    ('EQ022', 'Equity', 'Walmart Inc', 'US0000000228', 'Public', 'Consumer Staples', 'Food & Staples Retailing', 'Hypermarkets & Super Centers', 'USD', 'USA', 'Sell', 25.0),
    ('EQ023', 'Equity', 'Procter & Gamble Co', 'US0000000236', 'Private', 'Consumer Staples', 'Household Products', 'Household Products', 'USD', 'USA', 'Buy', 25.0),
    ('EQ024', 'Equity', 'TotalEnergies SE', 'FR0000000244', 'Private', 'Energy', 'Oil, Gas & Consumable Fuels', 'Integrated Oil & Gas', 'EUR', 'France', 'Hold', 25.0),
    ('EQ025', 'Equity', 'Bayer AG', 'DE0000000251', 'Public', 'Health Care', 'Pharmaceuticals', 'Pharmaceuticals', 'EUR', 'Germany', 'Hold', 25.0),
    ('EQ026', 'Equity', 'Toronto-Dominion Bank', 'CA0000000269', 'Public', 'Financials', 'Banks', 'Diversified Banks', 'CAD', 'Canada', 'Buy', 25.0),
    ('EQ027', 'Equity', 'BHP Group PLC', 'GB0000000277', 'Public', 'Materials', 'Metals & Mining', 'Diversified Metals & Mining', 'GBP', 'UK', 'Buy', 25.0),
    ('EQ028', 'Equity', 'Rio Tinto PLC', 'GB0000000285', 'Public', 'Materials', 'Metals & Mining', 'Diversified Metals & Mining', 'GBP', 'UK', 'Hold', 25.0),
    ('EQ029', 'Equity', 'Tencent Holdings Ltd', 'HK0000000293', 'Public', 'Communication Services', 'Interactive Media & Services', 'Interactive Media & Services', 'HKD', 'China', 'Hold', 25.0),
    ('EQ030', 'Equity', 'Toyota Motor Corp', 'JP0000000301', 'Public', 'Consumer Discretionary', 'Automobiles', 'Automobile Manufacturers', 'JPY', 'Japan', 'Sell', 25.0),
    ('EQ031', 'Equity', 'Siemens AG', 'DE0000000319', 'Public', 'Consumer Discretionary', 'Industrial Conglomerates', 'Industrial Conglomerates', 'EUR', 'Germany', 'Buy', 25.0),
    ('EQ032', 'Equity', 'Linde PLC', 'IE0000000327', 'Public', 'Materials', 'Chemicals', 'Industrial Gases', 'EUR', 'Ireland', 'Buy', 25.0),
    ('EQ033', 'Equity', 'Zurich Insurance Grp', 'CH0000000335', 'Public', 'Financials', 'Insurance', 'Multi-line Insurance', 'CHF', 'Switzerland', 'Sell', 25.0),
    ('EQ034', 'Equity', 'Sberbank Russia', 'RU0000000343', 'Public', 'Financials', 'Banks', 'Diversified Banks', 'RUB', 'Russia', 'Sell', 25.0),
    ('EQ035', 'Equity', 'AXA SA', 'FR0000000350', 'Public', 'Financials', 'Insurance', 'Multi-line Insurance', 'EUR', 'France', 'Buy', 25.0),
    ('EQ036', 'Equity', 'Brookfield Asset Mgmt', 'CA0000000368', 'Public', 'Financials', 'Capital Markets', 'Asset Mgmt & Custody Banks', 'CAD', 'Canada', 'Hold', 25.0),
    ('EQ037', 'Equity', 'China Mobile Ltd', 'HK0000000376', 'Private', 'Communication Services', 'Wireless Telecommunication Svcs', 'Wireless Telecommunication Svcs', 'HKD', 'China', 'Hold', 25.0),
    ('EQ038', 'Equity', 'Telefonica SA', 'ES0000000384', 'Public', 'Communication Services', 'Diversified Telecommunication Svcs', 'Integrated Telecommunication Svcs', 'EUR', 'Spain', 'Hold', 25.0),
    ('EQ039', 'Equity', 'Danone', 'FR0000000392', 'Private', 'Consumer Staples', 'Food Products', 'Packaged Foods & Meats', 'EUR', 'France', 'Buy', 25.0),
    ('EQ040', 'Equity', 'Deutsche Telekom AG', 'DE0000000400', 'Private', 'Communication Services', 'Diversified Telecommunication Svcs', 'Integrated Telecommunication Svcs', 'EUR', 'Germany', 'Buy', 25.0),
    ('CASH', 'Cash', 'NA', 'NA', 'Public', 'NA', 'NA', 'NA', 'USD', 'USA', 'NA', 0.0),
]

write_table(
    ASSETS,
    StructType([StructField(c, StringType()) for c in ASSET_COLUMNS] + [StructField("Duration", FloatType())]),
    "asset_holdings",
)

# COMMAND ----------

# DBTITLE 1,Client portfolio mandates
PORTFOLIO_COLUMNS = ['ClientID', 'ClientName', 'PortfolioID', 'AllowedAssets', 'Benchmark', 'ExpectedReturn', 'CurrencyCode', 'ClientType', 'AccountType', 'MinInvestmentGrade', 'MaxTelecom', 'MaxFinancials']
PORTFOLIOS = [
    ('CL001', 'Alpha Pension Fund', 'PF001', 'Bonds, Equities', 'S&P 500, Barclays Agg', '6', 'USD', 'General', 'General', '0.8', '10', '20'),
    ('CL001', 'Alpha Pension Fund', 'PF005', 'Equities, Bonds', 'MSCI ACWI, Citi WGBI', '7.000000000000000', 'USD', 'General', 'General', '0.75', '20', '25'),
    ('CL002', 'Global Technology', 'PF002', 'Bonds, Equities, REITs', 'Bloomberg US Agg', '5', 'USD', 'General', 'Separate', '0.9', '10', '15'),
    ('CL002', 'Global Technology', 'PF011', 'Bonds, Equities', 'Bloomberg Global Agg', '5', 'USD', 'General', 'Separate', '0.9', '10', '20'),
    ('CL006', 'City Insurance', 'PF003', 'Bonds', 'US Treasury 10Y', '4', 'USD', 'Insurance', 'Separate', '0.95', '5', '10'),
    ('CL003', 'City Retirement', 'PF009', 'Equities, Bonds', 'STOXX Europe 600', '7.000000000000000', 'EUR', 'General', 'General', '0.8', '10', '20'),
    ('CL004', 'Private Bank Zurich', 'PF004', 'Equities, Alternatives', 'MSCI World', '8', 'USD', 'General', 'General', '0.7', '15', '25'),
    ('CL004', 'Private Bank Zurich', 'PF014', 'Alternatives, Equities', 'MSCI Scandinavia', '9', 'USD', 'General', 'General', '0.75', '12', '30'),
    ('CL005', 'Academic Trust', 'PF005', 'Equities, Bonds', 'MSCI ACWI, Citi WGBI', '7.000000000000000', 'USD', 'General', 'General', '0.75', '20', '25'),
    ('CL006', 'City Insurance', 'PF006', 'Bonds, Equities', 'CSI 300, China Bond', '6', 'USD', 'Insurance', 'Separate', '0.85', '10', '18'),
    ('CL007', 'Sovereign Wealth SG', 'PF007', 'Equities, Bonds, REITs', 'MSCI ACWI', '9', 'USD', 'General', 'Separate', '0.75', '10', '22'),
    ('CL008', 'US Endowment Assoc', 'PF008', 'Equities, Alternatives', 'S&P 500', '8', 'USD', 'General', 'Separate', '0.75', '15', '24'),
    ('CL009', 'EuroTech AG', 'PF009', 'Equities, Bonds', 'STOXX Europe 600', '7.000000000000000', 'EUR', 'General', 'General', '0.8', '10', '20'),
    ('CL010', 'Family Office Lyon', 'PF010', 'Equities, Bonds', 'MSCI EM, Barclays Agg', '7.000000000000000', 'USD', 'General', 'Separate', '0.8', '10', '25'),
    ('CL006', 'City Insurance', 'PF015', 'Bonds', 'iBoxx EUR Gov', '3', 'EUR', 'Insurance', 'Separate', '0.95', '5', '10'),
]

write_table(PORTFOLIOS, StructType([StructField(c, StringType()) for c in PORTFOLIO_COLUMNS]), "portfolios")

# COMMAND ----------

# DBTITLE 1,Reconciliation breaks per industry
# The Reconciliation app's "Switch Industry" menu reads one table per company type. Each industry has its own
# reconciliation types (FieldName), root causes and reference keys; the app maps FieldName to GL accounts.
BREAK_SCHEMA = StructType([
    StructField("BreakID", StringType()),
    StructField("ValuationDate", DateType()),
    StructField("PortfolioID", StringType()),
    StructField("AssetID", StringType()),
    StructField("FieldName", StringType()),
    StructField("IBORValue", DoubleType()),
    StructField("ABORValue", DoubleType()),
    StructField("Difference", DoubleType()),
    StructField("BreakStatus", StringType()),
    StructField("RootCause", StringType()),
])
START, END = date(2025, 5, 1), date(2025, 9, 1)

portfolio_ids = sorted({p[PORTFOLIO_COLUMNS.index("PortfolioID")] for p in PORTFOLIOS})
asset_ids = [a[0] for a in ASSETS]
bond_ids = [a for a in asset_ids if a.startswith("BD")]

def refs(prefix, n):
    return [f"{prefix}-{i:06d}" for i in range(1, n + 1)]

INDUSTRIES = {
    # IBOR vs ABOR for the asset manager; latest-day counts are the ones the demo script quotes
    "reconciliation_breaks": dict(
        id_prefix="RECON", seed=42, rows_per_day=800, breaks_per_day=400,
        latest_day_statuses={"Open": 294, "PendingApproval": 37, "Investigating": 19},
        lines=portfolio_ids, value=(500_000, 100_000), diff_sd=10_000,
        fields={"Quantity": asset_ids, "Price": asset_ids, "DailyPNL": asset_ids, "AccruedIncome": bond_ids},
        root_causes={
            "Corporate action not reflected": 9884, "Trade booked late": 7159, "Pricing model change": 6733,
            "FX rate difference": 6320, "Price vendor mismatch": 4695, "Rounding convention difference": 4214,
            "Static data issue": 3804, "New instrument setup": 3614, "Backdated trade booking": 2827,
        },
    ),
    "reconciliation_breaks_life": dict(
        id_prefix="LIFE", seed=43, rows_per_day=200, breaks_per_day=100,
        latest_day_statuses={"Open": 72, "PendingApproval": 12, "Investigating": 6},
        lines=["Term Life", "Whole Life", "Universal Life", "Variable Annuity", "Group Life"],
        value=(50_000_000, 15_000_000), diff_sd=250_000,
        fields={"ReserveValuation": refs("POL", 5000), "PremiumReconciliation": refs("POL", 5000),
                "InvestmentValuation": bond_ids, "ReinsuranceRecoverable": refs("TRTY", 40), "AccruedIncome": bond_ids},
        root_causes={c: 1 for c in [
            "Reserve model mismatch", "Mortality table update lag", "Premium timing difference", "DAC amortization variance",
            "Investment reclassification", "Reinsurance treaty interpretation", "Interest rate curve shift",
            "FX rate difference", "Policy lapse timing", "Cession calculation error"]},
    ),
    "reconciliation_breaks_pc": dict(
        id_prefix="PC", seed=44, rows_per_day=200, breaks_per_day=100,
        latest_day_statuses={"Open": 68, "PendingApproval": 15, "Investigating": 7},
        lines=["Personal Auto", "Homeowners", "Commercial Property", "General Liability", "Workers Comp"],
        value=(25_000_000, 9_000_000), diff_sd=200_000,
        fields={"LossReserve": refs("CLM", 8000), "PremiumEarned": refs("POL", 6000), "CededReinsurance": refs("TRTY", 30),
                "InvestmentValuation": bond_ids, "SalvageSubrogation": refs("CLM", 8000), "AccruedIncome": bond_ids},
        root_causes={c: 1 for c in [
            "IBNR estimate revision", "Case reserve development", "Premium audit adjustment", "Ceded premium timing",
            "Salvage recovery lag", "Subrogation reclassification", "Investment impairment",
            "Loss development factor update", "Treaty commutation effect", "Cat model recalibration"]},
    ),
    "reconciliation_breaks_reinsurance": dict(
        id_prefix="RE", seed=45, rows_per_day=200, breaks_per_day=100,
        latest_day_statuses={"Open": 70, "PendingApproval": 14, "Investigating": 6},
        lines=["Property Cat XoL", "Casualty Quota Share", "Life Mortality Treaty", "Specialty Marine", "Credit & Surety"],
        value=(100_000_000, 30_000_000), diff_sd=500_000,
        fields={"AssumedPremium": refs("TRTY", 60), "RetrocessionRecoverable": refs("RETRO", 25), "IBNRReserve": refs("TRTY", 60),
                "FundsHeld": refs("TRTY", 60), "InvestmentValuation": bond_ids, "AccruedIncome": bond_ids},
        root_causes={c: 1 for c in [
            "Assumed premium bordereau lag", "Retro recovery dispute", "IBNR actuarial revision", "Funds withheld calculation",
            "Collateral revaluation", "Treaty interpretation variance", "FX rate difference", "Loss corridor trigger",
            "Sliding scale commission adj", "Cat event development"]},
    ),
}

def generate_breaks(id_prefix, seed, rows_per_day, breaks_per_day, latest_day_statuses, lines, value, diff_sd, fields, root_causes):
    rng = np.random.default_rng(seed)
    field_names = list(fields)
    cause_names = list(root_causes)
    cause_weights = np.array(list(root_causes.values()), dtype=float)
    cause_weights /= cause_weights.sum()

    days = []
    for i in range((END - START).days + 1):
        d = START + timedelta(days=i)
        # Breaks are resolved by the next day, so only the latest valuation date has work in flight
        is_break = np.arange(rows_per_day) < breaks_per_day
        status = np.where(is_break, "Resolved", "NoMismatch").astype(object)
        if d == END:
            in_flight = np.concatenate([[s] * n for s, n in latest_day_statuses.items()])
            status[: len(in_flight)] = in_flight

        field = rng.choice(field_names, rows_per_day)
        ref = np.array([rng.choice(fields[f]) for f in field], dtype=object)
        ibor = rng.normal(*value, rows_per_day)
        diff = np.where(is_break, rng.normal(0, diff_sd, rows_per_day), 0.0)
        is_qty = field == "Quantity"
        ibor = np.where(is_qty, np.round(ibor), ibor)
        diff = np.where(is_qty, np.round(diff), diff)

        cause = np.where(status == "NoMismatch", "N/A", rng.choice(cause_names, rows_per_day, p=cause_weights)).astype(object)
        cause[np.isin(status, ["Open", "Investigating"])] = None

        days.append(pd.DataFrame({
            "ValuationDate": d,
            "PortfolioID": rng.choice(lines, rows_per_day),
            "AssetID": ref,
            "FieldName": field,
            "IBORValue": ibor,
            "ABORValue": ibor - diff,
            "Difference": diff,
            "BreakStatus": status,
            "RootCause": cause,
        }).sample(frac=1, random_state=int(rng.integers(1 << 31))))

    breaks = pd.concat(days, ignore_index=True)
    breaks.insert(0, "BreakID", [f"{id_prefix}{i:05d}" for i in range(1, len(breaks) + 1)])
    return breaks

for table, spec in INDUSTRIES.items():
    breaks = generate_breaks(**spec)
    write_table(breaks.astype(object).where(breaks.notna(), None).values.tolist(), BREAK_SCHEMA, table)
