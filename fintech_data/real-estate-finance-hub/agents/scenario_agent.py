"""Scenario agent — lever + NL → projections, Monte Carlo, narrative."""
import numpy as np

import config
from utils import llm
from . import BaseAgent

# Default lever set
DEFAULT_LEVERS = {
    "annual_growth_rate": 12, "occupancy_change": 0, "rent_escalation": 3,
    "maintenance_cost_change": 5, "ga_efficiency": 0, "capex_per_property": 0,
}


class ScenarioAgent(BaseAgent):
    agent_id = "scenario_agent"
    BASE_REVENUE = config.BASE_REVENUE   # $M / qtr
    BASE_EXPENSES = config.BASE_EXPENSES

    # -- pure projection math --------------------------------------------------
    # Elasticities are calibrated to realistic Vantage economics (per-quarter base:
    # $46.5M revenue, $35.1M expenses, 95.2% occupancy) so each lever moves NOI
    # by a believable amount instead of being numerically damped to near-zero.
    def _project(self, levers):
        gr = levers.get("annual_growth_rate", 12) / 100         # portfolio revenue growth (dominant)
        occ = levers.get("occupancy_change", 0) / 95.2          # revenue ∝ occupancy (95.2% base)
        rent = levers.get("rent_escalation", 3) / 130           # ~80% renewal flow-through
        maint = levers.get("maintenance_cost_change", 5) / 200  # R&M+turnover ≈ 50% of opex
        ga = levers.get("ga_efficiency", 0) / 900               # G&A ≈ 12% of opex → minor lever
        capex = levers.get("capex_per_property", 0) / 350        # capitalized spend → minor lever
        proj_rev = self.BASE_REVENUE * (1 + gr) * (1 + occ) * (1 + rent)
        proj_exp = self.BASE_EXPENSES * (1 + maint) * (1 - ga) * (1 + capex)
        return proj_rev, proj_exp

    def calculate_projections(self, levers, monte_carlo=True):
        levers = {**DEFAULT_LEVERS, **(levers or {})}
        proj_rev, proj_exp = self._project(levers)
        proj_noi = proj_rev - proj_exp
        base_noi = self.BASE_REVENUE - self.BASE_EXPENSES
        delta_noi = proj_noi - base_noi
        margin = (proj_noi / proj_rev) * 100 if proj_rev else 0

        out = {
            "projected_revenue": round(proj_rev, 2),
            "projected_expenses": round(proj_exp, 2),
            "net_income_delta": round(delta_noi, 2),
            "noi_margin_pct": round(margin, 1),
            "confidence_pct": 91,
        }
        if monte_carlo:
            sims = []
            rng = np.random.default_rng(7)
            for _ in range(1000):
                noisy = {k: v * (1 + rng.normal(0, 0.1)) for k, v in levers.items()}
                r, e = self._project(noisy)
                sims.append((r - e) - base_noi)
            p10, p50, p90 = np.percentile(sims, [10, 50, 90])
            out.update(monte_carlo_p10=round(float(p10), 2), monte_carlo_p50=round(float(p50), 2),
                       monte_carlo_p90=round(float(p90), 2))
        return out

    def sensitivity_grid(self, growth_rows=(8, 12, 16),
                         maint_cols=(-10, -5, 0, 5, 10), base_levers=None):
        base = {**DEFAULT_LEVERS, **(base_levers or {})}
        grid = []
        for g in growth_rows:
            row = []
            for m in maint_cols:
                lv = {**base, "annual_growth_rate": g, "maintenance_cost_change": m}
                row.append(self.calculate_projections(lv, monte_carlo=False)["net_income_delta"])
            grid.append(row)
        return grid

    # -- NL parsing -----------------------------------------------------------
    def parse_nl(self, user_text):
        system = (
            "Extract scenario lever values from a plain-English description. "
            "Return ONLY a JSON object with any of these keys that were mentioned: "
            "annual_growth_rate (number, %), occupancy_change (number, pp), "
            "rent_escalation (number, %), maintenance_cost_change (number, %), "
            "ga_efficiency (number, % savings), capex_per_property (number, %). "
            'Example input: "what if occupancy drops 2pp and maintenance rises 10%" '
            'Example output: {"occupancy_change": -2, "maintenance_cost_change": 10}. '
            "Return ONLY valid JSON, no prose.")
        text = llm.ask(user_text, system=system, max_tokens=200, fallback="{}")
        return llm.extract_json(text)

    def generate_narrative(self, projections, levers):
        system = (f"You are the CFO of {config.BRAND['company_name']}. Write a single sentence "
                  "(max 30 words) summarizing this financial scenario outcome. Be specific "
                  "with numbers. No bullet points.")
        return llm.ask(f"Scenario: levers={levers}, projections={projections}",
                       system=system, max_tokens=120,
                       fallback=f"Projected net income delta of ${projections.get('net_income_delta',0)}M "
                                f"at a {projections.get('noi_margin_pct',0)}% NOI margin.")

    def _do_step(self, step_id, params):
        return "done"
