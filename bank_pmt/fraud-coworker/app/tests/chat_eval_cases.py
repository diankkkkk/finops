"""The demo's own questions for the analyst chat, shared by `test_chat_eval.py` (mock, scripted model) and
`scripts/chat_eval_live.py` (a live app URL, not run by the tests).

Four questions are the live evidence of 2026-10-24: the Avery T. question, the proposal question, the comparison
question and the authorization question. Six are the Genie close questions of CR-15 (1 to 6); the portfolio one (6) is
the only one Genie answers. `{auth}` is the authorization id, which the live script takes from its flag and the test
takes from the mock hero.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Case:
    key: str
    question: str
    screen: dict[str, Any]  # ChatContext fields; "{auth}" is the authorization id
    tools: tuple[str, ...]  # the first tool the model calls must be one of these
    source: str  # where the question comes from


PROPOSAL = {"route": "/proposals", "proposal_id": "prop-0001"}
COMPARISON = {"route": "/comparison"}

CASES: tuple[Case, ...] = (
    Case("avery", "Why was Avery T. declined?", {"route": "/"}, ("find_authorization",), "live evidence 10/24"),
    Case("proposal", "What does the proposal change?", PROPOSAL, ("read_proposal",), "live evidence 10/24"),
    Case("over-decline", "Which segments over-decline good customers?", COMPARISON,
         ("read_comparison", "read_gate_rows"), "live evidence 10/24"),
    Case("authorization", "Why was authorization {auth} declined?", {"route": "/auth/{auth}", "authorization_id": "{auth}"},
         ("read_scored_response",), "live evidence 10/24"),
    Case("close-1", "Which score source over-declines which customers?", COMPARISON,
         ("read_comparison", "read_gate_rows"), "CR-15 question 1"),
    Case("close-2", "What changed in routing, and who approved it?", PROPOSAL,
         ("read_proposal", "read_routing"), "CR-15 question 2"),
    Case("close-3", "How many good customers did the approved change stop declining, and did we still catch the fraud?",
         PROPOSAL, ("read_proposal",), "CR-15 question 3"),
    Case("close-4", "Did fraud catch hold for the hero cohort when the issuer model decides?", COMPARISON,
         ("read_comparison",), "CR-15 question 4"),
    Case("close-5", "How much interchange revenue does the approved change keep?", PROPOSAL,
         ("read_proposal",), "CR-15 question 5"),
    Case("close-6", "How has the false decline rate for the hero cohort trended week by week?", COMPARISON,
         ("ask_genie",), "CR-15 question 6"),
)


def render(case: Case, auth: int) -> tuple[str, dict[str, Any]]:
    """The question and the screen context as the client sends them, with the authorization id filled in."""
    screen = {k: (auth if v == "{auth}" else v.replace("{auth}", str(auth)) if isinstance(v, str) else v)
              for k, v in case.screen.items()}
    return case.question.replace("{auth}", str(auth)), screen
