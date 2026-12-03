from __future__ import annotations

from typing import Optional

from fastapi import APIRouter

from ..config import fq, trader_filter
from ..db import query

router = APIRouter()


@router.get("/charts/time-to-close-trend")
def time_to_close_trend(days: int = 30, persona: Optional[str] = None):
    """Daily avg time-to-close (minutes) for closed RFQs.

    Time-to-close is synthesized deterministically from each RFQ's id,
    venue and notional — there's no separate created_at/closed_at on the
    schema. Voice tickets take longer than electronic; bigger tickets too.
    """
    tf_sql, tf_params = trader_filter(persona)
    rows = query(
        f"""
        WITH closed AS (
          SELECT (trade_date::date) AS day,
                 GREATEST(2,
                   5 + MOD(id::int, 60)
                     + CASE WHEN venue = 'voice' THEN 30 ELSE -10 END
                     + (notional / 1e7)::int
                 ) AS minutes
          FROM {fq('rfqs')}
          WHERE status IN ('won', 'lost')
            AND trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
            {tf_sql}
        )
        SELECT day::text AS day,
               ROUND(AVG(minutes)::numeric, 1) AS avg_minutes,
               COUNT(*)::int AS n
        FROM closed
        GROUP BY day
        ORDER BY day
        """,
        {"days": int(days), **tf_params},
    )
    return {"series": rows}


@router.get("/charts/hit-ratio-trend")
def hit_ratio_trend(days: int = 30, persona: Optional[str] = None):
    """Hit ratio = won / (won + lost) per day, excluding pending/passed."""
    tf_sql, tf_params = trader_filter(persona)
    rows = query(
        f"""
        SELECT
          (trade_date::date)::text                            AS day,
          COUNT(*)                                            AS n,
          SUM(CASE WHEN status='won'  THEN 1 ELSE 0 END)      AS won,
          SUM(CASE WHEN status='lost' THEN 1 ELSE 0 END)      AS lost
        FROM {fq('rfqs')}
        WHERE trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
        {tf_sql}
        GROUP BY (trade_date::date)
        ORDER BY (trade_date::date)
        """,
        {"days": int(days), **tf_params},
    )
    out = []
    for r in rows:
        won = int(r["won"] or 0)
        lost = int(r["lost"] or 0)
        denom = won + lost
        hit = round(100.0 * won / denom, 1) if denom else 0.0
        out.append(
            {
                "day": r["day"],
                "hit_ratio": hit,
                "n": int(r["n"] or 0),
                "won": won,
                "lost": lost,
            }
        )
    return {"series": out}


