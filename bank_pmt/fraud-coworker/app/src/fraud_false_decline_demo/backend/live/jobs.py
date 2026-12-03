"""Bundle jobs driven from the app through the Jobs API, as the app service principal (`CAN_MANAGE_RUN`)."""

from __future__ import annotations

import json
import threading
from collections import OrderedDict
from datetime import UTC, datetime
from itertools import islice
from typing import Any, Literal

Phase = Literal["queued", "running", "succeeded", "failed"]
# The one line `src/agent/run_agent.py main` prints at the end of a run: its outcome, trail and spend.
RESULT_PREFIX = "PORTFOLIO_AGENT "
FINISHED_MAX = 64
_QUEUED = {"PENDING", "QUEUED", "BLOCKED", "WAITING_FOR_RETRY"}
_RUNNING = {"RUNNING", "TERMINATING"}


def run_phase(run: Any) -> Phase:
    """A Jobs run's lifecycle reduced to what the app shows. Anything ended but not SUCCESS is failed."""
    state = run.state
    life = state.life_cycle_state.value if state and state.life_cycle_state else "PENDING"
    if life in _QUEUED:
        return "queued"
    if life in _RUNNING:
        return "running"
    result = state.result_state.value if state and state.result_state else None
    return "succeeded" if life == "TERMINATED" and result == "SUCCESS" else "failed"


def started_at(run: Any) -> str:
    ms = run.start_time or 0
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class FeedJobs:
    """`feed_simulator`: start one run, cancel every active run. Streaming means a run is active."""

    def __init__(self, client: Any, job_id: int):
        self._jobs, self.job_id = client.jobs, job_id

    def streaming(self) -> bool:
        return any(True for _ in self._jobs.list_runs(job_id=self.job_id, active_only=True, limit=1))

    def start(self) -> None:
        if not self.streaming():
            self._jobs.run_now(job_id=self.job_id)

    def stop(self) -> None:
        self._jobs.cancel_all_runs(job_id=self.job_id)


class ResetJobs:
    """`demo_reset` (Reset the demo, DEMO-OPS 2026-10-24) as the app SP with CAN_VIEW: read its runs only. The app never
    starts it. An approver's press writes fraud_ops.demo_reset_request and the job's table-update trigger starts the run
    (resources/jobs_demo.yml). CAN_VIEW cannot start a run, so there is no start here."""

    def __init__(self, client: Any, job_id: int):
        self._jobs, self.job_id = client.jobs, job_id

    def active(self) -> Any | None:
        return next(iter(self._jobs.list_runs(job_id=self.job_id, active_only=True, limit=1)), None)

    def latest(self) -> Any | None:
        base = next(iter(self._jobs.list_runs(job_id=self.job_id, limit=1)), None)
        return self._jobs.get_run(base.run_id) if base is not None else None


# A finished run's record and printed result never change, so they are read once per run id. Bounded: the newest runs only.
FINISHED_MEMO_MAX = 32


