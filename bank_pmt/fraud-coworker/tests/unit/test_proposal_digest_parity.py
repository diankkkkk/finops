"""Review H1: the app recomputes the proposal digest from the stored row at approve time. It must be the agent's
own digest (src/agent/run_agent.py proposal_digest) after the round trip through fraud_ops.routing_proposal's JSON
columns, or every real approval would be refused."""
import json

from src.agent import run_agent
from src.gates import t5_kit
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_app_digest_equals_the_agent_digest_after_the_stored_round_trip():
    governance, _ = t5_kit.load(ROOT)
    codes = ["T3OXTRV"]
    current = [{"segment_code": "T3OXTRV", "deciding_source": "network_di_rules", "decline_threshold": 700.0,
                "review_threshold": 650.0, "static_rules": [{"name": "r", "points": 60}], "fraud_rule_id": 2056,
                "rule_version_id": 2056001, "version_number": "1"}]
    proposed = [{**current[0], "deciding_source": "issuer_inhouse", "decline_threshold": 432.78, "static_rules": [],
                 "rule_version_id": 2056002, "version_number": "2"}]
    replay = {"window": "the last 15 days", "rows": [{"segment_code": "T3OXTRV", "good_declines_avoided": 695,
                                                      "revenue_kept": 8136.25}], "approvals_recovered": 695}
    evidence = ["segment_metrics:sm-1", "t4:job-639", "replay:abc"]
    agent = run_agent.proposal_digest("prop-20261023-1", codes, current, proposed, replay, evidence)
    stored = {k: run_agent.canonical(v) for k, v in
              {"current_rows": current, "proposed_rows": proposed, "replay": replay}.items()}
    rec = governance.ProposalRecord(proposal_id="prop-20261023-1", proposal_digest=agent, proposed_by="agent",
                                    segment_codes=tuple(codes), current_rows=json.loads(stored["current_rows"]),
                                    proposed_rows=json.loads(stored["proposed_rows"]), evidence_refs=tuple(evidence),
                                    replay=json.loads(stored["replay"]))
    assert governance.proposal_content_digest(rec) == agent
    assert governance.content_matches(rec)