@router.get("/charts/top-dealers-pnl")
def top_dealers_pnl(
    days: int = 30,
    top: int = 5,
    persona: Optional[str] = None,
    by: str = "dealer",
):
    """Top N dealers OR traders by total P&L over the window, per-venue.

    by="dealer" (default): groups by dealers.name (joins dealers table).
    by="trader": groups by rfqs.trader_name; ignores trader_filter so the
                 head-of-credit view shows the whole desk.
    """
    if by not in {"dealer", "trader"}:
        by = "dealer"

    if by == "dealer":
        tf_sql, tf_params = trader_filter(persona, "r")
        rows = query(
            f"""
            WITH ranked AS (
              SELECT d.name AS bucket,
                     SUM(t.pnl_bps * t.notional / 10000.0) AS total_pnl
              FROM {fq('trades')} t
              JOIN {fq('rfqs')} r    ON r.id = t.rfq_id_fk
              JOIN {fq('dealers')} d ON d.id = r.dealer_id
              WHERE t.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
              {tf_sql}
              GROUP BY d.name
              ORDER BY total_pnl DESC NULLS LAST
              LIMIT %(top)s
            )
            SELECT d.name AS bucket,
                   r.venue AS venue,
                   ROUND((SUM(t.pnl_bps * t.notional / 10000.0) / 1000)::numeric, 1)
                     AS pnl_k
            FROM {fq('trades')} t
            JOIN {fq('rfqs')}    r ON r.id = t.rfq_id_fk
            JOIN {fq('dealers')} d ON d.id = r.dealer_id
            JOIN ranked       rk   ON rk.bucket = d.name
            WHERE t.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
            {tf_sql}
            GROUP BY d.name, r.venue
            ORDER BY d.name, r.venue
            """,
            {"days": int(days), "top": int(top), **tf_params},
        )
        bucket_label = "dealer"
    else:  # trader
        rows = query(
            f"""
            WITH ranked AS (
              SELECT r.trader_name AS bucket,
                     SUM(t.pnl_bps * t.notional / 10000.0) AS total_pnl
              FROM {fq('trades')} t
              JOIN {fq('rfqs')} r ON r.id = t.rfq_id_fk
              WHERE t.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
              GROUP BY r.trader_name
              ORDER BY total_pnl DESC NULLS LAST
              LIMIT %(top)s
            )
            SELECT r.trader_name AS bucket,
                   r.venue AS venue,
                   ROUND((SUM(t.pnl_bps * t.notional / 10000.0) / 1000)::numeric, 1)
                     AS pnl_k
            FROM {fq('trades')} t
            JOIN {fq('rfqs')} r ON r.id = t.rfq_id_fk
            JOIN ranked    rk  ON rk.bucket = r.trader_name
            WHERE t.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
            GROUP BY r.trader_name, r.venue
            ORDER BY r.trader_name, r.venue
            """,
            {"days": int(days), "top": int(top)},
        )
        bucket_label = "trader"

    venues_set: set[str] = set()
    by_bucket: dict[str, dict[str, float]] = {}
    for r in rows:
        venue = r["venue"] or "unknown"
        venues_set.add(venue)
        by_bucket.setdefault(r["bucket"], {})[venue] = float(r["pnl_k"] or 0)

    venues = sorted(venues_set)
    bucket_totals = {b: sum(v.values()) for b, v in by_bucket.items()}
    series = []
    for bucket in sorted(bucket_totals, key=lambda x: bucket_totals[x], reverse=True):
        # Use "dealer" as the JSON key to keep the existing frontend type happy
        # regardless of the underlying dimension.
        row: dict[str, object] = {"dealer": bucket}
        for v in venues:
            row[v] = by_bucket[bucket].get(v, 0)
        series.append(row)

    return {"venues": venues, "series": series, "by": bucket_label}


@router.get("/charts/axes-recommendations")
def axes_recommendations(days: int = 30, top: int = 10):
    """For each of the top sold axes, return an actionable spread tightening
    recommendation with a plausible "basis" derived from recent RFQs.
    """
    rows = query(
        f"""
        WITH ranked AS (
          SELECT s.issuer,
                 s.maturity_years,
                 MAX(s.sector)        AS sector,
                 MAX(s.rating_bucket) AS rating_bucket,
                 MAX(s.coupon)        AS coupon,
                 SUM(r.notional)      AS sold_notional
          FROM {fq('rfqs')} r
          JOIN {fq('securities')} s ON s.cusip = r.cusip
          WHERE r.side = 'sell'
            AND r.status = 'won'
            AND r.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
          GROUP BY s.issuer, s.maturity_years
          ORDER BY sold_notional DESC NULLS LAST
          LIMIT %(top)s
        ),
        recent AS (
          SELECT s.issuer,
                 s.maturity_years,
                 r.status,
                 r.quoted_spread_bps,
                 ROW_NUMBER() OVER (
                   PARTITION BY s.issuer, s.maturity_years
                   ORDER BY r.trade_date DESC
                 ) AS rn
          FROM {fq('rfqs')} r
          JOIN {fq('securities')} s ON s.cusip = r.cusip
          WHERE r.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
        ),
        last_n AS (
          SELECT issuer, maturity_years,
                 ROUND(AVG(quoted_spread_bps)::numeric, 1) AS current_spread_bps,
                 SUM(CASE WHEN status='lost' THEN 1 ELSE 0 END)::int AS lost_count,
                 COUNT(*)::int AS total_count
          FROM recent
          WHERE rn <= 5
          GROUP BY issuer, maturity_years
        )
        SELECT k.issuer, k.maturity_years, k.sector, k.rating_bucket, k.coupon,
               COALESCE(l.current_spread_bps, 0) AS current_spread_bps,
               COALESCE(l.lost_count, 0)         AS lost_count,
               COALESCE(l.total_count, 0)        AS total_count
        FROM ranked k
        LEFT JOIN last_n l
               ON l.issuer = k.issuer AND l.maturity_years = k.maturity_years
        ORDER BY k.sold_notional DESC NULLS LAST
        """,
        {"days": int(days), "top": int(top)},
    )

    effective_options = [
        "Next RFQ response · Auto-reverts in 24hrs",
        "Active until close · Auto-reverts in 4hrs",
        "Next 5 RFQs · Auto-reverts after",
        "Pre-market open · Holds 1 trading day",
        "Live now · Manual review in 8hrs",
        "Next RFQ · Auto-reverts in 6hrs",
        "End of session · Holds until tomorrow open",
        "Active immediately · Re-evaluate in 12hrs",
        "Next 3 quotes · Auto-reverts after",
        "Until 4pm ET · Auto-reverts in 2hrs",
    ]

    out = []
    for i, r in enumerate(rows):
        current = float(r["current_spread_bps"] or 0)
        lost = int(r["lost_count"] or 0)
        total = max(1, int(r["total_count"] or 1))
        loss_ratio = lost / total
        tighten = round(2.0 + 4.0 * loss_ratio, 1)  # 2-6 bps
        suggested = round(current - tighten, 1)
        competitor_avg = round(suggested + 0.2, 1)
        coupon = float(r["coupon"] or 0)
        tenor = int(r["maturity_years"] or 0)
        # Vary effective via a stable hash of issuer+tenor so it stays the same
        # across reloads but isn't all 24hrs.
        h = sum(ord(c) for c in f"{r['issuer']}{tenor}")
        effective = effective_options[h % len(effective_options)]
        out.append(
            {
                "axe": f"{r['issuer']} {tenor}Y",
                "bond_name": f"{r['issuer']} {coupon:.2f}% {2026 + tenor}",
                "sector": r["sector"],
                "rating_bucket": r["rating_bucket"],
                "current_spread_bps": current,
                "suggested_spread_bps": suggested,
                "tighten_bps": tighten,
                "lost_count": lost,
                "total_count": total,
                "competitor_avg_bps": competitor_avg,
                "basis": (
                    f"Lost {lost} of last {total} RFQs · "
                    f"Competitor est. {competitor_avg}bps avg"
                ),
                "effective": effective,
            }
        )
    return {"recommendations": out}


