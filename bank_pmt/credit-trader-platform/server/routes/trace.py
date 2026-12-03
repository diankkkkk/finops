from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


@router.get("/trace")
def get_trace():
    """Static demo agent reasoning trace.

    In production this would come from MLflow Tracing or an agent observability
    layer. For the demo we return a curated, plausible chain.
    """
    return {
        "trace": [
            {"step": 1, "tool": "get_metrics", "args": {"persona": "head_of_credit"},
             "summary": "Pulled desk-wide KPIs for the last 90 days."},
            {"step": 2, "tool": "sql", "args": {"table": "nasir.trades.rfqs"},
             "summary": "Filtered HY Energy RFQs in the past 7 days; computed win rate by dealer."},
            {"step": 3, "tool": "sql", "args": {"table": "nasir.trades.trades"},
             "summary": "Joined to executed trades to estimate realized vs quoted spread slippage."},
            {"step": 4, "tool": "llm",
             "args": {"endpoint": "databricks-claude-sonnet-4-5"},
             "summary": "Synthesized findings into the head-of-credit briefing."},
        ]
    }
