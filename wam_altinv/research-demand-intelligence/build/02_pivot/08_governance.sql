-- Unity Catalog governance: column masking on client PII + row-level desk
-- entitlement. Real UC functions, applied to a DEDICATED governed table so there
-- is zero blast radius on the live app's flows (which keep reading base DimAccount).

-- Column mask: entitled research principals (app SP + entitled users) see the real name;
-- everyone else (business side) sees a stable pseudonym.
CREATE OR REPLACE FUNCTION ${catalog}.${schema}.mask_client_name(name STRING)
RETURNS STRING
COMMENT 'UC column mask on client_name (PII)'
RETURN CASE
  WHEN current_user() IN ('${admin_user}', '${app_sp}')
       THEN name
  ELSE concat('Client-', upper(substr(sha2(name, 256), 1, 6)))
END;

-- Row filter: entitled principals see all desks; business side limited to NAM.
CREATE OR REPLACE FUNCTION ${catalog}.${schema}.region_entitlement(region STRING)
RETURNS BOOLEAN
COMMENT 'UC row filter for desk/region entitlement'
RETURN current_user() IN ('${admin_user}', '${app_sp}')
       OR region = 'NAM';

-- Dedicated governed copy with the policies actually applied (provable in Catalog
-- Explorer / DESCRIBE EXTENDED). Nothing else queries this, so no blast radius.
CREATE OR REPLACE TABLE ${catalog}.${schema}.dim_account_governed AS
  SELECT * FROM ${catalog}.${schema}.DimAccount;
ALTER TABLE ${catalog}.${schema}.dim_account_governed
  ALTER COLUMN client_name SET MASK ${catalog}.${schema}.mask_client_name;
ALTER TABLE ${catalog}.${schema}.dim_account_governed
  SET ROW FILTER ${catalog}.${schema}.region_entitlement ON (region);

-- Business-side view used for the in-app contrast: the masked + desk-limited
-- experience an un-entitled business user gets (guaranteed masked for display).
CREATE OR REPLACE VIEW ${catalog}.${schema}.dim_account_business AS
  SELECT account_id,
    concat('Client-', upper(substr(sha2(client_name, 256), 1, 6))) AS client_name,
    segment, region, tier
  FROM ${catalog}.${schema}.DimAccount
  WHERE region = 'NAM';

GRANT EXECUTE ON FUNCTION ${catalog}.${schema}.mask_client_name
  TO `${app_sp}`;
GRANT EXECUTE ON FUNCTION ${catalog}.${schema}.region_entitlement
  TO `${app_sp}`;
