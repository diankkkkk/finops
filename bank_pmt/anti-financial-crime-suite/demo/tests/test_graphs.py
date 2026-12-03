from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

pytest.importorskip("langgraph")

from demo.onboarding.events import EventStore
from demo.onboarding.fixtures import FixtureRegistry
from demo.onboarding.graphs import build_graphs
from demo.onboarding.tools import DocumentResult
from demo.onboarding.call_sessions import CALL_SESSIONS

ROOT = Path(__file__).resolve().parents[1]


class FakeCurrentRunTools:
    def __init__(self):
        self.persisted = []
        self.tool_calls = []
        self.settings = type("Settings", (), {
            "risk_endpoint": "test-risk-endpoint", "transcription_endpoint": "test-transcription-endpoint",
        })()

    async def parse_document(self, fixture_id, content):
        self.tool_calls.append("ai_parse_document")
        assert content.startswith(b"\x89PNG\r\n\x1a\n")
        text = (ROOT / "fixtures" / "documents" / f"{fixture_id}.txt").read_text()
        facts = {"source_text": text, "ownership_percentage": 100 if "100.00 percent" in text else None}
        return DocumentResult(fixture_id, text, facts, [{"content": line, "confidence": 0.96} for line in text.splitlines() if line])

    async def extract_transcript(self, transcript):
        self.tool_calls.append("extract_verification_call")
        assert "Four thousand to six thousand dollars a month" in transcript
        return {
            "charitable_purpose": "Cancer-treatment assistance",
            "seed_funding_usd": 18000,
            "expected_monthly_inflow_min_usd": 4000,
            "expected_monthly_inflow_max_usd": 6000,
            "donor_geographies": ["New Mexico", "Arizona", "Colorado"],
            "beneficiary_structure": "Three-person assistance committee",
            "international_activity": False,
            "cash_activity": "Less than USD 1,000 per event",
            "evidence_quotes": ["Four thousand to six thousand dollars a month to begin with."],
        }

    async def screen_name(self, name, *, include_pep=True, enhanced_pep=False, include_fraud=False):
        self.tool_calls.extend(["sanctions_check", "news_search"])
        if include_pep:
            self.tool_calls.append("enhanced_pep_screening" if enhanced_pep else "pep_screening")
        result = {"sanctions": [{"matched_entry_id": None, "screened_versions": "ofac-demo-2026.08-v1"}], "pep": [], "adverse_media": []}
        if include_fraud:
            self.tool_calls.append("check_fraud")
            result["fraud"] = []
        return result

    async def screen_country(self, country):
        self.tool_calls.append("check_sanctioned_country")
        return []

    async def screen_parties(self, parties, *, country_code, stage):
        per_party = {}
        results = []
        for party in parties:
            result = await self.screen_name(
                party["name"],
                include_pep=party.get("include_pep", True),
                enhanced_pep=party.get("enhanced_pep", False),
                include_fraud=party.get("include_fraud", False),
            )
            per_party[party["name"]] = result
            results.append(result)
        merged = {
            key: [row for result in results for row in result.get(key, [])]
            for key in {key for result in results for key in result}
        }
        merged["country"] = await self.screen_country(country_code)
        return {"merged": merged, "per_party": per_party}

    async def _invoke_uc_tool(self, name, arguments):
        self.tool_calls.append(name)
        if name == "lookup_registry":
            legal_name = arguments["search"]
            return [{
                "customer_id": "ORG-US-0417" if "Blue Sky" in legal_name else "ORG-US-2207",
                "legal_name": legal_name,
                "legal_form": "public charity" if "Blue Sky" in legal_name else "LLC",
                "registration_number": "88-0417041" if "Blue Sky" in legal_name else "7022207",
                "legal_representatives": (["Walter Hartwell White", "Skyler White"]
                                          if "Blue Sky" in legal_name else ["Walter Hartwell White", "Skyler White"]),
            }]
        return []

    async def _invoke_tool(self, name, arguments):
        self.tool_calls.append(name)
        if name == "resolve_ubo":
            return {"ubo_resolved": True, "identified_ubos": ["Walter Hartwell White"]}
        if name == "ownership_analysis":
            return {"opacity_score": 0, "complexity_score": 0}
        raise AssertionError(f"Unexpected tool {name}")

    async def verify_exempt_status(self, record):
        self.tool_calls.append("verify_exempt_status")
        return record

    async def country_risk(self, country):
        return {"country_risk_id": "CR-DEMO-US", "country_code": country, "risk_level": "low"}

    async def score_risk(self, features):
        self.tool_calls.append("score_risk")
        score = round(1.2 + float(features["product_risk_input"]) * 0.4, 2)
        classification = "low" if score < 1.75 else "medium" if score < 2.5 else "substantial"
        return {"residual_risk": score, "risk_classification": classification, "inherent_risk": score + 0.3,
                "controls_quality": 3.0, "scoring_model_version": "fake-current-run"}

    async def review_evidence(self, evidence):
        return f"The collected {evidence['lane']} evidence is internally consistent and supports risk review."

    async def persist_outcome(self, **kwargs):
        self.persisted.append(kwargs)
        return {"cdd_id": f"CDD-{kwargs['session_id']}", "screening_ids": [], "plan_id": "PLAN-1"}


