"""AI Spend Intelligence — Flask app.

Serves the React UI (templates/dashboard.html + static/assets) and a small API:
  GET  /api/dashboard   — full dashboard payload (governed sections + live overlay)
  POST /api/genie/ask   — ask the "AI Spend Intelligence" Genie space
"""
import json
import logging
import os
import sys

from flask import Flask, Response, jsonify, redirect, render_template, request, send_from_directory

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

        _tracker = Tracker(org_id=WorkspaceClient().get_workspace_id(), demo_name="fins-ai-spend-intelligence")
except Exception as e:
    logging.warning("dbdemos tracker not enabled: %s", e)


@app.before_request
def _track_page_view():
    """Counts HTML page loads only (not API calls, static files or health checks). Never raises."""
    if _tracker is None or request.method != "GET" or "text/html" not in request.headers.get("Accept", ""):
        return
    if request.path.startswith(("/api/", "/static/", "/healthz")):
        return
    try:
        _tracker.track_app_view(user_email=request.headers.get("X-Forwarded-Email"), app_path=request.path)
    except Exception as e:
        logging.debug("dbdemos tracker view not sent: %s", e)


@app.route("/static/<path:filename>")
def legacy_static(filename):
    return send_from_directory(app.static_folder, filename)


@app.route("/healthz")
def healthz():
    """Liveness probe — cheap, no backend/warehouse dependency."""
    return jsonify({"status": "ok"})


def _load_backend():
    if config.USE_MOCK_BACKEND:
        from backend_mock import MockBackend
        return MockBackend()
    try:
        from backend_real import RealBackend
        return RealBackend()
    except Exception as e:  # noqa: BLE001
        log.warning("Real backend failed (%s), falling back to synthetic.", e)
        from backend_mock import MockBackend
        return MockBackend()


backend = _load_backend()


@app.route("/")
def index():
    return render_template("dashboard.html")


@app.route("/api/dashboard")
def api_dashboard():
    try:
        return jsonify(backend.get_dashboard_data())
    except Exception as e:  # noqa: BLE001
        # last-resort synthetic so the UI never white-screens
        try:
            from backend_mock import MockBackend
            return jsonify(MockBackend().get_dashboard_data())
        except Exception:
            return jsonify({"error": str(e)}), 500


@app.route("/genie")
def genie_redirect():
    return redirect("/?open=assistant", code=302)


@app.route("/api/genie/ask", methods=["POST"])
def api_genie_ask():
    try:
        from genie_service import ask
    except ImportError as e:
        return jsonify({"error": f"Genie service unavailable: {e}", "reply_text": ""}), 503
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    conversation_id = (data.get("conversation_id") or "").strip() or None
    use_app_identity = os.getenv("GENIE_USE_APP_IDENTITY", "true").lower() == "true"
    user_token = None if use_app_identity else (
        request.headers.get("X-Forwarded-Access-Token")
        or request.headers.get("x-forwarded-access-token"))
    result = ask(question=question, conversation_id=conversation_id, access_token=user_token)
    if result.get("error") and not result.get("reply_text"):
        return jsonify(result), 500
    return jsonify(result)


@app.route("/api/genie/stream", methods=["POST"])
def api_genie_stream():
    """SSE: stream a Genie answer as status → tool_start → sql → tool_result → token(s) → suggested_questions → done."""
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    conversation_id = (data.get("conversation_id") or "").strip() or None
    use_app_identity = os.getenv("GENIE_USE_APP_IDENTITY", "true").lower() == "true"
    user_token = None if use_app_identity else (
        request.headers.get("X-Forwarded-Access-Token")
        or request.headers.get("x-forwarded-access-token"))

    def generate():
        try:
            from genie_service import stream_answer
            for event in stream_answer(question, conversation_id=conversation_id, access_token=user_token):
                yield f"data: {json.dumps(event, default=str)}\n\n"
        except Exception as e:  # noqa: BLE001
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/generate-email", methods=["POST"])
def api_generate_email():
    """Claude-generated action email (Nudge owner / Set fallbacks) with tone + rewrite."""
    from llm import call_claude
    data = request.get_json(silent=True) or {}
    action = data.get("action", "Review")
    context = data.get("context", "")
    tone = (data.get("tone") or "professional").lower()
    rewrite = int(data.get("rewrite_count", 0) or 0)
    tone_map = {
        "professional": 'Formal business language, complete sentences. Address as "Dear [Name]", sign off "Best regards".',
        "friendly": 'Warm, conversational, personal touch; first names; sign off "Best".',
        "urgent": 'Direct, action-oriented; short punchy sentences; emphasize deadline; sign off "Awaiting your response".',
        "concise": 'Very short — 4-6 sentences max, bullet the ask; sign off "Thanks".',
    }
    tone_line = tone_map.get(tone, tone_map["professional"])
    prompt = (
        f"You are the office of AI FinOps at a financial-services group. Write a short internal email about AI spend.\n\n"
        f"TONE: {tone.upper()} — {tone_line}\n\n"
        f"ACTION: {action}\nCONTEXT: {context}\n\n"
        "The email should (1) state the AI spend fact and how it compares to budget/plan, "
        "(2) explain the recommended action and why, (3) request a confirmation or next step. "
        "This is a flag-for-human-review recommendation, never an automatic change.\n"
        + (f"This is rewrite #{rewrite}: produce a distinctly different version, same tone.\n" if rewrite else "")
        + "\nReturn ONLY:\nSubject: [subject]\nBody: [greeting + body + sign-off]\nNo preamble."
    )
    text = call_claude(prompt, max_tokens=650)
    if not text:
        return jsonify({"subject": f"AI Spend — {action}",
                        "body": f"(AI Gateway unavailable — draft placeholder.)\n\n{context}",
                        "fallback": True})
    lines = text.split("\n")
    subject = next((ln.replace("Subject:", "").strip() for ln in lines if ln.strip().startswith("Subject:")), f"AI Spend — {action}")
    body = "\n".join(ln for ln in lines if not ln.strip().startswith("Subject:") and not ln.strip().startswith("Body:"))
    # keep an inline "Body:" prefix out if it was on the same line
    body = body.strip() or text.strip()
    return jsonify({"subject": subject, "body": body})


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "source": getattr(backend, "source", "unknown")})


if __name__ == "__main__":
    host = os.getenv("FLASK_RUN_HOST", "0.0.0.0")
    port = int(os.getenv("FLASK_RUN_PORT", os.getenv("PORT", "8080")))
    debug = os.getenv("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
    print(f"AI Spend Intelligence on http://{host}:{port}", file=sys.stderr)
    # threaded=True: Genie answers stream over a long-lived SSE connection (~20s).
    # Single-threaded Werkzeug would block every other request for that whole window
    # (dashboard refetch, navigation, a second question) and make the app look frozen.
    app.run(debug=debug, host=host, port=port, threaded=True)
