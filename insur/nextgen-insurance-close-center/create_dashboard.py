"""
Creates the NextGen Life — Q1 2026 Close Dashboard as a Databricks AI/BI (Lakeview) dashboard.
"""
import json
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.dashboards import Dashboard

import os
import sys

WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "").strip()
CATALOG      = os.environ.get("DATABRICKS_CATALOG", "").strip()
SCHEMA       = os.environ.get("DATABRICKS_SCHEMA", "").strip()

if not all([WAREHOUSE_ID, CATALOG, SCHEMA]):
    sys.exit(
        "ERROR: Set DATABRICKS_WAREHOUSE_ID, DATABRICKS_CATALOG, and "
        "DATABRICKS_SCHEMA env vars before running this script."
    )

FULL = f"`{CATALOG}`.{SCHEMA}"

w = WorkspaceClient()  # uses DATABRICKS_HOST + auth from env/profile

# ── Datasets ─────────────────────────────────────────────────────────────────

datasets = [
    {
        "name": "close_summary",
        "displayName": "Close Summary",
        "query": f"""SELECT
  current_close_day, target_close_days, legacy_close_days,
  projected_close_day, days_saved, ai_resolution_rate_pct,
  CASE WHEN on_track THEN 'ON TRACK' ELSE 'AT RISK' END AS close_status,
  period, total_break_count, auto_resolved_count, human_review_count
FROM {FULL}.gold_close_summary
ORDER BY as_of_ts DESC
LIMIT 1"""
    },
    {
        "name": "close_cycle_bar",
        "displayName": "Close Cycle Comparison",
        "query": f"""WITH s AS (
  SELECT current_close_day, target_close_days, legacy_close_days
  FROM {FULL}.gold_close_summary ORDER BY as_of_ts DESC LIMIT 1
)
SELECT 'Current' AS metric, current_close_day AS day_value FROM s
UNION ALL
SELECT 'Target', target_close_days FROM s
UNION ALL
SELECT 'Legacy', legacy_close_days FROM s"""
    },
    {
        "name": "workstream_health",
        "displayName": "Workstream Health",
        "query": f"""SELECT
  workstream, status, day_target, day_actual,
  day_actual - day_target AS variance_days,
  COALESCE(blocker, '—') AS blocker
FROM {FULL}.close_status
ORDER BY
  CASE status WHEN 'AT_RISK' THEN 0 WHEN 'IN_PROGRESS' THEN 1 WHEN 'NOT_STARTED' THEN 2 ELSE 3 END,
  day_target"""
    },
    {
        "name": "recon_breaks",
        "displayName": "Recon Breaks by Domain",
        "query": f"""SELECT
  domain, break_type, break_count,
  ROUND(total_amount, 0) AS total_amount,
  ROUND(auto_resolved_amount, 0) AS ai_resolved,
  ROUND(human_review_amount, 0) AS human_review,
  COALESCE(resolution_rate_pct, 0) AS resolution_rate_pct
FROM {FULL}.gold_recon_breaks_by_type
ORDER BY total_amount DESC"""
    },
    {
        "name": "recon_breaks_detail",
        "displayName": "Break Detail",
        "query": f"""SELECT
  break_id, break_type, source_reference, item_reference,
  ROUND(amount, 2) AS amount, status, identified_date,
  LEFT(root_cause_draft, 200) AS root_cause_summary
FROM {FULL}.recon_breaks
ORDER BY amount DESC"""
    },
    {
        "name": "csm_waterfall",
        "displayName": "LDTI CSM Waterfall",
        "query": f"""SELECT
  product_type,
  ROUND(opening_csm / 1e6, 2) AS opening_csm_m,
  ROUND(new_business / 1e6, 2) AS new_business_m,
  ROUND(csm_release / 1e6, 2) AS csm_release_m,
  ROUND(assumption_changes / 1e6, 2) AS assumption_changes_m,
  ROUND(closing_csm / 1e6, 2) AS closing_csm_m,
  cohort_count
FROM {FULL}.gold_csm_waterfall
ORDER BY closing_csm DESC"""
    },
    {
        "name": "ai_resolution",
        "displayName": "AI vs Human Resolution",
        "query": f"""WITH s AS (
  SELECT auto_resolved_count, human_review_count
  FROM {FULL}.gold_close_summary ORDER BY as_of_ts DESC LIMIT 1
)
SELECT 'AI Auto-Resolved' AS resolution_type, auto_resolved_count AS break_count FROM s
UNION ALL
SELECT 'Human Review Required', human_review_count FROM s"""
    },
    {
        "name": "reinsurance_variance",
        "displayName": "Reinsurance Variance",
        "query": f"""SELECT
  ceded_treaty_id, ROUND(total_ceded, 0) AS total_ceded,
  ROUND(total_settled, 0) AS total_settled,
  ROUND(net_variance, 0) AS net_variance,
  break_count, ROUND(treaty_mismatch_amt, 0) AS treaty_mismatch_amt
FROM {FULL}.gold_reinsurance_variance_by_treaty
WHERE ceded_treaty_id IS NOT NULL
ORDER BY ABS(net_variance) DESC"""
    }
]

