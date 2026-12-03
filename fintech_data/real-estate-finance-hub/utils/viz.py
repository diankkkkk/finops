"""Shared Plotly styling helpers."""
import config

C = config.COLORS

BASE_LAYOUT = dict(
    margin=dict(l=8, r=8, t=8, b=8),
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, sans-serif", size=11, color=C["text2"]),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(size=10)),
    hoverlabel=dict(font_size=11, font_family="Inter"),
    xaxis=dict(gridcolor="#EFEBE4", zeroline=False, showline=False),
    yaxis=dict(gridcolor="#EFEBE4", zeroline=False, showline=False),
)


def styled(fig, height=240, **overrides):
    import copy
    layout = copy.deepcopy(BASE_LAYOUT)
    for k, v in overrides.items():
        if isinstance(v, dict) and isinstance(layout.get(k), dict):
            layout[k] = {**layout[k], **v}  # merge axis/legend dicts
        else:
            layout[k] = v
    fig.update_layout(height=height, **layout)
    return fig