@router.get("/charts/net-position-details")
def net_position_details(
    days: int = 30, top: int = 8, persona: Optional[str] = None
):
    """Per-axe net position breakdown with a suggested hedge action.

    Powers the Show Me drawer on the Net Position chart.
    """
    tf_sql, tf_params = trader_filter(persona, "r")
    rows = query(
        f"""
        SELECT s.issuer,
               s.maturity_years,
               MAX(s.sector)            AS sector,
               MAX(s.rating_bucket)     AS rating_bucket,
               MAX(s.coupon)            AS coupon,
               ROUND((SUM(CASE WHEN r.side='buy'  THEN r.notional ELSE 0 END)
                      / 1e6)::numeric, 1)                                AS bought_mm,
               ROUND((SUM(CASE WHEN r.side='sell' THEN r.notional ELSE 0 END)
                      / 1e6)::numeric, 1)                                AS sold_mm,
               ROUND(((SUM(CASE WHEN r.side='buy'  THEN r.notional ELSE 0 END)
                       - SUM(CASE WHEN r.side='sell' THEN r.notional ELSE 0 END))
                     / 1e6)::numeric, 1)                                  AS net_mm,
               COUNT(*)::int                                              AS fills,
               ROUND(AVG(r.quoted_spread_bps)::numeric, 1)                AS avg_spread_bps
        FROM {fq('rfqs')} r
        JOIN {fq('securities')} s ON s.cusip = r.cusip
        WHERE r.status = 'won'
          AND r.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
          {tf_sql}
        GROUP BY s.issuer, s.maturity_years
        ORDER BY ABS(SUM(CASE WHEN r.side='buy' THEN r.notional ELSE -r.notional END))
                 DESC NULLS LAST
        LIMIT %(top)s
        """,
        {"days": int(days), "top": int(top), **tf_params},
    )

    effective_options = [
        "Hedge before close · Re-evaluate next session",
        "Active until EOD · Auto-flatten in 4hrs",
        "Next 3 RFQs · Auto-cover after",
        "Until 4pm ET · Rolling hedge",
        "Pre-market · Holds 1 trading day",
        "Live now · Manual review in 8hrs",
        "Next hedge cycle · Auto-reverts in 12hrs",
    ]

    out = []
    for r in rows:
        net = float(r["net_mm"] or 0)
        is_long = net >= 0
        side = "long" if is_long else "short"
        # Suggested action: hedge a percentage of the absolute exposure.
        target_reduce = round(abs(net) * 0.4, 1)
        if is_long:
            action = (
                f"Offer ${target_reduce:.1f}MM to reduce, "
                f"or pair with short CDS"
            )
        else:
            action = (
                f"Bid ${target_reduce:.1f}MM to cover, "
                f"or pair with long CDS"
            )
        bought = float(r["bought_mm"] or 0)
        sold = float(r["sold_mm"] or 0)
        basis = (
            f"Bought ${bought:.1f}MM · sold ${sold:.1f}MM · "
            f"{int(r['fills'] or 0)} fills · avg spread {float(r['avg_spread_bps'] or 0):.1f}bps"
        )
        coupon = float(r["coupon"] or 0)
        tenor = int(r["maturity_years"] or 0)
        h = sum(ord(c) for c in f"{r['issuer']}{tenor}")
        out.append(
            {
                "axe": f"{r['issuer']} {tenor}Y",
                "bond_name": f"{r['issuer']} {coupon:.2f}% {2026 + tenor}",
                "sector": r["sector"],
                "rating_bucket": r["rating_bucket"],
                "bought_mm": bought,
                "sold_mm": sold,
                "net_mm": net,
                "side": side,
                "fills": int(r["fills"] or 0),
                "avg_spread_bps": float(r["avg_spread_bps"] or 0),
                "suggested_action": action,
                "basis": basis,
                "effective": effective_options[h % len(effective_options)],
            }
        )
    return {"positions": out}


