"""
Meridian Advisory — Firm Knowledge Copilot — synthetic data generation.
Generates the 6-table content model (PRD §5) to a UC Volume as Parquet.
Small, relationally-complex corpus → built with pandas/numpy on driver, written via serverless Spark.
"""
import json
import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from databricks.connect import DatabricksSession
from faker import Faker

SEED = 42
random.seed(SEED)
np.random.seed(SEED)
fake = Faker()
Faker.seed(SEED)

CATALOG = "proserv"
SCHEMA = "knowledge_intelligence_hub"
VOL = f"/Volumes/{CATALOG}/{SCHEMA}/raw_data"

spark = DatabricksSession.builder.serverless(True).getOrCreate()
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.raw_data")

NOW = datetime.now()
def days_ago(d): return NOW - timedelta(days=d)

PRACTICES = ["Strategy", "Operations", "Risk & Regulatory", "Deal Advisory"]
CONTENT_TYPES = ["Engagement deliverable", "Engagement workpaper", "Proprietary IP",
                 "Publication", "Commercial", "Reference"]
FORMATS = ["Slides", "Documents", "Spreadsheets/models", "Microsites", "Code/notebooks", "Unstructured"]
LIFECYCLE = ["Raw", "In-sanitization", "Cleared", "Stale", "Retired"]
SOURCES = ["meridian_know", "sharepoint_online", "box", "google_workspace", "imanage_work", "netdocuments"]
INDUSTRIES = ["Consumer Goods", "Financial Services", "Healthcare", "Technology", "Industrials", "Energy", "Public Sector"]
GEOS = ["North America", "EMEA", "APAC", "LATAM"]
NATIVE = {"Slides": ".pptx", "Documents": ".docx", "Spreadsheets/models": ".xlsx",
          "Microsites": ".html", "Code/notebooks": ".ipynb", "Unstructured": ".pdf"}

# Classification taxonomy (Discover facets) — weighted so all buckets are healthy.
ASSET_CATEGORIES = ["Roadmaps/Strategy", "Reports & Audits", "Models & Analysis", "Frameworks"]
ASSET_CATEGORY_P = [0.30, 0.30, 0.22, 0.18]
TOPIC_HIERARCHY = {
    "Strategy": ["Merge/Acquire/JV", "Growth Strategy", "New Business", "New Market", "Exit Market"],
    "Operations": ["Profit Maximization", "Pricing"],
    "Organization": ["Process", "Restructure"],
    "Finance": ["Valuation", "Risk Management"],
    "External Forces": ["Competitive Analysis", "Market Shift"],
}
TOPIC_AREAS = list(TOPIC_HIERARCHY.keys())
TOPIC_AREA_P = [0.30, 0.20, 0.15, 0.15, 0.20]

# ----------------------------------------------------------------------------
# PEOPLE — 3 personas (exact IDs) + ~600 authors/partners
#
# A large firm has thousands of consultants who have touched knowledge over the
# years. We generate a deep bench (600) so the expert-finder has a realistic
# pool to rank — the app then distils it to a top-100 shortlist with filters.
# ----------------------------------------------------------------------------
people = []
people.append(dict(person_id="PSN-0001", name="Marco Reyes", role="Content Manager",
                   practice="Firm-wide", geography="EMEA",
                   entitlement_practices=PRACTICES, entitlement_max_tier=2))
people.append(dict(person_id="PSN-0002", name="Priya Nair", role="End-User",
                   practice="Strategy", geography="North America",
                   entitlement_practices=["Strategy", "Operations"], entitlement_max_tier=2))
people.append(dict(person_id="PSN-0003", name="Dana Whitfield", role="Approver",
                   practice="Strategy", geography="North America",
                   entitlement_practices=["Strategy", "Operations", "Risk & Regulatory", "Deal Advisory"],
                   entitlement_max_tier=3))
