"""Record case notes for the mock fixture: the hero and injector authorizations' version 1 responses, sent to
the AI Gateway endpoint with the same prompt the app sends. An inference call only. Writes
src/fraud_false_decline_demo/backend/fixtures/case_notes.json; a note that fails the number check is not kept.

    uv run python scripts/record_case_notes.py --profile disputes-demo
"""

import argparse
import datetime as dt
import json

from databricks.sdk import WorkspaceClient

from fraud_false_decline_demo.backend.ai import note
from fraud_false_decline_demo.backend.contract import ScoringResponse
from fraud_false_decline_demo.backend.fixtures import __file__ as fixtures_init
from pathlib import Path

FIXTURES = Path(fixtures_init).parent


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--profile", default="disputes-demo")
    args = p.parse_args()
    meta = json.loads((FIXTURES / "meta.json").read_text())
    ids = [meta["hero_authorization_id"], meta["injector_authorization_id"]]
    by_id = {a["request"]["authorization_id"]: a for a in json.loads((FIXTURES / "authorizations.json").read_text())}
    live = note.LiveCaseNotes(WorkspaceClient(profile=args.profile), note.DEFAULT_ENDPOINT)
    notes = []
    for i in ids:
        r = ScoringResponse.model_validate(by_id[i]["response"])
        out = live.note(r, "recording")
        print(i, out.source, out.fallback_reason, out.rejected_numbers, "\n ", out.text)
        if out.source == "AI Gateway":
            notes.append({"authorization_id": i, "routing_version": r.routing_version, "text": out.text,
                          "model": out.model, "recorded_at": dt.date.today().isoformat()})
    print("tokens", live.ledger.total())
    doc = {"_comment": "Recorded from the AI Gateway endpoint by scripts/record_case_notes.py. Each note is "
                       "number-checked against the current response at serve time.", "notes": notes}
    (FIXTURES / "case_notes.json").write_text(json.dumps(doc, indent=1) + "\n")


if __name__ == "__main__":
    main()
