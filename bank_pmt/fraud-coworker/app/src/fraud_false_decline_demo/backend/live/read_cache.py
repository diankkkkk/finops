"""The fraud tile's read-cache policy (GAPS P1-14, 2026-10-22): the per-route windows and the run-change map. The cache
itself is the kit's (`fins_coworker.mechanics.read_cache`: identity-keyed, stale-while-revalidate, invalidated by writes).

Every warehouse statement costs about a second, and the feed screen polls `/api/feed` and `/api/feed/summary` once a
second. A value read under one forwarded OBO token is only ever served to that same token; the app service principal
never stands in for a user.
"""

from __future__ import annotations

from fins_coworker.mechanics.read_cache import Window

# How old a served figure may be, per route. The feed polls each second; the aggregates change on a T4 run
# or a segment_metrics refresh, so a minute of staleness is invisible on the call. No window is longer than
# MAX_STALE_S: that bounds how long a revoked token's cached rows can still be served (review M3) and how long a
# write made outside the app (demo_reset, a T4 run, the data chain) can go unseen without an invalidate (L3).
MAX_STALE_S = 60.0
WINDOWS: dict[str, Window] = {
    "feed": Window(0.8, 10.0),
    "streaming": Window(2.0, 10.0),
    "authorization": Window(15.0, MAX_STALE_S),
    "comparison": Window(15.0, MAX_STALE_S),
    "source_matrix": Window(15.0, MAX_STALE_S),
    "cases": Window(15.0, MAX_STALE_S),
    "gate_rows": Window(15.0, MAX_STALE_S),
    "proposals": Window(2.0, 30.0),
    # CS-8: the person's /Me groups behind the roster role and the identity chip; group changes reach UC on their own
    # clock anyway. One /Me per person per minute, whichever of /api/me's reads asks first.
    "me": Window(60.0, MAX_STALE_S),
    # Lakebase routing rows, read as the app SP (shared, not OBO). Approve and a demo reset invalidate them.
    "routing": Window(2.0, 10.0),
    # The demo reset's status for one approver: a few seconds, and the menu polls it only while a reset is active.
    "reset_status": Window(3.0, 10.0),
    # The latest fraud_ops.injector_pick row (the beat 1 hero), read as the analyst for the chat's name lookup. A reset picks
    # again, so the demo-run watch drops it. Live 10/24: the route had no window and every read raised KeyError.
    "injector_pick": Window(15.0, MAX_STALE_S),
    # The status of the proposal the agent's latest run drafted, for the spend tile's run line. An approval invalidates
    # "proposals" and this route both.
    "agent_run_proposal_status": Window(5.0, 30.0),
    # The override records beside the proposals (issue #89). An override invalidates this route at once.
    "overrides": Window(2.0, 30.0),
    # Per-presenter runs, presenter view: whether the signed-in person has an open run, and which. Start my run and an
    # approval invalidate it; the 30 s bound is how late an expired run can still be shown as open. The page's first
    # load asks for it once, not on every poll.
    "my_run": Window(30.0, 30.0),
    # The run the screens show (the caller's own open run, or the join's): the shorter bound it has always had.
    "my_open_run": Window(5.0, 30.0),
    # The caller's own join (Join a run), the same 30 s bound. Join a run invalidates it.
    "my_join": Window(30.0, 30.0),
}

# The run ids the cached reads depend on, and the routes each run change drops at once (the kit's RunWatch).
# `champion` is the T4 run the matrix, cases and gate rows come from; `demo` is the demo reset's run, which restarts the
# feed and the routing.
INVALIDATES: dict[str, tuple[str, ...]] = {
    "champion": ("source_matrix", "cases", "gate_rows"),
    "demo": ("feed", "authorization", "proposals", "routing", "comparison", "injector_pick", "agent_run_proposal_status"),
}
