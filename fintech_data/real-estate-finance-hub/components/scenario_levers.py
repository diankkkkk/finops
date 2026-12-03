"""Interactive lever sliders (revenue + expense) and the NL scenario input."""
from dash import html, dcc

REVENUE_LEVERS = [
    {"id": "annual_growth_rate", "label": "Annual growth rate", "min": -5, "max": 30, "default": 12,
     "step": 1, "fmt": "%", "desc": "Projected YoY rental revenue growth across the portfolio"},
    {"id": "occupancy_change", "label": "Occupancy rate change", "min": -5, "max": 5, "default": 0,
     "step": 0.5, "fmt": "pp", "desc": "Change in portfolio-wide occupancy vs current 95.2% baseline"},
    {"id": "rent_escalation", "label": "Rent escalation", "min": 0, "max": 10, "default": 3,
     "step": 0.5, "fmt": "%", "desc": "Avg rent increase on renewals and new leases above CPI"},
]
EXPENSE_LEVERS = [
    {"id": "maintenance_cost_change", "label": "Maintenance cost change", "min": -15, "max": 20, "default": 5,
     "step": 1, "fmt": "%", "desc": "Change in property maintenance and repair spend per unit"},
    {"id": "ga_efficiency", "label": "G&A efficiency", "min": 0, "max": 25, "default": 0,
     "step": 1, "fmt": "% savings", "desc": "Overhead reduction from shared services and automation"},
    {"id": "capex_per_property", "label": "CapEx per property", "min": -20, "max": 20, "default": 0,
     "step": 1, "fmt": "%", "desc": "Renovation and improvement spend vs current $4,200/unit avg"},
]
ALL_LEVERS = REVENUE_LEVERS + EXPENSE_LEVERS
LEVER_DEFAULTS = {l["id"]: l["default"] for l in ALL_LEVERS}


def fmt_value(lever, v):
    if lever["fmt"] == "% savings":
        return f"{v:g}% savings"
    sign = "+" if v >= 0 else ""
    return f"{sign}{v:g}{lever['fmt']}"


def _lever(lever, value, expense=False):
    return html.Div([
        html.Div([
            html.Span(lever["label"], className="lname"),
            html.Span(fmt_value(lever, value), className="lval",
                      id={"type": "lever-val", "id": lever["id"]}),
        ], className="lrow"),
        dcc.Slider(
            id={"type": "lever", "id": lever["id"]},
            min=lever["min"], max=lever["max"], step=lever["step"], value=value,
            marks=None, tooltip={"placement": "bottom", "always_visible": False},
            updatemode="mouseup",
        ),
        html.Div(lever["desc"], className="ldesc"),
    ], className="lever exp" if expense else "lever")


def lever_panels(values=None):
    values = {**LEVER_DEFAULTS, **(values or {})}
    rev = html.Div([
        html.Div([
            html.Div(html.I(className="ti ti-adjustments"), className="ph-icon",
                     style={"background": "var(--coral-light)", "color": "var(--coral)"}),
            html.Span("Revenue levers", className="ph-title"),
            html.Span("Live", className="ph-badge badge-live"),
        ], className="ph"),
        *[_lever(l, values[l["id"]]) for l in REVENUE_LEVERS],
    ], className="panel")
    exp = html.Div([
        html.Div([
            html.Div(html.I(className="ti ti-adjustments"), className="ph-icon",
                     style={"background": "#EEF1FA", "color": "var(--navy)"}),
            html.Span("Expense levers", className="ph-title"),
            html.Span("Live", className="ph-badge badge-live"),
        ], className="ph"),
        *[_lever(l, values[l["id"]], expense=True) for l in EXPENSE_LEVERS],
    ], className="panel")
    return html.Div([rev, exp], className="col-left")


def nl_panel():
    """Natural-language scenario box (rendered at the top of the Scenarios page)."""
    return html.Div([
        html.Div([
            html.Div(html.I(className="ti ti-message-chatbot"), className="ph-icon",
                     style={"background": "var(--gold-light)", "color": "var(--gold)"}),
            html.Span("Model a scenario in plain English", className="ph-title"),
            html.Span("AI", className="ph-badge badge-run"),
        ], className="ph"),
        dcc.Textarea(id="nl-scenario-input", className="chat-input", rows=2,
                     style={"width": "100%"},
                     placeholder="e.g. 'What if occupancy drops 2pp and maintenance rises 10%?' — "
                                 "this adjusts the levers below and reprojects the outcome."),
        html.Button([html.I(className="ti ti-wand"), " Apply with AI"], id="nl-apply",
                    className="tbtn primary", style={"marginTop": "8px"}),
        html.Div(id="nl-status", className="ldesc", style={"marginTop": "6px"}),
    ], className="panel")
