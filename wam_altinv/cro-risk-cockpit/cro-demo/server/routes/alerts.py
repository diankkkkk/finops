from fastapi import APIRouter, Query, Request
from typing import Optional
from datetime import datetime, timezone
import server.db as _db
from server import mock_store

router = APIRouter()


def _request_user(request: Request) -> str:
    """Resolve current user email from Databricks Apps proxy headers."""
    return (
        request.headers.get("x-forwarded-email")
        or request.headers.get("x-forwarded-preferred-username")
        or "anonymous@databricks.com"
    )


def _try(live_fn, fallback_fn, *args):
    if _db.IS_MOCK:
        return fallback_fn(*args)
    try:
        return live_fn()
    except Exception as e:
        print(f"[alerts] DB error, fallback: {e}")
        return fallback_fn(*args)


@router.get("/api/alerts")
def get_alerts(
    fund_id:      Optional[str]  = Query(None),
    severity:     Optional[str]  = Query(None),
    acknowledged: Optional[bool] = Query(None),
):
    def _live():
        conditions, params = [], {}
        if fund_id:
            conditions.append("fund_id = :fund_id");      params["fund_id"]  = fund_id
        if severity:
            conditions.append("severity = :severity");     params["severity"] = severity
        if acknowledged is not None:
            conditions.append(f"acknowledged = {'TRUE' if acknowledged else 'FALSE'}")
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        rows = _db.sql(f"SELECT * FROM risk_limit_breaches {where} ORDER BY breach_ts DESC", params or None)
        return [{**r,
                 "breach_value":  float(r.get("breach_value") or 0),
                 "limit_value":   float(r.get("limit_value") or 0),
                 "excess_amount": float(r.get("excess_amount") or 0),
                 "acknowledged":  r.get("acknowledged") in (True, "true", "TRUE", "1")} for r in rows]
    return _try(_live, mock_store.get_alerts, fund_id, severity, acknowledged)


@router.get("/api/alerts/summary")
def get_alerts_summary(fund_id: Optional[str] = Query(None)):
    def _live():
        where  = "WHERE fund_id = :fund_id" if fund_id else ""
        params = {"fund_id": fund_id} if fund_id else None
        and_or = "AND" if fund_id else "WHERE"
        total    = int((_db.sql(f"SELECT COUNT(*) AS n FROM risk_limit_breaches {where}", params) or [{}])[0].get("n") or 0)
        active   = int((_db.sql(f"SELECT COUNT(*) AS n FROM risk_limit_breaches {where} {and_or} acknowledged = FALSE", params) or [{}])[0].get("n") or 0)
        critical = int((_db.sql(f"SELECT COUNT(*) AS n FROM risk_limit_breaches {where} {and_or} severity = 'Critical' AND acknowledged = FALSE", params) or [{}])[0].get("n") or 0)
        warning  = int((_db.sql(f"SELECT COUNT(*) AS n FROM risk_limit_breaches {where} {and_or} severity = 'Warning' AND acknowledged = FALSE", params) or [{}])[0].get("n") or 0)
        return {"total": total, "active": active, "critical": critical, "warning": warning}
    return _try(_live, mock_store.get_alerts_summary, fund_id)


@router.put("/api/alerts/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: int, request: Request,
                      acknowledged_by: Optional[str] = Query(None)):
    # Default to the proxy-authenticated user; allow explicit override via query.
    who = acknowledged_by or _request_user(request)
    if _db.IS_MOCK:
        mock_store.acknowledge_alert(alert_id, who)
        return {"status": "acknowledged", "id": alert_id, "acknowledged_by": who}
    try:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        _db.sql_execute(
            f"""UPDATE risk_limit_breaches
                SET acknowledged = TRUE,
                    acknowledged_by = :by,
                    acknowledged_at = CAST('{ts}' AS TIMESTAMP)
                WHERE id = :id""",
            {"by": who, "id": str(alert_id)},
        )
    except Exception as e:
        print(f"[alerts] acknowledge error: {e}")
    return {"status": "acknowledged", "id": alert_id, "acknowledged_by": who}
