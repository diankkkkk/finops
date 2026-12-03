#!/usr/bin/env python3
"""Seed finance_hub.ai_tokenomics: synthetic typed tables (from the wireframe),
LIVE views over system tables, and the dashboard_sections JSON payload.

Idempotent — safe to re-run. Config/auth via setup/common.py
(DATABRICKS_CONFIG_PROFILE / DATABRICKS_WAREHOUSE_ID / DATABRICKS_CATALOG / DATABRICKS_SCHEMA).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from setup.common import sql, fq, apply_cli_args  # noqa: E402
import payload_model as M  # noqa: E402

apply_cli_args()  # honor --warehouse-id / --catalog / --schema from job params
FQ = fq()


def q(s):
    return str(s).replace("'", "''")


def run(stmt):
    sql(stmt)


print("== schema ==")
run("CREATE SCHEMA IF NOT EXISTS %s COMMENT 'AI Spend Intelligence — AI tokenomics for Financial Services'" % FQ)

# ---------------------------------------------------------------- synthetic
print("== ai_spend_by_entity ==")
run("DROP TABLE IF EXISTS %s.ai_spend_by_entity" % FQ)
run("""CREATE TABLE %s.ai_spend_by_entity (
  name STRING, short STRING, kind STRING COMMENT 'lob (revenue line) or cc (cost centre)',
  spend_k DOUBLE COMMENT 'Monthly AI spend, $K', budget_k DOUBLE COMMENT 'Monthly AI budget, $K',
  mom_pct DOUBLE COMMENT 'Month-over-month growth %%', frontier_pct DOUBLE COMMENT 'Share of spend on frontier models %%',
  attribution STRING COMMENT 'How spend is attributed to this entity'
) COMMENT 'AI spend vs budget by line of business / cost centre (the group AI cost spine)'""" % FQ)
vals = ",".join("('%s','%s','%s',%s,%s,%s,%s,'%s')" % (
    q(r["name"]), q(r["short"]), r["kind"], r["spend"], r["budget"], r["mom"], r["frontier"], q(r["attr"])) for r in M.TAX)
run("INSERT INTO %s.ai_spend_by_entity VALUES %s" % (FQ, vals))

print("== group_opex ==")
run("DROP TABLE IF EXISTS %s.group_opex" % FQ)
run("""CREATE TABLE %s.group_opex (
  category STRING, month STRING, value_m DOUBLE COMMENT 'Opex, $M', is_ai_platform BOOLEAN
) COMMENT 'Group operating expense by category and month ($M); AI Platform flagged'""" % FQ)
rows = []
for s in M.OPEX_STACKS:
    for i, mo in enumerate(M.MONTHS):
        rows.append("('%s','%s',%s,%s)" % (q(s["name"]), mo, s["values"][i], "true" if s.get("hot") else "false"))
run("INSERT INTO %s.group_opex VALUES %s" % (FQ, ",".join(rows)))

print("== ai_spend_trend ==")
run("DROP TABLE IF EXISTS %s.ai_spend_trend" % FQ)
run("CREATE TABLE %s.ai_spend_trend (month STRING, ai_spend_k DOUBLE COMMENT 'Total group AI spend, $K') COMMENT 'Monthly group AI spend trend ($K)'" % FQ)
run("INSERT INTO %s.ai_spend_trend VALUES %s" % (FQ, ",".join("('%s',%s)" % (M.MONTHS[i], M.AI_TREND[i]) for i in range(len(M.MONTHS)))))

print("== group_revenue ==")
run("DROP TABLE IF EXISTS %s.group_revenue" % FQ)
run("CREATE TABLE %s.group_revenue (month STRING, revenue_m DOUBLE COMMENT 'Group revenue, $M') COMMENT 'Monthly group revenue ($M)'" % FQ)
run("INSERT INTO %s.group_revenue VALUES %s" % (FQ, ",".join("('%s',%s)" % (M.MONTHS[i], M.REVENUE[i]) for i in range(len(M.MONTHS)))))

print("== model_provider_mix ==")
run("DROP TABLE IF EXISTS %s.model_provider_mix" % FQ)
run("""CREATE TABLE %s.model_provider_mix (
  tier STRING COMMENT 'frontier or open', name STRING, short STRING, share DOUBLE COMMENT 'Share within tier', color STRING
) COMMENT 'Model provider mix: frontier split 3 ways, open-weight split 2 ways'""" % FQ)
pv = [("frontier", p) for p in M.FRONTIER] + [("open", p) for p in M.NONFRONTIER]
run("INSERT INTO %s.model_provider_mix VALUES %s" % (FQ, ",".join(
    "('%s','%s','%s',%s,'%s')" % (t, q(p["name"]), q(p["short"]), p["share"], p["color"]) for t, p in pv)))

print("== platform_surface_mix ==")
run("DROP TABLE IF EXISTS %s.platform_surface_mix" % FQ)
run("CREATE TABLE %s.platform_surface_mix (surface STRING, share DOUBLE, color STRING) COMMENT 'AI platform surface mix (share of AI spend by Databricks surface)'" % FQ)
run("INSERT INTO %s.platform_surface_mix VALUES %s" % (FQ, ",".join(
    "('%s',%s,'%s')" % (q(s["name"]), s["share"], s["color"]) for s in M.SURFACES)))

print("== provider_concentration_risk ==")
run("DROP TABLE IF EXISTS %s.provider_concentration_risk" % FQ)
run("""CREATE TABLE %s.provider_concentration_risk (
  entity STRING, initiative STRING, provider STRING,
  concentration_pct DOUBLE COMMENT '%% of the initiative''s AI calls on a single provider', exposure STRING COMMENT 'Business exposure if that provider fails'
) COMMENT 'Provider concentration risk by initiative (single-provider dependency)'""" % FQ)
run("INSERT INTO %s.provider_concentration_risk VALUES %s" % (FQ, ",".join(
    "('%s','%s','%s',%s,'%s')" % (q(r["entity"]), q(r["init"].replace("&amp;", "&")), q(r["prov"]), r["p"], q(r["exp"])) for r in M.RISK)))

print("== cost_center_allocation ==")
run("DROP TABLE IF EXISTS %s.cost_center_allocation" % FQ)
run("""CREATE TABLE %s.cost_center_allocation (
  cost_center STRING, basis STRING COMMENT 'Chargeback driver Finance already uses',
  retail DOUBLE, commercial DOUBLE, institutional DOUBLE, payments DOUBLE, pc_life DOUBLE
) COMMENT 'Cost-centre to LOB allocation shares (sum to 1 across the 5 LOBs)'""" % FQ)
crows = []
for cc in M.CCS:
    a = M.ALLOC[cc["name"]]
    crows.append("('%s','%s',%s)" % (q(cc["name"]), q(a["basis"]), ",".join(str(s) for s in a["shares"])))
run("INSERT INTO %s.cost_center_allocation VALUES %s" % (FQ, ",".join(crows)))

print("== lob_financials ==")
run("DROP TABLE IF EXISTS %s.lob_financials" % FQ)
run("""CREATE TABLE %s.lob_financials (
  lob STRING, revenue_m DOUBLE COMMENT 'Monthly revenue, $M', opex_m DOUBLE COMMENT 'Monthly opex, $M',
  run_share DOUBLE COMMENT 'Share of net AI spend that is run-the-bank (BAU)'
) COMMENT 'Per-LOB monthly financials and run/change split of AI spend'""" % FQ)
run("INSERT INTO %s.lob_financials VALUES %s" % (FQ, ",".join(
    "('%s',%s,%s,%s)" % (q(lob["name"]), M.LOBFIN[lob["name"]]["revenue"], M.LOBFIN[lob["name"]]["opex"], M.LOBFIN[lob["name"]]["runShare"]) for lob in M.LOBS)))

print("== headcount_by_entity ==")
run("DROP TABLE IF EXISTS %s.headcount_by_entity" % FQ)
run("""CREATE TABLE %s.headcount_by_entity (
  name STRING, short STRING, kind STRING COMMENT 'lob (revenue line) or cc (cost centre)',
  hc_budget INT COMMENT 'Planned/budgeted headcount, FTE', hc_forecast INT COMMENT 'Forecast headcount, FTE',
  hc_actual INT COMMENT 'Current actual headcount, FTE', cost_per_fte_k DOUBLE COMMENT 'Fully-loaded annual cost per FTE, $K',
  people_cost_mo_k DOUBLE COMMENT 'Fully-loaded workforce cost for this unit, $K/month',
  ai_spend_k DOUBLE COMMENT 'Monthly AI spend for this unit, $K'
) COMMENT 'Workday-style headcount plan vs actual by org unit, with fully-loaded people cost and AI spend — the workforce-leverage spine'""" % FQ)
_tax_by = {r["name"]: r for r in M.TAX}
hvals = []
for _name, _h in M.HEADCOUNT.items():
    _r = _tax_by[_name]
    _pc = M.people_cost_mo_k(_h["actual"], _h["cost_k"])
    hvals.append("('%s','%s','%s',%d,%d,%d,%s,%s,%s)" % (
        q(_name), q(_r["short"]), _r["kind"], _h["budget"], _h["forecast"], _h["actual"],
        _h["cost_k"], round(_pc, 1), _r["spend"]))
run("INSERT INTO %s.headcount_by_entity VALUES %s" % (FQ, ",".join(hvals)))

# ------------------------------------------------------------------- views
print("== LIVE views ==")
run("""CREATE OR REPLACE VIEW %s.v_provider_mix
COMMENT 'LIVE: external model spend share by provider (system.ai_gateway.external_model_spend)'
AS SELECT usage_metadata.provider AS provider, round(sum(usage_quantity),6) AS spend_units, count(*) AS calls
FROM system.ai_gateway.external_model_spend WHERE usage_metadata.provider IS NOT NULL GROUP BY 1 ORDER BY spend_units DESC""" % FQ)

run("""CREATE OR REPLACE VIEW %s.v_model_roster
COMMENT 'LIVE: external models in use with call counts (system.ai_gateway.external_model_spend)'
AS SELECT usage_metadata.model AS model, usage_metadata.provider AS provider, count(*) AS calls
FROM system.ai_gateway.external_model_spend WHERE usage_metadata.model IS NOT NULL GROUP BY 1,2 ORDER BY calls DESC""" % FQ)

run("""CREATE OR REPLACE VIEW %s.v_surface_mix
COMMENT 'LIVE: last-30d DBU share mapped to AI platform surfaces (system.billing.usage)'
AS SELECT surface, round(sum(dbus),1) AS dbus FROM (
  SELECT CASE billing_origin_product
           WHEN 'MODEL_SERVING' THEN 'AI Gateway (external routing)'
           WHEN 'AI_FUNCTIONS'  THEN 'AI Functions'
           WHEN 'VECTOR_SEARCH' THEN 'Vector Search'
           WHEN 'GENIE'         THEN 'Genie / AI-BI'
           WHEN 'APPS'          THEN 'Agents & MCP'
         END AS surface, usage_quantity AS dbus
  FROM system.billing.usage
  WHERE usage_date >= current_date() - INTERVAL 30 DAYS
    AND billing_origin_product IN ('MODEL_SERVING','AI_FUNCTIONS','VECTOR_SEARCH','GENIE','APPS')
) t WHERE surface IS NOT NULL GROUP BY surface ORDER BY dbus DESC""" % FQ)

run("""CREATE OR REPLACE VIEW %s.v_telemetry
COMMENT 'LIVE: recent model-serving request volume (system.serving.endpoint_usage)'
AS SELECT count(*) AS requests_3d, count(DISTINCT served_entity_id) AS endpoints,
       count(DISTINCT date(request_time)) AS days
