"""Create the Fund Operations Lakeview dashboard programmatically.

Usage:
    python3 scripts/create_dashboard.py

Outputs the DASHBOARD_ID (consumed by post_deploy.py).
"""

import json
import os
import subprocess

PROFILE = os.environ.get("DATABRICKS_PROFILE", "")
WAREHOUSE_ID = os.environ.get("WAREHOUSE_ID", os.environ.get("DATABRICKS_WAREHOUSE_ID", ""))
CATALOG = os.environ.get("CATALOG_NAME", "fund_ops_demo_catalog")
SCHEMA = os.environ.get("SCHEMA_NAME", "fund_ops_demo")
FQ = f"{CATALOG}.{SCHEMA}"
GRADIENT = ["#0b6bcb", "#00a4ef", "#2dd4bf", "#f59e0b", "#ef4444", "#8b5cf6", "#10b981", "#64748b", "#e11d48", "#0ea5e9"]


def ds(name, display, sql):
    return {"name": name, "displayName": display, "query": sql}


def counter(name, dataset, field, title, pos):
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": {"datasetName": dataset, "fields": [{"name": field, "expression": f"`{field}`"}], "disaggregated": True}}], "spec": {"version": 2, "widgetType": "counter", "encodings": {"value": {"fieldName": field, "displayName": title}}, "frame": {"showTitle": True, "title": title}}}, "position": pos}


def pie_w(name, dataset, val, cat, title, pos):
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": {"datasetName": dataset, "fields": [{"name": val, "expression": f"`{val}`"}, {"name": cat, "expression": f"`{cat}`"}], "disaggregated": True}}], "spec": {"version": 3, "widgetType": "pie", "encodings": {"angle": {"fieldName": val, "scale": {"type": "quantitative"}, "displayName": val}, "color": {"fieldName": cat, "scale": {"type": "categorical"}, "displayName": cat}}, "frame": {"showTitle": True, "title": title}}}, "position": pos}


def multiline(name, dataset, x, yfields, title, pos, colors=None):
    fields = [{"name": x, "expression": f"`{x}`"}]
    yf = []
    for f in yfields:
        fields.append({"name": f["f"], "expression": f"`{f['f']}`"})
        yf.append({"fieldName": f["f"], "displayName": f["l"]})
    spec = {"version": 3, "widgetType": "line", "encodings": {"x": {"fieldName": x, "scale": {"type": "categorical"}, "displayName": "Date"}, "y": {"scale": {"type": "quantitative"}, "fields": yf}}, "frame": {"showTitle": True, "title": title}}
    if colors:
        spec["mark"] = {"colors": colors}
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": {"datasetName": dataset, "fields": fields, "disaggregated": True}}], "spec": spec}, "position": pos}


def bar_color(name, dataset, x, y, color, title, pos):
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": {"datasetName": dataset, "fields": [{"name": x, "expression": f"`{x}`"}, {"name": y, "expression": f"`{y}`"}, {"name": color, "expression": f"`{color}`"}], "disaggregated": True}}], "spec": {"version": 3, "widgetType": "bar", "encodings": {"x": {"fieldName": x, "scale": {"type": "categorical"}, "displayName": x}, "y": {"fieldName": y, "scale": {"type": "quantitative"}, "displayName": y}, "color": {"fieldName": color, "scale": {"type": "categorical"}, "displayName": color}}, "frame": {"showTitle": True, "title": title}}}, "position": pos}


def bar_simple(name, dataset, x, y, title, pos, sort_desc=False):
    xscale = {"type": "categorical"}
    if sort_desc:
        xscale["sort"] = {"by": "y-reversed"}
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": {"datasetName": dataset, "fields": [{"name": x, "expression": f"`{x}`"}, {"name": y, "expression": f"`{y}`"}], "disaggregated": True}}], "spec": {"version": 3, "widgetType": "bar", "encodings": {"x": {"fieldName": x, "scale": xscale, "displayName": x}, "y": {"fieldName": y, "scale": {"type": "quantitative"}, "displayName": y}, "label": {"show": False}}, "frame": {"showTitle": True, "title": title}}}, "position": pos}


