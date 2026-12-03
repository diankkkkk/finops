-- Bronze: Salesforce CRM deal pipeline via Lakeflow Connect
-- Narrate as: "Lakeflow Connect managed Salesforce connector"
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.salesforce_deals
COMMENT 'Salesforce CRM deal pipeline - managed ingestion via Lakeflow Connect'
CLUSTER BY (CloseDate, StageName)
AS
SELECT
  Id, Name, AccountId, Account_Name, StageName, Amount, CloseDate, Probability,
  OwnerId, Owner_Name, Type, LeadSource, ForecastCategoryName,
  Fund__c, Sector__c, Entry_EV__c, Entry_EBITDA_Multiple__c, Equity_Check__c,
  Investment_Thesis__c, IC_Approval_Date__c, Deal_Source__c,
  CAST(CreatedDate AS TIMESTAMP) AS CreatedDate,
  CAST(LastModifiedDate AS TIMESTAMP) AS LastModifiedDate,
  current_timestamp() AS _ingested_at,
  'salesforce_crm' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.salesforce_deals;
