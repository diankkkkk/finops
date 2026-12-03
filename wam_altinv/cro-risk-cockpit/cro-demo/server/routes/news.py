"""
News route — serves live news from Yahoo Finance (yfinance) with VADER sentiment.
Live news is fetched on demand and also written to the news_sentiment Delta table.
Falls back to mock data if yfinance is unavailable.
"""
import asyncio
import json
from fastapi import APIRouter, Query, BackgroundTasks
from fastapi.responses import StreamingResponse
from typing import Optional
from datetime import datetime, timezone, timedelta
import server.db as _db
from server import mock_store

router = APIRouter()

# Tickers we watch for news — broad coverage across asset classes
WATCH_TICKERS = [
    # Mega-cap tech
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "AVGO",
    # Financials
    "JPM", "GS", "MS", "BAC", "BLK", "V", "MA",
    # Canadian banks (Big Six) — relevant for Scotia / GBM books
    "RY.TO", "TD.TO", "BNS.TO", "BMO.TO", "CM.TO", "NA.TO",
    # Energy & commodities
    "XOM", "CVX", "GC=F", "CL=F",
    # ETFs (market-wide news)
    "SPY", "QQQ", "IWM", "EFA",
    # Macro
    "TLT", "HYG", "DX-Y.NYB",
    # EM / LatAm sovereigns (USD ETFs and country trackers)
    "EMB", "EWZ", "EWW",
]

_news_cache: dict = {"items": [], "fetched_at": 0.0}
_CACHE_TTL = 120  # 2 minutes — realtime feel

# Keyword-based category classifier
_CATEGORY_RULES: list[tuple[str, list[str]]] = [
    ("Earnings", [
        "earnings", "eps", "revenue", "profit", "quarterly", "beats", "misses",
        "guidance", "outlook", "results", "q1", "q2", "q3", "q4", "annual report",
    ]),
    ("Regulatory", [
        "sec", "fed", "fomc", "rate", "regulatory", "antitrust", "doj", "ftc",
        "compliance", "lawsuit", "fine", "investigation", "subpoena", "ban", "sanction",
        "gdpr", "cfpb", "occ", "basel", "capital requirement",
        # Canadian / FRTB regulators and frameworks
        "osfi", "boc", "bank of canada", "frtb", "car guideline",
        "expected shortfall", "stressed var", "fundamental review",
    ]),
    ("Geopolitical", [
        "war", "tariff", "trade", "sanction", "geopolit", "inflation", "gdp", "unemployment",
        "china", "russia", "ukraine", "opec", "treasury", "yield curve", "recession",
        "election", "congress", "white house", "federal reserve",
    ]),
]


def _classify_category(title: str) -> str:
    tl = title.lower()
    for category, keywords in _CATEGORY_RULES:
        if any(kw in tl for kw in keywords):
            return category
    return "Market"


def _vader_score(text: str) -> tuple[float, str]:
    """Score sentiment with VADER or simple keyword heuristic fallback."""
    try:
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
        sia = SentimentIntensityAnalyzer()
        score = sia.polarity_scores(text)["compound"]
    except ImportError:
        # Simple keyword fallback
        pos = sum(1 for w in ["surge", "beat", "record", "growth", "rally", "up", "gain"] if w in text.lower())
        neg = sum(1 for w in ["crash", "fall", "miss", "decline", "loss", "down", "plunge", "drop"] if w in text.lower())
        score = min(1.0, max(-1.0, (pos - neg) * 0.2))

    label = "Bullish" if score > 0.15 else ("Bearish" if score < -0.15 else "Neutral")
    return round(score, 3), label


def _fetch_live_news() -> list[dict]:
    """Fetch news from Yahoo Finance for watched tickers."""
    try:
        import yfinance as yf
    except ImportError:
        return []

    now    = datetime.now(timezone.utc)
    items  = []
    seen   = set()

    for ticker in WATCH_TICKERS:
        try:
            t    = yf.Ticker(ticker)
            feed = getattr(t, "news", None)
            if not feed:
                continue
            for item in (feed or [])[:5]:
                title = item.get("title", "")
                if not title or title in seen:
                    continue
                seen.add(title)

                pub_ts  = item.get("providerPublishTime", 0)
                pub_dt  = datetime.fromtimestamp(pub_ts, tz=timezone.utc) if pub_ts else now
                score, label = _vader_score(title)

                items.append({
                    "ticker":          ticker,
                    "headline":        title,
                    "source":          item.get("publisher", "Yahoo Finance"),
                    "url":             item.get("link", ""),
                    "sentiment_score": score,
                    "sentiment_label": label,
                    "relevance_score": 0.8,
                    "published_at":    pub_dt.isoformat(),
                    "fetched_at":      now.isoformat(),
                    "category":        _classify_category(title),
                })
        except Exception:
            continue

    return sorted(items, key=lambda x: x["published_at"], reverse=True)