for i in range(4, 604):
    role = np.random.choice(["Author", "Partner"], p=[0.75, 0.25])
    pr = random.choice(PRACTICES)
    people.append(dict(person_id=f"PSN-{i:04d}", name=fake.name(), role=role,
                       practice=pr, geography=random.choice(GEOS),
                       entitlement_practices=[pr],
                       entitlement_max_tier=int(np.random.choice([1, 2, 3], p=[0.5, 0.35, 0.15]))))
people_df = pd.DataFrame(people)
partner_ids = [p["person_id"] for p in people if p["role"] in ("Partner", "Approver")]
author_ids = [p["person_id"] for p in people if p["role"] in ("Author", "Content Manager", "End-User")]

# ----------------------------------------------------------------------------
# ENGAGEMENTS — ~80 incl ENG-NORTHSTAR
# ----------------------------------------------------------------------------
engagements = []
engagements.append(dict(engagement_id="ENG-NORTHSTAR", engagement_name="Project Northstar",
                        client_alias="Project Northstar", industry="Consumer Goods",
                        geography="North America", practice="Strategy",
                        start_date=days_ago(210).date(), end_date=days_ago(14).date(),
                        partner_id="PSN-0003"))
for i in range(1, 80):
    start = days_ago(random.randint(60, 365 * 6))
    end = start + timedelta(days=random.randint(60, 300))
    engagements.append(dict(engagement_id=f"ENG-{i:04d}",
                            engagement_name=f"Project {fake.word().capitalize()}{random.choice(['', ' '+fake.word().capitalize()])}".strip(),
                            client_alias=f"Project {fake.color_name()}",
                            industry=random.choice(INDUSTRIES), geography=random.choice(GEOS),
                            practice=random.choice(PRACTICES),
                            start_date=start.date(), end_date=end.date(),
                            partner_id=random.choice(partner_ids)))
eng_df = pd.DataFrame(engagements)
eng_ids = eng_df["engagement_id"].tolist()

# ----------------------------------------------------------------------------
# ASSETS — ~400
# ----------------------------------------------------------------------------
N = 800
assets = []

def pick(opts, probs): return str(np.random.choice(opts, p=probs))

def pick_classification():
    """Weighted asset_category + topic_area/topic_sub for the Discover facets."""
    cat = pick(ASSET_CATEGORIES, ASSET_CATEGORY_P)
    area = pick(TOPIC_AREAS, TOPIC_AREA_P)
    sub = random.choice(TOPIC_HIERARCHY[area])
    return cat, area, sub

# Hero Northstar assets (deterministic)
hero = [
    dict(asset_id="AST-NS-DECK", title="Project Northstar — Growth Strategy Final Readout",
         content_type="Engagement deliverable", format="Slides", confidentiality_tier=2,
         lifecycle_state="In-sanitization", source_system="meridian_know", native_file_type=".pptx",
         reuse_count=82, page_count=48,
         asset_category="Roadmaps/Strategy", topic_area="Strategy", topic_sub="Growth Strategy"),
    dict(asset_id="AST-NS-MODEL", title="Northstar Market Sizing & Growth-Driver Model",
         content_type="Engagement workpaper", format="Spreadsheets/models", confidentiality_tier=2,
         lifecycle_state="Cleared", source_system="box", native_file_type=".xlsx",
         reuse_count=37, page_count=12,
         asset_category="Models & Analysis", topic_area="Strategy", topic_sub="Growth Strategy"),
    dict(asset_id="AST-NS-BOARD", title="Northstar Board Readout — Confidential",
         content_type="Engagement deliverable", format="Slides", confidentiality_tier=3,
         lifecycle_state="Cleared", source_system="imanage_work", native_file_type=".pdf",
         reuse_count=9, page_count=22,
         asset_category="Reports & Audits", topic_area="Strategy", topic_sub="Growth Strategy"),
]
for h in hero:
    created = days_ago(random.randint(20, 60))
    reviewed = days_ago(random.randint(5, 20))
    assets.append(dict(**h, practice="Strategy", industry="Consumer Goods", geography="North America",
                       engagement_id="ENG-NORTHSTAR", author_id="PSN-0002", owner_partner_id="PSN-0003",
                       created_date=created.date(), last_reviewed_date=reviewed.date(),
                       native_object_id=f"!{fake.lexify('??????').upper()}{random.randint(100,999)}",
                       preview_uri=f"previews/{h['asset_id']}.png",
                       freshness_score=round(np.random.uniform(0.85, 0.97), 3),
                       retirement_flag=False, dedup_cluster_id=None, is_canonical=False))

