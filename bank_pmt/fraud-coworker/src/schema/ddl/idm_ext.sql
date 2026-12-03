-- Model-native extensions E1-E3 (BUILD-SPEC section 1). 1:1 side tables so the base tables
-- stay identical to upstream DDL; drop these when upstream adds the columns.
CREATE TABLE IF NOT EXISTS `${catalog}`.`idm_ext`.`authorization_ext` (
    `authorization_id` BIGINT NOT NULL COMMENT 'Foreign key to transaction.authorization (1:1).',
    `response_code` STRING COMMENT 'ISO 8583 response code (enum from fraud.alert.auth_response_code). 00 approve, 05 decline, 59 suspected fraud.',
    `decline_reason` STRING COMMENT 'Decline reason when declined (enum from fraud.alert.decline_reason). Valid values are `insufficient_funds|card_stolen|invalid_cvv|exceeds_limit|suspected_fraud|other`',
    CONSTRAINT pk_authorization_ext PRIMARY KEY(`authorization_id`)
) COMMENT 'E1. Gap: transaction.authorization COMMENT says it stores the response code and decline reason, but the DDL has neither. Model-native extension, routed upstream.';
CREATE TABLE IF NOT EXISTS `${catalog}`.`idm_ext`.`score_event_ext` (
    `score_event_id` BIGINT NOT NULL COMMENT 'Foreign key to fraud.score_event (1:1).',
    `score_source` STRING NOT NULL COMMENT 'Score source. network_di, plaid and ews are SIMULATED, not vendor output; issuer_inhouse is the issuer model. Valid values are `network_di|plaid|ews|issuer_inhouse`',
    CONSTRAINT pk_score_event_ext PRIMARY KEY(`score_event_id`)
) COMMENT 'E2. Gap: fraud.score_event.event_source allows only scoring_engine|rule_engine|ml_model and cannot tell four sources apart on one authorization. SIMULATED, not vendor output, for network_di, plaid, ews. Model-native extension, routed upstream.';
CREATE TABLE IF NOT EXISTS `${catalog}`.`idm_ext`.`auth_ground_truth` (
    `authorization_id` BIGINT NOT NULL COMMENT 'Foreign key to transaction.authorization (1:1).',
    `is_fraud` BOOLEAN NOT NULL COMMENT 'Simulator ground truth: true when the authorization was fraud.',
    `label_source` STRING NOT NULL COMMENT 'Always simulator. In production labels come only from approved traffic plus outreach.',
    CONSTRAINT pk_auth_ground_truth PRIMARY KEY(`authorization_id`)
) COMMENT 'E3. Gap: a declined good customer never produces a fraud case or chargeback, so false declines cannot be labeled from the model. Simulator ground truth, shown as such. Model-native extension, routed upstream.';
