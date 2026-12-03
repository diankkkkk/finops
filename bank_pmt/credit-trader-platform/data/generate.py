"""
Synthetic data generator for Credit Trader demo.

Creates `trader` catalog + `trader.rfq.*` tables in Unity Catalog and loads
realistic synthetic credit-trading RFQ data.

Usage:
    python data/generate.py --profile fevm-fins-demo

Tunables (env vars or CLI flags):
    NUM_RFQS (default 4000)
    NUM_CLIENTS (default 40)
    NUM_DEALERS (default 18)
    NUM_SECURITIES (default 250)
"""

from __future__ import annotations

import argparse
import os
import random
from datetime import datetime, timedelta, date
from pathlib import Path

from databricks import sql as dbsql
from databricks.sdk import WorkspaceClient


CLIENTS = [
    ("PIMCO", "asset_manager", "NA", "Tier 1"),
    ("BlackRock", "asset_manager", "NA", "Tier 1"),
    ("Vanguard", "asset_manager", "NA", "Tier 1"),
    ("Fidelity", "asset_manager", "NA", "Tier 1"),
    ("Wellington", "asset_manager", "NA", "Tier 1"),
    ("T. Rowe Price", "asset_manager", "NA", "Tier 2"),
    ("AllianceBernstein", "asset_manager", "NA", "Tier 2"),
    ("MFS Investment", "asset_manager", "NA", "Tier 2"),
    ("Capital Group", "asset_manager", "NA", "Tier 1"),
    ("Franklin Templeton", "asset_manager", "NA", "Tier 2"),
    ("Manulife IM", "asset_manager", "NA", "Tier 1"),
    ("Sun Life Capital", "insurance", "NA", "Tier 1"),
    ("CPPIB", "pension", "NA", "Tier 1"),
    ("OTPP", "pension", "NA", "Tier 1"),
    ("CDPQ", "pension", "NA", "Tier 1"),
    ("PSP Investments", "pension", "NA", "Tier 2"),
    ("OMERS", "pension", "NA", "Tier 1"),
    ("BCI", "pension", "NA", "Tier 2"),
    ("Mackenzie Investments", "asset_manager", "NA", "Tier 2"),
    ("CI Financial", "asset_manager", "NA", "Tier 3"),
    ("Bridgewater", "hedge_fund", "NA", "Tier 1"),
    ("Citadel", "hedge_fund", "NA", "Tier 1"),
    ("Millennium", "hedge_fund", "NA", "Tier 1"),
    ("D.E. Shaw", "hedge_fund", "NA", "Tier 2"),
    ("Two Sigma", "hedge_fund", "NA", "Tier 2"),
    ("Brookfield AM", "asset_manager", "NA", "Tier 1"),
    ("Allianz GI", "insurance", "EMEA", "Tier 1"),
    ("AXA IM", "insurance", "EMEA", "Tier 1"),
    ("Amundi", "asset_manager", "EMEA", "Tier 1"),
    ("Schroders", "asset_manager", "EMEA", "Tier 2"),
    ("Aviva Investors", "insurance", "EMEA", "Tier 2"),
    ("Legal & General", "insurance", "EMEA", "Tier 2"),
    ("Nikko AM", "asset_manager", "APAC", "Tier 2"),
    ("Nomura AM", "asset_manager", "APAC", "Tier 2"),
    ("HSBC Global AM", "asset_manager", "APAC", "Tier 2"),
    ("Fullerton FM", "asset_manager", "APAC", "Tier 3"),
    ("Mawer", "asset_manager", "NA", "Tier 3"),
    ("Beutel Goodman", "asset_manager", "NA", "Tier 3"),
    ("Connor Clark & Lunn", "asset_manager", "NA", "Tier 3"),
    ("Leith Wheeler", "asset_manager", "NA", "Tier 3"),
]

DEALERS = [
    ("RBC Capital Markets", "NA"),
    ("BMO Capital Markets", "NA"),
    ("TD Securities", "NA"),
    ("Scotiabank GBM", "NA"),
    ("CIBC Capital Markets", "NA"),
    ("National Bank Financial", "NA"),
    ("Goldman Sachs", "NA"),
    ("JPMorgan", "NA"),
    ("Morgan Stanley", "NA"),
    ("BofA Securities", "NA"),
    ("Citi", "NA"),
    ("Wells Fargo", "NA"),
    ("Barclays", "EMEA"),
    ("Deutsche Bank", "EMEA"),
    ("BNP Paribas", "EMEA"),
    ("HSBC", "EMEA"),
    ("UBS", "EMEA"),
    ("Nomura", "APAC"),
]

