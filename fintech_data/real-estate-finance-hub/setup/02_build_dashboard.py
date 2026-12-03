"""Create + publish the Expense / Revenue Forecast Lakeview dashboard.

Portable: catalog/schema/warehouse come from CLI args (job) → env → defaults,
and the dashboard is created via the SDK (works inside a job — no CLI shell-out
or hardcoded profile). Prints DASHBOARD_ID so you can wire it into the app's
RFH_DASHBOARD_ID env var / app.yaml."""
import argparse
import json
import os
import sys
from pathlib import Path


def _resolve_config():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--catalog")
    ap.add_argument("--schema")
    ap.add_argument("--warehouse-id")
    args, _ = ap.parse_known_args()
    catalog = args.catalog or os.environ.get("RFH_CATALOG", "real_estate_finance_hub")
    schema = args.schema or os.environ.get("RFH_SCHEMA", "finance")
    warehouse = args.warehouse_id or os.environ.get("RFH_WAREHOUSE_ID", "")
    os.environ["RFH_CATALOG"] = catalog
    os.environ["RFH_SCHEMA"] = schema
    if warehouse:
        os.environ["RFH_WAREHOUSE_ID"] = warehouse
    return catalog, schema, warehouse


CATALOG, SCHEMA, WAREHOUSE = _resolve_config()


def _script_dir():
    """Locate this script's directory in both a normal run and a Databricks
    spark_python_task (which execs the file, so __file__ is undefined)."""
    try:
        return Path(__file__).resolve().parent
    except NameError:
        pass
    import inspect
    for fr in inspect.stack():
        if fr.filename.endswith("02_build_dashboard.py"):
            return Path(fr.filename).resolve().parent
    return Path(os.getcwd())


# Ensure this script's own dir is importable (spark_python_task runs with a CWD
# that doesn't include it, so a bare `import conn` would fail).
sys.path.insert(0, str(_script_dir()))
from conn import get_connection, get_workspace_client  # noqa: E402

FQ = f"{CATALOG}.{SCHEMA}"
S = 80  # portfolio scale (matches the app)
DASH_NAME = "Finance Hub — Expense & Revenue Forecast"

DATASETS = {
    "ds_monthly": (f"SELECT to_date(concat(month,'-01')) AS month_dt, "
                   f"round(sum(revenue)*{S}/1e6,2) AS revenue_m, "
                   f"round(sum(expenses)*{S}/1e6,2) AS expenses_m, "
                   f"round(sum(noi)*{S}/1e6,2) AS noi_m "
                   f"FROM {FQ}.monthly_financials GROUP BY 1 ORDER BY 1"),
    "ds_market": (f"SELECT market, round(sum(revenue)*{S}/1e6,2) AS revenue_m, "
                  f"round(sum(expenses)*{S}/1e6,2) AS expenses_m, "
                  f"round(sum(noi)*{S}/1e6,2) AS noi_m, round(avg(noi_margin_pct),1) AS margin "
                  f"FROM {FQ}.monthly_financials WHERE year=2025 GROUP BY market"),
    "ds_expense": (f"SELECT category, round(sum(amount)*{S}/1e6,2) AS total_m "
                   f"FROM {FQ}.expense_transactions WHERE year=2025 GROUP BY category ORDER BY total_m DESC"),
    "ds_kpi": (f"SELECT round(sum(revenue)*{S}/1e6,1) AS revenue_m, round(sum(expenses)*{S}/1e6,1) AS expenses_m, "
               f"round(sum(noi)*{S}/1e6,1) AS noi_m, round(avg(noi_margin_pct),1) AS margin "
               f"FROM {FQ}.monthly_financials WHERE year=2025"),
}


def test_queries():
    conn = get_connection(); cur = conn.cursor()
    for name, q in DATASETS.items():
        cur.execute(q)
        rows = cur.fetchall()
        print(f"  ✓ {name}: {len(rows)} rows; cols={[d[0] for d in cur.description]}")
    cur.close(); conn.close()


def text_widget(name, md, x, y, w, h):
    return {"widget": {"name": name, "multilineTextboxSpec": {"lines": [md]}},
            "position": {"x": x, "y": y, "width": w, "height": h}}


def counter(name, ds, field, title, x, y):
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": {
        "datasetName": ds, "fields": [{"name": field, "expression": f"`{field}`"}], "disaggregated": True}}],
        "spec": {"version": 2, "widgetType": "counter",
                 "encodings": {"value": {"fieldName": field, "displayName": title}},
                 "frame": {"showTitle": True, "title": title}}},
        "position": {"x": x, "y": y, "width": 2, "height": 3}}


