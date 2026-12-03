"""
NextGen Life Insurance Co. — Financial Close Control Center
Databricks App · Q1 2026 Demo
"""

import logging
import os
import json
import time
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as st_components
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState
from databricks.sdk.service import jobs as jobs_svc
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole
from openai import OpenAI

# ── Config (env-driven; provisioned by setup job Step 4b) ───────────────────
# Run `bundle run environment_setup` to populate these via SDK.
# The app fails fast if required vars are missing — no silent fallbacks.

def _require_env(name: str) -> str:
    """Return env var value or raise with actionable error."""
    val = os.environ.get(name, "").strip()
    if not val:
        raise RuntimeError(
            f"Missing required env var: {name}. "
            f"Run the '[target] NextGen Life — Environment Setup' job "
            f"(bundle run environment_setup) to provision all app config."
        )
    return val

def _optional_env(name: str, default: str = "") -> str:
    """Return env var or a safe default for non-critical config."""
    return os.environ.get(name, "").strip() or default

# Required — app cannot start without these
CATALOG      = _require_env("DATABRICKS_CATALOG")
SCHEMA       = _require_env("DATABRICKS_SCHEMA")
FULL_SCHEMA  = f"`{CATALOG}`.{SCHEMA}"
WAREHOUSE_ID = _require_env("DATABRICKS_WAREHOUSE_ID")
WORKSPACE_HOST = _require_env("DATABRICKS_HOST")

# Optional — features degrade gracefully if missing
MODEL             = _optional_env("DATABRICKS_MODEL", "databricks-claude-sonnet-4-6")
DASHBOARD_ID      = _optional_env("DATABRICKS_DASHBOARD_ID")
GENIE_SPACE_ID    = _optional_env("DATABRICKS_GENIE_SPACE_ID")
PIPELINE_ID       = _optional_env("DATABRICKS_PIPELINE_ID")
JOB_EXCEPTION     = int(_optional_env("DATABRICKS_JOB_EXCEPTION", "0"))
JOB_LDTI          = int(_optional_env("DATABRICKS_JOB_LDTI", "0"))
JOB_ORCHESTRATOR  = int(_optional_env("DATABRICKS_JOB_ORCHESTRATOR", "0"))
JOB_SYNTH_DATA    = int(_optional_env("DATABRICKS_JOB_SYNTH_DATA", "0"))