# (issuer, sector) — mix of Canadian + US + select EMEA names
ISSUERS = [
    ("Royal Bank of Canada", "Financials"),
    ("Toronto-Dominion Bank", "Financials"),
    ("Bank of Montreal", "Financials"),
    ("Bank of Nova Scotia", "Financials"),
    ("CIBC", "Financials"),
    ("National Bank of Canada", "Financials"),
    ("Sun Life Financial", "Financials"),
    ("Manulife Financial", "Financials"),
    ("Great-West Lifeco", "Financials"),
    ("Brookfield Corp", "Financials"),
    ("Enbridge", "Energy"),
    ("TC Energy", "Energy"),
    ("Pembina Pipeline", "Energy"),
    ("Suncor Energy", "Energy"),
    ("Canadian Natural Resources", "Energy"),
    ("Cenovus Energy", "Energy"),
    ("Imperial Oil", "Energy"),
    ("Hydro One", "Utilities"),
    ("Fortis Inc", "Utilities"),
    ("Emera", "Utilities"),
    ("Canadian Utilities", "Utilities"),
    ("BCE Inc", "Telecom"),
    ("Rogers Communications", "Telecom"),
    ("TELUS", "Telecom"),
    ("Shopify", "Tech"),
    ("CGI Group", "Tech"),
    ("Open Text", "Tech"),
    ("Constellation Software", "Tech"),
    ("Loblaw Companies", "Consumer"),
    ("Metro Inc", "Consumer"),
    ("Empire Company", "Consumer"),
    ("Alimentation Couche-Tard", "Consumer"),
    ("Magna International", "Industrials"),
    ("Bombardier", "Industrials"),
    ("CAE Inc", "Industrials"),
    ("Canadian National Railway", "Industrials"),
    ("Canadian Pacific Kansas City", "Industrials"),
    ("WSP Global", "Industrials"),
    ("Stantec", "Industrials"),
    ("Nutrien", "Materials"),
    ("Teck Resources", "Materials"),
    ("First Quantum Minerals", "Materials"),
    ("Apple Inc", "Tech"),
    ("Microsoft Corp", "Tech"),
    ("Alphabet Inc", "Tech"),
    ("Amazon.com", "Tech"),
    ("Meta Platforms", "Tech"),
    ("NVIDIA", "Tech"),
    ("Oracle", "Tech"),
    ("IBM", "Tech"),
    ("Salesforce", "Tech"),
    ("JPMorgan Chase", "Financials"),
    ("Bank of America", "Financials"),
    ("Wells Fargo & Co", "Financials"),
    ("Citigroup", "Financials"),
    ("Goldman Sachs Group", "Financials"),
    ("Morgan Stanley", "Financials"),
    ("Berkshire Hathaway", "Financials"),
    ("BlackRock Inc", "Financials"),
    ("ExxonMobil", "Energy"),
    ("Chevron Corp", "Energy"),
    ("ConocoPhillips", "Energy"),
    ("Occidental Petroleum", "Energy"),
    ("Marathon Petroleum", "Energy"),
    ("Phillips 66", "Energy"),
    ("Valero Energy", "Energy"),
    ("Pfizer", "Healthcare"),
    ("Johnson & Johnson", "Healthcare"),
    ("Merck & Co", "Healthcare"),
    ("AbbVie", "Healthcare"),
    ("Eli Lilly", "Healthcare"),
    ("Bristol-Myers Squibb", "Healthcare"),
    ("UnitedHealth Group", "Healthcare"),
    ("Walmart", "Consumer"),
    ("Costco Wholesale", "Consumer"),
    ("Procter & Gamble", "Consumer"),
    ("Coca-Cola", "Consumer"),
    ("PepsiCo", "Consumer"),
    ("McDonald's", "Consumer"),
    ("Nike", "Consumer"),
    ("Boeing", "Industrials"),
    ("Caterpillar", "Industrials"),
    ("3M", "Industrials"),
    ("General Electric", "Industrials"),
    ("Lockheed Martin", "Industrials"),
    ("Raytheon Technologies", "Industrials"),
    ("Union Pacific", "Industrials"),
    ("FedEx", "Industrials"),
    ("UPS", "Industrials"),
    ("Ford Motor Co", "Consumer"),
    ("General Motors", "Consumer"),
    ("Tesla", "Consumer"),
    ("Netflix", "Consumer"),
    ("Walt Disney Co", "Consumer"),
    ("Comcast", "Telecom"),
    ("AT&T", "Telecom"),
    ("Verizon", "Telecom"),
    ("Duke Energy", "Utilities"),
    ("Southern Company", "Utilities"),
    ("NextEra Energy", "Utilities"),
    ("Exelon", "Utilities"),
    ("Dominion Energy", "Utilities"),
    ("Volkswagen AG", "Consumer"),
    ("BMW AG", "Consumer"),
    ("Daimler AG", "Consumer"),
    ("LVMH", "Consumer"),
    ("Nestle SA", "Consumer"),
    ("Siemens AG", "Industrials"),
    ("BP plc", "Energy"),
    ("Shell plc", "Energy"),
    ("TotalEnergies", "Energy"),
    ("HSBC Holdings", "Financials"),
    ("Barclays plc", "Financials"),
    ("ING Group", "Financials"),
]

