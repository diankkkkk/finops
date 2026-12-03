# Databricks notebook source
# Keep the Credit Trader demo "evergreen": shift every demo date forward so the newest trade is today.
#
# Why: every chart/KPI query windows on CURRENT_DATE (last 7/14/30 days), but the synthetic data is generated
# once (anchored to the seed date). After ~2 weeks the KPI sparklines empty out, after ~30 days the charts do.
# This job computes d = CURRENT_DATE - newest trade/RFQ date and adds d days to every date column
# (no-op when d <= 0, so it is idempotent and safe to schedule daily). Same shift on the governed UC copy.
#
# Lakebase auth mirrors the app (REST /api/2.0/database/credentials). Runs as the job owner, who owns the tables.
import json
import urllib.request
import uuid

import psycopg

INSTANCE = "credit-trader-lb"
DATABASE = "credit_trader"
HOST_DNS = "ep-wandering-tooth-d25btbfo.database.us-east-1.cloud.databricks.com"
UC_SCHEMA = "bank_pmt.credit_trader_platform"

ctx = dbutils.notebook.entry_point.getDbutils().notebook().getContext()  # noqa: F821
api_token = ctx.apiToken().get()
ws_url = ctx.apiUrl().get().rstrip("/")


def _req(path, body=None):
    req = urllib.request.Request(ws_url + path, data=json.dumps(body).encode() if body is not None else None,
                                 method="POST" if body is not None else "GET",
                                 headers={"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read())


USER = _req("/api/2.0/preview/scim/v2/Me")["userName"]
TOKEN = _req("/api/2.0/database/credentials", {"instance_names": [INSTANCE], "request_id": str(uuid.uuid4())})["token"]

# ---- Lakebase (what the app reads) ----
with psycopg.connect(host=HOST_DNS, port=5432, dbname=DATABASE, user=USER, password=TOKEN, sslmode="require") as conn:
    with conn.cursor() as cur:
        cur.execute("""SELECT (CURRENT_DATE - GREATEST((SELECT MAX(trade_date) FROM trades),
                                                    (SELECT MAX(trade_date) FROM rfqs))::date)::int""")
        d = cur.fetchone()[0] or 0
        print(f"Lakebase: newest trade/RFQ is {d} day(s) behind today")
        if d > 0:
            iv = f"{int(d)} days"
            cur.execute("UPDATE rfqs SET trade_date = trade_date + %s::interval", (iv,))
            print(f"  rfqs shifted: {cur.rowcount}")
            cur.execute("UPDATE trades SET trade_date = trade_date + %s::interval", (iv,))
            print(f"  trades shifted: {cur.rowcount}")
            cur.execute("UPDATE briefings SET briefing_date = briefing_date + %s::int, generated_at = generated_at + %s::interval",
                        (int(d), iv))
            print(f"  briefings shifted: {cur.rowcount}")
    conn.commit()
    with conn.cursor() as cur:
        cur.execute("SELECT MAX(trade_date)::date, COUNT(*) FILTER (WHERE trade_date >= CURRENT_DATE - INTERVAL '30 days') FROM trades")
        mx, n30 = cur.fetchone()
        print(f"Lakebase after: newest trade {mx}, trades in last 30 days = {n30}")

# ---- Governed UC copy (best-effort; the app doesn't read it) ----
try:
    du = spark.sql(f"""SELECT DATEDIFF(CURRENT_DATE(), GREATEST((SELECT MAX(trade_date) FROM {UC_SCHEMA}.trades),
                                                            (SELECT MAX(trade_date) FROM {UC_SCHEMA}.rfqs)))""").collect()[0][0] or 0  # noqa: F821
    print(f"UC: newest trade/RFQ is {du} day(s) behind today")
    if du > 0:
        for t in ("rfqs", "trades"):
            spark.sql(f"UPDATE {UC_SCHEMA}.{t} SET trade_date = trade_date + INTERVAL {int(du)} DAYS")  # noqa: F821
        spark.sql(f"UPDATE {UC_SCHEMA}.briefings SET briefing_date = DATE_ADD(briefing_date, {int(du)}), "  # noqa: F821
                  f"generated_at = generated_at + INTERVAL {int(du)} DAYS")
        print("  UC rfqs/trades/briefings shifted")
except Exception as e:  # noqa: BLE001
    print(f"UC roll-forward skipped: {e}")