# Databricks brand colours
DB_RED   = "#FF3621"
DB_DARK  = "#1B2133"
DB_GREEN = "#00A972"
DB_AMBER = "#FF9E1B"
DB_GRAY  = "#6E6E6E"

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="NextGen Life — Close Control Center",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.getenv("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        Tracker.setup_streamlit_tracker("fins-nextgen-insurance-close-center")
        # One view per session (not one per rerun, which every widget click causes).
        if "dbdemos_tracker" in st.session_state and not st.session_state.get("tracked_page_home"):
            Tracker.track_streamlit_event("/")
            st.session_state.tracked_page_home = True
except Exception as e:
    logging.warning("dbdemos tracker not enabled: %s", e)

# ── Global CSS ────────────────────────────────────────────────────────────────
st.markdown(f"""
<style>
  @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600;700&display=swap');

  html, body, [class*="css"] {{
    font-family: 'DM Sans', 'Inter', sans-serif !important;
  }}

  /* Header */
  .ngl-header {{
    display: flex; align-items: center; justify-content: space-between;
    background: {DB_DARK}; padding: 16px 28px;
    border-bottom: 3px solid {DB_RED}; border-radius: 8px; margin-bottom: 24px;
  }}
  .ngl-header img {{ height: 28px; }}
  .ngl-header .title {{ color: #fff; font-size: 20px; font-weight: 700; margin-left: 16px; }}
  .ngl-header .tagline {{ color: #C4C4C4; font-size: 12px; font-style: italic; }}
  .ngl-header .badge {{
    background: {DB_RED}; color: #fff; font-size: 11px; font-weight: 600;
    text-transform: uppercase; letter-spacing: .08em; padding: 5px 14px; border-radius: 4px;
  }}

  /* KPI tiles */
  .kpi-row {{ display: flex; gap: 16px; margin-bottom: 24px; flex-wrap: wrap; }}
  .kpi-tile {{
    flex: 1; min-width: 160px;
    background: {DB_DARK}; border-radius: 8px; padding: 20px 16px;
    border-top: 3px solid {DB_RED}; text-align: center;
  }}
  .kpi-tile.green {{ border-top-color: {DB_GREEN}; }}
  .kpi-tile.amber {{ border-top-color: {DB_AMBER}; }}
  .kpi-value {{ color: #fff; font-size: 36px; font-weight: 700; line-height: 1; }}
  .kpi-label {{ color: #C4C4C4; font-size: 11px; text-transform: uppercase; letter-spacing: .07em; margin-top: 6px; }}

  /* Section heading */
  .section-head {{
    background: {DB_DARK}; color: #fff; padding: 8px 16px;
    border-left: 4px solid {DB_RED}; border-radius: 0 4px 4px 0;
    font-size: 14px; font-weight: 600; margin: 20px 0 10px;
  }}

  /* Status pills */
  .pill-green  {{ background:{DB_GREEN}; color:#fff; padding:3px 10px; border-radius:12px; font-size:12px; font-weight:600; display:inline-block; }}
  .pill-amber  {{ background:{DB_AMBER}; color:#fff; padding:3px 10px; border-radius:12px; font-size:12px; font-weight:600; display:inline-block; }}
  .pill-red    {{ background:{DB_RED};   color:#fff; padding:3px 10px; border-radius:12px; font-size:12px; font-weight:600; display:inline-block; }}
  .pill-gray   {{ background:#555;       color:#fff; padding:3px 10px; border-radius:12px; font-size:12px; font-weight:600; display:inline-block; }}

  /* Agent output */
  .agent-box {{
    background: #0e1117; border: 1px solid #333; border-radius: 8px;
    padding: 20px; font-family: 'DM Sans', monospace; font-size: 13px;
    color: #e0e0e0; white-space: pre-wrap; max-height: 500px; overflow-y: auto;
  }}
  .tool-call {{
    background: #1a2035; border-left: 3px solid {DB_AMBER};
    padding: 8px 12px; margin: 6px 0; border-radius: 0 4px 4px 0; font-size: 12px; color: #FFD580;
  }}

  /* Streamlit overrides */
  .stButton > button {{
    background: {DB_RED} !important; color: white !important;
    border: none !important; border-radius: 4px !important;
    font-weight: 600 !important; font-family: 'DM Sans', sans-serif !important;
  }}
  .stButton > button:hover {{ background: #e02d1a !important; }}
  div[data-testid="stSidebarNav"] {{ display: none; }}
  section[data-testid="stSidebar"] {{ display: none; }}
  button[data-testid="collapsedControl"] {{ display: none; }}
</style>
""", unsafe_allow_html=True)


# Databricks logo — real brand asset embedded as data URI
DB_LOGO_URI = "data:image/svg+xml;base64,PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz4KPCEtLSBHZW5lcmF0b3I6IEFkb2JlIElsbHVzdHJhdG9yIDI0LjAuMiwgU1ZHIEV4cG9ydCBQbHVnLUluIC4gU1ZHIFZlcnNpb246IDYuMDAgQnVpbGQgMCkgIC0tPgo8c3ZnIHZlcnNpb249IjEuMSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIiB4bWxuczp4bGluaz0iaHR0cDovL3d3dy53My5vcmcvMTk5OS94bGluayIgeD0iMHB4IiB5PSIwcHgiCgkgdmlld0JveD0iMCAwIDcxMi44IDExMyIgc3R5bGU9ImVuYWJsZS1iYWNrZ3JvdW5kOm5ldyAwIDAgNzEyLjggMTEzOyIgeG1sOnNwYWNlPSJwcmVzZXJ2ZSI+CjxzdHlsZT4uc3QwLC5zdDMsLnN0NntmaWxsOiNmZmZmZmY7fTwvc3R5bGU+Cgo8ZyBpZD0iU21hbGxfU2NhbGVfTG9jay11cCI+Cgk8Zz4KCQk8Zz4KCQkJPGc+CgkJCQk8Zz4KCQkJCQk8Zz4KCQkJCQkJPGc+CgkJCQkJCQk8Zz4KCQkJCQkJCQkKCQkJCQkJCTwvZz4KCQkJCQkJPC9nPgoJCQkJCTwvZz4KCQkJCTwvZz4KCQkJPC9nPgoJCTwvZz4KCTwvZz4KPC9nPgo8ZyBpZD0iUHJpbWFyeV9Mb2dvX0xvY2stdXAiPgoJPHBhdGggY2xhc3M9InN0MCIgZD0iTTE4OC4zLDk2LjJ2LTYuN2MwLTAuNS0wLjMtMC45LTAuOC0xLjFjLTAuNS0wLjItMSwwLTEuMywwLjRjLTQuOCw1LjctMTIuMSw5LTIwLDljLTguMywwLTE2LTMuMy0yMS43LTkuNAoJCWMtNS43LTYuMS04LjgtMTQuNC04LjgtMjMuNGMwLTE4LjQsMTMuNC0zMi44LDMwLjUtMzIuOGM4LDAsMTUuMywzLjEsMjAsOC42YzAuMywwLjQsMC44LDAuNSwxLjMsMC4zYzAuNS0wLjIsMC44LTAuNiwwLjgtMS4xVjYuNAoJCWgxMy44djg5LjhIMTg4LjN6IE0xODksNjVjMC0xMS40LTguNi0yMC4zLTE5LjYtMjAuM2MtMTEsMC0xOS42LDguOS0xOS42LDIwLjNzOC42LDIwLjMsMTkuNiwyMC4zQzE4MC4zLDg1LjMsMTg5LDc2LjMsMTg5LDY1egoJCSBNMjYyLjMsOTYuMnYtNi44YzAtMC41LTAuMy0wLjktMC44LTEuMWMtMC41LTAuMi0xLDAtMS4zLDAuNGMtNC44LDUuOC0xMi4xLDkuMS0yMCw5LjFjLTE3LjEsMC0zMC41LTE0LjQtMzAuNS0zMi44CgkJczEzLjQtMzIuOCwzMC41LTMyLjhjOC4zLDAsMTUuNCwzLjEsMjAsOC42YzAuMywwLjQsMC44LDAuNSwxLjMsMC40YzAuNS0wLjIsMC44LTAuNiwwLjgtMS4xdi02LjNIMjc2djYyLjZIMjYyLjN6IE0yNjMsNjUKCQljMC0xMS40LTguNi0yMC4zLTE5LjYtMjAuM2MtMTEsMC0xOS42LDguOS0xOS42LDIwLjNzOC42LDIwLjMsMTkuNiwyMC4zQzI1NC4zLDg1LjMsMjYzLDc2LjMsMjYzLDY1eiBNMzc5LjYsOTYuMnYtNi44CgkJYzAtMC41LTAuMy0wLjktMC44LTEuMWMtMC41LTAuMi0xLDAtMS4zLDAuNGMtNC44LDUuOC0xMi4xLDkuMS0yMCw5LjFDMzQwLjMsOTcuOCwzMjcsODMuNCwzMjcsNjVzMTMuNC0zMi44LDMwLjUtMzIuOAoJCWM4LjMsMCwxNS40LDMuMSwyMCw4LjZjMC4zLDAuNCwwLjgsMC41LDEuMywwLjRjMC41LTAuMiwwLjgtMC42LDAuOC0xLjF2LTYuM2gxMy43djYyLjZIMzc5LjZ6IE0zODAuMiw2NQoJCWMwLTExLjQtOC42LTIwLjMtMTkuNi0yMC4zcy0xOS42LDguOS0xOS42LDIwLjNzOC42LDIwLjMsMTkuNiwyMC4zUzM4MC4yLDc2LjMsMzgwLjIsNjV6IE00MTcuNiw4OS45djYuM2gtMTMuOGwwLTg5LjhoMTMuOGwwLDM0CgkJYzAsMC41LDAuMywwLjksMC44LDEuMWMwLjUsMC4yLDEsMCwxLjMtMC40YzQuOC01LjcsMTIuMS05LDIwLTljOC4zLDAsMTYsMy4zLDIxLjcsOS40YzUuNyw2LjEsOC44LDE0LjQsOC44LDIzLjQKCQljMCwxOC40LTEzLjQsMzIuOC0zMC41LDMyLjhjLTgsMC0xNS4zLTMuMS0yMC04LjZjLTAuMi0wLjMtMC42LTAuNC0wLjktMC40Yy0wLjEsMC0wLjMsMC0wLjQsMC4xQzQxNy45LDg5LDQxNy42LDg5LjQsNDE3LjYsODkuOXoKCQkgTTQzNi42LDg1LjNjMTEsMCwxOS42LTguOSwxOS42LTIwLjNzLTguNi0yMC4zLTE5LjYtMjAuM1M0MTcsNTMuNiw0MTcsNjVTNDI1LjYsODUuMyw0MzYuNiw4NS4zeiBNNTEwLjEsNDYuNQoJCWMxLjMsMCwyLjUsMC4xLDMuMywwLjNWMzIuNmMtMC41LTAuMS0xLjQtMC4yLTIuMy0wLjJjLTcuMiwwLTEzLjgsMy43LTE3LjMsOS42Yy0wLjMsMC41LTAuOCwwLjctMS4zLDAuNQoJCWMtMC41LTAuMS0wLjktMC42LTAuOS0xLjF2LTcuN2gtMTMuN3Y2Mi42aDEzLjhWNjguN0M0OTEuNyw1NSw0OTguNyw0Ni41LDUxMC4xLDQ2LjV6IE01MjIuMSwzMy43djYyLjZoMTRWMzMuN0g1MjIuMXogTTUyOC45LDYuNQoJCWMtNC43LDAtOC41LDMuOC04LjUsOC41YzAsNC43LDMuOCw4LjUsOC41LDguNXM4LjUtMy44LDguNS04LjVDNTM3LjQsMTAuMyw1MzMuNiw2LjUsNTI4LjksNi41eiBNNTc3LjEsMzIuMQoJCUM1NTcuOSwzMi4xLDU0NCw0NS45LDU0NCw2NWMwLDkuMywzLjMsMTcuNiw5LjIsMjMuNmM2LDYsMTQuNCw5LjMsMjMuOCw5LjNjNy44LDAsMTMuOC0xLjUsMjUuMi05LjlsLTcuOS04LjMKCQljLTUuNiwzLjctMTAuOCw1LjUtMTUuOSw1LjVjLTExLjYsMC0yMC4zLTguNy0yMC4zLTIwLjJzOC43LTIwLjIsMjAuMy0yMC4yYzUuNSwwLDEwLjYsMS44LDE1LjcsNS41bDguOC04LjMKCQlDNTkyLjYsMzMuMiw1ODMuMywzMi4xLDU3Ny4xLDMyLjF6IE02MjcuMyw2OC42TDYyNy4zLDY4LjZMNjI3LjMsNjguNkw2MjcuMyw2OC42eiBNNjI2LjUsNjguN2MwLjItMC4yLDAuNS0wLjMsMC44LTAuM2wwLjEsMAoJCWMwLjMsMCwwLjYsMC4yLDAuOSwwLjRsMjIuMSwyNy40bDE3LDBsLTI4LjYtMzQuNmMtMC40LTAuNS0wLjQtMS4yLDAuMS0xLjZsMjYuMy0yNi4zaC0xNi45bC0yMi43LDIyLjhjLTAuMywwLjMtMC44LDAuNC0xLjMsMC4zCgkJYy0wLjQtMC4yLTAuNy0wLjYtMC43LTEuMWwwLTQ5LjJoLTEzLjlsMCw4OS44aDEzLjhWNzEuOWMwLTAuMywwLjEtMC43LDAuNC0wLjlMNjI2LjUsNjguN3ogTTY4OS45LDk3LjhjMTEuMywwLDIyLjgtNi45LDIyLjgtMjAKCQljMC04LjYtNS40LTE0LjUtMTYuNC0xOC4xbC03LjUtMi41Yy01LjEtMS43LTcuNS00LjEtNy41LTcuNGMwLTMuOCwzLjQtNi40LDguMi02LjRjNC42LDAsOC43LDMsMTEuMyw4LjJsMTEuMS02CgkJYy00LjEtOC40LTEyLjYtMTMuNi0yMi40LTEzLjZjLTEyLjQsMC0yMS40LDgtMjEuNCwxOC45YzAsOC43LDUuMiwxNC41LDE1LjksMTcuOWw3LjcsMi41YzUuNCwxLjcsNy43LDMuOSw3LjcsNy40CgkJYzAsNS4zLTQuOSw3LjItOS4xLDcuMmMtNS42LDAtMTAuNi0zLjYtMTMtOS41TDY2Niw4Mi40QzY2OS43LDkxLjksNjc4LjgsOTcuOCw2ODkuOSw5Ny44eiBNNjk2LjYsNTkuMkw2OTYuNiw1OS4yTDY5Ni42LDU5LjIKCQlMNjk2LjYsNTkuMnogTTMxNC40LDk3LjJjNC40LDAsOC4zLTAuNCwxMC41LTAuN2wwLTEyYy0xLjgsMC4yLTUsMC40LTYuOSwwLjRjLTUuNiwwLTkuOS0xLTkuOS0xMy4xVjQ2LjFjMC0wLjcsMC41LTEuMiwxLjItMS4yCgkJaDEzLjVsMC0xMS4zbC0xMy41LDBjLTAuNywwLTEuMi0wLjUtMS4yLTEuMlYxNC40bC0xMy44LDBsMCwxOC4xYzAsMC43LTAuNSwxLjItMS4yLDEuMmgtOS42bDAsMTEuM2w5LjYsMGMwLjcsMCwxLjIsMC41LDEuMiwxLjIKCQl2MjkuMUMyOTQuMyw5Ny4yLDMwOC45LDk3LjIsMzE0LjQsOTcuMnogTTk4LjksNDYuNkw1Mi4zLDcyLjlMMi40LDQ0LjhMMCw0Ni4xbDAsMjAuNGw1Mi4zLDI5LjRsNDYuNy0yNi4zbDAsMTAuOGwtNDYuNywyNi4zCgkJTDIuNCw3OC43TDAsODBsMCwzLjVsNTIuMywyOS40bDUyLjMtMjkuNGwwLTIwLjRsLTIuNC0xLjNMNTIuMyw4OS44TDUuNiw2My42bDAtMTAuOEw1Mi4zLDc5bDUyLjMtMjkuNGwwLTIwLjFsLTIuNi0xLjVMNTIuMyw1NS45CgkJTDgsMzEuMUw1Mi4zLDYuMmwzNi40LDIwLjVsMy4yLTEuOGwwLTIuNUw1Mi4zLDAuMUwwLDI5LjVsMCwzLjJsNTIuMywyOS40bDQ2LjctMjYuM0w5OC45LDQ2LjZ6Ii8+CjwvZz4KCjwvc3ZnPgo="


# ── Branded header ─────────────────────────────────────────────────────────
def render_header(subtitle: str = "Financial Close Control Center · Q1 2026"):
    st.markdown(f"""
    <div class="ngl-header">
      <div style="display:flex;align-items:center;gap:16px">
        <div>
          <div class="title">NextGen Life Insurance Co.</div>
          <div class="tagline">Protecting futures, powered by data</div>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:16px">
        <div class="badge">{subtitle}</div>
        <div style="width:1px;height:28px;background:rgba(255,255,255,0.2)"></div>
        <div style="display:flex;align-items:center;gap:10px">
          <span style="color:rgba(255,255,255,0.55);font-size:11px;font-weight:500;letter-spacing:0.06em;text-transform:uppercase">Powered by</span>
          <img src="{DB_LOGO_URI}" style="height:22px"/>
        </div>
      </div>
    </div>
    """, unsafe_allow_html=True)


# ── Databricks SDK client ─────────────────────────────────────────────────
@st.cache_resource
def get_client():
    return WorkspaceClient()


def get_bearer_token(w) -> str:
    """Get a Bearer token that works for PAT (local) and OAuth (Databricks Apps)."""
    if w.config.token:
        return w.config.token
    # OAuth context (Databricks Apps): extract from the header factory
    try:
        headers = {}
        w.config.authenticate(headers)
        auth = headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            return auth[7:]
    except Exception:
        pass
    return ""


# ── SQL query helper ─────────────────────────────────────────────────────
def run_query(sql: str, timeout: str = "50s") -> pd.DataFrame:
    w = get_client()
    resp = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID,
        statement=sql,
        wait_timeout=timeout,
    )
    if resp.status.state != StatementState.SUCCEEDED:
        st.error(f"Query failed: {resp.status.error}")
        return pd.DataFrame()
    cols = [c.name for c in resp.manifest.schema.columns]
    rows = resp.result.data_array or []
    return pd.DataFrame(rows, columns=cols)


