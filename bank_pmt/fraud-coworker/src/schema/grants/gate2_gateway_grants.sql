-- Demo PRD Rev 3 F8 (Spencer approved 2026-10-26): the fraud-owned AI Gateway model services, created in the AI Gateway
-- UI under ${catalog}.fraud_ops (creation is UI-only on this workspace). Until a service exists its grants are pending, not
-- drift; apply_grants_gate2 applies them on the run after it is created.
--   fraud-chat   the dock chat and ghost. The app calls the model as the app SP (usage metered per person by tags),
--                so only the app SP executes it; readers and approvers never call the model directly.
--   fraud-agent  the portfolio agent's model calls, as the agent SP.
GRANT EXECUTE ON MODEL SERVICE `${catalog}`.`fraud_ops`.`fraud-chat` TO `${app_sp}`;
GRANT EXECUTE ON MODEL SERVICE `${catalog}`.`fraud_ops`.`fraud-agent` TO `${agent_sp}`;
