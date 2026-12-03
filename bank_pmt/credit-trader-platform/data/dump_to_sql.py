"""Emit a single SQL file with all seed INSERTs — stdlib only, no driver needed.

Use this when PyPI is unreachable. Run psql against the file afterwards:

    python data/dump_to_sql.py > /tmp/credit_trader_seed.sql
    psql "$CONN" -f data/schema_pg.sql
    psql "$CONN" -f /tmp/credit_trader_seed.sql
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from builders import (  # noqa: E402
    CLIENTS, DEALERS, build_briefings, build_citations, build_rfqs,
    build_securities, build_trades, chunked, values_clause,
)


def emit_inserts(table: str, columns: list[str], rows: list[dict], batch: int = 200) -> None:
    if not rows:
        return
    cols_sql = ", ".join(f'"{c}"' for c in columns)
    print(f"-- {table}: {len(rows)} rows")
    print(f"TRUNCATE {table} RESTART IDENTITY CASCADE;")
    for batch_rows in chunked(rows, batch):
        values = ",\n  ".join(values_clause(r, columns) for r in batch_rows)
        print(f"INSERT INTO {table} ({cols_sql}) VALUES\n  {values};")
    print()


def main() -> None:
    random.seed(42)
    NUM_CLIENTS = 40
    NUM_DEALERS = 18
    NUM_SECURITIES = 250
    NUM_RFQS = 4000

    clients_data = [
        {"id": i + 1, "name": n, "segment": s, "region": r, "tier": t}
        for i, (n, s, r, t) in enumerate(CLIENTS[:NUM_CLIENTS])
    ]
    dealers_data = [
        {"id": i + 1, "name": n, "region": r}
        for i, (n, r) in enumerate(DEALERS[:NUM_DEALERS])
    ]
    securities = build_securities(NUM_SECURITIES)
    rfqs = build_rfqs(NUM_RFQS, clients_data, dealers_data, securities)
    trades = build_trades(rfqs)
    briefings = build_briefings()
    citations = build_citations()

    print("BEGIN;")
    print()
    emit_inserts(
        "clients",
        ["id", "name", "segment", "region", "tier"],
        clients_data,
    )
    emit_inserts(
        "dealers",
        ["id", "name", "region"],
        dealers_data,
    )
    emit_inserts(
        "securities",
        ["cusip", "issuer", "security_name", "sector", "rating_bucket",
         "rating", "coupon", "maturity_years", "product_type"],
        securities,
    )
    emit_inserts(
        "rfqs",
        ["id", "rfq_id", "trade_date", "client_id", "dealer_id", "cusip",
         "security_name", "side", "notional", "quoted_spread_bps", "status",
         "trader_name", "product_category", "venue", "rating_bucket", "sector"],
        rfqs,
    )
    emit_inserts(
        "trades",
        ["id", "rfq_id_fk", "trade_date", "cusip", "side", "notional",
         "exec_spread_bps", "pnl_bps"],
        trades,
    )
    emit_inserts(
        "briefings",
        ["id", "persona", "briefing_date", "headline", "body", "generated_at"],
        briefings,
    )
    emit_inserts(
        "citations",
        ["id", "source", "ref_id", "snippet"],
        citations,
    )
    print("COMMIT;")


if __name__ == "__main__":
    main()