RATING_BUCKETS = [
    ("IG_HIGH", ["Aaa", "Aa1", "Aa2", "Aa3"], 0.10),
    ("IG_MID", ["A1", "A2", "A3"], 0.30),
    ("IG_LOW", ["Baa1", "Baa2", "Baa3"], 0.30),
    ("HY_HIGH", ["Ba1", "Ba2", "Ba3"], 0.20),
    ("HY_LOW", ["B1", "B2", "B3", "Caa1"], 0.10),
]

VENUES = ["tradeweb", "marketaxess", "bloomberg", "voice"]
SIDES = ["buy", "sell"]
STATUSES_W = [("won", 0.45), ("lost", 0.30), ("passed", 0.15), ("pending", 0.10)]
TRADERS = [
    "Sarah M.", "James K.", "Priya R.", "Marcus T.", "Elena V.",
    "Aiden W.", "Yuki H.", "Lucas P.", "Nora F.", "Kai S.",
]

PRODUCT_TYPES_W = [("CORP_BOND", 0.85), ("CDS", 0.15)]
TENORS = [2, 3, 5, 7, 10, 30]


def weighted_choice(pairs):
    """pairs: list of (value, weight). Returns one value sampled by weight."""
    r = random.random()
    cum = 0.0
    for v, w in pairs:
        cum += w
        if r <= cum:
            return v
    return pairs[-1][0]


def gen_cusip(idx: int) -> str:
    return f"CUSIP{idx:05d}"


def build_securities(n: int):
    out = []
    bucket_weights = [w for _, _, w in RATING_BUCKETS]
    for i in range(n):
        issuer, sector = random.choice(ISSUERS)
        bucket_name, ratings, _ = random.choices(RATING_BUCKETS, weights=bucket_weights, k=1)[0]
        rating = random.choice(ratings)
        coupon = round(random.uniform(2.0, 9.5), 3)
        maturity = random.choice(TENORS)
        product = weighted_choice(PRODUCT_TYPES_W)
        sec_name = f"{issuer} {coupon:.2f}% {2026 + maturity}" if product == "CORP_BOND" else f"{issuer} CDS {maturity}Y"
        out.append({
            "cusip": gen_cusip(i + 1),
            "issuer": issuer,
            "security_name": sec_name,
            "sector": sector,
            "rating_bucket": bucket_name,
            "rating": rating,
            "coupon": coupon,
            "maturity_years": maturity,
            "product_type": product,
        })
    return out


def spread_for(rating_bucket: str, tenor: int) -> float:
    base = {
        "IG_HIGH": 35,
        "IG_MID": 75,
        "IG_LOW": 130,
        "HY_HIGH": 280,
        "HY_LOW": 480,
    }[rating_bucket]
    tenor_pickup = (tenor - 5) * 4
    noise = random.gauss(0, base * 0.08)
    return max(5.0, round(base + tenor_pickup + noise, 1))


def build_rfqs(n: int, clients, dealers, securities):
    end = datetime(2026, 5, 1)
    start = end - timedelta(days=120)
    rows = []
    for i in range(n):
        sec = random.choice(securities)
        client = random.choice(clients)
        # 80% have a winning dealer, rest pending/passed
        status = weighted_choice(STATUSES_W)
        dealer = random.choice(dealers) if status in ("won", "lost") else (random.choice(dealers) if random.random() < 0.6 else None)
        ts = start + timedelta(seconds=random.randint(0, int((end - start).total_seconds())))
        side = random.choice(SIDES)
        notional = random.choice([1, 2, 5, 10, 15, 25, 50]) * 1_000_000
        spread = spread_for(sec["rating_bucket"], sec["maturity_years"])
        product_cat = (
            f"{'IG' if sec['rating_bucket'].startswith('IG') else 'HY'}_{sec['maturity_years']}Y"
            if sec["product_type"] == "CORP_BOND"
            else f"CDS_{sec['maturity_years']}Y"
        )
        rows.append({
            "id": i + 1,
            "rfq_id": f"RFQ-{i+1:06d}",
            "trade_date": ts,
            "client_id": client["id"],
            "dealer_id": dealer["id"] if dealer else None,
            "cusip": sec["cusip"],
            "security_name": sec["security_name"],
            "side": side,
            "notional": float(notional),
            "quoted_spread_bps": spread,
            "status": status,
            "trader_name": random.choice(TRADERS),
            "product_category": product_cat,
            "venue": random.choice(VENUES),
            "rating_bucket": sec["rating_bucket"],
            "sector": sec["sector"],
        })
    return rows


