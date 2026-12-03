-- CS-10 auditor grants (gate 3). Applied by apply_grants_gate2 only when the bundle variable auditors_group is set
-- and that account group is assigned to this workspace; until then the job prints GRANTS_PENDING and skips this file.
--   ${auditors_group}  fraud-demo-auditors (account group): people who check the record. Read the routing record
--                      and its evidence, never write anything. No MODIFY, no ALL PRIVILEGES, on any securable; the
--                      auditor_violations check in apply_grants.py fails on any grant to this group beyond these.
-- The app's POST /api/auditor/verify reads fraud_ops.routing_change_audit and attempts one INSERT into fraud.rule_version
-- under the auditor's own OBO; UC refuses it because nothing here grants MODIFY.
GRANT USE CATALOG ON CATALOG `${catalog}` TO `${auditors_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud` TO `${auditors_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud_ops` TO `${auditors_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_change_audit` TO `${auditors_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_proposal` TO `${auditors_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`rule_version` TO `${auditors_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`gate_run` TO `${auditors_group}`;
-- Rev 3 F8: the AI Gateway inference logs of the fraud-owned services, read only (pending until the services exist).
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`fraud-chat_payload` TO `${auditors_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`fraud-agent_payload` TO `${auditors_group}`;
