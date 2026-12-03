from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query

import server.mock_store as mock_store

router = APIRouter(prefix="/api/limits", tags=["limits"])


@router.get("/status")
def get_limit_status(fund_id: str = Query("GLOBAL_ALPHA")):
    limits = mock_store.get_risk_limits(fund_id)

    total = len(limits)
    breached = sum(1 for l in limits if l["status"] == "Breach")
    warning = sum(1 for l in limits if l["status"] == "Warning")
    ok = total - breached - warning

    return {
        "fund_id": fund_id,
        "limits": limits,
        "summary": {
            "total": total,
            "breached": breached,
            "warning": warning,
            "ok": ok,
        },
    }


@router.get("/breaches")
def get_breach_log(
    fund_id: str = Query("GLOBAL_ALPHA"),
    days: int = Query(30),
):
    alerts = mock_store.get_alerts(fund_id=fund_id)

    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=days)

    breaches = []
    for alert in alerts:
        breach_ts = alert.get("breach_ts")
        if breach_ts is None:
            continue
        # Ensure timezone-aware comparison
        if breach_ts.tzinfo is None:
            breach_ts = breach_ts.replace(tzinfo=timezone.utc)
        if breach_ts < cutoff:
            continue

        row = dict(alert)
        row["breach_ts"] = breach_ts.isoformat()

        ack_at = row.get("acknowledged_at")
        if ack_at is not None:
            if hasattr(ack_at, "tzinfo") and ack_at.tzinfo is None:
                ack_at = ack_at.replace(tzinfo=timezone.utc)
            row["acknowledged_at"] = ack_at.isoformat()

        breaches.append(row)

    return {
        "fund_id": fund_id,
        "breaches": breaches,
        "total": len(breaches),
    }