FROM system.serving.endpoint_usage WHERE request_time >= current_date() - INTERVAL 3 DAYS""" % FQ)

# ------------------------------------------------------ dashboard_sections
print("== dashboard_sections ==")
run("""CREATE TABLE IF NOT EXISTS %s.dashboard_sections (
  section STRING, payload STRING, updated_at TIMESTAMP
) USING DELTA COMMENT 'AI Spend Intelligence — one JSON payload row per dashboard section'""" % FQ)
data = M.compute()
run("DELETE FROM %s.dashboard_sections" % FQ)
for sec in M.SECTION_KEYS:
    payload = json.dumps(data[sec])
    sql("INSERT INTO %s.dashboard_sections (section, payload, updated_at) VALUES (:sec, :payload, current_timestamp())" % FQ,
        params=[{"name": "sec", "value": sec, "type": "STRING"},
                {"name": "payload", "value": payload, "type": "STRING"}])
    print("  seeded %-10s (%d bytes)" % (sec, len(payload)))

# ------------------------------------------------------------------- verify
tbls = sql("SELECT table_name, table_type FROM %s.information_schema.tables WHERE table_schema='%s' ORDER BY table_name" % (M.__dict__ and FQ.split('.')[0], FQ.split('.')[1]))
print("objects:", [(t[0], t[1]) for t in tbls])
print("DONE")
