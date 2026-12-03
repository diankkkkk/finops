from demo.onboarding.risk_cases import RiskCaseStore, merge_live_decomposition


class _Database:
    def __init__(self):
        self.writes = []
        self.queries = []

    def execute_write(self, statement, params=None):
        self.writes.append((statement, params))
        return 1

    def execute(self, statement, params=None):
        self.queries.append((statement, params))
        return [{"application_id": "BUS-2207", "display_name": "A1A Car Wash LLC"}]


def test_lakebase_read_model_uses_full_text_search_and_bound_parameters():
    database = _Database()
    store = RiskCaseStore(database)
    store.refresh([{
        "application_id": "BUS-2207",
        "customer_id": "ORG-US-2207",
        "lane": "business",
        "display_name": "A1A Car Wash LLC",
        "aliases": "A1A Walter White",
        "website": None,
        "product": "Business checking",
        "profile": {"risk_profile_id": "RISK-1", "residual_risk": 2.4},
        "parent_run_id": "RUN-1",
        "search_text": "A1A Car Wash LLC Walter White",
    }])
    rows = store.search("A1A")
    assert rows[0]["application_id"] == "BUS-2207"
    assert any("CREATE SCHEMA IF NOT EXISTS risk_model" in sql for sql, _ in database.writes)
    assert any("ADD COLUMN IF NOT EXISTS parent_run_id" in sql for sql, _ in database.writes)
    query, params = database.queries[-1]
    assert "websearch_to_tsquery" in query
    assert params == {"query": "A1A", "contains": "%A1A%"}


def test_latest_parent_runs_are_read_from_completed_agent_ledger_sessions():
    class Database(_Database):
        def execute(self, statement, params=None):
            self.queries.append((statement, params))
            return [
                {"lane": "personal", "parent_run_id": "RUN-PERSONAL"},
                {"lane": "charity", "parent_run_id": "RUN-CHARITY"},
            ]

    database = Database()
    runs = RiskCaseStore(database).latest_parent_runs()
    assert runs == {"personal": "RUN-PERSONAL", "charity": "RUN-CHARITY"}
    assert "COALESCE(status, 'COMPLETED') = 'COMPLETED'" in database.queries[-1][0]


def test_live_decomposition_enriches_governed_profile_without_losing_pins():
    governed = {
        "risk_profile_id": "RISK-GOVERNED",
        "scored_at": "2026-08-26T08:00:00Z",
        "residual_risk": 2.55,
    }
    live = {
        "risk_profile_id": "TRANSIENT-ENDPOINT-ID",
        "residual_risk": 2.55,
        "category_scores": {"customer": {"score": 2.4, "contributions": []}},
        "category_weights": {"customer": 0.35},
    }
    merged = merge_live_decomposition(governed, live)
    assert merged["risk_profile_id"] == "RISK-GOVERNED"
    assert merged["scored_at"] == "2026-08-26T08:00:00Z"
    assert merged["category_scores"]["customer"]["score"] == 2.4
