-- Vendored from databricks-industry-solutions/databricks-industry-data-models@data-models/payments_fintech/v1/mvm/schemas at the SHA in UPSTREAM.json. Only the catalog is rewritten.
CREATE DATABASE IF NOT EXISTS `${catalog}`.`cardholder` COMMENT 'SSOT for all consumer and business cardholder identities served by the platform. Owns cardholder profiles, account credentials, KYC verification status, PAN/DPAN linkages, authentication attributes (CVV, AVS), SCA compliance data, and customer lifecycle supporting B2C and B2B payment relationships across all channels.';
CREATE OR REPLACE TABLE `${catalog}`.`cardholder`.`cardholder_profile` (
    `cardholder_profile_id` BIGINT COMMENT 'Unique surrogate identifier for the cardholder profile record.',
    `account_holder_id` BIGINT COMMENT 'Foreign key linking to cardholder.account_holder. Business justification: cardholder_profile extends the master account_holder; linking provides a single source of truth and allows removal of duplicated personal and KYC fields from the profile.',
    `cost_center_id` BIGINT COMMENT 'Foreign key linking to ledger.cost_center. Business justification: Links employee cardholder profiles to cost centers for expense allocation and internal reporting.',
    `dcc_config_id` BIGINT COMMENT 'Foreign key linking to fx.dcc_config. Business justification: Cardholders can be pre-enrolled in DCC programs; the applicable dcc_config governs offer presentation method, margin percentage, and opt-in defaults for that profile. DCC enrollment management and com',
    `ecosystem_partner_id` BIGINT COMMENT 'Foreign key linking to partner.ecosystem_partner. Business justification: Needed for loyalty and offer management: the primary partner offering programs to the cardholder is identified for personalized marketing and compliance.',
    `fx_fee_schedule_id` BIGINT COMMENT 'Foreign key linking to fx.fx_fee_schedule. Business justification: FX fee schedule applied per cardholder for fee calculation reports; treasury uses this to charge correct FX fees based on customer segment.',
    `participant_id` BIGINT COMMENT 'Foreign key linking to settlement.participant. Business justification: Regulatory AML/KYC reporting requires linking each cardholder to their issuing bank’s settlement participant to trace funds and satisfy cross‑border settlement netting.',
    `jurisdiction_profile_id` BIGINT COMMENT 'Foreign key linking to compliance.jurisdiction_profile. Business justification: Cardholder profiles are subject to jurisdiction-specific compliance rules (GDPR in EU, different KYC thresholds by country, cross-border restrictions). Linking cardholder_profile to jurisdiction_profi',
    `legal_entity_id` BIGINT COMMENT 'Foreign key linking to ledger.legal_entity. Business justification: Global card programs issue cardholder profiles under specific legal entities per jurisdiction. Required for GDPR data residency compliance, local regulatory reporting, and multi-entity financial conso',
    `scheme_id` BIGINT COMMENT 'Foreign key linking to network.scheme. Business justification: Needed for offering cardholder‑specific scheme preferences during new card issuance and for compliance reporting on scheme‑wise cardholder demographics.',
    `rate_margin_config_id` BIGINT COMMENT 'Foreign key linking to fx.rate_margin_config. Business justification: Custom margin config per cardholder determines FX rate margins; used in pricing engine and compliance reporting.',
    `account_lock_flag` BOOLEAN COMMENT 'Indicates whether the cardholders account is currently locked due to security policies.',
    `address_line1` STRING COMMENT 'First line of the cardholders street address.',
    `address_line2` STRING COMMENT 'Second line of the street address (optional).',
    `address_verified` BOOLEAN COMMENT 'Indicates whether the cardholders address has been validated through KYC processes.',
    `cardholder_type` STRING COMMENT 'Segment indicating whether the cardholder is an individual consumer, business entity, merchant, or partner.. Valid values are `consumer|business|merchant|partner`',
    `completeness_score` DECIMAL(18,2) COMMENT 'Calculated percentage (0‑100) reflecting how many optional profile fields are populated.',
    `consent_timestamp` TIMESTAMP COMMENT 'Timestamp when the most recent consent (e.g., marketing) was recorded.',
    `created_by_system` STRING COMMENT 'Name of the system or service that initially created the profile record.',
    `data_retention_opt_out` BOOLEAN COMMENT 'Indicates if the cardholder has opted out of data retention beyond statutory periods.',
    `dpan_token` STRING COMMENT 'Tokenized representation of the cardholders device PAN used for tokenization services.',
    `email_verified` BOOLEAN COMMENT 'True when the primary email address has been confirmed via verification workflow.',
    `external_customer_code` STRING COMMENT 'Identifier used by external partner systems to reference this cardholder.',
    `fraud_risk_score` DECIMAL(18,2) COMMENT 'Numerical risk score generated by the fraud detection platform for this cardholder.',
    `gender` STRING COMMENT 'Self‑declared gender of the cardholder for demographic reporting.. Valid values are `male|female|non_binary|unspecified|prefer_not_to_say|other`',
    `is_test_account` BOOLEAN COMMENT 'True if the profile is used for internal testing or sandbox environments.',
    `kyc_verification_status` STRING COMMENT 'Result of the Know‑Your‑Customer verification process for the cardholder.. Valid values are `verified|unverified|pending|failed`',
    `last_modified_by_system` STRING COMMENT 'Name of the system that performed the most recent update.',
    `lifecycle_status` STRING COMMENT 'Current lifecycle state of the cardholder profile.. Valid values are `active|inactive|suspended|closed|pending|deceased`',
    `marketing_consent_email` BOOLEAN COMMENT 'Indicates whether the cardholder has opted in to receive marketing emails.',
    `marketing_consent_sms` BOOLEAN COMMENT 'Indicates whether the cardholder has opted in to receive marketing SMS messages.',
    `pan_linked` BOOLEAN COMMENT 'True if a primary account number (PAN) is linked to this profile.',
    `preferred_communication_channel` STRING COMMENT 'Cardholders chosen channel for receiving marketing and transactional messages.. Valid values are `email|sms|push|phone|mail`',
    `preferred_language` STRING COMMENT 'Language preference for communications and UI.. Valid values are `en|es|fr|de|zh|ja`',
    `primary_email` STRING COMMENT 'Main email address used for communication and account notifications.. Valid values are `^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+.[a-zA-Z]{2,}$`',
    `primary_phone` STRING COMMENT 'Primary telephone number for SMS alerts and voice contact.. Valid values are `^+?[0-9]{7,15}$`',
    `record_audit_created` TIMESTAMP COMMENT 'Timestamp when the profile record was first created in the system.',
    `record_audit_updated` TIMESTAMP COMMENT 'Timestamp of the most recent update to the profile record.',
    `right_to_erasure_requested` BOOLEAN COMMENT 'True when the cardholder has submitted a request for data deletion.',
    `risk_level` STRING COMMENT 'Overall risk classification derived from fraud and compliance signals.. Valid values are `low|medium|high|critical`',
    `sca_compliance_status` STRING COMMENT 'Current SCA compliance state of the cardholder as required by PSD2.. Valid values are `compliant|non_compliant|pending|not_applicable`',
    `source_system` STRING COMMENT 'Originating system that created or last modified the profile.. Valid values are `gateway|crm|wallet|risk`',
    `time_zone` STRING COMMENT 'Time zone identifier associated with the cardholder.. Valid values are `UTC|EST|CST|PST|GMT|CET`',
    `total_failed_auth_attempts` STRING COMMENT 'Cumulative count of consecutive failed login or authentication attempts.',
    `version` STRING COMMENT 'Incremental version number tracking changes to the profile over time.',
    CONSTRAINT pk_cardholder_profile PRIMARY KEY(`cardholder_profile_id`)
) COMMENT 'Extended personal and contact profile for an account holder. Stores PII attributes including full legal name, date of birth, gender, primary email, primary phone, preferred communication channel, marketing consent flags, and profile completeness score. Distinct from account_holder (which owns identity and lifecycle) — this entity owns the mutable contact and preference layer that changes independently of identity status. Supports GDPR/CCPA data subject rights management including right-to-erasure flags.';
CREATE OR REPLACE TABLE `${catalog}`.`cardholder`.`pan_record` (
    `pan_record_id` BIGINT COMMENT 'Surrogate primary key for the PAN record.',
    `bin_sponsorship_id` BIGINT COMMENT 'Foreign key linking to partner.bin_sponsorship. Business justification: Each PAN falls within a specific BIN sponsorship range. BIN sponsorship governs the PANs card scheme rules, issuing bank compliance, and revenue share. Domain experts expect pan_record to reference b',
    `card_program_id` BIGINT COMMENT 'Foreign key linking to product.card_program. Business justification: A PAN is issued within a card programs BIN range. Issuance, fraud, and routing teams identify which card program a PAN belongs to for fee calculation, scheme routing, and compliance. card_scheme on p',
    `currency_pair_id` BIGINT COMMENT 'Foreign key linking to fx.currency_pair. Business justification: A PAN is issued in a specific currency; the currency_pair governs DCC eligibility and cross-border fee application at the card level. FX and issuing operations teams use the cards currency pair to de',
    `ecosystem_partner_id` BIGINT COMMENT 'Foreign key linking to partner.ecosystem_partner. Business justification: PANs are issued under a specific partners program. Partner-level card portfolio reporting, BIN management, and compliance obligations require knowing which ecosystem partner issued the PAN. Domain ex',
    `irf_rate_category_id` BIGINT COMMENT 'Foreign key linking to interchange.irf_rate_category. Business justification: Issuers pre-classify PANs to an IRF rate category based on BIN range, card_type, and card_scheme for interchange cost modeling and qualification analysis. A payments-fintech domain expert expects this',
    `participant_id` BIGINT COMMENT 'Foreign key linking to settlement.participant. Business justification: Each PAN is issued under a specific settlement participant (issuing bank/BIN sponsor). Interchange reporting, scheme compliance, and chargeback processing require knowing which participant issued the ',
    `cardholder_profile_id` BIGINT COMMENT 'Surrogate key linking the PAN to its owning cardholder profile.',
    `scheme_id` BIGINT COMMENT 'Foreign key linking to network.scheme. Business justification: Required for card issuance and settlement: each PAN must be associated with its payment scheme (Visa, Mastercard) to route transactions and calculate interchange fees.',
    `aml_screening_status` STRING COMMENT 'Result of Anti‑Money‑Laundering screening for the PAN.. Valid values are `clear|match|pending`',
    `bin` STRING COMMENT 'First six digits of the PAN identifying the issuing bank and card brand.',
    `compliance_status` STRING COMMENT 'Indicates whether the PAN record meets current PCI‑DSS requirements.. Valid values are `pci_compliant|non_compliant`',
    `currency_code` STRING COMMENT 'Three‑letter ISO 4217 currency code for transactions using this PAN. [ENUM-REF-CANDIDATE: USD|EUR|GBP|JPY|AUD|CAD|CHF|CNY|INR|BRL|... — promote to reference product]',
    `expiry_date` DATE COMMENT 'Date when the PAN expires and can no longer be used for new authorizations.',
    `fraud_flag` BOOLEAN COMMENT 'True if the PAN has been flagged for suspected fraudulent activity.',
    `iin` STRING COMMENT 'First eight digits of the PAN used for routing and issuer identification.',
    `is_primary` BOOLEAN COMMENT 'True if this PAN is the default/primary PAN for the linked cardholder.',
    `is_sca_compliant` BOOLEAN COMMENT 'True if the PAN is eligible for Strong Customer Authentication under PSD2.',
    `kyc_status` STRING COMMENT 'Current Know‑Your‑Customer verification state of the cardholder linked to this PAN.. Valid values are `verified|unverified|pending`',
    `last_four` STRING COMMENT 'Last four digits of the PAN, commonly used for verification and customer service.',
    `last_used_timestamp` TIMESTAMP COMMENT 'Date‑time of the most recent successful authorization involving this PAN.',
    `masked_pan` STRING COMMENT 'Masked representation of the PAN (e.g., XXXX‑XXXX‑XXXX‑1234) for human‑readable displays.',
    `pan_format` STRING COMMENT 'Indicates whether the PAN consists of only numeric characters or includes alphanumeric characters.. Valid values are `numeric|alphanumeric`',
    `pan_length` STRING COMMENT 'Number of digits in the PAN (typically 16, 15, or 19).',
    `pan_status` STRING COMMENT 'Operational status of the PAN within its lifecycle.. Valid values are `active|blocked|expired|replaced|pending`',
    `pan_token` STRING COMMENT 'PCI‑DSS compliant token that represents the PAN; never stores the clear PAN.',
    `pan_type` STRING COMMENT 'Indicates whether the PAN is a physical PAN (FPAN) or a device‑generated token (DPAN).. Valid values are `fpan|dpan`',
    `record_audit_created` TIMESTAMP COMMENT 'Date‑time when the PAN record was initially persisted.',
    `record_audit_updated` TIMESTAMP COMMENT 'Date‑time of the latest modification to the PAN record.',
    `risk_score` DECIMAL(18,2) COMMENT 'Numerical risk rating (0‑99.99) indicating fraud likelihood.',
    `token_expiry_date` DATE COMMENT 'Date when the PAN token becomes invalid.',
    `token_service_provider` STRING COMMENT 'Entity responsible for generating and managing the PAN token.. Valid values are `tsp_a|tsp_b|tsp_c|internal|other`',
    `tokenization_method` STRING COMMENT 'Technique used to derive the token from the clear PAN.. Valid values are `tsp|hce|dpan|other`',
    `usage_count` BIGINT COMMENT 'Total number of successful transactions processed for this PAN.',
    CONSTRAINT pk_pan_record PRIMARY KEY(`pan_record_id`)
) COMMENT 'Authoritative PAN (Primary Account Number) registry for cardholders. Stores the tokenized PAN reference (never the raw PAN in clear text per PCI DSS), BIN (Bank Identification Number), IIN (Issuer Identification Number), card scheme (Visa, Mastercard, Amex, Discover), PAN type (FPAN physical, DPAN device token), PAN status (active, blocked, expired, replaced), expiry date, and the issuing bank reference. This is the SSOT for PAN-to-cardholder linkage and supports BIN-level routing and interchange qualification.';
CREATE OR REPLACE TABLE `${catalog}`.`cardholder`.`cardholder_account` (
    `cardholder_account_id` BIGINT COMMENT 'Unique surrogate key for the cardholder account record.',
    `a2a_product_id` BIGINT COMMENT 'Foreign key linking to product.a2a_product. Business justification: A cardholder account enabled for A2A bank transfers is governed by an a2a_product defining settlement windows, ISO 20022 version, supported rails, and regulatory reporting requirements. Operations and',
    `accounting_period_id` BIGINT COMMENT 'Foreign key linking to ledger.accounting_period. Business justification: Card billing statement generation and payment due date tracking require tying each cardholder account to its current accounting period. Enables period-close AR aging, minimum payment calculations, and',
    `agreement_id` BIGINT COMMENT 'Foreign key linking to partner.agreement. Business justification: Cardholder accounts are governed by a specific partner agreement defining MDR rates, fee structures, revenue share, and compliance requirements. Linking accounts to agreements enables accurate revenue',
    `bin_sponsorship_id` BIGINT COMMENT 'Foreign key linking to partner.bin_sponsorship. Business justification: Each cardholder account is issued under a specific BIN sponsorship arrangement governing card scheme, issuing bank, and compliance framework. BIN sponsorship attribution on accounts is required for po',
    `bnpl_plan_id` BIGINT COMMENT 'Foreign key linking to product.bnpl_plan. Business justification: A cardholder account enrolled in BNPL is governed by a specific bnpl_plan defining installment count, interest rate, late fees, and credit limits. Collections and product teams need this link for deli',
    `card_program_id` BIGINT COMMENT 'Foreign key linking to product.card_program. Business justification: A cardholder account is issued under a specific card program governing BIN range, spend limits, fee structure, and compliance rules. Issuers and operations teams query which card program does this ac',
    `credit_limit_id` BIGINT COMMENT 'Foreign key linking to risk.credit_limit. Business justification: Cardholder account servicing, credit decisioning, and regulatory capital reporting require direct linkage to the governing credit_limit record. credit_limit and available_credit on cardholder_account ',
    `currency_pair_id` BIGINT COMMENT 'Foreign key linking to fx.currency_pair. Business justification: Cardholder accounts are denominated in a home currency; the currency_pair governs DCC eligibility and FX exposure attribution per account. FX operations teams use this link for exposure netting and DC',
    `ecosystem_partner_id` BIGINT COMMENT 'Foreign key linking to partner.ecosystem_partner. Business justification: Cardholder accounts are opened under a specific partners program (co-brand, BaaS, prepaid). Partner-level account portfolio reporting, revenue share calculations, and regulatory reporting all require',
    `funding_schedule_id` BIGINT COMMENT 'Foreign key linking to settlement.funding_schedule. Business justification: Prepaid and digital wallet cardholder_accounts are governed by a funding_schedule (direct deposit, top-up cadence). Account management operations and funding operations teams require this link to dete',
    `gl_account_id` BIGINT COMMENT 'Foreign key linking to ledger.gl_account. Business justification: Required for daily GL posting of each cardholder credit account balances to financial statements.',
    `legal_entity_id` BIGINT COMMENT 'Foreign key linking to ledger.legal_entity. Business justification: In multi-entity card programs, each cardholder account is issued under a specific legal entity. Required for IFRS 9 ECL impairment reporting, consumer credit regulatory filings, and tax reporting — a ',
    `multi_network_routing_id` BIGINT COMMENT 'Foreign key linking to network.multi_network_routing. Business justification: Debit cardholder accounts require a multi-network routing profile for Durbin Amendment compliance (US regulation mandating ≥2 unaffiliated networks). The routing profile governs least-cost routing and',
    `p2p_product_id` BIGINT COMMENT 'Foreign key linking to product.p2p_product. Business justification: A cardholder account enabled for P2P transfers is governed by a p2p_product defining transfer limits, KYC requirements, AML screening, and FX eligibility. Product and compliance teams need this link t',
    `pan_record_id` BIGINT COMMENT 'Foreign key linking to cardholder.pan_record. Business justification: A cardholder_account is the financial account tied to a specific payment card (PAN). cardholder_account currently stores dpan_token as a raw string and has a pan_linked boolean flag, but has no FK to ',
    `payment_product_id` BIGINT COMMENT 'Foreign key linking to product.payment_product. Business justification: Account statements, fee calculation, and regulatory reporting require linking each cardholder_account to its underlying payment_product (e.g., credit card product).',
    `policy_id` BIGINT COMMENT 'Foreign key linking to risk.risk_policy. Business justification: Cardholder accounts operate under specific risk policies governing transaction limits, credit behavior, and exposure caps. product_program_code on cardholder_account is insufficient for policy traceab',
    `cardholder_profile_id` BIGINT COMMENT 'Identifier of the cardholder (person) owning the account.',
    `product_pricing_plan_id` BIGINT COMMENT 'Foreign key linking to product.product_pricing_plan. Business justification: Each cardholder account is assigned a pricing plan determining fees, discount rates, and transaction charges. Billing and revenue teams use this to calculate account-level charges and produce fee reve',
    `program_id` BIGINT COMMENT 'Foreign key linking to interchange.program. Business justification: A cardholder account is enrolled in a specific interchange program (e.g., Visa Signature, MC World Elite) governing applicable interchange rates. This drives interchange qualification, billing, and re',
    `scheme_id` BIGINT COMMENT 'Foreign key linking to network.scheme. Business justification: Cardholder accounts are issued under a specific card scheme (Visa, Mastercard, Amex), governing interchange calculation, dispute routing, and scheme compliance reporting. card_scheme is a denormaliz',
    `virtual_account_product_id` BIGINT COMMENT 'Foreign key linking to product.virtual_account_product. Business justification: A cardholder account may be a virtual account issued under a virtual_account_product definition governing BIN range, spend limits, tokenization, and issuance fees. Issuance and product management team',
    `account_status` STRING COMMENT 'Current lifecycle status of the account.. Valid values are `active|delinquent|charged_off|closed|suspended`',
    `account_tier` STRING COMMENT 'Tier level of the account based on eligibility and benefits.. Valid values are `standard|gold|platinum|enterprise`',
    `account_type` STRING COMMENT 'Category of the financial account.. Valid values are `credit|debit|prepaid|bnpl`',
    `billing_cycle_day` STRING COMMENT 'Day of month when billing cycle starts (1-31).',
    `closure_date` DATE COMMENT 'Date when the account was closed, if applicable.',
    `created_timestamp` TIMESTAMP COMMENT 'Timestamp when the account record was created in the system.',
    `currency_conversion_flag` BOOLEAN COMMENT 'Indicates if the account supports multi-currency transactions.',
    `current_balance` DECIMAL(18,2) COMMENT 'Outstanding balance on the account.',
    `delinquency_status` STRING COMMENT 'Delinquency bucket based on days past due.. Valid values are `none|30_days|60_days|90_days|120_days|write_off`',
    `fraud_score` STRING COMMENT 'Current fraud risk score assigned to the account (0-100).',
    `interest_rate` DECIMAL(18,2) COMMENT 'Annual interest rate applied to the account (e.g., 0.1999 for 19.99%).',
    `is_overlimit` BOOLEAN COMMENT 'Flag indicating if the current balance exceeds the credit limit.',
    `is_suspended` BOOLEAN COMMENT 'Flag indicating if the account is currently suspended.',
    `kyc_status` STRING COMMENT 'Know Your Customer verification status for the account holder.. Valid values are `verified|pending|rejected`',
    `last_fraud_review_timestamp` TIMESTAMP COMMENT 'Timestamp of the most recent fraud risk review for the account.',
    `last_payment_amount` DECIMAL(18,2) COMMENT 'Amount of the most recent payment.',
    `last_payment_date` DATE COMMENT 'Date of the most recent payment applied to the account.',
    `last_status_change_timestamp` TIMESTAMP COMMENT 'Timestamp of the most recent status change event.',
    `minimum_payment_due` DECIMAL(18,2) COMMENT 'Minimum payment amount required for the next billing cycle.',
    `open_date` DATE COMMENT 'Date when the account was opened.',
    `pan_linked` BOOLEAN COMMENT 'Indicates whether a primary account number (PAN) is linked to this account.',
    `payment_due_amount` DECIMAL(18,2) COMMENT 'Total amount due by the payment due date.',
    `payment_due_date` DATE COMMENT 'Due date for the next payment.',
    `regulatory_reporting_flag` BOOLEAN COMMENT 'Indicates if the account is subject to special regulatory reporting (e.g., AML).',
    `reward_program_flag` BOOLEAN COMMENT 'Indicates if the account participates in a rewards program.',
    `sca_compliance_flag` BOOLEAN COMMENT 'Indicates if the account meets Strong Customer Authentication (SCA) requirements.',
    `source_system` STRING COMMENT 'Source system where the account record originated.. Valid values are `gateway|core|wallet|crm`',
    `updated_timestamp` TIMESTAMP COMMENT 'Timestamp of the last update to the account record.',
    CONSTRAINT pk_cardholder_account PRIMARY KEY(`cardholder_account_id`)
) COMMENT 'Financial account record owned by a cardholder on the platform. Represents the account-level construct (credit card account, prepaid account, debit account, BNPL account) that aggregates one or more payment instruments. Stores account type, credit limit, available credit, current balance, billing cycle day, statement currency, account open date, account status (active, delinquent, charged-off, closed), and product program reference. This is the financial account layer sitting between the cardholder identity and individual payment instruments.';
CREATE OR REPLACE TABLE `${catalog}`.`cardholder`.`segment` (
    `segment_id` BIGINT COMMENT 'Unique surrogate identifier for the cardholder segment record.',
    `cardholder_profile_id` BIGINT COMMENT 'Foreign key linking to cardholder.cardholder_profile. Business justification: Segmentation classification is assigned per profile; linking provides direct association for analytics and targeting.',
    `model_id` BIGINT COMMENT 'Identifier of the machine‑learning model used for ML‑assigned segments.',
    `regulatory_obligation_id` BIGINT COMMENT 'Foreign key linking to compliance.regulatory_obligation. Business justification: Customer segments are often defined by regulatory obligations (e.g., high-risk segments requiring EDD per FATF, PEP segments per AMLD5). Linking segment definitions to the regulatory_obligation that m',
    `risk_rule_id` BIGINT COMMENT 'Identifier of the rule set used for rule‑based assignment.',
    `assignment_method` STRING COMMENT 'Method used to assign the segment to a cardholder (rule‑based, machine‑learning, or manual).. Valid values are `rule_based|ml_assigned|manual`',
    `audience` STRING COMMENT 'Target audience type for the segment (consumer, business, or both).. Valid values are `consumer|business|both`',
    `created_timestamp` TIMESTAMP COMMENT 'Timestamp when the segment record was first created in the system.',
    `criteria_definition` STRING COMMENT 'Textual definition of the rules or model logic that determines segment membership.',
    `criteria_version` STRING COMMENT 'Version identifier of the segment criteria rule set.',
    `effective_end_date` DATE COMMENT 'Date when the segment definition expires or is superseded (null if open‑ended).',
    `effective_start_date` DATE COMMENT 'Date when the segment definition becomes active for assignments.',
    `is_default` BOOLEAN COMMENT 'Flag indicating whether this segment is the default fallback for cardholders without explicit assignment.',
    `last_review_timestamp` TIMESTAMP COMMENT 'Timestamp when the segment definition was last reviewed or updated by governance.',
    `last_used_timestamp` TIMESTAMP COMMENT 'Timestamp of the most recent cardholder assignment to this segment.',
    `priority` STRING COMMENT 'Numeric priority used when multiple segments could apply; lower numbers indicate higher precedence.',
    `region` STRING COMMENT 'Three‑letter ISO country code indicating the geographic region the segment applies to.. Valid values are `^[A-Z]{3}$`',
    `score` DECIMAL(18,2) COMMENT 'Numeric score (e.g., from ML model) representing the strength of fit for the segment.',
    `segment_code` STRING COMMENT 'Business identifier code for the segment, used in reporting and integration.. Valid values are `^[A-Z0-9]{3,10}$`',
    `segment_description` STRING COMMENT 'Detailed description of the segment purpose and criteria.',
    `segment_name` STRING COMMENT 'Human‑readable name of the segment.',
    `segment_status` STRING COMMENT 'Current lifecycle status of the segment definition.. Valid values are `active|inactive|pending|retired`',
    `segment_tier` STRING COMMENT 'Business tier level that defines pricing or eligibility (mass market, premium, etc.).. Valid values are `mass_market|premium|ultra_premium|smb|corporate`',
    `segment_type` STRING COMMENT 'Category of segmentation (e.g., spend tier, risk tier, loyalty tier, product tier).. Valid values are `spend|risk|loyalty|product`',
    `updated_by` STRING COMMENT 'User or system identifier that performed the latest update.',
    `updated_timestamp` TIMESTAMP COMMENT 'Timestamp of the most recent update to the segment record.',
    `created_by` STRING COMMENT 'User or system identifier that created the segment record.',
    CONSTRAINT pk_segment PRIMARY KEY(`segment_id`)
) COMMENT 'Segmentation classification assigned to a cardholder for product targeting, risk tiering, and pricing differentiation. Stores segment code, segment name, segment tier (mass market, premium, ultra-premium, SMB, corporate), assignment method (rule-based, ML-assigned, manual), effective date, expiry date, and the segment criteria version used. Supports product eligibility gating, MDR/MSF pricing tiers, and personalized offer targeting. A cardholder may have one active segment per segment dimension (spend tier, risk tier, loyalty tier).';
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ADD CONSTRAINT `fk_cardholder_pan_record_cardholder_profile_id` FOREIGN KEY (`cardholder_profile_id`) REFERENCES `${catalog}`.`cardholder`.`cardholder_profile`(`cardholder_profile_id`);
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ADD CONSTRAINT `fk_cardholder_cardholder_account_pan_record_id` FOREIGN KEY (`pan_record_id`) REFERENCES `${catalog}`.`cardholder`.`pan_record`(`pan_record_id`);
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ADD CONSTRAINT `fk_cardholder_cardholder_account_cardholder_profile_id` FOREIGN KEY (`cardholder_profile_id`) REFERENCES `${catalog}`.`cardholder`.`cardholder_profile`(`cardholder_profile_id`);
ALTER TABLE `${catalog}`.`cardholder`.`segment` ADD CONSTRAINT `fk_cardholder_segment_cardholder_profile_id` FOREIGN KEY (`cardholder_profile_id`) REFERENCES `${catalog}`.`cardholder`.`cardholder_profile`(`cardholder_profile_id`);
ALTER SCHEMA `${catalog}`.`cardholder` SET TAGS ('dbx_division' = 'business');
ALTER SCHEMA `${catalog}`.`cardholder` SET TAGS ('dbx_domain' = 'cardholder');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` SET TAGS ('dbx_data_type' = 'master_data');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` SET TAGS ('dbx_subdomain' = 'identity_management');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Profile ID');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `account_holder_id` SET TAGS ('dbx_business_glossary_term' = 'Account Holder Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `cost_center_id` SET TAGS ('dbx_business_glossary_term' = 'Cost Center Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `dcc_config_id` SET TAGS ('dbx_business_glossary_term' = 'Dcc Config Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `ecosystem_partner_id` SET TAGS ('dbx_business_glossary_term' = 'Primary Partner Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `fx_fee_schedule_id` SET TAGS ('dbx_business_glossary_term' = 'Fx Fee Schedule Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `participant_id` SET TAGS ('dbx_business_glossary_term' = 'Issuing Participant Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `jurisdiction_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Jurisdiction Profile Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `legal_entity_id` SET TAGS ('dbx_business_glossary_term' = 'Legal Entity Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `scheme_id` SET TAGS ('dbx_business_glossary_term' = 'Preferred Scheme Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `rate_margin_config_id` SET TAGS ('dbx_business_glossary_term' = 'Rate Margin Config Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `account_lock_flag` SET TAGS ('dbx_business_glossary_term' = 'Account Lock Flag (ACCOUNT_LOCKED)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `address_line1` SET TAGS ('dbx_business_glossary_term' = 'Address Line 1 (ADDRESS_LINE1)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `address_line1` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `address_line1` SET TAGS ('dbx_pii_address' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `address_line2` SET TAGS ('dbx_business_glossary_term' = 'Address Line 2 (ADDRESS_LINE2)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `address_line2` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `address_line2` SET TAGS ('dbx_pii_address' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `address_verified` SET TAGS ('dbx_business_glossary_term' = 'Address Verified Flag (ADDRESS_VERIFIED)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `address_verified` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `address_verified` SET TAGS ('dbx_pii_address' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `cardholder_type` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Type (CARDHOLDER_TYPE)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `cardholder_type` SET TAGS ('dbx_value_regex' = 'consumer|business|merchant|partner');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `completeness_score` SET TAGS ('dbx_business_glossary_term' = 'Profile Completeness Score (PROFILE_COMPLETENESS)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `consent_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Consent Timestamp (CONSENT_AT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `created_by_system` SET TAGS ('dbx_business_glossary_term' = 'Created By System (CREATED_BY)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `data_retention_opt_out` SET TAGS ('dbx_business_glossary_term' = 'Data Retention Opt‑Out Flag (RETENTION_OPT_OUT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `dpan_token` SET TAGS ('dbx_business_glossary_term' = 'Device Primary Account Number Token (DPAN)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `dpan_token` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `dpan_token` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `email_verified` SET TAGS ('dbx_business_glossary_term' = 'Email Verified Flag (EMAIL_VERIFIED)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `email_verified` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `email_verified` SET TAGS ('dbx_pii_email' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `external_customer_code` SET TAGS ('dbx_business_glossary_term' = 'External Customer Identifier (EXTERNAL_CUST_ID)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `fraud_risk_score` SET TAGS ('dbx_business_glossary_term' = 'Fraud Risk Score (FRAUD_RISK_SCORE)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `gender` SET TAGS ('dbx_business_glossary_term' = 'Gender (GENDER)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `gender` SET TAGS ('dbx_value_regex' = 'male|female|non_binary|unspecified|prefer_not_to_say|other');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `gender` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `gender` SET TAGS ('dbx_pii' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `is_test_account` SET TAGS ('dbx_business_glossary_term' = 'Test Account Indicator (IS_TEST_ACCOUNT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `kyc_verification_status` SET TAGS ('dbx_business_glossary_term' = 'KYC Verification Status (KYC_STATUS)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `kyc_verification_status` SET TAGS ('dbx_value_regex' = 'verified|unverified|pending|failed');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `last_modified_by_system` SET TAGS ('dbx_business_glossary_term' = 'Last Modified By System (MODIFIED_BY)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `lifecycle_status` SET TAGS ('dbx_business_glossary_term' = 'Lifecycle Status (LIFECYCLE_STATUS)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `lifecycle_status` SET TAGS ('dbx_value_regex' = 'active|inactive|suspended|closed|pending|deceased');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `marketing_consent_email` SET TAGS ('dbx_business_glossary_term' = 'Marketing Consent Email (MARKETING_EMAIL_CONSENT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `marketing_consent_email` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `marketing_consent_email` SET TAGS ('dbx_pii_email' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `marketing_consent_sms` SET TAGS ('dbx_business_glossary_term' = 'Marketing Consent SMS (MARKETING_SMS_CONSENT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `pan_linked` SET TAGS ('dbx_business_glossary_term' = 'PAN Linked Indicator (PAN_LINKED)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `pan_linked` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `pan_linked` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `preferred_communication_channel` SET TAGS ('dbx_business_glossary_term' = 'Preferred Communication Channel (PREF_COMM_CHANNEL)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `preferred_communication_channel` SET TAGS ('dbx_value_regex' = 'email|sms|push|phone|mail');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `preferred_language` SET TAGS ('dbx_business_glossary_term' = 'Preferred Language (PREFERRED_LANGUAGE)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `preferred_language` SET TAGS ('dbx_value_regex' = 'en|es|fr|de|zh|ja');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `primary_email` SET TAGS ('dbx_business_glossary_term' = 'Primary Email Address (EMAIL)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `primary_email` SET TAGS ('dbx_value_regex' = '^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+.[a-zA-Z]{2,}$');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `primary_email` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `primary_email` SET TAGS ('dbx_pii_email' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `primary_phone` SET TAGS ('dbx_business_glossary_term' = 'Primary Phone Number (PHONE)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `primary_phone` SET TAGS ('dbx_value_regex' = '^+?[0-9]{7,15}$');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `primary_phone` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `primary_phone` SET TAGS ('dbx_pii_phone' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `record_audit_created` SET TAGS ('dbx_business_glossary_term' = 'Record Creation Timestamp (CREATED_AT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `record_audit_updated` SET TAGS ('dbx_business_glossary_term' = 'Record Last Updated Timestamp (UPDATED_AT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `right_to_erasure_requested` SET TAGS ('dbx_business_glossary_term' = 'Right to Erasure Requested Flag (ERASURE_REQUESTED)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `risk_level` SET TAGS ('dbx_business_glossary_term' = 'Risk Level (RISK_LEVEL)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `risk_level` SET TAGS ('dbx_value_regex' = 'low|medium|high|critical');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `sca_compliance_status` SET TAGS ('dbx_business_glossary_term' = 'Strong Customer Authentication Compliance Status (SCA_STATUS)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `sca_compliance_status` SET TAGS ('dbx_value_regex' = 'compliant|non_compliant|pending|not_applicable');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `source_system` SET TAGS ('dbx_business_glossary_term' = 'Source System (SOURCE_SYSTEM)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `source_system` SET TAGS ('dbx_value_regex' = 'gateway|crm|wallet|risk');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `time_zone` SET TAGS ('dbx_business_glossary_term' = 'Time Zone (TIME_ZONE)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `time_zone` SET TAGS ('dbx_value_regex' = 'UTC|EST|CST|PST|GMT|CET');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `total_failed_auth_attempts` SET TAGS ('dbx_business_glossary_term' = 'Total Failed Authentication Attempts (FAILED_AUTH_COUNT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_profile` ALTER COLUMN `version` SET TAGS ('dbx_business_glossary_term' = 'Profile Version Number (PROFILE_VERSION)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` SET TAGS ('dbx_data_type' = 'master_data');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` SET TAGS ('dbx_subdomain' = 'identity_management');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `pan_record_id` SET TAGS ('dbx_business_glossary_term' = 'PAN Record ID');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `bin_sponsorship_id` SET TAGS ('dbx_business_glossary_term' = 'Bin Sponsorship Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `card_program_id` SET TAGS ('dbx_business_glossary_term' = 'Card Program Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `currency_pair_id` SET TAGS ('dbx_business_glossary_term' = 'Currency Pair Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `ecosystem_partner_id` SET TAGS ('dbx_business_glossary_term' = 'Ecosystem Partner Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `irf_rate_category_id` SET TAGS ('dbx_business_glossary_term' = 'Irf Rate Category Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `participant_id` SET TAGS ('dbx_business_glossary_term' = 'Issuing Participant Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Identifier');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `scheme_id` SET TAGS ('dbx_business_glossary_term' = 'Scheme Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `aml_screening_status` SET TAGS ('dbx_business_glossary_term' = 'AML Screening Status');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `aml_screening_status` SET TAGS ('dbx_value_regex' = 'clear|match|pending');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `bin` SET TAGS ('dbx_business_glossary_term' = 'Bank Identification Number (BIN)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `bin` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `bin` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `compliance_status` SET TAGS ('dbx_business_glossary_term' = 'PCI Compliance Status');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `compliance_status` SET TAGS ('dbx_value_regex' = 'pci_compliant|non_compliant');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `currency_code` SET TAGS ('dbx_business_glossary_term' = 'Currency Code (ISO 4217)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `expiry_date` SET TAGS ('dbx_business_glossary_term' = 'PAN Expiry Date');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `fraud_flag` SET TAGS ('dbx_business_glossary_term' = 'Fraud Flag');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `iin` SET TAGS ('dbx_business_glossary_term' = 'Issuer Identification Number (IIN)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `iin` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `iin` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `is_primary` SET TAGS ('dbx_business_glossary_term' = 'Primary PAN Indicator');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `is_sca_compliant` SET TAGS ('dbx_business_glossary_term' = 'SCA Compliance Flag');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `kyc_status` SET TAGS ('dbx_business_glossary_term' = 'KYC Status');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `kyc_status` SET TAGS ('dbx_value_regex' = 'verified|unverified|pending');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `last_four` SET TAGS ('dbx_business_glossary_term' = 'PAN Last Four Digits');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `last_four` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `last_four` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `last_used_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Last Used Timestamp');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `masked_pan` SET TAGS ('dbx_business_glossary_term' = 'Masked PAN');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `masked_pan` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `masked_pan` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `pan_format` SET TAGS ('dbx_business_glossary_term' = 'PAN Format');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `pan_format` SET TAGS ('dbx_value_regex' = 'numeric|alphanumeric');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `pan_length` SET TAGS ('dbx_business_glossary_term' = 'PAN Length');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `pan_status` SET TAGS ('dbx_business_glossary_term' = 'PAN Status');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `pan_status` SET TAGS ('dbx_value_regex' = 'active|blocked|expired|replaced|pending');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `pan_token` SET TAGS ('dbx_business_glossary_term' = 'PAN Token (Tokenized Primary Account Number)');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `pan_token` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `pan_token` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `pan_type` SET TAGS ('dbx_business_glossary_term' = 'PAN Type');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `pan_type` SET TAGS ('dbx_value_regex' = 'fpan|dpan');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `record_audit_created` SET TAGS ('dbx_business_glossary_term' = 'Record Creation Timestamp');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `record_audit_updated` SET TAGS ('dbx_business_glossary_term' = 'Record Update Timestamp');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `risk_score` SET TAGS ('dbx_business_glossary_term' = 'PAN Risk Score');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `token_expiry_date` SET TAGS ('dbx_business_glossary_term' = 'Token Expiry Date');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `token_service_provider` SET TAGS ('dbx_business_glossary_term' = 'Token Service Provider');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `token_service_provider` SET TAGS ('dbx_value_regex' = 'tsp_a|tsp_b|tsp_c|internal|other');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `tokenization_method` SET TAGS ('dbx_business_glossary_term' = 'Tokenization Method');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `tokenization_method` SET TAGS ('dbx_value_regex' = 'tsp|hce|dpan|other');
ALTER TABLE `${catalog}`.`cardholder`.`pan_record` ALTER COLUMN `usage_count` SET TAGS ('dbx_business_glossary_term' = 'PAN Usage Count');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` SET TAGS ('dbx_data_type' = 'master_data');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` SET TAGS ('dbx_subdomain' = 'account_operations');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `cardholder_account_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Account ID');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `a2a_product_id` SET TAGS ('dbx_business_glossary_term' = 'A2A Product Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `accounting_period_id` SET TAGS ('dbx_business_glossary_term' = 'Accounting Period Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `agreement_id` SET TAGS ('dbx_business_glossary_term' = 'Agreement Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `bin_sponsorship_id` SET TAGS ('dbx_business_glossary_term' = 'Bin Sponsorship Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `bnpl_plan_id` SET TAGS ('dbx_business_glossary_term' = 'Bnpl Plan Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `card_program_id` SET TAGS ('dbx_business_glossary_term' = 'Card Program Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `credit_limit_id` SET TAGS ('dbx_business_glossary_term' = 'Credit Limit Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `currency_pair_id` SET TAGS ('dbx_business_glossary_term' = 'Currency Pair Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `ecosystem_partner_id` SET TAGS ('dbx_business_glossary_term' = 'Ecosystem Partner Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `funding_schedule_id` SET TAGS ('dbx_business_glossary_term' = 'Funding Schedule Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `gl_account_id` SET TAGS ('dbx_business_glossary_term' = 'Gl Account Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `legal_entity_id` SET TAGS ('dbx_business_glossary_term' = 'Legal Entity Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `multi_network_routing_id` SET TAGS ('dbx_business_glossary_term' = 'Multi Network Routing Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `p2p_product_id` SET TAGS ('dbx_business_glossary_term' = 'P2P Product Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `pan_record_id` SET TAGS ('dbx_business_glossary_term' = 'Pan Record Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `payment_product_id` SET TAGS ('dbx_business_glossary_term' = 'Payment Product Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `policy_id` SET TAGS ('dbx_business_glossary_term' = 'Risk Policy Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder ID');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `product_pricing_plan_id` SET TAGS ('dbx_business_glossary_term' = 'Product Pricing Plan Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `program_id` SET TAGS ('dbx_business_glossary_term' = 'Program Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `scheme_id` SET TAGS ('dbx_business_glossary_term' = 'Scheme Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `virtual_account_product_id` SET TAGS ('dbx_business_glossary_term' = 'Virtual Account Product Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `account_status` SET TAGS ('dbx_business_glossary_term' = 'Account Status (ACC_STATUS)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `account_status` SET TAGS ('dbx_value_regex' = 'active|delinquent|charged_off|closed|suspended');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `account_tier` SET TAGS ('dbx_business_glossary_term' = 'Account Tier (ACC_TIER)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `account_tier` SET TAGS ('dbx_value_regex' = 'standard|gold|platinum|enterprise');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `account_type` SET TAGS ('dbx_business_glossary_term' = 'Account Type (ACC_TYPE)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `account_type` SET TAGS ('dbx_value_regex' = 'credit|debit|prepaid|bnpl');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `billing_cycle_day` SET TAGS ('dbx_business_glossary_term' = 'Billing Cycle Day (BILL_DAY)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `closure_date` SET TAGS ('dbx_business_glossary_term' = 'Account Closure Date (CLOSE_DT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `created_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Creation Timestamp (CREATED_TS)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `currency_conversion_flag` SET TAGS ('dbx_business_glossary_term' = 'Currency Conversion Support Flag (CUR_CONV_FLG)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `current_balance` SET TAGS ('dbx_business_glossary_term' = 'Current Balance (CUR_BAL)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `current_balance` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `current_balance` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `delinquency_status` SET TAGS ('dbx_business_glossary_term' = 'Delinquency Status (DLQ_STATUS)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `delinquency_status` SET TAGS ('dbx_value_regex' = 'none|30_days|60_days|90_days|120_days|write_off');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `fraud_score` SET TAGS ('dbx_business_glossary_term' = 'Fraud Score (FRAUD_SCORE)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `interest_rate` SET TAGS ('dbx_business_glossary_term' = 'Interest Rate (INT_RATE)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `is_overlimit` SET TAGS ('dbx_business_glossary_term' = 'Overlimit Flag (OVERLIMIT_FLG)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `is_suspended` SET TAGS ('dbx_business_glossary_term' = 'Account Suspension Flag (SUSP_FLG)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `kyc_status` SET TAGS ('dbx_business_glossary_term' = 'KYC Verification Status (KYC_STATUS)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `kyc_status` SET TAGS ('dbx_value_regex' = 'verified|pending|rejected');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `last_fraud_review_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Last Fraud Review Timestamp (FRAUD_REVIEW_TS)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `last_payment_amount` SET TAGS ('dbx_business_glossary_term' = 'Last Payment Amount (LAST_PMT_AMT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `last_payment_amount` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `last_payment_amount` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `last_payment_date` SET TAGS ('dbx_business_glossary_term' = 'Last Payment Date (LAST_PMT_DT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `last_status_change_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Last Status Change Timestamp (STATUS_CHG_TS)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `minimum_payment_due` SET TAGS ('dbx_business_glossary_term' = 'Minimum Payment Due (MIN_PMT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `open_date` SET TAGS ('dbx_business_glossary_term' = 'Account Open Date (OPEN_DT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `pan_linked` SET TAGS ('dbx_business_glossary_term' = 'PAN Linked Flag (PAN_LINKED)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `payment_due_amount` SET TAGS ('dbx_business_glossary_term' = 'Payment Due Amount (PMT_DUE_AMT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `payment_due_date` SET TAGS ('dbx_business_glossary_term' = 'Payment Due Date (PMT_DUE_DT)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `regulatory_reporting_flag` SET TAGS ('dbx_business_glossary_term' = 'Regulatory Reporting Flag (REG_REPORT_FLG)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `reward_program_flag` SET TAGS ('dbx_business_glossary_term' = 'Reward Program Participation Flag (REWARD_FLG)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `sca_compliance_flag` SET TAGS ('dbx_business_glossary_term' = 'SCA Compliance Flag (SCA_FLG)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `source_system` SET TAGS ('dbx_business_glossary_term' = 'Source System (SRC_SYS)');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `source_system` SET TAGS ('dbx_value_regex' = 'gateway|core|wallet|crm');
ALTER TABLE `${catalog}`.`cardholder`.`cardholder_account` ALTER COLUMN `updated_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Update Timestamp (UPDATED_TS)');
ALTER TABLE `${catalog}`.`cardholder`.`segment` SET TAGS ('dbx_data_type' = 'master_data');
ALTER TABLE `${catalog}`.`cardholder`.`segment` SET TAGS ('dbx_subdomain' = 'identity_management');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `segment_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Segment ID');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Profile Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `model_id` SET TAGS ('dbx_business_glossary_term' = 'Segment ML Model ID');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `regulatory_obligation_id` SET TAGS ('dbx_business_glossary_term' = 'Regulatory Obligation Id (Foreign Key)');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `risk_rule_id` SET TAGS ('dbx_business_glossary_term' = 'Segment Rule ID');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `assignment_method` SET TAGS ('dbx_business_glossary_term' = 'Assignment Method');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `assignment_method` SET TAGS ('dbx_value_regex' = 'rule_based|ml_assigned|manual');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `audience` SET TAGS ('dbx_business_glossary_term' = 'Segment Audience');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `audience` SET TAGS ('dbx_value_regex' = 'consumer|business|both');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `created_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Created Timestamp');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `criteria_definition` SET TAGS ('dbx_business_glossary_term' = 'Criteria Definition');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `criteria_version` SET TAGS ('dbx_business_glossary_term' = 'Criteria Version');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `effective_end_date` SET TAGS ('dbx_business_glossary_term' = 'Effective End Date');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `effective_start_date` SET TAGS ('dbx_business_glossary_term' = 'Effective Start Date');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `is_default` SET TAGS ('dbx_business_glossary_term' = 'Is Default Segment');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `last_review_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Segment Last Review Timestamp');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `last_used_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Segment Last Used Timestamp');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `priority` SET TAGS ('dbx_business_glossary_term' = 'Segment Priority');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `region` SET TAGS ('dbx_business_glossary_term' = 'Segment Region');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `region` SET TAGS ('dbx_value_regex' = '^[A-Z]{3}$');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `score` SET TAGS ('dbx_business_glossary_term' = 'Segment Score');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `segment_code` SET TAGS ('dbx_business_glossary_term' = 'Segment Code');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `segment_code` SET TAGS ('dbx_value_regex' = '^[A-Z0-9]{3,10}$');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `segment_description` SET TAGS ('dbx_business_glossary_term' = 'Segment Description');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `segment_name` SET TAGS ('dbx_business_glossary_term' = 'Segment Name');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `segment_status` SET TAGS ('dbx_business_glossary_term' = 'Segment Status');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `segment_status` SET TAGS ('dbx_value_regex' = 'active|inactive|pending|retired');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `segment_tier` SET TAGS ('dbx_business_glossary_term' = 'Segment Tier');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `segment_tier` SET TAGS ('dbx_value_regex' = 'mass_market|premium|ultra_premium|smb|corporate');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `segment_type` SET TAGS ('dbx_business_glossary_term' = 'Segment Type');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `segment_type` SET TAGS ('dbx_value_regex' = 'spend|risk|loyalty|product');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `updated_by` SET TAGS ('dbx_business_glossary_term' = 'Updated By');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `updated_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Updated Timestamp');
ALTER TABLE `${catalog}`.`cardholder`.`segment` ALTER COLUMN `created_by` SET TAGS ('dbx_business_glossary_term' = 'Created By');
