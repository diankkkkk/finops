"""
Live-mode day simulator — appends ONE day of operational facts to the LIVE raw
volume and moves the scan clock +1 day. Never touches the demo volume.

  seed     : copy the demo raw_data (day 0 = the demo day) into the live volume,
             clear simulator state.
  advance  : as_of → as_of + 1 day:
               - new incidents created in (as_of, as_of+1d] per client, same
                 behaviour model as generate_data.py (wave / mis-triage / MTTR)
               - their full queue-activity path + CSAT interactions (rows dated
                 after the clock stay invisible: silver filters on as_of_ts)
               - a 'resolved' VERSION row for every open incident whose
                 created_ts + mttr_hours is now ≤ the clock (silver keeps the
                 latest version per incident_id)
               - weekly utilization rows when the clock crosses into a new week
               - scan_metadata.as_of_ts += 1 day
  scenario : a persistent knob (stored in _sim/scenario.json) applied to every
             following day:
               none              — clear all knobs
               spread_misroute   — Cavendish Wealth (CLT-06) starts mis-triaging
                                   payments (a new client joins the misroute finding)
               fix_intake        — affected FS clients fix intake (mis-triage
                                   and wave pressure stop; finding fades over ~28d)
               relieve_ridgeway  — Ridgeway Health senior analysts drop to ~76% utilization
               overload_ridgeway — Ridgeway seniors climb to ~97%

Args: --raw_root /Volumes/<cat>/<live_schema>/raw_data
      --seed_root /Volumes/<cat>/<demo_schema>/raw_data   (seed only)
      --mode seed|advance   --scenario <name|keep>
"""
import argparse
import json
import os
from datetime import timedelta

import numpy as np
import pandas as pd
from pyspark.sql import SparkSession

ap = argparse.ArgumentParser()
ap.add_argument("--raw_root", required=True)
ap.add_argument("--seed_root", default="")
ap.add_argument("--mode", default="advance", choices=["seed", "advance"])
ap.add_argument("--scenario", default="keep")
args, _ = ap.parse_known_args()

RAW = args.raw_root.rstrip("/")
assert "demo_managed_services_incident_cockpit" not in RAW, "refusing to write to the DEMO volume"
SIM = f"{RAW}/_sim"
spark = SparkSession.builder.getOrCreate()

DATASETS = ["analyst_utilization_weekly", "analysts", "architect_assignments", "architect_utilization_weekly",
            "architects", "arr_quarterly", "client_manager_assignments", "client_managers", "clients",
            "config/detection_rules", "config/focus_segment", "config/remediation_playbook", "contracts",
            "engagement_quarterly", "engagements", "incident_activity", "incidents", "interactions",
            "rate_card", "scan_metadata"]


def rd(name):
    return spark.read.parquet(f"{RAW}/{name}")


def append(name, pdf):
    if len(pdf):
        spark.createDataFrame(pdf).write.mode("append").parquet(f"{RAW}/{name}")


# ---------------------------------------------------------------- seed / reset
if args.mode == "seed":
    assert args.seed_root, "--seed_root required for seed"
    import shutil
    # byte-identical copy (parquet part files + config csv) → live day 0 == demo day
    for d in DATASETS:
        src, dst = f"{args.seed_root.rstrip('/')}/{d}", f"{RAW}/{d}"
        if not os.path.exists(src):
            print("skip (not found)", d); continue
        if os.path.exists(dst):
            shutil.rmtree(dst) if os.path.isdir(dst) else os.remove(dst)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copytree(src, dst) if os.path.isdir(src) else shutil.copy2(src, dst)
        print("seeded", d)
    if os.path.exists(SIM):
        shutil.rmtree(SIM)
    os.makedirs(SIM, exist_ok=True)
    json.dump({"scenario": "none", "day": 0}, open(f"{SIM}/scenario.json", "w"))
    print("seed done")