class AgentJobs:
    """`portfolio_agent` (Run now) and `gate_t5_press` (the agent's own direct-write attempt, AC-21). The agent and
    the press's attempt run as the agent SP through their job's `run_as`; the app SP only triggers and reads runs, it
    never holds an agent credential and cannot start the full gate (`gate_t5`). `agent_sp` names the attempt the
    screen shows.

    Reads of a finished run are memoised by run id (GAPS perf 2026-10-24): the spend tile polls, and each poll used to
    read the run and its printed output again. A run that is queued or running is always read fresh."""

    def __init__(self, client: Any, agent_job_id: int, t5_job_id: int, agent_sp: str):
        self._jobs, self.agent_job_id, self.t5_job_id, self.agent_sp = client.jobs, agent_job_id, t5_job_id, agent_sp
        self._memo_lock = threading.Lock()
        self._finished_runs: OrderedDict[int, Any] = OrderedDict()
        self._results: OrderedDict[int, dict[str, Any]] = OrderedDict()
        self._finished: dict[int, dict[str, Any]] = {}
        self._finished_lock = threading.Lock()

    def _remember(self, table: OrderedDict[int, Any], key: int, value: Any) -> None:
        with self._memo_lock:
            table[key] = value
            table.move_to_end(key)
            while len(table) > FINISHED_MEMO_MAX:
                table.popitem(last=False)

    def _run(self, run_id: int) -> Any:
        """`get_run`, memoised once the run has finished."""
        with self._memo_lock:
            hit = self._finished_runs.get(run_id)
        if hit is not None:
            return hit
        run = self._jobs.get_run(run_id)
        if run_phase(run) in ("succeeded", "failed"):
            self._remember(self._finished_runs, run_id, run)
        return run

    def run_agent(self) -> Any:
        return self._jobs.get_run(self._jobs.run_now(job_id=self.agent_job_id, job_parameters={"mode": "run_now"}).run_id)

    def latest_agent_run(self) -> Any | None:
        base = next(iter(self._jobs.list_runs(job_id=self.agent_job_id, limit=1)), None)
        return self._run(base.run_id) if base is not None else None

    def attempt(self) -> Any:
        """`gate_t5_press` takes no parameters: it always runs plant none and writes its row with trigger "app"."""
        return self._jobs.get_run(self._jobs.run_now(job_id=self.t5_job_id).run_id)

    def finished_result(self, run: Any) -> dict[str, Any]:
        """The result line of a finished run, read once and kept: a finished run's output does not change. Bounded, so
        the oldest entries drop first."""
        with self._finished_lock:
            hit = self._finished.get(run.run_id)
        if hit is not None:
            return hit
        res = self.agent_result(run) or {}
        with self._finished_lock:
            if len(self._finished) >= FINISHED_MAX:
                self._finished.pop(next(iter(self._finished)))
            self._finished[run.run_id] = res
        return res

    def recent_runs(self, limit: int) -> list[Any]:
        """The newest `limit` runs, each read with get_run (its tasks name the output the result line is in). A finished run
        is read once and kept (`_run`): live 10/26, eight uncached get_run calls made /api/spend take 15 s on every call."""
        # The SDK's list_runs is a lazy, auto-paginating iterator: `limit` is the page size, not a total. Without islice
        # this walked the job's whole history (about 180 runs on 10/26, 32 s locally).
        return [self._run(r.run_id) for r in islice(self._jobs.list_runs(job_id=self.agent_job_id, limit=limit), limit)]

    def agent_run(self, run_id: int) -> Any | None:
        """The run only if it belongs to `portfolio_agent` (CS-5): the steps route never reads another job's run."""
        run = self._run(run_id)
        return run if run.job_id == self.agent_job_id else None

    def agent_result(self, run: Any) -> dict[str, Any] | None:
        """The run's `PORTFOLIO_AGENT {...}` result line from its task output, or None if it printed none. A finished
        run's line is read once; a run still going is read every time, and a finished run with no line is read again."""
        phase = run_phase(run)
        finished = phase in ("succeeded", "failed")
        with self._memo_lock:
            hit = self._results.get(run.run_id) if finished else None
        if hit is not None:
            return hit
        result = self._result_line(run)
        if finished and result is not None:
            self._remember(self._results, run.run_id, result)
        return result

    def _result_line(self, run: Any) -> dict[str, Any] | None:
        for task in run.tasks or []:
            out = self._jobs.get_run_output(task.run_id)
            for line in reversed((out.logs or "").splitlines()):
                if line.startswith(RESULT_PREFIX):
                    try:
                        return json.loads(line[len(RESULT_PREFIX):])
                    except ValueError:
                        return None
        return None

    def attempt_run(self, run_id: int) -> Any | None:
        """The run only if it belongs to `gate_t5_press`: the route never reads an arbitrary job's run."""
        run = self._run(run_id)
        return run if run.job_id == self.t5_job_id else None