# ── Widget helpers ─────────────────────────────────────────────────────────

def li(widget, x, y, w, h):
    """Layout item wrapper."""
    return {"widget": widget, "position": {"x": x, "y": y, "width": w, "height": h}}

def text_w(name, content):
    return {"name": name, "textbox_spec": content}

def counter_w(name, dataset, col_name, title):
    return {
        "name": name,
        "queries": [{
            "name": "main_query",
            "query": {
                "datasetName": dataset,
                "fields": [{"name": col_name, "expression": f"`{col_name}`"}],
                "disaggregated": False
            }
        }],
        "spec": {
            "version": 2,
            "widgetType": "counter",
            "encodings": {"value": {"fieldName": col_name}},
            "frame": {"title": title, "showTitle": True}
        }
    }

def _col(name, col_type, order):
    """Build a single table column encoding entry."""
    is_str = col_type == "string"
    return {
        "fieldName": name,
        "booleanValues": ["false", "true"],
        "imageUrlTemplate": "{{ @ }}",
        "imageTitleTemplate": "{{ @ }}",
        "imageWidth": "",
        "imageHeight": "",
        "linkUrlTemplate": "{{ @ }}",
        "linkTextTemplate": "{{ @ }}",
        "linkTitleTemplate": "{{ @ }}",
        "linkOpenInNewTab": True,
        "type": col_type,
        "displayAs": col_type,
        "visible": True,
        "order": order,
        "title": name.replace("_", " ").title(),
        "allowSearch": False,
        "alignContent": "left" if is_str else "right",
        "allowHTML": False,
        "highlightLinks": False,
        "useMonospaceFont": False,
        "preserveWhitespace": False
    }

def table_w(name, dataset, columns):
    """
    Table widget with explicit column list.
    columns: list of (field_name, lakeview_type) e.g. [("workstream","string"), ("day_target","integer")]
    lakeview types: string | integer | float
    """
    fields = [{"name": c, "expression": f"`{c}`"} for c, _ in columns]
    col_encodings = [_col(c, t, i * 100000) for i, (c, t) in enumerate(columns)]
    return {
        "name": name,
        "queries": [{
            "name": "main_query",
            "query": {
                "datasetName": dataset,
                "fields": fields,
                "disaggregated": True
            }
        }],
        "spec": {
            "version": 1,
            "widgetType": "table",
            "encodings": {"columns": col_encodings},
            "frame": {"showTitle": False}
        }
    }

