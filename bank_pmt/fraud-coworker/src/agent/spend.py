"""Model spend for the portfolio agent (lane G9), on the kit's gateway mechanics (fins_coworker.mechanics.gateway).

Every model call carries the kit's request tags (tier, analyst, run) beside the FR-9 tags, and its real tokens go
into a SpendLedger. The operator is the agent SP: the run is its own budget key, not the shared 'fleet' pool.
Before each call the operator's spend is checked against its ceiling. A spent budget raises BudgetSpent, and the
node ends the run with outcome budget_spent and a trail event, never a silent stop.

The ledger is in-process, so the ceiling is per job run. The durable per-identity record is the gateway's usage
table (the request tags).
"""
import json

from fins_coworker.mechanics.gateway import TAGS_HEADER, SpendLedger, budget_key, request_tags

DEFAULT_RUN_BUDGET_TOKENS = 400_000  # per job run; --model-budget-tokens overrides


class BudgetSpent(Exception):
    def __init__(self, operator, spent, ceiling):
        super().__init__(f"model budget spent for {operator}: {spent} of {ceiling} tokens")
        self.operator, self.spent, self.ceiling = operator, spent, ceiling


class OperatorBudget:
    """A SpendLedger plus one token ceiling per operator (budget_key of the actor)."""

    def __init__(self, ceiling=DEFAULT_RUN_BUDGET_TOKENS, ledger=None):
        self.ceiling, self.ledger = int(ceiling), ledger or SpendLedger()

    def check(self, actor):
        who = budget_key(actor)
        spent = self.ledger.per_user(who)
        if spent >= self.ceiling:
            raise BudgetSpent(who, spent, self.ceiling)

    def meter(self, response, actor):
        return self.ledger.meter(response, actor)

    def summary(self, actor):
        who = budget_key(actor)
        return {"operator": who, "tokens": self.ledger.per_user(who), "ceiling": self.ceiling}


def usage_of(message):
    """A langchain AIMessage's usage in the shape the kit meters ({"usage": {total_tokens, ...}})."""
    um = getattr(message, "usage_metadata", None) or {}
    return {"usage": {"total_tokens": um.get("total_tokens"), "prompt_tokens": um.get("input_tokens"),
                      "completion_tokens": um.get("output_tokens")}}


def kit_tags(tier, actor, client_request_id=None):
    """The kit's tag set as a dict (request_tags returns it as the gateway header)."""
    body = {"client_request_id": client_request_id} if client_request_id else {}
    return json.loads(request_tags(tier, body, actor)[TAGS_HEADER])


class Metered:
    """A chat model (or its bind_tools result) whose invoke checks the budget first and meters after."""

    def __init__(self, model, budget, actor):
        self._model, self.budget, self.actor = model, budget, actor

    def bind_tools(self, tools, **kw):
        return Metered(self._model.bind_tools(tools, **kw), self.budget, self.actor)

    def invoke(self, messages, *args, **kw):
        self.budget.check(self.actor)
        ai = self._model.invoke(messages, *args, **kw)
        self.budget.meter(usage_of(ai), self.actor)
        return ai
