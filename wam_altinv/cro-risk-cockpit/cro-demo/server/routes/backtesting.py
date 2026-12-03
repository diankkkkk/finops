import random

from fastapi import APIRouter, Path, Query

import server.mock_store as mock_store

router = APIRouter(prefix="/api/backtesting", tags=["backtesting"])


def _traffic_light(exceptions_95: int) -> tuple[str, str]:
    if exceptions_95 <= 4:
        return "green", "Green Zone (0\u20134 exceptions) \u2014 Model Acceptable"
    elif exceptions_95 <= 9:
        return "yellow", "Yellow Zone (5\u20139 exceptions) \u2014 Supervisory Review Required"
    else:
        return "red", "Red Zone (10+ exceptions) \u2014 Escalation Required"


@router.get("/{fund_id}")
def get_backtest(
    fund_id: str = Path(...),
    days: int = Query(250),
):
    history = mock_store.get_var_history(fund_id, days=min(days, 252))

    series = []
    exceptions_95 = 0
    exceptions_99 = 0

    for i, row in enumerate(history):
        var_95_1d = row["var_95_1d"]
        var_99_1d = row["var_99_1d"]

        daily_vol = var_95_1d / 1.645
        rng = random.Random(hash(fund_id) + i)
        realized_pnl = rng.gauss(0, daily_vol)

        exc_95 = realized_pnl < -var_95_1d
        exc_99 = realized_pnl < -var_99_1d

        if exc_95:
            exceptions_95 += 1
        if exc_99:
            exceptions_99 += 1

        calc_date = row["calc_date"]
        date_str = calc_date.isoformat() if hasattr(calc_date, "isoformat") else str(calc_date)

        series.append(
            {
                "date": date_str,
                "var_95": -var_95_1d,
                "var_99": -var_99_1d,
                "realized_pnl": realized_pnl,
                "exception_95": exc_95,
                "exception_99": exc_99,
            }
        )

    observation_days = len(series)
    traffic_light, zone_description = _traffic_light(exceptions_95)
    exception_rate_95 = round(exceptions_95 / observation_days * 100, 2) if observation_days else 0.0

    return {
        "fund_id": fund_id,
        "observation_days": observation_days,
        "series": series,
        "exceptions_95": exceptions_95,
        "exceptions_99": exceptions_99,
        "traffic_light": traffic_light,
        "zone_description": zone_description,
        "exception_rate_95": exception_rate_95,
    }
