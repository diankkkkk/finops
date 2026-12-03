"""Job task: AI Gateway on the two model tiers the portfolio agent calls (FR-9, D6).

Each tier keeps usage tracking on, gets an inference table under fraud_ops (prefix inference_log_heavy or
inference_log_fast) and a per-minute rate limit for the agent SP (heavy 30, fast 120). The request tags
travel on every call (graph.request_tags). The tiers are pay-per-token endpoints other workspace tenants
also call, and put_ai_gateway replaces the whole config, so the plan keeps every existing guardrail,
fallback and rate limit for other principals, and refuses to move an inference table another catalog owns.
Prints the plan; writes only with --apply. No token or secret is involved (S1).
"""
import json
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.common import config  # noqa: E402

TIERS = {"heavy": {"prefix": "inference_log_heavy", "calls_per_minute": 30},
         "fast": {"prefix": "inference_log_fast", "calls_per_minute": 120}}


class GatewayConflict(RuntimeError):
    pass


def plan(current, tier, catalog, agent_sp):
    """put_ai_gateway keyword arguments for one tier, from its current AiGatewayConfig (or None)."""
    from databricks.sdk.service.serving import (AiGatewayInferenceTableConfig, AiGatewayRateLimit, AiGatewayRateLimitKey,
                                                AiGatewayRateLimitRenewalPeriod, AiGatewayUsageTrackingConfig)

    spec = TIERS[tier]
    table = current.inference_table_config if current else None
    if table and table.enabled and (table.catalog_name, table.schema_name, table.table_name_prefix) != (catalog, "fraud_ops", spec["prefix"]):
        raise GatewayConflict(f"{tier} tier already logs to {table.catalog_name}.{table.schema_name}.{table.table_name_prefix}*")
    others = [r for r in (current.rate_limits or [] if current else [])
              if not (r.key == AiGatewayRateLimitKey.SERVICE_PRINCIPAL and r.principal == agent_sp)]
    ours = AiGatewayRateLimit(calls=spec["calls_per_minute"], key=AiGatewayRateLimitKey.SERVICE_PRINCIPAL,
                              principal=agent_sp, renewal_period=AiGatewayRateLimitRenewalPeriod.MINUTE)
    return {"usage_tracking_config": AiGatewayUsageTrackingConfig(enabled=True),
            "inference_table_config": AiGatewayInferenceTableConfig(enabled=True, catalog_name=catalog, schema_name="fraud_ops",
                                                                    table_name_prefix=spec["prefix"]),
            "rate_limits": others + [ours],
            "guardrails": current.guardrails if current else None,
            "fallback_config": current.fallback_config if current else None}


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--llm-heavy-endpoint", required=True)
    ap.add_argument("--llm-fast-endpoint", required=True)
    ap.add_argument("--agent-sp-application-id", required=True)
    # Shared agent-job parameter (Rev 3 F8): the model service the runner calls. This job configures the endpoints'
    # own AI Gateway and does not use it.
    ap.add_argument("--llm-gateway-model", default="")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient()
    for tier, name in (("heavy", args.llm_heavy_endpoint), ("fast", args.llm_fast_endpoint)):
        kwargs = plan(w.serving_endpoints.get(name).ai_gateway, tier, catalog, args.agent_sp_application_id)
        print(f"GATEWAY {name} ({tier}) " + json.dumps({k: v.as_dict() if hasattr(v, "as_dict") else
                                                        [r.as_dict() for r in v] if isinstance(v, list) else v
                                                        for k, v in kwargs.items()}, default=str))
        if args.apply:
            w.serving_endpoints.put_ai_gateway(name, **{k: v for k, v in kwargs.items() if v is not None})
    print("GATEWAY applied" if args.apply else "GATEWAY plan only (no --apply)")


if __name__ == "__main__":
    main()
