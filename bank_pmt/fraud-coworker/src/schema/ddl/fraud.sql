-- Vendored from databricks-industry-solutions/databricks-industry-data-models@data-models/payments_fintech/v1/mvm/schemas at the SHA in UPSTREAM.json. Only the catalog is rewritten.
CREATE DATABASE IF NOT EXISTS `${catalog}`.`fraud` COMMENT 'Operational domain for real-time fraud detection, case management, and prevention. Owns fraud scoring rule configurations, velocity controls, device fingerprint records, 3DS authentication outcomes, SCA challenge results, blocklists, and fraud case lifecycle tracking from detection through remediation.';
CREATE OR REPLACE TABLE `${catalog}`.`fraud`.`fraud_case` (
    `fraud_case_id` BIGINT COMMENT 'Unique system-generated identifier for the fraud case record.',
    `application_id` BIGINT COMMENT 'Foreign key linking to merchant.application. Business justification: Application fraud (synthetic merchant identity, falsified onboarding documents) is a distinct fraud case type opened before a merchant_id exists. Acquirers and PayFacs must link fraud cases to the ori',
    `authorization_id` BIGINT COMMENT 'Foreign key linking to transaction.authorization. Business justification: Fraud cases opened at authorization time require direct reference to the triggering authorization record. Fraud investigation and chargeback workflows depend on auth code, AVS/CVV results, and issuer ',
    `bnpl_plan_id` BIGINT COMMENT 'Foreign key linking to product.bnpl_plan. Business justification: Fraud cases on BNPL transactions require direct plan linkage for credit risk assessment, installment fraud pattern detection, early default analysis, and regulatory reporting on consumer credit fraud ',
    `cost_center_id` BIGINT COMMENT 'Foreign key linking to ledger.cost_center. Business justification: Internal cost allocation of fraud investigation resources is tracked via cost centers for budgeting and performance reporting.',
    `currency_pair_id` BIGINT COMMENT 'Foreign key linking to fx.currency_pair. Business justification: Cross-border fraud cases must track the currency pair involved for regulatory reporting, fraud pattern analysis by corridor, and AML screening requirements specific to high-risk currency pairs.',
    `device_fingerprint_id` BIGINT COMMENT 'Identifier of the device fingerprint record linked to the event.',
    `ecosystem_partner_id` BIGINT COMMENT 'Foreign key linking to partner.ecosystem_partner. Business justification: Partner Fraud Risk Dashboard aggregates fraud cases per acquiring partner; linking case to ecosystem_partner enables required reporting.',
    `fraud_rule_id` BIGINT COMMENT 'Identifier of the rule or model that generated the alert.',
    `legal_entity_id` BIGINT COMMENT 'Foreign key linking to ledger.legal_entity. Business justification: Regulatory filing and jurisdictional reporting of fraud cases require linking each case to the responsible legal entity.',
    `location_id` BIGINT COMMENT 'Foreign key linking to merchant.merchant_location. Business justification: Card scheme fraud reporting (Visa/MC) requires location-level fraud attribution to identify compromised POS terminals or specific store locations. Fraud investigators need to pinpoint which merchant_l',
    `mdr_config_id` BIGINT COMMENT 'Foreign key linking to interchange.mdr_config. Business justification: Acquirers track fraud exposure by MDR configuration to adjust risk-based pricing and negotiate merchant discount rates. Fraud cases directly impact pricing exceptions and contract renewals for high-ri',
    `merchant_id` BIGINT COMMENT 'Unique identifier of the merchant associated with the case.',
    `party_id` BIGINT COMMENT 'Foreign key linking to compliance.party. Business justification: Fraud cases involve specific parties (cardholders, merchants, counterparties) whose compliance profile (KYC, AML screening, sanctions status) is essential for investigation and regulatory reporting.',
    `payment_credential_id` BIGINT COMMENT 'Foreign key linking to cardholder.payment_credential. Business justification: Compromised credential fraud cases require linking directly to the specific payment credential (tokenized card, biometric) that was compromised. payment_instrument_token is a denormalized string repre',
    `payment_product_id` BIGINT COMMENT 'Foreign key linking to product.payment_product. Business justification: Required for regulatory fraud reporting and risk scoring that depend on the specific payment product (card, BNPL, A2A) used in the transaction.',
    `payment_txn_id` BIGINT COMMENT 'FK to transaction.payment_txn.payment_txn_id — MUST-HAVE: Enables linking a fraud case to its triggering transaction — essential for fraud investigation, loss calculation, and network reporting.',
    `rate_id` BIGINT COMMENT 'Foreign key linking to fx.rate. Business justification: Fraud cases on multi-currency transactions require the FX rate applied at transaction time for accurate loss calculation, chargeback amount validation, and regulatory reporting of cross-border fraud e',
    `request_id` BIGINT COMMENT 'Foreign key linking to gateway.gateway_request. Business justification: Investigation reports require linking each fraud case to the original gateway request that initiated the disputed transaction.',
    `risk_profile_id` BIGINT COMMENT 'Foreign key linking to risk.risk_profile. Business justification: Risk assessment reports require linking each fraud case to the partys risk profile to correlate fraud outcomes with risk scores.',
    `routing_decision_id` BIGINT COMMENT 'Foreign key linking to gateway.routing_decision. Business justification: Case reviews often examine the routing decision that selected the acquirer to understand risk exposure.',
    `scheme_id` BIGINT COMMENT 'Foreign key linking to network.scheme. Business justification: Regulatory loss and risk reporting are often aggregated by card scheme; associating each fraud case with its scheme enables accurate reporting.',
    `scheme_invoice_id` BIGINT COMMENT 'Foreign key linking to interchange.scheme_invoice. Business justification: Fraud chargebacks appear as adjustments on scheme invoices. Fraud teams reconcile cases against scheme billing for dispute resolution and to validate chargeback reimbursement fees—required for scheme ',
    `sub_merchant_id` BIGINT COMMENT 'Foreign key linking to merchant.sub_merchant. Business justification: Visa/MC PayFac rules require fraud monitoring and case attribution at the sub-merchant level, not just the parent merchant. PayFac acquirers must report sub-merchant fraud rates separately for complia',
    `transaction_id` BIGINT COMMENT 'Identifier of the transaction that triggered the fraud alert.',
    `type_id` BIGINT COMMENT 'Foreign key linking to fraud.fraud_type. Business justification: fraud_case needs a classification of the case type; linking to fraud_type provides hierarchy and risk weighting.',
    `watchlist_id` BIGINT COMMENT 'Foreign key linking to fraud.fraud_watchlist. Business justification: fraud_case may reference a watchlist entry that triggered the case; linking to fraud_watchlist enables traceability.',
    `aml_alert` BOOLEAN COMMENT 'Indicates whether the case triggered an AML screening alert.',
    `blocklist_hit` BOOLEAN COMMENT 'True if the entity matched an internal or external blocklist.',
    `case_number` STRING COMMENT 'Human‑readable case number used in investigations and reporting.',
    `case_status` STRING COMMENT 'Current lifecycle state of the fraud case.. Valid values are `open|investigating|escalated|closed|rejected|resolved`',
    `case_type` STRING COMMENT 'Category of fraud scenario prompting the case.. Valid values are `card_not_present|account_takeover|synthetic_identity|first_party|friendly_fraud|other`',
    `channel` STRING COMMENT 'Channel through which the suspicious transaction originated.. Valid values are `web|mobile|pos|api|atm|other`',
    `chargeback_amount` DECIMAL(18,2) COMMENT 'Monetary amount of the chargeback associated with the case.',
    `chargeback_currency` STRING COMMENT 'Currency of the chargeback amount.. Valid values are `^[A-Z]{3}$`',
    `closed_timestamp` TIMESTAMP COMMENT 'Timestamp when the case reached a terminal state (e.g., resolved, rejected).',
    `compliance_review_status` STRING COMMENT 'Status of the regulatory compliance review for the case.. Valid values are `pending|completed|exempt|rejected`',
    `created_timestamp` TIMESTAMP COMMENT 'When the fraud case record was first created in the system.',
    `detection_source` STRING COMMENT 'System or channel that initially flagged the suspicious activity.. Valid values are `real_time_scoring|rule_engine|ml_model|manual_review|external_alert|partner_feed`',
    `detection_timestamp` TIMESTAMP COMMENT 'Exact time the suspicious event was detected.',
    `escalation_reason` STRING COMMENT 'Free‑text description of why the case was escalated.',
    `exposure_amount` DECIMAL(18,2) COMMENT 'Estimated monetary loss if fraud is successful.',
    `fraud_category` STRING COMMENT 'High‑level fraud taxonomy for the case.. Valid values are `cnp|account_takeover|synthetic|first_party|friendly_fraud|other`',
    `investigation_end_timestamp` TIMESTAMP COMMENT 'When the investigation was concluded.',
    `investigation_start_timestamp` TIMESTAMP COMMENT 'When the formal investigation of the case began.',
    `is_blocked` BOOLEAN COMMENT 'Indicates whether the associated account or card was blocked pending investigation.',
    `is_chargeback_flagged` BOOLEAN COMMENT 'Indicates whether a chargeback was filed related to the case.',
    `is_escalated` BOOLEAN COMMENT 'True when the case has been escalated to senior investigators or external teams.',
    `is_fraudulent` BOOLEAN COMMENT 'True if the case was concluded as confirmed fraud.',
    `is_high_risk` BOOLEAN COMMENT 'Indicates whether the case is flagged as high risk for immediate action.',
    `notes` STRING COMMENT 'Analyst free‑form notes documenting investigation details.',
    `priority` STRING COMMENT 'Operational priority assigned to the case for handling.. Valid values are `low|medium|high|critical`',
    `recovery_amount` DECIMAL(18,2) COMMENT 'Monetary amount successfully recovered from fraudster or merchant.',
    `resolution_outcome` STRING COMMENT 'Final outcome after case investigation.. Valid values are `fraud_confirmed|fraud_dismissed|chargeback_won|chargeback_lost|pending_review|false_positive`',
    `risk_score` DECIMAL(18,2) COMMENT 'Numerical risk score generated by scoring models (0‑100).',
    `sar_filed` BOOLEAN COMMENT 'True if a Suspicious Activity Report was filed for this case.',
    `severity_level` STRING COMMENT 'Business‑defined severity rating indicating potential impact.. Valid values are `low|medium|high|critical|unknown`',
    `updated_timestamp` TIMESTAMP COMMENT 'Most recent time the case record was modified.',
    CONSTRAINT pk_fraud_case PRIMARY KEY(`fraud_case_id`)
) COMMENT 'Core operational record representing a fraud investigation lifecycle from initial detection through remediation. Tracks case type (card-not-present, account takeover, synthetic identity, first-party fraud, etc.), case status, assigned investigator, detection source, financial exposure, recovery amount, and resolution outcome. SSOT for fraud case management in the Fraud Detection and Prevention Platform.';
CREATE OR REPLACE TABLE `${catalog}`.`fraud`.`alert` (
    `alert_id` BIGINT COMMENT 'System-generated unique identifier for the fraud alert record.',
    `aml_screening_result_id` BIGINT COMMENT 'Foreign key linking to compliance.compliance_aml_screening_result. Business justification: Regulatory reporting requires attaching AML screening results to each fraud alert for audit trails and SAR/STR filing.',
    `authorization_id` BIGINT COMMENT 'Foreign key linking to transaction.authorization. Business justification: Fraud alerts are generated during authorization processing based on auth response codes, AVS/CVV results, and 3DS outcomes. Real-time fraud decisioning systems correlate alerts to specific authorizati',
    `billing_id` BIGINT COMMENT 'Foreign key linking to interchange.billing. Business justification: Fraud alerts trigger billing adjustments and chargeback processing. Fraud operations teams trace alerts to billing cycles for revenue impact analysis and dispute reconciliation—critical for acquirer P',
    `bnpl_plan_id` BIGINT COMMENT 'Foreign key linking to product.bnpl_plan. Business justification: Real-time fraud alerts on BNPL purchases need plan context for velocity checks against plan-specific limits, installment fraud pattern matching, and credit exposure monitoring during transaction autho',
    `cardholder_profile_id` BIGINT COMMENT 'Unique identifier of the cardholder (primary account holder).',
    `cross_border_payment_id` BIGINT COMMENT 'Foreign key linking to fx.cross_border_payment. Business justification: Real‑time fraud alerts for cross‑border payments need the payment ID to fetch transaction details for immediate response.',
    `device_fingerprint_id` BIGINT COMMENT 'Identifier of the device fingerprint record associated with the transaction.',
    `ecosystem_partner_id` BIGINT COMMENT 'Foreign key linking to partner.ecosystem_partner. Business justification: Regulatory and SLA alerts are sent to the partner owning the merchant; linking alerts to partner supports AML/Fraud notification workflow.',
    `endpoint_id` BIGINT COMMENT 'Foreign key linking to network.network_endpoint. Business justification: Forensic analysis of alerts needs the exact network endpoint that processed the transaction, supporting root‑cause investigations.',
    `fraud_rule_id` BIGINT COMMENT 'Identifier of the rule that triggered the alert, if rule‑based.',
    `location_id` BIGINT COMMENT 'Foreign key linking to merchant.merchant_location. Business justification: Real-time fraud monitoring systems generate alerts at the terminal/location level for geographic clustering analysis and hotspot detection. Fraud operations teams need location-level alert attribution',
    `merchant_id` BIGINT COMMENT 'Unique identifier of the merchant involved in the transaction.',
    `model_id` BIGINT COMMENT 'Identifier of the ML model that produced the fraud score, if applicable.',
    `party_id` BIGINT COMMENT 'Foreign key linking to compliance.party. Business justification: Fraud alerts are generated for specific parties whose compliance profile (risk tier, PEP status, sanctions screening) determines alert disposition and escalation requirements.',
    `payment_product_id` BIGINT COMMENT 'Foreign key linking to product.payment_product. Business justification: Alerts must reference the payment product to apply product‑specific risk thresholds and generate compliance reports.',
    `payment_txn_id` BIGINT COMMENT 'Foreign key linking to transaction.payment_txn. Business justification: Fraud alerts are generated on payment_txn records during payment processing. fraud_alert.transaction_id links to transaction.transaction but payment_txn carries channel, instrument, and processing-spe',
    `rate_id` BIGINT COMMENT 'Foreign key linking to fx.rate. Business justification: Fraud alerts on FX transactions need the applied rate to detect rate manipulation fraud, validate converted amounts against market rates, and trigger alerts on suspicious rate deviations.',
    `request_id` BIGINT COMMENT 'Foreign key linking to gateway.gateway_request. Business justification: Alert triage uses the exact gateway request payload to reproduce the event and assess fraud indicators.',
    `response_id` BIGINT COMMENT 'Foreign key linking to gateway.gateway_response. Business justification: Linking alerts to the gateway response enables auditors to see the response code and fraud flag that triggered the alert.',
    `risk_profile_id` BIGINT COMMENT 'Foreign key linking to risk.risk_profile. Business justification: Real-time fraud monitoring systems route alerts to analysts based on entity risk tier (VIP/high-risk get priority SLA). Alert decisioning (auto-block vs manual review) depends on risk profile threshol',
    `sanctions_check_id` BIGINT COMMENT 'Foreign key linking to compliance.sanctions_check. Business justification: Sanctions screening is executed as part of fraud alert processing; linking records the check result for regulatory filing.',
    `scheme_id` BIGINT COMMENT 'Foreign key linking to network.scheme. Business justification: Scheme-specific fraud alert reporting and scheme-mandated notification SLAs (e.g., Visa CAMS, Mastercard SAFE) require direct scheme linkage on fraud_alert. The existing `payment_network` plain-text c',
    `score_event_id` BIGINT COMMENT 'Foreign key linking to fraud.score_event. Business justification: A fraud alert is triggered by a fraud scoring evaluation (score_event). The alerts triggered_score and score_threshold are denormalized copies of data owned by score_event (fraud_score, score_band th',
    `transaction_id` BIGINT COMMENT 'Unique identifier of the transaction that triggered the alert.',
    `alert_type` STRING COMMENT 'Category of the alert indicating the source logic (rule, machine‑learning score, velocity control, etc.).. Valid values are `rule_violation|ml_score|velocity|custom`',
    `auth_response_code` STRING COMMENT 'ISO‑8583 response code returned by the issuer. [ENUM-REF-CANDIDATE: 00|05|12|13|14|15|30|41|43|51|54|55|57|58|62|63|65|75|76|77|78|79|80|81|82|83|84|85|86|87|88|89|90|91|92|93|94|95|96|97|98|99 — 42 candidates stripped; promote to reference product]',
    `channel` STRING COMMENT 'Digital or physical channel through which the transaction was initiated.. Valid values are `web|mobile|pos|atm`',
    `created_timestamp` TIMESTAMP COMMENT 'Timestamp when the alert record was first created in the data lake.',
    `decline_reason` STRING COMMENT 'Reason provided by the issuer for a declined transaction, if applicable.. Valid values are `insufficient_funds|card_stolen|invalid_cvv|exceeds_limit|suspected_fraud|other`',
    `event_timestamp` TIMESTAMP COMMENT 'Timestamp when the fraud alert was generated by the detection engine.',
    `fraud_alert_status` STRING COMMENT 'Current lifecycle state of the alert within the case management workflow.. Valid values are `open|reviewed|escalated|closed`',
    `geo_city` STRING COMMENT 'City name of the transaction source location, if available.',
    `geo_country` STRING COMMENT 'Three‑letter ISO country code of the transaction source.. Valid values are `^[A-Z]{3}$`',
    `ip_address` STRING COMMENT 'IP address from which the transaction originated.',
    `is_fraudulent` BOOLEAN COMMENT 'Flag indicating whether the transaction is confirmed as fraudulent after review.',
    `notes` STRING COMMENT 'Free‑form text notes added by analysts during investigation.',
    `payment_method` STRING COMMENT 'Instrument used for the transaction (e.g., card, bank transfer).. Valid values are `card|bank_transfer|wallet|crypto`',
    `remediation_action` STRING COMMENT 'Recommended action taken by the system or analyst in response to the alert.. Valid values are `block|monitor|investigate|none`',
    `rule_name` STRING COMMENT 'Human‑readable name of the rule that caused the alert.',
    `severity_level` STRING COMMENT 'Business‑defined severity indicating potential impact of the alert.. Valid values are `low|medium|high|critical`',
    `source_system` STRING COMMENT 'Name of the upstream system that emitted the alert (e.g., gateway, fraud_engine).',
    `transaction_amount` DECIMAL(18,2) COMMENT 'Monetary amount of the transaction in the transaction currency.',
    `transaction_timestamp` TIMESTAMP COMMENT 'Exact time the underlying transaction occurred.',
    `updated_timestamp` TIMESTAMP COMMENT 'Timestamp of the most recent update to the alert record.',
    CONSTRAINT pk_alert PRIMARY KEY(`alert_id`)
) COMMENT 'Real-time fraud alert generated by the fraud detection engine when a transaction or account activity breaches a scoring threshold or rule condition. Captures alert type, severity level, triggering rule or model identifier, alert status (open, reviewed, escalated, closed), and the associated transaction or account reference. Feeds the case management workflow.';
CREATE OR REPLACE TABLE `${catalog}`.`fraud`.`fraud_rule` (
    `fraud_rule_id` BIGINT COMMENT 'System-generated unique identifier for the fraud rule.',
    `bnpl_plan_id` BIGINT COMMENT 'Foreign key linking to product.bnpl_plan. Business justification: BNPL fraud rules (installment velocity limits, early default patterns, credit limit breach detection, application fraud rules) are plan-specific and require direct association for rule configuration a',
    `card_program_id` BIGINT COMMENT 'Foreign key linking to product.card_program. Business justification: Fraud rules are frequently card-program-specific (BIN-based rules, contactless fraud limits, digital wallet authentication requirements, EMV vs. magstripe rules) and require direct program linkage for',
    `currency_pair_id` BIGINT COMMENT 'Foreign key linking to fx.currency_pair. Business justification: FX‑specific fraud rules are defined per currency pair; the rule must reference the pair for correct applicability.',
    `ecosystem_partner_id` BIGINT COMMENT 'Foreign key linking to partner.ecosystem_partner. Business justification: Fraud rules are commonly partner-specific in payments fintech (e.g., different risk thresholds for Visa vs Mastercard processors, wallet providers like Apple Pay). Partner-specific fraud controls are ',
    `endpoint_id` BIGINT COMMENT 'Foreign key linking to network.endpoint. Business justification: Fraud rules are operationally scoped to specific network endpoints — stricter thresholds apply on high-risk or cross-border endpoints. Endpoint-specific fraud rule configuration is a named operational',
    `policy_id` BIGINT COMMENT 'Foreign key linking to risk.risk_policy. Business justification: Fraud rules enforce risk policy limits (max transaction amounts, velocity thresholds, exposure caps). Policy changes trigger rule recalibration. Audit and compliance require traceability from rule to ',
    `regulatory_obligation_id` BIGINT COMMENT 'Foreign key linking to compliance.regulatory_obligation. Business justification: Each fraud rule is derived from a specific regulatory obligation; linking enables compliance impact analysis and rule audits.',
    `scheme_id` BIGINT COMMENT 'Foreign key linking to network.scheme. Business justification: Payment schemes have distinct fraud rule sets; linking rules to scheme_id allows scheme‑specific rule activation and compliance reporting.',
    `txn_type_id` BIGINT COMMENT 'Foreign key linking to transaction.txn_type. Business justification: Fraud rules are scoped to transaction types in real fraud management systems — CNP rules differ from card-present rules, recurring transaction rules differ from one-time payment rules. Fraud rule conf',
    `action` STRING COMMENT 'Action taken when the rule condition evaluates to true.. Valid values are `decline|flag|challenge|review`',
    `condition_expression` STRING COMMENT 'Executable logical expression evaluated by the rule engine (e.g., DSL or SQL‑like syntax).',
    `created_timestamp` TIMESTAMP COMMENT 'Timestamp when the rule record was first created.',
    `effective_from` DATE COMMENT 'Date from which the rule becomes active in production.',
    `effective_until` DATE COMMENT 'Date after which the rule is no longer applied (null for open‑ended).',
    `fraud_rule_status` STRING COMMENT 'Current lifecycle status of the rule.. Valid values are `active|inactive|deprecated|pending`',
    `is_test_rule` BOOLEAN COMMENT 'Indicates whether the rule is deployed in a test environment only.',
    `max_decline_amount` DECIMAL(18,2) COMMENT 'Upper monetary limit for automatic decline actions.',
    `max_decline_currency` STRING COMMENT 'ISO 4217 currency code for the max decline amount.',
    `notes` STRING COMMENT 'Free‑form field for additional comments or operational guidance.',
    `priority` STRING COMMENT 'Numeric priority used to resolve conflicts when multiple rules match (lower = higher priority).',
    `risk_score_threshold` DECIMAL(18,2) COMMENT 'Minimum fraud risk score required for the rule to fire.',
    `rule_code` STRING COMMENT 'Business-friendly short code used to reference the rule in operational dashboards and logs.',
    `rule_description` STRING COMMENT 'Detailed description of the rules purpose, scope and business rationale.',
    `rule_name` STRING COMMENT 'Human‑readable name of the fraud detection rule.',
    `rule_type` STRING COMMENT 'Category of the rule defining its evaluation logic.. Valid values are `velocity|threshold|pattern|blocklist`',
    `severity` STRING COMMENT 'Business impact rating of the rule when triggered.. Valid values are `low|medium|high|critical`',
    `updated_timestamp` TIMESTAMP COMMENT 'Timestamp of the most recent modification to the rule.',
    `velocity_limit` STRING COMMENT 'Maximum number of transactions allowed within the velocity window.',
    `velocity_window_seconds` STRING COMMENT 'Time window over which transaction count is evaluated for velocity rules.',
    `version_number` STRING COMMENT 'Monotonically increasing version of the rule definition.',
    CONSTRAINT pk_fraud_rule PRIMARY KEY(`fraud_rule_id`)
) COMMENT 'Configuration record for a fraud detection rule deployed in the rule engine. Defines rule name, rule type (velocity, threshold, pattern, blocklist), condition logic expression, action (decline, flag, challenge, review), effective date range, channel applicability (POS, CNP, ATM, digital wallet), and rule owner. Supports versioned rule lifecycle management.';
CREATE OR REPLACE TABLE `${catalog}`.`fraud`.`rule_version` (
    `rule_version_id` BIGINT COMMENT 'System-generated unique identifier for each version of a fraud rule configuration.',
    `fraud_rule_id` BIGINT COMMENT 'Identifier of the parent fraud rule to which this version belongs.',
    `fx_fee_schedule_id` BIGINT COMMENT 'Foreign key linking to fx.fx_fee_schedule. Business justification: Certain fraud rule versions need to reference the applicable FX fee schedule for cost‑based risk calculations.',
    `rate_margin_config_id` BIGINT COMMENT 'Foreign key linking to fx.rate_margin_config. Business justification: Rule versions may depend on margin configuration parameters that affect FX pricing and fraud thresholds.',
    `action_parameters` STRING COMMENT 'Serialized parameters that define actions taken when the rule fires (e.g., block, challenge, alert).',
    `activation_timestamp` TIMESTAMP COMMENT 'Date‑time when the rule version became effective for evaluation.',
    `applies_to_payment_method` STRING COMMENT 'Payment instrument categories that the rule evaluates.. Valid values are `card|bank_transfer|wallet|crypto|other`',
    `applies_to_region` STRING COMMENT 'ISO 3166‑1 alpha‑3 country code indicating the geographic region where the rule is active.. Valid values are `^[A-Z]{3}$`',
    `applies_to_transaction_type` STRING COMMENT 'Transaction event types to which the rule is applied.. Valid values are `auth|capture|settlement|refund|chargeback`',
    `approved_by` STRING COMMENT 'Name or identifier of the analyst who approved this rule version.',
    `approved_timestamp` TIMESTAMP COMMENT 'Date‑time when the rule version received formal approval.',
    `compliance_requirements` STRING COMMENT 'Textual list of regulatory or internal compliance controls that this rule satisfies (e.g., PCI DSS, AML, PSD2).',
    `condition_logic` STRING COMMENT 'Serialized representation (e.g., JSON or DSL) of the rules conditional expressions.',
    `created_timestamp` TIMESTAMP COMMENT 'Date‑time when this rule version record was first created in the system.',
    `deactivation_timestamp` TIMESTAMP COMMENT 'Date‑time when the rule version was retired or superseded (nullable if still active).',
    `is_fallback_rule` BOOLEAN COMMENT 'Flag indicating whether this rule serves as a fallback when no other rule matches.',
    `last_modified_by` STRING COMMENT 'Identifier of the user or system that performed the most recent update.',
    `max_amount_per_day` DECIMAL(18,2) COMMENT 'Monetary ceiling for cumulative transaction amount in a day that, if exceeded, triggers the rule.',
    `max_transactions_per_minute` STRING COMMENT 'Velocity control limit for the number of transactions allowed per minute before the rule triggers.',
    `risk_score_threshold` DECIMAL(18,2) COMMENT 'Numeric threshold that the computed risk score must exceed to trigger the rule.',
    `rule_name` STRING COMMENT 'Human‑readable name of the fraud rule.',
    `rule_source` STRING COMMENT 'Origin of the rule definition (built in‑house, supplied by a partner, or mandated by regulation).. Valid values are `internal|partner|regulatory`',
    `rule_type` STRING COMMENT 'Category of the rule logic (e.g., velocity control, device fingerprint, 3‑DS outcome, behavioral analytics, machine‑learning model, or custom).. Valid values are `velocity|device_fingerprint|3ds_outcome|behavioral|ml_model|custom`',
    `rule_version_description` STRING COMMENT 'Detailed free‑text description of the rule purpose and scope.',
    `rule_version_status` STRING COMMENT 'Current lifecycle state of the rule version.. Valid values are `draft|active|inactive|retired|pending_approval`',
    `threshold_unit` STRING COMMENT 'Unit of measurement for the risk score threshold (points or percent).. Valid values are `points|percent`',
    `updated_timestamp` TIMESTAMP COMMENT 'Date‑time of the most recent modification to this rule version record.',
    `version_number` STRING COMMENT 'Sequential version number of the rule configuration.',
    CONSTRAINT pk_rule_version PRIMARY KEY(`rule_version_id`)
) COMMENT 'Versioned history of fraud rule configurations, capturing each published version of a fraud rule with its full condition logic, action parameters, activation timestamp, deactivation timestamp, and the analyst who approved the version. Enables audit trail and rollback capability for rule changes.';
CREATE OR REPLACE TABLE `${catalog}`.`fraud`.`score_event` (
    `score_event_id` BIGINT COMMENT 'Globally unique identifier for the fraud scoring event record.',
    `authorization_id` BIGINT COMMENT 'Foreign key linking to transaction.authorization. Business justification: Fraud scoring engines evaluate transactions at authorization time. score_event records the fraud score produced during authorization processing. Fraud analytics dashboards and model performance report',
    `bnpl_plan_id` BIGINT COMMENT 'Foreign key linking to product.bnpl_plan. Business justification: Fraud scoring for BNPL transactions requires plan context (credit limit, installment count, interest rate, repayment terms) for accurate risk assessment, credit exposure calculation, and early default',
    `cardholder_profile_id` BIGINT COMMENT 'Identifier of the cardholder (or account holder) involved in the transaction.',
    `device_fingerprint_id` BIGINT COMMENT 'Identifier of the device fingerprint record associated with the transaction.',
    `fraud_rule_id` BIGINT COMMENT 'Foreign key linking to fraud.fraud_rule. Business justification: A score event is evaluated against a specific fraud rule configuration. The rule_set_version string on score_event is a denormalized reference to the fraud_rule version. Adding fraud_rule_id creates a',
    `merchant_id` BIGINT COMMENT 'Identifier of the merchant associated with the transaction.',
    `model_id` BIGINT COMMENT 'Foreign key linking to risk.risk_model. Business justification: Fraud scoring uses a specific risk model; linking enables audit of model version per score event for compliance.',
    `payment_product_id` BIGINT COMMENT 'Foreign key linking to product.payment_product. Business justification: Score events need product context for analytics and to trigger product‑specific actions.',
    `payment_txn_id` BIGINT COMMENT 'Foreign key linking to transaction.payment_txn. Business justification: Fraud scoring engines score payment_txn records directly. score_event.transaction_id links to transaction.transaction but payment_txn is the atomic payment processing record. Fraud analytics and model',
    `rate_id` BIGINT COMMENT 'Foreign key linking to fx.fx_rate. Business justification: Fraud scoring models incorporate the FX rate at transaction time to assess risk of currency conversion anomalies.',
    `risk_profile_id` BIGINT COMMENT 'Foreign key linking to risk.risk_profile. Business justification: Scoring events evaluate specific entity risk profiles. Linking enables profile-level score history, trend analysis (score drift detection), model performance monitoring by risk tier, and regulatory mo',
    `transaction_id` BIGINT COMMENT 'Identifier of the transaction that triggered the fraud scoring.',
    `channel` STRING COMMENT 'Digital or physical channel through which the transaction originated.. Valid values are `web|mobile|pos|atm|api`',
    `compliance_status` STRING COMMENT 'Indicates whether the event complies with applicable regulatory requirements.. Valid values are `compliant|non_compliant|pending`',
    `decision` STRING COMMENT 'Actual decision taken by downstream systems after applying the recommended action.. Valid values are `approved|declined|reviewed|challenged`',
    `event_source` STRING COMMENT 'Subsystem that generated the fraud scoring event.. Valid values are `scoring_engine|rule_engine|ml_model`',
    `event_timestamp` TIMESTAMP COMMENT 'Exact date and time when the fraud scoring evaluation was performed.',
    `feature_set_hash` STRING COMMENT 'Hash of the input feature set used for the scoring run, enabling reproducibility.',
    `fraud_score` DECIMAL(18,2) COMMENT 'Numeric fraud risk score produced by the model (higher indicates greater risk).',
    `geo_country_code` STRING COMMENT 'Three‑letter ISO country code derived from the IP address.. Valid values are `^[A-Z]{3}$`',
    `ip_address` STRING COMMENT 'Source IP address of the transaction request.',
    `is_blocked` BOOLEAN COMMENT 'Indicates whether the transaction was automatically blocked by the system.',
    `is_high_risk` BOOLEAN COMMENT 'Indicates whether the transaction is classified as high risk.',
    `latency_ms` STRING COMMENT 'Time in milliseconds taken to compute the fraud score.',
    `model_version` STRING COMMENT 'Version string of the fraud scoring model.',
    `payment_method` STRING COMMENT 'Instrument used to fund the transaction.. Valid values are `card|bank_transfer|wallet|crypto|cash`',
    `reason_code` STRING COMMENT 'Code representing the primary reason for the fraud decision.',
    `recommended_action` STRING COMMENT 'Suggested operational action based on the fraud evaluation.. Valid values are `approve|decline|review|challenge`',
    `record_created_timestamp` TIMESTAMP COMMENT 'Timestamp when the fraud score event record was first persisted.',
    `record_updated_timestamp` TIMESTAMP COMMENT 'Timestamp of the most recent update to the fraud score event record.',
    `regulatory_report_flag` BOOLEAN COMMENT 'True if the event must be included in regulatory reporting feeds.',
    `score_band` STRING COMMENT 'Categorical band derived from the fraud score for operational handling.. Valid values are `low|medium|high|critical`',
    `transaction_amount` DECIMAL(18,2) COMMENT 'Monetary amount of the transaction being evaluated.',
    CONSTRAINT pk_score_event PRIMARY KEY(`score_event_id`)
) COMMENT 'Operational record of a fraud scoring evaluation performed on a transaction or account event. Captures the scoring model identifier, model version, input feature set hash, composite fraud score, score band (low, medium, high, critical), scoring latency in milliseconds, and the recommended action output. This is an OPERATIONAL event record — not an analytics aggregate — representing each real-time scoring invocation.';
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ADD CONSTRAINT `fk_fraud_fraud_case_fraud_rule_id` FOREIGN KEY (`fraud_rule_id`) REFERENCES `${catalog}`.`fraud`.`fraud_rule`(`fraud_rule_id`);
ALTER TABLE `${catalog}`.`fraud`.`alert` ADD CONSTRAINT `fk_fraud_alert_fraud_rule_id` FOREIGN KEY (`fraud_rule_id`) REFERENCES `${catalog}`.`fraud`.`fraud_rule`(`fraud_rule_id`);
ALTER TABLE `${catalog}`.`fraud`.`alert` ADD CONSTRAINT `fk_fraud_alert_score_event_id` FOREIGN KEY (`score_event_id`) REFERENCES `${catalog}`.`fraud`.`score_event`(`score_event_id`);
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ADD CONSTRAINT `fk_fraud_rule_version_fraud_rule_id` FOREIGN KEY (`fraud_rule_id`) REFERENCES `${catalog}`.`fraud`.`fraud_rule`(`fraud_rule_id`);
ALTER TABLE `${catalog}`.`fraud`.`score_event` ADD CONSTRAINT `fk_fraud_score_event_fraud_rule_id` FOREIGN KEY (`fraud_rule_id`) REFERENCES `${catalog}`.`fraud`.`fraud_rule`(`fraud_rule_id`);
ALTER SCHEMA `${catalog}`.`fraud` SET TAGS ('dbx_division' = 'operations');
ALTER SCHEMA `${catalog}`.`fraud` SET TAGS ('dbx_domain' = 'fraud');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` SET TAGS ('dbx_data_type' = 'master_data');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` SET TAGS ('dbx_subdomain' = 'case_management');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `fraud_case_id` SET TAGS ('dbx_business_glossary_term' = 'Fraud Case Identifier');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `application_id` SET TAGS ('dbx_business_glossary_term' = 'Application Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `authorization_id` SET TAGS ('dbx_business_glossary_term' = 'Authorization Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `bnpl_plan_id` SET TAGS ('dbx_business_glossary_term' = 'Bnpl Plan Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `cost_center_id` SET TAGS ('dbx_business_glossary_term' = 'Cost Center Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `currency_pair_id` SET TAGS ('dbx_business_glossary_term' = 'Currency Pair Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `device_fingerprint_id` SET TAGS ('dbx_business_glossary_term' = 'Device Fingerprint Identifier');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `device_fingerprint_id` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `device_fingerprint_id` SET TAGS ('dbx_pii_biometric' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `ecosystem_partner_id` SET TAGS ('dbx_business_glossary_term' = 'Ecosystem Partner Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `fraud_rule_id` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Identifier');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `legal_entity_id` SET TAGS ('dbx_business_glossary_term' = 'Legal Entity Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `location_id` SET TAGS ('dbx_business_glossary_term' = 'Merchant Location Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `mdr_config_id` SET TAGS ('dbx_business_glossary_term' = 'Mdr Config Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `merchant_id` SET TAGS ('dbx_business_glossary_term' = 'Merchant Identifier');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `party_id` SET TAGS ('dbx_business_glossary_term' = 'Party Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `payment_credential_id` SET TAGS ('dbx_business_glossary_term' = 'Payment Credential Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `payment_product_id` SET TAGS ('dbx_business_glossary_term' = 'Payment Product Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `rate_id` SET TAGS ('dbx_business_glossary_term' = 'Rate Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `request_id` SET TAGS ('dbx_business_glossary_term' = 'Gateway Request Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `risk_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Risk Profile Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `routing_decision_id` SET TAGS ('dbx_business_glossary_term' = 'Routing Decision Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `scheme_id` SET TAGS ('dbx_business_glossary_term' = 'Scheme Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `scheme_invoice_id` SET TAGS ('dbx_business_glossary_term' = 'Scheme Invoice Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `sub_merchant_id` SET TAGS ('dbx_business_glossary_term' = 'Sub Merchant Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `transaction_id` SET TAGS ('dbx_business_glossary_term' = 'Transaction Identifier');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `type_id` SET TAGS ('dbx_business_glossary_term' = 'Fraud Type Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `watchlist_id` SET TAGS ('dbx_business_glossary_term' = 'Watchlist Fraud Watchlist Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `aml_alert` SET TAGS ('dbx_business_glossary_term' = 'AML Alert Flag');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `blocklist_hit` SET TAGS ('dbx_business_glossary_term' = 'Blocklist Hit Flag');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `case_number` SET TAGS ('dbx_business_glossary_term' = 'Fraud Case Number');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `case_status` SET TAGS ('dbx_business_glossary_term' = 'Fraud Case Status');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `case_status` SET TAGS ('dbx_value_regex' = 'open|investigating|escalated|closed|rejected|resolved');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `case_type` SET TAGS ('dbx_business_glossary_term' = 'Fraud Case Type');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `case_type` SET TAGS ('dbx_value_regex' = 'card_not_present|account_takeover|synthetic_identity|first_party|friendly_fraud|other');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `channel` SET TAGS ('dbx_business_glossary_term' = 'Transaction Channel');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `channel` SET TAGS ('dbx_value_regex' = 'web|mobile|pos|api|atm|other');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `chargeback_amount` SET TAGS ('dbx_business_glossary_term' = 'Chargeback Amount');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `chargeback_amount` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `chargeback_amount` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `chargeback_currency` SET TAGS ('dbx_business_glossary_term' = 'Chargeback Currency Code');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `chargeback_currency` SET TAGS ('dbx_value_regex' = '^[A-Z]{3}$');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `closed_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Case Closure Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `compliance_review_status` SET TAGS ('dbx_business_glossary_term' = 'Compliance Review Status');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `compliance_review_status` SET TAGS ('dbx_value_regex' = 'pending|completed|exempt|rejected');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `created_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Case Creation Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `detection_source` SET TAGS ('dbx_business_glossary_term' = 'Fraud Detection Source');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `detection_source` SET TAGS ('dbx_value_regex' = 'real_time_scoring|rule_engine|ml_model|manual_review|external_alert|partner_feed');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `detection_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Detection Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `escalation_reason` SET TAGS ('dbx_business_glossary_term' = 'Escalation Reason');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `exposure_amount` SET TAGS ('dbx_business_glossary_term' = 'Potential Financial Exposure');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `exposure_amount` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `exposure_amount` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `fraud_category` SET TAGS ('dbx_business_glossary_term' = 'Fraud Category');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `fraud_category` SET TAGS ('dbx_value_regex' = 'cnp|account_takeover|synthetic|first_party|friendly_fraud|other');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `investigation_end_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Investigation End Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `investigation_start_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Investigation Start Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `is_blocked` SET TAGS ('dbx_business_glossary_term' = 'Account Blocked Flag');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `is_chargeback_flagged` SET TAGS ('dbx_business_glossary_term' = 'Chargeback Flag');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `is_escalated` SET TAGS ('dbx_business_glossary_term' = 'Escalation Flag');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `is_fraudulent` SET TAGS ('dbx_business_glossary_term' = 'Final Fraud Determination');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `is_high_risk` SET TAGS ('dbx_business_glossary_term' = 'High Risk Flag');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `notes` SET TAGS ('dbx_business_glossary_term' = 'Investigation Notes');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `priority` SET TAGS ('dbx_business_glossary_term' = 'Case Priority');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `priority` SET TAGS ('dbx_value_regex' = 'low|medium|high|critical');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `recovery_amount` SET TAGS ('dbx_business_glossary_term' = 'Recovered Amount');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `recovery_amount` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `recovery_amount` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `resolution_outcome` SET TAGS ('dbx_business_glossary_term' = 'Resolution Outcome');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `resolution_outcome` SET TAGS ('dbx_value_regex' = 'fraud_confirmed|fraud_dismissed|chargeback_won|chargeback_lost|pending_review|false_positive');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `risk_score` SET TAGS ('dbx_business_glossary_term' = 'Fraud Risk Score');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `sar_filed` SET TAGS ('dbx_business_glossary_term' = 'SAR Filed Indicator');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `severity_level` SET TAGS ('dbx_business_glossary_term' = 'Fraud Severity Level');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `severity_level` SET TAGS ('dbx_value_regex' = 'low|medium|high|critical|unknown');
ALTER TABLE `${catalog}`.`fraud`.`fraud_case` ALTER COLUMN `updated_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Case Update Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`alert` SET TAGS ('dbx_data_type' = 'transactional_data');
ALTER TABLE `${catalog}`.`fraud`.`alert` SET TAGS ('dbx_subdomain' = 'fraud_detection');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `alert_id` SET TAGS ('dbx_business_glossary_term' = 'Fraud Alert Identifier (FA_ID)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `aml_screening_result_id` SET TAGS ('dbx_business_glossary_term' = 'Compliance Aml Screening Result Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `authorization_id` SET TAGS ('dbx_business_glossary_term' = 'Authorization Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `billing_id` SET TAGS ('dbx_business_glossary_term' = 'Billing Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `bnpl_plan_id` SET TAGS ('dbx_business_glossary_term' = 'Bnpl Plan Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Identifier (CARDHOLDER_ID)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_pii_identifier' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `cross_border_payment_id` SET TAGS ('dbx_business_glossary_term' = 'Cross Border Payment Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `device_fingerprint_id` SET TAGS ('dbx_business_glossary_term' = 'Device Fingerprint Identifier (DEVICE_FP_ID)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `device_fingerprint_id` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `device_fingerprint_id` SET TAGS ('dbx_pii_identifier' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `ecosystem_partner_id` SET TAGS ('dbx_business_glossary_term' = 'Ecosystem Partner Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `endpoint_id` SET TAGS ('dbx_business_glossary_term' = 'Network Endpoint Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `fraud_rule_id` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Identifier (RULE_ID)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `location_id` SET TAGS ('dbx_business_glossary_term' = 'Merchant Location Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `merchant_id` SET TAGS ('dbx_business_glossary_term' = 'Merchant Identifier (MERCHANT_ID)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `model_id` SET TAGS ('dbx_business_glossary_term' = 'Machine Learning Model Identifier (MODEL_ID)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `party_id` SET TAGS ('dbx_business_glossary_term' = 'Party Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `payment_product_id` SET TAGS ('dbx_business_glossary_term' = 'Payment Product Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `payment_txn_id` SET TAGS ('dbx_business_glossary_term' = 'Payment Txn Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `rate_id` SET TAGS ('dbx_business_glossary_term' = 'Rate Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `request_id` SET TAGS ('dbx_business_glossary_term' = 'Gateway Request Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `response_id` SET TAGS ('dbx_business_glossary_term' = 'Gateway Response Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `risk_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Risk Profile Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `sanctions_check_id` SET TAGS ('dbx_business_glossary_term' = 'Sanctions Check Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `scheme_id` SET TAGS ('dbx_business_glossary_term' = 'Scheme Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `score_event_id` SET TAGS ('dbx_business_glossary_term' = 'Score Event Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `transaction_id` SET TAGS ('dbx_business_glossary_term' = 'Transaction Identifier (TXN_ID)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `alert_type` SET TAGS ('dbx_business_glossary_term' = 'Alert Type (ALERT_TYPE)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `alert_type` SET TAGS ('dbx_value_regex' = 'rule_violation|ml_score|velocity|custom');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `auth_response_code` SET TAGS ('dbx_business_glossary_term' = 'Authorization Response Code (AUTH_RC)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `channel` SET TAGS ('dbx_business_glossary_term' = 'Transaction Channel (CHANNEL)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `channel` SET TAGS ('dbx_value_regex' = 'web|mobile|pos|atm');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `created_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Creation Timestamp (CREATED_TS)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `decline_reason` SET TAGS ('dbx_business_glossary_term' = 'Decline Reason (DECLINE_REASON)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `decline_reason` SET TAGS ('dbx_value_regex' = 'insufficient_funds|card_stolen|invalid_cvv|exceeds_limit|suspected_fraud|other');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `event_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Alert Generation Timestamp (AG_TS)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `fraud_alert_status` SET TAGS ('dbx_business_glossary_term' = 'Alert Status (ALERT_STATUS)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `fraud_alert_status` SET TAGS ('dbx_value_regex' = 'open|reviewed|escalated|closed');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `geo_city` SET TAGS ('dbx_business_glossary_term' = 'Geographic City (CITY)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `geo_country` SET TAGS ('dbx_business_glossary_term' = 'Geographic Country Code (COUNTRY_CODE)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `geo_country` SET TAGS ('dbx_value_regex' = '^[A-Z]{3}$');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `ip_address` SET TAGS ('dbx_business_glossary_term' = 'Source IP Address (IP_ADDR)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `ip_address` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `ip_address` SET TAGS ('dbx_pii_ip' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `is_fraudulent` SET TAGS ('dbx_business_glossary_term' = 'Fraudulent Indicator (IS_FRAUD)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `notes` SET TAGS ('dbx_business_glossary_term' = 'Analyst Notes (NOTES)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `payment_method` SET TAGS ('dbx_business_glossary_term' = 'Payment Method (PAY_METHOD)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `payment_method` SET TAGS ('dbx_value_regex' = 'card|bank_transfer|wallet|crypto');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `remediation_action` SET TAGS ('dbx_business_glossary_term' = 'Remediation Action (REMEDIATION)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `remediation_action` SET TAGS ('dbx_value_regex' = 'block|monitor|investigate|none');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `rule_name` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Name (RULE_NAME)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `severity_level` SET TAGS ('dbx_business_glossary_term' = 'Alert Severity Level (SEVERITY)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `severity_level` SET TAGS ('dbx_value_regex' = 'low|medium|high|critical');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `source_system` SET TAGS ('dbx_business_glossary_term' = 'Source System Name (SOURCE_SYS)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `transaction_amount` SET TAGS ('dbx_business_glossary_term' = 'Transaction Amount (TXN_AMT)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `transaction_amount` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `transaction_amount` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `transaction_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Transaction Timestamp (TXN_TS)');
ALTER TABLE `${catalog}`.`fraud`.`alert` ALTER COLUMN `updated_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Update Timestamp (UPDATED_TS)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` SET TAGS ('dbx_data_type' = 'master_data');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` SET TAGS ('dbx_subdomain' = 'fraud_detection');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `fraud_rule_id` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Identifier');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `bnpl_plan_id` SET TAGS ('dbx_business_glossary_term' = 'Bnpl Plan Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `card_program_id` SET TAGS ('dbx_business_glossary_term' = 'Card Program Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `currency_pair_id` SET TAGS ('dbx_business_glossary_term' = 'Currency Pair Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `ecosystem_partner_id` SET TAGS ('dbx_business_glossary_term' = 'Ecosystem Partner Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `endpoint_id` SET TAGS ('dbx_business_glossary_term' = 'Endpoint Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `policy_id` SET TAGS ('dbx_business_glossary_term' = 'Risk Policy Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `regulatory_obligation_id` SET TAGS ('dbx_business_glossary_term' = 'Regulatory Obligation Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `scheme_id` SET TAGS ('dbx_business_glossary_term' = 'Scheme Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `txn_type_id` SET TAGS ('dbx_business_glossary_term' = 'Txn Type Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `action` SET TAGS ('dbx_business_glossary_term' = 'Rule Action');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `action` SET TAGS ('dbx_value_regex' = 'decline|flag|challenge|review');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `condition_expression` SET TAGS ('dbx_business_glossary_term' = 'Rule Condition Expression');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `created_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Creation Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `effective_from` SET TAGS ('dbx_business_glossary_term' = 'Effective Start Date');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `effective_until` SET TAGS ('dbx_business_glossary_term' = 'Effective End Date');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `fraud_rule_status` SET TAGS ('dbx_business_glossary_term' = 'Rule Status');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `fraud_rule_status` SET TAGS ('dbx_value_regex' = 'active|inactive|deprecated|pending');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `is_test_rule` SET TAGS ('dbx_business_glossary_term' = 'Test Rule Flag');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `max_decline_amount` SET TAGS ('dbx_business_glossary_term' = 'Maximum Decline Amount');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `max_decline_currency` SET TAGS ('dbx_business_glossary_term' = 'Maximum Decline Currency');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `notes` SET TAGS ('dbx_business_glossary_term' = 'Rule Notes');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `priority` SET TAGS ('dbx_business_glossary_term' = 'Rule Priority');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `risk_score_threshold` SET TAGS ('dbx_business_glossary_term' = 'Risk Score Threshold');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `rule_code` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Code');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `rule_description` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Description');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `rule_name` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Name');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `rule_type` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Type');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `rule_type` SET TAGS ('dbx_value_regex' = 'velocity|threshold|pattern|blocklist');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `severity` SET TAGS ('dbx_business_glossary_term' = 'Rule Severity');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `severity` SET TAGS ('dbx_value_regex' = 'low|medium|high|critical');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `updated_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Update Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `velocity_limit` SET TAGS ('dbx_business_glossary_term' = 'Velocity Limit');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `velocity_window_seconds` SET TAGS ('dbx_business_glossary_term' = 'Velocity Window (Seconds)');
ALTER TABLE `${catalog}`.`fraud`.`fraud_rule` ALTER COLUMN `version_number` SET TAGS ('dbx_business_glossary_term' = 'Rule Version Number');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` SET TAGS ('dbx_data_type' = 'transactional_data');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` SET TAGS ('dbx_subdomain' = 'fraud_detection');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `rule_version_id` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Version Identifier');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `fraud_rule_id` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Identifier');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `fx_fee_schedule_id` SET TAGS ('dbx_business_glossary_term' = 'Fx Fee Schedule Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `rate_margin_config_id` SET TAGS ('dbx_business_glossary_term' = 'Rate Margin Config Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `action_parameters` SET TAGS ('dbx_business_glossary_term' = 'Action Parameters');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `activation_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Activation Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `applies_to_payment_method` SET TAGS ('dbx_business_glossary_term' = 'Applicable Payment Method');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `applies_to_payment_method` SET TAGS ('dbx_value_regex' = 'card|bank_transfer|wallet|crypto|other');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `applies_to_region` SET TAGS ('dbx_business_glossary_term' = 'Applicable Region Code');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `applies_to_region` SET TAGS ('dbx_value_regex' = '^[A-Z]{3}$');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `applies_to_transaction_type` SET TAGS ('dbx_business_glossary_term' = 'Applicable Transaction Type');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `applies_to_transaction_type` SET TAGS ('dbx_value_regex' = 'auth|capture|settlement|refund|chargeback');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `approved_by` SET TAGS ('dbx_business_glossary_term' = 'Approved By');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `approved_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Approval Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `compliance_requirements` SET TAGS ('dbx_business_glossary_term' = 'Compliance Requirements');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `condition_logic` SET TAGS ('dbx_business_glossary_term' = 'Condition Logic');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `created_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Creation Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `deactivation_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Deactivation Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `is_fallback_rule` SET TAGS ('dbx_business_glossary_term' = 'Fallback Rule Indicator');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `last_modified_by` SET TAGS ('dbx_business_glossary_term' = 'Record Modifier');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `max_amount_per_day` SET TAGS ('dbx_business_glossary_term' = 'Maximum Daily Amount');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `max_transactions_per_minute` SET TAGS ('dbx_business_glossary_term' = 'Maximum Transactions Per Minute');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `risk_score_threshold` SET TAGS ('dbx_business_glossary_term' = 'Risk Score Threshold');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `rule_name` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Name');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `rule_source` SET TAGS ('dbx_business_glossary_term' = 'Rule Source');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `rule_source` SET TAGS ('dbx_value_regex' = 'internal|partner|regulatory');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `rule_type` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Type');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `rule_type` SET TAGS ('dbx_value_regex' = 'velocity|device_fingerprint|3ds_outcome|behavioral|ml_model|custom');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `rule_version_description` SET TAGS ('dbx_business_glossary_term' = 'Rule Description');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `rule_version_status` SET TAGS ('dbx_business_glossary_term' = 'Rule Lifecycle Status');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `rule_version_status` SET TAGS ('dbx_value_regex' = 'draft|active|inactive|retired|pending_approval');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `threshold_unit` SET TAGS ('dbx_business_glossary_term' = 'Threshold Unit');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `threshold_unit` SET TAGS ('dbx_value_regex' = 'points|percent');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `updated_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Update Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`rule_version` ALTER COLUMN `version_number` SET TAGS ('dbx_business_glossary_term' = 'Version Number');
ALTER TABLE `${catalog}`.`fraud`.`score_event` SET TAGS ('dbx_data_type' = 'transactional_data');
ALTER TABLE `${catalog}`.`fraud`.`score_event` SET TAGS ('dbx_subdomain' = 'fraud_detection');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `score_event_id` SET TAGS ('dbx_business_glossary_term' = 'Fraud Score Event Identifier');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `authorization_id` SET TAGS ('dbx_business_glossary_term' = 'Authorization Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `bnpl_plan_id` SET TAGS ('dbx_business_glossary_term' = 'Bnpl Plan Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Identifier');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_pii_identifier' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `device_fingerprint_id` SET TAGS ('dbx_business_glossary_term' = 'Device Fingerprint Identifier');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `device_fingerprint_id` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `device_fingerprint_id` SET TAGS ('dbx_pii_biometric' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `fraud_rule_id` SET TAGS ('dbx_business_glossary_term' = 'Fraud Rule Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `merchant_id` SET TAGS ('dbx_business_glossary_term' = 'Merchant Identifier');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `model_id` SET TAGS ('dbx_business_glossary_term' = 'Risk Model Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `payment_product_id` SET TAGS ('dbx_business_glossary_term' = 'Payment Product Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `payment_txn_id` SET TAGS ('dbx_business_glossary_term' = 'Payment Txn Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `rate_id` SET TAGS ('dbx_business_glossary_term' = 'Fx Rate Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `risk_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Risk Profile Id (Foreign Key)');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `transaction_id` SET TAGS ('dbx_business_glossary_term' = 'Transaction Identifier');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `channel` SET TAGS ('dbx_business_glossary_term' = 'Channel');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `channel` SET TAGS ('dbx_value_regex' = 'web|mobile|pos|atm|api');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `compliance_status` SET TAGS ('dbx_business_glossary_term' = 'Compliance Status');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `compliance_status` SET TAGS ('dbx_value_regex' = 'compliant|non_compliant|pending');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `decision` SET TAGS ('dbx_business_glossary_term' = 'Final Decision');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `decision` SET TAGS ('dbx_value_regex' = 'approved|declined|reviewed|challenged');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `event_source` SET TAGS ('dbx_business_glossary_term' = 'Event Source');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `event_source` SET TAGS ('dbx_value_regex' = 'scoring_engine|rule_engine|ml_model');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `event_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Event Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `feature_set_hash` SET TAGS ('dbx_business_glossary_term' = 'Feature Set Hash');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `fraud_score` SET TAGS ('dbx_business_glossary_term' = 'Fraud Score');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `fraud_score` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `fraud_score` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `geo_country_code` SET TAGS ('dbx_business_glossary_term' = 'Geographic Country Code');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `geo_country_code` SET TAGS ('dbx_value_regex' = '^[A-Z]{3}$');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `ip_address` SET TAGS ('dbx_business_glossary_term' = 'IP Address');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `ip_address` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `ip_address` SET TAGS ('dbx_pii_ip' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `is_blocked` SET TAGS ('dbx_business_glossary_term' = 'Block Flag');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `is_high_risk` SET TAGS ('dbx_business_glossary_term' = 'High Risk Flag');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `latency_ms` SET TAGS ('dbx_business_glossary_term' = 'Scoring Latency (ms)');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `model_version` SET TAGS ('dbx_business_glossary_term' = 'Fraud Model Version');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `payment_method` SET TAGS ('dbx_business_glossary_term' = 'Payment Method');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `payment_method` SET TAGS ('dbx_value_regex' = 'card|bank_transfer|wallet|crypto|cash');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `reason_code` SET TAGS ('dbx_business_glossary_term' = 'Reason Code');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `recommended_action` SET TAGS ('dbx_business_glossary_term' = 'Recommended Action');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `recommended_action` SET TAGS ('dbx_value_regex' = 'approve|decline|review|challenge');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `record_created_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Creation Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `record_updated_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Update Timestamp');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `regulatory_report_flag` SET TAGS ('dbx_business_glossary_term' = 'Regulatory Report Flag');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `score_band` SET TAGS ('dbx_business_glossary_term' = 'Score Band');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `score_band` SET TAGS ('dbx_value_regex' = 'low|medium|high|critical');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `transaction_amount` SET TAGS ('dbx_business_glossary_term' = 'Transaction Amount');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `transaction_amount` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`fraud`.`score_event` ALTER COLUMN `transaction_amount` SET TAGS ('dbx_pii_financial' = 'true');