# ── Cache data (5 min TTL) ────────────────────────────────────────────────
@st.cache_data(ttl=300)
def load_close_summary():
    return run_query(f"""
        SELECT current_close_day, target_close_days, legacy_close_days,
               projected_close_day, days_saved, total_break_count,
               auto_resolved_count, human_review_count,
               ROUND(total_break_amount,0) AS total_break_amount,
               ai_resolution_rate_pct,
               CASE WHEN on_track THEN 'ON TRACK' ELSE 'AT RISK' END AS close_status
        FROM {FULL_SCHEMA}.gold_close_summary
        ORDER BY as_of_ts DESC LIMIT 1
    """)

@st.cache_data(ttl=300)
def load_workstreams():
    return run_query(f"""
        SELECT workstream, status, day_target, day_actual,
               day_actual - day_target AS variance,
               COALESCE(blocker, '—') AS blocker
        FROM {FULL_SCHEMA}.close_status
        ORDER BY day_target
    """)

@st.cache_data(ttl=300)
def load_recon_breaks():
    return run_query(f"""
        SELECT break_id, break_type, source_reference, item_reference,
               ROUND(amount,2) AS amount, status, identified_date,
               root_cause_draft
        FROM {FULL_SCHEMA}.recon_breaks
        ORDER BY amount DESC
    """)

@st.cache_data(ttl=300)
def load_csm_waterfall():
    df = run_query(f"""
        SELECT product_type, opening_csm, new_business, csm_release,
               experience_adj, assumption_changes, oci_adjustment,
               closing_csm, cohort_count
        FROM {FULL_SCHEMA}.gold_csm_waterfall
        ORDER BY closing_csm DESC
    """)
    if df.empty:
        return df
    csm_cols = ["opening_csm","new_business","csm_release",
                "experience_adj","assumption_changes","oci_adjustment","closing_csm"]
    for col in csm_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce") / 1e6
    df["cohort_count"] = pd.to_numeric(df["cohort_count"], errors="coerce")
    return df

@st.cache_data(ttl=300)
def load_treaty_variance():
    df = run_query(f"""
        SELECT ceded_treaty_id AS treaty,
               total_ceded, total_settled, net_variance,
               break_count, variance_pct
        FROM {FULL_SCHEMA}.gold_reinsurance_variance_by_treaty
        WHERE ceded_treaty_id IS NOT NULL
        ORDER BY ABS(net_variance) DESC
    """)
    if df.empty:
        return df
    for col in ["total_ceded","total_settled","net_variance"]:
        df[col] = pd.to_numeric(df[col], errors="coerce") / 1e6
    df = df.rename(columns={"total_ceded":"ceded_m","total_settled":"settled_m","net_variance":"variance_m"})
    df["variance_pct"] = pd.to_numeric(df["variance_pct"], errors="coerce")
    return df


# ── Number formatting helpers ─────────────────────────────────────────────
def fmt_m(val) -> str:
    """Format a raw-dollar value as $X.XXM"""
    try:
        return f"${float(val)/1e6:,.2f}M"
    except (TypeError, ValueError):
        return str(val)

def fmt_pct(val) -> str:
    try:
        return f"{round(float(val), 2)}%"
    except (TypeError, ValueError):
        return str(val)


# ── Status helpers ────────────────────────────────────────────────────────
def status_pill(status: str) -> str:
    mapping = {
        "COMPLETE":    ("pill-green", "✓ Complete"),
        "IN_PROGRESS": ("pill-amber", "⟳ In Progress"),
        "AT_RISK":     ("pill-red",   "⚠ At Risk"),
        "NOT_STARTED": ("pill-gray",  "· Not Started"),
        "OPEN":        ("pill-red",   "Open"),
        "AUTO_RESOLVED":("pill-green","AI Resolved"),
    }
    cls, label = mapping.get(status, ("pill-gray", status))
    return f'<span class="{cls}">{label}</span>'


# ── Trigger job helper ────────────────────────────────────────────────────
def trigger_job(job_id: int, label: str):
    w = get_client()
    try:
        run = w.jobs.run_now(job_id=job_id)
        st.success(f"✓ {label} triggered — run #{run.run_id}")
    except Exception as e:
        st.error(f"Failed to trigger {label}: {e}")


def trigger_pipeline(pipeline_id: str):
    w = get_client()
    try:
        resp = w.pipelines.start_update(pipeline_id=pipeline_id)
        st.success(f"✓ SDP pipeline triggered — update {resp.update_id[:8]}…")
    except Exception as e:
        st.error(f"Failed to trigger pipeline: {e}")


# ── Exception Agent ───────────────────────────────────────────────────────
TREATY_MASTER = {
    "NGL-QS-001": {"reinsurer":"Hannover Re", "type":"Quota Share 30%", "lob":"TERM20, TERM30, WL"},
    "NGL-XL-002": {"reinsurer":"Munich Re",   "type":"Excess of Loss $2M xs $2M", "lob":"TERM20, TERM30, WL, UL"},
    "NGL-QS-003": {"reinsurer":"Swiss Re",    "type":"Quota Share 25%", "lob":"UL, VGUL"},
    "NGL-CAT-004":{"reinsurer":"Everest Re",  "type":"Catastrophe", "lob":"All"},
    "NGL-QS-005": {"reinsurer":"RGA",         "type":"Quota Share 20%", "lob":"LTCI"},
}

SYSTEM_PROMPT = """You are the NextGen Life Insurance Co. Reinsurance Reconciliation Agent.
You help the Controller and CFO investigate financial close reconciliation breaks.
When given a break ID, analyse the data provided and:
1. Explain the root cause clearly
2. Recommend specific resolution steps
3. Draft the journal entry adjustment needed
Be concise, precise, and use formal financial language. Format with clear sections."""

def run_agent(break_id: str, breaks_df: pd.DataFrame) -> tuple[list[str], str]:
    """Run a lightweight agent against the break data. Returns (tool_log, response)."""
    tool_log = []

    # Tool 1: fetch break
    row = breaks_df[breaks_df["break_id"] == break_id]
    if row.empty:
        return [], f"Break {break_id} not found."
    break_data = row.iloc[0].to_dict()
    tool_log.append(f"query_recon_breaks(break_id='{break_id}')\n→ {json.dumps({k:v for k,v in break_data.items() if k!='root_cause_draft'}, indent=2)}")

    # Tool 2: lookup treaty
    treaty_id = break_data.get("source_reference","")
    treaty_info = TREATY_MASTER.get(treaty_id, {})
    if treaty_info:
        tool_log.append(f"lookup_treaty_detail(treaty_id='{treaty_id}')\n→ {json.dumps(treaty_info, indent=2)}")

    # Tool 3: cross-ref bordereaux (query live)
    item_ref = break_data.get("item_reference","")
    brd_df = run_query(f"""
        SELECT b.treaty_id, b.settled_amount, b.settlement_date, b.period, b.status
        FROM {FULL_SCHEMA}.reinsurer_bordereaux b
        WHERE b.claim_id = '{item_ref}'
    """)
    if not brd_df.empty:
        tool_log.append(f"cross_ref_bordereaux(claim_id='{item_ref}')\n→ {brd_df.to_dict('records')}")

    # Call Claude via Databricks SDK (works with PAT and OAuth/Apps auth)
    w = get_client()

    user_msg = f"""Investigate break {break_id}:
Break data: {json.dumps(break_data, default=str, indent=2)}
Treaty master: {json.dumps(treaty_info, default=str)}
Bordereaux cross-ref: {brd_df.to_dict('records') if not brd_df.empty else 'Not found'}

Provide root cause, resolution steps, and journal entry."""

    response = w.serving_endpoints.query(
        name=MODEL,
        messages=[
            ChatMessage(role=ChatMessageRole.SYSTEM, content=SYSTEM_PROMPT),
            ChatMessage(role=ChatMessageRole.USER,   content=user_msg),
        ],
        max_tokens=1200,
    )
    return tool_log, response.choices[0].message.content