# Dedup cluster — 3 near-identical proposals (DUP-PROP-001)
for j, (ver, canon) in enumerate([("v1", False), ("v2", False), ("final", True)]):
    created = days_ago(random.randint(400, 500) - j * 10)
    assets.append(dict(asset_id=f"AST-DUP{j+1:02d}",
                       title=f"Retail Banking Cost-Transformation Proposal {ver}",
                       content_type="Commercial", format="Documents", confidentiality_tier=1,
                       lifecycle_state="Cleared", source_system="sharepoint_online", native_file_type=".docx",
                       practice="Operations", industry="Financial Services", geography="EMEA",
                       engagement_id=random.choice(eng_ids), author_id=random.choice(author_ids),
                       owner_partner_id=random.choice(partner_ids),
                       created_date=created.date(), last_reviewed_date=days_ago(random.randint(200, 400)).date(),
                       native_object_id=f"!{fake.lexify('??????').upper()}{random.randint(100,999)}",
                       preview_uri=f"previews/AST-DUP{j+1:02d}.png", page_count=random.randint(8, 16),
                       reuse_count=random.randint(2, 12),
                       freshness_score=round(np.random.uniform(0.25, 0.5), 3),
                       asset_category="Reports & Audits", topic_area="Operations",
                       topic_sub="Profit Maximization",
                       retirement_flag=False, dedup_cluster_id="DUP-PROP-001", is_canonical=canon))

# 2022 stale benchmark (retirement candidate)
assets.append(dict(asset_id="AST-BENCH22", title="Consumer-Goods Market-Sizing Benchmark 2022",
                   content_type="Proprietary IP", format="Spreadsheets/models", confidentiality_tier=1,
                   lifecycle_state="Stale", source_system="meridian_know", native_file_type=".xlsx",
                   practice="Strategy", industry="Consumer Goods", geography="North America",
                   engagement_id=random.choice(eng_ids), author_id=random.choice(author_ids),
                   owner_partner_id=random.choice(partner_ids),
                   created_date=datetime(2022, 3, 15).date(), last_reviewed_date=datetime(2022, 6, 1).date(),
                   native_object_id=f"!{fake.lexify('??????').upper()}{random.randint(100,999)}",
                   preview_uri="previews/AST-BENCH22.png", page_count=20, reuse_count=4,
                   asset_category="Models & Analysis", topic_area="External Forces",
                   topic_sub="Market Shift",
                   freshness_score=0.08, retirement_flag=True, dedup_cluster_id=None, is_canonical=False))

