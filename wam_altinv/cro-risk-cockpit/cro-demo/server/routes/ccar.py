"""CCAR / OSFI ICAAP routes — 9-quarter capital projections under stress.

Includes a `/rerun` endpoint that re-executes the CCAR projection model
(registered as `ccar_projection_model` in UC Model Registry) and logs the
run to MLflow Experiments for SR 11-7 governance.
"""
import json
import os
from datetime import datetime, timezone

from fastapi import APIRouter, Query
from pydantic import BaseModel
from typing import Optional
import server.db as _db

router = APIRouter()


class RerunRequest(BaseModel):
    initial_cet1_usd: float = 9_800_000_000.0
    total_rwa_usd:    float = 54_800_000_000.0
    cycle_year:       int   = 2026
    log_to_mlflow:    bool  = True


def _try(fn, default):
    try:
        return fn()
    except Exception as e:
        print(f"[ccar] live query failed: {e}")
        return default


@router.get("/api/ccar/scenarios")
def get_scenarios():
    def _live():
        rows = _db.sql(
            """SELECT scenario_id, scenario_name, cycle_year, description, regulator,
                      q_index, q_label, real_gdp_growth_pct, unemployment_pct,
                      equity_index_pct_change, vix_level, treasury_10y_pct,
                      bbb_corp_spread_bp, house_price_pct_change, commercial_re_pct_change
               FROM ccar_scenarios WHERE cycle_year = 2026
               ORDER BY scenario_id, q_index"""
        )
        return {"scenarios": rows}
    return _try(_live, {"scenarios": []})


@router.get("/api/ccar/projections")
def get_projections(scenario_id: Optional[str] = None):
    def _live():
        # Bank-level rollup: aggregate across business lines per quarter
        sw = f"AND scenario_id = '{scenario_id}'" if scenario_id else ""
        bank_level = _db.sql(
            f"""SELECT scenario_id, q_index, q_label,
                       AVG(cet1_ratio) AS cet1_ratio,
                       AVG(cet1_min_requirement) AS cet1_min_requirement,
                       AVG(buffer_headroom_pct) AS buffer_headroom_pct,
                       MAX(CASE WHEN breach_min THEN 1 ELSE 0 END) AS breach_min,
                       SUM(ppnr_usd) AS ppnr_usd,
                       SUM(credit_losses_usd) AS credit_losses_usd,
                       SUM(market_losses_usd) AS market_losses_usd,
                       SUM(op_losses_usd) AS op_losses_usd,
                       SUM(pre_tax_net_income_usd) AS pre_tax_net_income_usd,
                       SUM(rwa_usd) AS rwa_usd,
                       AVG(cet1_usd) AS cet1_usd
                FROM ccar_projections WHERE cycle_year = 2026 {sw}
                GROUP BY scenario_id, q_index, q_label
                ORDER BY scenario_id, q_index"""
        )
        # By business line
        by_bl = _db.sql(
            f"""SELECT scenario_id, business_line, q_index, q_label,
                       ppnr_usd, credit_losses_usd, market_losses_usd, op_losses_usd,
                       pre_tax_net_income_usd, rwa_usd
                FROM ccar_projections WHERE cycle_year = 2026 {sw}
                ORDER BY scenario_id, business_line, q_index"""
        )
        return {"bank_level": bank_level, "by_business_line": by_bl}
    return _try(_live, {"bank_level": [], "by_business_line": []})


@router.get("/api/ccar/capital-actions")
def get_capital_actions(scenario_id: Optional[str] = None):
    def _live():
        sw = f"WHERE scenario_id = '{scenario_id}'" if scenario_id else "WHERE 1=1"
        rows = _db.sql(
            f"""SELECT cycle_year, scenario_id, q_index, q_label,
                       common_dividends_usd, share_buybacks_usd, preferred_dividends_usd,
                       issuances_usd, net_capital_distribution_usd, proposed_or_approved
                FROM capital_actions_plan {sw} AND cycle_year = 2026
                ORDER BY scenario_id, q_index"""
        )
        return {"actions": rows}
    return _try(_live, {"actions": []})


@router.get("/api/ccar/history")
def get_history():
    def _live():
        rows = _db.sql(
            """SELECT cycle_year, submission_date, result_date, regulator, result,
                      cet1_trough_pct, trough_quarter, capital_plan_approved,
                      conditional_findings, notes
               FROM ccar_submission_history ORDER BY cycle_year DESC"""
        )
        return {"submissions": rows}
    return _try(_live, {"submissions": []})


