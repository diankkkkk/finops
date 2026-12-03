"""Seed Lakebase tables with mock data. Run: python -m server.data.seed"""
import asyncio
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from server.db import get_pool, close_pool
from server.data.mock_generator import generate_all


async def seed():
    print("Connecting to Lakebase...")
    pool = await get_pool()

    # Run schema DDL
    schema_path = Path(__file__).parent.parent.parent / "schema.sql"
    schema_sql = schema_path.read_text()
    async with pool.acquire() as conn:
        print("Creating schema...")
        await conn.execute(schema_sql)

        # Clear existing data
        for table in ["news_sentiment", "var_history", "risk_limit_breaches", "risk_limits", "positions", "realtime_pnl"]:
            await conn.execute(f"DELETE FROM {table}")
            print(f"  Cleared {table}")

    print("Generating mock data...")
    data = generate_all()

    async with pool.acquire() as conn:
        # Insert fund summaries
        print(f"  Inserting {len(data['fund_summaries'])} fund summaries...")
        for s in data["fund_summaries"]:
            await conn.execute(
                """INSERT INTO realtime_pnl
                   (fund_id, fund_name, total_nav, daily_pnl, daily_pnl_pct, mtd_pnl, ytd_pnl,
                    var_95_1d, var_99_1d, sharpe_ratio, max_drawdown, gross_exposure, net_exposure, long_short_ratio)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)""",
                s["fund_id"], s["fund_name"], s["total_nav"], s["daily_pnl"], s["daily_pnl_pct"],
                s["mtd_pnl"], s["ytd_pnl"], s["var_95_1d"], s["var_99_1d"], s["sharpe_ratio"],
                s["max_drawdown"], s["gross_exposure"], s["net_exposure"], s["long_short_ratio"],
            )

        # Insert positions
        print(f"  Inserting {len(data['positions'])} positions...")
        for p in data["positions"]:
            await conn.execute(
                """INSERT INTO positions
                   (fund_id, ticker, asset_name, asset_class, sector, region, quantity,
                    avg_cost, latest_price, market_value, weight_pct, daily_pnl, unrealized_pnl,
                    var_contribution, beta)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15)""",
                p["fund_id"], p["ticker"], p["asset_name"], p["asset_class"], p["sector"],
                p["region"], p["quantity"], p["avg_cost"], p["latest_price"], p["market_value"],
                p["weight_pct"], p["daily_pnl"], p["unrealized_pnl"], p["var_contribution"], p["beta"],
            )

        # Insert risk limits
        print(f"  Inserting {len(data['risk_limits'])} risk limits...")
        for l in data["risk_limits"]:
            await conn.execute(
                """INSERT INTO risk_limits
                   (fund_id, limit_type, limit_name, limit_value, current_value, utilization_pct, status)
                   VALUES ($1,$2,$3,$4,$5,$6,$7)""",
                l["fund_id"], l["limit_type"], l["limit_name"], l["limit_value"],
                l["current_value"], l["utilization_pct"], l["status"],
            )

        # Insert breaches
        print(f"  Inserting {len(data['breaches'])} breach events...")
        for b in data["breaches"]:
            await conn.execute(
                """INSERT INTO risk_limit_breaches
                   (fund_id, limit_type, limit_name, breach_value, limit_value, excess_amount,
                    severity, explanation, acknowledged, acknowledged_by, acknowledged_at, breach_ts)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)""",
                b["fund_id"], b["limit_type"], b["limit_name"], b["breach_value"],
                b["limit_value"], b["excess_amount"], b["severity"], b["explanation"],
                b["acknowledged"], b["acknowledged_by"], b["acknowledged_at"], b["breach_ts"],
            )

        # Insert VaR history
        print(f"  Inserting {len(data['var_history'])} VaR history rows...")
        for v in data["var_history"]:
            await conn.execute(
                """INSERT INTO var_history
                   (fund_id, calc_date, var_95_1d, var_99_1d, cvar_95, portfolio_value)
                   VALUES ($1,$2,$3,$4,$5,$6)""",
                v["fund_id"], v["calc_date"], v["var_95_1d"], v["var_99_1d"],
                v["cvar_95"], v["portfolio_value"],
            )

        # Insert news sentiment
        print(f"  Inserting {len(data['news_sentiment'])} news items...")
        for n in data["news_sentiment"]:
            await conn.execute(
                """INSERT INTO news_sentiment
                   (headline, source, published_at, sentiment_score, sentiment_label, magnitude,
                    affected_tickers, affected_sectors, summary, category)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)""",
                n["headline"], n["source"], n["published_at"], n["sentiment_score"],
                n["sentiment_label"], n["magnitude"], n["affected_tickers"],
                n["affected_sectors"], n["summary"], n["category"],
            )

    await close_pool()
    print("Seeding complete!")


if __name__ == "__main__":
    asyncio.run(seed())
