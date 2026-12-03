"""Values the T7 PAN scan reads as safe (FR-15). T7 flags any run of 13 to 19 digits, so ids and floats that land in
catalog tables are written so they never carry one: Jobs run ids and user ids digit-grouped the gate-row way
(job-1_052_753_902_744_594), floats in JSON rounded (a full-precision float carries 15 or more fraction digits).
Grouping is lossless: int("1_052_753") reads it back."""
import re

LONG_RUN = re.compile(r"(?<![0-9])[0-9]{13,}(?![0-9])")
FLOAT_DECIMALS = 6
TIMING_DECIMALS = 3


def group(digits):
    """1052753902744594 -> 1_052_753_902_744_594; anything that is not all digits is returned as is."""
    s = str(digits)
    return f"{int(s):_}" if s.isdigit() else s


def run_ref(run_id, prefix="job"):
    """A Jobs run id as stored: job-1_052_753_902_744_594 (the gate_record.run_id form). Non-digit ids pass through."""
    s = str(run_id)
    return f"{prefix}-{group(s)}" if s.isdigit() else s


def group_long_runs(text):
    """Every 13+ digit run inside a string digit-grouped, for ids built into text (sm-..., run-seq)."""
    return LONG_RUN.sub(lambda m: group(m.group(0)), str(text))


def ungroup(value):
    """The canonical form of a stored id: underscores between digits removed (job-1_052 -> job-1052)."""
    return re.sub(r"(?<=[0-9])_(?=[0-9])", "", str(value))


def rounded(obj, decimals=FLOAT_DECIMALS):
    """Floats rounded at any depth of a JSON-shaped value; a timing_ms mapping to TIMING_DECIMALS."""
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, float):
        return round(obj, decimals)
    if isinstance(obj, dict):
        return {k: rounded(v, TIMING_DECIMALS if k == "timing_ms" else decimals) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [rounded(v, decimals) for v in obj]
    return obj
