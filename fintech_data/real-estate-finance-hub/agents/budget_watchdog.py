"""Budget watchdog — actuals vs budget by market, flag >5% breaches, draft memo."""
import config
from utils import db, llm, alerts
from . import BaseAgent

BREACH_THRESHOLD_PCT = 5


class BudgetWatchdogAgent(BaseAgent):
    agent_id = "budget_watchdog"

    def breaches(self):
        return db.query(
            f"SELECT market, category, budget_amount, actual_amount, variance_pct, run_rate_projection "
            f"FROM {config.FQ}.budget_variance_log WHERE variance_pct > {BREACH_THRESHOLD_PCT} "
            f"ORDER BY variance_pct DESC")

    def draft_memo(self, breaches_df):
        if breaches_df.empty:
            return "No budget breaches over threshold this cycle."
        rows = breaches_df.to_dict("records")
        system = (f"You are a finance manager at {config.BRAND['company_name']}. Draft a concise (max 120 words) "
                  "budget reallocation proposal memo addressing the flagged market/category overages. "
                  "Reference specific markets and variance percentages. No bullet points.")
        return llm.ask(f"Flagged budget breaches: {rows}", system=system, max_tokens=300,
                       fallback="Reallocation memo unavailable (LLM offline).")

    def _do_step(self, step_id, params):
        if step_id == "flag_breaches":
            b = self.breaches()
            if not b.empty:
                top = b.iloc[0]
                if params.get("persist", True):
                    alerts.send_slack(config.BRAND["slack_alerts"],
                                      f":warning: Budget watchdog: {top['market']} {top['category']} "
                                      f"{top['variance_pct']:.0f}% over budget")
                return "alert"
        if step_id == "reallocation_memo":
            # Actually draft the memo (this step was previously a no-op) and stash it
            # for the UI. Drafting mutates nothing, so it runs for previews too.
            b = self.breaches()
            self.result = {
                "title": "Reallocation memo", "md": self.draft_memo(b),
                "summary": f"Reviewed {len(b)} flagged breach(es) and drafted a reallocation memo "
                           f"(session preview).",
            }
        return "done"
