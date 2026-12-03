from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = ROOT.parent


def test_live_screen_has_sequential_controls_and_side_by_side_views():
    html = (ROOT / "onboarding/ui/index.html").read_text()
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    assert html.count('id="run"') == 1
    assert 'id="fast-forward"' in html
    assert 'id="customer-view" class="projection active"' in html
    assert 'id="operations-view" class="projection active"' in html
    assert 'data-timeline-lane="personal"' in html
    assert 'data-timeline-lane="business"' in html
    assert 'data-timeline-lane="charity"' in html
    assert "state.events" in javascript
    assert "setActiveLane" in javascript
    assert "/lanes/${nextLane}/start" in javascript
    assert "/api/runs/${state.runId}" in javascript
    assert '/api/risk/latest' in javascript
    assert "Governed latest" in javascript


def test_demo_python_contains_no_select_star():
    offenders = []
    banned = "select " + "*"
    for path in ROOT.rglob("*.py"):
        if "node_modules" in path.parts or ".venv" in path.parts:
            continue
        text = path.read_text().lower()
        if banned in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_run_start_handler_executes_on_the_event_loop():
    source = (ROOT / "onboarding/api.py").read_text()
    assert "async def start_run():" in source
    assert '"existing": True' in source


def test_operations_projection_replaces_step_lifecycle_events():
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    assert "function latestLifecycle(events)" in javascript
    assert "projected[positions.get(key)] = event" in javascript
    assert "latestLifecycle(" in javascript


def test_operations_cards_omit_long_narrative_summaries():
    html = (ROOT / "onboarding/ui/index.html").read_text()
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    assert "summary.length <= 180" in javascript
    assert "compactSummary" in javascript
    assert '/onboarding-assets/app.js?v=' in html


def test_customer_and_operations_lane_headers_match_for_side_by_side_views():
    html = (ROOT / "onboarding/ui/index.html").read_text()
    customer = html.split('id="customer-view"', 1)[1].split('id="operations-view"', 1)[0]
    operations = html.split('id="operations-view"', 1)[1].split('class="ops-footer"', 1)[0]
    assert '<div class="view-label">Customer view</div>' in customer
    assert '<div class="view-label">Operations view</div>' in operations
    for customer_title, operations_title in (
        ("Personal checking", "Personal checking"),
        ("A1A Car Wash LLC", "A1A Car Wash LLC"),
        ("Blue Sky Trust Inc.", "Blue Sky Trust Inc."),
    ):
        assert f"<h2>{customer_title}</h2>" in customer
        assert f"<h2>{operations_title}</h2>" in operations
        assert customer_title == operations_title


def test_demo_uses_sonnet_and_ledger_verbosity_reaches_the_prompt():
    app_resource = (ROOT / "resources/onboarding_app.yml").read_text()
    acceptance = (ROOT / "resources/onboarding_acceptance_job.yml").read_text()
    ledger_resource = (ROOT / "resources/agent_ledger.yml").read_text()
    extractor = (REPOSITORY_ROOT / "modules/agent_ledger/notebooks/extract_agent_steps.py").read_text()
    ledger_config = (REPOSITORY_ROOT / "modules/agent_ledger/configs/agent_ledger.yaml").read_text()
    assert "databricks-claude-opus" not in app_resource
    assert "databricks-claude-sonnet-4-5" in app_resource
    assert "databricks-claude-sonnet-4-5" in acceptance
    assert "../../modules/risk_engine/dist/*.whl" in acceptance
    assert "model_endpoint: databricks-claude-sonnet-4-5" in ledger_config
    assert 'verbosity: "0.7"' in ledger_resource
    assert "Detail level: ', _verbosity_instruction" in extractor
    assert "Be comprehensive. Use 3-5 sentences" in extractor
    assert "group related TOOL spans" in extractor
    assert "Application Tool" not in extractor
    assert "Unity Catalog Function" not in extractor


def test_ledger_tolerates_model_citation_indexes_outside_the_span_map():
    extractor = (REPOSITORY_ROOT / "modules/agent_ledger/notebooks/extract_agent_steps.py").read_text()
    assert "idx -> get(_span_id_map, idx)" in extractor
    assert "get(_span_id_map, q.span_index)" in extractor
    assert "_span_id_map[idx]" not in extractor
    assert "_span_id_map[q.span_index]" not in extractor


def test_app_reinstalls_same_version_governed_wheels_on_deploy():
    boot = (ROOT / "boot.py").read_text()
    assert '"--force-reinstall"' in boot


def test_onboarding_renders_verified_source_documents_instead_of_extracted_text():
    api = (ROOT / "onboarding/api.py").read_text()
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    assert '@suite_app.get("/api/evidence/{fixture_id}")' in api
    assert "content=fixture.bytes()" in api
    assert 'class="evidence-document"' in javascript
    assert "DOCUMENT AI PROVENANCE" not in javascript
    assert "source_sha256" in (ROOT / "onboarding/graphs.py").read_text()
    assert "Document AI verified" in javascript
    assert "Open original" in javascript


def test_onboarding_call_guidance_is_live_and_deterministic():
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    html = (ROOT / "onboarding/ui/index.html").read_text()
    assert '<div class="call-guidance">' in javascript
    assert 'e.title === "Analyse verification call"' in javascript
    assert '<div class="call-guidance"></div>' not in html
    assert 'class="transcript-follow hidden"' in html
    assert "const callRequirements" in javascript
    assert "renderCallGuidance()" in javascript
    assert "NEXT BEST ACTION" in javascript
    assert 'transcript.dataset.followLatest' in javascript
    assert 'startCall.textContent = "Retry call"' in javascript
    assert '$("#run").textContent = "Start over"' in javascript


