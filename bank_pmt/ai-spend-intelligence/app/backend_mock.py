"""Synthetic backend — returns the canonical payload with no live overlay.

Used locally without Databricks auth, and as the graceful fallback if the real
backend cannot reach Unity Catalog.
"""
from datetime import datetime

import payload_model


class MockBackend:
    source = "synthetic"

    def get_dashboard_data(self, access_token=None) -> dict:
        data = payload_model.compute()
        now = datetime.utcnow()
        data["timestamp"] = now.strftime("%B %d, %Y | %I:%M %p UTC")
        data["as_of_iso"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        data["source"] = self.source
        return data