def _write_to_delta(items: list[dict]):
    """Write fetched news to news_sentiment Delta table (best-effort)."""
    if not items or _db.IS_MOCK:
        return
    try:
        for item in items[:50]:  # cap at 50 to avoid statement size limits
            _db.sql_execute(
                """INSERT INTO news_sentiment (ticker, headline, source, url,
                   sentiment_score, sentiment_label, relevance_score, published_at, fetched_at)
                   VALUES (:ticker, :headline, :source, :url,
                   :score, :label, :rel, CAST(:pub AS TIMESTAMP), CAST(:fetched AS TIMESTAMP))""",
                {
                    "ticker":   item["ticker"],
                    "headline": item["headline"][:500],
                    "source":   item["source"],
                    "url":      item.get("url", ""),
                    "score":    str(item["sentiment_score"]),
                    "label":    item["sentiment_label"],
                    "rel":      str(item.get("relevance_score", 0.8)),
                    "pub":      item["published_at"],
                    "fetched":  item["fetched_at"],
                }
            )
    except Exception as e:
        print(f"news_sentiment write failed (non-fatal): {e}")


def _get_news(limit: int, category: Optional[str], sentiment: Optional[str]) -> list[dict]:
    """Get news: from cache if fresh, else fetch live then fall back to DB."""
    import time as _t
    now = _t.time()

    if now - _news_cache["fetched_at"] > _CACHE_TTL:
        live = _fetch_live_news()
        if live:
            _news_cache["items"]      = live
            _news_cache["fetched_at"] = now

    items = _news_cache["items"]

    if not items and not _db.IS_MOCK:
        # Pull from Delta if cache empty and DB available
        try:
            conditions, params = [], {}
            if category:
                conditions.append("category = :cat"); params["cat"] = category
            if sentiment:
                conditions.append("sentiment_label = :sent"); params["sent"] = sentiment
            where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            return _db.sql(
                f"SELECT * FROM news_sentiment {where} ORDER BY published_at DESC LIMIT :lim",
                {**params, "lim": str(limit)}
            )
        except Exception:
            pass

    if not items:
        return mock_store.get_news(category, sentiment, limit)

    # Apply filters
    if category:
        items = [i for i in items if i.get("category") == category]
    if sentiment:
        items = [i for i in items if i.get("sentiment_label") == sentiment]
    return items[:limit]


@router.get("/api/news/sentiment")
def get_news_sentiment(
    background_tasks: BackgroundTasks,
    category: Optional[str] = Query(None),
    sentiment: Optional[str] = Query(None),
    limit: int = Query(30),
):
    items = _get_news(limit, category, sentiment)
    # Write to Delta in background
    if not _db.IS_MOCK:
        background_tasks.add_task(_write_to_delta, items)
    return items


@router.get("/api/news/sentiment-summary")
def get_sentiment_summary():
    if _db.IS_MOCK:
        return mock_store.get_sentiment_summary()

    items = _get_news(200, None, None)
    if not items:
        return mock_store.get_sentiment_summary()

    from collections import defaultdict
    by_sent: dict = defaultdict(lambda: {"count": 0, "total": 0.0})
    by_cat:  dict = defaultdict(lambda: {"count": 0, "total": 0.0})

    for it in items:
        sl = it.get("sentiment_label", "Neutral")
        cat = it.get("category", "Market")
        sc  = float(it.get("sentiment_score", 0))
        by_sent[sl]["count"] += 1
        by_sent[sl]["total"] += sc
        by_cat[cat]["count"] += 1
        by_cat[cat]["total"] += sc

    return {
        "by_sentiment": [
            {"sentiment_label": k, "count": v["count"],
             "avg_score": round(v["total"] / v["count"], 3) if v["count"] else 0}
            for k, v in sorted(by_sent.items(), key=lambda x: -x[1]["count"])
        ],
        "by_category": [
            {"category": k, "count": v["count"],
             "avg_score": round(v["total"] / v["count"], 3) if v["count"] else 0}
            for k, v in sorted(by_cat.items(), key=lambda x: -x[1]["count"])
        ],
    }


# ---------------------------------------------------------------------------
# SSE stream — browser subscribes once; server pushes new articles as they arrive
# ---------------------------------------------------------------------------

async def _news_sse_generator(limit: int, category: Optional[str], sentiment: Optional[str]):
    """Yields new articles every 2 minutes as SSE events."""
    last_ids: set[str] = set()
    while True:
        items = _get_news(limit, category, sentiment)
        # Emit only articles not yet sent (keyed by headline + published_at)
        new_items = [
            i for i in items
            if f"{i.get('headline','')[:60]}{i.get('published_at','')}" not in last_ids
        ]
        if new_items:
            for item in new_items:
                key = f"{item.get('headline','')[:60]}{item.get('published_at','')}"
                last_ids.add(key)
            yield f"data: {json.dumps(new_items)}\n\n"
        else:
            # heartbeat — keeps connection alive
            yield ": heartbeat\n\n"
        await asyncio.sleep(120)  # poll Yahoo every 2 minutes


@router.get("/api/news/stream")
async def stream_news(
    category:  Optional[str] = Query(None),
    sentiment: Optional[str] = Query(None),
    limit:     int           = Query(50),
):
    """SSE endpoint — push new Yahoo Finance headlines as they arrive."""
    return StreamingResponse(
        _news_sse_generator(limit, category, sentiment),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
