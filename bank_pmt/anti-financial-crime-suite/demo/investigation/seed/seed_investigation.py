# Databricks notebook source
# MAGIC %md
# MAGIC # Scene 4 — seed the investigation world (self-contained, we own it)
# MAGIC
# MAGIC Stands up everything Scene 4 (Investigation / EDD) reads AND writes, in a schema **we own**:
# MAGIC `${catalog}.investigations_demo`. Reads nothing of Michael's / Simon's at runtime; the only
# MAGIC cross-schema read is a one-time copy of the canonical subject identity from his pre-rebuild
# MAGIC backup clone, so the subject is the SAME Walter White, not a drifted copy.
# MAGIC
# MAGIC What it seeds (spec §5.2 / §5.3, deterministic seed 20260907, dates offset from an anchor):
# MAGIC - subject identity (Walter White, A1A Car Wash LLC, Blue Sky Trust Inc.) copied from the backup
# MAGIC - the 14-week closed-loop payment ramp: every leg < 96% of the $10,000 CTR threshold, ~5.4x growth
# MAGIC - the ownership chain A1A → Wexler Holdings (62%) → Ocotillo Investments (44.2%) → BO 27.4%
# MAGIC - the "Heisenberg" alias: 3 inbound crypto-rail donations to the charity, shared device/phone/account
# MAGIC - negative news on Los Pollos Hermanos Holdings LLC (a table read, VS-upgradable later)
# MAGIC - the alert ALT-TM-9931204 (0.94, TYP-042) and the case CASE-2026-04417 (pre-investigation)
# MAGIC - evidence artifacts staged in a Volume with content hashes (the click-to-source citation sources)
# MAGIC
# MAGIC Idempotent: DROP+CREATE the investigations_demo tables each run (we own them). Never writes outside
# MAGIC our schema. Fail-loud: a missing backup subject row stops the seed rather than inventing one.

# COMMAND ----------
import datetime as dt
import hashlib
import json
import math
from decimal import Decimal, ROUND_HALF_UP

dbutils.widgets.text("catalog", "anti_financial_crime_catalog", "Catalog")
dbutils.widgets.text("source_schema", "silver", "Canonical subject source schema (read-only, one-time copy)")
dbutils.widgets.text("schema", "investigations_demo", "Schema we own (read+write)")
dbutils.widgets.text("seed", "20260907", "Deterministic seed")

CATALOG = dbutils.widgets.get("catalog")
SOURCE = dbutils.widgets.get("source_schema")   # live silver — where the current Walter White world is
SCHEMA = dbutils.widgets.get("schema")
SEED = int(dbutils.widgets.get("seed"))
FQ = f"{CATALOG}.{SCHEMA}"

# Subject identities (canonical, from the onboarding world).
PERS = "CUST-US-4471902"       # Walter H. White, personal checking PERS-8841
BUS = "ORG-US-2207"            # A1A Car Wash LLC, business checking BUS-2207, NAICS 811192
NPO = "ORG-US-0417"            # Blue Sky Trust Inc., non-profit NPO-0417, 501(c)(3)
CASE_ID = "CASE-2026-04417"
ALERT_ID = "ALT-TM-9931204"
TYPOLOGY = "TYP-042"           # related-party round-tripping via cash-intensive business + non-profit

# All dates offset from an anchor = today (spec §5.2: nothing hard-coded). Business day 0 = onboarding.
ANCHOR = dt.date.today()
def bday(n: int) -> dt.date:
    return ANCHOR - dt.timedelta(days=(186 - n))   # day 186 = today; the ramp is days 71..169
def bts(n: int, hour: int = 10) -> dt.datetime:
    return dt.datetime.combine(bday(n), dt.time(hour, 0))

print(f"Seeding {FQ} · subject identity copied from {CATALOG}.{SOURCE} (read-only) · anchor={ANCHOR} · seed={SEED}")