def bar_w(name, dataset, x_col, y_col, title, x_type="categorical"):
    return {
        "name": name,
        "queries": [{
            "name": "main_query",
            "query": {
                "datasetName": dataset,
                "fields": [
                    {"name": x_col, "expression": f"`{x_col}`"},
                    {"name": y_col, "expression": f"`{y_col}`"}
                ],
                "disaggregated": False
            }
        }],
        "spec": {
            "version": 3,
            "widgetType": "bar",
            "encodings": {
                "x": {"fieldName": x_col, "scale": {"type": x_type}},
                "y": {"fieldName": y_col, "scale": {"type": "quantitative"}}
            },
            "frame": {"title": title, "showTitle": True}
        }
    }

def pie_w(name, dataset, label_col, value_col, title):
    return {
        "name": name,
        "queries": [{
            "name": "main_query",
            "query": {
                "datasetName": dataset,
                "fields": [
                    {"name": label_col, "expression": f"`{label_col}`"},
                    {"name": value_col, "expression": f"`{value_col}`"}
                ],
                "disaggregated": False
            }
        }],
        "spec": {
            "version": 3,
            "widgetType": "pie",
            "encodings": {
                "angle": {"fieldName": value_col, "scale": {"type": "quantitative"}},
                "color": {"fieldName": label_col, "scale": {"type": "categorical"}},
                "label": {"show": True}
            },
            "frame": {"title": title, "showTitle": True}
        }
    }

# ── Column schemas (from information_schema) ──────────────────────────────

WS_COLS = [
    ("workstream",   "string"),
    ("status",       "string"),
    ("day_target",   "integer"),
    ("day_actual",   "integer"),
    ("variance_days","integer"),
    ("blocker",      "string"),
]

BREAKS_COLS = [
    ("domain",              "string"),
    ("break_type",          "string"),
    ("break_count",         "integer"),
    ("total_amount",        "float"),
    ("ai_resolved",         "float"),
    ("human_review",        "float"),
    ("resolution_rate_pct", "integer"),
]

DETAIL_COLS = [
    ("break_id",            "string"),
    ("break_type",          "string"),
    ("source_reference",    "string"),
    ("item_reference",      "string"),
    ("amount",              "float"),
    ("status",              "string"),
    ("identified_date",     "string"),
    ("root_cause_summary",  "string"),
]

CSM_COLS = [
    ("product_type",       "string"),
    ("opening_csm_m",      "float"),
    ("new_business_m",     "float"),
    ("csm_release_m",      "float"),
    ("assumption_changes_m","float"),
    ("closing_csm_m",      "float"),
    ("cohort_count",       "integer"),
]

REINS_COLS = [
    ("ceded_treaty_id",    "string"),
    ("total_ceded",        "float"),
    ("total_settled",      "float"),
    ("net_variance",       "float"),
    ("break_count",        "integer"),
    ("treaty_mismatch_amt","float"),
]

# ── Pages ─────────────────────────────────────────────────────────────────

