"""Live-mode startup: read the config, then probe each dependency in turn and stop at the first one missing.

The order is FR-2's: the SQL warehouse answers `SELECT 1` as the app service principal, the scoring
endpoint is `READY`, and the Lakebase routing read returns all 73 rows (72 segments plus the fallback).
A failure raises `LiveStartupError` naming that dependency, and the app does not start. There is no
fallback to mock data at any point.

Unverified until Phase B: the env names the bundle's app resources inject (S2 for the `PG*` ones).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from .jobs import AgentJobs, FeedJobs, ResetJobs
from .lakebase import LakebaseStore
from .scoring import ScoringEndpoint
from .warehouse import Warehouse

ROUTING_ROWS = 73

# (env name, what it is). Read in this order; the first unset one is named.
REQUIRED_ENV = (
    ("DATABRICKS_WAREHOUSE_ID", "the SQL warehouse id (app resource sql_warehouse)"),
    ("FRAUD_DEMO_CATALOG", "the Unity Catalog catalog"),
    ("FRAUD_DEMO_SCORING_ENDPOINT", "the scoring serving endpoint name (app resource serving_endpoint)"),
    ("LAKEBASE_ENDPOINT", "the Lakebase endpoint path, projects/.../branches/.../endpoints/..."),
    ("PGHOST", "the Lakebase host (app resource postgres)"),
    ("FRAUD_DEMO_FEED_JOB_ID", "the feed_simulator job id (app resource job)"),
    ("FRAUD_DEMO_AGENT_JOB_ID", "the portfolio_agent job id (app resource job)"),
    ("FRAUD_DEMO_T5_JOB_ID", "the gate_t5_press job id (app resource job, AC-21)"),
    ("FRAUD_DEMO_AGENT_SP", "the agent service principal application id"),
    ("FRAUD_DEMO_APPROVERS_GROUP", "the approvers group name"),
)

TEAMS_OFF = "off"  # the bundle default: an app env value may not be empty, so "off" rather than "" means teams are off


def _team_group(value: str | None) -> str:
    v = (value or "").strip()
    return "" if v.lower() == TEAMS_OFF else v


class LiveStartupError(RuntimeError):
    def __init__(self, dependency: str, detail: str):
        super().__init__(f"FRAUD_DEMO_DATA=live cannot start: {dependency}: {detail}. "
                         "Nothing is served and there is no mock fallback.")
        self.dependency = dependency


@dataclass(frozen=True)
class LiveConfig:
    warehouse_id: str
    catalog: str
    scoring_endpoint: str
    lakebase_endpoint: str
    lakebase_host: str
    lakebase_database: str
    lakebase_user: str
    feed_job_id: int
    agent_job_id: int
    t5_job_id: int
    agent_sp: str
    approvers_group: str
    auditors_group: str = ""  # CS-10, optional: empty means no auditor surface
    # Teams by segment, optional: both set, an approval runs on the proposal's team approver role (team_lakebase.sql);
    # both empty, the one approvers group role, as before.
    xb_approvers_group: str = ""
    dom_approvers_group: str = ""
    # Reset the demo (DEMO-OPS 2026-10-24), optional: unset, the reset answers 503 and nothing else changes.
    reset_job_id: int | None = None
    # AC-21: the deployed bundle commit (`${bundle.git.commit}`), so the press can show the T5 refusal recorded at this
    # code. Optional: empty means no recorded result is shown and the press runs live.
    git_sha: str = ""

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> LiveConfig:
        for name, what in REQUIRED_ENV:
            if not (env.get(name) or "").strip():
                raise LiveStartupError(f"environment variable {name}", f"not set ({what})")
        user = env.get("PGUSER") or env.get("DATABRICKS_CLIENT_ID") or ""
        if not user.strip():
            raise LiveStartupError("environment variable PGUSER", "not set, and no DATABRICKS_CLIENT_ID to default to")
        jobs: dict[str, int] = {}
        for name in ("FRAUD_DEMO_FEED_JOB_ID", "FRAUD_DEMO_AGENT_JOB_ID", "FRAUD_DEMO_T5_JOB_ID"):
            try:
                jobs[name] = int(env[name])
            except ValueError:
                raise LiveStartupError(f"environment variable {name}", "not an integer job id") from None
        xb, dom = (_team_group(env.get(n)) for n in ("FRAUD_DEMO_XB_APPROVERS_GROUP", "FRAUD_DEMO_DOM_APPROVERS_GROUP"))
        if bool(xb) != bool(dom):
            raise LiveStartupError("environment variables FRAUD_DEMO_XB_APPROVERS_GROUP and FRAUD_DEMO_DOM_APPROVERS_GROUP",
                                   "set both team approver groups, or neither")
        reset_job_id = (env.get("FRAUD_DEMO_RESET_JOB_ID") or "").strip()
        if reset_job_id and not reset_job_id.isdigit():
            raise LiveStartupError("environment variable FRAUD_DEMO_RESET_JOB_ID", "not an integer job id")
        return cls(warehouse_id=env["DATABRICKS_WAREHOUSE_ID"], catalog=env["FRAUD_DEMO_CATALOG"],
                   scoring_endpoint=env["FRAUD_DEMO_SCORING_ENDPOINT"], lakebase_endpoint=env["LAKEBASE_ENDPOINT"],
                   lakebase_host=env["PGHOST"], lakebase_database=env.get("PGDATABASE") or "fraud_online",
                   lakebase_user=user, feed_job_id=jobs["FRAUD_DEMO_FEED_JOB_ID"],
                   agent_job_id=jobs["FRAUD_DEMO_AGENT_JOB_ID"], t5_job_id=jobs["FRAUD_DEMO_T5_JOB_ID"], agent_sp=env["FRAUD_DEMO_AGENT_SP"],
                   approvers_group=env["FRAUD_DEMO_APPROVERS_GROUP"],
                   auditors_group=(env.get("FRAUD_DEMO_AUDITORS_GROUP") or "").strip(),
                   xb_approvers_group=xb, dom_approvers_group=dom,
                   git_sha=(env.get("FRAUD_DEMO_GIT_SHA") or "").strip(),
                   reset_job_id=int(reset_job_id) if reset_job_id else None)


@dataclass(frozen=True)
class LiveParts:
    config: LiveConfig
    service_client: Any
    warehouse: Warehouse
    scoring: ScoringEndpoint
    lakebase: LakebaseStore
    feed_jobs: FeedJobs
    agent_jobs: AgentJobs
    reset_jobs: ResetJobs | None = None


def service_client() -> Any:
    """The app service principal (the Apps runtime injects its OAuth client credentials)."""
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient()


def lakebase_store(config: LiveConfig, client: Any) -> LakebaseStore:
    def credential() -> str:
        return client.postgres.generate_database_credential(endpoint=config.lakebase_endpoint).token

    return LakebaseStore(config.lakebase_host, config.lakebase_database, config.lakebase_user, credential)


def start(env: Mapping[str, str], client_factory: Callable[[], Any] | None = None,
          store_factory: Callable[[LiveConfig, Any], LakebaseStore] | None = None) -> LiveParts:
    config = LiveConfig.from_env(env)
    client = (client_factory or service_client)()

    warehouse = Warehouse(client, config.warehouse_id, config.catalog)
    dep = f"SQL warehouse {config.warehouse_id}"
    try:
        # A stopped warehouse is waited for, up to STARTUP_PROBE_S (a cold start takes minutes, not seconds).
        rows = warehouse.startup_probe("SELECT 1 AS ok")
    except Exception as e:  # noqa: BLE001  any failure names the dependency
        raise LiveStartupError(dep, f"SELECT 1 as the app service principal failed ({type(e).__name__}: {e})") from e
    if rows != [{"ok": 1}]:
        raise LiveStartupError(dep, f"SELECT 1 returned {rows!r}")

    scoring = ScoringEndpoint(client, config.scoring_endpoint)
    dep = f"serving endpoint {config.scoring_endpoint}"
    try:
        state = scoring.state()
    except Exception as e:  # noqa: BLE001
        raise LiveStartupError(dep, f"state read failed ({type(e).__name__}: {e})") from e
    if state != "READY":
        raise LiveStartupError(dep, f"state is {state}, not READY")

    dep = "Lakebase routing.segment_routing_active"
    try:
        store = (store_factory or lakebase_store)(config, client)
        n = len(store.rows())
    except Exception as e:  # noqa: BLE001
        raise LiveStartupError(dep, f"routing read failed ({type(e).__name__}: {e})") from e
    if n != ROUTING_ROWS:
        store.close()
        raise LiveStartupError(dep, f"returned {n} rows, expected {ROUTING_ROWS} (72 segments plus the fallback)")

    return LiveParts(config, client, warehouse, scoring, store, FeedJobs(client, config.feed_job_id),
                     AgentJobs(client, config.agent_job_id, config.t5_job_id, config.agent_sp),
                     reset_jobs=ResetJobs(client, config.reset_job_id) if config.reset_job_id else None)
