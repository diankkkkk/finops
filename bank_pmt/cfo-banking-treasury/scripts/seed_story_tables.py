#!/usr/bin/env python3
"""Seed the Genie "story" data: dated history, settlement events, flows,
hedges and decisions — so questions like "when did we cross the 40% ceiling?"
have data to stand on.

Layout: deterministic *_base tables store day/week/second OFFSETS; the
Genie-facing objects are VIEWS with the original names that resolve those
offsets against current_date() / current_timestamp() at query time. Dates
therefore float on their own — there is nothing to rerun before a demo.
Run this script once (or again only if you change the story itself).

Everything reconciles to the canonical numbers in dashboard_sections:
  - deposit_balances_daily: last 7 days == the Command Center trend arrays
    (uninsured 39.7 -> 40.6, total 62.9 -> 62.5B); the first close at or
    above the 40% ceiling is always current_date() - 4.
  - liquidity_metrics_daily: ends LCR 130.9 (prior day 131.5), NSFR 114.5,
    HQLA 13.8B, 30d net outflow 10.54B.
  - fed_settlement_events: exactly 14,382 rows "today" (the events-today
    tile); per-rail counts/values == the payment-rails panel; the pinned
    last event (+$12.4M Fedwire credit) always reads current_timestamp()
    minus 0.4s — base events sit in the 00:00-08:00 overnight window so the
    pinned row stays the latest during any working-hours demo.
  - deposit_relationship_flows: latest week net == top_depositors.wow_change_m;
    Meridian / Cascade / Harbor Point accelerate out over the final 3 weeks.
  - hedge_positions / alco_decisions: the $1.5B received-fixed overlay
    (DEC-118) and the decision log incl. retention pricing (DEC-117).
  - reg_capital_metrics: converted from a table to a view whose as_of_date
    is always current_date() (values preserved from the live row).

Run: python3 scripts/seed_story_tables.py
Config + auth come from setup/common.py (env-overridable: DATABRICKS_CONFIG_PROFILE /
DATABRICKS_WAREHOUSE_ID / TREASURY_CATALOG / TREASURY_SCHEMA).
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from setup.common import sql, catalog, schema  # noqa: E402

CAT, SCH = catalog(), schema()
FQ = "%s.%s" % (CAT, SCH)
SEED = 20260731


def q(s):
    return s.replace("'", "''")


def drop_any(name):
    """Drop `name` whether it currently exists as a table or a view."""
    rows = sql("SELECT table_type FROM %s.information_schema.tables "
               "WHERE table_schema = '%s' AND table_name = '%s'" % (CAT, SCH, name))
    if not rows:
        return
    if rows[0][0] == "VIEW":
        sql("DROP VIEW IF EXISTS %s.%s" % (FQ, name))
    else:
        sql("DROP TABLE IF EXISTS %s.%s" % (FQ, name))


# ---------------------------------------------------------------------------
# 1. deposit_balances_daily — 90 daily closes ending on the tile numbers
# ---------------------------------------------------------------------------
def seed_deposit_daily():
    rnd = random.Random(SEED)
    tail_pct = [39.7, 39.9, 40.1, 40.2, 40.4, 40.5, 40.6]     # days_ago 6..0 (tiles)
    tail_tot = [62.9, 62.8, 62.7, 62.6, 62.6, 62.5, 62.5]
    rows = []
    for i in range(89, -1, -1):
        if i <= 6:
            u = tail_pct[6 - i]
            t = tail_tot[6 - i]
        elif i <= 21:  # the creep begins ~3 weeks out: 39.45 -> 39.65
            frac = (21 - i) / 15.0
            u = round(39.45 + 0.20 * frac + rnd.uniform(-0.04, 0.04), 2)
            t = round(63.00 - 0.10 * frac + rnd.uniform(-0.05, 0.05), 2)
        else:          # stable regime: ~39.3, drifting from 63.25
            frac = (89 - i) / 68.0
            u = round(39.25 + 0.20 * frac + rnd.uniform(-0.06, 0.06), 2)
            u = min(u, 39.55)
            t = round(63.25 - 0.25 * frac + rnd.uniform(-0.06, 0.06), 2)
        core = round(79.0 - 0.8 * ((89 - i) / 89.0) + rnd.uniform(-0.05, 0.05), 1)
        if i == 0:
            core = 78.2  # deposit-stability panel
        unins_b = round(t * u / 100.0, 2)
        rows.append("(%d, %.2f, %.2f, %.2f, %.2f, %.2f, %.1f, 40.0)"
                    % (i, t, round(t - unins_b, 2), unins_b, round(100 - u, 2), u, core))
    sql("DROP TABLE IF EXISTS %s.deposit_balances_daily_base" % FQ)
    sql("""CREATE TABLE %s.deposit_balances_daily_base (
  days_ago INT, total_deposits_b DOUBLE, insured_b DOUBLE, uninsured_b DOUBLE,
  insured_pct DOUBLE, uninsured_pct DOUBLE, core_pct DOUBLE, uninsured_ceiling_pct DOUBLE
) COMMENT 'offset-keyed source for the deposit_balances_daily view'""" % FQ)
    sql("INSERT INTO %s.deposit_balances_daily_base VALUES %s" % (FQ, ",".join(rows)))
    drop_any("deposit_balances_daily")
    sql("""CREATE VIEW %s.deposit_balances_daily (
  as_of_date COMMENT 'daily close',
  total_deposits_b COMMENT 'total deposits, $B',
  insured_b COMMENT 'FDIC-insured balance, $B',
  uninsured_b COMMENT 'uninsured balance, $B',
  insured_pct,
  uninsured_pct COMMENT 'uninsured share of deposits (%%) - compare to uninsured_ceiling_pct',
  core_pct COMMENT 'core (sticky) deposit share (%%)',
  uninsured_ceiling_pct COMMENT 'board policy ceiling on uninsured mix (40%%)'
) COMMENT 'Daily deposit balances and mix, trailing 90 days ending today. Source for trend questions and for when the uninsured mix crossed the 40%% policy ceiling (first daily close at or above 40).'
AS SELECT date_sub(current_date(), days_ago), total_deposits_b, insured_b, uninsured_b,
          insured_pct, uninsured_pct, core_pct, uninsured_ceiling_pct
   FROM %s.deposit_balances_daily_base""" % (FQ, FQ))
    cross = sql("SELECT MIN(as_of_date), DATEDIFF(current_date(), MIN(as_of_date)) FROM %s.deposit_balances_daily WHERE uninsured_pct >= uninsured_ceiling_pct" % FQ)
    print("deposit_balances_daily: view over 90 rows | ceiling crossed:", cross[0])


# ---------------------------------------------------------------------------
# 2. liquidity_metrics_daily — LCR/NSFR/HQLA closes ending on the tiles
# ---------------------------------------------------------------------------
def seed_liquidity_daily():
    rnd = random.Random(SEED + 1)
    rows = []
    for i in range(89, -1, -1):
        if i == 0:
            lcr, nsfr, hqla = 130.9, 114.5, 13.8
        elif i == 1:
            lcr, nsfr, hqla = 131.5, 114.6, 13.79
        elif i <= 21:
            frac = (21 - i) / 20.0
            lcr = round(132.1 - 0.6 * frac + rnd.uniform(-0.15, 0.15), 1)
            nsfr = round(114.9 - 0.3 * frac + rnd.uniform(-0.08, 0.08), 1)
            hqla = round(13.72 + 0.06 * frac + rnd.uniform(-0.03, 0.03), 2)
        else:
            frac = (89 - i) / 68.0
            lcr = round(133.4 - 1.3 * frac + rnd.uniform(-0.2, 0.2), 1)
            nsfr = round(115.7 - 0.8 * frac + rnd.uniform(-0.1, 0.1), 1)
            hqla = round(13.55 + 0.17 * frac + rnd.uniform(-0.04, 0.04), 2)
        rows.append("(%d, %.1f, %.1f, %.2f, %.2f, 100.0)"
                    % (i, lcr, nsfr, hqla, round(hqla / (lcr / 100.0), 2)))
    sql("DROP TABLE IF EXISTS %s.liquidity_metrics_daily_base" % FQ)
    sql("""CREATE TABLE %s.liquidity_metrics_daily_base (
  days_ago INT, lcr_pct DOUBLE, nsfr_pct DOUBLE, hqla_b DOUBLE,
  net_cash_outflow_30d_b DOUBLE, lcr_floor_pct DOUBLE
) COMMENT 'offset-keyed source for the liquidity_metrics_daily view'""" % FQ)
    sql("INSERT INTO %s.liquidity_metrics_daily_base VALUES %s" % (FQ, ",".join(rows)))
    drop_any("liquidity_metrics_daily")
    sql("""CREATE VIEW %s.liquidity_metrics_daily (
  as_of_date COMMENT 'daily close',
  lcr_pct COMMENT 'Liquidity Coverage Ratio (%%)',
  nsfr_pct COMMENT 'Net Stable Funding Ratio (%%)',
  hqla_b COMMENT 'post-haircut HQLA, $B',
  net_cash_outflow_30d_b COMMENT '30-day net cash outflow, $B (HQLA / LCR)',
  lcr_floor_pct COMMENT 'regulatory floor (100%%)'
) COMMENT 'Daily liquidity ratio closes, trailing 90 days ending today. Use for LCR/NSFR/HQLA trend questions.'
AS SELECT date_sub(current_date(), days_ago), lcr_pct, nsfr_pct, hqla_b,
          net_cash_outflow_30d_b, lcr_floor_pct
   FROM %s.liquidity_metrics_daily_base""" % (FQ, FQ))
    print("liquidity_metrics_daily: view over 90 rows | today:",
          sql("SELECT lcr_pct, nsfr_pct, hqla_b FROM %s.liquidity_metrics_daily ORDER BY as_of_date DESC LIMIT 1" % FQ)[0])


# ---------------------------------------------------------------------------
# 3. fed_settlement_events — 14,382 rows "today"; last event pinned to now-0.4s
# ---------------------------------------------------------------------------
RAILS = {  # rail: (count, gross value $B, min, max, mode) — matches payment_rails
    "Fedwire": (1980, 9.10, 25_000, 150_000_000, 2_500_000),
    "ACH":     (11502, 1.74, 1_000, 5_000_000, 90_000),
    "FedNow":  (512, 0.31, 2_000, 1_000_000, 450_000),
    "RTP":     (388, 0.22, 2_000, 1_000_000, 420_000),
}
MARQUEE = [
    ("Fedwire", "out", 310_000_000, "FHLB Des Moines", "Advance repayment at maturity"),
    ("Fedwire", "in", 275_000_000, "DTC settlement", "UST maturity proceeds - Fedwire Securities"),
    ("Fedwire", "out", 240_000_000, "JPMorgan Chase (correspondent)", "Correspondent funding sweep"),
    ("Fedwire", "in", 198_000_000, "Citibank NA (correspondent)", "Correspondent balance return"),
    ("Fedwire", "out", 4_200_000, "Meridian Health Systems", "Institutional MMDA withdrawal - relationship rotating out"),
    ("Fedwire", "out", 2_900_000, "Cascade Freight & Logistics", "Institutional MMDA withdrawal - relationship rotating out"),
    ("Fedwire", "out", 1_800_000, "Harbor Point Capital", "Institutional MMDA withdrawal - relationship rotating out"),
]
LAST_EVENT = ("Fedwire", "in", 12_400_000, "Ironbridge Manufacturing Group", "Operating account inflow")
CPTYS = ["Wells Fargo (correspondent)", "US Bank (correspondent)", "PNC Bank", "Truist",
         "Fifth Third Bank", "CLS Bank settlement", "Retail sweep program", "Northgate Technologies",
         "Ridgeline Energy Partners", "Lakeshore University", "City of Fairview", "Regional payroll batch",
         "Merchant acquiring settlement", "Bluestem Grocers", "Summit Ridge Insurance", "Card network settlement"]
# overnight master-account path (hours 0-8; the pinned last event carries 3.20)
BALANCE_PATH = [(0.0, 3.05), (2.0, 3.04), (4.0, 3.02), (6.0, 3.03), (8.0, 3.02)]
END_H = 8.0  # base events live in the 00:00-08:00 window


def _path_balance(h):
    for (h0, b0), (h1, b1) in zip(BALANCE_PATH, BALANCE_PATH[1:]):
        if h0 <= h <= h1:
            return b0 + (b1 - b0) * (h - h0) / (h1 - h0)
    return BALANCE_PATH[-1][1]


def seed_settlement_events():
    rnd = random.Random(SEED + 2)
    events = []  # [hours, rail, direction, amount, counterparty, memo]
    for rail, dirn, amt, cpty, memo in MARQUEE:
        events.append([rnd.uniform(0.5, END_H - 0.3), rail, dirn, float(amt), cpty, memo])
    for rail, (count, gross_b, lo, hi, mode) in RAILS.items():
        n_special = sum(1 for m in MARQUEE if m[0] == rail) + (1 if rail == LAST_EVENT[0] else 0)
        amts = []
        for _ in range(count - n_special):
            a = rnd.lognormvariate(0, 1.1) * mode
            amts.append(min(max(a, lo), hi))
        special_sum = sum(m[2] for m in MARQUEE if m[0] == rail) + (LAST_EVENT[2] if rail == LAST_EVENT[0] else 0)
        scale = (gross_b * 1e9 - special_sum) / sum(amts)
        for a in amts:
            h = rnd.triangular(0.0, END_H, END_H * 0.7)
            dirn = "in" if rnd.random() < 0.51 else "out"
            events.append([h, rail, dirn, round(a * scale, 2), rnd.choice(CPTYS),
                           "%s %s" % (rail, "credit" if dirn == "in" else "debit")])

    def net():
        return sum(e[3] if e[2] == "in" else -e[3] for e in events) + LAST_EVENT[2]
    ach = [e for e in events if e[1] == "ACH"]
    tries = 0
    while abs(net() - 180e6) > 30e6 and tries < 200000:  # +$180M-from-open tile
        e = rnd.choice(ach)
        want_in = net() < 180e6
        if (e[2] == "in") != want_in:
            e[2] = "in" if want_in else "out"
        tries += 1

    events.sort(key=lambda e: e[0])
    rows = []
    for idx, (h, rail, dirn, amt, cpty, memo) in enumerate(events, start=1):
        bal = round(_path_balance(h) + rnd.uniform(-0.004, 0.004), 3)
        rows.append("(%d, %d, false, '%s', '%s', %.2f, '%s', '%s', %.3f)"
                    % (idx, int(h * 3600), rail, dirn, amt, q(cpty), q(memo), bal))
    rows.append("(%d, %d, true, '%s', '%s', %.2f, '%s', '%s', 3.200)"
                % (len(events) + 1, int(END_H * 3600), LAST_EVENT[0], LAST_EVENT[1],
                   float(LAST_EVENT[2]), q(LAST_EVENT[3]), q(LAST_EVENT[4])))

    sql("DROP TABLE IF EXISTS %s.fed_settlement_events_base" % FQ)
    sql("""CREATE TABLE %s.fed_settlement_events_base (
  event_id BIGINT, seconds_into_day INT, is_last_event BOOLEAN, rail STRING,
  direction STRING, amount_usd DOUBLE, counterparty STRING, memo STRING, position_after_b DOUBLE
) COMMENT 'offset-keyed source for the fed_settlement_events view'""" % FQ)
    for i in range(0, len(rows), 2000):
        sql("INSERT INTO %s.fed_settlement_events_base VALUES %s" % (FQ, ",".join(rows[i:i + 2000])))
    drop_any("fed_settlement_events")
    sql("""CREATE VIEW %s.fed_settlement_events (
  event_id,
  event_ts COMMENT 'settlement event timestamp, today',
  rail COMMENT 'Fedwire / FedNow / RTP / ACH',
  direction COMMENT 'in = credit to the master account, out = debit',
  amount_usd COMMENT 'gross event amount, USD',
  counterparty,
  memo,
  position_after_b COMMENT 'Fed master-account position observed at event time, $B'
) COMMENT 'Todays real-time settlement event stream on the Fed master account. Row count equals the Command Center events-today counter; per-rail counts and gross values match the payment-rails panel; the latest row is the last-event tile (always ~0.4s ago).'
AS SELECT event_id,
       CASE WHEN is_last_event THEN current_timestamp() - INTERVAL '0.4' SECOND
            ELSE timestampadd(SECOND, seconds_into_day, cast(current_date() AS timestamp)) END,
       rail, direction, amount_usd, counterparty, memo, position_after_b
   FROM %s.fed_settlement_events_base""" % (FQ, FQ))
    print("fed_settlement_events:", sql("SELECT COUNT(*), ROUND(SUM(CASE WHEN direction='in' THEN amount_usd ELSE -amount_usd END)/1e6,0) FROM %s.fed_settlement_events" % FQ)[0],
          "| by rail:", sql("SELECT rail, COUNT(*), ROUND(SUM(amount_usd)/1e9,2) FROM %s.fed_settlement_events GROUP BY rail ORDER BY rail" % FQ))
    print("latest event:", sql("SELECT rail, direction, amount_usd, counterparty, CAST(event_ts AS STRING) FROM %s.fed_settlement_events ORDER BY event_ts DESC LIMIT 1" % FQ)[0])


# ---------------------------------------------------------------------------
# 4. deposit_relationship_flows — 8 weekly nets per top-20 relationship
# ---------------------------------------------------------------------------
RAMP = {  # accelerating outflows for the three rotating-out names (weeks_ago 7..0)
    "Meridian Health Systems":      [0.3, 0.1, -0.4, 0.2, -2.0, -5.5, -9.0, -12.0],
    "Cascade Freight & Logistics":  [0.2, -0.1, 0.3, 0.0, -1.2, -3.5, -6.0, -8.5],
    "Harbor Point Capital":         [0.1, 0.2, -0.2, 0.1, -0.8, -2.5, -4.0, -6.0],
}


def seed_relationship_flows():
    rnd = random.Random(SEED + 3)
    tops = sql("SELECT relationship, segment, balance_m, wow_change_m FROM %s.top_depositors ORDER BY depositor_rank" % FQ)
    rows = []
    for rel, seg, bal, wow in tops:
        bal, wow = float(bal), float(wow)
        for wk in range(7, -1, -1):
            if rel in RAMP:
                net = RAMP[rel][7 - wk]
            elif wk == 0:
                net = wow  # latest week ties to top_depositors exactly
            else:
                net = round(rnd.uniform(-0.6, 0.7), 1)
            churn = round(bal * rnd.uniform(0.03, 0.08), 1)
            outfl = round(churn + max(0.0, -net), 1)
            infl = round(outfl + net, 1)
            rows.append("(%d, '%s', '%s', %.1f, %.1f, %.1f)" % (wk, q(rel), q(seg), infl, outfl, round(net, 1)))
    sql("DROP TABLE IF EXISTS %s.deposit_relationship_flows_base" % FQ)
    sql("""CREATE TABLE %s.deposit_relationship_flows_base (
  weeks_ago INT, relationship STRING, segment STRING,
  inflow_m DOUBLE, outflow_m DOUBLE, net_m DOUBLE
) COMMENT 'offset-keyed source for the deposit_relationship_flows view'""" % FQ)
    sql("INSERT INTO %s.deposit_relationship_flows_base VALUES %s" % (FQ, ",".join(rows)))
    drop_any("deposit_relationship_flows")
    sql("""CREATE VIEW %s.deposit_relationship_flows (
  week_ending COMMENT 'week ending (latest week ends today)',
  relationship COMMENT 'top-20 institutional depositor relationship',
  segment,
  inflow_m COMMENT 'gross inflows, $M',
  outflow_m COMMENT 'gross outflows, $M',
  net_m COMMENT 'net flow, $M; negative = outflow. Latest week equals top_depositors.wow_change_m'
) COMMENT 'Weekly deposit flows by top-20 relationship, trailing 8 weeks. Shows the three overpriced rotating-out names (Meridian Health Systems, Cascade Freight & Logistics, Harbor Point Capital) accelerating out over the final three weeks.'
AS SELECT date_sub(current_date(), 7 * weeks_ago), relationship, segment, inflow_m, outflow_m, net_m
   FROM %s.deposit_relationship_flows_base""" % (FQ, FQ))
    print("deposit_relationship_flows: view over %s rows | latest week movers:" %
          sql("SELECT COUNT(*) FROM %s.deposit_relationship_flows" % FQ)[0][0],
          sql("SELECT relationship, net_m FROM %s.deposit_relationship_flows WHERE week_ending = current_date() ORDER BY net_m LIMIT 4" % FQ))


# ---------------------------------------------------------------------------
# 5. hedge_positions + 6. alco_decisions (both float via views)
# ---------------------------------------------------------------------------
def seed_hedges_and_decisions():
    sql("DROP TABLE IF EXISTS %s.hedge_positions_base" % FQ)
    sql("""CREATE TABLE %s.hedge_positions_base (
  trade_id STRING, instrument STRING, pay_leg STRING, receive_leg STRING,
  notional_m DOUBLE, fixed_rate_pct DOUBLE, floats_with_today BOOLEAN,
  trade_date_abs DATE, effective_date_abs DATE, maturity_date_abs DATE,
  dv01_usd_per_bp DOUBLE, hedge_objective STRING, status STRING, linked_decision STRING
) COMMENT 'source for the hedge_positions view; floats_with_today rows are dated off current_date()'""" % FQ)
    sql("""INSERT INTO {fq}.hedge_positions_base VALUES
