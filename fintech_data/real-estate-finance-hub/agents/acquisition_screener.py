"""Acquisition screener — score MLS candidates vs hurdle, rank, underwrite."""
import config
from utils import db, llm
from . import BaseAgent

SYSTEM = (f"You are an acquisitions analyst at {config.BRAND['company_name']}. Given property data, write a "
          "2-sentence underwriting summary covering (1) the cap rate and how it compares to the 5.5% "
          "hurdle rate, and (2) one notable risk or upside factor. Be factual and concise. No bullets.")


class AcquisitionScreenerAgent(BaseAgent):
    agent_id = "acquisition_screener"

    def candidates(self, market=None, limit=20):
        where = f"WHERE market = '{market}'" if market else ""
        return db.query(
            f"SELECT property_id, address, market, list_price, estimated_rent, cap_rate, noi_yield, rank, "
            f"underwriting_summary FROM {config.FQ}.acquisition_pipeline {where} ORDER BY rank LIMIT {limit}")

    def generate_underwriting_summary(self, prop):
        return llm.ask(str(prop), system=SYSTEM, max_tokens=180,
                       fallback=f"Cap rate {prop.get('cap_rate')}% vs the 5.5% hurdle; "
                                f"{prop.get('market')} remains a core growth market.")

    def _do_step(self, step_id, params):
        if step_id == "generate_summaries":
            market = params.get("market")
            cands = self.candidates(market=market, limit=int(params.get("limit", 5)))
            for _, r in cands.iterrows():
                if r.get("underwriting_summary"):
                    continue
                summary = self.generate_underwriting_summary(r.to_dict())
                esc = summary.replace("'", "''")
                db.execute(
                    f"UPDATE {config.FQ}.acquisition_pipeline SET underwriting_summary='{esc}' "
                    f"WHERE property_id='{r['property_id']}'")
        return "done"