# ═══════════════════════════════════════════════════════════════════════════
# PERSONA DEFINITIONS
# ═══════════════════════════════════════════════════════════════════════════
PERSONAS = {
    "cfo": {
        "title": "CFO",
        "subtitle": "Chief Financial Officer",
        "icon": "👔",
        "description": "Close progress, break exposure, and plain-English answers — ready before your board call.",
        "color": DB_RED,
        "pages": ["🏠  Close Dashboard", "💬  CFO Genie"],
    },
    "controller": {
        "title": "Controller",
        "subtitle": "VP of Finance / Controller",
        "icon": "📋",
        "description": "Own the close end-to-end — monitor workstreams, investigate breaks, trigger pipelines.",
        "color": DB_AMBER,
        "pages": ["🏠  Close Dashboard", "🔍  Exception Agent", "⚙️  Pipeline Controls"],
    },
    "analyst": {
        "title": "Reinsurance Analyst",
        "subtitle": "Senior Accountant",
        "icon": "🔍",
        "description": "Investigate reconciliation breaks with AI-assisted root cause and draft journal entries.",
        "color": "#8B5CF6",
        "pages": ["🔍  Exception Agent"],
    },
    "actuary": {
        "title": "Chief Actuary",
        "subtitle": "Actuarial Team",
        "icon": "📐",
        "description": "Review the ASC 944 CSM roll-forward and validate cohort-level assumption changes.",
        "color": "#06B6D4",
        "pages": ["📊  LDTI / CSM"],
    },
    "engineering": {
        "title": "Finance Engineering",
        "subtitle": "Data & Finance Engineering",
        "icon": "⚙️",
        "description": "Monitor pipelines, trigger runs, and inspect exception agent batch results.",
        "color": DB_GREEN,
        "pages": ["⚙️  Pipeline Controls", "🔍  Exception Agent"],
    },
    "cfo_v2": {
        "title": "CFO  ✦ V2",
        "subtitle": "Chief Financial Officer · Embedded View",
        "icon": "📊",
        "description": "Embedded AI/BI close dashboard with native Genie room for plain-English Q&A.",
        "color": DB_RED,
        "pages": ["📊  Close Dashboard", "💬  CFO Genie"],
    },
}


def render_landing():
    render_header("Q1 2026 · Financial Close Platform")

    st.markdown(f"""
    <div style="text-align:center;padding:28px 0 36px">
      <div style="color:#fff;font-size:24px;font-weight:700;margin-bottom:10px">
        Who are you today?
      </div>
      <div style="color:#888;font-size:14px;max-width:520px;margin:0 auto">
        Select your role. You'll see a view tailored to what matters most for your part of the close.
      </div>
    </div>
    """, unsafe_allow_html=True)

    row1 = st.columns(3)
    pad_l, col4, col5, pad_r = st.columns([0.5, 1, 1, 0.5])
    row2 = [col4, col5]

    for col, (key, p) in zip([*row1, *row2], PERSONAS.items()):
        with col:
            st.markdown(f"""
            <div style="background:#1B2133;border-radius:10px;padding:24px 20px 16px;
                        border-top:3px solid {p['color']};text-align:center;margin-bottom:4px;
                        min-height:160px">
              <div style="font-size:32px;margin-bottom:10px">{p['icon']}</div>
              <div style="color:#fff;font-size:15px;font-weight:700;margin-bottom:4px">{p['title']}</div>
              <div style="color:#888;font-size:11px;margin-bottom:10px">{p['subtitle']}</div>
              <div style="color:#C4C4C4;font-size:12px;line-height:1.5">{p['description']}</div>
            </div>
            """, unsafe_allow_html=True)
            if st.button(f"Enter as {p['title']}", key=f"persona_{key}", use_container_width=True):
                st.session_state["persona"] = key
                st.session_state["persona_page"] = p["pages"][0]
                st.rerun()


# ═══════════════════════════════════════════════════════════════════════════
# ROUTING — landing vs. persona view
# ═══════════════════════════════════════════════════════════════════════════
if "persona" not in st.session_state:
    st.session_state["persona"] = None

if st.session_state["persona"] is None:
    render_landing()
    st.stop()

# ── Persona identity (inline, no sidebar) ──────────────────────────────────
persona_key = st.session_state["persona"]
p = PERSONAS[persona_key]

# ── Header ──────────────────────────────────────────────────────────────────
render_header(p["subtitle"])

# ── Persona bar (role identity + controls) ──────────────────────────────────
_pb_left, _pb_right = st.columns([1, 1])
with _pb_left:
    st.markdown(f"""
    <div style="background:{DB_DARK};padding:10px 16px;border-radius:6px;
                border-left:4px solid {p['color']};display:inline-flex;align-items:center;gap:10px">
      <span style="font-size:20px">{p['icon']}</span>
      <div>
        <div style="color:{p['color']};font-size:10px;font-weight:700;text-transform:uppercase;
                    letter-spacing:.08em">{p['subtitle']}</div>
        <div style="color:#fff;font-size:13px;font-weight:600">{p['title']}</div>
      </div>
    </div>
    """, unsafe_allow_html=True)
