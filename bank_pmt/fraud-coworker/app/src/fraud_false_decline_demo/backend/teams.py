"""Teams by segment in the app (coworker parity, Spencer 2026-11-13). The rule is src/common/segments.py `team_of`
(the app package cannot import the bundle's src/; tests/test_teams.py pins the two together): the cross-border desk owns
X segments and the HERO cohort, the domestic desk D segments, and FALLBACK belongs to no team.

`TeamApprovers` maps a proposal's segments to the one team approver group whose Lakebase role writes them. Off (None)
when the deployment sets no team groups: one approvers group, as before."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

TEAMS = ("cross_border", "domestic")
TEAM_LETTER = {"cross_border": "X", "domestic": "D"}
HERO_CODE = "HERO"
FALLBACK_CODE = "FALLBACK"


def team_of(code: str | None) -> str | None:
    if code == HERO_CODE:
        return "cross_border"
    if not code or code == FALLBACK_CODE or len(code) < 4:
        return None
    return next((t for t, letter in TEAM_LETTER.items() if code[3] == letter), None)


def team_of_segments(codes: Iterable[str]) -> str | None:
    """The one team owning every code, or None when they span teams or include FALLBACK."""
    teams = {team_of(c) for c in codes}
    return next(iter(teams)) if len(teams) == 1 and None not in teams else None


@dataclass(frozen=True)
class TeamApprovers:
    cross_border: str
    domestic: str

    def group_for(self, segments: Iterable[str]) -> str | None:
        """The team approver group for these segments, or None when they span teams."""
        team = team_of_segments(segments)
        return None if team is None else getattr(self, team)
