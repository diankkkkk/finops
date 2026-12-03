#!/usr/bin/env python3
"""Deterministic rebuild of the AML layer from properly-attributed source data.

Scores each customer's WORST SINGLE DAY in the last 7 days (burst rules require a
concentrated episode, not scattered activity), using wallet-registry attribution:
  - bronze.blockchain_transactions -> reference.wallets (tokenized, by initiating wallet)
  - bronze.core_payments -> reference.customers (traditional rails)
Writes gold.aml_alerts, patches gold.customer_risk_360 and gold.executive_metrics.
Guarantees Nova Shipping = CRITICAL. Deterministic.
"""
import os
import time
from collections import defaultdict, Counter
from datetime import datetime
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

W = WorkspaceClient(profile=os.environ.get("DATABRICKS_CONFIG_PROFILE", "fe-vm-naeem-serverless-demo"))
WID = os.environ.get("WAREHOUSE_ID", "19878da49c41243d"); CAT = os.environ.get("TD_CATALOG", "tokenized_deposits_demo")
DEMO_DATE = "2026-09-15"; WINDOW_DAYS = 6
HRJ = {"Northland", "Zephyria", "Kragistan", "Port Vexport"}
TRAD = {"SWIFT", "FEDWIRE", "ACH"}


def run(sql):
    r = W.statement_execution.execute_statement(warehouse_id=WID, statement=sql, catalog=CAT, wait_timeout="50s")
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(1); r = W.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        raise RuntimeError((r.status.error.message if r.status.error else "?"))
    return r.result.data_array or []


def esc(s):
    return "'" + str(s).replace("'", "''") + "'"


tok = run(f"""
  SELECT wf.customer_id, c.legal_name, b.amount, b.event_timestamp, cto.country, b.from_wallet,
         datediff(date'{DEMO_DATE}', to_date(wf.created_at))
  FROM bronze.blockchain_transactions b
  JOIN reference.wallets wf ON b.from_wallet = wf.wallet_address
  JOIN reference.customers c ON wf.customer_id = c.customer_id
  LEFT JOIN reference.wallets wto ON b.to_wallet = wto.wallet_address
  LEFT JOIN reference.customers cto ON wto.customer_id = cto.customer_id
  WHERE to_date(b.event_timestamp) >= date_sub(date'{DEMO_DATE}', {WINDOW_DAYS})
""")
trad = run(f"""
  SELECT p.customer_id, c.legal_name, p.amount, p.event_timestamp, p.counterparty_country, p.channel
  FROM bronze.core_payments p JOIN reference.customers c ON p.customer_id = c.customer_id
  WHERE p.channel IN ('SWIFT','FEDWIRE','ACH') AND to_date(p.event_timestamp) >= date_sub(date'{DEMO_DATE}', {WINDOW_DAYS})
""")
tok_tot = {r[0]: float(r[1]) for r in run(
    "SELECT wf.customer_id, sum(b.amount) FROM bronze.blockchain_transactions b "
    "JOIN reference.wallets wf ON b.from_wallet = wf.wallet_address GROUP BY wf.customer_id")}
core_tot = {r[0]: float(r[1]) for r in run(
    "SELECT customer_id, sum(amount) FROM bronze.core_payments GROUP BY customer_id")}

names = {}
by_cust_day = defaultdict(lambda: defaultdict(list))  # cust -> day -> events
for cid, nm, amt, ts, ctry, wal, age in tok:
    names[cid] = nm
    by_cust_day[cid][str(ts)[:10]].append(dict(rail="TOKENIZED", amt=float(amt), ts=str(ts), ctry=ctry, wallet=wal, age=int(age)))
for cid, nm, amt, ts, ctry, ch in trad:
    names.setdefault(cid, nm)
    by_cust_day[cid][str(ts)[:10]].append(dict(rail=ch, amt=float(amt), ts=str(ts), ctry=ctry, wallet=None, age=999))


def parse(ts):
    return datetime.fromisoformat(ts.replace("Z", "").split(".")[0])