def bar(name, ds, xf, yf, title, x, y, w, h, color="#E8623A"):
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": {
        "datasetName": ds, "fields": [{"name": xf, "expression": f"`{xf}`"},
                                      {"name": f"sum({yf})", "expression": f"SUM(`{yf}`)"}],
        "disaggregated": False}}],
        "spec": {"version": 3, "widgetType": "bar",
                 "encodings": {"x": {"fieldName": xf, "scale": {"type": "categorical", "sort": {"by": "y-reversed"}}, "displayName": title.split("·")[0].strip()},
                               "y": {"fieldName": f"sum({yf})", "scale": {"type": "quantitative"}, "displayName": "$M"},
                               "label": {"show": True}},
                 "frame": {"showTitle": True, "title": title}, "mark": {"colors": [color]}}},
        "position": {"x": x, "y": y, "width": w, "height": h}}


def line(name, ds, x, y, w, h):
    fields = [{"name": "month_dt", "expression": "`month_dt`"},
              {"name": "sum(revenue_m)", "expression": "SUM(`revenue_m`)"},
              {"name": "sum(expenses_m)", "expression": "SUM(`expenses_m`)"},
              {"name": "sum(noi_m)", "expression": "SUM(`noi_m`)"}]
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": {
        "datasetName": ds, "fields": fields, "disaggregated": False}}],
        "spec": {"version": 3, "widgetType": "line",
                 "encodings": {"x": {"fieldName": "month_dt", "scale": {"type": "temporal"}, "displayName": "Month"},
                               "y": {"scale": {"type": "quantitative"}, "displayName": "$M",
                                     "fields": [{"fieldName": "sum(revenue_m)", "displayName": "Revenue"},
                                                {"fieldName": "sum(expenses_m)", "displayName": "Expenses"},
                                                {"fieldName": "sum(noi_m)", "displayName": "NOI"}]}},
                 "frame": {"showTitle": True, "title": "Revenue, expenses & NOI — monthly ($M)"},
                 "mark": {"colors": ["#E8623A", "#1B2A47", "#2A7A55"]}}},
        "position": {"x": x, "y": y, "width": w, "height": h}}


def build():
    layout = [
        text_widget("title", "## Expense & Revenue Forecast", 0, 0, 6, 1),
        text_widget("subtitle", f"Portfolio financials by market · FY2025 actuals with forecast tail · {FQ}", 0, 1, 6, 1),
        counter("kpi-rev", "ds_kpi", "revenue_m", "Revenue ($M)", 0, 2),
        counter("kpi-exp", "ds_kpi", "expenses_m", "Operating expense ($M)", 2, 2),
        counter("kpi-noi", "ds_kpi", "noi_m", "NOI ($M)", 4, 2),
        line("line-trend", "ds_monthly", 0, 5, 6, 6),
        bar("bar-market", "ds_market", "market", "noi_m", "NOI by market · $M", 0, 11, 3, 6, "#2A7A55"),
        bar("bar-expense", "ds_expense", "category", "total_m", "Operating expense by category · $M", 3, 11, 3, 6, "#E8623A"),
    ]
    dash = {"datasets": [{"name": n, "displayName": n, "queryLines": [q]} for n, q in DATASETS.items()],
            "pages": [{"name": "forecast", "displayName": "Forecast", "pageType": "PAGE_TYPE_CANVAS", "layout": layout}],
            "uiSettings": {"theme": {"widgetHeaderAlignment": "ALIGNMENT_UNSPECIFIED"}}}
    return dash


def trash_existing(w, name):
    """Idempotency: trash any dashboard already published under this display name
    so re-running setup refreshes in place instead of stacking up duplicates."""
    trashed = 0
    for d in w.lakeview.list():
        if d.display_name == name and getattr(d, "lifecycle_state", None) != "TRASHED":
            w.lakeview.trash(dashboard_id=d.dashboard_id)
            trashed += 1
    if trashed:
        print(f"  • trashed {trashed} existing '{name}' dashboard(s) before rebuild")


def main():
    if not WAREHOUSE:
        raise RuntimeError("warehouse id is required — pass --warehouse-id or set RFH_WAREHOUSE_ID.")
    print("Testing queries…")
    test_queries()
    dash = build()

    from databricks.sdk.service.dashboards import Dashboard

    w = get_workspace_client()
    # Publish into the current user's home folder (portable — no hardcoded path).
    parent = f"/Users/{w.current_user.me().user_name}"

    # Idempotent: remove any prior copy before creating the fresh one.
    trash_existing(w, DASH_NAME)

    created = w.lakeview.create(dashboard=Dashboard(
        display_name=DASH_NAME,
        warehouse_id=WAREHOUSE,
        parent_path=parent,
        serialized_dashboard=json.dumps(dash),
    ))
    did = created.dashboard_id
    w.lakeview.publish(dashboard_id=did, embed_credentials=True, warehouse_id=WAREHOUSE)
    print(f"\nDASHBOARD_ID: {did}")
    print("→ Set RFH_DASHBOARD_ID to this value in app.yaml (or the app's env) to embed it.")


if __name__ == "__main__":
    main()
