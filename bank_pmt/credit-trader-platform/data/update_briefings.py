"""Update only the `briefings.body` rows in Lakebase.

Non-destructive alternative to a full seed_lakebase.py reseed when you only
need the briefing copy refreshed (e.g. after editing build_briefings() in
builders.py).

Usage:
    python data/update_briefings.py --profile fe-vm-rbc
"""
from __future__ import annotations

import argparse
import os

from builders import build_briefings  # type: ignore[import-not-found]
from seed_lakebase import connect, get_connection_params  # type: ignore[import-not-found]


def run(args: argparse.Namespace) -> None:
    print(f"Auth via profile '{args.profile}'...")
    host, user, token = get_connection_params(
        args.project, args.branch, args.endpoint, args.profile
    )

    briefings = build_briefings()
    print(f"Updating {len(briefings)} briefing rows in '{args.database}'...")

    with connect(host, user, token, args.database) as conn:
        with conn.cursor() as cur:
            for b in briefings:
                cur.execute(
                    "UPDATE briefings SET headline = %s, body = %s WHERE id = %s",
                    (b["headline"], b["body"], b["id"]),
                )
                print(f"  id={b['id']} persona={b['persona']} ({cur.rowcount} row)")
        conn.commit()

    print("\n[OK] briefings updated.")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--profile", default=os.environ.get("DATABRICKS_PROFILE", "fe-vm-rbc"))
    p.add_argument("--project", default="credit-trader")
    p.add_argument("--branch", default="production")
    p.add_argument("--endpoint", default="primary")
    p.add_argument("--database", default="credit_trader")
    args = p.parse_args()
    run(args)


if __name__ == "__main__":
    main()
