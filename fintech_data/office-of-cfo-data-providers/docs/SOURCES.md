# Data Sources — Bring Your Own Data

Beacon CFO Pulse's raw/bronze layer is modeled to mirror the real source systems a data-provider
CFO org ingests via **Lakeflow Connect** and cloud billing exports. This document maps every
canonical column the pipeline consumes to the **native source object + field** it comes from, so you
can swap in your own data by populating the native bronze objects (or the raw file feeds) with your
own extract.

## Source-system overview

| Source system | Ingestion | Native bronze object(s) | Canonical table |
|---|---|---|---|
| **Salesforce** | Lakeflow Connect (Delta) | `bronze_sfdc_account` | `client_master` |
| Salesforce | Lakeflow Connect | `bronze_sfdc_product2` + `bronze_sfdc_pricebookentry` | `product_catalog` |
| Salesforce | Lakeflow Connect | `bronze_sfdc_contract` | `contracts_clm` |
| Salesforce | Lakeflow Connect | `bronze_sfdc_entitlement` | `entitlements` |
| **NetSuite** | Lakeflow Connect | `bronze_netsuite_gl` | `gl_revenue` |
| NetSuite | Lakeflow Connect | `bronze_netsuite_invoice` | `invoices` |
| NetSuite | Lakeflow Connect | `bronze_netsuite_gl_opex` | `finance_opex_other` |
| NetSuite | Lakeflow Connect | `bronze_netsuite_vendorbill` (AP) | `vendor_content_costs` |
| **ServiceNow** | Lakeflow Connect | `bronze_servicenow_incident` | `support_tickets` |
| **Workday HCM** | Lakeflow Connect (`Get_Workers`) | `bronze_workday_get_workers` | `bronze_workday_workers` (→ silver `silver_personnel_cost_*`) |
| **AWS** | Cost & Usage Report (CUR) → Parquet → Auto Loader | `bronze_aws_cur` | (silver: `silver_cloud_cost_unified`) |
| **Azure** | Cost Management export → CSV → Auto Loader | `bronze_azure_cost` | (silver: `silver_cloud_cost_unified`) |
| **GCP** | BigQuery billing export → JSON → Auto Loader | `bronze_gcp_billing` | (silver: `silver_cloud_cost_unified`) |
| API Gateway | File/stream telemetry export | `api_gateway_logs` | (silver: `silver_api_usage_monthly`) |
| Reference | governance tables | `fx_rates`, `cost_center_map` | — |

**Conforming:** for the SaaS connectors (Salesforce / NetSuite / ServiceNow / Workday HCM) the native
objects are renamed back to the canonical schema in the conform notebooks (`01e`, `01f`, `01g`, `01h`).
Each canonical column has exactly one native carrier field, so the mapping is a pure rename and
round-trips byte-identically. The cloud billing feeds conform inside the DLT pipeline instead
(`silver_cloud_cost_unified`) because they aggregate rather than replace a table.

---

## Salesforce → canonical

### `bronze_sfdc_account` → `client_master`  (conform: `01e_conform_salesforce`)
| Canonical column | Native field |
|---|---|
| `client_id` | `External_ID__c` |
| `client_name` | `Name` |
| `segment` | `Industry` |
| `tier` | `Tier__c` |
| `region` | `Region__c` |
| `aum_or_revenue_usd_m` | `AUM_Or_Revenue_USD_M__c` |
| `onboarded_date` | `Onboarded_Date__c` |
| `account_manager` | `Account_Manager__c` |
| `account_status` | `Account_Status__c` |

Extra native/audit fields (ignored by conform): `Id`, `Type`, `AnnualRevenue`, `BillingCountry`,
`OwnerId`, `CreatedDate`, `LastModifiedDate`, `SystemModstamp`, `IsDeleted`.

### `bronze_sfdc_product2` (+ `bronze_sfdc_pricebookentry`) → `product_catalog`  (`01e`)
| Canonical column | Native field |
|---|---|
| `product_id` | `Product2.External_ID__c` |
| `product_name` | `Product2.Name` |
| `product_family` | `Product2.Family` |
| `delivery_mode` | `Product2.Delivery_Mode__c` |
| `launched_date` | `Product2.Launch_Date__c` |
| `is_active` | `Product2.IsActive` |
| `list_price_per_seat_monthly_usd` | `PricebookEntry.UnitPrice` (join on `ProductCode = Product_Code__c`, active entry) |

### `bronze_sfdc_contract` → `contracts_clm`  (`01e`)
| Canonical column | Native field |
|---|---|
| `contract_id` | `External_ID__c` |
| `client_id` | `Account_External_ID__c` |
| `product_id` | `SBQQ__Product__c` |
| `contract_start` | `StartDate` |
| `contract_end` | `EndDate` |
| `annual_contract_value_usd` | `SBQQ__ACV__c` |
| `seats_licensed` | `SBQQ__Quantity__c` |
| `api_calls_entitled_monthly` | `API_Calls_Entitled_Monthly__c` |
| `price_model` | `SBQQ__PricingMethod__c` |
| `discount_pct` | `SBQQ__Discount__c` |
| `renewal_status` | `Renewal_Status__c` |
| `contract_owner_sales` | `Contract_Owner_Sales__c` |

Extra native/audit: `Id`, `ContractNumber`, `Status`, `ContractTerm`, `CreatedDate`, `IsDeleted`.

