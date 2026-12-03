#!/usr/bin/env python3
"""Build the Demo 1 Genie space payload (Market Research)."""
import sys, json, os
# genie_space_builder ships with the fe-vibe / fe-internal-tools plugin. Point
# GENIE_BUILDER_PATH at its genie-rooms/resources dir (the default is the local
# fe-vibe plugin cache); or drop that module on PYTHONPATH another way.
sys.path.insert(0, os.environ.get(
    "GENIE_BUILDER_PATH",
    os.path.expanduser("~/.claude/plugins/cache/fe-vibe/fe-internal-tools/1.4.4/skills/genie-rooms/resources"),
))
from genie_space_builder import GenieSpaceBuilder

CAT = os.environ.get("APP_CATALOG", "ray_serverless_catalog")
SCHEMA = os.environ.get("APP_SCHEMA", "research_demand_intelligence")
WH = os.environ.get("APP_WAREHOUSE_ID", "")
# Workspace folder the Genie space is created under — set to your user/team path.
GENIE_PARENT_PATH = os.environ.get("GENIE_PARENT_PATH", "/Workspace/Shared")

space = GenieSpaceBuilder(
    title="ACME — Market Research Genie",
    description="Equity research analyst assistant over ACME coverage universe, "
                "client flow, materiality flags, and citation-linked filing findings.",
    warehouse_id=WH,
)
space.set_instructions(
    "You support ACME equity research analysts. 'Covenant headroom' lives in materiality_flags "
    "(kpi_name='covenant_headroom'); a compression is material when abs(pct_change) exceeds "
    "materiality_threshold. 'Net client flow' and 'net-sell sessions' come from internal_flow_signal "
    "(negative net_client_flow_mm = net selling; session_count = consecutive same-direction sessions). "
    "Join coverage on covered_universe.company_id. Always state the company ticker and the period. "
    "When citing a filing finding, include doc_title and paragraph_idx from doc_intelligence."
)
for t in ["covered_universe", "internal_flow_signal", "materiality_flags",
          "doc_intelligence", "client_portfolio_exposure"]:
    space.add_table(f"{CAT}.{SCHEMA}.{t}")

space.add_example_sql(
    title="Covered names with covenant headroom compression > 20%",
    sql=(f"SELECT u.ticker, u.company_name, m.prior_quarter_value, m.current_value, m.pct_change "
         f"FROM {CAT}.{SCHEMA}.materiality_flags m "
         f"JOIN {CAT}.{SCHEMA}.covered_universe u ON u.company_id = m.company_id "
         f"WHERE m.kpi_name = 'covenant_headroom' AND abs(m.pct_change) > 20 "
         f"ORDER BY m.pct_change ASC"),
)
space.add_example_sql(
    title="Names with 3+ consecutive net-sell sessions",
    sql=(f"SELECT u.ticker, u.company_name, max(f.session_count) AS streak "
         f"FROM {CAT}.{SCHEMA}.internal_flow_signal f "
         f"JOIN {CAT}.{SCHEMA}.covered_universe u ON u.company_id = f.company_id "
         f"WHERE f.net_client_flow_mm < 0 "
         f"GROUP BY u.ticker, u.company_name HAVING max(f.session_count) >= 3"),
)
space.add_benchmark(
    "Which of my covered names had covenant headroom compress more than 20% this quarter?",
    response_format="SQL",
    expected_response=(f"SELECT u.ticker, u.company_name, m.prior_quarter_value, m.current_value, m.pct_change "
                       f"FROM {CAT}.{SCHEMA}.materiality_flags m "
                       f"JOIN {CAT}.{SCHEMA}.covered_universe u ON u.company_id = m.company_id "
                       f"WHERE m.kpi_name = 'covenant_headroom' AND abs(m.pct_change) > 20"),
)
space.add_benchmark(
    "Which covered names have had 3 consecutive net-sell sessions in client flow?",
    response_format="SQL",
    expected_response=(f"SELECT u.ticker, u.company_name, max(f.session_count) AS streak "
                       f"FROM {CAT}.{SCHEMA}.internal_flow_signal f "
                       f"JOIN {CAT}.{SCHEMA}.covered_universe u ON u.company_id = f.company_id "
                       f"WHERE f.net_client_flow_mm < 0 GROUP BY 1,2 HAVING max(f.session_count) >= 3"),
)
space.validate()

# The export proto requires id-sorted lists; sort known list fields recursively.
def sort_by_id(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, list) and v and all(isinstance(e, dict) and "id" in e for e in v):
                v.sort(key=lambda e: str(e["id"]))
            sort_by_id(v)
    elif isinstance(obj, list):
        for e in obj:
            sort_by_id(e)
    return obj

inner = sort_by_id(space.to_dict())

payload = {
    "title": "ACME — Market Research Genie",
    "description": ("Equity research analyst assistant over ACME coverage universe, client flow "
                    "client flow, materiality flags, and citation-linked filing findings."),
    "parent_path": GENIE_PARENT_PATH,
    "warehouse_id": WH,
    "serialized_space": json.dumps(inner),   # inner serialized space (JSON-encoded string)
}
with open("/tmp/create_genie_space.json", "w") as f:
    json.dump(payload, f)
print("payload keys:", list(payload.keys()))