def table_w(name, dataset, cols, title, pos):
    fields = [{"name": c["f"], "expression": f"`{c['f']}`"} for c in cols]
    col_enc = [{"fieldName": c["f"], "displayName": c["t"]} for c in cols]
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": {"datasetName": dataset, "fields": fields, "disaggregated": True}}], "spec": {"version": 2, "widgetType": "table", "encodings": {"columns": col_enc}, "frame": {"showTitle": True, "title": title}}}, "position": pos}


def main():
    datasets = [
        ds("nav_kpis", "NAV KPIs", f"SELECT ROUND(SUM(nav_usd) / 1e9, 1) AS total_nav_b, COUNT(*) AS fund_count, ROUND(AVG(ABS(nav_diff_bps)), 2) AS avg_abs_diff_bps FROM {FQ}.vw_fund_ops_summary"),
        ds("break_kpis", "Break KPIs", f"SELECT SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks, SUM(CASE WHEN status = 'escalated' THEN 1 ELSE 0 END) AS escalated_breaks, ROUND(100.0 * SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN status IN ('auto_resolved','resolved') THEN 1 ELSE 0 END), 0), 1) AS machine_resolution_pct FROM {FQ}.recon_breaks"),
        ds("nav_by_fund", "NAV by Fund", f"SELECT fund_name, ROUND(nav_usd / 1e9, 2) AS nav_b, ROUND(nav_diff_bps, 1) AS nav_diff_bps, recon_status FROM {FQ}.vw_fund_ops_summary ORDER BY nav_b DESC"),
        ds("break_trend", "Break Trend", f"SELECT CAST(as_of_date AS STRING) AS as_of_date, COUNT(*) AS total_breaks, SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) AS ai_resolved, SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks FROM {FQ}.recon_breaks GROUP BY as_of_date ORDER BY as_of_date"),
        ds("break_by_type", "Breaks by Type", f"SELECT as_of_date, break_type, COUNT(*) AS break_count FROM {FQ}.recon_breaks WHERE as_of_date >= DATE_SUB((SELECT MAX(as_of_date) FROM {FQ}.recon_breaks), 30) GROUP BY as_of_date, break_type ORDER BY as_of_date"),
        ds("break_type_mix", "Break Type Mix", f"SELECT break_type, COUNT(*) AS break_count FROM {FQ}.recon_breaks GROUP BY break_type ORDER BY break_count DESC"),
        ds("attribution", "Active Return by Fund", f"SELECT fund_name, ROUND(active_bps, 1) AS active_bps FROM {FQ}.vw_attribution_summary WHERE period = (SELECT MAX(period) FROM {FQ}.vw_attribution_summary) ORDER BY active_bps DESC"),
        ds("fund_detail", "Fund Detail", f"SELECT fund_name, strategy, custodian_name, ROUND(nav_usd / 1e9, 2) AS nav_b, ROUND(nav_diff_bps, 1) AS diff_bps, open_breaks, escalated_breaks, recon_status FROM {FQ}.vw_fund_ops_summary ORDER BY nav_b DESC"),
    ]

    page = {"name": "overview", "displayName": "Fund Operations Overview", "layout": []}
    y = 0

    page["layout"].append(counter("k1", "nav_kpis", "total_nav_b", "Total NAV ($B)", {"x": 0, "y": y, "width": 1, "height": 2}))
    page["layout"].append(counter("k2", "nav_kpis", "fund_count", "Funds", {"x": 1, "y": y, "width": 1, "height": 2}))
    page["layout"].append(counter("k3", "nav_kpis", "avg_abs_diff_bps", "Avg |NAV Diff| (bps)", {"x": 2, "y": y, "width": 1, "height": 2}))
    page["layout"].append(counter("k4", "break_kpis", "open_breaks", "Open Breaks", {"x": 3, "y": y, "width": 1, "height": 2}))
    page["layout"].append(counter("k5", "break_kpis", "escalated_breaks", "Escalated", {"x": 4, "y": y, "width": 1, "height": 2}))
    page["layout"].append(counter("k6", "break_kpis", "machine_resolution_pct", "AI Resolution %", {"x": 5, "y": y, "width": 1, "height": 2}))
    y += 2

    page["layout"].append(bar_simple("b1", "nav_by_fund", "fund_name", "nav_b", "NAV by Fund ($B)", {"x": 0, "y": y, "width": 3, "height": 5}, sort_desc=True))
    page["layout"].append(multiline("t1", "break_trend", "as_of_date", [
        {"f": "total_breaks", "l": "Total Breaks"}, {"f": "ai_resolved", "l": "AI Resolved"}, {"f": "open_breaks", "l": "Open"}
    ], "Reconciliation Break Trend", {"x": 3, "y": y, "width": 3, "height": 5}, ["#0b6bcb", "#10b981", "#ef4444"]))
    y += 5

    page["layout"].append(pie_w("p1", "break_type_mix", "break_count", "break_type", "Break Type Mix", {"x": 0, "y": y, "width": 2, "height": 5}))
    page["layout"].append(bar_color("b2", "break_by_type", "as_of_date", "break_count", "break_type", "Breaks by Type (last 30 days)", {"x": 2, "y": y, "width": 4, "height": 5}))
    y += 5

    page["layout"].append(bar_simple("b3", "attribution", "fund_name", "active_bps", "Active Return by Fund (bps, latest month)", {"x": 0, "y": y, "width": 3, "height": 5}, sort_desc=True))
    page["layout"].append(table_w("ft1", "fund_detail", [
        {"f": "fund_name", "t": "Fund"}, {"f": "strategy", "t": "Strategy"}, {"f": "custodian_name", "t": "Custodian"},
        {"f": "nav_b", "t": "NAV ($B)"}, {"f": "diff_bps", "t": "Diff (bps)"},
        {"f": "open_breaks", "t": "Open"}, {"f": "escalated_breaks", "t": "Escalated"}, {"f": "recon_status", "t": "Status"}
    ], "Fund Operations Detail", {"x": 3, "y": y, "width": 3, "height": 5}))

    dashboard = {
        "datasets": datasets,
        "pages": [page],
        "uiSettings": {"theme": {"visualizationColors": GRADIENT, "widgetHeaderAlignment": "LEFT"}, "applyModeEnabled": False}
    }

    me_result = subprocess.run(
        ["databricks", "current-user", "me", "--profile", PROFILE, "--output", "json"],
        capture_output=True, text=True,
    )
    me = json.loads(me_result.stdout)["userName"]

    display_name = "Fund Operations Dashboard"
    serialized = json.dumps(dashboard)

    existing_id = None
    list_result = subprocess.run(
        ["databricks", "api", "get", "/api/2.0/lakeview/dashboards", "--profile", PROFILE],
        capture_output=True, text=True,
    )
    if list_result.returncode == 0:
        try:
            for d in json.loads(list_result.stdout).get("dashboards", []):
                if d.get("display_name") == display_name:
                    existing_id = d["dashboard_id"]
                    break
        except (json.JSONDecodeError, KeyError):
            pass

    if existing_id:
        print(f"  Dashboard '{display_name}' already exists ({existing_id}) — updating...")
        subprocess.run(
            ["databricks", "api", "patch", f"/api/2.0/lakeview/dashboards/{existing_id}",
             "--profile", PROFILE, "--json", json.dumps({
                 "display_name": display_name, "serialized_dashboard": serialized,
             })],
            capture_output=True, text=True,
        )
        dashboard_id = existing_id
    else:
        result = subprocess.run(
            ["databricks", "api", "post", "/api/2.0/lakeview/dashboards",
             "--profile", PROFILE, "--json", json.dumps({
                 "display_name": display_name,
                 "warehouse_id": WAREHOUSE_ID,
                 "parent_path": f"/Users/{me}",
                 "serialized_dashboard": serialized,
             })],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            print(f"ERROR: {result.stderr[:500]}")
            return
        resp = json.loads(result.stdout)
        dashboard_id = resp["dashboard_id"]

    print(f"Dashboard {'updated' if existing_id else 'created'}: {dashboard_id}")

    subprocess.run(
        ["databricks", "api", "post", f"/api/2.0/lakeview/dashboards/{dashboard_id}/published",
         "--profile", PROFILE,
         "--json", json.dumps({"warehouse_id": WAREHOUSE_ID, "embed_credentials": True})],
        capture_output=True, text=True,
    )

    subprocess.run(
        ["databricks", "api", "put", f"/api/2.0/permissions/dashboards/{dashboard_id}",
         "--profile", PROFILE,
         "--json", json.dumps({"access_control_list": [{"group_name": "users", "permission_level": "CAN_RUN"}]})],
        capture_output=True, text=True,
    )

    print(f"\nDASHBOARD_ID={dashboard_id}")


if __name__ == "__main__":
    main()