@router.post("/api/ccar/rerun")
def rerun_ccar(req: RerunRequest):
    """Re-execute the CCAR projection model and log the run to MLflow.

    Returns:
      - run_id + MLflow run URL (for SR 11-7 validator drill-down)
      - per-scenario trough summary (for immediate UI display)
      - rows_projected (162 = 3 scenarios × 9 quarters × 6 BLs)
    """
    started = datetime.now(timezone.utc)
    # Lazy imports — keep ccar.py importable even if mlflow/pandas have install issues.
    from server.ml_models.ccar_model import CCARProjectionModel, summarize_run
    model = CCARProjectionModel()
    projections = model.predict(None, {
        "initial_cet1_usd": req.initial_cet1_usd,
        "total_rwa_usd":    req.total_rwa_usd,
        "cycle_year":       req.cycle_year,
    })
    summary = summarize_run(projections)

    run_url = None
    run_id  = None
    mlflow_logged = False

    if req.log_to_mlflow:
        try:
            import mlflow
            mlflow.set_tracking_uri("databricks")
            mlflow.set_experiment(os.environ.get("CCAR_EXPERIMENT", f"/Users/{os.environ.get('WORKSPACE_USER', 'suresh.sethuramaswamy@databricks.com')}/grc_ccar_runs"))
            with mlflow.start_run(run_name=f"ccar_rerun_{started.strftime('%Y%m%dT%H%M%SZ')}") as run:
                # Params
                mlflow.log_param("regulator",        "US Federal Reserve")
                mlflow.log_param("cycle_year",       req.cycle_year)
                mlflow.log_param("initial_cet1_usd", req.initial_cet1_usd)
                mlflow.log_param("total_rwa_usd",    req.total_rwa_usd)
                mlflow.log_param("scenarios",        "BASELINE,ADVERSE,SEVERELY_ADVERSE")
                mlflow.log_param("business_lines",   6)
                mlflow.log_param("horizon_quarters", 9)
                # Metrics — per-scenario trough
                for sid, s in summary.items():
                    mlflow.log_metric(f"trough_cet1_{sid.lower()}", s["trough_cet1_ratio"])
                    mlflow.log_metric(f"breach_{sid.lower()}",      1 if s["breach_any"] else 0)
                    mlflow.log_metric(f"total_credit_losses_{sid.lower()}", s["total_credit_losses"])
                # Aggregate metrics
                troughs = [s["trough_cet1_ratio"] for s in summary.values()]
                mlflow.log_metric("worst_trough_cet1", min(troughs))
                mlflow.log_metric("any_scenario_breach",
                                  1 if any(s["breach_any"] for s in summary.values()) else 0)
                # Tags for filtering
                mlflow.set_tag("intent",         "ad-hoc re-run")
                mlflow.set_tag("triggered_by",   "/api/ccar/rerun")
                mlflow.set_tag("sr11_7_governed", "true")
                # Artifacts — the full 162-cell projection
                proj_csv = "/tmp/ccar_projection.csv"
                summary_json = "/tmp/ccar_summary.json"
                projections.to_csv(proj_csv, index=False)
                with open(summary_json, "w") as f:
                    json.dump(summary, f, indent=2, default=str)
                mlflow.log_artifact(proj_csv, "projection")
                mlflow.log_artifact(summary_json, "summary")
                run_id = run.info.run_id
                host = os.environ.get("DATABRICKS_HOST",
                                      "fevm-serverless-stable-suresh.cloud.databricks.com")
                if not host.startswith("http"):
                    host = f"https://{host}"
                run_url = f"{host.rstrip('/')}/ml/experiments/{run.info.experiment_id}/runs/{run_id}"
                mlflow_logged = True
        except Exception as e:
            print(f"[ccar] MLflow logging failed: {e}")

    elapsed_ms = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
    return {
        "run_id":         run_id,
        "run_url":        run_url,
        "mlflow_logged":  mlflow_logged,
        "started_at":     started.isoformat(),
        "elapsed_ms":     elapsed_ms,
        "rows_projected": len(projections),
        "summary":        summary,
        "model_registered_as":
            "serverless_stable_suresh_catalog.global_risk_cockpit.ccar_projection_model",
    }
