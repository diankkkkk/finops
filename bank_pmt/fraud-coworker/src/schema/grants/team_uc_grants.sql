-- Teams by segment: who reads the team proposal view, the same principals that read fraud_ops.routing_proposal today. A team
-- member reads through the readers or approvers group; the team groups only narrow what those reads return.
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`v_routing_proposal_team` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`v_routing_proposal_team` TO `${readers_group}`;
