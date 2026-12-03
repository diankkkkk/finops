"""Seed the subject (CUST-US-4471902) as REAL rows in Lakebase — no UI constants.

Writes:
  - subject_profile (1 row), subject_accounts (3 rows, with entity names), screening_thresholds (5)
  - 1,284 payments in payments_live with is_subject=true, across the three books, CLEAN BY
    CONSTRUCTION (build spec §5.2), on the NM + {TX,CA,FL,NY,IL} corridors, all legs under CTR.

The business account (BUS-2207) is "A1A Car Wash LLC" and sends a chunk of its payments to the
caterer "Los Pollos Hermanos" — so a search for "A1A" resolves the account and the transaction
list shows the Los Pollos payments (matches the spec's planted A1A↔Los Pollos link). The three
accounts hang off one customer (Walter White) as a classic 1:M customer→account hierarchy.

Run locally:  python demo/payment_network/notebooks/seed_subject.py   (Databricks CLI profile afc)
Deterministic: SEED=20260907.
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess

import psycopg

PROFILE, PROJECT, DB, SEED = "afc", "afc-screening-rt", "afc_demo", 20260907

# account_id, book, entity_name, channel, rails, branch, monitoring, accent, n_payments, rail_pool
ACCOUNTS = [
    ("PERS-8841", "Consumer Bank", "Walter H. White", "Mobile", "ACH · Zelle · card",
     "Digital only", "Retail ruleset", "#00A972", 418, ["ACH", "ZELLE", "CARD"]),
    ("BUS-2207", "Business Bank", "A1A Car Wash LLC", "Web + email", "Cash · ACH · RTP",
     "ABQ 3 sites", "SMB ruleset", "#E8A33D", 702, ["CASH", "ACH", "RTP"]),
    ("NPO-0417", "Institutional", "Blue Sky Trust Inc.", "Web + voice", "ACH · crypto on-ramp",
     "ABQ Central", "NPO ruleset", "#FF3621", 164, ["ACH", "CRYPTO"]),
]
CORRIDORS = ["TX", "CA", "FL", "NY", "IL"]
DEST_POOL = ["NM"] + CORRIDORS
# party_type per book for the subject's own (outgoing) payments; incoming rows are all C2B.
BOOK_PARTY = {"Consumer Bank": "C2B", "Business Bank": "B2B", "Institutional": "C2B"}
CLEAN_NAMES = [
    "Mesa Valley Supplies", "Rio Grande Logistics", "Desert Bloom Foods", "Sandia Property Mgmt",
    "Four Corners Fuel", "Pueblo Print Shop", "High Desert Hardware", "Turquoise Trail Cafe",
    "Enchantment Auto Parts", "Zia Cleaning Co", "Cibola Freight", "Petroglyph Media",
]
LOS_POLLOS = "Los Pollos Hermanos"          # A1A's frequent caterer counterparty (planted link)
TOP = {"high_value": 0.19, "low_value": 0.34, "aml": 0.41, "fraud": 0.22, "sanctions": 0.11}
# Fraud is out of the demo message — thresholds shown to the officer are high/low/aml/sanctions only.
THRESHOLDS = [("high_value", "High-value", 0.80, 1), ("low_value", "Low-value", 0.75, 2),
              ("aml", "AML screening", 0.82, 3), ("sanctions", "Sanctions", 0.85, 4)]
SUBJECT = ("CUST-US-4471902", "Walter H. White", "NM", "Albuquerque MSA",
           "Southwest Border HIFCA", 2.81, "HIGH", 161, "3 inbound, crypto rail")


def _cli(args):
    return json.loads(subprocess.run(["databricks", *args, "--profile", PROFILE, "-o", "json"],
                                     capture_output=True, text=True, check=True).stdout)


def _conn():
    branch = f"projects/{PROJECT}/branches/production"
    host = _cli(["postgres", "list-endpoints", branch])[0]["status"]["hosts"]["host"]
    token = _cli(["postgres", "generate-database-credential", f"{branch}/endpoints/primary"])["token"]
    user = _cli(["current-user", "me"])["userName"]
    return psycopg.connect(host=host, port=5432, dbname=DB, user=user, password=token, sslmode="require")


# Incoming payers per account (subject is the CREDITOR) — so the relationship view shows both
# directions. PERS = payroll/institutional deposits; BUS = car-wash customers; NPO = donors.
# (Previously inserted into Lakebase by hand; now reproducible here.)
INCOMING = {
    # account_id: (payer pool, rail pool, (amount_min, amount_max))
    "PERS-8841": (["ABQ School District", "Desert Sun Energy", "Gecko Staffing LLC",
                   "Mesilla Valley Foods", "NM State Treasury", "Rio Bravo Services LLC",
                   "Southwest Mining Corp"], ["ACH"], (2270, 5180)),
    "BUS-2207":  (["Amy Johnson", "Carlos Reyes", "Eva Martinez", "James Wilson", "John Carter",
                   "Lisa Park", "Maria Lopez", "Patricia Lee", "Robert Kim", "Sarah Chen",
                   "Tom Webb"], ["ACH", "CARD", "CASH"], (35, 310)),
    "NPO-0417":  (["Albuquerque Legacy Trust", "Desert Arts Council", "High Desert Philanthropy",
                   "NM Community Foundation", "Sandia Heights Fund", "Southwest Cultural Society"],
                  ["ACH"], (583, 9028)),
}
INCOMING_PER_ACCOUNT = 22


def build_incoming(rng):
    """Incoming (subject = creditor) rows: NM→NM, clean, 22 per account."""
    by_acct = {a[0]: a for a in ACCOUNTS}
    rows = []
    for account_id, (payers, rails, (lo, hi)) in INCOMING.items():
        a = by_acct[account_id]; entity, book = a[2], a[1]
        for _ in range(INCOMING_PER_ACCOUNT):
            rail = rng.choice(rails)
            rows.append({
                "payment_id": f"PAY-IN-{rng.getrandbits(64):016X}", "customer_id": SUBJECT[0],
                "account_id": account_id, "book": book, "rail": rail,
                "message_standard": "NACHA_ACH" if rail == "ACH" else "PROPRIETARY",
                "amount": round(rng.uniform(lo, hi), 2), "currency": "USD", "party_type": "C2B",
                "debtor_name": rng.choice(payers), "creditor_name": entity,   # subject is the creditor
                "origin_state": "NM", "dest_state": "NM",
                # clean + below the outgoing top-score caps so the "top vs threshold" panel is unaffected
                "high_value_score": round(rng.uniform(0, 0.15), 4), "low_value_score": round(rng.uniform(0, 0.30), 4),
                "aml_score": round(rng.uniform(0, 0.35), 4), "fraud_score": round(rng.uniform(0, 0.18), 4),
                "sanctions_score": round(rng.uniform(0, 0.10), 4),
                "screening_status": "clear", "verdict": "pass", "is_subject": True,
            })
    return rows


def build_payments(rng):
    rows, forced, seq = [], {d: False for d in TOP}, 0
    for a in ACCOUNTS:
        account_id, book, rail_pool = a[0], a[1], a[9]
        for _ in range(a[8]):
            seq += 1
            rail = rng.choice(rail_pool)
            cap = 9600 if rail == "CASH" else 14000
            amount = round(rng.uniform(500, cap), 2)
            # A1A Car Wash sends ~35% of its payments to Los Pollos Hermanos
            if account_id == "BUS-2207" and rng.random() < 0.35:
                counterparty = LOS_POLLOS
            else:
                counterparty = rng.choice(CLEAN_NAMES)
            scores = {}
            for d, top in TOP.items():
                if not forced[d]:
                    scores[d] = top; forced[d] = True
                else:
                    scores[d] = round(rng.uniform(0, top), 4)
            rows.append({
                "payment_id": f"PAY-SUBJ-{seq}", "customer_id": SUBJECT[0], "account_id": account_id,
                "book": book, "rail": rail, "party_type": BOOK_PARTY.get(book, "C2B"),
                "message_standard": "NACHA_ACH" if rail == "ACH" else ("ISO20022_PACS008" if rail == "RTP" else "PROPRIETARY"),
                "amount": amount, "currency": "USD", "debtor_name": SUBJECT[1], "creditor_name": counterparty,
                "origin_state": "NM", "dest_state": rng.choice(DEST_POOL),
                "high_value_score": scores["high_value"], "low_value_score": scores["low_value"],
                "aml_score": scores["aml"], "fraud_score": scores["fraud"], "sanctions_score": scores["sanctions"],
                "screening_status": "clear", "verdict": "pass", "is_subject": True,
            })
    return rows


def main():
    global PROFILE, PROJECT
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=PROFILE)
    ap.add_argument("--project", default=PROJECT)
    a = ap.parse_args()
    PROFILE = a.profile
    PROJECT = a.project
    rng = random.Random(SEED)
    rows = build_payments(rng) + build_incoming(rng)   # 1,284 outgoing + 66 incoming
    assert len(rows) == 1350, len(rows)
    with _conn() as conn, conn.cursor() as cur:
        # Additive migrations — require table ownership. Guarded so a non-owner reseed still runs when
        # the columns already exist (an owner/superuser adds them once; see the ALTERs in lakebase_ddl.sql).
        for ddl in ("ALTER TABLE subject_accounts ADD COLUMN IF NOT EXISTS entity_name TEXT",
                    "ALTER TABLE payments_live ADD COLUMN IF NOT EXISTS party_type TEXT"):
            try:
                cur.execute(ddl); conn.commit()
            except psycopg.errors.InsufficientPrivilege:
                conn.rollback()
                col = ddl.split("EXISTS ", 1)[1].split()[0]
                tbl = ddl.split("TABLE ", 1)[1].split()[0]
                if not cur.execute("SELECT 1 FROM information_schema.columns WHERE table_name=%s AND column_name=%s",
                                   (tbl, col)).fetchone():
                    raise SystemExit(f"seed: column {tbl}.{col} is missing and this role can't ALTER it; "
                                     f"have the table owner run: ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS {col} TEXT")
        cur.execute("DELETE FROM payments_live WHERE is_subject OR payment_id LIKE 'PAY-FRAUD%'")  # clean re-seed + drop fraud preview
        cols = ["payment_id", "customer_id", "account_id", "book", "rail", "message_standard",
                "amount", "currency", "party_type", "debtor_name", "creditor_name", "origin_state", "dest_state",
                "high_value_score", "low_value_score", "aml_score", "fraud_score", "sanctions_score",
                "screening_status", "verdict", "is_subject"]
        ph = ", ".join(["%s"] * len(cols))
        cur.executemany(f'INSERT INTO payments_live ({", ".join(cols)}, screened_at) VALUES ({ph}, now()) '
                        f'ON CONFLICT (payment_id) DO NOTHING', [tuple(r[c] for c in cols) for r in rows])

        cur.execute("DELETE FROM subject_profile")
        cur.execute("INSERT INTO subject_profile (customer_id,name,home_state,home_msa,designation,"
                    "residual,band,business_day,cross_border) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)", SUBJECT)
        cur.execute("DELETE FROM subject_accounts")
        cur.executemany(
            "INSERT INTO subject_accounts (account_id,customer_id,book,entity_name,channel,rails,branch,monitoring,accent) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            [(a[0], SUBJECT[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]) for a in ACCOUNTS])
        cur.execute("DELETE FROM screening_thresholds")
        cur.executemany("INSERT INTO screening_thresholds (dimension,label,threshold,sort_order) VALUES (%s,%s,%s,%s)", THRESHOLDS)
        conn.commit()
    print(f"seeded {len(rows)} subject payments (1284 outgoing + 66 incoming) + profile/accounts(entity)/thresholds; fraud preview removed")


if __name__ == "__main__":
    main()
