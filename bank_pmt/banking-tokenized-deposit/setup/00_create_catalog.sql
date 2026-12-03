-- Tokenized Deposit Control Tower — catalog
-- Idempotent. Run against the demo SQL warehouse.
CREATE CATALOG IF NOT EXISTS tokenized_deposits_demo
  COMMENT 'Atlas Global Bank — Tokenized Deposit Control Tower. Governed lakehouse for cross-rail (traditional + tokenized) banking intelligence: transactions, AML, liquidity, reconciliation. Synthetic demonstration data only.';