def build_trades(rfqs):
    out = []
    tid = 1
    for rfq in rfqs:
        if rfq["status"] != "won":
            continue
        # 1 trade per won rfq, sometimes 2 partial fills
        fills = 2 if random.random() < 0.15 else 1
        notional_left = rfq["notional"]
        for _ in range(fills):
            chunk = notional_left if fills == 1 else round(notional_left * random.uniform(0.4, 0.8), 0)
            exec_spread = round(rfq["quoted_spread_bps"] + random.gauss(0, 1.5), 2)
            pnl = round(random.gauss(0.5, 1.2), 2)
            out.append({
                "id": tid,
                "rfq_id_fk": rfq["id"],
                "trade_date": rfq["trade_date"],
                "cusip": rfq["cusip"],
                "side": rfq["side"],
                "notional": float(chunk),
                "exec_spread_bps": exec_spread,
                "pnl_bps": pnl,
            })
            tid += 1
            notional_left -= chunk
            if notional_left < 100_000:
                break
    return out


def build_briefings():
    today = date(2026, 5, 6)
    return [
        {
            "id": 1,
            "persona": "head_of_credit",
            "briefing_date": today,
            "headline": "IG flow steady, HY win-rate slipping in Energy",
            "body": (
                "Yesterday's IG corporate flow was steady at $1.2B notional with a 47% win rate, "
                "in line with the 30-day average. HY win rates dropped to 38% in Energy, driven by "
                "tighter quotes from Goldman and Morgan Stanley on Cenovus and CNQ paper. "
                "Recommend tightening axes 3-5bps on Canadian Energy 5Y."
            ),
            "generated_at": datetime.utcnow(),
        },
        {
            "id": 2,
            "persona": "credit_trader",
            "briefing_date": today,
            "headline": "PIMCO showed 4 RFQs in CAD Financials overnight",
            "body": (
                "PIMCO has been active in CAD bank senior 5-7Y, sending 4 RFQs in the last 24h "
                "(2 won by RBC at +52bps, 1 lost to TD at +48bps). Suggest revisiting the BMO 6Y "
                "axe — quote room is 50-55bps versus our last fill at 53bps."
            ),
            "generated_at": datetime.utcnow(),
        },
        {
            "id": 3,
            "persona": "credit_sales",
            "briefing_date": today,
            "headline": "Top client opportunities for today",
            "body": (
                "Sun Life Capital has not traded in the last 14 days — historic preference for "
                "Utilities 10Y. CPPIB sent 2 RFQs yesterday in HY Industrials we passed; consider "
                "follow-up. Manulife IM showing renewed interest in CAD Telecom 5Y after BCE refi."
            ),
            "generated_at": datetime.utcnow(),
        },
    ]


def build_citations():
    return [
        {"id": 1, "source": "rfqs", "ref_id": "RFQ-000123", "snippet": "PIMCO bought RBC 5.25% 2031 at +52bps, $25M, won vs TD"},
        {"id": 2, "source": "rfqs", "ref_id": "RFQ-000456", "snippet": "Citadel CDS 5Y on CNQ, sold at +312bps, $10M"},
        {"id": 3, "source": "trades", "ref_id": "TRD-000789", "snippet": "Wellington bought Enbridge 4.10% 2034 at +118bps"},
        {"id": 4, "source": "rfqs", "ref_id": "RFQ-000901", "snippet": "BlackRock 5x RFQs in IG Financials this week"},
    ]


def chunked(lst, size):
    for i in range(0, len(lst), size):
        yield lst[i:i + size]


def sql_value(v):
    if v is None:
        return "NULL"
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    if isinstance(v, datetime):
        return f"TIMESTAMP '{v.isoformat(sep=' ', timespec='seconds')}'"
    if isinstance(v, date):
        return f"DATE '{v.isoformat()}'"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    return str(v)


def values_clause(row, columns):
    return "(" + ", ".join(sql_value(row[c]) for c in columns) + ")"