('SWP-2201','Interest rate swap','SOFR (float)','Fixed 3.62%',600,3.62,true,NULL,NULL,NULL,276000,'Defend NIM vs rate cuts - asset-sensitive book','Active','DEC-118'),
('SWP-2202','Interest rate swap','SOFR (float)','Fixed 3.60%',500,3.60,true,NULL,NULL,NULL,230000,'Defend NIM vs rate cuts - asset-sensitive book','Active','DEC-118'),
('SWP-2203','Interest rate swap','SOFR (float)','Fixed 3.58%',400,3.58,true,NULL,NULL,NULL,184000,'Defend NIM vs rate cuts - asset-sensitive book','Active','DEC-118'),
('SWP-2140','Interest rate swap','SOFR (float)','Fixed 3.85%',800,3.85,false,DATE'2025-11-12',DATE'2025-11-14',DATE'2028-11-14',232000,'Q4-25 NII stabilization program','Active',NULL),
('FLR-2105','Interest rate floor (purchased)','Premium (paid)','3.50% SOFR floor',500,3.50,false,DATE'2025-06-18',DATE'2025-06-20',DATE'2027-06-20',60000,'Tail protection below 3.50% SOFR','Active',NULL)""".format(fq=FQ))
    drop_any("hedge_positions")
    sql("""CREATE VIEW %s.hedge_positions (
  trade_id, instrument, pay_leg, receive_leg,
  notional_m COMMENT 'notional, $M',
  fixed_rate_pct COMMENT 'fixed rate or strike (%%)',
  trade_date, effective_date, maturity_date,
  dv01_usd_per_bp COMMENT 'dollar value of 1bp, USD',
  hedge_objective, status,
  linked_decision COMMENT 'ALCO decision id in alco_decisions'
) COMMENT 'Interest-rate hedge book. The three SWP-22xx tranches are the $1.5B 5Y received-fixed overlay approved today (DEC-118) to defend NIM on the asset-sensitive book.'
AS SELECT trade_id, instrument, pay_leg, receive_leg, notional_m, fixed_rate_pct,
       CASE WHEN floats_with_today THEN current_date() ELSE trade_date_abs END,
       CASE WHEN floats_with_today THEN date_add(current_date(), 2) ELSE effective_date_abs END,
       CASE WHEN floats_with_today THEN add_months(current_date(), 60) ELSE maturity_date_abs END,
       dv01_usd_per_bp, hedge_objective, status, linked_decision
   FROM %s.hedge_positions_base""" % (FQ, FQ))

    sql("DROP TABLE IF EXISTS %s.alco_decisions_base" % FQ)
    sql("""CREATE TABLE %s.alco_decisions_base (
  decision_id STRING, days_ago INT, time_of_day STRING, decision STRING, owner STRING,
  status STRING, linked_alert STRING, linked_limit STRING, expected_impact STRING
) COMMENT 'offset-keyed source for the alco_decisions view'""" % FQ)
    sql("""INSERT INTO {fq}.alco_decisions_base VALUES
