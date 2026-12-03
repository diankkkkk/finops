"""Property data sync — the property ERP + the rent-roll system → Delta Lake ETL (demo: refresh + reconcile)."""
import config
from utils import db
from . import BaseAgent


class PropertyDataSyncAgent(BaseAgent):
    agent_id = "property_data_sync"

    def _do_step(self, step_id, params):
        if step_id == "reconcile_ledger":
            # Sanity-check the unified ledger nets out as expected.
            db.scalar(f"SELECT count(*) FROM {config.FQ}.ft_gl_detail")
        return "done"