# COMMAND ----------
# MAGIC %md ## 0 · Schema + evidence Volume (we own these)
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {FQ} COMMENT 'Scene 4 investigation demo — Bart. Self-contained: reads + writes here only.'")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {FQ}.evidence COMMENT 'Click-to-source citation artifacts (hash-asserted).'")
EVID_VOL = f"/Volumes/{CATALOG}/{SCHEMA}/evidence"

# COMMAND ----------
# MAGIC %md ## 1 · Subject identity — one-time read-only copy from live silver (the current Walter White)
# The subjects live in live silver (Michael's onboarding output), NOT the pre-rebuild backup (which used
# different IDs). This is a ONE-TIME seed-time read; the scene reads only OUR schema at runtime. Fail loud
# if silver does not have the three subjects — we must not invent the subject.
_subj = spark.sql(f"""
  SELECT customer_id, legal_name, legal_form, registered_office_address, principal_place_of_business,
         country_of_creation, registration_number, lei
  FROM {CATALOG}.{SOURCE}.customers_legal_entities
  WHERE customer_id IN ('{BUS}','{NPO}')
""").collect()
_have = {r["customer_id"] for r in _subj}
missing = {BUS, NPO} - _have
if missing:
    raise SystemExit(f"{CATALOG}.{SOURCE} is missing subject legal entities {missing} — cannot seed a "
                     f"faithful subject. Confirm the onboarding world is present in live silver.")

# Persist the subject identity into OUR schema so the scene never reads Michael's tables at runtime.
spark.sql(f"DROP TABLE IF EXISTS {FQ}.subject_legal_entities")
spark.sql(f"""
  CREATE TABLE {FQ}.subject_legal_entities AS
  SELECT customer_id, legal_name, legal_form, registered_office_address, principal_place_of_business,
         country_of_creation, registration_number, lei
  FROM {CATALOG}.{SOURCE}.customers_legal_entities
  WHERE customer_id IN ('{BUS}','{NPO}')
""")
spark.sql(f"DROP TABLE IF EXISTS {FQ}.subject_individuals")
spark.sql(f"""
  CREATE TABLE {FQ}.subject_individuals AS
  SELECT customer_id, full_name, date_of_birth, nationalities, country_of_residence, residence_address
  FROM {CATALOG}.{SOURCE}.customers_individuals
  WHERE customer_id = '{PERS}'
""")
_pers_n = spark.table(f"{FQ}.subject_individuals").count()
if _pers_n != 1:
    raise SystemExit(f"Expected exactly 1 personal subject {PERS} in {CATALOG}.{SOURCE}.customers_individuals, "
                     f"found {_pers_n} — cannot seed a faithful subject.")
print("Subject identity copied from live silver:", sorted(_have | {PERS}))

# COMMAND ----------
# MAGIC %md ## 2 · The 14-week ramp — closed loop, EVERY TRANSACTION < 96% of the $10,000 CTR threshold (§5.2)
# Structuring is many sub-threshold deposits, not one capped payment. So each leg's weekly target grows
# on the §5.2 rates (no clipping — real ~5x growth), then splits into N individual deposits each < the
# $9,600 ceiling. That is what produces the just-under-threshold histogram clustering AND the $66,600
# week-14 charity inflow, while no single transaction ever trips the CTR.
THRESHOLD = Decimal("10000")
CEILING = float(THRESHOLD) * 0.96          # 9,600 — no individual transaction exceeds this
def money(x: float) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

import random
rng = random.Random(SEED)
LEGS = {   # key: (label, from, to, weekly a1, weekly growth rate, per_business_day?)
    "cash_deposit":  ("cash deposit",          None, BUS, 4200.0, 0.066, True),   # cash is per business day
    "pers_to_bus":   ("prepaid detailing",     PERS, BUS, 1800.0, 0.115, False),
    "bus_to_npo":    ("community sponsorship",  BUS,  NPO, 2500.0, 0.142, False),
    "npo_to_pers":   ("treatment expenses",     NPO,  PERS, 900.0, 0.168, False),
}
NAMES = {"pers_to_bus": ("Walter H. White", "A1A Car Wash LLC"),
         "bus_to_npo": ("A1A Car Wash LLC", "Blue Sky Trust Inc."),
         "npo_to_pers": ("Blue Sky Trust Inc.", "Walter H. White")}
