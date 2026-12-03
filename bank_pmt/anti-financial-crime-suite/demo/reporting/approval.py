"""The approval swimlane — a real workflow state machine, not a picture (spec §Scene 5 build note).

Reads the 8 seeded steps from ``reporting_demo.approval_steps``. Recording the committee decision at
step 5 writes a real approval row (actor, decision, both timestamps) and advances steps 6 (File SAR)
and 7 (Exit sequencing) to complete — genuine state transitions with real timestamps, so a stakeholder
who queries the table sees the advance actually happened.

Two branches are modelled as metadata (return-for-evidence, close-without-filing): drawn on the
swimlane, never taken. The FinCEN 30-day clock is computed from the detection business day.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

# both branches are drawn on the swimlane but never taken (spec §Scene 5)
BRANCHES = [
    {"from_seq": 4, "to_seq": 2, "label": "return for evidence", "taken": False},
    {"from_seq": 5, "to_seq": None, "label": "close without filing", "taken": False},
]
DETECTION_BUSINESS_DAY = 169   # FinCEN 30-day clock starts here
FINCEN_DEADLINE_DAYS = 30


class Approval:
    def __init__(self, settings, sql_runner):
        self.settings = settings
        self.sql = sql_runner
        self.t = settings.t

    def state(self, case_id: str) -> dict[str, Any]:
        rows = self.sql(
            f"SELECT step_seq, lane, step_name, role, step_state, actor, decision, "
            f"CAST(business_ts AS STRING) AS business_ts, sla_hours "
            f"FROM {self.t('approval_steps')} WHERE case_id = :cid ORDER BY step_seq",
            [{"name": "cid", "value": case_id, "type": "STRING"}])
        # the SQL API returns every value as a string — coerce step_seq to int so seq comparisons work
        steps = [dict(r) | {"step_seq": int(r["step_seq"])} for r in rows]
        # the FinCEN clock — business day today relative to detection (demo sits at day 172 = day 3 of 30)
        current_business_day = 172
        day_of = current_business_day - DETECTION_BUSINESS_DAY
        return {
            "case_id": case_id,
            "steps": steps,
            "branches": BRANCHES,
            "awaiting_seq": next((s["step_seq"] for s in steps if s["step_state"] == "awaiting"), None),
            "fincen_clock": {"day_of": day_of, "deadline_days": FINCEN_DEADLINE_DAYS,
                             "detection_business_day": DETECTION_BUSINESS_DAY,
                             "pct": round(100 * day_of / FINCEN_DEADLINE_DAYS)},
        }

    def record(self, case_id: str, seq: int, decision: str, actor: str) -> list[dict[str, Any]]:
        """Record a decision at step `seq`, advance the chain, return the steps that changed.

        Committee approval at step 5 advances 6 (File SAR) and 7 (Exit sequencing). This writes real
        rows with real timestamps — clicking is a state transition, not a CSS class flip.
        """
        advanced = self._advance_set(seq, decision)
        changed = []
        now_ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for s, role_actor, dec in advanced:
            self.sql(
                f"UPDATE {self.t('approval_steps')} SET step_state='complete', actor=:actor, "
                f"decision=:dec, business_ts=TIMESTAMP'{now_ts}', wall_ts=current_timestamp() "
                f"WHERE case_id=:cid AND step_seq=:seq",
                [{"name": "actor", "value": role_actor, "type": "STRING"},
                 {"name": "dec", "value": dec, "type": "STRING"},
                 {"name": "cid", "value": case_id, "type": "STRING"},
                 {"name": "seq", "value": str(s), "type": "INT"}])
            changed.append({"seq": s, "actor": role_actor, "decision": dec})
        return changed

    def _advance_set(self, seq: int, decision: str) -> list[tuple[int, str, str]]:
        """Which steps complete when `seq` is decided. Committee (5) cascades to 6 and 7."""
        if seq == 5 and decision in ("approve", "approved", "file"):
            return [(5, "SAR Review Committee", "approved — file SAR"),
                    (6, "BSA Officer", "filed to FinCEN"),
                    (7, "Relationship Ops", "exit sequenced after filing")]
        # any other step: just complete that one
        return [(seq, "actor", decision)]

    def reset(self, case_id: str) -> None:
        self.sql(
            f"UPDATE {self.t('approval_steps')} SET "
            f"step_state=CASE WHEN step_seq<=4 THEN 'complete' WHEN step_seq=5 THEN 'awaiting' "
            f"WHEN step_seq=8 THEN 'continuous' ELSE 'pending' END, "
            f"actor=CASE WHEN step_seq<=4 THEN role ELSE NULL END, "
            f"decision=CASE WHEN step_seq<=4 THEN 'approved' ELSE NULL END "
            f"WHERE case_id=:cid", [{"name": "cid", "value": case_id, "type": "STRING"}])
