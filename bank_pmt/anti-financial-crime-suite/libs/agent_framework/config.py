"""Strict environment-variable configuration loader — fail-loud by design.

No `:-default` fallbacks: a missing variable aborts startup with the full list of
unresolved references, never a silent default (IMPLEMENTATION_PLAN.md §2, "Fail loud").
Shared by every module so the contract for required configuration is one place.
"""
from __future__ import annotations

import os
import re

_REF = re.compile(r"\$\{([A-Z0-9_]+)\}")


def resolve(template: str, env: dict[str, str] | None = None) -> str:
    """Resolve every ${VAR} in `template` from the environment.

    Collects ALL unresolved references and raises once with the complete list,
    rather than failing on the first — so a misconfigured deployment surfaces every
    missing variable in a single error.
    """
    source = env if env is not None else os.environ
    missing = sorted({name for name in _REF.findall(template) if name not in source})
    if missing:
        raise RuntimeError(
            "Unresolved required configuration variables: " + ", ".join(missing)
        )
    return _REF.sub(lambda m: source[m.group(1)], template)


def require(name: str, env: dict[str, str] | None = None) -> str:
    """Return a single required variable or fail loud if absent."""
    source = env if env is not None else os.environ
    if name not in source:
        raise RuntimeError(f"Required configuration variable not set: {name}")
    return source[name]