### `bronze_sfdc_entitlement` → `entitlements`  (`01e`)
| Canonical column | Native field |
|---|---|
| `entitlement_id` | `External_ID__c` |
| `contract_id` | `Contract_External_ID__c` |
| `product_id` | `Product__c` |
| `entitlement_type` | `Type` |
| `quantity_entitled` | `Quantity_Entitled__c` |
| `region_restriction` | `Region_Restriction__c` |
| `start_date` | `StartDate` |
| `end_date` | `EndDate` |

---

## NetSuite → canonical  (conform: `01f_conform_netsuite`)

### `bronze_netsuite_gl` → `gl_revenue`
| Canonical column | Native field |
|---|---|
| `gl_line_id` | `External_ID` |
| `revenue_month` | `posting_period_date` |
| `client_id` | `entity_external_id` |
| `product_id` | `item_external_id` |
| `contract_id` | `contract_external_id` |
| `recognized_revenue_usd` | `amount` |
| `billing_currency` | `currency` |
| `deferred_revenue_usd` | `deferred_amount` |
| `gl_account_code` | `account_number` |

Extra native/audit: `transaction_line_id`, `posting_period`, `transaction_type`, `subsidiary`, `posting`, `lastmodifieddate`.

### `bronze_netsuite_invoice` → `invoices`
| Canonical column | Native field |
|---|---|
| `invoice_id` | `transaction_id` |
| `client_id` | `entity_external_id` |
| `product_id` | `item_external_id` |
| `contract_id` | `contract_external_id` |
| `invoice_month` | `posting_period_date` |
| `invoiced_amount_usd` | `total` |
| `invoice_status` | `status` |
| `billing_basis` | `billing_basis` |

### `bronze_netsuite_gl_opex` → `finance_opex_other`
| Canonical column | Native field |
|---|---|
| `function` | `department` |
| `month` | `posting_period_date` |
| `actual_usd` | `amount` |

Extra native/audit: `account_number`, `account_name`, `posting_period`, `currency`, `subsidiary`, `posting`.

### `bronze_netsuite_vendorbill` → `vendor_content_costs`
| Canonical column | Native field |
|---|---|
| `cost_id` | `External_ID` |
| `vendor_name` | `entity_name` |
| `vendor_type` | `vendor_category` |
| `billing_month` | `posting_period_date` |
| `product_family_affected` | `class_name` |
| `cost_usd` | `amount` |
| `contract_pricing_basis` | `pricing_basis` |
| `license_period_end` | `license_period_end` |

---

## ServiceNow → canonical  (conform: `01g_conform_servicenow`)

### `bronze_servicenow_incident` → `support_tickets`
| Canonical column | Native field |
|---|---|
| `ticket_id` | `number` |
| `client_id` | `u_account` |
| `product_id` | `u_product` |
| `opened_month` | `opened_at` |
| `priority` | `priority` |
| `channel` | `contact_type` |
| `handle_minutes` | `time_worked_minutes` |

Extra native/audit: `sys_id`, `state`, `sys_class_name`, `sys_created_on`, `sys_updated_on`.

---

## Workday HCM → canonical  (conform: `01h_conform_workday`)

Landed by the **Workday HCM Lakeflow Connector** (`Get_Workers` domain) as
`bronze_workday_get_workers`; conformed to `bronze_workday_workers` (the schema the DLT
`silver_personnel_cost_*` views read).

### `bronze_workday_get_workers` → `bronze_workday_workers`
| Canonical column | Native field |
|---|---|
| `worker_id` | `Worker_ID` |
| `legal_name` | `Legal_Name` |
| `cost_center` | `Cost_Center_ID` |
| `job_family` | `Job_Family` |
| `location` | `Location` |
| `currency` | `Currency` |
| `fte` | `FTE` |
| `annual_base_pay` | `Annual_Base_Pay_Amount` |
| `benefits_load_pct` | `Benefits_Load_Percent` |
| `worker_type` | `Worker_Type` |
| `hire_date` | `Hire_Date` |
| `snapshot_period` | `Effective_Period` |

Extra native/audit: `Position_Status`, `Company`.

---

## Cloud billing (file exports → Auto Loader)

AWS/Azure/GCP billing are genuine **file exports** (no managed billing connector). They land as
provider-native files (`01b_generate_cost_feeds`), are ingested with **Auto Loader**
(`01c_ingest_cost_feeds`) into `bronze_aws_cur` / `bronze_azure_cost` / `bronze_gcp_billing`, then
conformed in the DLT pipeline (`silver_cloud_cost_unified` normalizes AWS CUR / Azure / GCP into one
FOCUS-like schema). See `pipelines/dlt_bronze_silver_gold.py` for the exact native→canonical
projections. (Personnel cost comes from the Workday HCM connector above; `silver_personnel_cost_*`
derives fully-loaded cost from `bronze_workday_workers`.)

## API Gateway telemetry (file/stream, non-connector)

`api_gateway_logs` is a **file/stream telemetry export** (API gateway access log), not a SaaS
connector — so it stays direct-landed in bronze. Native fields (`log_id`, `timestamp`, `client_id`,
`product_id`, `api_endpoint`, `request_bytes`, `response_bytes`, `response_status_code`,
`latency_ms`, `entitlement_check_passed`, `billable_units`) are aggregated to
`client × product × month` by `silver_api_usage_monthly` in the DLT pipeline. To bring your own data,
land your gateway logs with these columns.
