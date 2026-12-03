from fastapi import APIRouter
from ..lakehouse import sql, f, i
from ..config import DEMO_DATE

router = APIRouter()


@router.get("/overview")
def overview():
    m = sql(f"""
        SELECT tokenized_volume, traditional_volume, total_volume,
               COALESCE(tokenized_share,0) AS tokenized_share,
               tokenized_txn_count, traditional_txn_count,
               active_wallets, aml_alerts, critical_aml_alerts,
               cross_rail_alerts, recon_exceptions,
               COALESCE(reconciliation_rate,0) AS reconciliation_rate,
               recon_exception_value
        FROM gold.executive_metrics
        WHERE metric_date = CAST('{DEMO_DATE}' AS DATE)
        ORDER BY metric_date DESC LIMIT 1
    """)
    m = m[0] if m else {}

    rails = sql("""
        SELECT rail, COUNT(*) AS n, SUM(amount) AS volume
        FROM gold.transaction_360
        GROUP BY rail ORDER BY volume DESC
    """)

    return {
        "as_of": DEMO_DATE,
        "metrics": {
            "tokenized_volume": f(m.get("tokenized_volume")),
            "traditional_volume": f(m.get("traditional_volume")),
            "total_volume": f(m.get("total_volume")),
            "tokenized_share": f(m.get("tokenized_share")),
            "tokenized_txn_count": i(m.get("tokenized_txn_count")),
            "traditional_txn_count": i(m.get("traditional_txn_count")),
            "active_wallets": i(m.get("active_wallets")),
            "aml_alerts": i(m.get("aml_alerts")),
            "critical_aml_alerts": i(m.get("critical_aml_alerts")),
            "cross_rail_alerts": i(m.get("cross_rail_alerts")),
            "recon_exceptions": i(m.get("recon_exceptions")),
            "reconciliation_rate": f(m.get("reconciliation_rate")),
            "recon_exception_value": f(m.get("recon_exception_value")),
        },
        "rails": [
            {"rail": r["rail"], "count": i(r["n"]), "volume": f(r["volume"])}
            for r in rails
        ],
    }
