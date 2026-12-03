"""setup_genie_space.py — Configure 5 Risk Genie spaces deterministically.

Configures all Genie spaces used by the Global Risk Cockpit:

  - **wide**       — original 30-table catch-all (kept as router fallback)
  - **market**     — trading book, funds, VaR, ETFs, factor risk, news signals
  - **liquidity**  — LCR / NSFR / HQLA / IRRBB / FR 2052a daily schedule
  - **capital**    — CET1 stack, RWA, CCAR scenarios + projections
  - **oprisk**     — Basel 7 loss events, KRIs, SMA/BIA, reg submission status

For each space the script:

  1. CREATEs the space if its id is missing from `genie_spaces.json`.
  2. PATCHes display_name + description + warehouse_id + table_identifiers
     + sample_questions (idempotent — safe to re-run).
  3. Grants the app runtime SP `CAN_RUN`.

The `text_instructions` block (Genie's load-bearing routing rules) stays a
one-time manual paste into the workspace UI — the API for that block is
schema-strict and risky to drive programmatically. Source: each domain's
section in `docs/genie-space-instructions.md`.

Usage:
  python setup_genie_space.py
"""
from __future__ import annotations
import json
import os
import subprocess
from pathlib import Path

PROFILE        = "fevm-suresh"
WAREHOUSE_ID   = os.environ.get("DATABRICKS_WAREHOUSE_ID", "cf2f0bfeff1b2c61")
CATALOG        = "serverless_stable_suresh_catalog.global_risk_cockpit"
APP_RUNTIME_SP = "f158b943-08ab-4fb2-9da5-839405f9eae4"

REPO_ROOT      = Path(__file__).parent.parent
SPACES_JSON    = REPO_ROOT / "genie_spaces.json"


# ── Per-domain space specs ───────────────────────────────────────────────────