pages = [
    {
        "name": "page_overview",
        "displayName": "Close Overview",
        "layout": [
            li(text_w("hdr1", "## NextGen Life — Financial Close · Q1 2026"),           0, 0, 12, 1),
            li(counter_w("kpi_day",    "close_summary", "current_close_day",     "Current Close Day"),     0, 1, 3, 3),
            li(counter_w("kpi_target", "close_summary", "target_close_days",     "Target Close (Days)"),   3, 1, 3, 3),
            li(counter_w("kpi_legacy", "close_summary", "legacy_close_days",     "Legacy Baseline (Days)"),6, 1, 3, 3),
            li(counter_w("kpi_saved",  "close_summary", "days_saved",            "Days Saved"),            9, 1, 3, 3),
            li(counter_w("kpi_proj",   "close_summary", "projected_close_day",   "Projected Close Day"),   0, 4, 3, 3),
            li(counter_w("kpi_ai",     "close_summary", "ai_resolution_rate_pct","AI Resolution (%)"),     3, 4, 3, 3),
            li(counter_w("kpi_brkts",  "close_summary", "total_break_count",     "Total Breaks"),          6, 4, 3, 3),
            li(counter_w("kpi_status", "close_summary", "close_status",          "Close Status"),          9, 4, 3, 3),
            li(bar_w("bar_cycle", "close_cycle_bar", "metric", "day_value",
                     "Close Cycle: Current vs Target vs Legacy"),                        0, 7, 6, 5),
            li(pie_w("pie_ai", "ai_resolution", "resolution_type", "break_count",
                     "AI vs Human Break Resolution"),                                    6, 7, 6, 5),
        ]
    },
    {
        "name": "page_workstreams",
        "displayName": "Workstream Health",
        "layout": [
            li(text_w("hdr2", "## Workstream Status — Day-by-Day Progress"), 0, 0, 12, 1),
            li(table_w("tbl_ws", "workstream_health", WS_COLS),               0, 1, 12, 10),
        ]
    },
    {
        "name": "page_breaks",
        "displayName": "Recon Breaks",
        "layout": [
            li(text_w("hdr3", "## Reconciliation Breaks & Exception Summary"),                          0,  0, 12, 1),
            li(bar_w("bar_breaks", "recon_breaks", "domain", "total_amount", "Break Exposure by Domain ($)"), 0, 1, 6, 5),
            li(bar_w("bar_ai",     "recon_breaks", "domain", "ai_resolved",  "AI Resolved by Domain ($)"),    6, 1, 6, 5),
            li(table_w("tbl_breaks", "recon_breaks",        BREAKS_COLS),     0,  6, 12, 5),
            li(table_w("tbl_detail", "recon_breaks_detail", DETAIL_COLS),     0, 11, 12, 6),
        ]
    },
    {
        "name": "page_ldti",
        "displayName": "LDTI / CSM",
        "layout": [
            li(text_w("hdr4", "## LDTI ASC 944 — CSM Roll-Forward (Q1 2026)"),                                       0, 0, 12, 1),
            li(bar_w("bar_open",  "csm_waterfall", "product_type", "opening_csm_m", "Opening CSM by Product ($M)"),  0, 1, 6, 5),
            li(bar_w("bar_close", "csm_waterfall", "product_type", "closing_csm_m", "Closing CSM by Product ($M)"),  6, 1, 6, 5),
            li(table_w("tbl_csm", "csm_waterfall", CSM_COLS),                                                        0, 6, 12, 6),
        ]
    },
    {
        "name": "page_reinsurance",
        "displayName": "Reinsurance Variance",
        "layout": [
            li(text_w("hdr5", "## Reinsurance Variance by Treaty"),                                                        0, 0, 12, 1),
            li(bar_w("bar_reins",  "reinsurance_variance", "ceded_treaty_id", "net_variance", "Net Variance by Treaty ($)"), 0, 1, 12, 5),
            li(table_w("tbl_reins","reinsurance_variance", REINS_COLS),                                                     0, 6, 12, 6),
        ]
    }
]

# ── Build & create ─────────────────────────────────────────────────────────

spec = {"pages": pages, "datasets": datasets}
serialized = json.dumps(spec)

print("Creating dashboard...")
result = w.lakeview.create(
    Dashboard(
        display_name="NextGen Life — Q1 2026 Close Dashboard",
        serialized_dashboard=serialized,
        warehouse_id=WAREHOUSE_ID
    )
)
dashboard_id = result.dashboard_id
print(f"Created! ID: {dashboard_id}")

print("Publishing...")
w.lakeview.publish(
    dashboard_id=dashboard_id,
    warehouse_id=WAREHOUSE_ID,
    embed_credentials=True
)

host = os.getenv("DATABRICKS_HOST", w.config.host).rstrip("/")
print(f"\nDashboard URL: {host}/dashboardsv3/{dashboard_id}/published")
print(f"Dashboard ID:  {dashboard_id}")
