"""Planted failure modes per gate (FR-11). A gate must fail on its plant before its real run
counts. `none` is the real run.
"""
PLANTS = {
    "T1": ("delay_60ms",),
    "T2": ("drop_reasons",),
    "T4": ("swap_scores", "inhouse_shuffled"),
    "T4P": ("non_champion",),
    "T4L": ("shift_window",),  # gate-2 AC-7: segment metrics on the validation window must fail the trace  # gate 2 A19 live replay parity: a non-champion scoring service version
    "T7": ("pan_row",),
    "RUNS": ("regrant_group", "auditor_writes", "quorum_one"),  # per-presenter runs: group write regranted; auditor hat given a write; one approval under a co-approver
}
NONE = "none"
ENV_VAR = "FRAUD_DEMO_PLANT"  # set only on the scratch endpoint, never on fraud-demo-scoring


def check(gate_id, plant):
    if plant != NONE and plant not in PLANTS[gate_id]:
        raise SystemExit(f"unknown plant {plant!r} for {gate_id}; expected none or one of {PLANTS[gate_id]}")
    return plant