SPACES: dict[str, dict] = {
    "wide": {
        "display_name": "GRC · Wide (fallback)",
        "description": (
            "Cross-domain Risk Cockpit fallback space. Use when a question "
            "spans more than one risk pillar. For pillar-specific questions, "
            "the multi-Genie router prefers the dedicated domain space."
        ),
        "tables": [
            "fund_metrics", "positions", "risk_limit_breaches", "risk_limits",
            "var_history", "news_sentiment", "risk_signals",
            "risk_signal_lineage_v",
            "liquidity_daily", "funding_sources", "cashflow_ladder",
            "irrbb_scenarios", "irrbb_eve_sensitivity", "irrbb_nii_projection",
            "repricing_gap", "nmd_assumptions",
            "regulatory_liquidity_daily", "funding_concentrations",
            "regulatory_intraday_supp", "regulatory_submission_status",
            "op_loss_events", "key_risk_indicators", "op_risk_capital",
            "rwa_components", "capital_stack",
            "ccar_scenarios", "ccar_projections", "capital_actions_plan",
            "ccar_submission_history", "stress_capital_impact",
        ],
        "sample_questions": [
            "Compare LCR trend with CCAR trough CET1 across the cycle.",
            "Which fund's VaR breach correlates with op risk loss spikes?",
            "Cross-risk top exposures this week.",
        ],
    },

    "market": {
        "display_name": "GRC · Market Risk",
        "description": (
            "Trading book intelligence: per-fund VaR, factor risk, positions, "
            "ETFs, news-driven signals. fund_metrics + var_history = daily VaR. "
            "positions = current holdings. gold_etf_* = ETF-fund risk metrics. "
            "mv_var_by_sector_daily / mv_var_by_rating_daily / "
            "mv_var_by_issuer_type_daily = daily MV snapshots. "
            "risk_signals = real-time AI risk signals; risk_signal_lineage_v "
            "joins to source events; risk_signal_recommendations = pre-computed "
            "remediations. trades + order_book = execution. yield_curves = "
            "DV01/CS01 input curves."
        ),
        "tables": [
            "fund_metrics", "positions", "position_var_history", "var_history",
            "risk_limits", "risk_limit_breaches",
            "risk_signals", "risk_signal_lineage_v",
            "risk_signal_recommendations", "news_sentiment",
            "trades", "order_book", "yield_curves",
            "mv_var_by_sector_daily", "mv_var_by_rating_daily",
            "mv_var_by_issuer_type_daily",
            "mv_cs01_by_issuer_daily", "mv_dv01_by_currency_daily",
            "gold_etf_fund_metrics", "gold_etf_positions", "gold_etf_var_history",
        ],
        "sample_questions": [
            "Which fund has the largest VaR 95?",
            "Compare VaR 95 across all funds for the last week.",
            "Which sector has the highest sum of VaR today?",
            "Top 10 issuer CS01 contributions.",
            "Which fund breached a risk limit in the last 7 days?",
            "Which ETF has the worst 1-day drawdown?",
        ],
    },

    "liquidity": {
        "display_name": "GRC · Liquidity & ALM",
        "description": (
            "Banking-book liquidity and ALM intelligence. liquidity_daily + "
            "gold_liquidity_daily = LCR / NSFR / HQLA L1/L2A/L2B daily. "
            "funding_sources = wholesale/retail funding mix. cashflow_ladder = "
            "contractual + behavioral cashflows by tenor bucket. "
            "intraday_liquidity_obs + gold_intraday_peaks_daily = intraday "
            "settlement observability. irrbb_scenarios + irrbb_eve_sensitivity "
            "+ irrbb_nii_projection = Basel IRRBB EVE and NII shocks. "
            "repricing_gap = gap-by-bucket. nmd_assumptions = non-maturity "
            "deposit behavioral assumptions. regulatory_liquidity_daily + "
            "regulatory_intraday_supp = FR 2052a / OSFI LAR daily schedule "
            "(supplement). funding_concentrations = top counterparties for "
            "concentration risk."
        ),
        "tables": [
            "liquidity_daily", "gold_liquidity_daily",
            "funding_sources", "cashflow_ladder",
            "intraday_liquidity_obs", "gold_intraday_peaks_daily",
            "irrbb_scenarios", "irrbb_eve_sensitivity", "irrbb_nii_projection",
            "repricing_gap", "nmd_assumptions",
            "regulatory_liquidity_daily", "regulatory_intraday_supp",
            "funding_concentrations",
        ],
        "sample_questions": [
            "What is the current LCR for the bank?",
            "Show NSFR trend for the last 30 days.",
            "Which IRRBB scenario has the worst ΔEVE % of CET1?",
            "Top 10 unsecured wholesale funding counterparties.",
            "What's the largest intraday liquidity peak this week?",
            "Show the cashflow ladder for the next 30 days.",
        ],
    },

    "capital": {
        "display_name": "GRC · Capital & CCAR",
        "description": (
            "Capital adequacy and CCAR / OSFI ICAAP projections. capital_stack "
            "= daily CET1 / Tier1 / Total Capital ratios with Basel III buffers. "
            "rwa_components = RWA decomp by business line (Capital Markets / "
            "Retail / Corporate / etc.). ccar_scenarios = 3 Fed-prescribed "
            "macro paths over 9 quarters. ccar_projections = per-scenario × "
            "business line × quarter PPNR / credit-loss / market-loss / RWA / "
            "CET1 trajectory. capital_actions_plan = proposed dividends + "
            "buybacks. ccar_submission_history = past 5 cycles results. "
            "stress_capital_impact = scenario impact on capital ratios."
        ),
        "tables": [
            "capital_stack", "rwa_components",
            "ccar_scenarios", "ccar_projections",
            "capital_actions_plan", "ccar_submission_history",
            "stress_capital_impact",
        ],
        "sample_questions": [
            "What is our current CET1 ratio and buffer headroom?",
            "Show CET1 trajectory under Severely Adverse scenario.",
            "What is the CET1 trough across the 3 CCAR scenarios?",
            "Show RWA breakdown by business line.",
            "What was the result of our last CCAR submission?",
            "Show proposed capital actions for the Adverse scenario.",
        ],
    },

    "oprisk": {
        "display_name": "GRC · Op Risk & Compliance",
        "description": (
            "Operational risk + regulatory submission posture. op_loss_events "
            "= Basel 7 event types with loss amount, recovery, status. "
            "key_risk_indicators = KRI levels vs. amber/red thresholds. "
            "op_risk_capital = BIA + SMA capital calc inputs and outputs. "
            "regulatory_submission_status = FR 2052a / OSFI LAR submission "
            "on-time track record."
        ),
        "tables": [
            "op_loss_events", "key_risk_indicators", "op_risk_capital",
            "regulatory_submission_status",
        ],
        "sample_questions": [
            "Which Basel 7 event type has the highest TTM losses?",
            "Which KRI is closest to its red threshold?",
            "Show op risk SMA capital trend for the last quarter.",
            "What's our FR 2052a submission on-time rate?",
            "Open op loss events with severity = High.",
        ],
    },
}


# ── Utilities ────────────────────────────────────────────────────────────────

def db_api(method: str, path: str, payload: dict | None = None) -> dict:
    """Call the Databricks API via the CLI. Returns parsed JSON or raw on parse-fail."""
    args = ["databricks", "api", method, path, "--profile", PROFILE]
    if payload is not None:
        args.extend(["--json", json.dumps(payload)])
    r = subprocess.run(args, capture_output=True, text=True, timeout=180)
    if not r.stdout.strip() and r.stderr.strip():
        raise RuntimeError(f"db_api {method} {path} stderr:\n{r.stderr}")
    try:
        return json.loads(r.stdout) if r.stdout.strip() else {}
    except json.JSONDecodeError:
        return {"raw": r.stdout, "stderr": r.stderr}


