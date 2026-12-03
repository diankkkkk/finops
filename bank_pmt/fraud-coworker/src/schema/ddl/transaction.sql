-- Vendored from databricks-industry-solutions/databricks-industry-data-models@data-models/payments_fintech/v1/mvm/schemas at the SHA in UPSTREAM.json. Only the catalog is rewritten.
CREATE DATABASE IF NOT EXISTS `${catalog}`.`transaction` COMMENT 'Core payment transaction processing owning the full lifecycle from authorization, capture, clearing, settlement instruction, and reconciliation. SSOT for all payment events processed through ISO 8583 and ISO 20022 message flows, real-time authorization decisions, batch processing records, TPS metrics, STP rates, and multi-currency transaction data across card-present, card-not-present, and digital payment channels.';
CREATE OR REPLACE TABLE `${catalog}`.`transaction`.`payment_txn` (
    `payment_txn_id` BIGINT COMMENT 'Surrogate primary key uniquely identifying each payment transaction record.',
    `account_holder_id` BIGINT COMMENT 'Internal surrogate key of the cardholder (or payer) involved in the transaction.',
    `acquirer_id` BIGINT COMMENT 'Foreign key linking to settlement.acquirer. Business justification: payment_txn.acquirer_code is a denormalized acquirer reference. Acquirer-level settlement reporting, interchange analysis, and regulatory reporting require a proper FK to settlement.acquirer. Replacin',
    `aml_screening_result_id` BIGINT COMMENT 'Foreign key linking to compliance.compliance_aml_screening_result. Business justification: Regulatory AML screening per transaction stores result in compliance_aml_screening_result; linking enables audit trails and SAR generation.',
    `bin_interchange_rule_id` BIGINT COMMENT 'Foreign key linking to interchange.bin_interchange_rule. Business justification: BIN-based interchange rules determine applicable interchange rates and eligibility criteria per payment transaction. Linking payment_txn to bin_interchange_rule supports interchange qualification, com',
    `cardholder_account_id` BIGINT COMMENT 'Foreign key linking to cardholder.cardholder_account. Business justification: Payment transactions must be validated against and posted to a specific cardholder account for balance updates, credit limit enforcement, and account status checks. This is a fundamental issuer-side p',
    `cardholder_profile_id` BIGINT COMMENT 'Foreign key linking to cardholder.cardholder_profile. Business justification: Real-time SCA compliance validation and risk-based payment processing require direct access to cardholder_profile during payment_txn execution. PSD2 SCA checks and preferred scheme routing depend on t',
    `currency_pair_id` BIGINT COMMENT 'Foreign key linking to fx.currency_pair. Business justification: Enables treasury to aggregate exposure and risk metrics by currency pair for each payment transaction.',
    `device_id` BIGINT COMMENT 'Identifier of the device used to present the payment credential; may be a DPAN or device serial number.',
    `ecosystem_partner_id` BIGINT COMMENT 'Internal surrogate key of the acquiring financial institution that processed the transaction.',
    `location_id` BIGINT COMMENT 'Foreign key linking to merchant.merchant_location. Business justification: Required for location‑level transaction reporting, risk scoring and settlement attribution; merchants need to know which physical location processed each payment.',
    `merchant_id` BIGINT COMMENT 'Internal surrogate key of the merchant that originated the transaction.',
    `pan_record_id` BIGINT COMMENT 'Foreign key linking to cardholder.pan_record. Business justification: Payment transactions are executed against a specific PAN or token. Linking payment_txn to pan_record enables PAN-level transaction history, tokenization validation, and card scheme compliance reportin',
    `program_id` BIGINT COMMENT 'Foreign key linking to interchange.program. Business justification: Each payment transaction is processed under a specific interchange program (e.g., rewards, commercial, debit). Linking payment_txn to interchange program supports interchange cost attribution by progr',
    `rate_id` BIGINT COMMENT 'Foreign key linking to fx.fx_rate. Business justification: Required for audit and regulatory reporting to identify the exact FX rate applied to each cross‑border payment transaction.',
    `request_id` BIGINT COMMENT 'Foreign key linking to gateway.gateway_request. Business justification: Audit & compliance require linking each payment transaction to the originating API request for traceability and dispute investigation.',
    `response_id` BIGINT COMMENT 'Foreign key linking to gateway.gateway_response. Business justification: Reconciliation and settlement reports need the exact gateway response that settled the payment transaction.',
    `scheme_id` BIGINT COMMENT 'Foreign key linking to network.scheme. Business justification: Regulatory interchange reporting requires each payment transaction to be linked to its card scheme for fee calculation and compliance.',
    `cycle_id` BIGINT COMMENT 'Foreign key linking to settlement.cycle. Business justification: STP processing, cycle-level volume/P&L reporting, and cut-off management require each payment_txn to be directly associated with its settlement cycle. transaction_batch links to cycle but payment_txn ',
    `settlement_id` BIGINT COMMENT 'Foreign key linking to settlement.settlement. Business justification: End-to-end payment lifecycle reporting, PSD2/Reg E regulatory tracing, and dispute resolution require direct linkage from the atomic payment transaction to the settlement record that financially final',
    `sub_merchant_id` BIGINT COMMENT 'Foreign key linking to merchant.sub_merchant. Business justification: Needed for PayFac models to attribute each payment to the originating sub‑merchant for settlement, revenue share, and compliance reporting.',
    `transaction_id` BIGINT COMMENT 'Foreign key linking to transaction.transaction. Business justification: payment_txn is the operational SSOT for payment events; transaction is the master reference table. Adding transaction_id FK links the operational payment record to the master transaction entity, enabl',
    `txn_type_id` BIGINT COMMENT 'Foreign key linking to transaction.txn_type. Business justification: payment_txn has a denormalized transaction_type STRING column. txn_type is the authoritative reference classification table for transaction types. Normalizing via txn_type_id FK eliminates the free-te',
    `auth_code` STRING COMMENT 'Alphanumeric code generated by the issuer confirming approval of the transaction.',
    `avs_result` STRING COMMENT 'Result code from AVS indicating match level between billing address and card issuer records.',
    `batch_number` STRING COMMENT 'Identifier of the batch in which the transaction was processed for settlement.',
    `channel_type` STRING COMMENT 'Delivery channel through which the transaction was captured (POS, mPOS, eCommerce, QR, NFC, HCE, mobile_app, API).',
    `compliance_flag` BOOLEAN COMMENT 'True if the transaction passed all AML/KYC and regulatory screening checks.',
    `created_timestamp` TIMESTAMP COMMENT 'Timestamp when this transaction record was first persisted in the lakehouse.',
    `cvv_result` STRING COMMENT 'Result code indicating whether the CVV supplied matched the issuers record.',
    `decline_reason` STRING COMMENT 'Human‑readable reason provided when a transaction is declined (e.g., insufficient funds, suspected fraud).',
    `exchange_rate` DECIMAL(18,2) COMMENT 'Conversion rate applied when the transaction involves a foreign currency.',
    `fee_amount` DECIMAL(18,2) COMMENT 'Sum of fees (interchange, network, processing) applied to the transaction.',
    `fraud_flag` BOOLEAN COMMENT 'True if the transaction was flagged for potential fraud and requires review.',
    `is_cross_border` BOOLEAN COMMENT 'True if the transaction involved currency conversion or parties in different countries.',
    `is_stp` BOOLEAN COMMENT 'True when the transaction was processed end‑to‑end without manual intervention.',
    `iso_message_type` STRING COMMENT 'Four‑digit code identifying the message class (e.g., 0100 for authorization request).. Valid values are `^d{4}$`',
    `iso_message_version` STRING COMMENT 'Year of the ISO 8583 version used for the message (e.g., 2003).. Valid values are `^d{4}$`',
    `mcc` STRING COMMENT 'Four‑digit code classifying the merchants primary business activity.. Valid values are `^d{4}$`',
    `net_amount` DECIMAL(18,2) COMMENT 'Final amount settled to the merchant after fees, expressed in transaction currency.',
    `network` STRING COMMENT 'Card scheme or payment network that processed the transaction (Visa, Mastercard, Amex, Discover, UnionPay, Other).',
    `original_amount` DECIMAL(18,2) COMMENT 'Transaction amount in the original currency prior to conversion.',
    `original_currency_code` STRING COMMENT 'Currency code of the amount before conversion (if different from transaction_currency).. Valid values are `^[A-Z]{3}$`',
    `payment_txn_status` STRING COMMENT 'Current processing state of the transaction (e.g., authorized, captured, settled, declined, reversed, chargeback).',
    `processing_code` STRING COMMENT 'Four‑digit ISO 8583 processing code indicating transaction type and account handling.',
    `risk_score` DECIMAL(18,2) COMMENT 'Numerical risk rating generated by the fraud engine; higher values indicate greater suspicion.',
    `settlement_date` DATE COMMENT 'Date on which the transaction was settled to the merchants account.',
    `settlement_status` STRING COMMENT 'Current status of the settlement process (pending, settled, failed).',
    `tokenization_flag` BOOLEAN COMMENT 'True if the transaction used a tokenized payment credential instead of a clear PAN.',
    `transaction_amount` DECIMAL(18,2) COMMENT 'Total monetary value of the transaction before fees or adjustments, expressed in transaction currency.',
    `transaction_timestamp` TIMESTAMP COMMENT 'Exact date‑time when the transaction was initiated or authorized in the payment network.',
    `updated_timestamp` TIMESTAMP COMMENT 'Timestamp of the most recent update to this transaction record (e.g., status change, settlement update).',
    CONSTRAINT pk_payment_txn PRIMARY KEY(`payment_txn_id`)
) COMMENT 'Core SSOT for every payment transaction processed through the platform — card-present, card-not-present, and digital payment channels. Captures the full ISO 8583 / ISO 20022 message lifecycle from authorization request through capture, including transaction amount, currency, MCC, channel type (POS, mPOS, eCommerce, QR, NFC, HCE), entry mode (EMV, swipe, contactless, manual), transaction timestamp, acquirer reference number (ARN), network transaction ID, processing code, response code, and STP flag. Single authoritative record per payment event.';
CREATE OR REPLACE TABLE `${catalog}`.`transaction`.`authorization` (
    `authorization_id` BIGINT COMMENT 'Unique identifier for the authorization record.',
    `acquirer_endpoint_id` BIGINT COMMENT 'Foreign key linking to gateway.acquirer_endpoint. Business justification: Acquirer-level authorization approval rate reporting, interchange optimization, and settlement currency determination require knowing which acquirer endpoint processed each authorization. Core operati',
    `acquirer_id` BIGINT COMMENT 'Foreign key linking to settlement.acquirer. Business justification: The acquirer is determined at authorization time and drives settlement routing and interchange. Acquirer-level authorization approval rate reporting and settlement reconciliation (required by Visa/MC ',
    `aml_screening_result_id` BIGINT COMMENT 'Foreign key linking to compliance.compliance_aml_screening_result. Business justification: Real-time authorization processing triggers AML screening as a hard compliance gate. Payments regulators (FATF, FinCEN) require traceability from each authorization event to its AML screening outcome.',
    `bin_interchange_rule_id` BIGINT COMMENT 'Foreign key linking to interchange.bin_interchange_rule. Business justification: Authorization compliance checks (compliance_check_passed on authorization) include verifying BIN interchange rule eligibility criteria such as 3DS requirements, EMV requirements, and card-present indi',
    `cardholder_account_id` BIGINT COMMENT 'Foreign key linking to cardholder.cardholder_account. Business justification: Authorization must validate available credit, credit limit, account status, and delinquency against the specific cardholder account. This is a fundamental issuer authorization check — every card autho',
    `cardholder_profile_id` BIGINT COMMENT 'Foreign key linking to cardholder.cardholder_profile. Business justification: Issuer-side authorization decisioning requires the cardholders SCA compliance status, 3DS enrollment, and risk level from cardholder_profile. PSD2 SCA compliance checks and real-time fraud scoring du',
    `currency_pair_id` BIGINT COMMENT 'Foreign key linking to fx.currency_pair. Business justification: Cross-border authorization must reference the currency pair to enforce DCC eligibility, apply correct decimal precision, and validate the authorization amount in the cardholders home currency. A doma',
    `ecosystem_partner_id` BIGINT COMMENT 'Foreign key linking to partner.ecosystem_partner. Business justification: Partner SLA measurement (issuer_response_time_ms, network_latency_ms already on authorization) requires direct partner attribution per authorization. Partner SLA reporting and breach detection — track',
    `location_id` BIGINT COMMENT 'Foreign key linking to merchant.merchant_location. Business justification: Authorizations are location-specific events (POS terminal, store). Location-level fraud monitoring, chargeback dispute resolution, and location performance reporting require direct authorization-to-lo',
    `merchant_id` BIGINT COMMENT 'Identifier of the merchant associated with the transaction.',
    `original_auth_authorization_id` BIGINT COMMENT 'Reference to the first authorization attempt when this record is a retry.',
    `pan_record_id` BIGINT COMMENT 'Foreign key linking to cardholder.pan_record. Business justification: Authorization is executed against a specific PAN. Linking to pan_record enables PAN lifecycle validation, tokenization status checks, and card-level fraud history. pan_last4 is a denormalized snapshot',
    `partner_api_credential_id` BIGINT COMMENT 'Foreign key linking to partner.partner_api_credential. Business justification: PCI-DSS compliance requires audit trails of which partner API credential processed each authorization. Security incident response and credential rotation impact analysis depend on this link. gateway_a',
    `payment_txn_id` BIGINT COMMENT 'Foreign key linking to transaction.payment_txn. Business justification: authorization is the real-time decision record produced for a payment transaction. It must reference the payment_txn it belongs to, enabling the full authorization→capture→clearing lifecycle chain to ',
    `rate_id` BIGINT COMMENT 'Foreign key linking to fx.rate. Business justification: Cross-border authorizations apply an FX rate at auth time that may differ from the settlement rate. Linking authorization to fx.rate enables auth-vs-settlement rate variance reporting and dispute reso',
    `request_id` BIGINT COMMENT 'Foreign key linking to gateway.gateway_request. Business justification: Each authorization originates from a gateway API request; linking enables end‑to‑end audit of auth decisions.',
    `risk_rule_id` BIGINT COMMENT 'Foreign key linking to risk.risk_rule. Business justification: Authorization decisions apply specific risk rules (velocity checks, BIN-level fraud rules, SCA triggers). The risk_rule_id identifies which rule drove the auth outcome (approve/decline/refer). Fraud i',
    `routing_decision_id` BIGINT COMMENT 'Foreign key linking to gateway.routing_decision. Business justification: Authorization approval-rate-by-acquirer reporting and SLA analysis require linking each authorization to the gateway routing decision that selected the acquirer. Payments domain experts expect this fo',
    `sanctions_check_id` BIGINT COMMENT 'Foreign key linking to compliance.sanctions_check. Business justification: Sanctions screening is a mandatory real-time block at authorization in payments (OFAC, EU sanctions). authorization.compliance_check_passed is a boolean outcome; the FK to sanctions_check enables regu',
    `scheme_id` BIGINT COMMENT 'Foreign key linking to network.scheme. Business justification: Authorizations are processed through a specific card scheme network. Scheme governs auth rules including 3DS requirements, SCA mandates, and response code interpretation. The plain network column is',
    `settlement_id` BIGINT COMMENT 'Foreign key linking to settlement.settlement. Business justification: Acquirer reconciliation and chargeback investigation require tracing from the authorization record to the settlement that finalised it. Scheme compliance reporting (Visa/MC rules) mandates authorizati',
    `threeds_config_id` BIGINT COMMENT 'Foreign key linking to gateway.threeds_config. Business justification: PSD2 SCA compliance reporting and 3DS performance analysis (frictionless vs. challenge rates, abandonment by config) require linking each authorization to the threeds_config applied. authorization alr',
    `transaction_id` BIGINT COMMENT 'Foreign key linking to transaction.transaction. Business justification: authorization should also reference the master transaction record to enable reconciliation and reporting across the full transaction lifecycle. No bidirectional conflict — transaction has no FK pointi',
    `amount_authorized` DECIMAL(18,2) COMMENT 'The monetary amount that was approved by the issuer.',
    `amount_requested` DECIMAL(18,2) COMMENT 'The monetary amount requested for authorization.',
    `auth_reference_number` STRING COMMENT 'External reference number for the authorization attempt, used for reconciliation and reporting.',
    `auth_retry_count` STRING COMMENT 'Number of authorization attempts made for this transaction.',
    `auth_source` STRING COMMENT 'Origin of the authorization request – real‑time or batch processing.. Valid values are `real_time|batch`',
    `auth_status` STRING COMMENT 'Current lifecycle status of the authorization attempt.. Valid values are `approved|declined|referral|error`',
    `authorization_code` STRING COMMENT 'Code returned by the issuer indicating approval.',
    `avs_result` STRING COMMENT 'Result of the AVS check. [ENUM-REF-CANDIDATE: Y|N|X|U|R|S|D|M|P|I|C|B|E|G|A|N — promote to reference product]',
    `card_type` STRING COMMENT 'Classification of the card.. Valid values are `credit|debit|prepaid|commercial|corporate`',
    `compliance_check_passed` BOOLEAN COMMENT 'Indicates whether the transaction passed mandatory compliance checks (e.g., AML, sanctions).',
    `created_timestamp` TIMESTAMP COMMENT 'Timestamp when this authorization record was first persisted.',
    `currency_code` STRING COMMENT 'Three‑letter ISO 4217 currency code for the transaction.. Valid values are `[A-Z]{3}`',
    `cvv_result` STRING COMMENT 'Result of the CVV check. [ENUM-REF-CANDIDATE: M|N|P|S|U|X — promote to reference product]',
    `device_fingerprint` STRING COMMENT 'Unique identifier derived from device characteristics for fraud detection.',
    `device_ip_address` STRING COMMENT 'IP address of the device that originated the authorization request.',
    `fraud_flag` STRING COMMENT 'Categorical risk level derived from the fraud score.. Valid values are `low|medium|high`',
    `fraud_score` DECIMAL(18,2) COMMENT 'Numeric risk score assigned by the fraud detection engine.',
    `is_card_present` BOOLEAN COMMENT 'True if the card was physically present at the point of sale.',
    `is_contactless` BOOLEAN COMMENT 'True if the transaction used contactless technology.',
    `is_test_transaction` BOOLEAN COMMENT 'True if the transaction is a test or sandbox transaction.',
    `issuer_response_time_ms` STRING COMMENT 'Time in milliseconds taken by the issuer to respond.',
    `merchant_category_code` STRING COMMENT 'Four‑digit code representing the merchants business type.. Valid values are `d{4}`',
    `network_latency_ms` STRING COMMENT 'Measured network latency between gateway and issuer.',
    `payment_channel` STRING COMMENT 'Channel through which the payment was initiated.. Valid values are `online|mobile|pos|mpos|api`',
    `payment_method` STRING COMMENT 'Instrument used for the payment.. Valid values are `card|token|bank_transfer|digital_wallet|cash`',
    `processing_time_ms` STRING COMMENT 'Overall time taken to process the authorization request end‑to‑end.',
    `regulatory_reporting_flag` STRING COMMENT 'Indicates the reporting requirement status for the transaction.. Valid values are `required|exempt|not_applicable`',
    `request_timestamp` TIMESTAMP COMMENT 'Timestamp when the authorization request was sent to the issuer.',
    `response_timestamp` TIMESTAMP COMMENT 'Timestamp when the authorization response was received from the issuer.',
    `sca_status` STRING COMMENT 'Result of the SCA evaluation for the transaction.. Valid values are `succeeded|failed|exempted|not_applicable`',
    `three_ds_result` STRING COMMENT 'Outcome of the 3‑D Secure authentication flow.',
    `token_used` BOOLEAN COMMENT 'True if a tokenized PAN was used for the transaction.',
    `updated_timestamp` TIMESTAMP COMMENT 'Timestamp of the most recent update to this authorization record.',
    CONSTRAINT pk_authorization PRIMARY KEY(`authorization_id`)
) COMMENT 'Real-time authorization decision record produced by the Payment Gateway and Authorization Engine for each payment transaction. Stores the authorization request and response pair including authorization code, response code, decline reason, AVS result, CVV result, 3DS authentication result, SCA outcome, issuer response time, network latency, and the final approve/decline/referral decision. One authorization record per authorization attempt; a single payment may have multiple authorization attempts (retries).';
ALTER TABLE `${catalog}`.`transaction`.`authorization` ADD CONSTRAINT `fk_transaction_authorization_original_auth_authorization_id` FOREIGN KEY (`original_auth_authorization_id`) REFERENCES `${catalog}`.`transaction`.`authorization`(`authorization_id`);
ALTER TABLE `${catalog}`.`transaction`.`authorization` ADD CONSTRAINT `fk_transaction_authorization_payment_txn_id` FOREIGN KEY (`payment_txn_id`) REFERENCES `${catalog}`.`transaction`.`payment_txn`(`payment_txn_id`);
ALTER SCHEMA `${catalog}`.`transaction` SET TAGS ('dbx_division' = 'operations');
ALTER SCHEMA `${catalog}`.`transaction` SET TAGS ('dbx_domain' = 'transaction');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` SET TAGS ('dbx_data_type' = 'transactional_data');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` SET TAGS ('dbx_subdomain' = 'payment_processing');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `payment_txn_id` SET TAGS ('dbx_business_glossary_term' = 'Payment Transaction ID');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `account_holder_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Identifier');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `acquirer_id` SET TAGS ('dbx_business_glossary_term' = 'Acquirer Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `aml_screening_result_id` SET TAGS ('dbx_business_glossary_term' = 'Aml Screening Result Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `bin_interchange_rule_id` SET TAGS ('dbx_business_glossary_term' = 'Bin Interchange Rule Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `cardholder_account_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Account Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Profile Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `currency_pair_id` SET TAGS ('dbx_business_glossary_term' = 'Currency Pair Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `device_id` SET TAGS ('dbx_business_glossary_term' = 'Device Identifier (DPAN / Device Serial)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `device_id` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `device_id` SET TAGS ('dbx_pii_device' = 'true');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `ecosystem_partner_id` SET TAGS ('dbx_business_glossary_term' = 'Acquirer Identifier');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `location_id` SET TAGS ('dbx_business_glossary_term' = 'Merchant Location Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `merchant_id` SET TAGS ('dbx_business_glossary_term' = 'Merchant Identifier');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `pan_record_id` SET TAGS ('dbx_business_glossary_term' = 'Pan Record Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `program_id` SET TAGS ('dbx_business_glossary_term' = 'Program Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `rate_id` SET TAGS ('dbx_business_glossary_term' = 'Fx Rate Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `request_id` SET TAGS ('dbx_business_glossary_term' = 'Gateway Request Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `response_id` SET TAGS ('dbx_business_glossary_term' = 'Gateway Response Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `scheme_id` SET TAGS ('dbx_business_glossary_term' = 'Scheme Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `cycle_id` SET TAGS ('dbx_business_glossary_term' = 'Settlement Cycle Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `settlement_id` SET TAGS ('dbx_business_glossary_term' = 'Settlement Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `sub_merchant_id` SET TAGS ('dbx_business_glossary_term' = 'Sub Merchant Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `transaction_id` SET TAGS ('dbx_business_glossary_term' = 'Transaction Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `txn_type_id` SET TAGS ('dbx_business_glossary_term' = 'Txn Type Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `auth_code` SET TAGS ('dbx_business_glossary_term' = 'Authorization Code');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `avs_result` SET TAGS ('dbx_business_glossary_term' = 'Address Verification Service Result');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `batch_number` SET TAGS ('dbx_business_glossary_term' = 'Batch Number');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `channel_type` SET TAGS ('dbx_business_glossary_term' = 'Transaction Channel Type');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `compliance_flag` SET TAGS ('dbx_business_glossary_term' = 'Compliance Pass Flag');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `created_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Creation Timestamp');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `cvv_result` SET TAGS ('dbx_business_glossary_term' = 'Card Verification Value Result');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `cvv_result` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `cvv_result` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `decline_reason` SET TAGS ('dbx_business_glossary_term' = 'Decline Reason');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `exchange_rate` SET TAGS ('dbx_business_glossary_term' = 'Exchange Rate');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `fee_amount` SET TAGS ('dbx_business_glossary_term' = 'Transaction Fee Amount');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `fraud_flag` SET TAGS ('dbx_business_glossary_term' = 'Fraud Flag');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `is_cross_border` SET TAGS ('dbx_business_glossary_term' = 'Cross‑Border Transaction Indicator');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `is_stp` SET TAGS ('dbx_business_glossary_term' = 'Straight‑Through Processing Flag');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `iso_message_type` SET TAGS ('dbx_business_glossary_term' = 'ISO 8583 Message Type Identifier');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `iso_message_type` SET TAGS ('dbx_value_regex' = '^d{4}$');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `iso_message_version` SET TAGS ('dbx_business_glossary_term' = 'ISO 8583 Message Version');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `iso_message_version` SET TAGS ('dbx_value_regex' = '^d{4}$');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `mcc` SET TAGS ('dbx_business_glossary_term' = 'Merchant Category Code (MCC)');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `mcc` SET TAGS ('dbx_value_regex' = '^d{4}$');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `net_amount` SET TAGS ('dbx_business_glossary_term' = 'Transaction Net Amount');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `network` SET TAGS ('dbx_business_glossary_term' = 'Payment Network');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `original_amount` SET TAGS ('dbx_business_glossary_term' = 'Original Transaction Amount');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `original_currency_code` SET TAGS ('dbx_business_glossary_term' = 'Original Currency Code');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `original_currency_code` SET TAGS ('dbx_value_regex' = '^[A-Z]{3}$');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `payment_txn_status` SET TAGS ('dbx_business_glossary_term' = 'Transaction Lifecycle Status');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `processing_code` SET TAGS ('dbx_business_glossary_term' = 'Processing Code');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `risk_score` SET TAGS ('dbx_business_glossary_term' = 'Fraud Risk Score');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `settlement_date` SET TAGS ('dbx_business_glossary_term' = 'Settlement Date');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `settlement_status` SET TAGS ('dbx_business_glossary_term' = 'Settlement Status');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `tokenization_flag` SET TAGS ('dbx_business_glossary_term' = 'Tokenization Indicator');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `transaction_amount` SET TAGS ('dbx_business_glossary_term' = 'Transaction Gross Amount');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `transaction_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Transaction Event Timestamp');
ALTER TABLE `${catalog}`.`transaction`.`payment_txn` ALTER COLUMN `updated_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Last Updated Timestamp');
ALTER TABLE `${catalog}`.`transaction`.`authorization` SET TAGS ('dbx_data_type' = 'transactional_data');
ALTER TABLE `${catalog}`.`transaction`.`authorization` SET TAGS ('dbx_subdomain' = 'payment_processing');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `authorization_id` SET TAGS ('dbx_business_glossary_term' = 'Authorization ID');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `acquirer_endpoint_id` SET TAGS ('dbx_business_glossary_term' = 'Acquirer Endpoint Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `acquirer_id` SET TAGS ('dbx_business_glossary_term' = 'Acquirer Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `aml_screening_result_id` SET TAGS ('dbx_business_glossary_term' = 'Compliance Aml Screening Result Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `bin_interchange_rule_id` SET TAGS ('dbx_business_glossary_term' = 'Bin Interchange Rule Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `cardholder_account_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Account Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `cardholder_profile_id` SET TAGS ('dbx_business_glossary_term' = 'Cardholder Profile Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `currency_pair_id` SET TAGS ('dbx_business_glossary_term' = 'Currency Pair Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `ecosystem_partner_id` SET TAGS ('dbx_business_glossary_term' = 'Ecosystem Partner Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `location_id` SET TAGS ('dbx_business_glossary_term' = 'Merchant Location Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `merchant_id` SET TAGS ('dbx_business_glossary_term' = 'Merchant ID');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `original_auth_authorization_id` SET TAGS ('dbx_business_glossary_term' = 'Original Authorization ID');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `pan_record_id` SET TAGS ('dbx_business_glossary_term' = 'Pan Record Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `partner_api_credential_id` SET TAGS ('dbx_business_glossary_term' = 'Partner Api Credential Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `payment_txn_id` SET TAGS ('dbx_business_glossary_term' = 'Payment Txn Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `rate_id` SET TAGS ('dbx_business_glossary_term' = 'Rate Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `request_id` SET TAGS ('dbx_business_glossary_term' = 'Gateway Request Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `risk_rule_id` SET TAGS ('dbx_business_glossary_term' = 'Risk Rule Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `routing_decision_id` SET TAGS ('dbx_business_glossary_term' = 'Routing Decision Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `sanctions_check_id` SET TAGS ('dbx_business_glossary_term' = 'Sanctions Check Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `scheme_id` SET TAGS ('dbx_business_glossary_term' = 'Scheme Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `settlement_id` SET TAGS ('dbx_business_glossary_term' = 'Settlement Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `threeds_config_id` SET TAGS ('dbx_business_glossary_term' = 'Threeds Config Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `transaction_id` SET TAGS ('dbx_business_glossary_term' = 'Transaction Id (Foreign Key)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `amount_authorized` SET TAGS ('dbx_business_glossary_term' = 'Authorized Transaction Amount');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `amount_requested` SET TAGS ('dbx_business_glossary_term' = 'Requested Transaction Amount');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `auth_reference_number` SET TAGS ('dbx_business_glossary_term' = 'Authorization Reference Number');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `auth_retry_count` SET TAGS ('dbx_business_glossary_term' = 'Authorization Retry Count');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `auth_source` SET TAGS ('dbx_business_glossary_term' = 'Authorization Source');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `auth_source` SET TAGS ('dbx_value_regex' = 'real_time|batch');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `auth_status` SET TAGS ('dbx_business_glossary_term' = 'Authorization Status');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `auth_status` SET TAGS ('dbx_value_regex' = 'approved|declined|referral|error');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `authorization_code` SET TAGS ('dbx_business_glossary_term' = 'Authorization Code');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `avs_result` SET TAGS ('dbx_business_glossary_term' = 'Address Verification Service Result');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `card_type` SET TAGS ('dbx_business_glossary_term' = 'Card Type');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `card_type` SET TAGS ('dbx_value_regex' = 'credit|debit|prepaid|commercial|corporate');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `compliance_check_passed` SET TAGS ('dbx_business_glossary_term' = 'Compliance Check Passed');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `created_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Creation Timestamp');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `currency_code` SET TAGS ('dbx_business_glossary_term' = 'Currency Code (ISO 4217)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `currency_code` SET TAGS ('dbx_value_regex' = '[A-Z]{3}');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `cvv_result` SET TAGS ('dbx_business_glossary_term' = 'Card Verification Value Result');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `cvv_result` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `cvv_result` SET TAGS ('dbx_pii_financial' = 'true');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `device_fingerprint` SET TAGS ('dbx_business_glossary_term' = 'Device Fingerprint');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `device_fingerprint` SET TAGS ('dbx_restricted' = 'true');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `device_fingerprint` SET TAGS ('dbx_pii_biometric' = 'true');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `device_ip_address` SET TAGS ('dbx_business_glossary_term' = 'Device IP Address');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `device_ip_address` SET TAGS ('dbx_confidential' = 'true');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `device_ip_address` SET TAGS ('dbx_pii_ip' = 'true');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `fraud_flag` SET TAGS ('dbx_business_glossary_term' = 'Fraud Flag');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `fraud_flag` SET TAGS ('dbx_value_regex' = 'low|medium|high');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `fraud_score` SET TAGS ('dbx_business_glossary_term' = 'Fraud Risk Score');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `is_card_present` SET TAGS ('dbx_business_glossary_term' = 'Card Present Indicator');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `is_contactless` SET TAGS ('dbx_business_glossary_term' = 'Contactless Indicator');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `is_test_transaction` SET TAGS ('dbx_business_glossary_term' = 'Test Transaction Indicator');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `issuer_response_time_ms` SET TAGS ('dbx_business_glossary_term' = 'Issuer Response Time (ms)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `merchant_category_code` SET TAGS ('dbx_business_glossary_term' = 'Merchant Category Code (MCC)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `merchant_category_code` SET TAGS ('dbx_value_regex' = 'd{4}');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `network_latency_ms` SET TAGS ('dbx_business_glossary_term' = 'Network Latency (ms)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `payment_channel` SET TAGS ('dbx_business_glossary_term' = 'Payment Channel');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `payment_channel` SET TAGS ('dbx_value_regex' = 'online|mobile|pos|mpos|api');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `payment_method` SET TAGS ('dbx_business_glossary_term' = 'Payment Method');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `payment_method` SET TAGS ('dbx_value_regex' = 'card|token|bank_transfer|digital_wallet|cash');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `processing_time_ms` SET TAGS ('dbx_business_glossary_term' = 'Total Processing Time (ms)');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `regulatory_reporting_flag` SET TAGS ('dbx_business_glossary_term' = 'Regulatory Reporting Flag');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `regulatory_reporting_flag` SET TAGS ('dbx_value_regex' = 'required|exempt|not_applicable');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `request_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Authorization Request Timestamp');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `response_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Authorization Response Timestamp');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `sca_status` SET TAGS ('dbx_business_glossary_term' = 'Strong Customer Authentication Status');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `sca_status` SET TAGS ('dbx_value_regex' = 'succeeded|failed|exempted|not_applicable');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `three_ds_result` SET TAGS ('dbx_business_glossary_term' = '3‑D Secure Authentication Result');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `token_used` SET TAGS ('dbx_business_glossary_term' = 'Token Usage Indicator');
ALTER TABLE `${catalog}`.`transaction`.`authorization` ALTER COLUMN `updated_timestamp` SET TAGS ('dbx_business_glossary_term' = 'Record Update Timestamp');
