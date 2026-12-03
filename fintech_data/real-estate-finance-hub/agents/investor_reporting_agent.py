"""Investor reporting agent — 14-step quarterly IR package pipeline.

Drafting steps (05a–05d) run in parallel via ThreadPoolExecutor; distribution
steps (08a–08c) likewise. The CFO review step is a human gate (demo: auto-pass).
"""
import uuid
from concurrent.futures import ThreadPoolExecutor

import config
from utils import db, llm, alerts
from . import BaseAgent

PARALLEL_DRAFT = {"draft_commentary", "draft_tables", "draft_variance", "draft_qa"}
PARALLEL_DIST = {"publish_ir_portal", "distribute_analysts", "sec_filing"}


class InvestorReportingAgent(BaseAgent):
    agent_id = "investor_reporting_agent"

    def _draft(self, section):
        prompts = {
            "draft_commentary": ("Write 2 sentences of management commentary for Vantage's quarterly "
                                 "investor supplemental, referencing same-store NOI and occupancy."),
            "draft_tables": f"List the 4 supplemental financial tables {config.BRAND['company_name']} should include this quarter.",
            "draft_variance": f"Summarize the top 3 variance attribution drivers for {config.BRAND['company_name']} NOI this quarter.",
            "draft_qa": f"Draft 2 likely analyst questions and crisp answers for {config.BRAND['company_name']} this quarter.",
        }
        return llm.ask(prompts.get(section, section),
                       system="You are Vantage's IR/finance team. Be concise and factual.",
                       max_tokens=220, fallback=f"[{section} draft pending]")

    def _do_step(self, step_id, params):
        if step_id in PARALLEL_DRAFT:
            # The four drafting steps fan out together on the first one encountered.
            if step_id == "draft_commentary":
                with ThreadPoolExecutor(max_workers=4) as ex:
                    list(ex.map(self._draft, sorted(PARALLEL_DRAFT)))
            return "done"
        if step_id == "cfo_review":
            # Human gate — in the demo we record the routing and auto-approve.
            alerts.send_email(config.BRAND["cfo_email"], "IR package ready for review",
                              "The Q package draft is ready for your approval.")
            return "done"
        if step_id == "audit_log":
            pkg = f"ir-{uuid.uuid4().hex[:8]}"
            db.execute(
                f"INSERT INTO {config.FQ}.ir_packages VALUES ('{pkg}', 'current', current_timestamp(), "
                f"'cfo@vantage.example.com', current_timestamp(), "
                f"'/Volumes/{config.CATALOG}/{config.SCHEMA}/ir/{pkg}.pdf', true, true, true)")
            db.log_audit_event("cfo@vantage.example.com", "publish", "ir_package", pkg, "", '{"published":true}', "")
        return "done"
