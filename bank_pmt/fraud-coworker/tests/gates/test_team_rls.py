"""Teams by segment, live half (coworker parity, Spencer 2026-11-13). Run after apply_grants_gate2 on a target that
sets the four team groups. In Lakebase, as each role inside a transaction that is always rolled back:

- the domestic approvers role's upsert of a cross-border routing row is refused by row-level security;
- the cross-border approvers role's upsert of the same row goes through (then rolls back, so routing is unchanged);
- the app and scoring service principal roles still read every routing row.

The test opens Lakebase as the deployer and assumes each role with SET LOCAL ROLE. If the deployer cannot assume a role,
the test fails, not skips: the proof is missing, so it must not read as a pass.
"""
import pytest

from src.common.segments import HERO_SEGMENTS
from tests.gates.test_gate2_t5 import bundle_value

pytestmark = pytest.mark.timeout(600)

UPSERT = ("INSERT INTO routing.segment_routing_active SELECT * FROM routing.segment_routing_active WHERE segment_code = %s "
          "ON CONFLICT (segment_code) DO UPDATE SET decline_threshold = EXCLUDED.decline_threshold")


@pytest.fixture(scope="module")
def roles():
    from src.schema.grants.team_grants import _team_value

    names = {k: _team_value(bundle_value(k)) for k in ("xb_approvers_group", "dom_approvers_group")}
    if not all(names.values()):
        pytest.skip("teams by segment are off on this target (xb_approvers_group / dom_approvers_group unset or \"off\")")
    return {**names, "app_sp": bundle_value("app_sp_application_id"), "scoring_sp": bundle_value("scoring_sp_application_id")}


@pytest.fixture(scope="module")
def conn():
    from src.features.seed_online_store import connect

    c, _ = connect(bundle_value("lakebase_project_id"), "fraud_online")
    yield c
    c.close()


def _as(conn, role, sql, params=()):
    """Run one statement as `role` in a transaction that is always rolled back. Returns the rows, or raises."""
    import psycopg

    try:
        with conn.cursor() as cur:
            try:
                cur.execute(f'SET LOCAL ROLE "{role}"')
            except psycopg.errors.InsufficientPrivilege as e:
                pytest.fail(f"the deployer cannot assume {role}: {e}. Run this gate as a member of that role.")
            cur.execute(sql, params)
            return cur.fetchall() if cur.description else []
    finally:
        conn.rollback()


def test_the_domestic_desk_cannot_write_a_cross_border_row(conn, roles):
    import psycopg

    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="row-level security"):
        _as(conn, roles["dom_approvers_group"], UPSERT, (HERO_SEGMENTS[0],))


def test_the_cross_border_desk_can_write_it(conn, roles):
    _as(conn, roles["xb_approvers_group"], UPSERT, (HERO_SEGMENTS[0],))  # rolled back: routing is unchanged


@pytest.mark.parametrize("who", ["app_sp", "scoring_sp"])
def test_readers_still_read_every_row(conn, roles, who):
    rows = _as(conn, roles[who], "SELECT count(*) FROM routing.segment_routing_active")
    assert rows[0][0] == 73  # 72 segments plus the fallback
