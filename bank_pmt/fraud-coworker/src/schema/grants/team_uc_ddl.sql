-- Teams by segment (coworker parity, Spencer 2026-11-13). Applied by apply_grants_gate2 only when both team groups are set.
-- The cross-border desk (${xb_team_group}) sees cross-border segments (X, and the HERO cohort); the domestic desk
-- (${dom_team_group}) sees domestic segments (D). FALLBACK is visible to everyone.
--
-- Who the filter restricts: a member of a team group. Anyone in neither group (the app, agent, scoring and job service
-- principals, the auditors group, the deployer) is not restricted by the filter, so no job ever reads zero rows; table
-- grants still decide who may read at all. A person in both groups sees both.
--
-- Where it applies: table-level row filters on the batch tables the app reads on the analyst's own session.
-- fraud_ops.routing_proposal keeps no row filter: the attestor reads its Change Data Feed and DESCRIBE HISTORY, which a
-- row-filtered table does not support. The analyst's proposal list reads the dynamic view below instead. fraud.rule_version
-- has no segment column (its segment is behind fraud_rule), and idm_ext is upstream; neither is filtered.
-- Writes are refused per team in Lakebase (team_lakebase.sql), not here.

CREATE OR REPLACE FUNCTION `${catalog}`.`fraud_ops`.`team_segment_visible`(segment_code STRING) RETURNS BOOLEAN RETURN CASE WHEN is_account_group_member('${xb_team_group}') OR is_account_group_member('${dom_team_group}') THEN segment_code IS NULL OR segment_code = 'FALLBACK' OR (is_account_group_member('${xb_team_group}') AND (segment_code = 'HERO' OR substr(segment_code, 4, 1) = 'X')) OR (is_account_group_member('${dom_team_group}') AND segment_code <> 'HERO' AND substr(segment_code, 4, 1) = 'D') ELSE TRUE END;

CREATE OR REPLACE FUNCTION `${catalog}`.`fraud_ops`.`team_response_visible`(response STRING) RETURNS BOOLEAN RETURN `${catalog}`.`fraud_ops`.`team_segment_visible`(get_json_object(response, '$.segment_code'));

ALTER TABLE `${catalog}`.`fraud_ops`.`feed_event` SET ROW FILTER `${catalog}`.`fraud_ops`.`team_response_visible` ON (response);

ALTER TABLE `${catalog}`.`fraud`.`segment_metrics` SET ROW FILTER `${catalog}`.`fraud_ops`.`team_segment_visible` ON (segment_code);

ALTER TABLE `${catalog}`.`fraud_ops`.`routing_change_audit` SET ROW FILTER `${catalog}`.`fraud_ops`.`team_segment_visible` ON (segment_code);

CREATE OR REPLACE VIEW `${catalog}`.`fraud_ops`.`v_routing_proposal_team` COMMENT 'routing_proposal for the analyst''s own team: a draft is listed only when every one of its segments is visible to the reader (teams by segment). The base table keeps Change Data Feed for the attestor.' AS SELECT * FROM `${catalog}`.`fraud_ops`.`routing_proposal` WHERE forall(segment_codes, s -> `${catalog}`.`fraud_ops`.`team_segment_visible`(s));
