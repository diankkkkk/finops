"""
Treasury Data Hub - Executive Dashboard.
Flask app serving the React UI from templates/dashboard.html + static/assets.
API endpoints: /api/dashboard (data), /api/genie/ask (AI chat).
"""
import logging
import os
import sys

from flask import Flask, jsonify, redirect, render_template, request, send_from_directory

import config

log = logging.getLogger("werkzeug")
log.setLevel(logging.ERROR)

app = Flask(__name__, template_folder="templates", static_folder="static", static_url_path="")

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
_tracker = None
try:
    if os.getenv("DBDEMOS_TRACKER_DISABLED") != "1":
        from databricks.sdk import WorkspaceClient
        from dbdemos_tracker import Tracker

        _tracker = Tracker(org_id=WorkspaceClient().get_workspace_id(), demo_name="fins-cfo-banking-treasury")
except Exception as e:
    logging.getLogger(__name__).warning("dbdemos tracker not enabled: %s", e)


@app.before_request
def _track_page_view():
    """Counts HTML page loads only (not API calls, static files or health checks). Never raises."""
    if _tracker is None or request.method != "GET" or "text/html" not in request.headers.get("Accept", ""):
        return
    if request.path.startswith(("/api/", "/static/", "/health")):
        return
    try:
        _tracker.track_app_view(user_email=request.headers.get("X-Forwarded-Email"), app_path=request.path)
    except Exception as e:
        logging.getLogger(__name__).debug("dbdemos tracker view not sent: %s", e)


@app.route("/static/<path:filename>")
def legacy_static(filename):
    """Serve /static/... for assets hardcoded with that prefix."""
    return send_from_directory(app.static_folder, filename)


def _load_backend():
    """Load mock or real backend (Databricks catalog/schema/tables from config)."""
    if config.USE_MOCK_BACKEND:
        try:
            from backend_mock import MockBackend
            return MockBackend()
        except ImportError as e:
            log.error("Mock backend failed: %s", e)
            raise SystemExit(
                "Cannot load backend_mock. Ensure backend_mock.py is deployed."
            ) from e
    try:
        from backend_real import RealBackend
        return RealBackend()
    except ImportError as e:
        log.warning("Real backend failed (%s), falling back to mock.", e)
        try:
            from backend_mock import MockBackend
            return MockBackend()
        except ImportError:
            print(
                "App crashed: could not load backend_real or backend_mock.\n"
                "  - Ensure backend_real.py and backend_mock.py are deployed.\n"
                "  - If using valueFrom in app.yaml, add resources in Configure.",
                file=sys.stderr,
            )
            raise SystemExit(1) from e


backend = _load_backend()


@app.route("/")
def index():
    """Serve the React dashboard (templates/dashboard.html)."""
    return render_template("dashboard.html")


@app.route("/api/dashboard")
def api_dashboard():
    """Return full dashboard JSON payload."""
    user_token = (
        request.headers.get("X-Forwarded-Access-Token")
        or request.headers.get("x-forwarded-access-token")
    )
    try:
        data = backend.get_dashboard_data(access_token=user_token)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/market-context")
def api_market_context():
    """Return market context data from Databricks Marketplace (Fed H.15 interest rates)."""
    from market_data import get_market_context, _mock_market_context

    user_token = (
        request.headers.get("X-Forwarded-Access-Token")
        or request.headers.get("x-forwarded-access-token")
    )
    try:
        if config.USE_MOCK_BACKEND:
            data = _mock_market_context()
        else:
            warehouse_id = config.DATABRICKS_WAREHOUSE_ID
            data = get_market_context(warehouse_id, access_token=user_token)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lcr")
def api_lcr():
    """Return LCR dashboard data."""
    user_token = (
        request.headers.get("X-Forwarded-Access-Token")
        or request.headers.get("x-forwarded-access-token")
    )
    try:
        data = backend.get_lcr_data(access_token=user_token)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/intraday")
def api_intraday():
    """Return intraday liquidity data."""
    user_token = (
        request.headers.get("X-Forwarded-Access-Token")
        or request.headers.get("x-forwarded-access-token")
    )
    try:
        data = backend.get_intraday_data(access_token=user_token)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/scenarios/simulate", methods=["POST"])
def api_scenarios_simulate():
    """Simulate scenario with slider values and return impact metrics."""
    user_token = (
        request.headers.get("X-Forwarded-Access-Token")
        or request.headers.get("x-forwarded-access-token")
    )
    body = request.get_json(silent=True) or {}
    try:
        data = backend.simulate_scenarios(
            deposit_outflow_pct=float(body.get("deposit_outflow_pct", 0)),
            rate_shock_bps=int(body.get("rate_shock_bps", 0)),
            top_depositor_withdrawal_m=float(body.get("top_depositor_withdrawal_m", 0)),
            access_token=user_token,
        )
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/alco-pack", methods=["POST"])
def api_alco_pack():
    """Generate mock ALCO pack."""
    user_token = (
        request.headers.get("X-Forwarded-Access-Token")
        or request.headers.get("x-forwarded-access-token")
    )
    try:
        data = backend.generate_alco_pack(access_token=user_token)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/genie")
def genie_redirect():
    """Redirect to dashboard with Treasury Assistant panel open."""
    return redirect("/?open=assistant", code=302)


@app.route("/api/genie/ask", methods=["POST"])
def api_genie_ask():
    """Ask the Genie space a question; optional conversation_id."""
    try:
        from genie_service import ask
    except ImportError as e:
        return jsonify(
            {"error": f"Genie service unavailable: {e}", "reply_text": ""}
        ), 503
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    conversation_id = (data.get("conversation_id") or "").strip() or None
    # Demo mode: run Genie as the app service principal (granted CAN_RUN on the space +
    # CAN_USE warehouse + SELECT on the tables) so viewers don't each need to re-consent
    # to sql / dashboards.genie scopes. Set GENIE_USE_APP_IDENTITY=false to run per-user (OBO).
    use_app_identity = os.getenv("GENIE_USE_APP_IDENTITY", "true").lower() == "true"
    user_token = None if use_app_identity else (
        request.headers.get("X-Forwarded-Access-Token")
        or request.headers.get("x-forwarded-access-token")
    )
    result = ask(
        question=question,
        conversation_id=conversation_id,
        access_token=user_token,
    )
    # Attach the semantic ontology (governed entities the answer was grounded in)
    try:
        from ontology import ontology_for_sql
        result["ontology"] = ontology_for_sql(result.get("sql"))
    except Exception:
        result["ontology"] = []
    if result.get("error") and not result.get("reply_text"):
        return jsonify(result), 500
    return jsonify(result)


if __name__ == "__main__":
    host = os.getenv("FLASK_RUN_HOST", "0.0.0.0")
    port = int(os.getenv("FLASK_RUN_PORT", os.getenv("PORT", "8080")))
    debug = os.getenv("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
    print(f"Treasury Data Hub on http://{host}:{port}")
    app.run(debug=debug, host=host, port=port)