with _pb_right:
    _ctrl_l, _ctrl_r = st.columns(2)
    with _ctrl_l:
        if st.button("← Change Role", use_container_width=True):
            st.session_state["persona"] = None
            st.cache_data.clear()
            st.rerun()
    with _ctrl_r:
        if st.button("⟳  Refresh Data", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

_tabs = st.tabs(p["pages"])
_tab_map = {name: tab for name, tab in zip(p["pages"], _tabs)}


# ═══════════════════════════════════════════════════════════════════════════
# PAGE 1 — CLOSE DASHBOARD
# ═══════════════════════════════════════════════════════════════════════════
_dash_tab = next((t for n, t in _tab_map.items() if "Close Dashboard" in n or "Control Center" in n), None) if persona_key != "cfo_v2" else None
if _dash_tab is not None:
 with _dash_tab:

    dashboard_url = f"{WORKSPACE_HOST}/dashboardsv3/{DASHBOARD_ID}/published"

    # Load data
    summary = load_close_summary()
    ws_df   = load_workstreams()
    brk_df  = load_recon_breaks()

    if summary.empty:
        st.warning("No data found. Run the synthetic data notebook first.")
        st.stop()

    s = summary.iloc[0]

    # ── AI/BI dashboard launch button ──────────────────────────────────────
    on_track = str(s.get("close_status","")).upper() == "ON TRACK"
    status_color = DB_GREEN if on_track else DB_AMBER
    status_label = "ON TRACK" if on_track else "AT RISK"

    st.markdown(f"""
    <div style="display:flex;align-items:center;justify-content:space-between;
                background:{DB_DARK};border-radius:8px;padding:14px 20px;
                border:1px solid #333;margin-bottom:20px">
      <div style="display:flex;align-items:center;gap:16px">
        <div style="background:{status_color};color:#fff;font-size:12px;font-weight:700;
                    padding:5px 14px;border-radius:4px;text-transform:uppercase;letter-spacing:.07em">
          {status_label}
        </div>
        <div style="color:#fff;font-size:15px;font-weight:600">
          Day {int(s['current_close_day'])} of {int(s['target_close_days'])} &nbsp;·&nbsp;
          <span style="color:#C4C4C4;font-weight:400">Q1 2026 Close</span>
        </div>
      </div>
      <a href="{dashboard_url}" target="_blank"
         style="background:{DB_RED};color:#fff;text-decoration:none;font-size:13px;
                font-weight:600;padding:8px 20px;border-radius:4px;white-space:nowrap">
        Open AI/BI Dashboard ↗
      </a>
    </div>
    """, unsafe_allow_html=True)

    # ── KPI tiles ──────────────────────────────────────────────────────────
    kpi_color = "green" if on_track else "amber"

    st.markdown(f"""
    <div class="kpi-row">
      <div class="kpi-tile {kpi_color}">
        <div class="kpi-value">Day {int(s['current_close_day'])}</div>
        <div class="kpi-label">Current Close Day</div>
      </div>
      <div class="kpi-tile green">
        <div class="kpi-value">{int(s['target_close_days'])}</div>
        <div class="kpi-label">Target Days (was {int(s['legacy_close_days'])})</div>
      </div>
      <div class="kpi-tile">
        <div class="kpi-value">{fmt_m(s['total_break_amount'])}</div>
        <div class="kpi-label">Total Break Exposure</div>
      </div>
      <div class="kpi-tile amber">
        <div class="kpi-value">{int(s['human_review_count'])}</div>
        <div class="kpi-label">Breaks Needing Review</div>
      </div>
      <div class="kpi-tile green">
        <div class="kpi-value">{fmt_pct(s['ai_resolution_rate_pct'])}</div>
        <div class="kpi-label">AI Resolution Rate</div>
      </div>
      <div class="kpi-tile green">
        <div class="kpi-value">{int(s['days_saved'])}</div>
        <div class="kpi-label">Days Saved vs. Legacy</div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    # ── Two columns ────────────────────────────────────────────────────────
    col1, col2 = st.columns([3, 2])

    with col1:
        st.markdown('<div class="section-head">Workstream Health</div>', unsafe_allow_html=True)
        if not ws_df.empty:
            rows_html = ""
            for _, r in ws_df.iterrows():
                var   = int(r["variance"]) if r["variance"] else 0
                var_s = f"+{var}d" if var > 0 else (f"{var}d" if var < 0 else "on time")
                pill  = status_pill(r["status"])
                blocker_row = f'<tr><td colspan="4" style="padding:2px 12px 8px;color:#FF9E1B;font-size:11px">⚡ {r["blocker"]}</td></tr>' if r["blocker"] != "—" else ""
                rows_html += f"""
                <tr>
                  <td style="padding:10px 12px;font-weight:500">{r['workstream']}</td>
                  <td style="padding:10px 12px">{pill}</td>
                  <td style="padding:10px 12px;text-align:center">Day {r['day_target']}</td>
                  <td style="padding:10px 12px;text-align:center;color:{'#FF9E1B' if var > 0 else '#00A972'}">{var_s}</td>
                </tr>
                {blocker_row}"""
            st.html(f"""
            <table style="width:100%;border-collapse:collapse;font-size:13px">
              <thead>
                <tr style="background:#1B2133;color:#C4C4C4;font-size:11px;text-transform:uppercase;letter-spacing:.06em">
                  <th style="padding:8px 12px;text-align:left">Workstream</th>
                  <th style="padding:8px 12px;text-align:left">Status</th>
                  <th style="padding:8px 12px;text-align:center">Target Day</th>
                  <th style="padding:8px 12px;text-align:center">Variance</th>
                </tr>
              </thead>
              <tbody>{rows_html}</tbody>
            </table>
            """)

    with col2:
        st.markdown('<div class="section-head">Recon Breaks</div>', unsafe_allow_html=True)
        if not brk_df.empty:
            open_brk = brk_df[brk_df["status"] == "OPEN"]
            auto_brk = brk_df[brk_df["status"] == "AUTO_RESOLVED"]
            fig = go.Figure(go.Pie(
                labels=["AI Auto-Resolved", "Needs Human Review"],
                values=[len(auto_brk), len(open_brk)],
                hole=0.65,
                marker_colors=[DB_GREEN, DB_RED],
                textinfo="none",
            ))
            fig.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(t=10,b=10,l=10,r=10), height=180,
                showlegend=True,
                legend=dict(font=dict(color="#fff", size=11), bgcolor="rgba(0,0,0,0)"),
                annotations=[dict(
                    text=f"<b>{len(brk_df)}</b><br>breaks",
                    x=0.5, y=0.5, font_size=14, font_color="#fff", showarrow=False
                )]
            )
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

            for _, r in brk_df.iterrows():
                pill = status_pill(r["status"])
                amt  = fmt_m(r['amount'])
                st.markdown(f"""
                <div style="border-left:3px solid {'#FF3621' if r['status']=='OPEN' else '#00A972'};
                            padding:8px 12px;margin:6px 0;background:#1a1a2e;border-radius:0 4px 4px 0">
                  <div style="display:flex;justify-content:space-between;align-items:center">
                    <span style="font-weight:600;font-size:13px;color:#fff">{r['break_id']}</span>
                    <span style="color:#FF9E1B;font-size:13px;font-weight:600">{amt}</span>
                  </div>
                  <div style="font-size:11px;color:#888;margin-top:2px">{r['break_type'].replace('_',' ')} · {pill}</div>
                </div>
                """, unsafe_allow_html=True)

    # ── Close cycle gauges ─────────────────────────────────────────────────
    st.markdown('<div class="section-head">Close Cycle Progress</div>', unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    for col, label, current, total, color in [
        (c1, "Current Cycle (Databricks)", int(s['current_close_day']), int(s['target_close_days']), DB_GREEN),
        (c2, "Legacy Baseline", int(s['current_close_day']), int(s['legacy_close_days']), DB_AMBER),
        (c3, "Days Saved", int(s['days_saved']), int(s['legacy_close_days']), DB_RED),
    ]:
        with col:
            fig = go.Figure(go.Indicator(
                mode="gauge+number",
                value=current,
                number={"suffix": f" / {total}", "font": {"color": "#fff", "size": 28}},
                title={"text": label, "font": {"color": "#C4C4C4", "size": 12}},
                gauge={
                    "axis": {"range": [0, total], "tickcolor": "#555"},
                    "bar": {"color": color},
                    "bgcolor": "#1B2133",
                    "bordercolor": "#333",
                    "steps": [{"range": [0, total], "color": "#252D42"}],
                    "threshold": {"line": {"color": color, "width": 2}, "value": total},
                },
            ))
            fig.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", font_color="#fff",
                height=200, margin=dict(t=40, b=10, l=20, r=20)
            )
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


# ═══════════════════════════════════════════════════════════════════════════
# PAGE 2 — EXCEPTION AGENT
# ═══════════════════════════════════════════════════════════════════════════
_agent_tab = next((t for n, t in _tab_map.items() if "Exception Agent" in n), None)
if _agent_tab is not None:
 with _agent_tab:

    brk_df = load_recon_breaks()

    col_left, col_right = st.columns([1, 2])

    with col_left:
        st.markdown('<div class="section-head">Open Breaks</div>', unsafe_allow_html=True)
        if not brk_df.empty:
            for _, r in brk_df.iterrows():
                amt = fmt_m(r['amount'])
                color = DB_RED if r["status"] == "OPEN" else DB_GREEN
                is_open = r["status"] == "OPEN"
                st.markdown(f"""
                <div style="border:1px solid {'#FF3621' if is_open else '#333'};border-radius:6px;
                            padding:12px;margin:8px 0;background:#0e1117;
                            {'box-shadow:0 0 8px rgba(255,54,33,0.2)' if is_open else ''}">
                  <div style="font-weight:700;color:#fff;font-size:14px">{r['break_id']}</div>
                  <div style="color:{DB_AMBER};font-size:16px;font-weight:700">{amt}</div>
                  <div style="color:#888;font-size:11px;margin-top:4px">{r['break_type'].replace('_',' ')}</div>
                  <div style="margin-top:6px">{status_pill(r['status'])}</div>
                </div>
                """, unsafe_allow_html=True)

    with col_right:
        st.markdown('<div class="section-head">AI Investigation</div>', unsafe_allow_html=True)

        break_ids = brk_df["break_id"].tolist() if not brk_df.empty else ["BRK-0047"]
        selected = st.selectbox(
            "Select break to investigate",
            break_ids,
            index=0,
            label_visibility="collapsed",
        )

        # Show root cause draft from Delta
        if not brk_df.empty:
            row = brk_df[brk_df["break_id"] == selected]
            if not row.empty:
                draft = row.iloc[0]["root_cause_draft"]
                st.markdown(f"""
                <div style="background:#1a2035;border-left:3px solid {DB_AMBER};
                            padding:12px;border-radius:0 6px 6px 0;margin-bottom:12px">
                  <div style="font-size:11px;color:{DB_AMBER};font-weight:600;margin-bottom:4px">
                    SDP AUTO-DETECTED ROOT CAUSE
                  </div>
                  <div style="font-size:13px;color:#ddd">{draft}</div>
                </div>
                """, unsafe_allow_html=True)

        if st.button(f"🤖  Run AI Deep Diagnosis on {selected}", use_container_width=True):
            with st.spinner(f"Agent investigating {selected} via databricks-claude-sonnet-4-6…"):
                tool_log, response = run_agent(selected, brk_df)

            with st.expander("Tool call trace", expanded=False):
                for entry in tool_log:
                    st.markdown(f'<div class="tool-call">{entry}</div>', unsafe_allow_html=True)

            st.markdown('<div class="section-head">Agent Response</div>', unsafe_allow_html=True)
            with st.container(border=True):
                st.markdown(response)

            # Save to session for re-display
            st.session_state["last_agent_response"] = response
            st.session_state["last_agent_break"]    = selected

        elif "last_agent_response" in st.session_state and st.session_state.get("last_agent_break") == selected:
            st.markdown('<div class="section-head">Agent Response</div>', unsafe_allow_html=True)
            st.markdown(st.session_state["last_agent_response"])


# ═══════════════════════════════════════════════════════════════════════════
# PAGE 3 — LDTI / CSM
# ═══════════════════════════════════════════════════════════════════════════
_ldti_tab = next((t for n, t in _tab_map.items() if "LDTI" in n), None)
if _ldti_tab is not None:
 with _ldti_tab:

    csm_df     = load_csm_waterfall()
    treaty_df  = load_treaty_variance()

    if not csm_df.empty:
        # ── Stacked bar waterfall ──────────────────────────────────────────
        st.markdown('<div class="section-head">CSM Waterfall by Product — Q1 2026 ($M)</div>', unsafe_allow_html=True)

        products = csm_df["product_type"].tolist()
        fig = go.Figure()
        components = [
            ("Opening CSM",        "opening_csm",        DB_DARK,  True),
            ("New Business",       "new_business",        DB_GREEN, False),
            ("CSM Release (P&L)",  "csm_release",         DB_RED,   False),
            ("Experience Adj",     "experience_adj",      DB_AMBER, False),
            ("Assumption Changes", "assumption_changes",  "#8B5CF6",False),
            ("OCI Rate Adj",       "oci_adjustment",      "#06B6D4",False),
        ]
        for label, col, color, visible in components:
            fig.add_trace(go.Bar(
                name=label, x=products,
                y=csm_df[col].astype(float).tolist(),
                marker_color=color,
                visible=True,
            ))
        # Closing line
        fig.add_trace(go.Scatter(
            name="Closing CSM", x=products,
            y=csm_df["closing_csm"].astype(float).tolist(),
            mode="markers+text",
            marker=dict(size=10, color="#fff", symbol="diamond"),
            text=[f"${v:.2f}M" for v in csm_df["closing_csm"].astype(float)],
            textposition="top center",
            textfont=dict(color="#fff", size=11),
        ))
        fig.update_layout(
            barmode="relative",
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font_color="#fff", height=400,
            legend=dict(orientation="h", y=-0.15, bgcolor="rgba(0,0,0,0)"),
            margin=dict(t=20, b=60),
            xaxis=dict(gridcolor="#333", title="Product"),
            yaxis=dict(gridcolor="#333", title="$M", tickformat="$,.2f"),
        )
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

        # ── Summary table ──────────────────────────────────────────────────
        st.markdown('<div class="section-head">Roll-Forward Summary</div>', unsafe_allow_html=True)
        display_df = csm_df.copy()
        for c in ["opening_csm","new_business","csm_release","experience_adj",
                  "assumption_changes","oci_adjustment","closing_csm"]:
            display_df[c] = display_df[c].round(2)
        display_df.columns = ["Product","Opening ($M)","New Biz ($M)","Release ($M)",
                               "Exp Adj ($M)","Assump Chg ($M)","OCI ($M)","Closing ($M)","Cohorts"]
        st.dataframe(display_df, use_container_width=True, hide_index=True)

    # ── Treaty variance ────────────────────────────────────────────────────
    if not treaty_df.empty:
        st.markdown('<div class="section-head">Reinsurance Variance by Treaty</div>', unsafe_allow_html=True)
        fig2 = go.Figure()
        fig2.add_trace(go.Bar(name="Ceded", x=treaty_df["treaty"].tolist(),
                              y=treaty_df["ceded_m"].astype(float).tolist(), marker_color=DB_DARK))
        fig2.add_trace(go.Bar(name="Settled", x=treaty_df["treaty"].tolist(),
                              y=treaty_df["settled_m"].astype(float).tolist(), marker_color=DB_GREEN))
        for _, r in treaty_df.iterrows():
            if abs(float(r["variance_m"])) > 0.01:
                fig2.add_annotation(
                    x=r["treaty"], y=float(r["ceded_m"]) + 0.5,
                    text=f"Δ ${float(r['variance_m']):.2f}M",
                    font=dict(color=DB_RED, size=11), showarrow=False,
                )
        fig2.update_layout(
            barmode="group", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font_color="#fff", height=320,
            legend=dict(bgcolor="rgba(0,0,0,0)"),
            xaxis=dict(gridcolor="#333"), yaxis=dict(gridcolor="#333", title="$M", tickformat="$,.2f"),
            margin=dict(t=30, b=20),
        )
        st.plotly_chart(fig2, use_container_width=True, config={"displayModeBar": False})


# ═══════════════════════════════════════════════════════════════════════════
# PAGE 4 — CFO GENIE
# ═══════════════════════════════════════════════════════════════════════════
_genie_tab = next((t for n, t in _tab_map.items() if "Genie" in n), None) if persona_key != "cfo_v2" else None
if _genie_tab is not None:
 with _genie_tab:

    GENIE_SYSTEM = f"""You are the NextGen Life Insurance Co. CFO Analytics Assistant.
You translate natural-language questions from a CFO or Controller into Databricks SQL
that runs against the following tables in the schema `{FULL_SCHEMA}`:

  - gold_close_summary      : current_close_day, target_close_days, legacy_close_days,
                              projected_close_day, days_saved, total_break_count,
                              auto_resolved_count, human_review_count, total_break_amount,
                              ai_resolution_rate_pct, on_track, as_of_ts
  - close_status            : workstream, status, day_target, day_actual, blocker
  - recon_breaks            : break_id, break_type, source_reference, item_reference,
                              amount, status, identified_date, root_cause_draft
  - gold_csm_waterfall      : product_type, opening_csm, new_business, csm_release,
                              experience_adj, assumption_changes, oci_adjustment,
                              closing_csm, cohort_count
  - gold_reinsurance_variance_by_treaty : ceded_treaty_id, total_ceded, total_settled,
                                          net_variance, break_count, variance_pct
  - reinsurer_bordereaux    : claim_id, treaty_id, settled_amount, settlement_date,
                              period, status

Rules:
- Return ONLY a valid Databricks SQL SELECT statement, nothing else.
- Use backtick-quoted catalog name: `the-premiums_catalog`.`close_demo`.table_name
- Never use DML (INSERT, UPDATE, DELETE). SELECT only.
- Keep results concise — max 20 rows unless the question asks for all.
- For comparisons over time, use ORDER BY as_of_ts or settlement_date DESC."""

    DEMO_QUESTIONS = [
        "What is our projected close date based on current progress?",
        "How can I improve the AI resolution rate of recon breaks?",
        "Show me the reinsurance variance by treaty",
        "Summarize close progress and highlight the top bottleneck",
    ]

    # ── Demo question pills + clear button ─────────────────────────────────
    _sq_col, _clr_col = st.columns([5, 1])
    with _sq_col:
        st.markdown('<div class="section-head">Suggested Questions</div>', unsafe_allow_html=True)
    with _clr_col:
        st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)
        if st.button("🗑  Clear conversation", use_container_width=True, key="genie_clear"):
            st.session_state["genie_history"] = []
            st.session_state["genie_conv_id"] = None
            st.rerun()

    cols = st.columns(len(DEMO_QUESTIONS))
    chosen_demo = None
    for i, q in enumerate(DEMO_QUESTIONS):
        with cols[i]:
            if st.button(q, use_container_width=True, key=f"demo_q_{i}"):
                chosen_demo = q

    st.markdown("---")

    # ── Chat input (rendered at bottom; value comes from session state) ─────
    user_question = st.session_state.pop("_pending_q", None)
    if chosen_demo:
        user_question = chosen_demo

    # ── Chat history ───────────────────────────────────────────────────────
    if "genie_history" not in st.session_state:
        st.session_state["genie_history"] = []
    if "genie_conv_id" not in st.session_state:
        st.session_state["genie_conv_id"] = None

    # ── Classifier prompt ─────────────────────────────────────────────────
    ROUTE_PROMPT = """You are a router for a financial close analytics assistant.
Classify the user's question as exactly one word: DATA or ADVISORY.

DATA — use ONLY when the question explicitly asks for specific numbers, a table,
  a list, a breakdown, a count, or a comparison that SQL can directly answer.
  Examples: "show reinsurance variance by treaty", "which workstreams are behind
  their target", "what is the current AI resolution rate", "how many recon breaks
  are open", "list close status by workstream".

ADVISORY — use when the question asks for strategy, recommendations, ways to
  improve or speed something up, explanations, root-cause analysis, or narrative
  summaries. Also use ADVISORY for any question that begins with phrases like
  "what can we do", "how can we", "how do we improve", "what should we",
  "why is", "help me understand", or "summarize".
  Examples: "what can we do to shorten the close", "how can we improve the AI
  resolution rate", "why are we behind on reinsurance", "summarize close progress
  and highlight bottlenecks", "what is driving the variance".

When the intent is ambiguous, always choose ADVISORY.
Reply with only the single word DATA or ADVISORY."""

    # ── Render history ─────────────────────────────────────────────────────
    for turn in st.session_state["genie_history"]:
        with st.chat_message("user"):
            st.markdown(turn["question"])
        with st.chat_message("assistant", avatar="🏦"):
            _rt = turn.get("route", "DATA")
            _bc = DB_AMBER if _rt == "ADVISORY" else DB_GREEN
            _bl = "Genie Agent" if _rt == "ADVISORY" else "SQL"
            st.markdown(
                f'<span style="background:{_bc};color:#fff;font-size:10px;font-weight:700;'
                f'padding:2px 8px;border-radius:3px;text-transform:uppercase;letter-spacing:.06em">{_bl}</span>',
                unsafe_allow_html=True,
            )
            if turn.get("error"):
                st.error(turn["error"])
            elif _rt == "ADVISORY":
                # Show text attachments first, then SQL expanders (no dataframe execution)
                _txt_shown = False
                for _att in turn.get("attachments", []):
                    if _att.get("text_content"):
                        st.markdown(_att["text_content"])
                        _txt_shown = True
                if turn.get("content") and not _txt_shown:
                    st.markdown(turn["content"])
                for _att in turn.get("attachments", []):
                    if _att.get("sql"):
                        with st.expander(f"🔍  {_att.get('title', 'Generated Query')}", expanded=False):
                            st.code(_att["sql"], language="sql")
                if turn.get("sql"):
                    with st.expander("🔍  View generated SQL", expanded=False):
                        st.code(turn["sql"], language="sql")
                if turn.get("df") is not None:
                    df = turn["df"]
                    df_display = df.copy()
                    for c in df_display.columns:
                        converted = pd.to_numeric(df_display[c], errors="coerce")
                        if converted.notna().all():
                            df_display[c] = converted.round(2)
                    st.dataframe(df_display, use_container_width=True, hide_index=True)
                    num_cols = [c for c in df.columns if pd.to_numeric(df[c], errors="coerce").notna().all()]
                    cat_cols = [c for c in df.columns if c not in num_cols]
                    if len(num_cols) >= 1 and len(cat_cols) >= 1 and len(df) > 1:
                        fig = px.bar(
                            df, x=cat_cols[0], y=num_cols[0],
                            color_discrete_sequence=[DB_RED],
                            template="plotly_dark",
                        )
                        fig.update_layout(
                            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                            font_color="#fff", height=320, margin=dict(t=20, b=20),
                            xaxis=dict(gridcolor="#333"), yaxis=dict(gridcolor="#333"),
                        )
                        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                if turn.get("text"):
                    st.markdown(turn["text"])

    # ── Process new question ─────────────────────────────────────────────────
    if user_question:
        with st.chat_message("user"):
            st.markdown(user_question)

        with st.chat_message("assistant", avatar="🏦"):
            w = get_client()

            # ── Step 1: Route the question ────────────────────────────────
            # Deterministic pre-filter: catch obvious ADVISORY phrasing without an LLM call
            _advisory_signals = [
                "how can", "what can we", "what can i", "how do we", "how do i",
                "how to improve", "how to speed", "how to shorten", "how to reduce",
                "why is", "why are", "why do", "what should", "should we",
                "summarize", "summary", "explain", "suggest", "recommend",
                "what is causing", "what causes", "what drives", "what drove",
                "what is driving", "shorten", "speed up", "help me understand",
                "strategy", "strategies", "what steps", "what actions",
                "what are the ways", "what are some",
            ]
            _q_lower = user_question.lower()
            _use_genie = any(sig in _q_lower for sig in _advisory_signals)

            if not _use_genie:
                # LLM classifier for ambiguous questions not caught by heuristics
                with st.spinner("Routing your question..."):
                    _clf = w.serving_endpoints.query(
                        name=MODEL,
                        messages=[
                            ChatMessage(role=ChatMessageRole.SYSTEM, content=ROUTE_PROMPT),
                            ChatMessage(role=ChatMessageRole.USER,   content=user_question),
                        ],
                        max_tokens=5,
                    )
                    _route = _clf.choices[0].message.content.strip().upper()
                    _use_genie = "ADVISORY" in _route

            _badge_color = DB_AMBER if _use_genie else DB_GREEN
            _badge_label = "Genie Agent" if _use_genie else "SQL"
            st.markdown(
                f'<span style="background:{_badge_color};color:#fff;font-size:10px;font-weight:700;'
                f'padding:2px 8px;border-radius:3px;text-transform:uppercase;letter-spacing:.06em">{_badge_label}</span>',
                unsafe_allow_html=True,
            )

            entry = {"question": user_question, "route": "ADVISORY" if _use_genie else "DATA"}

            if _use_genie:
                # ── ADVISORY path: LLM with data context ─────────────────────
                with st.spinner("Gathering data context..."):
                    # Pull key metrics from context tables to ground the advisory response
                    _ctx_queries = {
                        "Close Summary": f"SELECT current_close_day, target_close_days, legacy_close_days, projected_close_day, days_saved, ai_resolution_rate_pct, total_break_count, auto_resolved_count, human_review_count FROM {FULL_SCHEMA}.gold_close_summary ORDER BY as_of_ts DESC LIMIT 1",
                        "Workstream Health": f"SELECT workstream, status, day_target, day_actual, day_actual - day_target AS variance_days, blocker FROM {FULL_SCHEMA}.close_status ORDER BY (day_actual - day_target) DESC",
                        "Recon Breaks": f"SELECT domain, break_type, break_count, total_amount, resolution_rate_pct FROM {FULL_SCHEMA}.gold_recon_breaks_by_type ORDER BY break_count DESC",
                    }
                    _ctx_parts = []
                    for _label, _sql in _ctx_queries.items():
                        try:
                            _cdf = run_query(_sql)
                            if not _cdf.empty:
                                _ctx_parts.append(f"### {_label}\n{_cdf.to_string(index=False)}")
                        except Exception:
                            pass

                _data_context = "\n\n".join(_ctx_parts) if _ctx_parts else "No data context available."

                _ADVISORY_SYSTEM = f"""You are the NextGen Life Insurance Co. CFO Strategic Advisor.
You have access to real-time data from the quarterly financial close. Use the data context below
to provide specific, actionable recommendations grounded in actual numbers.

DATA CONTEXT:
{_data_context}

Rules:
- Reference specific numbers, workstream names, and break types from the data.
- Structure your response with clear headers (##) and bullet points.
- Prioritize recommendations by impact (biggest bottleneck first).
- Keep the response concise but actionable (3-5 key recommendations).
- Always tie recommendations back to the data."""

                with st.spinner("Generating strategic recommendations..."):
                    try:
                        _adv_resp = w.serving_endpoints.query(
                            name=MODEL,
                            messages=[
                                ChatMessage(role=ChatMessageRole.SYSTEM, content=_ADVISORY_SYSTEM),
                                ChatMessage(role=ChatMessageRole.USER, content=user_question),
                            ],
                            max_tokens=1200,
                        )
                        _adv_text = _adv_resp.choices[0].message.content.strip()
                        st.markdown(_adv_text)
                        entry["content"] = _adv_text
                    except Exception as _exc:
                        _err = str(_exc)
                        st.error(f"Advisory error: {_err}")
                        entry["error"] = _err

            else:
                # ── DATA path: LLM -> SQL + text interpretation ──────────────
                _history_msgs = []
                for _t in st.session_state.get("genie_history", []):
                    if _t.get("route") == "DATA" and _t.get("sql"):
                        _history_msgs.append(ChatMessage(role=ChatMessageRole.USER, content=_t["question"]))
                        _asst = _t["sql"]
                        _hdf = _t.get("df")
                        if _hdf is not None and not _hdf.empty:
                            _asst += f"\n-- Returned {len(_hdf)} row(s)."
                        _history_msgs.append(ChatMessage(role=ChatMessageRole.ASSISTANT, content=_asst))

                with st.spinner("Generating SQL..."):
                    sql_resp = w.serving_endpoints.query(
                        name=MODEL,
                        messages=[
                            ChatMessage(role=ChatMessageRole.SYSTEM, content=GENIE_SYSTEM),
                            *_history_msgs,
                            ChatMessage(role=ChatMessageRole.USER, content=user_question),
                        ],
                        max_tokens=600,
                    )
                    raw_sql = sql_resp.choices[0].message.content.strip()
                    if raw_sql.startswith("```"):
                        raw_sql = "\n".join(
                            line for line in raw_sql.splitlines()
                            if not line.strip().startswith("```")
                        ).strip()

                with st.expander("🔍  View generated SQL", expanded=False):
                    st.code(raw_sql, language="sql")

                result_df = run_query(raw_sql)
                entry["sql"] = raw_sql

                if result_df.empty:
                    st.info("Query returned no rows.")
                    entry["df"] = result_df
                else:
                    result_display = result_df.copy()
                    for c in result_display.columns:
                        converted = pd.to_numeric(result_display[c], errors="coerce")
                        if converted.notna().all():
                            result_display[c] = converted.round(2)
                    st.dataframe(result_display, use_container_width=True, hide_index=True)
                    entry["df"] = result_df
                    num_cols = [c for c in result_df.columns if pd.to_numeric(result_df[c], errors="coerce").notna().all()]
                    cat_cols = [c for c in result_df.columns if c not in num_cols]
                    if len(num_cols) >= 1 and len(cat_cols) >= 1 and len(result_df) > 1:
                        fig = px.bar(
                            result_df, x=cat_cols[0], y=num_cols[0],
                            color_discrete_sequence=[DB_RED],
                            template="plotly_dark",
                        )
                        fig.update_layout(
                            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                            font_color="#fff", height=320, margin=dict(t=20, b=20),
                            xaxis=dict(gridcolor="#333"), yaxis=dict(gridcolor="#333"),
                        )
                        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                    # ── Text interpretation ──────────────────────────────────
                    with st.spinner("Interpreting results..."):
                        _interp_resp = w.serving_endpoints.query(
                            name=MODEL,
                            messages=[
                                ChatMessage(
                                    role=ChatMessageRole.SYSTEM,
                                    content="You are a financial close analytics assistant for NextGen Life Insurance Co. Given a CFO's question and the query results, provide a concise 2-3 sentence interpretation highlighting the key finding. Reference specific numbers from the data.",
                                ),
                                ChatMessage(
                                    role=ChatMessageRole.USER,
                                    content=f"Question: {user_question}\n\nResults:\n{result_df.head(10).to_string(index=False)}",
                                ),
                            ],
                            max_tokens=200,
                        )
                        _interp_text = _interp_resp.choices[0].message.content.strip()
                    st.markdown(_interp_text)
                    entry["text"] = _interp_text

            st.session_state["genie_history"].append(entry)

    if st.session_state.get("genie_history"):
        if st.button("🗑  Clear conversation"):
            st.session_state["genie_history"] = []
            st.session_state["genie_conv_id"] = None
            st.rerun()

    # ── Chat input at bottom of conversation ───────────────────────────────
    _new_input = st.chat_input("Ask the CFO Genie anything about the close…")
    if _new_input:
        st.session_state["_pending_q"] = _new_input
        st.rerun()


# ═══════════════════════════════════════════════════════════════════════════
# PAGE 5 — PIPELINE CONTROLS
# ═══════════════════════════════════════════════════════════════════════════
_pipeline_tab = next((t for n, t in _tab_map.items() if "Pipeline" in n), None)
if _pipeline_tab is not None:
 with _pipeline_tab:

    # ── Architecture diagram ───────────────────────────────────────────────
    st.markdown('<div class="section-head">Data Architecture — Source to Close</div>', unsafe_allow_html=True)
    st.html("""
    <style>
      .arch { display:flex; align-items:center; gap:0; width:100%; margin:16px 0 24px; font-family:'DM Sans',sans-serif; }
      .arch-col { display:flex; flex-direction:column; gap:8px; }
      .arch-arrow { color:#555; font-size:22px; padding:0 10px; align-self:center; flex-shrink:0; }
      .arch-box {
        background:#1B2133; border:1px solid #333; border-radius:6px;
        padding:8px 12px; font-size:12px; color:#C4C4C4; min-width:120px;
        position:relative;
      }
      .arch-box .src-label { font-size:10px; text-transform:uppercase; letter-spacing:.07em; color:#888; margin-bottom:2px; }
      .arch-box .src-name  { font-weight:600; color:#fff; }
      .arch-box .src-type  { font-size:10px; color:#888; }
      .layer-header {
        font-size:10px; text-transform:uppercase; letter-spacing:.1em;
        color:#888; text-align:center; margin-bottom:6px; font-weight:600;
      }
      .layer-bronze { border-top:3px solid #CD7F32 !important; }
      .layer-silver { border-top:3px solid #888 !important; }
      .layer-gold   { border-top:3px solid #FFD700 !important; }
      .layer-out    { border-top:3px solid #FF3621 !important; }
    </style>

    <div class="arch">

      <!-- SOURCE SYSTEMS -->
      <div class="arch-col">
        <div class="layer-header">Source Systems</div>
        <div class="arch-box"><div class="src-label">Policy Admin</div><div class="src-name">FAST / CSC</div><div class="src-type">Policy transactions</div></div>
        <div class="arch-box"><div class="src-label">General Ledger</div><div class="src-name">SAP S/4HANA</div><div class="src-type">GL entries</div></div>
        <div class="arch-box"><div class="src-label">Actuarial</div><div class="src-name">AXIS / Prophet</div><div class="src-type">Reserve outputs</div></div>
        <div class="arch-box"><div class="src-label">Reinsurance</div><div class="src-name">Internal Ceded Ledger</div><div class="src-type">Quota share / XL</div></div>
        <div class="arch-box"><div class="src-label">Reinsurance</div><div class="src-name">Bordereaux</div><div class="src-type">Counterparty reports</div></div>
        <div class="arch-box"><div class="src-label">Investments</div><div class="src-name">Bloomberg / Custodians</div><div class="src-type">Accruals &amp; positions</div></div>
      </div>

      <div class="arch-arrow">→</div>

      <!-- BRONZE -->
      <div class="arch-col">
        <div class="layer-header">Bronze (SDP Auto Loader)</div>
        <div class="arch-box layer-bronze"><div class="src-name">bronze_policy_tx</div></div>
        <div class="arch-box layer-bronze"><div class="src-name">bronze_gl</div></div>
        <div class="arch-box layer-bronze"><div class="src-name">bronze_actuarial</div></div>
        <div class="arch-box layer-bronze"><div class="src-name">bronze_ceded</div></div>
        <div class="arch-box layer-bronze"><div class="src-name">bronze_bordereaux</div></div>
        <div class="arch-box layer-bronze"><div class="src-name">bronze_investment</div></div>
      </div>

      <div class="arch-arrow">→</div>

      <!-- SILVER -->
      <div class="arch-col">
        <div class="layer-header">Silver (SDP Reconciliation)</div>
        <div class="arch-box layer-silver"><div class="src-name">silver_reinsurance_recon</div></div>
        <div class="arch-box layer-silver"><div class="src-name">silver_investment_recon</div></div>
        <div class="arch-box layer-silver"><div class="src-name">silver_gl_actuarial_recon</div></div>
        <div class="arch-box layer-silver"><div class="src-name">silver_ldti_cohorts</div></div>
        <div class="arch-box layer-silver" style="border-top:3px solid #FF3621 !important">
          <div class="src-name" style="color:#FF9E1B">silver_recon_breaks ⚡</div>
          <div class="src-type">Auto-surfaced exceptions</div>
        </div>
      </div>

      <div class="arch-arrow">→</div>

      <!-- GOLD -->
      <div class="arch-col">
        <div class="layer-header">Gold (Close Metrics)</div>
        <div class="arch-box layer-gold"><div class="src-name">gold_close_summary</div></div>
        <div class="arch-box layer-gold"><div class="src-name">gold_workstream</div></div>
        <div class="arch-box layer-gold"><div class="src-name">gold_csm_waterfall</div></div>
        <div class="arch-box layer-gold"><div class="src-name">gold_reinsurance_variance</div></div>
        <div class="arch-box layer-gold"><div class="src-name">gold_recon_breaks_by_type</div></div>
      </div>

      <div class="arch-arrow">→</div>

      <!-- OUTPUTS -->
      <div class="arch-col">
        <div class="layer-header">Outputs</div>
        <div class="arch-box layer-out"><div class="src-name">Close Dashboard</div><div class="src-type">AI/BI · CFO view</div></div>
        <div class="arch-box layer-out"><div class="src-name">Genie Room</div><div class="src-type">NL query · CFO/Controller</div></div>
        <div class="arch-box layer-out"><div class="src-name">Exception Agent</div><div class="src-type">Mosaic AI · Auto-resolve</div></div>
        <div class="arch-box layer-out"><div class="src-name">LDTI Module</div><div class="src-type">ASC 944 · Actuary</div></div>
      </div>

    </div>
    """)

    # ── Trigger buttons ────────────────────────────────────────────────────
    st.markdown('<div class="section-head">Run Pipelines</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)

    with c1:
        st.markdown("""<div style="font-size:12px;color:#888;margin-bottom:8px">
        <strong style="color:#fff">SDP Pipeline</strong><br>
        Bronze → Silver → Gold<br>~2 min · serverless</div>""", unsafe_allow_html=True)
        if st.button("▶  Run SDP Pipeline", use_container_width=True):
            trigger_pipeline(PIPELINE_ID)

    with c2:
        st.markdown("""<div style="font-size:12px;color:#888;margin-bottom:8px">
        <strong style="color:#fff">LDTI Roll-Forward</strong><br>
        ASC 944 CSM · 96 cohorts<br>~4 hrs (was 72 hrs)</div>""", unsafe_allow_html=True)
        if st.button("▶  Run LDTI Roll-Forward", use_container_width=True):
            trigger_job(JOB_LDTI, "LDTI CSM Roll-Forward")

    with c3:
        st.markdown("""<div style="font-size:12px;color:#888;margin-bottom:8px">
        <strong style="color:#fff">Close Orchestrator</strong><br>
        SLA flags · projected date<br>Writes snapshot</div>""", unsafe_allow_html=True)
        if st.button("▶  Run Close Orchestrator", use_container_width=True):
            trigger_job(JOB_ORCHESTRATOR, "Close Orchestrator")

    with c4:
        st.markdown("""<div style="font-size:12px;color:#888;margin-bottom:8px">
        <strong style="color:#fff">Exception Agent (Batch)</strong><br>
        All open breaks · AI diagnosis<br>Drafts resolution memos</div>""", unsafe_allow_html=True)
        if st.button("▶  Run Batch Exception Agent", use_container_width=True):
            trigger_job(JOB_EXCEPTION, "Exception Agent")

    # ── Live pipeline status ───────────────────────────────────────────────
    st.markdown('<div class="section-head">Live Status</div>', unsafe_allow_html=True)
    w = get_client()
    pipeline_url = f"{WORKSPACE_HOST}/pipelines/{PIPELINE_ID}"
    try:
        pipeline  = w.pipelines.get(pipeline_id=PIPELINE_ID)
        state     = pipeline.state.value if pipeline.state else "UNKNOWN"
        s_color   = DB_GREEN if state == "IDLE" else DB_AMBER if state == "RUNNING" else DB_RED
        s_label   = "Idle — ready to run" if state == "IDLE" else state.title()
        st.html(f"""
        <a href="{pipeline_url}" target="_blank" style="text-decoration:none">
        <div style="display:flex;align-items:center;gap:12px;background:#1B2133;
                    padding:14px 18px;border-radius:6px;margin-bottom:8px;border-left:3px solid #CD7F32;
                    cursor:pointer;transition:border-color .15s"
             onmouseover="this.style.borderColor='#FF3621'" onmouseout="this.style.borderColor='#CD7F32'">
          <div style="width:10px;height:10px;border-radius:50%;background:{s_color};flex-shrink:0"></div>
          <div style="flex:1">
            <div style="color:#fff;font-weight:600;font-size:13px">{pipeline.name}</div>
            <div style="color:#888;font-size:11px">SDP Pipeline · {s_label}</div>
          </div>
          <span style="color:#555;font-size:11px">Open pipeline ↗</span>
        </div>
        </a>
        """)
    except Exception as e:
        st.warning(f"Could not fetch pipeline status: {e}")

    for job_id, name, color in [
        (JOB_LDTI,        "LDTI CSM Roll-Forward", "#888"),
        (JOB_ORCHESTRATOR,"Close Orchestrator",    "#FFD700"),
        (JOB_EXCEPTION,   "Exception Agent (Batch)", DB_RED),
    ]:
        job_url = f"{WORKSPACE_HOST}/jobs/{job_id}"
        try:
            runs = list(w.jobs.list_runs(job_id=job_id, limit=1))
            if runs:
                r      = runs[0]
                rstate = r.state.result_state.value if r.state and r.state.result_state else ""
                lc     = r.state.life_cycle_state.value if r.state and r.state.life_cycle_state else "RUNNING"
                display_state = rstate if rstate else lc
                s_color = DB_GREEN if rstate == "SUCCESS" else DB_RED if rstate in ("FAILED","CANCELED") else DB_AMBER
                st.html(f"""
                <div style="display:flex;align-items:center;gap:12px;background:#1B2133;
                            padding:14px 18px;border-radius:6px;margin-bottom:8px;border-left:3px solid {color}">
                  <div style="width:10px;height:10px;border-radius:50%;background:{s_color};flex-shrink:0"></div>
                  <div style="flex:1">
                    <a href="{job_url}" target="_blank"
                       style="color:#fff;font-weight:600;font-size:13px;text-decoration:none">{name}</a>
                    <div style="color:#888;font-size:11px">Last run: {display_state}</div>
                  </div>
                  <a href="{r.run_page_url}" target="_blank"
                     style="color:{DB_RED};font-size:11px;text-decoration:none;white-space:nowrap">View run ↗</a>
                </div>
                """)
        except Exception:
            pass


# ═══════════════════════════════════════════════════════════════════════════
# CFO V2 — EMBEDDED AI/BI DASHBOARD
# ═══════════════════════════════════════════════════════════════════════════
_v2_dash_tab = next((t for n, t in _tab_map.items() if "Close Dashboard" in n and persona_key == "cfo_v2"), None)
if _v2_dash_tab is not None:
 with _v2_dash_tab:
    embed_url = f"{WORKSPACE_HOST}/embed/dashboardsv3/{DASHBOARD_ID}"
    st_components.iframe(embed_url, height=900, scrolling=True)


# ═══════════════════════════════════════════════════════════════════════════
# CFO V2 — EMBEDDED GENIE ROOM
# ═══════════════════════════════════════════════════════════════════════════
_v2_genie_tab = next((t for n, t in _tab_map.items() if "CFO Genie" in n and persona_key == "cfo_v2"), None)
if _v2_genie_tab is not None:
 with _v2_genie_tab:
    if GENIE_SPACE_ID:
        genie_url = f"{WORKSPACE_HOST}/genie/spaces/{GENIE_SPACE_ID}"
        st_components.iframe(genie_url, height=900, scrolling=True)
    else:
        st.markdown(f"""
        <div style="background:{DB_DARK};border:1px dashed #555;border-radius:8px;
                    padding:40px;text-align:center;margin-top:20px">
          <div style="font-size:32px;margin-bottom:16px">💬</div>
          <div style="color:#fff;font-size:16px;font-weight:600;margin-bottom:8px">
            Genie Room Not Yet Connected
          </div>
          <div style="color:#888;font-size:13px;max-width:480px;margin:0 auto;line-height:1.6">
            Create the <strong style="color:#fff">NextGen Life — CFO Close Assistant</strong> Genie space
            in your Databricks workspace, then paste its space ID into
            <code style="color:{DB_AMBER}">GENIE_SPACE_ID</code> in <code>app.py</code>.
          </div>
          <div style="margin-top:20px">
            <a href="{WORKSPACE_HOST}/genie" target="_blank"
               style="background:{DB_RED};color:#fff;text-decoration:none;padding:10px 24px;
                      border-radius:4px;font-size:13px;font-weight:600">
              Open Genie in Workspace ↗
            </a>
          </div>
        </div>
        """, unsafe_allow_html=True)
