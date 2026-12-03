-- Silver: Salesforce deals - PII tagged, deal lifecycle tracked
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.silver.deals (
  CONSTRAINT valid_deal_id EXPECT (deal_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_amount EXPECT (deal_amount > 0),
  CONSTRAINT valid_stage EXPECT (stage IN ('Sourced', 'Initial Screen', 'IC Approved', 'LOI/Term Sheet', 'Due Diligence', 'Signed/Closed', 'Passed', 'Dead'))
)
COMMENT 'Salesforce deals - validated pipeline with lifecycle tracking'
CLUSTER BY (close_date, stage)
TBLPROPERTIES ('contains_pii' = 'true')
AS
SELECT
  Id AS deal_id,
  Name AS deal_name,
  AccountId AS account_id,
  Account_Name AS account_name,
  StageName AS stage,
  CAST(Amount AS DECIMAL(18,2)) AS deal_amount,
  CloseDate AS close_date,
  CAST(Probability AS DECIMAL(5,1)) AS probability,
  OwnerId AS owner_id,
  Owner_Name AS deal_lead,
  Type AS deal_type,
  LeadSource AS lead_source,
  ForecastCategoryName AS forecast_category,
  Fund__c AS fund_name,
  Sector__c AS sector,
  CAST(Entry_EV__c AS DECIMAL(18,2)) AS entry_ev,
  CAST(Entry_EBITDA_Multiple__c AS DECIMAL(6,2)) AS entry_ebitda_multiple,
  CAST(Equity_Check__c AS DECIMAL(18,2)) AS equity_check,
  Investment_Thesis__c AS investment_thesis,
  IC_Approval_Date__c AS ic_approval_date,
  Deal_Source__c AS deal_source,
  CreatedDate AS created_date,
  LastModifiedDate AS last_modified_date,
  CASE
    WHEN StageName = 'Signed/Closed' THEN 'Closed'
    WHEN StageName IN ('IC Approved', 'LOI/Term Sheet', 'Due Diligence') THEN 'Active'
    WHEN StageName IN ('Passed', 'Dead') THEN 'Inactive'
    ELSE 'Early Stage'
  END AS deal_lifecycle_stage,
  _ingested_at,
  _source_system
FROM STREAM ironshore_capital_catalog.bronze_pipeline.salesforce_deals;