@router.get("/charts/net-position")
def net_position(days: int = 30, top: int = 8, persona: Optional[str] = None):
    """Net position per trading axe (issuer × tenor) over the window.

    net = SUM(buys_notional) - SUM(sells_notional) on filled (won) tickets.
    Positive = long inventory; negative = short.
    """
    tf_sql, tf_params = trader_filter(persona, "r")
    rows = query(
        f"""
        SELECT s.issuer || ' ' || s.maturity_years || 'Y' AS axe,
               ROUND(
                 (SUM(CASE WHEN r.side = 'buy'  THEN r.notional ELSE 0 END
                          - CASE WHEN r.side = 'sell' THEN r.notional ELSE 0 END
                     ) / 1e6
                 )::numeric, 1
               ) AS net_position_mm,
               COUNT(*)::int AS trades
        FROM {fq('rfqs')} r
        JOIN {fq('securities')} s ON s.cusip = r.cusip
        WHERE r.status = 'won'
          AND r.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
          {tf_sql}
        GROUP BY s.issuer, s.maturity_years
        ORDER BY ABS(SUM(CASE WHEN r.side = 'buy' THEN r.notional ELSE -r.notional END))
                 DESC NULLS LAST
        LIMIT %(top)s
        """,
        {"days": int(days), "top": int(top), **tf_params},
    )
    return {"positions": rows}


@router.get("/charts/axes-sold")
def axes_sold(days: int = 30, top: int = 10):
    """Top desk axes by inventory sold (won, sell-side RFQs) over the window.

    An 'axe' here is a security the desk is making a market in. Each row
    includes pct_sold = the bar's share of total sold across all returned axes.
    """
    rows = query(
        f"""
        SELECT s.issuer || ' ' || s.maturity_years || 'Y'  AS axe,
               ROUND((SUM(r.notional) / 1e6)::numeric, 1)  AS notional_mm,
               COUNT(*)::int                               AS trades
        FROM {fq('rfqs')} r
        JOIN {fq('securities')} s ON s.cusip = r.cusip
        WHERE r.side = 'sell'
          AND r.status = 'won'
          AND r.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
        GROUP BY s.issuer, s.maturity_years
        ORDER BY notional_mm DESC NULLS LAST
        LIMIT %(top)s
        """,
        {"days": int(days), "top": int(top)},
    )
    total = sum(float(r["notional_mm"] or 0) for r in rows) or 1.0
    for r in rows:
        r["pct_sold"] = round(100.0 * float(r["notional_mm"] or 0) / total, 1)
    return {"axes": rows}


