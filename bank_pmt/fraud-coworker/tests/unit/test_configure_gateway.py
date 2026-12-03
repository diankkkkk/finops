"""FR-9: the AI Gateway plan per tier keeps other tenants' config on the shared pay-per-token endpoints."""
import pytest
from databricks.sdk.service.serving import (AiGatewayConfig, AiGatewayGuardrails, AiGatewayInferenceTableConfig,
                                            AiGatewayRateLimit, AiGatewayRateLimitKey, AiGatewayRateLimitRenewalPeriod,
                                            AiGatewayUsageTrackingConfig)

from src.agent import configure_gateway as CG

SP = "33e72d77-b4c3-4986-b3f1-f6e4267a8330"
MIN = AiGatewayRateLimitRenewalPeriod.MINUTE


def limit(calls, key, principal=None):
    return AiGatewayRateLimit(calls=calls, key=key, principal=principal, renewal_period=MIN)


def test_fresh_tiers_get_usage_tracking_inference_table_and_agent_limits():
    for tier, prefix, calls in (("heavy", "inference_log_heavy", 30), ("fast", "inference_log_fast", 120)):
        p = CG.plan(AiGatewayConfig(usage_tracking_config=AiGatewayUsageTrackingConfig(enabled=True)), tier, "cat", SP)
        assert p["usage_tracking_config"].enabled
        t = p["inference_table_config"]
        assert (t.enabled, t.catalog_name, t.schema_name, t.table_name_prefix) == (True, "cat", "fraud_ops", prefix)
        assert p["rate_limits"] == [limit(calls, AiGatewayRateLimitKey.SERVICE_PRINCIPAL, SP)]


def test_other_tenants_limits_and_guardrails_are_kept_and_ours_replaced():
    other = limit(500, AiGatewayRateLimitKey.ENDPOINT)
    stale = limit(5, AiGatewayRateLimitKey.SERVICE_PRINCIPAL, SP)
    guard = AiGatewayGuardrails()
    p = CG.plan(AiGatewayConfig(rate_limits=[other, stale], guardrails=guard), "heavy", "cat", SP)
    assert p["rate_limits"] == [other, limit(30, AiGatewayRateLimitKey.SERVICE_PRINCIPAL, SP)]
    assert p["guardrails"] is guard


def test_refuses_to_move_another_catalogs_inference_table():
    taken = AiGatewayInferenceTableConfig(enabled=True, catalog_name="disputes_cat", schema_name="logs", table_name_prefix="x")
    with pytest.raises(CG.GatewayConflict):
        CG.plan(AiGatewayConfig(inference_table_config=taken), "fast", "cat", SP)
    ours = AiGatewayInferenceTableConfig(enabled=True, catalog_name="cat", schema_name="fraud_ops", table_name_prefix="inference_log_fast")
    assert CG.plan(AiGatewayConfig(inference_table_config=ours), "fast", "cat", SP)["inference_table_config"] == ours