n_remaining = N - len(assets)
for i in range(n_remaining):
    aid = f"AST-{i:06d}"
    ct = pick(CONTENT_TYPES, [0.30, 0.20, 0.12, 0.15, 0.13, 0.10])
    fmt = pick(FORMATS, [0.45, 0.20, 0.18, 0.05, 0.05, 0.07])
    tier = int(np.random.choice([0, 1, 2, 3], p=[0.20, 0.50, 0.22, 0.08]))
    state = pick(LIFECYCLE, [0.10, 0.10, 0.60, 0.15, 0.05])
    practice = pick(PRACTICES, [0.35, 0.25, 0.22, 0.18])
    src = (pick(["imanage_work", "netdocuments"], [0.55, 0.45]) if tier == 3
           else pick(SOURCES, [0.35, 0.22, 0.15, 0.12, 0.09, 0.07]))
    # Weight creation toward the last ~3 years (70%), the rest older (up to ~12y).
    created = (days_ago(random.randint(1, 365 * 3)) if random.random() < 0.70
               else days_ago(random.randint(365 * 3, 365 * 12)))
    cat, area, sub = pick_classification()
    # stale assets: last reviewed > 24mo; fresh: recent
    if state == "Stale":
        reviewed = days_ago(random.randint(740, 365 * 8))
    else:
        reviewed = days_ago(random.randint(5, 700))
    age_days = (NOW.date() - reviewed.date()).days
    is_stale_flag = age_days > 730
    reuse = int(np.random.choice([np.random.randint(0, 6), np.random.randint(6, 40),
                                  np.random.randint(40, 200)], p=[0.7, 0.25, 0.05]))
    fresh = round(max(0.02, min(0.99, 1.0 - age_days / 3000 + reuse / 600)), 3)
    assets.append(dict(asset_id=aid,
                       title=f"{practice} {ct.split()[0]} — {fake.catch_phrase()}",
                       content_type=ct, format=fmt, confidentiality_tier=tier, lifecycle_state=state,
                       practice=practice, industry=random.choice(INDUSTRIES), geography=random.choice(GEOS),
                       engagement_id=random.choice(eng_ids), author_id=random.choice(author_ids),
                       owner_partner_id=random.choice(partner_ids),
                       created_date=created.date(), last_reviewed_date=reviewed.date(),
                       native_object_id=f"!{fake.lexify('??????').upper()}{random.randint(100,999)}",
                       preview_uri=f"previews/{aid}.png", page_count=random.randint(2, 60),
                       reuse_count=reuse, freshness_score=fresh,
                       asset_category=cat, topic_area=area, topic_sub=sub,
                       retirement_flag=bool(is_stale_flag and np.random.rand() < 0.3),
                       dedup_cluster_id=None, is_canonical=False))

assets_df = pd.DataFrame(assets)

# Make Risk & Regulatory the stale-Tier-2-heavy practice (visible signal for MEASURE)
rr_mask = (assets_df["practice"] == "Risk & Regulatory") & (assets_df["confidentiality_tier"] == 2)
rr_idx = assets_df[rr_mask].index.tolist()
for ix in rr_idx:
    if np.random.rand() < 0.6:
        assets_df.at[ix, "lifecycle_state"] = "Stale"
        assets_df.at[ix, "last_reviewed_date"] = days_ago(random.randint(740, 365 * 6)).date()
        assets_df.at[ix, "freshness_score"] = round(np.random.uniform(0.05, 0.25), 3)

# ----------------------------------------------------------------------------
# SANITIZATION_LOG — one run per Cleared/In-sanitization asset
# ----------------------------------------------------------------------------
ENTITY_TYPES = ["client_name", "person_pii", "financials", "project_codename"]
san = []

def make_entities(tier, n_pii, n_client, n_fin, n_code):
    ents, boxes = [], []
    page = 1
    for _ in range(n_client):
        c = round(np.random.uniform(0.88, 0.98), 3)
        ents.append(dict(entity_type="client_name", text=fake.company(), page=page, confidence=c))
        boxes.append(dict(page=page, x=round(np.random.uniform(0.1, 0.5), 3), y=round(np.random.uniform(0.05, 0.2), 3),
                          w=0.3, h=0.06, entity_type="client_name"))
    for _ in range(n_fin):
        c = round(np.random.uniform(0.85, 0.95), 3)
        ents.append(dict(entity_type="financials", text=f"${random.randint(10,990)}M revenue", page=page, confidence=c))
        boxes.append(dict(page=page, x=round(np.random.uniform(0.55, 0.7), 3), y=round(np.random.uniform(0.4, 0.6), 3),
                          w=0.25, h=0.18, entity_type="financials"))
    for _ in range(n_pii):
        c = round(np.random.uniform(0.80, 0.96), 3)
        ents.append(dict(entity_type="person_pii", text=fake.name(), page=random.randint(1, 3),
                         confidence=c))
        boxes.append(dict(page=ents[-1]["page"], x=round(np.random.uniform(0.1, 0.8), 3),
                          y=round(np.random.uniform(0.2, 0.85), 3), w=0.15, h=0.04, entity_type="person_pii"))
    for _ in range(n_code):
        ents.append(dict(entity_type="project_codename", text=f"Project {fake.color_name()}", page=page,
                         confidence=round(np.random.uniform(0.82, 0.94), 3)))
        boxes.append(dict(page=page, x=0.1, y=0.9, w=0.2, h=0.05, entity_type="project_codename"))
    return ents, boxes

