"""Agent status card — larger, scannable, with live progress + a result line."""
from dash import html

ICON_BG = {
    "coral": ("var(--coral-light)", "var(--coral)"),
    "navy": ("#EEF1FA", "var(--navy)"),
    "gold": ("var(--gold-light)", "var(--gold)"),
    "green": ("var(--green-light)", "var(--green)"),
    "purple": ("#F4F0FA", "#7B5CC8"),
    "teal": ("#E6F4F4", "#1F8A8A"),
}
STATUS_BADGE = {"live": ("Live", "badge-live"), "alert": ("Alert", "badge-alert"),
                "idle": ("Idle", "badge-idle"), "running": ("Running", "badge-run"),
                "success": ("Ready", "badge-live"), "failed": ("Error", "badge-alert")}
DOT = {"done": "sd", "active": "sa", "pending": "sp", "alert": "sx"}


def _badge(status):
    label, cls = STATUS_BADGE.get(status, ("Idle", "badge-idle"))
    return html.Span(label, className=f"ph-badge {cls}", style={"marginLeft": "auto"})


MAX_STEPS = 4  # keep cards compact regardless of how many steps an agent has


def agent_card(agent_id, meta, run=None, result=None, can_draft=False):
    bg, fg = ICON_BG.get(meta["color"], ICON_BG["navy"])
    status = run["status"] if run else meta.get("status_hint", "idle")
    is_running = status == "running"

    # step rows: live run state if present, else seeded static
    if run and run.get("steps"):
        all_steps = [(s.get("label", s.get("id")), s.get("status", "pending")) for s in run["steps"]]
    else:
        seed = {"live": "active", "alert": "alert"}.get(status)
        all_steps = []
        for i, (sid, lbl) in enumerate(meta["steps"]):
            st = "done"
            if seed and i == 2:
                st = seed
            elif seed and i >= 3:
                st = "pending"
            all_steps.append((lbl, st))

    total = len(all_steps)
    done = sum(1 for _, st in all_steps if st == "done")
    active_idx = next((i for i, (_, st) in enumerate(all_steps) if st == "active"), done)
    # show a 4-row window centered on the active step so progress is always visible
    start = max(0, min(active_idx - 1, total - MAX_STEPS)) if total > MAX_STEPS else 0
    shown = all_steps[start:start + MAX_STEPS]
    step_rows = [html.Div([html.Div(className=f"sdot {DOT.get(st,'sp')}"), html.Span(lbl)],
                          className="srow") for lbl, st in shown]
    if total > MAX_STEPS:
        step_rows.append(html.Div(f"{done}/{total} steps complete", className="srow muted"))

    # result / progress line (kept short)
    if is_running:
        foot = html.Div([html.I(className="ti ti-loader-2 spin"),
                         html.Span(f"Running · step {min(active_idx + 1, total)} of {total}…")],
                        className="agent-result running")
    elif result:
        foot = html.Div([html.I(className="ti ti-circle-check"), html.Span(result)],
                        className="agent-result ok")
    else:
        foot = html.Div([html.I(className="ti ti-clock"), html.Span("Idle — ready to run")],
                        className="agent-result muted")

    if can_draft:
        primary = html.Button([html.I(className="ti ti-file-text"), " Draft report"],
                              id={"type": "agent-draft", "agent": agent_id}, className="tbtn primary",
                              style={"flex": "1"})
    else:
        primary = html.Button([html.I(className="ti ti-player-play-filled"), " Trigger"],
                              id={"type": "agent-trigger", "agent": agent_id}, className="tbtn primary",
                              disabled=is_running, style={"flex": "1"})

    return html.Div([
        html.Div([
            html.Div(html.I(className=f"ti {meta['icon']}"), className="agent-ico",
                     style={"background": bg, "color": fg}),
            html.Div([
                html.Div(meta["name"], className="agent-nm"),
                html.Div(meta["schedule_label"], className="agent-st"),
            ]),
            _badge(status),
        ], className="agent-hdr"),
        html.Div(step_rows, className="step-list"),
        foot,
        html.Div([
            primary,
            html.Button([html.I(className="ti ti-eye"), " View output"],
                        id={"type": "agent-details", "agent": agent_id}, className="tbtn"),
        ], className="agent-actions"),
    ], className="agent-card" + (" running" if is_running else ""))