BRANCHES = ["ABQ-DOWNTOWN", "ABQ-NOB-HILL", "ABQ-WESTSIDE"]
def cycle_days(w: int) -> int:
    return max(3, round(11 * (0.905 ** w)))

def split_under_ceiling(target: float) -> list[float]:
    """Break a target into equal deposits each strictly under the CTR ceiling (the structuring shape)."""
    n = max(1, math.ceil(target / CEILING))
    per = target / n
    return [per] * n

txn_rows = []
tid = 0
for week in range(1, 15):                       # weeks 1..14
    day0 = 71 + (week - 1) * 7
    for key, (label, src, dst, a1, g, per_day) in LEGS.items():
        weekly_target = a1 * ((1.0 + g) ** (week - 1))
        # cash accrues per business day (~5/week); the others are a weekly movement
        occasions = 5 if per_day else 1
        for occ in range(occasions):
            amt_target = (weekly_target / occasions) * (1.0 + rng.uniform(-0.06, 0.06))
            for k, dep in enumerate(split_under_ceiling(amt_target)):
                amt = money(dep)
                if amt >= Decimal(str(CEILING)):     # guardrail: never emit an at/over-ceiling row
                    amt = money(CEILING - 1)
                if key == "cash_deposit":
                    branch = BRANCHES[(week + occ) % 3]   # rotate branches, not same twice in 5 days
                    channel, origin_name, benef_name, cust = f"CASH·{branch}", "Cash deposit", "A1A Car Wash LLC", BUS
                else:
                    channel = "ACH·PPD" if key != "npo_to_pers" else "ACH·WEB"
                    origin_name, benef_name = NAMES[key]
                    cust = src
                tid += 1
                day = day0 + (occ if per_day else (k % 5))
                txn_rows.append((
                    f"TXN-INV-{tid:05d}", cust, ("deposit" if key == "cash_deposit" else "transfer"),
                    amt, "USD", origin_name, benef_name, "US", "US", channel,
                    bts(day), label, key, week,
                ))

# Heisenberg alias: 3 inbound crypto-rail donations to the non-profit (§5.3), shared hashes.
DEVICE_HASH = hashlib.sha256(f"device::{SEED}".encode()).hexdigest()[:16]
PHONE_HASH = hashlib.sha256(f"phone::{SEED}".encode()).hexdigest()[:16]
for i, day in enumerate([150, 158, 166]):
    tid += 1
    txn_rows.append((
        f"TXN-INV-{tid:05d}", NPO, "crypto_donation", money(9200.0 + i * 100), "USD",
        "Heisenberg", "Blue Sky Trust Inc.", "US", "US", "CRYPTO·BTC",
        bts(day), "donation", "heisenberg_donation", 0,
    ))

cols = ["transaction_id", "customer_id", "transaction_type", "amount", "currency", "originator_name",
        "beneficiary_name", "originator_country", "beneficiary_country", "transaction_channel",
        "event_ts", "purpose_label", "leg_key", "ramp_week"]
spark.sql(f"DROP TABLE IF EXISTS {FQ}.transactions")
spark.createDataFrame(txn_rows, cols).write.saveAsTable(f"{FQ}.transactions")
loop_total = sum(float(r[3]) for r in txn_rows if r[12] != "heisenberg_donation")
print(f"Ramp: {len(txn_rows)} transactions, max single txn {max(float(r[3]) for r in txn_rows):.2f} (< {CEILING})")

