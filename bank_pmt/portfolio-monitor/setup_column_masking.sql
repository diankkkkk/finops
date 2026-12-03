-- ============================================================================
-- Ironshore Demo — Unity Catalog Column Masking (Declarative SET MASK)
-- ============================================================================
-- Creates a managed Delta table from the federated client_accounts data,
-- then applies declarative column masks via ALTER TABLE ... SET MASK.
-- This surfaces the fx icon in Catalog Explorer's Columns tab.
--
-- The App has a toggle button that calls SET MASK / UNSET MASK at runtime
-- so you can demo masked vs unmasked data live.
--
-- Run this in a SQL warehouse or notebook connected to ironshore-capital workspace.
-- ============================================================================

-- Step 1: Create masking functions (idempotent)

CREATE OR REPLACE FUNCTION ironshore_capital_catalog.default.mask_ssn(ssn STRING)
RETURNS STRING
RETURN
  CASE
    WHEN is_account_group_member('admins') THEN ssn
    ELSE CONCAT('***-**-', RIGHT(ssn, 4))
  END;

CREATE OR REPLACE FUNCTION ironshore_capital_catalog.default.mask_tax_id(tax_id STRING)
RETURNS STRING
RETURN
  CASE
    WHEN is_account_group_member('admins') THEN tax_id
    ELSE CONCAT(LEFT(tax_id, 3), '*******')
  END;


-- Step 2: Create managed Delta table from federated data
-- This is needed because SET MASK only works on managed/external Delta tables,
-- not on views or foreign catalog tables.

CREATE TABLE IF NOT EXISTS ironshore_capital_catalog.gold.client_accounts
COMMENT 'Managed copy of federated client accounts — supports declarative column masking demo'
AS
SELECT
  client_id,
  client_name,
  client_type,
  fund_id,
  commitment_amount,
  funded_amount,
  distributions_received,
  aum,
  strategy,
  advisor_name,
  onboarding_date,
  status,
  ssn,
  tax_id
FROM ironshore_capital_catalog.legacy_dw.client_accounts;


-- Step 3: Apply declarative column masks (this creates the fx icon in UC UI)

ALTER TABLE ironshore_capital_catalog.gold.client_accounts
  ALTER COLUMN ssn SET MASK ironshore_capital_catalog.default.mask_ssn;

ALTER TABLE ironshore_capital_catalog.gold.client_accounts
  ALTER COLUMN tax_id SET MASK ironshore_capital_catalog.default.mask_tax_id;


-- Step 4: Verify — as admin you see full values; non-admin sees masked

SELECT client_id, client_name, ssn, tax_id, aum
FROM ironshore_capital_catalog.gold.client_accounts
WHERE status = 'Active'
ORDER BY aum DESC
LIMIT 10;


-- Step 6: Grant App SP access (run after deploy — SP sees masked values)
--
-- GRANT SELECT ON TABLE ironshore_capital_catalog.gold.client_accounts
--   TO `a7b82256-1be5-48f3-9001-0530b755190d`;


-- ============================================================================
-- DEMO TOGGLE (the App calls these at runtime):
--
-- SET masks:
--   ALTER TABLE ironshore_capital_catalog.gold.client_accounts
--     ALTER COLUMN ssn SET MASK ironshore_capital_catalog.default.mask_ssn;
--   ALTER TABLE ironshore_capital_catalog.gold.client_accounts
--     ALTER COLUMN tax_id SET MASK ironshore_capital_catalog.default.mask_tax_id;
--
-- UNSET masks:
--   ALTER TABLE ironshore_capital_catalog.gold.client_accounts
--     ALTER COLUMN ssn UNSET MASK;
--   ALTER TABLE ironshore_capital_catalog.gold.client_accounts
--     ALTER COLUMN tax_id UNSET MASK;
-- ============================================================================