def test_all_three_langgraphs_complete_and_keep_human_actions_separate():
    async def exercise():
        registry = FixtureRegistry(ROOT / "fixtures")
        tools = FakeCurrentRunTools()
        graphs = build_graphs()
        human_counts = {}
        scores = {}
        tool_counts = {}
        lane_calls = {}
        for lane in ("personal", "business", "charity"):
            before = len(tools.tool_calls)
            store = EventStore()
            run_id = f"RUN-{lane}"
            store.create(run_id)
            invocation = graphs[lane].ainvoke({
                "run_id": run_id, "session_id": f"KYC-{lane}", "lane": lane,
                "registry": registry, "tools": tools, "store": store,
                "facts": {}, "documents": [], "screening": {}, "risk": {},
            })
            if lane == "charity":
                task = asyncio.create_task(invocation)
                for _ in range(100):
                    try:
                        CALL_SESSIONS.get(run_id)
                        break
                    except KeyError:
                        await asyncio.sleep(0.01)
                await CALL_SESSIONS.start(run_id)
                transcript = registry.get("charity_transcript").bytes().decode()
                await CALL_SESSIONS.add_chunk(
                    run_id=run_id, sequence=0, mime_type="audio/webm",
                    audio_b64=__import__("base64").b64encode(b"test audio").decode(),
                    transcribe=lambda *_: asyncio.sleep(0, result=transcript), events=store,
                )
                await CALL_SESSIONS.finish(
                    run_id, mime_type="audio/webm",
                    audio_b64=__import__("base64").b64encode(b"complete audio").decode(),
                    transcribe=lambda *_: asyncio.sleep(0, result=transcript),
                )
                result = await task
            else:
                result = await invocation
            await store.finish(run_id)
            events = store.snapshot(run_id)
            if lane == "personal":
                identity_event = next(
                    event for event in events if event["title"] == "Parse identity document"
                    and event["status"] == "completed"
                )
                address_event = next(
                    event for event in events if event["title"] == "Parse proof of address"
                    and event["status"] == "completed"
                )
                request_index = next(i for i, event in enumerate(events) if event["title"] == "Proof of address requested")
                address_index = next(i for i, event in enumerate(events) if event["title"] == "Proof of address captured")
                assert request_index < address_index
                assert identity_event["details"]["documents"][0]["fixture_id"] == "member_identity"
                assert identity_event["details"]["documents"][0]["source_channel"] == "mobile_upload"
                assert identity_event["details"]["documents"][0]["received_business_day"] == 0
                assert len(identity_event["details"]["documents"][0]["source_sha256"]) == 64
                assert address_event["details"]["documents"][0]["fixture_id"] == "personal_proof_of_address"
                assert address_event["details"]["documents"][0]["source_mime_type"] == "image/png"
            human_counts[lane] = len([event for event in events if event["kind"] == "human"])
            scores[lane] = result["risk"]["residual_risk"]
            tool_counts[lane] = len(tools.tool_calls) - before
            lane_calls[lane] = tools.tool_calls[before:]
            assert not [event for event in events if event["status"] == "failed"]
        assert human_counts == {"personal": 0, "business": 2, "charity": 1}
        assert scores["personal"] < scores["business"] < scores["charity"]
        assert tool_counts == {"personal": 7, "business": 17, "charity": 16}
        assert lane_calls["personal"].count("check_fraud") == 1
        assert lane_calls["business"].count("check_fraud") == 1
        assert lane_calls["business"].count("pep_screening") == 2
        assert lane_calls["business"].count("enhanced_pep_screening") == 0
        assert lane_calls["charity"].count("check_fraud") == 1
        assert lane_calls["charity"].count("pep_screening") == 0
        assert lane_calls["charity"].count("enhanced_pep_screening") == 2
        assert len(tools.persisted) == 3
        persisted_by_type = {row["cdd_type"]: row for row in tools.persisted}
        assert persisted_by_type["sdd"]["human_actions"] == []
        assert [action["reviewer"] for action in persisted_by_type["cdd"]["human_actions"]] == [
            "demo_onboarding_officer", "demo_cdd_officer",
        ]
        assert [action["reviewer"] for action in persisted_by_type["edd"]["human_actions"]] == [
            "demo_edd_officer",
        ]

    asyncio.run(exercise())