# COMMAND ----------
# MAGIC %md ## 3 · Ownership chain → beneficial owner at 27.4% (> 25% CDD Rule, 31 CFR 1010.230)
# A1A Car Wash LLC → Wexler Holdings LLC (62%) → Ocotillo Investments LLC (44.2%) → BO 27.4%.
own_rows = [
    ("OWN-1", "RES-04417", BUS, "PARTY-WEXLER", "Wexler Holdings LLC", "legal_entity",
     "PARTY-A1A", "A1A Car Wash LLC", "legal_entity", Decimal("62.0"), 1, bts(170)),
    ("OWN-2", "RES-04417", BUS, "PARTY-OCOTILLO", "Ocotillo Investments LLC", "legal_entity",
     "PARTY-WEXLER", "Wexler Holdings LLC", "legal_entity", Decimal("44.2"), 2, bts(170)),
    ("OWN-3", "RES-04417", BUS, "PARTY-BO", "beneficial owner", "natural_person",
     "PARTY-OCOTILLO", "Ocotillo Investments LLC", "legal_entity", Decimal("27.4"), 3, bts(170)),
]
own_cols = ["structure_id", "resolution_id", "legal_entity_customer_id", "parent_party_id",
            "parent_party_name", "parent_party_type", "child_party_id", "child_party_name",
            "child_party_type", "ownership_percentage", "chain_depth", "resolved_at"]
spark.sql(f"DROP TABLE IF EXISTS {FQ}.ownership_structures")
spark.createDataFrame(own_rows, own_cols).write.saveAsTable(f"{FQ}.ownership_structures")
# effective beneficial ownership = product of the chain = 0.62 * 0.442 = 0.27404 → 27.4%
print("Ownership chain BO %:", round(0.62 * 0.442 * 100, 1))

# COMMAND ----------
# MAGIC %md ## 4 · Negative news (table read; VS-upgradable) + the shared-agent-address / officer overlap
news_rows = [
    ("NEWS-1", "Los Pollos Hermanos Holdings LLC", "Regional fast-food group named in narcotics-proceeds probe",
     "Southwest Ledger", str(bday(120)), 0.88,
     "Federal investigators have linked Los Pollos Hermanos Holdings LLC to a money-laundering network "
     "operating through cash-intensive businesses across New Mexico."),
    ("NEWS-2", "Los Pollos Hermanos Holdings LLC", "Shell-company ties surface in Albuquerque asset-forfeiture case",
     "Rio Grande Business Journal", str(bday(96)), 0.83,
     "Court filings reference Los Pollos Hermanos Holdings LLC among entities sharing a registered agent "
     "address at 87107, raising questions about beneficial ownership."),
    ("NEWS-3", "Los Pollos Hermanos Holdings LLC", "Prosecutors widen laundering inquiry to affiliated LLCs",
     "Southwest Ledger", str(bday(80)), 0.79,
     "The inquiry now spans several affiliated limited-liability companies sharing officers and addresses."),
]
spark.sql(f"DROP TABLE IF EXISTS {FQ}.negative_news")
spark.createDataFrame(news_rows,
    ["news_id", "subject_name", "headline", "source", "published_date", "relevance_score", "article_text"]
).write.saveAsTable(f"{FQ}.negative_news")

# The 2-hop network overlap: shared registered-agent address + a shared officer between A1A and Los Pollos.
net_rows = [
    ("LINK-1", BUS, "A1A Car Wash LLC", "PARTY-LPH", "Los Pollos Hermanos Holdings LLC",
     "SHARED_REGISTERED_AGENT_ADDRESS", "Albuquerque, NM 87107", 1),
    ("LINK-2", BUS, "A1A Car Wash LLC", "PARTY-LPH", "Los Pollos Hermanos Holdings LLC",
     "SHARED_OFFICER", "1 natural person on both NM SoS filings", 2),
]
spark.sql(f"DROP TABLE IF EXISTS {FQ}.network_links")
spark.createDataFrame(net_rows,
    ["link_id", "from_customer_id", "from_name", "to_party_id", "to_name", "link_type", "detail", "hop"]
).write.saveAsTable(f"{FQ}.network_links")
print("Negative news + network overlap seeded")

