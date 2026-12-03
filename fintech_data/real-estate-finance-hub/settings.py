"""Runtime, in-app overrides for branding + theme (the "Demo settings" panel).

The top-right badge opens a panel that lets a presenter rename the persona / app
/ company and recolor the whole UI live, with no redeploy. Overrides layer on
top of the env/config defaults and are applied by mutating ``config.BRAND`` and
``config.COLORS`` **in place** — so every module that did ``from config import
BRAND`` sees the change — then persisted to a small JSON file so they survive an
app reload. "Reset" restores the pristine deploy-time values.
"""
import os
import json
import copy
import threading

import config

# Writable path (source dir is read-only inside a Databricks App; /tmp is fine).
_PATH = os.environ.get("DEMO_SETTINGS_PATH", "/tmp/finance_hub_demo_settings.json")
_LOCK = threading.Lock()

# Pristine env/config snapshot captured once at import — this is what Reset restores.
_DEFAULT_BRAND = copy.deepcopy(config.BRAND)
_DEFAULT_COLORS = copy.deepcopy(config.COLORS)

# Brand fields the UI exposes for editing.
EDITABLE = ("persona_name", "persona_role", "app_name", "company_name", "tagline")

# Accent presets shown as swatches (label → base accent hex).
PRESETS = {
    "coral":  "#E8623A",   # Vantage default
    "blue":   "#2F6BFF",
    "teal":   "#0E8C86",
    "green":  "#2A7A55",
    "purple": "#6D5AE6",
    "gold":   "#C8972A",
    "slate":  "#4A5A78",
}


# ── color helpers ────────────────────────────────────────────────────────────
def _clamp(x):
    return max(0, min(255, int(round(x))))


def _hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _rgb2hex(rgb):
    return "#%02X%02X%02X" % tuple(_clamp(c) for c in rgb)


def _mix(hex_a, hex_b, t):
    a, b = _hex2rgb(hex_a), _hex2rgb(hex_b)
    return _rgb2hex(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)))


def _lighten(h, t):
    return _mix(h, "#FFFFFF", t)


def _darken(h, t):
    return _mix(h, "#000000", t)


def palette_from_accent(accent):
    """Derive the coral-family shades config.COLORS uses from a single accent."""
    return {
        "coral":       accent,
        "coral2":      _lighten(accent, 0.12),
        "coral_light": _lighten(accent, 0.90),
    }


def css_vars_from_accent(accent):
    """CSS custom properties pushed to :root for an instant client-side theme swap."""
    return {
        "--coral":       accent,
        "--coral-hover": _lighten(accent, 0.12),
        "--coral2":      _lighten(accent, 0.12),
        "--coral-light": _lighten(accent, 0.90),
        "--coral-text":  _darken(accent, 0.38),
    }


# ── apply / persist ───────────────────────────────────────────────────────────
def _initials(name):
    parts = [w for w in (name or "").split() if w]
    return ("".join(w[0] for w in parts[:2]).upper()) or ""


def _recompute_brand(b):
    """Re-derive the convenience strings config.py builds from base brand fields."""
    ini = _initials(b.get("persona_name", ""))
    if ini:
        b["persona_initials"] = ini
    b["company_upper"] = (b.get("company_name") or "").upper()
    b["persona_role_line"] = f"{b['persona_role']} · {b['company_name']}"
    b["prepared_by"] = f"{b['persona_name']}, {b['persona_role']}"
    b["assistant_name"] = f"{b['app_short']} AI"


def _apply(brand_over, accent):
    """Reset to defaults, then layer the given overrides on top (in place)."""
    config.BRAND.clear()
    config.BRAND.update(copy.deepcopy(_DEFAULT_BRAND))
    for k, v in (brand_over or {}).items():
        if v:  # ignore blanks so a cleared field falls back to the default
            config.BRAND[k] = v
    _recompute_brand(config.BRAND)

    config.COLORS.clear()
    config.COLORS.update(copy.deepcopy(_DEFAULT_COLORS))
    if accent:
        config.COLORS.update(palette_from_accent(accent))


def current():
    """Current state for the UI store: editable fields, accent, and CSS vars."""
    accent = config.COLORS.get("coral", _DEFAULT_COLORS["coral"])
    return {
        "brand": {k: config.BRAND.get(k) for k in EDITABLE},
        "accent": accent,
        "css_vars": css_vars_from_accent(accent),
    }


def _save():
    try:
        with open(_PATH, "w") as f:
            json.dump({"brand": {k: config.BRAND.get(k) for k in EDITABLE},
                       "accent": config.COLORS.get("coral")}, f)
    except OSError:
        pass


def update(brand_over, accent):
    with _LOCK:
        _apply(brand_over, accent)
        _save()
    return current()


def reset():
    with _LOCK:
        _apply({}, _DEFAULT_COLORS.get("coral"))
        try:
            os.remove(_PATH)
        except OSError:
            pass
    return current()


def _load():
    """Re-apply persisted overrides on process start so they survive a reload."""
    try:
        with open(_PATH) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return
    _apply(d.get("brand"), d.get("accent"))


_load()