san_eligible = assets_df[assets_df["lifecycle_state"].isin(["Cleared", "In-sanitization", "Stale", "Retired"])]
sidx = 0
for _, a in san_eligible.iterrows():
    tier = int(a["confidentiality_tier"])
    if a["asset_id"] == "AST-NS-DECK":
        n_pii, n_client, n_fin, n_code = 12, 1, 1, 1
        route, conf, decision, reviewer = "human-review", 0.94, "pending", None
        san_id = "SAN-NORTHSTAR"
    else:
        n_client = int(np.random.poisson(0.6 if tier >= 2 else 0.15))
        n_fin = int(np.random.poisson(0.5 if tier >= 2 else 0.1))
        n_pii = int(np.random.poisson(2 + tier * 2))
        n_code = int(np.random.poisson(0.3))
        ecount = n_pii + n_client + n_fin + n_code
        if tier == 3:
            route = "dual-review"
        elif tier == 2 or ecount >= 6:
            route = "human-review"
        elif ecount == 0:
            route = "clear-pass"
        else:
            route = str(np.random.choice(["clear-pass", "human-review"], p=[0.6, 0.4]))
        conf = round(np.random.uniform(0.78, 0.97), 3)
        decision = "approved" if a["lifecycle_state"] in ("Cleared", "Stale", "Retired") else \
            str(np.random.choice(["approved", "pending"], p=[0.7, 0.3]))
        reviewer = ("PSN-0001" if route != "clear-pass" else None)
        san_id = f"SAN-{sidx:06d}"; sidx += 1
    ents, boxes = make_entities(tier, n_pii, n_client, n_fin, n_code)
    before = f"previews/{a['asset_id']}_before.png" if a["asset_id"] == "AST-NS-DECK" else a["preview_uri"]
    after = f"previews/{a['asset_id']}_after.png" if a["asset_id"] == "AST-NS-DECK" else a["preview_uri"]
    san.append(dict(san_id=san_id, asset_id=a["asset_id"], run_id=f"RUN-{random.randint(10000,99999)}",
                    detected_entities=ents, entity_count=len(ents), confidence_score=conf,
                    triage_route=route, reviewer_id=reviewer, decision=decision,
                    before_preview_uri=before, after_preview_uri=after,
                    redaction_box_coords=boxes,
                    timestamp=(NOW - timedelta(days=random.randint(0, 56),
                                               hours=random.randint(0, 23))).isoformat()))
san_df = pd.DataFrame(san)

# ----------------------------------------------------------------------------
# ACCESS_REQUESTS — ~40 incl pending Northstar board request
# ----------------------------------------------------------------------------
acc = [dict(request_id="REQ-NORTHSTAR", asset_id="AST-NS-BOARD", requester_id="PSN-0002",
            owner_partner_id="PSN-0003", status="pending",
            requested_date=days_ago(2).date(), decided_date=None)]
tier3_assets = assets_df[assets_df["confidentiality_tier"] == 3]["asset_id"].tolist()
for i in range(1, 40):
    aid = random.choice(tier3_assets) if tier3_assets else "AST-NS-BOARD"
    status = str(np.random.choice(["approved", "denied", "pending"], p=[0.6, 0.2, 0.2]))
    rd = days_ago(random.randint(5, 200))
    acc.append(dict(request_id=f"REQ-{i:06d}", asset_id=aid,
                    requester_id=random.choice(author_ids), owner_partner_id=random.choice(partner_ids),
                    status=status, requested_date=rd.date(),
                    decided_date=(None if status == "pending" else (rd + timedelta(days=random.randint(1, 7))).date())))
acc_df = pd.DataFrame(acc)

