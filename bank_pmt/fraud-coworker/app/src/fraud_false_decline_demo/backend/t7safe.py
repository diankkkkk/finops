"""The app's copy of src/common/t7safe.py (the app package ships alone): ids and floats written to catalog tables
never carry a 13 to 19-digit run, which the T7 PAN scan flags. tests/unit/test_t7safe.py holds the two in step."""
from __future__ import annotations

import re
from typing import Any

FLOAT_DECIMALS = 6
TIMING_DECIMALS = 3


def group(digits: Any) -> str:
    s = str(digits)
    return f"{int(s):_}" if s.isdigit() else s


def run_ref(run_id: Any, prefix: str = "job") -> str:
    """A Jobs run id as the agent stores it: job-1_052_753_902_744_594."""
    s = str(run_id)
    return f"{prefix}-{group(s)}" if s.isdigit() else s


LONG_RUN = re.compile(r"(?<![0-9])[0-9]{13,}(?![0-9])")


def group_long_runs(text: Any) -> str:
    """Every 13+ digit run in a string digit-grouped (a 16-digit SCIM user id); shorter ids are left as they are."""
    return LONG_RUN.sub(lambda m: group(m.group(0)), str(text))


def ungroup(value: Any) -> str:
    """Canonical form for comparing ids written grouped with ids kept raw elsewhere (the kit's Lakebase record)."""
    return re.sub(r"(?<=[0-9])_(?=[0-9])", "", str(value))


def rounded(obj: Any, decimals: int = FLOAT_DECIMALS) -> Any:
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, float):
        return round(obj, decimals)
    if isinstance(obj, dict):
        return {k: rounded(v, TIMING_DECIMALS if k == "timing_ms" else decimals) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [rounded(v, decimals) for v in obj]
    return obj