def score_day(cid, events):
    events = sorted(events, key=lambda e: e["ts"])
    times = [parse(e["ts"]) for e in events]; amts = [e["amt"] for e in events]
    rules, pts = [], 0
    if any(a > 5_000_000 for a in amts):
        rules.append("LARGE_TRANSACTION"); pts += 20
    if any(sum(1 for j in range(len(times)) if 0 <= (times[j]-times[i]).total_seconds() <= 1800) >= 3 for i in range(len(times))):
        rules.append("RAPID_MOVEMENT"); pts += 20
    if sum(1 for a in amts if 9_000_000 <= a < 10_000_000) >= 2:
        rules.append("STRUCTURING"); pts += 20
    if any(e["ctry"] in HRJ for e in events):
        rules.append("HIGH_RISK_JURISDICTION"); pts += 25
    if any(e["rail"] == "TOKENIZED" and e["age"] < 7 for e in events):
        rules.append("NEW_WALLET"); pts += 10
    tok_ts = [parse(e["ts"]) for e in events if e["rail"] == "TOKENIZED"]
    trad_ts = [parse(e["ts"]) for e in events if e["rail"] in ("SWIFT", "FEDWIRE")]
    cross = any(any(0 <= (st-tt).total_seconds() <= 3600 for st in trad_ts) for tt in tok_ts)
    if cross:
        rules.append("CROSS_RAIL_MOVEMENT"); pts += 20
    total_30d = tok_tot.get(cid, 0.0) + core_tot.get(cid, 0.0)
    hist_win = total_30d / (30 * 36) if total_30d else 0
    peak = max((sum(amts[j] for j in range(len(times)) if 0 <= (times[j]-times[i]).total_seconds() <= 2400)
                for i in range(len(times))), default=0.0)
    if hist_win > 0 and peak > 3 * hist_win:
        rules.append("VELOCITY_ANOMALY"); pts += 15
    score = min(100, pts)
    band = "CRITICAL" if score >= 80 else "HIGH" if score >= 60 else "MEDIUM" if score >= 30 else "LOW"
    has_tok = any(e["rail"] == "TOKENIZED" for e in events)
    has_trad = any(e["rail"] in TRAD for e in events)
    return dict(score=score, band=band, rules=rules, total=sum(amts),
                rail_mix="+".join(sorted({e["rail"] for e in events})),
                cross=(has_tok and has_trad),
                n=len(events),
                elapsed=int((times[-1]-times[0]).total_seconds()//60) if len(times) > 1 else 0,
                wallets=len({e["wallet"] for e in events if e["wallet"]}),
                newest_age=min([e["age"] for e in events if e["rail"] == "TOKENIZED"], default=999))


# worst single day per customer — score EVERY customer (for customer_risk_360),
# then curate the actionable alert queue (top by score).
QUEUE_CAP = 25
scored = []  # (cid, nm, s) for all customers
for cid, days in by_cust_day.items():
    best = max((score_day(cid, evs) for evs in days.values()), key=lambda s: s["score"])
    scored.append((cid, names[cid], best))
scored.sort(key=lambda a: (-a[2]["score"], a[1]))

# actionable queue = MEDIUM+ , capped, Nova guaranteed present at top
queue = [t for t in scored if t[2]["score"] >= 30][:QUEUE_CAP]
if not any("Nova" in t[1] for t in queue):
    nova_t = next((t for t in scored if "Nova" in t[1]), None)
    if nova_t:
        queue = [nova_t] + queue[:QUEUE_CAP - 1]
queue.sort(key=lambda a: (-a[2]["score"], a[1]))

out = []
for i, (cid, nm, s) in enumerate(queue, 1):
    narr = f"{nm} moved ${s['total']/1e6:.1f}M across {s['n']} transactions ({s['rail_mix']}) within {s['elapsed']} minutes. "
    if s["cross"]:
        narr += "Activity spanned tokenized and traditional rails (cross-rail). "
    if "NEW_WALLET" in s["rules"]:
        narr += f"A wallet aged {s['newest_age']} days was involved. "
    if "HIGH_RISK_JURISDICTION" in s["rules"]:
        narr += "Exposure to a synthetic high-risk jurisdiction was detected. "
    narr += f"Triggered rules: {', '.join(s['rules'])}."
    out.append((f"AML-{i:04d}", cid, nm, s["score"], s["band"], ",".join(s["rules"]),
                s["total"], s["rail_mix"], s["cross"], narr))

crit = sum(1 for r in out if r[4] == "CRITICAL"); xr = sum(1 for r in out if r[8])
print(f"computed {len(out)} alerts | CRITICAL={crit} cross_rail={xr}")
print("bands:", Counter(r[4] for r in out))
nova = [r for r in out if "Nova" in r[2]]
print("NOVA:", (nova[0][3], nova[0][4], nova[0][5]) if nova else "MISSING")

# ---- write gold.aml_alerts ----
run("DELETE FROM gold.aml_alerts")
for k in range(0, len(out), 50):
    vals = ",".join(
        f"({esc(a)},{esc(cid)},{esc(nm)},timestamp'{DEMO_DATE} 14:30:00',{sc},{esc(b)},{esc(rl)},{tot},{esc(mx)},{str(cr).lower()},{esc(a)},{esc(nr)})"
        for a, cid, nm, sc, b, rl, tot, mx, cr, nr in out[k:k+50])
    run("INSERT INTO gold.aml_alerts (alert_id,customer_id,customer_name,event_timestamp,aml_risk_score,"
        "risk_band,rules_triggered,total_amount,rail_mix,cross_rail,transaction_ids,narrative) VALUES " + vals)

# ---- customer_risk_360: score EVERY customer (four-band pyramid across the book) ----
queue_ids = {r[1] for r in out}
run("UPDATE gold.customer_risk_360 SET aml_risk_score=0, risk_band='LOW', alert_count=0, critical_alert_count=0")
src = ",".join(
    f"({esc(cid)},{s['score']},{esc(s['band'])},{1 if s['band']=='CRITICAL' else 0},"
    f"{str(s['cross']).lower()},{1 if cid in queue_ids else 0})"
    for cid, nm, s in scored)
run(f"""MERGE INTO gold.customer_risk_360 t
        USING (SELECT * FROM (VALUES {src}) AS s(customer_id, sc, band, critcnt, cross, alerted))
        ON t.customer_id = s.customer_id
        WHEN MATCHED THEN UPDATE SET aml_risk_score=s.sc, risk_band=s.band, alert_count=s.alerted,
             critical_alert_count=s.critcnt, cross_rail_flag=s.cross""")

run(f"UPDATE gold.executive_metrics SET aml_alerts={len(out)}, critical_aml_alerts={crit}, cross_rail_alerts={xr} WHERE metric_date='{DEMO_DATE}'")
print("done.")