def load_space_ids() -> dict[str, str]:
    if SPACES_JSON.exists():
        return json.loads(SPACES_JSON.read_text())
    return {}


def save_space_ids(ids: dict[str, str]) -> None:
    SPACES_JSON.write_text(json.dumps(ids, indent=2) + "\n")


def create_space(spec: dict) -> str:
    """POST a new Genie space — returns its id."""
    payload = {
        "display_name": spec["display_name"],
        "description":  spec["description"],
        "warehouse_id": WAREHOUSE_ID,
        "table_identifiers": [f"{CATALOG}.{t}" for t in spec["tables"]],
    }
    resp = db_api("post", "/api/2.0/data-rooms", payload)
    if "id" not in resp and "data_room_id" not in resp:
        raise RuntimeError(f"Create returned no id. Resp: {resp}")
    return resp.get("id") or resp.get("data_room_id")


def patch_space(space_id: str, spec: dict) -> None:
    payload = {
        "display_name":      spec["display_name"],
        "description":       spec["description"],
        "warehouse_id":      WAREHOUSE_ID,
        "table_identifiers": [f"{CATALOG}.{t}" for t in spec["tables"]],
        "sample_questions":  spec["sample_questions"],
    }
    resp = db_api("patch", f"/api/2.0/data-rooms/{space_id}", payload)
    if "error" in resp or "error_code" in resp:
        raise RuntimeError(f"PATCH failed for {space_id}: {resp}")


def grant_sp(space_id: str) -> None:
    payload = {"access_control_list": [
        {"service_principal_name": APP_RUNTIME_SP, "permission_level": "CAN_RUN"}
    ]}
    resp = db_api("patch", f"/api/2.0/permissions/genie/{space_id}", payload)
    acl = resp.get("access_control_list", [])
    found = any(
        a.get("service_principal_name") == APP_RUNTIME_SP or
        APP_RUNTIME_SP in (a.get("display_name") or "")
        for a in acl
    )
    if not found:
        raise RuntimeError(f"App SP grant did not land on {space_id}. Resp: {resp}")


def configure_space(name: str, spec: dict, ids: dict[str, str]) -> None:
    space_id = ids.get(name)
    if not space_id:
        print(f"  → {name}: no id on file — creating new space")
        space_id = create_space(spec)
        ids[name] = space_id
        save_space_ids(ids)
        print(f"    ✓ created space {space_id}")
    else:
        print(f"  → {name}: updating existing space {space_id}")
    patch_space(space_id, spec)
    print(f"    ✓ patched ({len(spec['tables'])} tables, "
          f"{len(spec['sample_questions'])} sample questions)")
    grant_sp(space_id)
    print(f"    ✓ app SP CAN_RUN granted")


INSTRUCTION_FILES = {
    "wide":      "docs/genie-space-instructions.md",
    "market":    "docs/genie-instructions-market.md",
    "liquidity": "docs/genie-instructions-liquidity.md",
    "capital":   "docs/genie-instructions-capital.md",
    "oprisk":    "docs/genie-instructions-oprisk.md",
}


def print_paste_urls(ids: dict[str, str]) -> None:
    host = os.environ.get(
        "DATABRICKS_HOST",
        "fevm-serverless-stable-suresh.cloud.databricks.com"
    )
    if not host.startswith("http"):
        host = f"https://{host}"

    print()
    print("=" * 78)
    print("  General Instructions — one-time manual paste per space")
    print("=" * 78)
    print("  For each space, paste the matching file into Settings → Instructions.")
    print()
    for name in SPACES:
        sid = ids.get(name)
        src = INSTRUCTION_FILES.get(name, "?")
        if sid:
            print(f"  {name:10}  {host}/genie/rooms/{sid}")
            print(f"  {'':10}  ← paste: {src}")
            print()
    print("=" * 78)


def main() -> None:
    print("Configuring 5 Genie spaces for Global Risk Cockpit")
    print(f"Profile: {PROFILE}  ·  Warehouse: {WAREHOUSE_ID}")
    print()

    ids = load_space_ids()

    # Pre-seed Wide with its existing id so we don't double-create it.
    if "wide" not in ids:
        ids["wide"] = "01f138c1028b17b2bd4291fab85f7580"
        save_space_ids(ids)

    for name, spec in SPACES.items():
        configure_space(name, spec, ids)
        print()

    print_paste_urls(ids)
    print()
    print(f"Space IDs persisted to {SPACES_JSON.relative_to(Path.cwd())}")
    print("Done.")


if __name__ == "__main__":
    main()
