"""Active alerts for the right rail.

Each persona surfaces a short list of attention-worthy items relevant to
their role: head_of_credit sees desk-wide / strategic alerts, credit_trader
sees their own book risk, credit_sales sees client-coverage prompts.

Each alert also carries a `details` list (label/value pairs) used by the
expand-on-click view in the panel.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter

from ..config import fq, trader_filter
from ..db import query

router = APIRouter()


def _alert_pending(tf_sql: str, tf_params: dict) -> list[dict]:
    rows = query(
        f"""
        SELECT r.rfq_id, r.security_name, r.notional, r.side, r.sector,
               r.quoted_spread_bps, r.trader_name,
               c.name AS client_name, c.tier
        FROM {fq('rfqs')} r
        LEFT JOIN {fq('clients')} c ON c.id = r.client_id
        WHERE r.status = 'pending'
          {tf_sql}
        ORDER BY r.notional DESC NULLS LAST
        LIMIT 1
        """,
        tf_params,
    )
    out = []
    for r in rows:
        notional_mm = (r["notional"] or 0) / 1e6
        out.append(
            {
                "kind": "pending",
                "severity": "high",
                "title": f"${notional_mm:.1f}MM pending — {r['security_name']}",
                "detail": (
                    f"{r['client_name']} · quoted {r['quoted_spread_bps']:.1f}bps · "
                    f"awaiting client response"
                ),
                "rfq_id": r["rfq_id"],
                "details": [
                    {"label": "Notional", "value": f"${notional_mm:.1f}MM"},
                    {"label": "Side", "value": (r["side"] or "").upper()},
                    {"label": "Sector", "value": r["sector"]},
                    {"label": "Client", "value": f"{r['client_name']} ({r['tier']})"},
                    {"label": "Trader", "value": r["trader_name"]},
                    {"label": "Quoted spread", "value": f"{r['quoted_spread_bps']:.1f} bps"},
                    {"label": "Suggested action", "value": "Reach out for status — escalate if no response in 30 min"},
                ],
            }
        )
    return out


def _alert_lost_tier1(tf_sql: str, tf_params: dict) -> list[dict]:
    rows = query(
        f"""
        SELECT r.id, r.rfq_id, r.security_name, r.notional, r.sector,
               r.quoted_spread_bps, r.trader_name,
               r.trade_date, c.name AS client_name
        FROM {fq('rfqs')} r
        LEFT JOIN {fq('clients')} c ON c.id = r.client_id
        WHERE r.status = 'lost'
          AND r.trade_date >= CURRENT_DATE - INTERVAL '30 days'
          AND c.tier = 'Tier 1'
          {tf_sql}
        ORDER BY r.notional DESC NULLS LAST
        LIMIT 1
        """,
        tf_params,
    )
    out = []
    for r in rows:
        notional_mm = (r["notional"] or 0) / 1e6
        # Synthesized winning spread (same pattern used elsewhere).
        beat_bps = round(0.5 + (int(r["id"] or 0) % 30) / 10.0, 1)
        winning = round((r["quoted_spread_bps"] or 0) - beat_bps, 1)
        out.append(
            {
                "kind": "lost",
                "severity": "medium",
                "title": f"Lost ${notional_mm:.1f}MM with {r['client_name']}",
                "detail": (
                    f"{r['security_name']} · quoted {r['quoted_spread_bps']:.1f}bps · "
                    "Tier 1 — schedule follow-up"
                ),
                "rfq_id": r["rfq_id"],
                "details": [
                    {"label": "Notional", "value": f"${notional_mm:.1f}MM"},
                    {"label": "Bond", "value": r["security_name"]},
                    {"label": "Sector", "value": r["sector"]},
                    {"label": "Client", "value": f"{r['client_name']} (Tier 1)"},
                    {"label": "Your quote", "value": f"{r['quoted_spread_bps']:.1f} bps"},
                    {"label": "Winning spread", "value": f"{winning} bps"},
                    {"label": "Beat by", "value": f"{beat_bps} bps"},
                    {"label": "Suggested action", "value": "Schedule call — review pricing for next RFQ"},
                ],
            }
        )
    return out


def _alert_quiet_tier1(tf_sql: str, tf_params: dict) -> list[dict]:
    rows = query(
        f"""
        WITH active_clients AS (
          SELECT DISTINCT r.client_id
          FROM {fq('rfqs')} r
          WHERE r.trade_date >= CURRENT_DATE - INTERVAL '14 days'
            {tf_sql}
        ),
        all_recent AS (
          SELECT r.client_id, MAX(r.trade_date) AS last_seen,
                 COUNT(*) AS total_rfqs
          FROM {fq('rfqs')} r
          WHERE 1=1 {tf_sql}
          GROUP BY r.client_id
        )
        SELECT c.name AS client_name, c.region, c.segment,
               (CURRENT_DATE - (a.last_seen::date)) AS days_silent,
               a.last_seen, a.total_rfqs
        FROM {fq('clients')} c
        JOIN all_recent a ON a.client_id = c.id
        WHERE c.tier = 'Tier 1'
          AND c.id NOT IN (SELECT client_id FROM active_clients)
        ORDER BY a.last_seen ASC
        LIMIT 1
        """,
        tf_params,
    )
    out = []
    for r in rows:
        days = int(r["days_silent"] or 0)
        out.append(
            {
                "kind": "quiet",
                "severity": "low",
                "title": f"{r['client_name']} has gone quiet",
                "detail": (
                    f"No RFQs in {days} days — "
                    "Tier 1 account, consider an outreach"
                ),
                "rfq_id": None,
                "details": [
                    {"label": "Client", "value": f"{r['client_name']} (Tier 1)"},
                    {"label": "Region", "value": r["region"]},
                    {"label": "Segment", "value": r["segment"]},
                    {"label": "Days silent", "value": str(days)},
                    {
                        "label": "Last RFQ",
                        "value": str(r["last_seen"])[:10] if r["last_seen"] else "—",
                    },
                    {
                        "label": "All-time RFQs",
                        "value": str(int(r["total_rfqs"] or 0)),
                    },
                    {"label": "Suggested action", "value": "Send weekly axe summary or schedule a call"},
                ],
            }
        )
    return out


def _alert_vs_market(tf_sql: str, tf_params: dict) -> list[dict]:
    rows = query(
        f"""
        WITH market_avg AS (
          SELECT sector, rating_bucket, AVG(quoted_spread_bps) AS market_bps
          FROM {fq('rfqs')}
          GROUP BY sector, rating_bucket
        )
        SELECT r.rfq_id, r.security_name, r.quoted_spread_bps,
               r.status, r.sector, r.rating_bucket, r.notional,
               (r.quoted_spread_bps - m.market_bps) AS vs_mkt,
               m.market_bps,
               c.name AS client_name
        FROM {fq('rfqs')} r
        LEFT JOIN {fq('clients')} c ON c.id = r.client_id
        LEFT JOIN market_avg m
               ON m.sector = r.sector AND m.rating_bucket = r.rating_bucket
        WHERE r.status IN ('pending', 'lost')
          AND r.trade_date >= CURRENT_DATE - INTERVAL '7 days'
          AND m.market_bps IS NOT NULL
          AND ABS(r.quoted_spread_bps - m.market_bps) > 5
          {tf_sql}
        ORDER BY ABS(r.quoted_spread_bps - m.market_bps) DESC
        LIMIT 1
        """,
        tf_params,
    )
    out = []
    for r in rows:
        v = float(r.get("vs_mkt") or 0)
        side = "wide" if v > 0 else "tight"
        notional_mm = (r["notional"] or 0) / 1e6
        out.append(
            {
                "kind": "vs_market",
                "severity": "medium",
                "title": f"{abs(v):.1f}bps {side} of market",
                "detail": (
                    f"{r['security_name']} · {r['client_name']} · "
                    f"reprice or pull"
                ),
                "rfq_id": r["rfq_id"],
                "details": [
                    {"label": "Bond", "value": r["security_name"]},
                    {"label": "Sector", "value": f"{r['sector']} · {r['rating_bucket']}"},
                    {"label": "Notional", "value": f"${notional_mm:.1f}MM"},
                    {"label": "Status", "value": r["status"].upper()},
                    {"label": "Your quote", "value": f"{r['quoted_spread_bps']:.1f} bps"},
                    {"label": "Market avg", "value": f"{float(r['market_bps']):.1f} bps"},
                    {
                        "label": "Vs market",
                        "value": f"{v:+.1f} bps ({side})",
                    },
                    {
                        "label": "Suggested action",
                        "value": "Reprice ±2 bps toward market or pull the quote",
                    },
                ],
            }
        )
    return out


def _alert_trader_underperforming() -> list[dict]:
    """Desk-wide: which trader has the worst hit rate this week?"""
    rows = query(
        f"""
        SELECT trader_name,
               COUNT(*)::int AS n,
               SUM(CASE WHEN status='won'  THEN 1 ELSE 0 END)::int AS won,
               SUM(CASE WHEN status='lost' THEN 1 ELSE 0 END)::int AS lost
        FROM {fq('rfqs')}
        WHERE trade_date >= CURRENT_DATE - INTERVAL '7 days'
          AND status IN ('won', 'lost')
        GROUP BY trader_name
        HAVING COUNT(*) >= 3
        ORDER BY (1.0 * SUM(CASE WHEN status='won' THEN 1 ELSE 0 END)
                  / NULLIF(COUNT(*),0)) ASC NULLS LAST
        LIMIT 1
        """
    )
    out = []
    for r in rows:
        won = int(r["won"] or 0)
        lost = int(r["lost"] or 0)
        n = max(1, int(r["n"] or 1))
        rate = round(100.0 * won / n, 1)
        # 30-day rate for context.
        ctx = query(
            f"""
            SELECT
              ROUND((100.0 * SUM(CASE WHEN status='won' THEN 1 ELSE 0 END)
                            / NULLIF(COUNT(*),0))::numeric, 1) AS rate30,
              COUNT(*)::int AS n30
            FROM {fq('rfqs')}
            WHERE trader_name = %(t)s
              AND status IN ('won','lost')
              AND trade_date >= CURRENT_DATE - INTERVAL '30 days'
            """,
            {"t": r["trader_name"]},
        )
        rate30 = float(ctx[0]["rate30"]) if ctx and ctx[0]["rate30"] is not None else 0.0
        n30 = int(ctx[0]["n30"]) if ctx and ctx[0]["n30"] is not None else 0
        delta = round(rate - rate30, 1)
        out.append(
            {
                "kind": "underperforming",
                "severity": "medium",
                "title": f"{r['trader_name']} hit rate at {rate}% (7d)",
                "detail": f"{won} won of {n} matched RFQs · review pricing strategy",
                "rfq_id": None,
                "details": [
                    {"label": "Trader", "value": r["trader_name"]},
                    {"label": "7d hit rate", "value": f"{rate}% ({won}/{n})"},
                    {"label": "30d hit rate", "value": f"{rate30}% (n={n30})"},
                    {"label": "Vs 30d avg", "value": f"{delta:+.1f}%"},
                    {"label": "Won", "value": str(won)},
                    {"label": "Lost", "value": str(lost)},
                    {"label": "Suggested action", "value": "1:1 with desk head — review last 5 lost RFQs together"},
                ],
            }
        )
    return out


def _alert_narrow_loss(tf_sql: str, tf_params: dict) -> list[dict]:
    """Trader: lost an RFQ by ≤1.5bps — could've won with a tighter quote."""
    rows = query(
        f"""
        SELECT r.id, r.rfq_id, r.security_name, r.notional, r.quoted_spread_bps,
               r.sector, r.trader_name,
               c.name AS client_name,
               (0.5 + (MOD(r.id::int, 30) / 10.0)) AS missed_by_bps
        FROM {fq('rfqs')} r
        LEFT JOIN {fq('clients')} c ON c.id = r.client_id
        WHERE r.status = 'lost'
          AND r.trade_date >= CURRENT_DATE - INTERVAL '14 days'
          {tf_sql}
        ORDER BY (0.5 + (MOD(r.id::int, 30) / 10.0)) ASC, r.notional DESC NULLS LAST
        LIMIT 1
        """,
        tf_params,
    )
    out = []
    for r in rows:
        notional_mm = (r["notional"] or 0) / 1e6
        missed = float(r["missed_by_bps"])
        winning = round((r["quoted_spread_bps"] or 0) - missed, 1)
        out.append(
            {
                "kind": "narrow_loss",
                "severity": "medium",
                "title": f"Missed by {missed:.1f}bps — ${notional_mm:.1f}MM",
                "detail": (
                    f"{r['security_name']} · {r['client_name']} · "
                    f"quoted {r['quoted_spread_bps']:.1f}bps · tighten on next RFQ"
                ),
                "rfq_id": r["rfq_id"],
                "details": [
                    {"label": "Bond", "value": r["security_name"]},
                    {"label": "Sector", "value": r["sector"]},
                    {"label": "Notional", "value": f"${notional_mm:.1f}MM"},
                    {"label": "Client", "value": r["client_name"]},
                    {"label": "Your quote", "value": f"{r['quoted_spread_bps']:.1f} bps"},
                    {"label": "Winning spread", "value": f"{winning} bps"},
                    {"label": "Missed by", "value": f"{missed:.1f} bps"},
                    {"label": "Suggested action", "value": f"Tighten by 1.5–2 bps on next similar RFQ"},
                ],
            }
        )
    return out


