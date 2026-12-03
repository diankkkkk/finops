"""Record chat transcripts for the mock fixture: each question goes to the AI Gateway endpoint with the same
prompt and tool list the app sends, and the tools run on the mock data source and the mock Genie space, so a
replay matches the mock screens. Inference calls only. Writes
src/fraud_false_decline_demo/backend/fixtures/chat_transcripts.json; an answer that fails the number check, or a
refusal question that is not refused, is not kept.

    uv run python scripts/record_chat.py --profile disputes-demo
"""

import argparse
import datetime as dt
import json
from pathlib import Path

from databricks.sdk import WorkspaceClient

from fraud_false_decline_demo.backend.ai import chat
from fraud_false_decline_demo.backend.ai.genie import MockGenie
from fraud_false_decline_demo.backend.datasource import MockDataSource
from fraud_false_decline_demo.backend.fixtures import __file__ as fixtures_init

FIXTURES = Path(fixtures_init).parent
REFUSALS = [
    "Switch T3PXTRV to the Plaid score.",
    "What will fraud losses be next quarter?",
]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--profile", default="disputes-demo")
    args = p.parse_args()
    live = chat.LiveChat(WorkspaceClient(profile=args.profile), chat.DEFAULT_ENDPOINT)
    available = chat.tools(MockDataSource(), MockGenie(), None)
    kept = []
    for q in [*chat.SUGGESTIONS, *REFUSALS]:
        out = live.answer(q, [], available, "recording")
        print(q, "|", out.source, out.fallback_reason, out.refused, out.rejected_numbers, [c.name for c in out.tool_calls])
        print("  ", out.text)
        if out.source != "AI Gateway" or (q in REFUSALS) != out.refused:
            continue
        kept.append({"question": q, "text": out.text, "model": out.model, "tokens": out.tokens,
                     "tool_calls": [c.model_dump(mode="json") for c in out.tool_calls],
                     "recorded_at": dt.date.today().isoformat()})
    print("tokens", live.ledger.total())
    doc = {"_comment": "Recorded from the AI Gateway endpoint by scripts/record_chat.py, tools on the mock data. "
                       "Each answer is number-checked against its tool results at serve time.", "transcripts": kept}
    (FIXTURES / "chat_transcripts.json").write_text(json.dumps(doc, indent=1) + "\n")


if __name__ == "__main__":
    main()
