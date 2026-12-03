-- Tokenized Deposit Control Tower — schemas (medallion + reference)
CREATE SCHEMA IF NOT EXISTS tokenized_deposits_demo.reference
  COMMENT 'Reference/master data: customers, accounts, wallets, synthetic sanctions list.';
CREATE SCHEMA IF NOT EXISTS tokenized_deposits_demo.bronze
  COMMENT 'Raw ingested events: blockchain/tokenized-deposit events, core banking payments, KYC events, FX.';
CREATE SCHEMA IF NOT EXISTS tokenized_deposits_demo.silver
  COMMENT 'Conformed cross-rail model: wallet-resolved token transactions and a unified payment-event model spanning SWIFT/FEDWIRE/ACH/TOKENIZED.';
CREATE SCHEMA IF NOT EXISTS tokenized_deposits_demo.gold
  COMMENT 'Curated business model for executives, AML, liquidity, reconciliation and Genie: transaction_360, customer_risk_360, liquidity_positions, aml_alerts, reconciliation_status, cross_rail_activity, executive_metrics.';