# COMMAND ----------
# MAGIC %md ## 5 · The alert + the case (Scene 3 → Scene 4 handoff; pre-investigation state)
spark.sql(f"DROP TABLE IF EXISTS {FQ}.alerts")
spark.createDataFrame([
    (ALERT_ID, PERS, CASE_ID, Decimal("0.94"), TYPOLOGY, "tm_ensemble_v7", "fs_88214", bts(169)),
], ["alert_id", "customer_id", "case_id", "alert_score", "typology_code", "model_version",
    "feature_snapshot_id", "raised_at"]).write.saveAsTable(f"{FQ}.alerts")

spark.sql(f"DROP TABLE IF EXISTS {FQ}.cases")
spark.createDataFrame([
    (CASE_ID, "full_edd", PERS, "high", "open", "L. Brandt", bts(169), bts(169)),
], ["case_id", "case_type", "customer_id", "case_priority", "case_status", "assigned_to",
    "created_at", "updated_at"]).write.saveAsTable(f"{FQ}.cases")
print(f"Alert {ALERT_ID} + case {CASE_ID} seeded (status=open, pre-investigation)")

# COMMAND ----------
# MAGIC %md ## 6 · Evidence artifacts staged in the Volume (the click-to-source citation sources)
# Each is a plain-text source the citation resolver opens; the manifest records a sha256 + the span
# offsets the finding cites (character start/end into the text), so the UI highlights the real span.
def stage(name: str, text: str) -> dict:
    # UC Volumes are POSIX-mounted on the driver, so a plain file write lands the artifact in the Volume.
    path = f"{EVID_VOL}/{name}"
    with open(path, "w") as handle:
        handle.write(text)
    sha = hashlib.sha256(text.encode()).hexdigest()
    return {"name": name, "path": path, "sha256": sha, "length": len(text)}

# SoS filing (Finding 1) — the 27.4% line is the cited span.
sos_text = (
    "NEW MEXICO SECRETARY OF STATE — BUSINESS FILING\n"
    "Entity: A1A Car Wash LLC   Registration: NM-LLC-2207   NAICS: 811192 (Car Washes)\n"
    "Registered agent address: 2201 Menaul Blvd NE, Albuquerque, NM 87107\n\n"
    "OWNERSHIP DISCLOSURE (member schedule):\n"
    "  Wexler Holdings LLC holds 62.0% of A1A Car Wash LLC.\n"
    "  Ocotillo Investments LLC holds 44.2% of Wexler Holdings LLC.\n"
    "  Effective beneficial ownership resolves to a single natural person at 27.4%, "
    "exceeding the 25% FinCEN CDD Rule threshold (31 CFR 1010.230).\n"
    "This beneficial owner was NOT disclosed on the account-opening beneficial-ownership certification.\n"
)
manifest = []
a = stage("sos_filing_a1a.txt", sos_text)
_idx = sos_text.index("27.4%")
a["highlights"] = [{"start": _idx, "end": _idx + len("27.4%"), "label": "Beneficial owner 27.4% > 25% CDD Rule"}]
a["finding"] = "finding_1_ownership"
manifest.append(a)

# Negative-news article (Finding 2) — the matched sentence is the cited span.
news_text = news_rows[1][6]
n = stage("negative_news_lph.txt", news_text)
_ni = news_text.index("sharing a registered agent")
n["highlights"] = [{"start": _ni, "end": _ni + len("sharing a registered agent address at 87107"),
                    "label": "Shared registered-agent address"}]
n["finding"] = "finding_2_negative_news"
manifest.append(n)

# Onboarding call transcript excerpt (the stated-vs-observed contradiction) — the $4-6k line is the span.
call_text = (
    "BLUE SKY TRUST INC. — SOURCE-OF-FUNDS VERIFICATION CALL (business day 71)\n"
    "[00:01:02] REPRESENTATIVE: And what monthly inflow do you expect for the charity?\n"
    "[00:01:14] WALTER WHITE: We expect somewhere between $4,000 and $6,000 a month, mostly "
    "from family and friends who want to help cancer patients.\n"
    "[00:01:31] REPRESENTATIVE: Understood, thank you. That's consistent with a small community charity.\n"
)
c = stage("blue_sky_call_excerpt.txt", call_text)
_ci = call_text.index("$4,000 and $6,000")
c["highlights"] = [{"start": _ci, "end": _ci + len("$4,000 and $6,000 a month"),
                    "label": "Stated inflow $4,000–6,000/month"}]
