"""Report narrator — top variances → board-ready CFO narrative → distribute."""
import uuid
import json

import config
from utils import db, llm, alerts
from . import BaseAgent

SYSTEM = (f"You are the CFO of {config.BRAND['company_name']} writing a weekly financial narrative for the board. "
          "Write in a confident, data-driven tone. Lead with the most important metric movement, "
          "explain the cause, close with the forward implication. Use specific dollar amounts and "
          "percentages. Do not use bullet points. Write in flowing paragraphs. Maximum 300 words.")


class ReportNarratorAgent(BaseAgent):
    agent_id = "report_narrator"

    def top_variances(self):
        df = db.query(
            f"SELECT category, forecast_amount, actual_amount, variance_pct "
            f"FROM {config.FQ}.forecast_accuracy_log ORDER BY abs(variance_pct) DESC LIMIT 3")
        return df.to_dict("records") if not df.empty else []

    def draft_narrative(self, top_variances):
        return llm.ask(f"This week's top financial variances: {top_variances}", system=SYSTEM,
                       max_tokens=500, fallback="Narrative unavailable (LLM offline).")

    def _do_step(self, step_id, params):
        if step_id == "distribute":
            tv = self.top_variances()
            text = self.draft_narrative(tv)
            # Always stash the produced artifact for the UI to display.
            self.result = {
                "title": "Board narrative", "md": text,
                "summary": f"Drafted a board narrative from the top {len(tv)} variances "
                           f"(session preview — not distributed).",
            }
            # Only mutate the shared tables / distribute for a real (scheduled) run.
            if params.get("persist", True):
                nid = f"nl-{uuid.uuid4().hex[:8]}"
                esc = text.replace("'", "''")
                tv_json = json.dumps(tv).replace("'", "''")
                db.execute(
                    f"INSERT INTO {config.FQ}.narrative_log VALUES ('{nid}', current_timestamp(), "
                    f"'current', '{esc}', '{tv_json}', "
                    f"'[\"cfo@vantage.example.com\",\"ir@vantage.example.com\",\"finance-leadership@vantage.example.com\"]')")
                alerts.send_slack(config.BRAND["slack_board"], "Weekly board narrative drafted and distributed.")
                alerts.send_email([config.BRAND["cfo_email"], config.BRAND["ir_email"]],
                                  "Weekly financial narrative", text)
        return "done"
