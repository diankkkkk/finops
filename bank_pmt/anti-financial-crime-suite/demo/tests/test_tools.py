from __future__ import annotations

import asyncio
from types import SimpleNamespace

from demo.onboarding.tools import DatabricksTools, TranscriptFacts


def test_latest_risk_profiles_reads_named_governed_columns_and_maps_lanes():
    tools = object.__new__(DatabricksTools)
    tools.settings = SimpleNamespace(catalog="afc_demo_test")
    captured = {}

    def sql(statement, parameters):
        captured["statement"] = statement
        captured["parameters"] = parameters
        return (["customer_id", "risk_profile_id", "risk_score", "risk_classification"],
                [["C1", "R1", "1.21", "low"], ["C2", "R2", "1.77", "medium"]])

    tools._sql = sql
    result = tools.latest_risk_profiles({"personal": "C1", "business": "C2", "charity": "C3"})
    assert result["personal"]["risk_score"] == 1.21
    assert result["business"]["risk_profile_id"] == "R2"
    assert "charity" not in result
    assert ("SELECT " + "*") not in captured["statement"].upper()
    assert "score_trigger_type = 'onboarding'" not in captured["statement"]
    assert "PARTITION BY customer_id ORDER BY scored_at DESC" in captured["statement"]
    assert {parameter["name"] for parameter in captured["parameters"]} == {
        "personal_customer", "business_customer", "charity_customer",
    }


def test_uc_scalar_decodes_array_valued_tool_columns():
    assert DatabricksTools._uc_scalar('["Walter Hartwell White","Skyler White"]') == [
        "Walter Hartwell White", "Skyler White",
    ]
    assert DatabricksTools._uc_scalar("['Walter Hartwell White' 'Skyler White']") == [
        "Walter Hartwell White", "Skyler White",
    ]


def test_screening_invokes_the_production_uc_tool_objects():
    class FakeUcTool:
        def __init__(self, name):
            self.name = name

    class FakeToolGraph:
        def __init__(self, value):
            self.value = value
            self.calls = []

        async def ainvoke(self, state):
            from langchain_core.messages import ToolMessage

            calls = state["pending_tool_calls"]
            self.calls.extend(calls)
            return {"messages": [
                ToolMessage(content=self.value, name=call["name"], tool_call_id=call["id"])
                for call in calls
            ]}

    async def exercise():
        tools = object.__new__(DatabricksTools)
        clean = '{"format":"CSV","value":"matched_entry_id,match_score\\n,\\n","truncated":false}'
        registry = {name: FakeUcTool(f"catalog__gold__{name}") for name in ("sanctions_check", "pep_screening", "news_search")}
        tools.tool_registry = registry
        tools.tool_graph = FakeToolGraph(clean)
        result = await tools.screen_name("Walter H. White")
        arguments = {call["name"]: call["args"] for call in tools.tool_graph.calls}
        assert arguments == {
            "catalog__gold__sanctions_check": {"search_name": "Walter H. White"},
            "catalog__gold__pep_screening": {"search_name": "Walter H. White", "match_threshold": 0.82},
            "catalog__gold__news_search": {"search_name": "Walter H. White"},
        }
        assert set(result) == {"sanctions", "pep", "adverse_media"}

    asyncio.run(exercise())


def test_transcript_evidence_retains_exact_character_and_turn_offsets():
    async def exercise():
        transcript = "Officer: Expected receipts?\nWalter: Four to six thousand dollars a month to begin with.\n"
        quote = "Four to six thousand dollars a month to begin with."
        tools = object.__new__(DatabricksTools)

        async def structured(_schema, _prompt):
            return TranscriptFacts(
                charitable_purpose="Cancer-treatment assistance",
                seed_funding_usd=18000,
                expected_monthly_inflow_min_usd=4000,
                expected_monthly_inflow_max_usd=6000,
                donor_geographies=["New Mexico"],
                beneficiary_structure="Three-person committee",
                international_activity=False,
                cash_activity="Limited",
                evidence_quotes=[quote],
            )

        tools._structured = structured
        result = await tools._extract_transcript_impl(transcript)
        location = result["evidence_locations"][0]
        assert transcript[location["character_start"]:location["character_end"]] == quote
        assert (location["turn_start"], location["turn_end"]) == (2, 2)

    asyncio.run(exercise())