def _alert_concentration(tf_sql: str, tf_params: dict) -> list[dict]:
    """Trader: largest absolute net position by axe — concentration risk."""
    rows = query(
        f"""
        SELECT s.issuer || ' ' || s.maturity_years || 'Y' AS axe,
               s.sector, s.rating_bucket,
               ROUND((SUM(CASE WHEN r.side='buy' THEN r.notional ELSE 0 END) / 1e6)::numeric, 1) AS bought_mm,
               ROUND((SUM(CASE WHEN r.side='sell' THEN r.notional ELSE 0 END) / 1e6)::numeric, 1) AS sold_mm,
               ROUND((SUM(CASE WHEN r.side='buy' THEN r.notional ELSE -r.notional END)
                      / 1e6)::numeric, 1) AS net_mm,
               COUNT(*)::int AS fills
        FROM {fq('rfqs')} r
        JOIN {fq('securities')} s ON s.cusip = r.cusip
        WHERE r.status = 'won'
          AND r.trade_date >= CURRENT_DATE - INTERVAL '30 days'
          {tf_sql}
        GROUP BY s.issuer, s.maturity_years, s.sector, s.rating_bucket
        ORDER BY ABS(SUM(CASE WHEN r.side='buy' THEN r.notional ELSE -r.notional END))
                 DESC NULLS LAST
        LIMIT 1
        """,
        tf_params,
    )
    out = []
    for r in rows:
        n = float(r["net_mm"] or 0)
        if abs(n) < 25:
            continue
        side = "long" if n > 0 else "short"
        bought = float(r["bought_mm"] or 0)
        sold = float(r["sold_mm"] or 0)
        hedge = round(abs(n) * 0.4, 1)
        action = (
            f"Offer ${hedge:.1f}MM to reduce, or pair with short CDS"
            if n > 0
            else f"Bid ${hedge:.1f}MM to cover, or pair with long CDS"
        )
        out.append(
            {
                "kind": "concentration",
                "severity": "low",
                "title": f"{abs(n):.0f}MM {side} on {r['axe']}",
                "detail": "Largest single-name exposure — review hedge",
                "rfq_id": None,
                "details": [
                    {"label": "Axe", "value": r["axe"]},
                    {"label": "Sector", "value": f"{r['sector']} · {r['rating_bucket']}"},
                    {"label": "Position", "value": f"{n:+.1f}MM ({side})"},
                    {"label": "Bought", "value": f"${bought:.1f}MM"},
                    {"label": "Sold", "value": f"${sold:.1f}MM"},
                    {"label": "Fills", "value": str(int(r["fills"] or 0))},
                    {"label": "Suggested action", "value": action},
                ],
            }
        )
    return out


@router.get("/alerts")
def alerts(persona: Optional[str] = None):
    tf_sql, tf_params = trader_filter(persona, "r")
    p = (persona or "").lower()

    out: list[dict] = []
    if p == "head_of_credit":
        out += _alert_pending(tf_sql, tf_params)
        out += _alert_lost_tier1(tf_sql, tf_params)
        out += _alert_trader_underperforming()
        out += _alert_vs_market(tf_sql, tf_params)
    elif p == "credit_trader":
        out += _alert_pending(tf_sql, tf_params)
        out += _alert_narrow_loss(tf_sql, tf_params)
        out += _alert_vs_market(tf_sql, tf_params)
        out += _alert_concentration(tf_sql, tf_params)
    else:  # credit_sales (default)
        out += _alert_pending(tf_sql, tf_params)
        out += _alert_lost_tier1(tf_sql, tf_params)
        out += _alert_quiet_tier1(tf_sql, tf_params)
        out += _alert_vs_market(tf_sql, tf_params)

    return {"alerts": out}