# ----------------------------------------------------------------------------
# RETRIEVAL_EVENTS — ~5000, last 90d, drives MEASURE analytics
# ----------------------------------------------------------------------------
discoverable_ids = assets_df[assets_df["lifecycle_state"] == "Cleared"]["asset_id"].tolist()
QUERIES = ["consumer-goods market-entry growth strategy", "operating model design",
           "cost transformation proposal", "regulatory change IFRS 17", "market sizing model",
           "competitive teardown", "digital operating model", "post-merger integration playbook",
           "pricing strategy benchmark", "ESG reporting framework"]
events = []
# Northstar seeded events (the "2 withheld" moment)
for i in range(20):
    uid = "PSN-0002"
    events.append(dict(event_id=f"EVT-{i:08d}", user_id=uid,
                       query_text="consumer-goods market-entry growth strategy",
                       returned_asset_ids=["AST-NS-DECK", "AST-NS-MODEL"],
                       entitlement_filtered_count=2,
                       clicked_asset_id=("AST-NS-DECK" if np.random.rand() < 0.8 else None),
                       reused_flag=bool(np.random.rand() < 0.6),
                       timestamp=(NOW - timedelta(days=random.randint(0, 14), hours=random.randint(0, 23))).isoformat()))
for i in range(20, 5000):
    uid = random.choice(people_df["person_id"].tolist())
    q = random.choice(QUERIES)
    nret = random.randint(0, 6)
    ret = random.sample(discoverable_ids, min(nret, len(discoverable_ids))) if discoverable_ids else []
    filtered = int(np.random.choice([0, 1, 2, 3], p=[0.85, 0.08, 0.05, 0.02]))
    clicked = random.choice(ret) if ret and np.random.rand() < 0.62 else None
    events.append(dict(event_id=f"EVT-{i:08d}", user_id=uid, query_text=q,
                       returned_asset_ids=ret, entitlement_filtered_count=filtered,
                       clicked_asset_id=clicked, reused_flag=bool(clicked and np.random.rand() < 0.5),
                       timestamp=(NOW - timedelta(days=random.randint(0, 90), hours=random.randint(0, 23))).isoformat()))
events_df = pd.DataFrame(events)

# ----------------------------------------------------------------------------
# WRITE — convert dates to strings for parquet stability, write via spark
# ----------------------------------------------------------------------------
def to_str_dates(df, cols):
    for c in cols:
        df[c] = df[c].astype(str)
    return df

eng_df = to_str_dates(eng_df, ["start_date", "end_date"])
assets_df = to_str_dates(assets_df, ["created_date", "last_reviewed_date"])
acc_df = to_str_dates(acc_df, ["requested_date", "decided_date"])

def write(df, name):
    # complex/struct columns serialized as JSON strings for parquet portability
    sdf = spark.createDataFrame(df)
    sdf.write.mode("overwrite").parquet(f"{VOL}/{name}")
    print(f"wrote {name}: {len(df)} rows")

# Serialize array/struct columns to JSON strings (parsed in SDP silver)
people_df2 = people_df.copy()
people_df2["entitlement_practices"] = people_df2["entitlement_practices"].apply(json.dumps)
san_df2 = san_df.copy()
san_df2["detected_entities"] = san_df2["detected_entities"].apply(json.dumps)
san_df2["redaction_box_coords"] = san_df2["redaction_box_coords"].apply(json.dumps)
events_df2 = events_df.copy()
events_df2["returned_asset_ids"] = events_df2["returned_asset_ids"].apply(json.dumps)

write(people_df2, "people")
write(eng_df, "engagements")
write(assets_df, "assets")
write(san_df2, "sanitization_log")
write(acc_df, "access_requests")
write(events_df2, "retrieval_events")

print("\n=== SUMMARY ===")
print(f"people={len(people_df)} engagements={len(eng_df)} assets={len(assets_df)} "
      f"sanitization={len(san_df)} access_requests={len(acc_df)} retrieval_events={len(events_df)}")
print("Tier 2/3 pct:", round((assets_df['confidentiality_tier'] >= 2).mean() * 100, 1))
print("Stale pct:", round((assets_df['lifecycle_state'] == 'Stale').mean() * 100, 1))
print("Cleared pct:", round((assets_df['lifecycle_state'] == 'Cleared').mean() * 100, 1))