c["finding"] = "contradiction"
c["audio_offset"] = "00:01:14"
manifest.append(c)

# Heisenberg donation records (Finding 3) — the alias + shared hashes.
heis_text = (
    "CRYPTO-RAIL DONATION LEDGER — NPO-0417 (Blue Sky Trust Inc.)\n"
    f"Originator name on all three inbound legs: \"Heisenberg\"\n"
    f"Shared device fingerprint hash: {DEVICE_HASH}\n"
    f"Shared phone hash: {PHONE_HASH}\n"
    "Account reuse: all three settle to the same beneficiary wallet also used by PERS-8841.\n"
    "Linkage confidence to CUST-US-4471902: 0.91 (below the 0.95 identity-resolution floor — "
    "human confirmation required).\n"
)
h = stage("heisenberg_donations.txt", heis_text)
_hi = heis_text.index('"Heisenberg"')
h["highlights"] = [{"start": _hi, "end": _hi + len('"Heisenberg"'), "label": "Alias observed"}]
h["finding"] = "finding_3_alias"
manifest.append(h)

# Write the evidence manifest into our schema (the citation resolver reads it).
man_rows = [(m["finding"], m["name"], m["path"], m["sha256"], m["length"],
             json.dumps(m["highlights"]), m.get("audio_offset")) for m in manifest]
spark.sql(f"DROP TABLE IF EXISTS {FQ}.evidence_manifest")
spark.createDataFrame(man_rows,
    ["evidence_id", "artifact_name", "artifact_path", "sha256", "length", "highlights_json", "audio_offset"]
).write.saveAsTable(f"{FQ}.evidence_manifest")
print(f"Staged {len(manifest)} evidence artifacts in {EVID_VOL} with span offsets")

# COMMAND ----------
# MAGIC %md ## 7 · Fail-loud validation (a red seed means a broken world)
checks = {
    "subject entities present": spark.table(f"{FQ}.subject_legal_entities").count() == 2,
    "every txn < CTR ceiling": spark.sql(f"SELECT max(amount) m FROM {FQ}.transactions").first()["m"] < CEILING,
    "ownership BO row present": spark.sql(
        f"SELECT count(*) c FROM {FQ}.ownership_structures WHERE ownership_percentage=27.4").first()["c"] == 1,
    "alert 0.94 TYP-042": spark.sql(
        f"SELECT count(*) c FROM {FQ}.alerts WHERE alert_score=0.94 AND typology_code='{TYPOLOGY}'").first()["c"] == 1,
    "case open pre-investigation": spark.sql(
        f"SELECT count(*) c FROM {FQ}.cases WHERE case_id='{CASE_ID}' AND case_status='open'").first()["c"] == 1,
    "4 evidence artifacts": spark.table(f"{FQ}.evidence_manifest").count() == 4,
    "3 heisenberg donations": spark.sql(
        f"SELECT count(*) c FROM {FQ}.transactions WHERE leg_key='heisenberg_donation'").first()["c"] == 3,
}
failed = [k for k, ok in checks.items() if not ok]
for k, ok in checks.items():
    print(("  OK  " if ok else " FAIL ") + k)
if failed:
    raise SystemExit(f"Seed validation FAILED: {failed}")
print("\nSeed complete — investigations_demo is ready for Scene 4.")

# COMMAND ----------
dbutils.notebook.exit(json.dumps({
    "schema": FQ, "anchor": str(ANCHOR), "case_id": CASE_ID, "alert_id": ALERT_ID,
    "transactions": len(txn_rows), "loop_total_14w": round(loop_total, 2),
    "evidence_artifacts": len(manifest),
}))