('DEC-118',0,'09:40','Approved $1.5B received-fixed swap overlay (5Y) to defend NIM','Treasurer','Approved','A-2042','Deposit beta','dEVE moves to -6.9%; 12M NII gap narrows ~$18M'),
('DEC-117',1,'15:20','Launched retention pricing on 3 top-20 relationships - Meridian Health Systems, Cascade Freight & Logistics, Harbor Point Capital','Head of Liquidity','Active','A-2041','Uninsured deposits','Flatten uninsured trajectory (~$117M of balances at risk); re-assess next ALCO'),
('DEC-116',6,'11:05','Extended brokered CD ladder $300M into 9-12M tenors','Head of Liquidity','Completed',NULL,'NSFR','NSFR +0.4pt'),
('DEC-115',13,'10:15','Set FedNow liquidity buffer to $820M per Mosaic AI recommendation','Treasury Ops','Active',NULL,'Intraday daylight overdraft','Releases ~$80M idle cash; ~+0.6bp NIM'),
('DEC-114',27,'14:30','Rebalanced HQLA - trimmed $250M L2B munis into L1 Treasuries','Head of Liquidity','Completed',NULL,'LCR','LCR +0.8pt; composition 8.4/3.2/2.2')""".format(fq=FQ))
    drop_any("alco_decisions")
    sql("""CREATE VIEW %s.alco_decisions (
  decision_id, decided_at, decision, owner, status,
  linked_alert COMMENT 'alert id on the Command Center alert rail',
  linked_limit COMMENT 'limit name in alco_limits',
  expected_impact
) COMMENT 'ALCO / Treasury decision log. DEC-117 is the retention-pricing action on the three overpriced rotating-out depositor relationships driving the uninsured 40%% ceiling breach.'
AS SELECT decision_id,
       to_timestamp(concat(cast(date_sub(current_date(), days_ago) AS string), ' ', time_of_day), 'yyyy-MM-dd HH:mm'),
       decision, owner, status, linked_alert, linked_limit, expected_impact
   FROM %s.alco_decisions_base""" % (FQ, FQ))
    print("hedge_positions:", sql("SELECT COUNT(*), SUM(CASE WHEN linked_decision='DEC-118' THEN notional_m ELSE 0 END), MAX(trade_date) FROM %s.hedge_positions" % FQ)[0])
    print("alco_decisions:", sql("SELECT decision_id, CAST(decided_at AS STRING) FROM %s.alco_decisions ORDER BY decided_at DESC LIMIT 2" % FQ))


# ---------------------------------------------------------------------------
# 7. reg_capital_metrics — convert table -> view so as_of_date is always today
# ---------------------------------------------------------------------------
def float_reg_capital_metrics():
    kind = sql("SELECT table_type FROM %s.information_schema.tables WHERE table_schema='%s' AND table_name='reg_capital_metrics'" % (CAT, SCH))
    if kind and kind[0][0] == "VIEW":
        print("reg_capital_metrics: already a floating view")
        return
    cols = [r[0] for r in sql("DESCRIBE %s.reg_capital_metrics" % FQ) if r[0] and not r[0].startswith("#")]
    vals = sql("SELECT %s FROM %s.reg_capital_metrics LIMIT 1" % (", ".join(cols), FQ))[0]
    parts = []
    for c, v in zip(cols, vals):
        if c == "as_of_date":
            parts.append("current_date() AS as_of_date")
        else:
            parts.append("%s AS %s" % (v, c))
    sql("DROP TABLE IF EXISTS %s.reg_capital_metrics" % FQ)
    sql("CREATE VIEW %s.reg_capital_metrics "
        "COMMENT 'Current treasury liquidity & capital headline metrics (~$70B bank); as_of_date always reads as today' "
        "AS SELECT %s" % (FQ, ", ".join(parts)))
    print("reg_capital_metrics: table -> floating view | row:",
          sql("SELECT as_of_date, lcr_pct, cet1_ratio_pct, uninsured_deposit_pct FROM %s.reg_capital_metrics" % FQ)[0])


if __name__ == "__main__":
    seed_deposit_daily()
    seed_liquidity_daily()
    seed_settlement_events()
    seed_relationship_flows()
    seed_hedges_and_decisions()
    float_reg_capital_metrics()
    print("DONE — dates float via views; nothing to rerun before demos")
