"""Reusable KPI card."""
from dash import html


def metric_card(label, value, delta=None, delta_cls="pos", delta_icon="ti-arrow-up-right",
                _id=None):
    children = [
        html.Div(label, className="kpi-label"),
        html.Div(value, className="kpi-val", id=_id) if _id else html.Div(value, className="kpi-val"),
    ]
    if delta is not None:
        children.append(html.Div([
            html.I(className=f"ti {delta_icon}", style={"fontSize": "11px"}),
            html.Span(delta),
        ], className=f"kpi-d {delta_cls}"))
    return html.Div(children, className="kpi")