def test_onboarding_control_breakdown_and_timeline_interaction_are_unambiguous():
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    html = (ROOT / "onboarding/ui/index.html").read_text()
    stylesheet = (ROOT / "onboarding/ui/styles.css").read_text()
    assert "Completed controls by journey" in html
    assert "Personal 0 · Business 0 · Charity 0" in html
    assert '$("#step-count").textContent = checksByLane' in javascript
    assert "0 checks" not in html
    timeline_rule = stylesheet.split(".timeline-track {", 1)[1].split("}", 1)[0]
    assert "pointer-events: none" in timeline_rule
    assert '!state.runId || lane === "charity"' in javascript


def test_agent_ledger_case_list_has_no_decorative_claude_copy():
    source = (ROOT / "agent_ledger/ui-src/routes/_app/case-types/index.tsx").read_text()
    assert "Every agent decision" not in source
    assert "traced and shelved" not in source


def test_genie_poll_retries_transient_gateway_failures():
    source = (ROOT / "agent_ledger/ui-src/components/genie-chat-panel.tsx").read_text()
    assert "/HTTP (502|503|504)\\b/" in source
    assert "throw pollError" in source


def test_client_releases_onboarding_before_offline_ledger_and_freezes_elapsed_time():
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    assert "terminalRun" in javascript
    assert "finishClientRun()" in javascript
    assert "state.active" in javascript and "Date.now()" in javascript
    assert '$("#run").textContent = "Cancel run"' in javascript
    assert '/cancel`, { method: "POST" }' in javascript
    assert '$("#run").textContent = "Start over"' in javascript
    assert "ONBOARDING ${onboardingSeconds}s" in javascript
    assert "AUDIT ${auditSeconds}" not in javascript
    assert "LIVE ${Math.max" in javascript
    assert 'event.kind === "run"' in javascript
    assert "Agent Ledger continues offline" in javascript


def test_agent_ledger_navigation_targets_the_in_process_copied_backend():
    html = (ROOT / "onboarding/ui/index.html").read_text()
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    assert 'id="agent-ledger-nav"' in html
    assert 'id="ledger-screen"' in html
    assert 'src="/case-types"' in html
    assert "data-ledger-route" not in html
    ledger_html = (ROOT / "agent_ledger/agent_ledger/__dist__/index.html").read_text()
    assert "index-afc-v2" not in ledger_html
    ledger_route = (ROOT / "agent_ledger/ui-src/routes/_app/route.tsx").read_text()
    assert "{/* ---- Left sidebar ---- */}" not in ledger_route
    assert 'openLedgerRoute("/case-types")' in javascript
    assert 'showSuiteView("ledger")' in javascript
    api = (ROOT / "onboarding/api.py").read_text()
    assert "agent_ledger.agent_ledger.backend.app" in api
    assert 'FileResponse(ledger_dist_dir / "index.html")' in api


def test_risk_model_navigation_and_truthful_empty_states():
    html = (ROOT / "onboarding/ui/index.html").read_text()
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    assert 'id="risk-model-nav"' in html
    assert 'id="risk-screen"' in html
    assert 'showSuiteView("risk")' in javascript
    assert 'id="risk-case-search"' in html
    assert "/api/risk/cases" in javascript
    assert "Lakebase full-text search" in html
    assert "No risk assessment has run" in javascript
    assert "Not observed — excluded" in javascript
    assert "MODERATE" not in html
    assert "SEVERE" not in html


def test_business_email_reveals_the_gmail_surface_not_only_its_child():
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    assert 'card.querySelector(".gmail-window")' in javascript
    assert 'gmailWindow.classList.toggle("hidden", !email)' in javascript
    assert 'preview.classList.toggle("hidden", !email)' not in javascript


def test_operations_timings_have_no_infrastructure_flags_or_milliseconds():
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    assert '"REMOTE"' not in javascript
    assert '"LOCAL"' not in javascript
    assert 'return ms < 1000 ? "< 1s"' in javascript
    assert '`${ms}ms`' not in javascript


def test_new_run_clears_previous_operations_risk_badges():
    javascript = (ROOT / "onboarding/ui/app.js").read_text()
    assert 'el.className = "risk-result"' in javascript
    assert 'el.textContent = events.length ? "Risk pending" : "—"' in javascript


def test_demo_agent_ledger_is_an_exact_copy_of_the_suite_app():
    source = REPOSITORY_ROOT / "modules/agent_ledger/app"
    copied = ROOT / "agent_ledger"
    source_files = {
        path.relative_to(source)
        for path in source.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and "__dist__" not in path.parts
        and "node_modules" not in path.parts and path.name != "package-lock.json"
    }
    copied_files = {
        path.relative_to(copied)
        for path in copied.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and "__dist__" not in path.parts
        and "node_modules" not in path.parts and path.name != "package-lock.json"
    }
    allowed_demo_overrides = {
        Path("ui-src/styles/globals.css"),
        Path("ui-src/components/genie-chat-panel.tsx"),
        Path("ui-src/routes/_app/route.tsx"),
        # Generated by TanStack Router in each app tree; import ordering can differ while the
        # source routes remain identical.
        Path("ui-src/types/routeTree.gen.ts"),
        Path("package.json"),
        Path("vite.config.ts"),
    }
    assert copied_files == source_files | {Path("package.json"), Path("vite.config.ts")}
    assert all(
        (copied / path).read_bytes() == (source / path).read_bytes()
        for path in source_files - allowed_demo_overrides
    )