def insert_rows(cursor, table, rows, columns, batch=500):
    print(f"  loading {len(rows)} rows into {table}...")
    cursor.execute(f"TRUNCATE TABLE {table}")
    for batch_rows in chunked(rows, batch):
        values = ",\n".join(values_clause(r, columns) for r in batch_rows)
        cursor.execute(f"INSERT INTO {table} ({', '.join(columns)}) VALUES {values}")


def run(profile: str, warehouse_id: str, schema_path: Path, num_rfqs: int, num_clients: int,
        num_dealers: int, num_securities: int, seed: int) -> None:
    random.seed(seed)
    print(f"Connecting to warehouse {warehouse_id} via profile '{profile}'...")
    w = WorkspaceClient(profile=profile)
    host = w.config.host.replace("https://", "").replace("http://", "")
    auth_headers = w.config.authenticate()
    token = auth_headers["Authorization"].replace("Bearer ", "")

    with dbsql.connect(
        server_hostname=host,
        http_path=f"/sql/1.0/warehouses/{warehouse_id}",
        access_token=token,
    ) as conn:
        with conn.cursor() as cur:
            print("Creating catalog/schema/tables...")
            ddl = schema_path.read_text()
            for stmt in [s.strip() for s in ddl.split(";") if s.strip()]:
                cur.execute(stmt)

            clients_data = [{"id": i + 1, "name": n, "segment": s, "region": r, "tier": t}
                            for i, (n, s, r, t) in enumerate(CLIENTS[:num_clients])]
            dealers_data = [{"id": i + 1, "name": n, "region": r}
                            for i, (n, r) in enumerate(DEALERS[:num_dealers])]
            print(f"Generating {num_securities} securities, {num_rfqs} RFQs...")
            securities = build_securities(num_securities)
            rfqs = build_rfqs(num_rfqs, clients_data, dealers_data, securities)
            trades = build_trades(rfqs)
            briefings = build_briefings()
            citations = build_citations()

            insert_rows(cur, "nasir.trades.clients", clients_data,
                        ["id", "name", "segment", "region", "tier"])
            insert_rows(cur, "nasir.trades.dealers", dealers_data,
                        ["id", "name", "region"])
            insert_rows(cur, "nasir.trades.securities", securities,
                        ["cusip", "issuer", "security_name", "sector", "rating_bucket",
                         "rating", "coupon", "maturity_years", "product_type"])
            insert_rows(cur, "nasir.trades.rfqs", rfqs,
                        ["id", "rfq_id", "trade_date", "client_id", "dealer_id", "cusip",
                         "security_name", "side", "notional", "quoted_spread_bps", "status",
                         "trader_name", "product_category", "venue", "rating_bucket", "sector"])
            insert_rows(cur, "nasir.trades.trades", trades,
                        ["id", "rfq_id_fk", "trade_date", "cusip", "side", "notional",
                         "exec_spread_bps", "pnl_bps"])
            insert_rows(cur, "nasir.trades.briefings", briefings,
                        ["id", "persona", "briefing_date", "headline", "body", "generated_at"])
            insert_rows(cur, "nasir.trades.citations", citations,
                        ["id", "source", "ref_id", "snippet"])

    print("\n✓ Seed complete.")
    print(f"  nasir.trades.clients     {len(clients_data)}")
    print(f"  nasir.trades.dealers     {len(dealers_data)}")
    print(f"  nasir.trades.securities  {len(securities)}")
    print(f"  nasir.trades.rfqs        {len(rfqs)}")
    print(f"  nasir.trades.trades      {len(trades)}")
    print(f"  nasir.trades.briefings   {len(briefings)}")
    print(f"  nasir.trades.citations   {len(citations)}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--profile", default=os.environ.get("DATABRICKS_PROFILE", "e2-demo-west"))
    p.add_argument("--warehouse-id", default=os.environ.get("WAREHOUSE_ID", "e9b34f7a2e4b0561"),
                   help="SQL warehouse ID (default: Serverless Starter Warehouse)")
    p.add_argument("--num-rfqs", type=int, default=int(os.environ.get("NUM_RFQS", "4000")))
    p.add_argument("--num-clients", type=int, default=int(os.environ.get("NUM_CLIENTS", "40")))
    p.add_argument("--num-dealers", type=int, default=int(os.environ.get("NUM_DEALERS", "18")))
    p.add_argument("--num-securities", type=int, default=int(os.environ.get("NUM_SECURITIES", "250")))
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    schema_path = Path(__file__).parent / "schema.sql"
    run(args.profile, args.warehouse_id, schema_path, args.num_rfqs, args.num_clients,
        args.num_dealers, args.num_securities, args.seed)


if __name__ == "__main__":
    main()