@router.get("/charts/venue-kpis")
def venue_kpis(venue: str, days: int = 30, persona: Optional[str] = None):
    """Compact KPI bundle for a single venue, scoped by persona.

    Powers the popup that opens when a venue legend chip is clicked.
    """
    tf_sql, tf_params = trader_filter(persona, "r")
    rows = query(
        f"""
        SELECT COUNT(*)::int                                         AS rfq_count,
               ROUND((SUM(r.notional)/1e6)::numeric, 1)              AS notional_mm,
               ROUND((100.0 * SUM(CASE WHEN r.status='won' THEN 1 ELSE 0 END)
                              / NULLIF(COUNT(*),0))::numeric, 1)     AS win_rate_pct,
               ROUND((100.0 * SUM(CASE WHEN r.status='won' THEN 1 ELSE 0 END)
                              / NULLIF(SUM(CASE WHEN r.status IN ('won','lost')
                                              THEN 1 ELSE 0 END),0))::numeric, 1)
                                                                      AS hit_ratio_pct,
               ROUND(AVG(r.quoted_spread_bps)::numeric, 1)            AS avg_spread_bps
        FROM {fq('rfqs')} r
        WHERE r.venue = %(venue)s
          AND r.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
          {tf_sql}
        """,
        {"venue": venue, "days": int(days), **tf_params},
    )
    pnl_rows = query(
        f"""
        SELECT ROUND((SUM(t.pnl_bps * t.notional / 10000.0) / 1000)::numeric, 1)
                 AS pnl_k
        FROM {fq('trades')} t
        JOIN {fq('rfqs')} r ON r.id = t.rfq_id_fk
        WHERE r.venue = %(venue)s
          AND t.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
          {tf_sql}
        """,
        {"venue": venue, "days": int(days), **tf_params},
    )
    top_dealer_rows = query(
        f"""
        SELECT d.name AS dealer,
               ROUND((SUM(r.notional)/1e6)::numeric, 1) AS notional_mm
        FROM {fq('rfqs')} r
        LEFT JOIN {fq('dealers')} d ON d.id = r.dealer_id
        WHERE r.venue = %(venue)s
          AND r.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
          {tf_sql}
        GROUP BY d.name
        ORDER BY notional_mm DESC NULLS LAST
        LIMIT 1
        """,
        {"venue": venue, "days": int(days), **tf_params},
    )
    top_sector_rows = query(
        f"""
        SELECT r.sector AS sector, COUNT(*)::int AS rfqs
        FROM {fq('rfqs')} r
        WHERE r.venue = %(venue)s
          AND r.trade_date >= CURRENT_DATE - (%(days)s::int * INTERVAL '1 day')
          {tf_sql}
        GROUP BY r.sector
        ORDER BY rfqs DESC NULLS LAST
        LIMIT 1
        """,
        {"venue": venue, "days": int(days), **tf_params},
    )
    m = rows[0] if rows else {}
    return {
        "venue": venue,
        "days": days,
        "rfq_count": int(m.get("rfq_count") or 0),
        "notional_mm": float(m.get("notional_mm") or 0),
        "win_rate_pct": float(m.get("win_rate_pct") or 0),
        "hit_ratio_pct": float(m.get("hit_ratio_pct") or 0),
        "avg_spread_bps": float(m.get("avg_spread_bps") or 0),
        "pnl_k": float((pnl_rows[0]["pnl_k"] if pnl_rows else 0) or 0),
        "top_dealer": (top_dealer_rows[0]["dealer"] if top_dealer_rows else None),
        "top_dealer_notional_mm": float(
            (top_dealer_rows[0]["notional_mm"] if top_dealer_rows else 0) or 0
        ),
        "top_sector": (top_sector_rows[0]["sector"] if top_sector_rows else None),
    }


@router.get("/charts/spread-execution")
def spread_execution(limit: int = 400, persona: Optional[str] = None):
    """Scatter across ALL RFQs (won / lost / pending / passed)."""
    tf_sql, tf_params = trader_filter(persona, "r")
    rows = query(
        f"""
        WITH market_avg AS (
          SELECT sector, rating_bucket, AVG(quoted_spread_bps) AS market_bps
          FROM {fq('rfqs')}
          GROUP BY sector, rating_bucket
        )
        SELECT
          r.quoted_spread_bps                              AS x,
          ROUND((r.quoted_spread_bps - m.market_bps)::numeric, 2)
                                                            AS y,
          r.status                                         AS status,
          r.notional                                       AS notional,
          r.security_name                                  AS label
        FROM {fq('rfqs')} r
        LEFT JOIN market_avg m
               ON m.sector = r.sector AND m.rating_bucket = r.rating_bucket
        WHERE r.quoted_spread_bps IS NOT NULL
          AND m.market_bps IS NOT NULL
          {tf_sql}
        ORDER BY r.trade_date DESC
        LIMIT %(limit)s
        """,
        {"limit": int(limit), **tf_params},
    )
    return {"points": rows}
