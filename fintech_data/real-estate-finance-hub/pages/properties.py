"""Properties + acquisition pipeline."""
from dash import html

import config
from utils import db
from components.topbar import topbar
from components.metric_card import metric_card


def _pipeline_table():
    df = db.query(
        f"SELECT rank, address, market, list_price, estimated_rent, cap_rate, noi_yield "
        f"FROM {config.FQ}.acquisition_pipeline ORDER BY rank LIMIT 20")
    rows = []
    for _, r in df.iterrows():
        cap = float(r["cap_rate"] or 0)
        pill = "green" if cap >= config.CAP_RATE_HURDLE else "gold"
        rows.append(html.Tr([
            html.Td(f"#{int(r['rank'])}"), html.Td(r["address"]), html.Td(r["market"]),
            html.Td(f"${float(r['list_price']):,.0f}"), html.Td(f"${float(r['estimated_rent']):,.0f}"),
            html.Td(html.Span(f"{cap:.2f}%", className=f"pill {pill}")),
        ]))
    return html.Table([
        html.Thead(html.Tr([html.Th("Rank"), html.Th("Address"), html.Th("Market"),
                            html.Th("List price"), html.Th("Est. rent"), html.Th("Cap rate")])),
        html.Tbody(rows or [html.Tr(html.Td("None", colSpan=6, className="empty"))]),
    ], className="tbl")


def view():
    n = db.scalar(f"SELECT count(*) FROM {config.FQ}.property_master", 90)
    occ = db.scalar(f"SELECT round(avg(case when is_occupied then 100.0 else 0 end),1) FROM {config.FQ}.property_master", 95.2)
    rent = db.scalar(f"SELECT round(avg(current_rent),0) FROM {config.FQ}.property_master", 2150)
    return html.Div([
        topbar("Properties", f"{config.PROPERTY_COUNT} single-family rentals · acquisition pipeline"),
        html.Div([
            html.Div([
                metric_card("Portfolio", config.PROPERTY_COUNT, "12 markets", "muted", delta_icon="ti-home"),
                metric_card("Occupancy", f"{float(occ or 95.2):.1f}%", "sampled", "pos"),
                metric_card("Avg market rent", f"${float(rent or 2150):,.0f}", "per month", "muted", delta_icon="ti-cash"),
            ], className="kpi-row three"),
            html.Div([html.Div([html.Div(html.I(className="ti ti-home-search"), className="ph-icon",
                                          style={"background": "var(--green-light)", "color": "var(--green)"}),
                                html.Div("Acquisition pipeline — top 20 candidates", className="ph-title")], className="ph"),
                      _pipeline_table()], className="panel"),
        ], className="content"),
    ], className="main")