# ---------------------------------------------------------------- advance
# (SystemExit is reported as a task FAILURE on serverless → plain if/else)
def advance():
    state = {"scenario": "none", "day": 0}
    if os.path.exists(f"{SIM}/scenario.json"):
        state = json.load(open(f"{SIM}/scenario.json"))
    if args.scenario != "keep":
        state["scenario"] = args.scenario
    SCN = state["scenario"]

    meta = rd("scan_metadata").toPandas()
    AS_OF = pd.Timestamp(meta.as_of_ts.iloc[0]).to_pydatetime()
    NOW = AS_OF + timedelta(days=1)
    WAVE_START = pd.Timestamp(meta.migration_go_live_date.iloc[0]).to_pydatetime()
    day_no = int(state.get("day", 0)) + 1
    rng = np.random.default_rng(10_000 + day_no)
    print(f"advance {AS_OF} → {NOW}  (day {day_no}, scenario={SCN})")

    clients = rd("clients").toPandas()
    contracts = rd("contracts").toPandas().set_index("client_id")

    # behaviour model (same constants as generate_data.py)
    WAVE = {"CLT-01": 1.0, "CLT-02": 0.62, "CLT-03": 0.8}
    KB = {"CLT-04": 0.44, "CLT-24": 0.42}
    BASE_FCR = {"CLT-04": 0.80, "CLT-08": 0.68, "CLT-11": 0.67, "CLT-13": 0.67, "CLT-06": 0.69}
    LAM = {"CLT-01": 0.55, "CLT-02": 0.55, "CLT-03": 0.55, "CLT-04": 0.20, "CLT-08": 0.75}
    if SCN == "spread_misroute":
        WAVE["CLT-06"] = 0.85
    if SCN == "fix_intake":
        WAVE = {}

    PRIORITIES = ["P1", "P2", "P3", "P4"]
    SLA_HOURS = {"P1": 4.0, "P2": 12.0, "P3": 36.0, "P4": 72.0}
    BASE_MTTR = {"P1": 2.4, "P2": 6.8, "P3": 20.0, "P4": 40.0}
    CATS = {
        "Financial Services": ["settlement_file", "iso_20022", "card_dispute", "onboarding", "access_request", "general"],
        "Healthcare & Life Sciences": ["hl7_interface", "ehr_access", "lab_result_sync", "phi_access", "scheduling", "general"],
        "Retail & Consumer": ["pos_outage", "inventory_sync", "ecom_checkout", "loyalty", "returns", "general"],
        "Manufacturing": ["mes_fault", "plc_telemetry", "erp_batch", "supply_edi", "access_request", "general"],
    }
    PAYMENTS = ["settlement_file", "iso_20022"]
    Q_FS = ["Tier 1 - General", "Payments pod", "Specialist - Settlements", "Fraud & KYC", "Account team"]
    Q_FS_2STAGE = ["Intake triage", "Payments pod", "Specialist - Settlements"]
    Q_GEN = ["Tier 1 - General", "Specialist", "Vendor", "Account team"]
    Q_GEN_2STAGE = ["Intake triage", "Specialist", "Account team"]
    DOMAINS = ["ITSM & case ops", "Contact centre", "Resource & staffing", "SLA quality & CSAT", "Margin proxy", "CRM & account health"]
    NOTES = ["reassigned to resolver group", "customer contacted for more detail",
             "workaround applied, monitoring", "closed per standard runbook"]

    # next incident / interaction ids
    mx = spark.sql(f"SELECT max(cast(substr(incident_id,5) as int)) m FROM parquet.`{RAW}/incidents`").first().m
    mi = spark.sql(f"SELECT max(cast(substr(interaction_id,5) as int)) m FROM parquet.`{RAW}/interactions`").first().m
    next_inc, next_itx = int(mx) + 1, int(mi) + 1

    inc, act, itx = [], [], []
    for r in clients.itertuples():
        is_fs = r.practice == "Financial Services"
        two = r.intake_design == "two-stage" or (SCN == "fix_intake" and r.client_id in ("CLT-01", "CLT-02", "CLT-03"))
        wave_i = WAVE.get(r.client_id, 0.0)
        queues = (Q_FS_2STAGE if two else Q_FS) if is_fs else (Q_GEN_2STAGE if two else Q_GEN)
        other = [c for c in CATS[r.practice] if c not in PAYMENTS]
        per_day = (95 if is_fs else 57) / 7.0
        n = int(rng.poisson(per_day))
        con = contracts.loc[r.client_id]
        for _ in range(n):
            iid = f"INC-{next_inc:07d}"; next_inc += 1
            is_pay = is_fs and rng.random() < 0.42
            category = rng.choice(PAYMENTS) if is_pay else rng.choice(other)
            created = AS_OF + timedelta(hours=float(rng.uniform(0, 24)))
            priority = rng.choice(PRIORITIES, p=[0.05, 0.25, 0.45, 0.25])
            s = (created - WAVE_START).total_seconds() / (7 * 86400)
            in_wave = wave_i > 0 and is_pay and s >= 0
            # a newly-misrouting client ramps from its first simulated day
            ramp = 1.0 if in_wave else 0.0
            late = max(0.0, s - 2.5) if in_wave else 0.0
            p_mis = (0.05 + wave_i * (0.36 * ramp + 0.035 * late)) if in_wave else ((0.01 if two else 0.04) if is_pay else 0.0)
            mis = bool(rng.random() < p_mis)
            lam = LAM.get(r.client_id, 0.45) + (wave_i * 0.8 if in_wave else 0.0)
            handoff = min(3 + int(rng.poisson(1.1)) if mis else 1 + int(rng.poisson(lam)), 7)
            mttr = BASE_MTTR[priority] * (1 + 0.12 * (handoff - 1)) * (1.25 if mis else 1.0)
            if in_wave and 14 <= created.hour < 22:
                mttr *= 1.3
            mttr *= float(rng.uniform(0.75, 1.25))
            if in_wave:
                mttr += wave_i * (4.0 if priority in ("P3", "P4") else 0.45) * min(s, 8)
            mttr = round(mttr, 2)
            resolved = created + timedelta(hours=mttr)
            status = "resolved" if resolved <= NOW else "open"
            tgt = SLA_HOURS[priority]
            age = (NOW - created).total_seconds() / 3600
            breached = mttr > tgt and (status == "resolved" or age > tgt)
            credit = float(con[f"credit_{priority.lower()}_usd"]) if breached else 0.0
            p_fcr = BASE_FCR.get(r.client_id, 0.73) - 0.16 * mis - 0.03 * (handoff - 1) + rng.normal(0, 0.02)
            fcr = bool(status == "resolved" and rng.random() < p_fcr)
            reopened = bool(status == "resolved" and not fcr and rng.random() < 0.12)
            kb_used = bool(rng.random() < KB.get(r.client_id, 0.30) * (0.6 if in_wave else 1.0))
            auto_res = bool(status == "resolved" and priority in ("P3", "P4") and not mis and rng.random() < 0.42)
            inc.append((iid, r.client_id, r.client_name, r.practice, r.region,
                        rng.choice(DOMAINS, p=[0.42, 0.16, 0.12, 0.14, 0.08, 0.08]), category, priority,
                        created, resolved if status == "resolved" else None, mttr, fcr, reopened, tgt,
                        bool(breached), credit, status, bool(is_pay), rng.choice(NOTES), kb_used, auto_res))
            first = "Tier 1 - General" if (is_pay and mis) else (
                rng.choice(["Tier 1 - General", "Payments pod"], p=[0.35, 0.65]) if (is_pay and not two and is_fs) else queues[0])
            path = [first] + [rng.choice(queues[1:]) for _ in range(handoff)]
            t, step = created, max(0.3, mttr / (len(path) + 1))
            for seq, q in enumerate(path):
                if seq > 0:
                    t = t + timedelta(hours=float(rng.uniform(0.3, step)))
                act.append((iid, r.client_id, seq, q, t))
            if rng.random() < 0.6:
                base = 4.15
                if wave_i > 0 and is_pay:
                    base = 4.15 - 0.12 * min(max(s, 0), 6)
                if r.client_id == "CLT-08":
                    base = 4.2 if SCN == "relieve_ridgeway" else 3.55
                itx.append((f"ITX-{next_itx:07d}", iid, r.client_id, r.client_name,
                            rng.choice(["phone", "email", "chat", "portal"], p=[0.35, 0.3, 0.2, 0.15]),
                            int(np.clip(round(rng.normal(base, 0.75)), 1, 5)),
                            created + timedelta(hours=float(rng.uniform(0, 6)))))
                next_itx += 1

    INC_COLS = ["incident_id", "client_id", "client_name", "practice", "region", "domain", "category", "priority",
                "created_ts", "resolved_ts", "mttr_hours", "fcr_flag", "reopened_flag", "sla_target_hours",
                "sla_breached", "service_credit_usd", "status", "is_payments", "resolution_note",
                "kb_article_used", "auto_resolved"]
    inc_df = pd.DataFrame(inc, columns=INC_COLS)

    # resolved VERSION rows for incidents still open at the old clock that close today
    open_now = spark.sql(f"""
      SELECT * FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY incident_id ORDER BY (status = 'resolved') DESC) rn
        FROM parquet.`{RAW}/incidents`) WHERE rn = 1 AND status = 'open'
        AND created_ts + make_dt_interval(0, 0, 0, mttr_hours * 3600) <= timestamp'{NOW:%Y-%m-%d %H:%M:%S}'
    """).drop("rn").toPandas()
    if len(open_now):
        open_now["resolved_ts"] = pd.to_datetime(open_now.created_ts) + pd.to_timedelta(open_now.mttr_hours, unit="h")
        open_now["status"] = "resolved"
        open_now["sla_breached"] = open_now.mttr_hours > open_now.sla_target_hours
        open_now["fcr_flag"] = rng.random(len(open_now)) < 0.62
        open_now["service_credit_usd"] = [
            float(contracts.loc[c, f"credit_{p.lower()}_usd"]) if b else 0.0
            for c, p, b in zip(open_now.client_id, open_now.priority, open_now.sla_breached)]
    print(f"new incidents {len(inc_df)}, resolved today (were open) {len(open_now)}, activity {len(act)}, interactions {len(itx)}")

    # keep the raw schema identical to the seed (spark infers from pandas)
    seed_schema = rd("incidents").schema
    def to_seed(pdf):
        sdf = spark.createDataFrame(pdf[INC_COLS])
        return sdf.select([sdf[f.name].cast(f.dataType).alias(f.name) for f in seed_schema])

    for pdf in (inc_df, open_now):
        if len(pdf):
            to_seed(pdf).write.mode("append").parquet(f"{RAW}/incidents")
    append("incident_activity", pd.DataFrame(act, columns=["incident_id", "client_id", "seq", "queue", "entered_ts"]))
    itx_df = pd.DataFrame(itx, columns=["interaction_id", "incident_id", "client_id", "client_name", "channel", "csat_score", "interaction_ts"])
    if len(itx_df):
        s_itx = rd("interactions").schema
        sdf = spark.createDataFrame(itx_df)
        sdf.select([sdf[f.name].cast(f.dataType).alias(f.name) for f in s_itx]).write.mode("append").parquet(f"{RAW}/interactions")

    # weekly utilization: a new week row when the clock crosses Monday
    week_new = (NOW - timedelta(days=NOW.weekday())).date()
    if (AS_OF - timedelta(days=AS_OF.weekday())).date() != week_new:
        u = rd("analyst_utilization_weekly").toPandas()
        u["week"] = pd.to_datetime(u.week)
        last = u.sort_values("week").groupby("analyst_id").tail(1).copy()
        an = rd("analysts").toPandas().set_index("analyst_id")
        vals = []
        for row in last.itertuples():
            v = row.utilization_pct + rng.normal(0, 1.0)
            a = an.loc[row.analyst_id]
            if a.client_id == "CLT-08" and a.seniority == "senior" and row.utilization_pct > 84:
                v = 76 + rng.normal(0, 0.5) if SCN == "relieve_ridgeway" else (
                    97 + rng.normal(0, 0.3) if SCN == "overload_ridgeway" else v)
            vals.append((row.analyst_id, row.client_id, week_new.isoformat(), round(float(np.clip(v, 40, 99)), 1)))
        nu = pd.DataFrame(vals, columns=["analyst_id", "client_id", "week", "utilization_pct"])
        sdf = spark.createDataFrame(nu); sch = rd("analyst_utilization_weekly").schema
        sdf.select([sdf[f.name].cast(f.dataType).alias(f.name) for f in sch]).write.mode("append").parquet(f"{RAW}/analyst_utilization_weekly")
        au = rd("architect_utilization_weekly").toPandas()
        au["week"] = pd.to_datetime(au.week)
        la = au.sort_values("week").groupby("architect_id").tail(1)
        na = pd.DataFrame([(x.architect_id, week_new.isoformat(), round(float(np.clip(x.utilization_pct + rng.normal(0, 0.8), 60, 99)), 1))
                           for x in la.itertuples()], columns=["architect_id", "week", "utilization_pct"])
        sdf = spark.createDataFrame(na); sch = rd("architect_utilization_weekly").schema
        sdf.select([sdf[f.name].cast(f.dataType).alias(f.name) for f in sch]).write.mode("append").parquet(f"{RAW}/architect_utilization_weekly")
        print("appended utilization week", week_new)

    # move the clock (single-row overwrite, same schema)
    m_sdf = rd("scan_metadata")
    from pyspark.sql import functions as F
    m_sdf.withColumn("as_of_ts", (F.col("as_of_ts") + F.expr("INTERVAL 1 DAY")).cast(m_sdf.schema["as_of_ts"].dataType)) \
        .toPandas().pipe(lambda p: spark.createDataFrame(p, schema=m_sdf.schema)) \
        .write.mode("overwrite").parquet(f"{RAW}/scan_metadata")

    state["day"] = day_no
    os.makedirs(SIM, exist_ok=True)
    json.dump(state, open(f"{SIM}/scenario.json", "w"))
    print(f"done: clock now {NOW} (day {day_no})")


if args.mode == "advance":
    advance()
