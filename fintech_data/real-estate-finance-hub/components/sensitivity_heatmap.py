"""Monte Carlo sensitivity heatmap grid (growth × maintenance → net income delta)."""
from dash import html

GROWTH_ROWS = [8, 12, 16]
MAINT_COLS = [-10, -5, 0, 5, 10]


def _color(v, lo, hi):
    """Green (high) → neutral → coral (low) based on value position in [lo, hi]."""
    if hi == lo:
        t = 0.5
    else:
        t = (v - lo) / (hi - lo)
    t = max(0.0, min(1.0, t))
    if t >= 0.5:  # toward green
        k = (t - 0.5) * 2
        bg = f"rgba(42,122,85,{0.10 + 0.28 * k:.2f})"
        fg = "#1B5C3C"
    else:  # toward coral
        k = (0.5 - t) * 2
        bg = f"rgba(232,98,58,{0.08 + 0.24 * k:.2f})"
        fg = "#993C1D"
    return bg, fg


def sensitivity_heatmap(grid):
    flat = [v for row in grid for v in row]
    lo, hi = (min(flat), max(flat)) if flat else (0, 1)
    header = [html.Div("", className="heat-row-label")] + [
        html.Div(html.Span([f"Maint.", html.Br(), f"{'+' if m >= 0 else ''}{m}%"]),
                 className="heat-col-label", style={"textAlign": "center"}) for m in MAINT_COLS]
    cells = list(header)
    for gi, g in enumerate(GROWTH_ROWS):
        cells.append(html.Div([f"Growth", html.Br(), f"+{g}%"], className="heat-row-label",
                              style={"display": "flex", "alignItems": "center",
                                     "justifyContent": "flex-end", "paddingRight": "4px",
                                     "fontSize": "9px", "color": "var(--text3)"}))
        for v in grid[gi]:
            bg, fg = _color(v, lo, hi)
            cells.append(html.Div(f"{'+' if v >= 0 else ''}{v:.1f}", className="heat-cell",
                                  style={"background": bg, "color": fg}))
    return html.Div(cells, style={"display": "grid",
                                  "gridTemplateColumns": "60px repeat(5,1fr)", "gap": "3px"})
