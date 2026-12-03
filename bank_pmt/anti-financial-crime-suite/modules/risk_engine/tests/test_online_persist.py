from __future__ import annotations

import pytest

from risk_engine.online_persist import write_online_profile


def _result() -> dict:
    return {
        "risk_score": 1.3, "risk_classification": "low", "inherent_risk": 1.3,
        "controls_quality": 3.0, "residual_risk": 1.3, "scoring_model_version": "det-v1",
        "risk_factors_version": "v1", "risk_category_weights_version": "v1",
        "controls_quality_version": "v1", "country_risk_id": "CR-US",
        "score_completeness": 1.0,
    }


def test_online_writer_appends_named_columns_and_chains_prior_profile():
    statements = []

    def execute(statement, parameters):
        statements.append((statement, parameters))
        if statement.lstrip().startswith("SELECT"):
            return ["risk_profile_id"], [["PRIOR-1"]]
        return [], []

    profile_id = write_online_profile(
        catalog="catalog_name", execute=execute,
        features={
            "customer_id": "C-1", "segment": "retail_sme", "nationalities": ["US"],
            "country_of_residence": "US", "product_risk_input": 1.4, "pep_status": "none",
            "non_face_to_face": True,
        },
        result=_result(),
    )
    assert profile_id
    insert, parameters = statements[1]
    assert "INSERT INTO catalog_name.gold.customer_risk_profiles" in insert
    assert "UPDATE" not in insert.upper() and "MERGE" not in insert.upper()
    values = {item["name"]: item["value"] for item in parameters}
    assert values["previous"] == "PRIOR-1"
    assert values["channel"] == "non_face_to_face"


def test_online_writer_fails_closed_on_missing_recipe_pin():
    with pytest.raises(ValueError, match="missing required persistence fields"):
        write_online_profile(
            catalog="catalog_name", execute=lambda *_: ([], []),
            features={"customer_id": "C-1", "segment": "retail_sme"},
            result={"risk_score": 1.0},
        )


def test_alert_rescore_requires_trigger_and_reuses_existing_profile():
    calls = []

    def execute(statement, parameters):
        calls.append((statement, parameters))
        if "trigger_alert_id = :trigger_id" in statement:
            return ["risk_profile_id"], [["RISK-EXISTING"]]
        return ["risk_profile_id"], []

    features = {"customer_id": "C-1", "segment": "retail_sme"}
    with pytest.raises(ValueError, match="requires trigger_alert_id"):
        write_online_profile(
            catalog="catalog_name", execute=execute, features=features, result=_result(),
            score_trigger_type="alert",
        )
    profile_id = write_online_profile(
        catalog="catalog_name", execute=execute, features=features, result=_result(),
        score_trigger_type="alert", trigger_alert_id="ALERT-1", rescore_reason="New activity",
    )
    assert profile_id == "RISK-EXISTING"
    assert not any("INSERT INTO" in statement for statement, _ in calls)
