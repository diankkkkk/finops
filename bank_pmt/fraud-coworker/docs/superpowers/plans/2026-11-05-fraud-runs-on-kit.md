# Fraud Runs on the Kit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the Fraud tile's per-presenter runs onto the fins-coworker-kit 1.3.0.dev7 runs-and-hats primitives. That covers run names, the cap, the branch fork, a run record on the branch, join in a hat, two-person approval through `execute_quorum`, the UI, and a RUNS gate that proves the auditor and quorum refusals.

**Architecture:** The bundle side is `src/demo/start_run.py`, a new `src/demo/join_run.py`, a new `src/demo/hats.py` and `src/gates/runs_isolation.py`. These call `fins_coworker.runs` and `fins_coworker.databricks.runs`, and they create and grant a Lakebase `run` schema on each run branch (`src/schema/lakebase/run_record.sql`). On the app side, the run's approval writes only to that branch schema. `live/run_record.py` holds the reads, writes and transaction state. `live/run_quorum.py` holds the run authorizer, the quorum lock and the pending first approval. Unity Catalog keeps `fraud_ops.demo_run` as the run index, plus `fraud_ops.run_join_request` and `run_join_result` for joins.

**Tech Stack:** Python 3.12, Databricks SDK 0.154.0, psycopg 3.3.6, Lakebase Postgres branches, FastAPI and Pydantic (apx app), React and TanStack Query with vitest, Databricks Asset Bundles (serverless jobs, environment 4), pytest.

**Spec:** ~/fins-coworker-kit-130/docs/decisions/0023-runs-and-hats-on-the-fins-demo-gateway.md, and ~/ffd-kitruns/docs/PER-PRESENTER-RUNS-PLAN.md (rewritten to the kit model in Task 11).

## Global Constraints
- Worktree: ~/ffd-kitruns (branch `kit-runs`). The kit repo ~/fins-coworker-kit-130 is read only.
- Kit wheel: `app/vendor/fins_coworker_kit-1.3.0.dev7-py3-none-any.whl`, sha256 `f4ac665d49b84d8bc91845ab65b47b3927063252ffd3cae4d59f60057e14b8ae`, source revision `998294e8aea2dc6e8478a42830b028c35723225b`. Pin: `fins-coworker-kit==1.3.0.dev7`.
- Bundle tests: `cd ~/ffd-kitruns && .venv/bin/python -m pytest tests/unit -q`. Task 1 creates this venv. The borrowed ~/ffd-fins/.venv holds dev6, which has no `fins_coworker.runs`.
- App tests: `cd ~/ffd-kitruns/app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q` (about 600 tests, 5 minutes). Task 1 creates app/.venv.
- If `.venv`, `app/.venv` or `app/node_modules` is missing, run first: `cd ~/ffd-kitruns && uv sync --frozen && cd app && uv sync --frozen && bun install --frozen-lockfile`.
- Type check: `cd app && apx dev check`. Vitest: `cd app && bun run test`. Afterwards, `git checkout -- app/package.json app/bun.lock` if either changed.
- API schema snapshot `app/tests/snapshots/api_schema.json`: add new fields by hand, one at a time. Never set `UPDATE_API_SNAPSHOT=1`.
- `_Strict` Pydantic models forbid extra fields. Declare every new field.
- No em dashes (U+2014) in code, comments, docs or UI copy. Write plain, short sentences.
- Commits: `git add <named files>` only, never `-A` or `.`. The message ends with `Co-authored-by: Isaac <no-reply@databricks.com>`.
- Person identity: `person = email.strip()`. That exact string is the Postgres role name. Normalize once at the boundary (join request, approval). Compare with the run owner using casefold only.
- Run name: `run-` plus the first 8 hex digits of the run id (kit `run_branch_id`). Parse it with kit `parse_run_name`.
- Run branch schema: `run`. Production never has it.
- UC: `fraud_ops.demo_run` stays the run index. `idm_ext.rule_version_run` and run rows in `fraud_ops.routing_change_audit` are no longer written. The tables and grants stay, append-only.
- Every run route answers 404 `runs_off` unless the env var `PER_PRESENTER_RUNS` equals `true`.
- Approval window: `governance.APPROVAL_TTL` (5 minutes). The second approval must arrive inside it.
- No gateway-tier (fins target) work.

## Review Focus
- Identity normalization: a padded or differently cased email must not become a second role, and must not get past the rule that an owner cannot co-approve (Task 4 and Task 8 tests).
- Quorum downgrade: a proposal locked at quorum 2 never executes on one approval. That holds if the hat store later reads no co-approver, and if a new window starts (Task 8 tests, RUNS plant `quorum_one` in Task 11).
- Issued-approval store: only the approving person's own role writes `run.approval` and `run.quorum_lock`. The app SP only reads them (Task 2 policy test, Task 6 cross-check).
- Two-person audit binding: the audit's `approval_envelope_digest` equals the kit execution record's combined `approval_digest`, and both approvers are recorded (Task 5 test).
- Join atomicity and races: the `run.hat_grant` row and the hat's GRANTs commit in one transaction, and `UNIQUE (run_name, person)` refuses a second hat (Task 4 tests).

---

### Task 1: Kit 1.3.0.dev7 pins, worktree venvs and job environments

**Files:**
- Create: `tests/unit/test_kit_wheel_pins.py`, `app/vendor/fins_coworker_kit-1.3.0.dev7-py3-none-any.whl` (copied)
- Modify: `app/vendor/fins-coworker-kit.lock.json`, `pyproject.toml`, `uv.lock`, `app/pyproject.toml`, `app/uv.lock`, `resources/jobs_agent.yml`, `resources/jobs_demo.yml`, `resources/jobs_gates2.yml`, `app/tests/test_vendor.py`, `app/tests/test_build.py`, `app/tests/test_certification_manifest.py`, `app/tests/test_certify.py`, `app/README.md`, `app/certification/conformance-profile-v1.yaml`, `app/conformance/profile.yaml`, `docs/coworker/field-enablement-brief.md`, `docs/coworker/maintainer-dossier.md` (re-rendered by script)
- Delete: `app/vendor/fins_coworker_kit-1.3.0.dev6-py3-none-any.whl`

**Interfaces:**
- Consumes: /tmp/kit-dev7-dist/fins_coworker_kit-1.3.0.dev7-py3-none-any.whl
- Produces: the lock with `version` `1.3.0.dev7`. Every job that imports `fins_coworker` installs `${workspace.file_path}/app/vendor/fins_coworker_kit-1.3.0.dev7-py3-none-any.whl`. Worktree venvs `.venv` and `app/.venv` hold dev7.

Finding on `gate_t5_attempt`: `src/gates/t5_attempt.py` `broker_leg` imports `fins_coworker`. That works today only because `main()` calls `t5_kit.load(ROOT)` first, which puts the SHA-checked vendored wheel on `sys.path` (a zip import). Adding the wheel to the job environment makes the dependency explicit. `t5_kit.load` still inserts the same locked file first, so the code that runs is the locked kit either way. `gate_t5_attempt_app` runs the same file, so it gets the wheel too. `gate_runs` imports the kit from Task 11, so add it now.

Kit 1.3.0 also requires `contract_version: "1.3.0"` in the consumer conformance profile (kit `conformance.py` line 78). It renders "align at `1.3.0`" in the dossier, so this task updates both profile files and re-renders the committed docs.

- [ ] **Step 1: Vendor the wheel and write the lock**

```bash
cd ~/ffd-kitruns
cp /tmp/kit-dev7-dist/fins_coworker_kit-1.3.0.dev7-py3-none-any.whl app/vendor/
shasum -a 256 app/vendor/fins_coworker_kit-1.3.0.dev7-py3-none-any.whl   # expect f4ac665d49b84d8bc91845ab65b47b3927063252ffd3cae4d59f60057e14b8ae
git rm -q app/vendor/fins_coworker_kit-1.3.0.dev6-py3-none-any.whl
```
Write `app/vendor/fins-coworker-kit.lock.json`. It has the same keys and order as the dev6 lock:
```json
{
  "package": "fins-coworker-kit",
  "distribution": "fins-coworker-kit",
  "version": "1.3.0.dev7",
  "schema_version": "1",
  "sha256": "f4ac665d49b84d8bc91845ab65b47b3927063252ffd3cae4d59f60057e14b8ae",
  "wheel_sha256": "f4ac665d49b84d8bc91845ab65b47b3927063252ffd3cae4d59f60057e14b8ae",
  "source_revision": "998294e8aea2dc6e8478a42830b028c35723225b",
  "source_git_sha": "998294e8aea2dc6e8478a42830b028c35723225b",
  "source_repository": "https://github.com/databricks-field-eng/fins-coworker-kit.git",
  "wheel_filename": "fins_coworker_kit-1.3.0.dev7-py3-none-any.whl",
  "wheel": "fins_coworker_kit-1.3.0.dev7-py3-none-any.whl",
  "compatibility_namespace": "coworker_kit",
  "wheel_reference": "./vendor/fins_coworker_kit-1.3.0.dev7-py3-none-any.whl"
}
```

- [ ] **Step 2: Write the failing test** `tests/unit/test_kit_wheel_pins.py`

```python
"""The vendored kit wheel is named in one place, app/vendor/fins-coworker-kit.lock.json. Both pyproject pins, both
uv.lock files and every job environment that installs the kit name that same wheel. Every job whose code imports
fins_coworker installs it (ADR 0023: start_run, join_run and the RUNS gate import fins_coworker.runs)."""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
LOCK = json.loads((ROOT / "app" / "vendor" / "fins-coworker-kit.lock.json").read_text())
WHEEL = LOCK["wheel_filename"]
WHEEL_DEP = "${workspace.file_path}/app/vendor/" + WHEEL
KIT_JOBS = {"log_portfolio_agent", "portfolio_agent", "copy_proposal", "start_run", "gate_t5_attempt",
            "gate_t5_attempt_app", "gate_runs"}


def job_environments():
    for path in sorted((ROOT / "resources").glob("*.yml")):
        jobs = ((yaml.safe_load(path.read_text()) or {}).get("resources") or {}).get("jobs") or {}
        for name, job in jobs.items():
            for env in job.get("environments") or []:
                yield name, list(env["spec"].get("dependencies") or [])


def test_the_lock_names_the_dev7_wheel_and_it_is_vendored():
    assert LOCK["version"] == "1.3.0.dev7" and WHEEL == "fins_coworker_kit-1.3.0.dev7-py3-none-any.whl"
    assert (ROOT / "app" / "vendor" / WHEEL).is_file()
    assert not list((ROOT / "app" / "vendor").glob("fins_coworker_kit-*dev6*"))


def test_every_kit_wheel_a_job_installs_is_the_locked_one():
    named = [(job, dep) for job, deps in job_environments() for dep in deps if "fins_coworker_kit" in dep]
    assert named and all(dep == WHEEL_DEP for _, dep in named), named


def test_jobs_that_import_the_kit_install_it():
    installs = {job for job, deps in job_environments() if WHEEL_DEP in deps}
    assert KIT_JOBS <= installs, KIT_JOBS - installs


def test_pins_and_uv_locks_name_the_locked_wheel():
    for rel in ("pyproject.toml", "app/pyproject.toml"):
        text = (ROOT / rel).read_text()
        assert f'"fins-coworker-kit=={LOCK["version"]}"' in text and WHEEL in text and "dev6" not in text, rel
    for rel in ("uv.lock", "app/uv.lock"):
        text = (ROOT / rel).read_text()
        assert f'filename = "{WHEEL}", hash = "sha256:{LOCK["sha256"]}"' in text and "dev6" not in text, rel
```

- [ ] **Step 3: Run it and see it fail**

Run: `~/ffd-fins/.venv/bin/python -m pytest tests/unit/test_kit_wheel_pins.py -q`. This test reads only files, so the dev6 venv is fine for this step.
Expected: 3 failures. The jobs still name dev6, `start_run`, `gate_t5_attempt`, `gate_t5_attempt_app` and `gate_runs` lack the wheel, and the pins and locks name dev6.

- [ ] **Step 4: Implement**
1. Replace `1.3.0.dev6` with `1.3.0.dev7` in `pyproject.toml` (agent group pin, `[tool.uv.sources]` path), `app/pyproject.toml` (dependency pin, `[tool.uv.sources]` path), `resources/jobs_agent.yml` (three wheel paths), `app/tests/test_vendor.py`, `app/tests/test_build.py`, `app/tests/test_certification_manifest.py`, `app/tests/test_certify.py` and `app/README.md` (line 54).
2. In `resources/jobs_demo.yml`, job `start_run`, set the `deployer` environment dependencies to `["psycopg==3.3.6", "databricks-sdk==0.154.0", "${workspace.file_path}/app/vendor/fins_coworker_kit-1.3.0.dev7-py3-none-any.whl"]`.
3. In `resources/jobs_gates2.yml`, add the same wheel string as the last entry of the `attempt` environment dependencies in `gate_t5_attempt` and in `gate_t5_attempt_app`. Above the first one, add the comment `# The kit wheel: t5_kit.load also puts this same SHA-checked file first on sys.path, so the attempt runs the locked kit either way.` Add the wheel to the `deployer` environment of `gate_runs`.
4. Conformance: `git -C ~/fins-coworker-kit-130 show 998294e8aea2dc6e8478a42830b028c35723225b:conformance/profile-v1.yaml > app/certification/conformance-profile-v1.yaml`. In `app/conformance/profile.yaml`, change `contract_version: 1.2.0` to `contract_version: 1.3.0`, and change `fins-coworker-kit 1.2.0` to `fins-coworker-kit 1.3.0` in the line 1 comment.
5. Locks: `uv lock` in the root, then `cd app && uv lock`. If there is no network, add `--offline`. Check `git diff --stat uv.lock app/uv.lock`. Only the fins-coworker-kit entries (version, source path, wheel filename and hash) may change.
6. Venvs and node modules: `cd ~/ffd-kitruns && uv sync --frozen`, then `cd app && uv sync --frozen && bun install --frozen-lockfile`. Then run `.venv/bin/python -c "import fins_coworker.runs, fins_coworker.databricks.runs; from importlib.metadata import version; print(version('fins-coworker-kit'))"` in the root and in app/. It must print `1.3.0.dev7` both times.
7. Re-render the committed docs (the kit text now says 1.3.0): `cd app && PYTHONPATH=$PWD/src:$PWD .venv/bin/python -c "from certification import publish_docs as p; b = p.BRIEF.read_text(); brief, dossier = p.render(p.MANIFEST, p.assessed_at(b)); p.BRIEF.write_text(brief); p.DOSSIER.write_text(dossier)"`. Then `git diff docs/coworker/` should show only kit boilerplate version text.

- [ ] **Step 5: Run the tests and see them pass**

Run the bundle tests (Global Constraints command): all pass. Run the app tests: all pass, including test_vendor, test_certify (kit_lock), test_publish_docs (committed docs) and test_certification_conformance.

- [ ] **Step 6: Commit**
```bash
git add tests/unit/test_kit_wheel_pins.py app/vendor/fins_coworker_kit-1.3.0.dev7-py3-none-any.whl app/vendor/fins-coworker-kit.lock.json pyproject.toml uv.lock app/pyproject.toml app/uv.lock resources/jobs_agent.yml resources/jobs_demo.yml resources/jobs_gates2.yml app/tests/test_vendor.py app/tests/test_build.py app/tests/test_certification_manifest.py app/tests/test_certify.py app/README.md app/certification/conformance-profile-v1.yaml app/conformance/profile.yaml docs/coworker/field-enablement-brief.md docs/coworker/maintainer-dossier.md
git commit -m "kit: vendor fins-coworker-kit 1.3.0.dev7 (runs and hats); every job that imports the kit installs it

start_run, gate_t5_attempt(_app) and gate_runs get the wheel. t5_attempt imported the kit through t5_kit's
sys.path zip import; the environment now says so. Conformance profiles move to contract 1.3.0; committed docs re-rendered.

Co-authored-by: Isaac <no-reply@databricks.com>"
```

---

### Task 2: The run record schema and the Fraud hat policy

**Files:**
- Create: `src/schema/lakebase/run_record.sql`, `src/demo/hats.py`, `tests/unit/test_hats.py`

**Interfaces:**
- Consumes: `fins_coworker.runs.Hat`, `HatPolicy`, `TableGrant`, `hat_grant_statements`
- Produces: `src/demo/hats.py` with `ROUTING = "routing.segment_routing_active"`, `RECORD: tuple[str, ...]`, `APPROVAL_WRITES: tuple[str, ...]`, `APP_SP_READS: tuple[str, ...]` and `FRAUD_HAT_POLICY: HatPolicy`. The `run` schema tables `run.rule_version`, `run.routing_change_audit`, `run.quorum_lock`, `run.approval`, `run.approval_claims`, `run.approval_executions` and `run.hat_grant`, with the columns listed below. Tasks 6 and 8 use these exact names.

- [ ] **Step 1: Write the failing test** `tests/unit/test_hats.py`

```python
"""ADR 0023 items 3 and 5: a run's own record on its branch (src/schema/lakebase/run_record.sql) and the Fraud tile's
hats as a kit HatPolicy (src/demo/hats.py)."""
import re
from pathlib import Path

import pytest
from fins_coworker.runs import Hat, RunError, hat_grant_statements

from src.demo import hats as H

ROOT = Path(__file__).resolve().parents[2]
DDL = (ROOT / "src" / "schema" / "lakebase" / "run_record.sql").read_text()
CREATED = set(re.findall(r"CREATE TABLE IF NOT EXISTS (run\.[a-z_]+)", DDL))
P = "marc.leprince@databricks.com"


def _table(name):
    m = re.search(rf"CREATE TABLE IF NOT EXISTS {re.escape(name)} \((.*?)\n\);", DDL, re.S)
    assert m, name
    return m.group(1)


def test_every_run_table_a_hat_or_the_app_sp_touches_is_created_on_the_branch():
    named = {g.table for rows in H.FRAUD_HAT_POLICY.grants.values() for g in rows} | set(H.APP_SP_READS)
    assert named - {H.ROUTING} == CREATED == {"run.rule_version", "run.routing_change_audit", "run.quorum_lock",
                                               "run.approval", "run.approval_claims", "run.approval_executions",
                                               "run.hat_grant"}


def test_only_the_co_approver_writes_and_nothing_updates_the_run_record():
    for hat, rows in H.FRAUD_HAT_POLICY.grants.items():
        writes = {g.table for g in rows if set(g.privileges) - {"SELECT"}}
        assert writes == ({H.ROUTING, *H.APPROVAL_WRITES} if hat is Hat.CO_APPROVER else set()), hat
        assert not [g for g in rows if g.table.startswith("run.") and "UPDATE" in g.privileges], hat
    assert "run.hat_grant" not in H.APPROVAL_WRITES  # only join_run (the deployer) records a hat


def test_an_auditor_reads_the_record_and_cannot_write_routing():
    stmts = hat_grant_statements(Hat.AUDITOR, P, H.FRAUD_HAT_POLICY)
    assert f'GRANT SELECT ON routing.segment_routing_active TO "{P}"' in stmts
    assert f'GRANT SELECT ON run.approval_executions TO "{P}"' in stmts
    assert not [s for s in stmts if "INSERT" in s or "UPDATE" in s]


def test_the_co_approver_writes_routing_and_the_approval_record():
    stmts = hat_grant_statements(Hat.CO_APPROVER, P, H.FRAUD_HAT_POLICY)
    assert stmts[:2] == [f'GRANT USAGE ON SCHEMA routing TO "{P}"', f'GRANT USAGE ON SCHEMA run TO "{P}"']
    assert f'GRANT SELECT, INSERT, UPDATE ON routing.segment_routing_active TO "{P}"' in stmts
    assert f'GRANT SELECT, INSERT ON run.approval TO "{P}"' in stmts
    with pytest.raises(RunError):
        hat_grant_statements(Hat.CO_APPROVER, 'x"; DROP TABLE y; --', H.FRAUD_HAT_POLICY)


def test_the_app_sp_reads_the_record_and_never_the_claims():
    assert "run.approval_claims" not in H.APP_SP_READS and "run.hat_grant" in H.APP_SP_READS


def test_one_hat_per_person_and_one_approval_per_person_per_proposal():
    assert "UNIQUE (run_name, person)" in _table("run.hat_grant")
    assert "CHECK (hat IN ('viewer', 'auditor', 'co_approver'))" in _table("run.hat_grant")
    assert "UNIQUE (kit_proposal_digest, approver_subject)" in _table("run.approval")
    assert "CHECK (quorum IN (1, 2))" in _table("run.quorum_lock")
    assert "co_approver_subjects TEXT[]" in _table("run.approval_executions")
    assert "co_approver_emails TEXT[]" in _table("run.routing_change_audit")


def test_the_run_record_is_never_created_on_production():
    online = (ROOT / "src" / "schema" / "lakebase" / "online_store.sql").read_text()
    assert "CREATE SCHEMA IF NOT EXISTS run;" not in online
```

- [ ] **Step 2: Run it and see it fail**

Run: `.venv/bin/python -m pytest tests/unit/test_hats.py -q`
Expected: FileNotFoundError for run_record.sql, then ModuleNotFoundError `src.demo.hats`.

- [ ] **Step 3: Implement**

`src/schema/lakebase/run_record.sql`. Every table body ends with `\n);` on its own line, so the test regex works.
```sql
-- A run's own record (ADR 0023 item 3, docs/PER-PRESENTER-RUNS-PLAN.md). start_run runs this file as the deployer on each
-- new run branch, never on production, then grants it per hat (src/demo/hats.py). The approval transaction writes here as
-- the approving person's own role. No hat holds UPDATE or DELETE on this schema, so every row is append-only. The kit's
-- claims and execution records for a run live here too, so a run's approval never touches the approvals schema.
CREATE SCHEMA IF NOT EXISTS run;

-- The routing versions the run approved. fraud.rule_version stays the bank's record of live routing.
CREATE TABLE IF NOT EXISTS run.rule_version (
    rule_version_id BIGINT PRIMARY KEY,
    fraud_rule_id BIGINT NOT NULL,
    segment_code TEXT NOT NULL,
    version_number TEXT NOT NULL,
    condition_logic JSONB NOT NULL,
    proposal_id TEXT NOT NULL,
    approver_email TEXT NOT NULL,
    executed_at TIMESTAMPTZ NOT NULL
);

-- One row per segment an approved change wrote. approval_envelope_digest is the kit execution record's approval_digest:
-- the one envelope's digest, or the kit's combined digest for a two-person change.
CREATE TABLE IF NOT EXISTS run.routing_change_audit (
    rule_version_id BIGINT NOT NULL,
    segment_code TEXT NOT NULL,
    version_number TEXT NOT NULL,
    proposal_id TEXT NOT NULL,
    proposal_digest TEXT NOT NULL,
    kit_proposal_digest TEXT NOT NULL,
    approval_envelope_digest TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    proposer_subject TEXT NOT NULL,
    approver_subject TEXT NOT NULL,
    approver_email TEXT NOT NULL,
    co_approver_subjects TEXT[] NOT NULL DEFAULT '{}',
    co_approver_emails TEXT[] NOT NULL DEFAULT '{}',
    executed_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (proposal_digest, segment_code)
);

-- The quorum lock (fins_coworker.runs.lock_quorum), one per kit proposal. proposed_at lets the second approver rebuild the
-- same exact proposal. A window ends at proposed_at plus the approval TTL.
CREATE TABLE IF NOT EXISTS run.quorum_lock (
    kit_proposal_digest TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL,
    quorum SMALLINT NOT NULL CHECK (quorum IN (1, 2)),
    proposed_at TIMESTAMPTZ NOT NULL,
    locked_at TIMESTAMPTZ NOT NULL
);

-- The issued-approval store: each envelope ExactApprovalBroker.approve returned in this run, whole, so execute_quorum can
-- count it later (its issued check). One per person per kit proposal.
CREATE TABLE IF NOT EXISTS run.approval (
    envelope_digest TEXT PRIMARY KEY,
    kit_proposal_digest TEXT NOT NULL,
    proposal_id TEXT NOT NULL,
    approver_subject TEXT NOT NULL,
    approver_email TEXT NOT NULL,
    approved_at TIMESTAMPTZ NOT NULL,
    case_id TEXT NOT NULL,
    case_version BIGINT NOT NULL,
    tool_name TEXT NOT NULL,
    effect TEXT NOT NULL,
    required_capability TEXT NOT NULL,
    registry_digest TEXT NOT NULL,
    scope_digest TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    UNIQUE (kit_proposal_digest, approver_subject)
);

-- The kit's replay claims and execution records for this run (approval_state.py shapes, plus co_approver_subjects).
CREATE TABLE IF NOT EXISTS run.approval_claims (
    claim_kind TEXT NOT NULL CHECK (claim_kind IN ('proposal', 'approval', 'idempotency')),
    claim_digest TEXT NOT NULL,
    claimed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (claim_kind, claim_digest)
);

CREATE TABLE IF NOT EXISTS run.approval_executions (
    exact_proposal_digest TEXT PRIMARY KEY,
    approval_digest TEXT NOT NULL UNIQUE,
    case_id TEXT NOT NULL,
    case_version BIGINT NOT NULL,
    tool_name TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    proposer_subject TEXT NOT NULL,
    approver_subject TEXT NOT NULL,
    executed_at TIMESTAMPTZ NOT NULL,
    result_digest TEXT NOT NULL,
    co_approver_subjects TEXT[] NOT NULL DEFAULT '{}'
);

-- Hats (fins_coworker.runs.join_run). One hat per person per run: the unique key serializes joins (the kit's contract).
CREATE TABLE IF NOT EXISTS run.hat_grant (
    run_name TEXT NOT NULL CHECK (run_name ~ '^run-[0-9a-f]{8}$'),
    person TEXT NOT NULL,
    hat TEXT NOT NULL CHECK (hat IN ('viewer', 'auditor', 'co_approver')),
    granted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (run_name, person)
);
```

`src/demo/hats.py`:
```python
"""The Fraud tile's hats (ADR 0023 item 5): which run-branch tables each hat may read or write, as a kit HatPolicy.

The kit turns a hat into GRANTs for the person's own role on one run branch (fins_coworker.runs.hat_grant_statements).
start_run gives a run's owner the co-approver's tables, so the owner and a co-approver write exactly the same tables.
Nothing here is UPDATE on the run record: its rows are append-only. Only routing takes UPDATE (the approval locks the
active rows FOR UPDATE and upserts them).
"""
from fins_coworker.runs import Hat, HatPolicy, TableGrant

ROUTING = "routing.segment_routing_active"
# The run record (src/schema/lakebase/run_record.sql) that every hat may read.
RECORD = ("run.rule_version", "run.routing_change_audit", "run.quorum_lock", "run.approval")
# What a run's approval writes beyond routing (app live/run_record.py), insert only.
APPROVAL_WRITES = ("run.rule_version", "run.routing_change_audit", "run.quorum_lock", "run.approval",
                   "run.approval_claims", "run.approval_executions")
# What the app SP reads on a run branch (app live/run_record.py RunBook). Never the claims, never a write.
APP_SP_READS = ("run.rule_version", "run.routing_change_audit", "run.quorum_lock", "run.approval",
                "run.approval_executions", "run.hat_grant")


def _reads(*tables):
    return tuple(TableGrant(("SELECT",), t) for t in tables)


FRAUD_HAT_POLICY = HatPolicy({
    Hat.VIEWER: _reads(ROUTING, *RECORD),
    Hat.AUDITOR: _reads(ROUTING, *RECORD, "run.approval_executions", "run.hat_grant"),
    Hat.CO_APPROVER: (TableGrant(("SELECT", "INSERT", "UPDATE"), ROUTING),
                      *(TableGrant(("SELECT", "INSERT"), t) for t in APPROVAL_WRITES),
                      *_reads("run.hat_grant")),
})
```

- [ ] **Step 4: Run it and see it pass**

Run: `.venv/bin/python -m pytest tests/unit/test_hats.py -q`. Expected: 7 passed.

- [ ] **Step 5: Commit**
```bash
git add src/schema/lakebase/run_record.sql src/demo/hats.py tests/unit/test_hats.py
git commit -m "runs: a run's own record on its branch (schema run) and the Fraud hats as a kit HatPolicy

Co-authored-by: Isaac <no-reply@databricks.com>"
```

---

### Task 3: start_run on the kit

**Files:**
- Modify: `src/demo/start_run.py`, `resources/jobs_demo.yml` (start_run parameters)
- Test: `tests/unit/test_start_run.py` (rewrite)

**Interfaces:**
- Consumes: kit `run_branch_id`, `cap_refusal`, `MAX_LIVE_RUNS`, `RUN_TTL`, `RunError`, `Hat`, `hat_grant_statements`, `fork_branch`, `branch_endpoint`, `apply_on_branch`. Also `src.demo.hats.FRAUD_HAT_POLICY`, `APP_SP_READS`, `ROUTING`, and `run_record.sql` from Task 2.
- Produces: `start_run.RUN_DDL: Path`; `owner_statements(presenter: str, approvers_group: str, app_sp: str) -> list[str]`; `ready_endpoint(w, branch_name, *, tries=20, wait_s=3.0, sleep=time.sleep, lookup=branch_endpoint)`; `DDL: list[str]`, which now includes `fraud_ops.run_join_request` and `fraud_ops.run_join_result` (Task 4 reuses it). New job argument `--app-sp`.

Owner path decision: keep the REVOKE of the approvers group's routing write, because a HatPolicy cannot express a REVOKE. The owner's GRANTs are now generated from the policy's CO_APPROVER rows through `hat_grant_statements`, so the owner and a co-approver hold identical write sets. The run DDL, the REVOKE, the owner GRANTs and the app SP reads run in one kit `apply_on_branch` transaction.

- [ ] **Step 1: Write the failing test.** Replace all of `tests/unit/test_start_run.py`. Keep `test_run_columns_are_added_once` as it is today, and drop the old fork and grant tests (the kit tests cover fork).

```python
"""Per-presenter runs on the kit (ADR 0023 item 3): the pure parts of src/demo/start_run.py."""
from types import SimpleNamespace

import pytest
import yaml
from fins_coworker import runs as kit
from fins_coworker.databricks import runs as kit_db

from src.demo import start_run as s
from src.demo.hats import APP_SP_READS

OWNER = "marc.leprince@databricks.com"


def test_start_run_uses_the_kits_run_primitives_not_its_own_copies():
    assert s.run_branch_id is kit.run_branch_id and s.cap_refusal is kit.cap_refusal
    assert s.fork_branch is kit_db.fork_branch and s.apply_on_branch is kit_db.apply_on_branch
    assert s.RUN_TTL == kit.RUN_TTL and s.MAX_LIVE_RUNS == 20
    assert not hasattr(s, "branch_grant_statements")
    assert s.run_branch_id("1711f4ac-44ab-4a44-b6c1-b50a0a43cdea") == "run-1711f4ac"
    with pytest.raises(kit.RunError):
        s.run_branch_id("not-a-uuid")


def test_cap_refuses_at_twenty_and_not_before():
    assert s.cap_refusal(19) is None and s.cap_refusal(20).startswith("20 runs are live")


def test_owner_statements_create_the_record_take_the_group_write_and_grant_the_owner_the_co_approver_tables():
    stmts = s.owner_statements(OWNER, "fraud-demo-approvers", "app-1111")
    assert stmts[0] == s.RUN_DDL.read_text() and "CREATE SCHEMA IF NOT EXISTS run;" in stmts[0]
    assert stmts[1] == 'REVOKE INSERT, UPDATE ON routing.segment_routing_active FROM "fraud-demo-approvers"'
    assert f'GRANT SELECT, INSERT, UPDATE ON routing.segment_routing_active TO "{OWNER}"' in stmts
    assert f'GRANT SELECT, INSERT ON run.approval TO "{OWNER}"' in stmts
    assert 'GRANT USAGE ON SCHEMA run TO "app-1111"' in stmts
    assert [x for x in stmts if x.startswith("GRANT SELECT ON") and x.endswith('TO "app-1111"')] == [
        f'GRANT SELECT ON {t} TO "app-1111"' for t in APP_SP_READS]
    assert not [x for x in stmts if x.startswith("GRANT") and '"fraud-demo-approvers"' in x]
    with pytest.raises(kit.RunError):
        s.owner_statements('x"; DROP TABLE y; --', "fraud-demo-approvers", "app-1111")
    with pytest.raises(ValueError):
        s.owner_statements(OWNER, "fraud-demo-approvers", "")


def test_the_endpoint_is_waited_for_and_any_other_refusal_is_raised():
    calls, naps = [], []

    def soon(w, name):
        calls.append(name)
        if len(calls) < 3:
            raise kit.RunError("no_endpoint", "not yet")
        return SimpleNamespace(name=f"{name}/endpoints/primary")

    def never(w, name):
        raise kit.RunError("no_endpoint", "not yet")

    def gone(w, name):
        raise kit.RunError("bad_run_id", "no such run")

    assert s.ready_endpoint(object(), "b", sleep=naps.append, lookup=soon).name == "b/endpoints/primary"
    assert len(calls) == 3 and naps == [3.0, 3.0]
    with pytest.raises(kit.RunError, match="not yet"):
        s.ready_endpoint(object(), "b", tries=2, sleep=naps.append, lookup=never)
    with pytest.raises(kit.RunError, match="no such run"):
        s.ready_endpoint(object(), "b", sleep=naps.append, lookup=gone)


def test_the_join_tables_are_created_with_the_run_tables_and_append_only():
    ddl = " ".join(s.DDL)
    for t in ("run_request", "run_result", "run_join_request", "run_join_result"):
        assert f"`fraud_ops`.`{t}`" in ddl
    assert ddl.count("'delta.appendOnly' = 'true'") == 4


def test_the_job_passes_the_app_sp():
    job = yaml.safe_load((s.ROOT / "resources" / "jobs_demo.yml").read_text())["resources"]["jobs"]["start_run"]
    params = job["tasks"][0]["spark_python_task"]["parameters"]
    assert params[params.index("--app-sp") + 1] == "${var.app_sp_application_id}"
```

- [ ] **Step 2: Run it and see it fail**

Run: `.venv/bin/python -m pytest tests/unit/test_start_run.py -q`. Expected: failures on `s.fork_branch is kit_db.fork_branch`, a missing `owner_statements`, a missing `ready_endpoint`, the DDL count and `--app-sp`.

- [ ] **Step 3: Implement in `src/demo/start_run.py`**
1. Docstring: rewrite steps 2 to 5 for the kit, as described in the opening paragraph of this task. Point to the kit cap, the resumable kit fork, the one-transaction owner statements and `demo_run` as the run index. Also state that the join request and result tables are created here, because a join needs a run first.
2. After `sys.path.insert(0, str(ROOT))`, add these imports. Delete the local `MAX_ACTIVE_RUNS`, `RUN_TTL`, `run_branch_id`, `cap_refusal`, `branch_grant_statements` and `fork_branch`.
```python
from fins_coworker.databricks.runs import apply_on_branch, branch_endpoint, fork_branch  # noqa: E402
from fins_coworker.runs import MAX_LIVE_RUNS, RUN_TTL, Hat, RunError, cap_refusal, hat_grant_statements, run_branch_id  # noqa: E402,F401

from src.demo.hats import APP_SP_READS, FRAUD_HAT_POLICY, ROUTING  # noqa: E402

RUN_DDL = ROOT / "src" / "schema" / "lakebase" / "run_record.sql"
ROUTING_TABLE = ROUTING


def owner_statements(presenter: str, approvers_group: str, app_sp: str) -> list[str]:
    """Everything start_run runs on the run's branch, in order, in one transaction: the run's own record, the approvers
    group's routing write taken back on this branch only, the owner's grants (the co-approver hat's tables, so owner and
    co-approver write the same tables), and the app SP's reads of the record."""
    for name in (approvers_group, app_sp):
        if not name or '"' in name:
            raise ValueError(f"not a role name: {name!r}")
    return [RUN_DDL.read_text(),
            f'REVOKE INSERT, UPDATE ON {ROUTING_TABLE} FROM "{approvers_group}"',
            *hat_grant_statements(Hat.CO_APPROVER, presenter, FRAUD_HAT_POLICY),
            f'GRANT USAGE ON SCHEMA run TO "{app_sp}"',
            *(f'GRANT SELECT ON {t} TO "{app_sp}"' for t in APP_SP_READS)]


def ready_endpoint(w, branch_name, *, tries=20, wait_s=3.0, sleep=time.sleep, lookup=branch_endpoint):
    """The branch's endpoint once Lakebase has made it (the kit raises no_endpoint until then)."""
    for i in range(tries):
        try:
            return lookup(w, branch_name)
        except RunError as e:
            if e.code != "no_endpoint" or i == tries - 1:
                raise
            sleep(wait_s)
```
Add `import time` to the imports. Remove `from datetime import timedelta` if nothing else uses it.
3. Append two entries to `DDL`:
```python
    """CREATE TABLE IF NOT EXISTS `{catalog}`.`fraud_ops`.`run_join_request` (
         `request_id` STRING NOT NULL, `person` STRING NOT NULL, `run_name` STRING NOT NULL, `hat` STRING NOT NULL,
         `requested_at` TIMESTAMP NOT NULL)
       COMMENT 'Join a run: one row per press, on the joiner''s own session (ADR 0023 item 5).'
       TBLPROPERTIES ('delta.appendOnly' = 'true')""",
    """CREATE TABLE IF NOT EXISTS `{catalog}`.`fraud_ops`.`run_join_result` (
         `request_id` STRING NOT NULL, `person` STRING NOT NULL, `run_name` STRING NOT NULL, `hat` STRING NOT NULL,
         `status` STRING NOT NULL, `run_id` STRING, `code` STRING, `message` STRING, `decided_at` TIMESTAMP NOT NULL)
       COMMENT 'The outcome of each join: joined (with its run) or refused (with the kit code and why).'
       TBLPROPERTIES ('delta.appendOnly' = 'true')""",
```
4. In `main()`: add `ap.add_argument("--app-sp", required=True, help="the app SP's application id: it reads the run record on the branch")`. Replace the fork and the autocommit grant loop with:
```python
    try:
        branch_name, endpoint = fork_branch(w, args.lakebase_project, branch_id, presenter)
    except RunError as e:
        if e.code != "no_endpoint":
            raise
        branch_name = f"projects/{args.lakebase_project}/branches/{branch_id}"
        endpoint = ready_endpoint(w, branch_name)
    import psycopg

    me = w.current_user.me().user_name
    token = w.postgres.generate_database_credential(endpoint=endpoint.name).token
    apply_on_branch(psycopg.connect, endpoint.status.hosts.host, args.lakebase_database, me, token,
                    owner_statements(presenter, args.approvers_group, args.app_sp))
```
Leave the rest unchanged, in particular the literal `"job": t7safe.run_ref(args.job_run_id)` that `tests/unit/test_t7_safe_writers.py` reads, and the `demo_run` insert.
5. In `resources/jobs_demo.yml`, start_run task parameters: add `--app-sp, "${var.app_sp_application_id}"` after `--approvers-group, "${var.approvers_group}"`.

- [ ] **Step 4: Run the tests and see them pass**

Run: `.venv/bin/python -m pytest tests/unit/test_start_run.py tests/unit/test_t7_safe_writers.py tests/unit/test_demo_ops.py tests/unit/test_kit_wheel_pins.py -q`. Expected: all pass. Then run the full bundle suite.

- [ ] **Step 5: Commit**
```bash
git add src/demo/start_run.py resources/jobs_demo.yml tests/unit/test_start_run.py
git commit -m "runs: start_run on the kit (run_branch_id, cap, resumable fork, one-transaction owner grants from the HatPolicy)

Co-authored-by: Isaac <no-reply@databricks.com>"
```

---

### Task 4: The join_run job

**Files:**
- Create: `src/demo/join_run.py`, `tests/unit/test_join_run.py`
- Modify: `resources/jobs_demo.yml` (new job `join_run`), `databricks.yml` (variable `coworker_eligibility_group`), `src/schema/grants/gate2_grants.sql`, `tests/unit/test_gate2_grants_iac.py`, `tests/unit/test_kit_wheel_pins.py`

**Interfaces:**
- Consumes: kit `join_run`, `RunInfo`, `RunError`, `Hat`, `parse_run_name`, `ensure_role`, `apply_on_branch`, `scim_group_member`. Also `src.demo.start_run.DDL` and `src.demo.hats.FRAUD_HAT_POLICY`.
- Produces (Task 11 uses these): `person_of(text) -> str`; `hat_record_statement(run_name, person, hat) -> str`; `eligibility(w, group, scim=scim_group_member) -> async (person) -> bool`; `run_info(row, name) -> RunInfo`; `async serve_one(person_text, run_text, hat_text, *, find_row, current_hat, apply, is_eligible, now, policy=FRAUD_HAT_POLICY) -> dict` with keys `status, run_name, hat, run_id, code, message, person`; `branch_ops(w, me, database, connect) -> (current_hat(row, name, person) -> Hat | None, apply(row, run, person, statements) -> None)`. A `row` is a demo_run dict with `run_id, presenter, lakebase_branch, lakebase_host, lakebase_endpoint, expires_s`.

- [ ] **Step 1: Write the failing test** `tests/unit/test_join_run.py`

```python
"""ADR 0023 items 5 and 6: the join_run job (src/demo/join_run.py) puts a person in a hat through the kit's join_run."""
import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from fins_coworker.runs import Hat, RunError, hat_grant_statements

from src.demo import join_run as J
from src.demo.hats import FRAUD_HAT_POLICY

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 11, 5, 18, 0, tzinfo=UTC)
OWNER, MARC = "spencer.cook@databricks.com", "marc.leprince@databricks.com"
ROW = {"run_id": "1711f4ac-44ab-4a44-b6c1-b50a0a43cdea", "presenter": OWNER,
       "lakebase_branch": "projects/governed-bank-online/branches/run-1711f4ac", "lakebase_host": "ep-run.host",
       "lakebase_endpoint": "projects/governed-bank-online/branches/run-1711f4ac/endpoints/primary",
       "expires_s": int((NOW + timedelta(hours=1)).timestamp())}


class Branch:
    def __init__(self, held=None, fail=None):
        self.held, self.applied, self.fail = dict(held or {}), [], fail

    def current_hat(self, row, name, person):
        return self.held.get(person)

    def apply(self, row, run, person, statements):
        if self.fail:
            raise self.fail
        self.applied.append((run.name, person, list(statements)))


async def yes(person):
    return True


def serve(person, hat="auditor", text="run-1711f4ac", branch=None, row=ROW, eligible=yes):
    branch = branch or Branch()
    out = asyncio.run(J.serve_one(person, text, hat, find_row=lambda name: row if name == "run-1711f4ac" else None,
                                  current_hat=branch.current_hat, apply=branch.apply, is_eligible=eligible, now=NOW))
    return out, branch


def test_a_join_grants_the_hat_and_records_it_in_one_transaction():
    out, branch = serve(f"  {MARC} ", text="https://app.example/?run=RUN-1711F4AC")
    assert out == {"status": "joined", "run_name": "run-1711f4ac", "hat": "auditor", "run_id": ROW["run_id"],
                   "code": None, "message": None, "person": MARC}
    [(name, person, stmts)] = branch.applied
    assert (name, person) == ("run-1711f4ac", MARC)
    assert stmts[0] == f"INSERT INTO run.hat_grant (run_name, person, hat) VALUES ('run-1711f4ac', '{MARC}', 'auditor')"
    assert stmts[1:] == hat_grant_statements(Hat.AUDITOR, MARC, FRAUD_HAT_POLICY)


@pytest.mark.parametrize(("kwargs", "code"), [
    ({"row": {**ROW, "expires_s": int((NOW - timedelta(minutes=1)).timestamp())}}, "run_ended"),
    ({"text": "run-00000000"}, "run_not_found"),
    ({"text": "no run here"}, "bad_run_name"),
    ({"hat": "admin"}, "bad_hat"),
    ({"person": "x'; DROP TABLE run.hat_grant; --"}, "bad_person"),
    ({"person": OWNER.upper(), "hat": "co_approver"}, "owner_cannot_co_approve"),
    ({"branch": Branch(held={MARC: Hat.VIEWER})}, "already_joined"),
])
def test_a_refused_join_grants_nothing(kwargs, code):
    person = kwargs.pop("person", MARC)
    out, branch = serve(person, **kwargs)
    assert out["status"] == "refused" and out["code"] == code and out["run_id"] is None
    assert branch.applied == []


def test_eligibility_is_read_fresh_and_a_failed_read_refuses():
    async def no(person):
        return False

    async def broken(person):
        raise TimeoutError("scim down")

    assert serve(MARC, eligible=no)[0]["code"] == "not_eligible"
    assert serve(MARC, eligible=broken)[0]["code"] == "eligibility_unavailable"


def test_an_empty_eligibility_group_lets_any_workspace_user_join_without_a_scim_read():
    seen = []

    def scim(w, group, email):
        seen.append((group, email))
        return False

    assert asyncio.run(J.eligibility(object(), "", scim=scim)(MARC)) is True and seen == []
    assert asyncio.run(J.eligibility(object(), " coworker-presenter ", scim=scim)(MARC)) is False
    assert seen == [("coworker-presenter", MARC)]


def test_the_same_hat_again_changes_nothing_and_a_racing_second_hat_is_refused_by_the_unique_key():
    out, branch = serve(MARC, branch=Branch(held={MARC: Hat.AUDITOR}))
    assert out["status"] == "joined" and branch.applied == []
    UniqueViolation = type("UniqueViolation", (Exception,), {})
    assert serve(MARC, hat="viewer", branch=Branch(fail=UniqueViolation("duplicate key")))[0]["code"] == "already_joined"
    with pytest.raises(ConnectionError):
        serve(MARC, branch=Branch(fail=ConnectionError("branch down")))


def test_the_hat_record_statement_takes_only_checked_values():
    with pytest.raises(RunError):
        J.hat_record_statement("run-1711f4ac", "a'b@x", Hat.VIEWER)
    with pytest.raises(RunError):
        J.hat_record_statement("RUN-1711F4AC", "a@x", Hat.VIEWER)


def test_branch_ops_keep_the_persons_role_then_grant_in_one_transaction_as_the_deployer():
    events = []

    class Pg:
        def generate_database_credential(self, endpoint):
            return SimpleNamespace(token=f"tok:{endpoint}")

        def list_roles(self, parent):
            events.append(("list_roles", parent))
            return iter([SimpleNamespace(status=SimpleNamespace(postgres_role=MARC), spec=None)])

    class Conn:
        def __init__(self, **kw):
            events.append(("connect", kw["user"], kw["password"]))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def transaction(self):
            return self

        def execute(self, sql, params=None):
            events.append(("execute", sql))
            return SimpleNamespace(fetchone=lambda: ("viewer",))

    current_hat, apply = J.branch_ops(SimpleNamespace(postgres=Pg()), "deployer@x", "fraud_online", Conn)
    assert current_hat(ROW, "run-1711f4ac", MARC) is Hat.VIEWER
    apply(ROW, SimpleNamespace(name="run-1711f4ac", branch=ROW["lakebase_branch"]), MARC, ["GRANT 1", "GRANT 2"])
    assert events[-4:] == [("list_roles", ROW["lakebase_branch"]), ("connect", "deployer@x", f"tok:{ROW['lakebase_endpoint']}"),
                           ("execute", "GRANT 1"), ("execute", "GRANT 2")]


def test_the_join_job_is_the_deployers_table_trigger_with_the_eligibility_group():
    job = yaml.safe_load((ROOT / "resources" / "jobs_demo.yml").read_text())["resources"]["jobs"]["join_run"]
    assert "run_as" not in job and job["max_concurrent_runs"] == 1 and job["tasks"][0]["max_retries"] == 0
    assert job["trigger"]["table_update"]["table_names"] == ["${var.catalog}.fraud_ops.run_join_request"]
    params = job["tasks"][0]["spark_python_task"]["parameters"]
    assert params[params.index("--eligibility-group") + 1] == "${var.coworker_eligibility_group}"
    assert yaml.safe_load((ROOT / "databricks.yml").read_text())["variables"]["coworker_eligibility_group"]["default"] == ""
```

- [ ] **Step 2: Run it and see it fail**

Run: `.venv/bin/python -m pytest tests/unit/test_join_run.py -q`. Expected: ModuleNotFoundError `src.demo.join_run`.

- [ ] **Step 3: Implement `src/demo/join_run.py`**
```python
"""Job join_run (ADR 0023 items 5 and 6): put a person in a hat on someone's run, through the kit's join_run. Runs as the
deployer, started by Join a run in the app (one fraud_ops.run_join_request row on the joiner's own session; the job's
table-update trigger, as start_run).

Each unserved request, oldest first: the kit resolves the run name, finds the run in fraud_ops.demo_run, refuses an ended
run, reads eligibility fresh (SCIM; the bundle variable coworker_eligibility_group, where empty means any workspace user),
refuses the owner as their own co-approver and a second hat, then grants the hat to the person's own Postgres role on
that run's branch only. The run.hat_grant row and the GRANTs commit in one transaction; its unique (run, person) key
refuses a second hat even if two requests race. One fraud_ops.run_join_result row per request.
"""
import asyncio
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fins_coworker.databricks.runs import apply_on_branch, ensure_role, scim_group_member  # noqa: E402
from fins_coworker.runs import Hat, RunError, RunInfo, join_run, parse_run_name  # noqa: E402

from src.demo.hats import FRAUD_HAT_POLICY  # noqa: E402

_PERSON = re.compile(r"[A-Za-z0-9._@+-]+")
UNSERVED = """SELECT q.request_id, q.person, q.run_name, q.hat FROM `{catalog}`.`fraud_ops`.`run_join_request` q
  LEFT ANTI JOIN `{catalog}`.`fraud_ops`.`run_join_result` x ON x.request_id = q.request_id
  ORDER BY q.requested_at"""
FIND_RUN = """SELECT run_id, presenter, lakebase_branch, lakebase_host, lakebase_endpoint,
       unix_timestamp(expires_at) AS expires_s
  FROM `{catalog}`.`fraud_ops`.`demo_run`
  WHERE presenter IS NOT NULL AND lakebase_branch LIKE concat('%/branches/', :name)
  ORDER BY started_at DESC LIMIT 1"""
CURRENT_HAT = "SELECT hat FROM run.hat_grant WHERE run_name = %(run)s AND person = %(person)s"
RESULT = ("INSERT INTO `{catalog}`.`fraud_ops`.`run_join_result` VALUES (:request_id, :person, :run_name, :hat, "
          ":status, :run_id, :code, :message, current_timestamp())")


def person_of(text) -> str:
    """The person as the run knows them: the request's email, stripped. Exactly this is their Postgres role name."""
    person = str(text or "").strip()
    if not _PERSON.fullmatch(person):
        raise RunError("bad_person", "a person here is the signed-in email, with no quotes or spaces")
    return person


def _hat(text) -> Hat:
    try:
        return Hat(str(text))
    except ValueError:
        raise RunError("bad_hat", "a hat is viewer, auditor or co_approver") from None


def hat_record_statement(run_name: str, person: str, hat: Hat) -> str:
    """The run.hat_grant row, from checked values only (a run name, a role-safe person, a Hat), so it cannot be broken."""
    if parse_run_name(run_name) != run_name:
        raise RunError("bad_run_name", f"{run_name!r} is not a canonical run name")
    return (f"INSERT INTO run.hat_grant (run_name, person, hat) "
            f"VALUES ('{run_name}', '{person_of(person)}', '{Hat(hat).value}')")


def eligibility(w, group: str, scim=scim_group_member):
    async def is_eligible(person: str) -> bool:
        if not group.strip():
            return True  # no eligibility group set: any workspace user (the request was written on their own session)
        return scim(w, group.strip(), person)
    return is_eligible


def run_info(row, name: str) -> RunInfo:
    return RunInfo(name=name, owner=str(row["presenter"]), branch=str(row["lakebase_branch"]),
                   expires_at=datetime.fromtimestamp(int(row["expires_s"]), UTC))


def refusal(exc) -> tuple[str, str]:
    """(code, message) for a refused join: the kit's RunError, or the unique key refusing a second hat. Else re-raised."""
    if isinstance(exc, RunError):
        return exc.code, str(exc)
    if type(exc).__name__ == "UniqueViolation":
        return "already_joined", "you already wear a hat in this run"
    raise exc


def _name_or_text(text) -> str:
    try:
        return parse_run_name(text)
    except RunError:
        return str(text or "")[:80]


async def serve_one(person_text, run_text, hat_text, *, find_row, current_hat, apply, is_eligible, now,
                    policy=FRAUD_HAT_POLICY) -> dict:
    """One join request to its result row's fields. Nothing is granted unless every kit check passes."""
    rows = {}
    person = str(person_text or "").strip()
    try:
        person, hat = person_of(person_text), _hat(hat_text)

        async def find_run(name):
            row = find_row(name)
            if row is None:
                return None
            rows[name] = row
            return run_info(row, name)

        async def held(name, who):
            return current_hat(rows[name], name, who)

        async def grant(run, statements):
            apply(rows[run.name], run, person, [hat_record_statement(run.name, person, hat), *statements])

        got = await join_run(run_text, person=person, hat=hat, policy=policy, find_run=find_run,
                             is_eligible=is_eligible, current_hat=held, apply=grant, now=now)
        return {"status": "joined", "run_name": got.run, "hat": got.hat.value, "run_id": str(rows[got.run]["run_id"]),
                "code": None, "message": None, "person": person}
    except Exception as exc:  # noqa: BLE001  refusal() re-raises anything that is not a refusal
        code, message = refusal(exc)
        return {"status": "refused", "run_name": _name_or_text(run_text), "hat": str(hat_text), "run_id": None,
                "code": code, "message": message, "person": person}


def branch_ops(w, me: str, database: str, connect):
    """(current_hat, apply) on a run's branch, as `me` (the deployer, the branch's owner role)."""
    def token(row):
        return w.postgres.generate_database_credential(endpoint=row["lakebase_endpoint"]).token

    def current_hat(row, name, person):
        with connect(host=row["lakebase_host"], dbname=database, user=me, password=token(row), sslmode="require") as conn:
            got = conn.execute(CURRENT_HAT, {"run": name, "person": person}).fetchone()
        return Hat(got[0]) if got else None

    def apply(row, run, person, statements):
        ensure_role(w, run.branch, person)  # a hat goes to the person's own role (ADR 0023 item 6)
        apply_on_branch(connect, row["lakebase_host"], database, me, token(row), statements)

    return current_hat, apply


def main():
    from src.common import config
    from src.demo.start_run import DDL

    ap = config.parser(__doc__)
    ap.add_argument("--lakebase-database", default="fraud_online")
    ap.add_argument("--eligibility-group", default="", help="empty: any workspace user may join")
    args = ap.parse_args()
    catalog = config.check_catalog(args)

    import psycopg
    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    spark, w = SparkSession.builder.getOrCreate(), WorkspaceClient()
    for stmt in DDL:
        spark.sql(stmt.format(catalog=catalog))
    current_hat, apply = branch_ops(w, w.current_user.me().user_name, args.lakebase_database, psycopg.connect)

    def find_row(name):
        rows = spark.sql(FIND_RUN.format(catalog=catalog), args={"name": name}).collect()
        return rows[0].asDict() if rows else None

    for r in spark.sql(UNSERVED.format(catalog=catalog)).collect():
        out = asyncio.run(serve_one(r["person"], r["run_name"], r["hat"], find_row=find_row, current_hat=current_hat,
                                    apply=apply, is_eligible=eligibility(w, args.eligibility_group),
                                    now=datetime.now(UTC)))
        spark.sql(RESULT.format(catalog=catalog), args={
            "request_id": r["request_id"], "person": out["person"], "run_name": out["run_name"], "hat": out["hat"],
            "status": out["status"], "run_id": out["run_id"], "code": out["code"], "message": out["message"]})
        print("JOIN_RUN", json.dumps({k: out[k] for k in ("status", "person", "run_name", "hat", "code")}))


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Wire the bundle and the grants**
1. `resources/jobs_demo.yml`: after `start_run`, add the job below with the comment `# ADR 0023 item 5: a person's Join a run inserts one fraud_ops.run_join_request row on their own session; this trigger serves it. As the deployer: it grants the hat on that run's branch only.`
```yaml
    join_run:
      name: fraud-demo join_run
      max_concurrent_runs: 1
      timeout_seconds: 600
      trigger:
        pause_status: UNPAUSED
        table_update:
          table_names: ["${var.catalog}.fraud_ops.run_join_request"]
          condition: ANY_UPDATED
          min_time_between_triggers_seconds: 60
      environments:
        - environment_key: deployer
          spec:
            environment_version: "4"
            dependencies: ["psycopg==3.3.6", "databricks-sdk==0.154.0",
                           "${workspace.file_path}/app/vendor/fins_coworker_kit-1.3.0.dev7-py3-none-any.whl"]
      tasks:
        - task_key: join_run
          environment_key: deployer
          max_retries: 0
          spark_python_task:
            python_file: ../src/demo/join_run.py
            parameters: [--root, "${workspace.file_path}", --catalog, "${var.catalog}", --catalog-guard, "${var.catalog_guard}",
                         --eligibility-group, "${var.coworker_eligibility_group}"]
      tags:
        project: fraud-false-decline-demo
```
2. `databricks.yml` variables: after `per_presenter_runs`, add:
```yaml
  coworker_eligibility_group:
    description: >-
      ADR 0023 item 6: the kit-wide group a person must be in to join someone's run in a hat (working name
      coworker-presenter). join_run reads it from SCIM at the time of the join. Empty: any workspace user may join.
    default: ""
```
3. `src/schema/grants/gate2_grants.sql`: after the `run_result` approvers grant, add a comment and the three approvers lines. In the readers block after the `demo_run` reader grant, add the three readers lines.
```sql
-- Join a run (ADR 0023 item 5): one request row on the joiner's own session (SELECT too: a serverless INSERT needs it);
-- join_run (the deployer) writes the result. Approvers and readers may join; the auditors group holds read only (CS-10).
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`run_join_request` TO `${approvers_group}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`run_join_request` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`run_join_result` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`run_join_request` TO `${readers_group}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`run_join_request` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`run_join_result` TO `${readers_group}`;
```
4. `tests/unit/test_gate2_grants_iac.py`, `test_readers_and_approvers_share_the_obo_read_set`: replace `assert {g.privilege for g in declared if g.principal == READERS} == {"USE CATALOG", "USE SCHEMA", "SELECT"}` with:
```python
    # Readers write one thing: their own Join a run request (ADR 0023 item 5).
    assert {g.privilege for g in declared if g.principal == READERS} == {"USE CATALOG", "USE SCHEMA", "SELECT", "MODIFY"}
    assert held(declared, READERS, "MODIFY") == {("TABLE", f"{CAT}.fraud_ops.run_join_request")}
```
5. `tests/unit/test_kit_wheel_pins.py`: add `"join_run"` to `KIT_JOBS`.

- [ ] **Step 5: Run the tests and see them pass**

Run: `.venv/bin/python -m pytest tests/unit/test_join_run.py tests/unit/test_gate2_grants_iac.py tests/unit/test_kit_wheel_pins.py tests/unit/test_demo_ops.py -q`, then the full bundle suite. Expected: all pass.

- [ ] **Step 6: Commit**
```bash
git add src/demo/join_run.py tests/unit/test_join_run.py resources/jobs_demo.yml databricks.yml src/schema/grants/gate2_grants.sql tests/unit/test_gate2_grants_iac.py tests/unit/test_kit_wheel_pins.py
git commit -m "runs: join_run job: the kit's join_run with SCIM eligibility (empty group: any workspace user), hat and its record in one transaction

Co-authored-by: Isaac <no-reply@databricks.com>"
```

---

### Task 5: Governance seams for two-person approval

**Files:**
- Modify: `app/src/fraud_false_decline_demo/backend/live/governance.py`, `app/src/fraud_false_decline_demo/backend/live/approval_state.py`
- Test: `app/tests/test_governance_quorum.py` (create)

**Interfaces:**
- Consumes: kit `ApprovedAction.co_approvals`, `ExactApprovalBroker.execute_quorum`, `CapabilityAuthorizer`
- Produces: `RoutingChange.co_approvers: tuple[ActingPrincipal, ...] = ()` (new last field); `approval_digest_of(action: ApprovedAction) -> str`; `Governance.authorizer_for: Callable[[FraudIdentityAttestor], CapabilityAuthorizer] | None = None` (new last field); `Governance.propose(record, now, writer=None, proposed_at: datetime | None = None)`; `LakebaseApprovalExecutor.state_class = LakebaseApprovalState`.

- [ ] **Step 1: Write the failing test** `app/tests/test_governance_quorum.py`

```python
"""ADR 0023 item 7: the governance seams a run's two-person approval needs (live/governance.py). A proposal is rebuilt at
its first approval's time, a run brings its own authorizer, and the audit names both approvers and binds the kit record."""
import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fins_coworker import ApprovalDeniedError, Capability, OBOIdentity

from fraud_false_decline_demo.backend.live import governance as G
from fraud_false_decline_demo.backend.live.approval_state import LakebaseApprovalExecutor, LakebaseApprovalState

from .fakes import AGENT_SP, broker_plane, proposal_record

NOW = datetime(2026, 11, 5, 18, 0, tzinfo=UTC)
OWNER, CO = "spencer.cook@databricks.com", "marc.leprince@databricks.com"
US = timedelta(microseconds=1)


class Both:
    """Approves anyone attested on this request, or an absent (subject, email) whose envelope the tile issued."""

    def __init__(self, attestor, absent=()):
        self.attestor, self.absent = attestor, set(absent)

    async def authorize(self, principal, capability):
        if principal.subject == AGENT_SP:
            return capability is Capability.INVESTIGATE
        return capability is Capability.APPROVE and (
            self.attestor.subject_of(principal.email) == principal.subject
            or (principal.subject, principal.email) in self.absent)


def plane():
    p = broker_plane(now=lambda: NOW)
    rec = proposal_record()
    p.ledger.add(rec)
    p.me.user("owner-tok", "1001", OWNER)
    p.me.user("co-tok", "1002", CO)
    return p, rec


def test_a_proposal_rebuilt_at_its_first_time_has_the_same_digest():
    p, rec = plane()

    async def three():
        _, _, first = await p.governance.propose(rec, NOW)
        _, _, again = await p.governance.propose(rec, NOW + timedelta(minutes=3), proposed_at=NOW)
        _, _, later = await p.governance.propose(rec, NOW + timedelta(minutes=3))
        return first, again, later

    first, again, later = asyncio.run(three())
    assert again.digest == first.digest and later.digest != first.digest
    assert again.expires_at == NOW + G.APPROVAL_TTL


def test_a_run_authorizer_replaces_the_group_roster_and_the_default_is_unchanged():
    p, rec = plane()
    p.me.user("reader-tok", "1003", "reader@x", groups=())
    reader = OBOIdentity("reader@x", "reader-tok")

    async def approve(g):
        broker, _, proposal = await g.propose(rec, NOW, writer=reader)
        return await broker.approve(proposal, identity=reader, approved_at=NOW + US)

    assert asyncio.run(approve(replace(p.governance, authorizer_for=lambda a: Both(a)))).approver.email == "reader@x"
    with pytest.raises(ApprovalDeniedError):
        asyncio.run(approve(p.governance))  # the default still wants the approvers group


def test_a_two_person_change_records_both_approvers_and_the_kits_combined_digest():
    p, rec = plane()
    owner, co = OBOIdentity(OWNER, "owner-tok"), OBOIdentity(CO, "co-tok")

    async def flow():
        b1, _, proposal = await replace(p.governance, authorizer_for=lambda a: Both(a)).propose(rec, NOW, writer=owner)
        first = await b1.approve(proposal, identity=owner, approved_at=NOW + US)
        g2 = replace(p.governance, authorizer_for=lambda a: Both(a, absent={("1001", OWNER)}))
        b2, _, again = await g2.propose(rec, NOW + timedelta(minutes=1), writer=co, proposed_at=NOW)
        second = await b2.approve(again, identity=co, approved_at=NOW + timedelta(minutes=1))

        async def issued(digest):
            return digest in {first.envelope_digest, second.envelope_digest}

        return await b2.execute_quorum(again, [first, second], quorum=2, identity=co, issued=issued,
                                       executed_at=NOW + timedelta(minutes=1) + US)

    _, record = asyncio.run(flow())
    [change] = p.store.writes
    assert change.approver.email == CO and [a.email for a in change.co_approvers] == [OWNER]
    assert change.approval_envelope_digest == record.approval_digest and record.co_approver_subjects == ("1001",)
    assert {a["approval_envelope_digest"] for a in p.store.audit} == {record.approval_digest}


def test_a_one_person_change_keeps_its_envelope_digest_and_no_co_approvers():
    p, rec = plane()
    applied = p.governance.approve(rec, OBOIdentity(OWNER, "owner-tok"))
    [change] = p.store.writes
    assert change.co_approvers == () and change.approval_envelope_digest == applied.approval.envelope_digest


def test_the_approval_executor_names_its_state_class():
    assert LakebaseApprovalExecutor.state_class is LakebaseApprovalState
```

- [ ] **Step 2: Run it and see it fail**

Run: `cd app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest tests/test_governance_quorum.py -q`. Expected: TypeError on the `proposed_at` and `authorizer_for` keywords, AttributeError on `co_approvers` and `state_class`.

- [ ] **Step 3: Implement**

In `governance.py`:
1. Add `CapabilityAuthorizer` to the `from fins_coworker import (...)` list.
2. `RoutingChange`: add the last field `co_approvers: tuple[ActingPrincipal, ...] = ()  # the other approvers of a two-person change (ADR 0023 item 7)`.
3. Above `class RoutingDispatcher`, add:
```python
def approval_digest_of(action: ApprovedAction) -> str:
    """The approval digest the kit's execution record carries: the one envelope's, or for a two-person change the kit's
    combined digest over both envelopes (ExactApprovalBroker.execute_quorum), so the audit binds the record exactly."""
    if not action.co_approvals:
        return action.approval.envelope_digest
    digests = sorted([action.approval.envelope_digest, *(a.envelope_digest for a in action.co_approvals)])
    return hashlib.sha256(json.dumps({"quorum": digests}, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode()).hexdigest()
```
4. In `RoutingDispatcher.dispatch`, `self._store.write(RoutingChange(...))`: set `approval_envelope_digest=approval_digest_of(action)` and add `co_approvers=tuple(a.approver for a in action.co_approvals)`.
5. `Governance`: after `clock`, add the field `authorizer_for: Callable[[FraudIdentityAttestor], CapabilityAuthorizer] | None = None  # a run's own authorizer (live/run_quorum.py); None is the approvers-group roster`. In `broker()`, build `authorizer = self.authorizer_for(attestor) if self.authorizer_for is not None else FraudCapabilityAuthorizer(attestor, self.agent_sp, self.approvers_group)` and pass it to `ExactApprovalBroker`.
6. `propose`: change the signature to `async def propose(self, record, now, writer=None, proposed_at: datetime | None = None)`. Add the docstring line "`proposed_at` rebuilds the same kit proposal a first approval was made on (its digest binds the time)." Set `at = proposed_at if proposed_at is not None else now`, and pass `proposed_at=at, expires_at=at + APPROVAL_TTL`.

In `approval_state.py`, `LakebaseApprovalExecutor`: add the class attribute `state_class = LakebaseApprovalState  # a run's executor swaps in its own state (live/run_record.py)`. In `transact`, change `state = LakebaseApprovalState(conn, self._segments)` to `state = self.state_class(conn, self._segments)`.

- [ ] **Step 4: Run the tests and see them pass**

Run: `cd app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest tests/test_governance_quorum.py tests/test_kit_broker.py tests/test_approval_gate.py tests/test_reconstruction.py -q`, then the full app suite and `.venv/bin/python -m pytest tests/unit/test_gate2_governance_contract.py -q` from the root. Expected: all pass.

- [ ] **Step 5: Commit**
```bash
git add app/src/fraud_false_decline_demo/backend/live/governance.py app/src/fraud_false_decline_demo/backend/live/approval_state.py app/tests/test_governance_quorum.py
git commit -m "governance: seams for two-person approval (rebuilt proposal time, a run's authorizer, both approvers and the combined digest in the audit)

Co-authored-by: Isaac <no-reply@databricks.com>"
```

---

### Task 6: The run record on the branch (app)

**Files:**
- Create: `app/src/fraud_false_decline_demo/backend/live/run_record.py`, `app/tests/test_run_record.py`, `tests/unit/test_run_record_grants.py`
- Modify: `app/src/fraud_false_decline_demo/backend/live/runs.py`, `app/src/fraud_false_decline_demo/backend/datasource.py` (`from_env` only), `app/tests/test_run_approval.py`

**Interfaces:**
- Consumes: the Task 2 DDL columns; `RoutingChange.co_approvers` and `state_class` from Task 5.
- Produces:
  - `run_record.person_of(email) -> str`, `condition_logic(row) -> str`, `WindowLock(proposal_id: str, lock: QuorumLock, proposed_at: datetime)`, `APPROVAL_COLUMNS`, `AUDIT_COLUMNS`, the SQL constants named below, `envelope_row(proposal_id, env) -> dict` and `envelope_from_row(row) -> ApprovalEnvelope`.
  - `RunBook(host, database, user, credential, connect=None)` with `hat_of(run_name, person) -> Hat | None`, `co_approver_held(run_name) -> bool`, `lock(proposal_id, now) -> WindowLock | None`, `approvals(kit_digest) -> list[ApprovalEnvelope]`, `issued(envelope_digest) -> bool`, `approver_issued(subject, email) -> bool`, `audit_rows(proposal_digest)`, `all_audit()`, `applied(proposal_digest)`, `audit_for(proposal_ids) -> dict[str, dict]`, `rule_version_ids(ids) -> set[int]` and `executions_by_key(key) -> list[ApprovalExecutionRecord]`.
  - `RunBookWriter(connect)` with `save_lock(proposal_id, lock, proposed_at)` and `record_approval(proposal_id, env)`.
  - `RunApprovalState` (adds `record_change(change)`) and `RunApprovalExecutor`.
  - `runs.run_name_of(run) -> str`, `RunRuleVersionStore(book)` and `run_governance(base, run, *, book, database, app_user, app_credential)`.
  - This module imports only the standard library, the kit, `.approval_state` and `.governance`. The RUNS gate loads it without FastAPI (Task 11).

- [ ] **Step 1: Write the failing tests**

`app/tests/test_run_record.py`:
```python
"""ADR 0023 item 3: a run's record on its branch (live/run_record.py). Reads go as the app SP; the two writes outside the
approval transaction go on the approving person's own role; the approval transaction writes the run schema only."""
import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fins_coworker import ActingPrincipal, ApprovalExecutionRecord, OBOIdentity
from fins_coworker.runs import Hat, QuorumLock

from fraud_false_decline_demo.backend.live import run_record as RR
from fraud_false_decline_demo.backend.live import runs as R
from fraud_false_decline_demo.backend.live.approval_state import bound
from fraud_false_decline_demo.backend.live.governance import APPROVAL_TTL

from .fakes import broker_plane, proposal_record

NOW = datetime(2026, 11, 5, 18, 0, tzinfo=UTC)
OWNER = "spencer.cook@databricks.com"


class Cursor:
    def __init__(self, names, rows, rowcount=0):
        self.description = [SimpleNamespace(name=n) for n in names]
        self._rows, self.rowcount = list(rows), rowcount

    def fetchall(self):
        return list(self._rows)


class Conn:
    """A psycopg connection: each statement with its parameters, and canned answers keyed by the exact SQL."""

    def __init__(self, answers=None, rowcount=3):
        self.calls, self.answers, self.rowcount, self.committed, self.closed = [], answers or {}, rowcount, 0, False

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        names, rows = self.answers.get(sql, ([], []))
        return Cursor(names, rows, self.rowcount)

    def commit(self):
        self.committed += 1

    def rollback(self):
        pass

    def close(self):
        self.closed = True


def book(answers=None):
    conn, seen = Conn(answers), {}

    def connect(**kw):
        seen.update(kw)
        return conn

    return RR.RunBook("ep-run.host", "fraud_online", "app-sp", lambda: "app-token", connect=connect), conn, seen


def change():
    rows = [{"rule_version_id": 101002, "fraud_rule_id": 101, "segment_code": "T3MXTRV", "deciding_source": "issuer_inhouse",
             "decline_threshold": 700, "review_threshold": 650, "static_rules": [], "version_number": "2"}]
    return SimpleNamespace(rows=rows, version="2", proposal=SimpleNamespace(proposal_id="prop-1-rabc", proposal_digest="d" * 64),
                           approver=ActingPrincipal("1002", "marc.leprince@databricks.com"),
                           executed_at="2026-11-05T18:00:00.000000Z", kit_proposal_digest="k" * 64,
                           approval_envelope_digest="e" * 64, idempotency_key="i" * 64, proposer_subject="agent-sp",
                           co_approvers=(ActingPrincipal("1001", OWNER),))


def test_the_book_reads_hats_and_locks_on_the_branch_as_the_app_sp():
    b, conn, seen = book({RR.HAT_SQL: (["hat"], [("co_approver",)]), RR.CO_APPROVER_SQL: (["count"], [(1,)]),
                          RR.LOCK_SQL: (["kit_proposal_digest", "quorum", "proposed_at", "locked_at"], [("k" * 64, 2, NOW, NOW)])})
    assert b.hat_of("run-1711f4ac", "marc@x") is Hat.CO_APPROVER and b.co_approver_held("run-1711f4ac")
    later = NOW + timedelta(minutes=1)
    assert b.lock("prop-1", later) == RR.WindowLock("prop-1", QuorumLock("k" * 64, 2, NOW), NOW)
    assert conn.calls[-1][1] == {"proposal_id": "prop-1", "since": later - APPROVAL_TTL}
    assert (seen["user"], seen["password"], seen["host"]) == ("app-sp", "app-token", "ep-run.host")


def test_an_issued_envelope_round_trips_through_its_row_exactly():
    p = broker_plane(now=lambda: NOW)
    rec = proposal_record()
    p.ledger.add(rec)
    p.me.user("owner-tok", "1001", OWNER)
    owner = OBOIdentity(OWNER, "owner-tok")

    async def issue():
        broker, _, proposal = await p.governance.propose(rec, NOW, writer=owner)
        return await broker.approve(proposal, identity=owner, approved_at=NOW + timedelta(microseconds=1))

    env = asyncio.run(issue())
    row = RR.envelope_row("prop-1", env)
    assert row["kit_proposal_digest"] == env.exact_proposal_digest and row["effect"] == "consequential"
    assert RR.envelope_from_row(row) == env
    b, _, _ = book({RR.APPROVALS_SQL: (list(RR.APPROVAL_COLUMNS), [tuple(row[c] for c in RR.APPROVAL_COLUMNS)])})
    assert b.approvals(env.exact_proposal_digest) == [env]


def test_the_writer_commits_each_write_on_the_persons_own_connection():
    conn = Conn()
    RR.RunBookWriter(lambda: conn).save_lock("prop-1", QuorumLock("k" * 64, 2, NOW), NOW)
    assert conn.calls == [(RR.LOCK_INSERT_SQL, {"kit_proposal_digest": "k" * 64, "proposal_id": "prop-1", "quorum": 2,
                                                "proposed_at": NOW, "locked_at": NOW})]
    assert conn.committed == 1 and conn.closed
    assert RR.LOCK_INSERT_SQL.endswith("ON CONFLICT DO NOTHING") and RR.APPROVAL_INSERT_SQL.endswith("ON CONFLICT DO NOTHING")


def test_the_run_transaction_writes_the_run_schema_and_nothing_else():
    conn = Conn(rowcount=3)
    state = RR.RunApprovalState(conn, ["T3MXTRV"])
    assert asyncio.run(state.claim_approval("p", "a", "i")) is True
    rec = ApprovalExecutionRecord(exact_proposal_digest="k" * 64, approval_digest="c" * 64, case_id="prop-1",
                                  case_version=1, tool_name="apply_routing_change", idempotency_key="i" * 64,
                                  proposer_subject="agent", approver_subject="1002", executed_at=NOW,
                                  result_digest="r" * 64, co_approver_subjects=("1001",))
    asyncio.run(state.complete_approval(rec))
    state.record_change(change())
    sqls = [s for s, _ in conn.calls]
    assert sqls == [RR.CLAIM_SQL, RR.COMPLETE_SQL, RR.RULE_VERSION_INSERT_SQL, RR.AUDIT_INSERT_SQL]
    assert conn.calls[1][1]["co_approver_subjects"] == ["1001"]
    assert conn.calls[3][1]["co_approver_emails"] == [OWNER] and conn.calls[3][1]["approval_envelope_digest"] == "e" * 64
    assert not [s for s in sqls if "approvals." in s or "fraud." in s or "idm_ext." in s]


def test_the_run_store_writes_only_inside_the_branch_transaction_and_reads_the_book():
    b, _, _ = book()
    store = R.RunRuleVersionStore(b)
    with pytest.raises(RuntimeError):
        store.write(change(), None)
    seen = []
    tx = SimpleNamespace(record_change=seen.append)
    c = change()
    with bound(tx):
        store.write(c, None)
    assert seen == [c] and store.applied("d" * 64) == []


def test_run_governance_points_the_store_and_the_executor_at_the_branch():
    p = broker_plane(now=lambda: NOW)
    run = R.run_from_row({"run_id": "r1", "presenter": OWNER, "lakebase_branch": "projects/p/branches/run-1711f4ac",
                          "lakebase_host": "h", "lakebase_endpoint": "e", "expires_at": "2026-11-05 20:00:00", "ended": "false"})
    b, _, _ = book()
    gov = R.run_governance(p.governance, run, book=b, database="fraud_online", app_user="app-sp", app_credential=lambda e: "t")
    assert isinstance(gov.store, R.RunRuleVersionStore) and R.run_name_of(run) == "run-1711f4ac"
    assert gov.executor_for(["T3MXTRV"], OBOIdentity(OWNER, "tok")).state_class is RR.RunApprovalState
```

`tests/unit/test_run_record_grants.py`:
```python
"""The co-approver hat (src/demo/hats.py) grants exactly the run tables the app's run approval writes, and the app SP reads
exactly the run tables the app's RunBook reads (app/.../live/run_record.py)."""
import re
from pathlib import Path

from src.demo import hats as H

SRC = (Path(__file__).resolve().parents[2] / "app/src/fraud_false_decline_demo/backend/live/run_record.py").read_text()


def test_the_hats_and_the_app_agree_on_the_run_tables():
    assert set(re.findall(r"INSERT INTO (run\.[a-z_]+)", SRC)) == set(H.APPROVAL_WRITES)
    assert set(re.findall(r"FROM (run\.[a-z_]+)", SRC)) == set(H.APP_SP_READS)
    assert "import fastapi" not in SRC and "from .lakebase" not in SRC and "..core" not in SRC
```

In `app/tests/test_run_approval.py`, delete `test_run_store_writes_the_run_table_and_an_audit_row_with_the_run_never_fraud_rule_version`, its `change()` helper and its `Session` usage if nothing else needs them. Keep `Session` if `live()` still uses it (it does).

- [ ] **Step 2: Run the tests and see them fail**

Run: `cd app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest tests/test_run_record.py -q` and `cd .. && .venv/bin/python -m pytest tests/unit/test_run_record_grants.py -q`. Expected: ModuleNotFoundError `run_record` and FileNotFoundError.

- [ ] **Step 3: Implement `live/run_record.py`**

Module docstring: the record on the branch. It covers `RunBook` (app SP reads, one short connection per read), `RunBookWriter` (the quorum lock and issued envelopes on the approving person's own role, committed at once, so the app SP can never issue an approval) and `RunApprovalState` and `RunApprovalExecutor` (the kit transaction on `run.*`). It imports only the standard library, the kit, approval_state and governance. Code:
```python
from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fins_coworker import ActingPrincipal, ApprovalEnvelope, ApprovalExecutionRecord, Capability, ToolEffect
from fins_coworker.runs import Hat, QuorumLock

from .approval_state import EXECUTION_COLUMNS, LakebaseApprovalExecutor, LakebaseApprovalState
from .governance import APPROVAL_TTL, RoutingChange


def person_of(email: str | None) -> str:
    """A person as a run knows them: the attested email, stripped. Exactly this string is their Postgres role name on the
    run branch (ADR 0023 item 6); it is compared with the run's owner without case, as the kit does."""
    return (email or "").strip()


def condition_logic(r: Mapping[str, Any]) -> str:
    return json.dumps({k: r[k] for k in ("segment_code", "deciding_source", "decline_threshold", "review_threshold",
                                         "static_rules")}, sort_keys=True)


def _z(t: Any) -> Any:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ") if isinstance(t, datetime) else t


APPROVAL_COLUMNS = ("envelope_digest", "kit_proposal_digest", "proposal_id", "approver_subject", "approver_email",
                    "approved_at", "case_id", "case_version", "tool_name", "effect", "required_capability",
                    "registry_digest", "scope_digest", "schema_version")
AUDIT_COLUMNS = ("rule_version_id", "segment_code", "version_number", "proposal_id", "proposal_digest",
                 "kit_proposal_digest", "approval_envelope_digest", "idempotency_key", "proposer_subject",
                 "approver_subject", "approver_email", "executed_at", "co_approver_subjects", "co_approver_emails")
_AUDIT_SELECT = f"SELECT {', '.join(AUDIT_COLUMNS)}, NULL::timestamptz AS lakebase_committed_at FROM run.routing_change_audit"

HAT_SQL = "SELECT hat FROM run.hat_grant WHERE run_name = %(run)s AND person = %(person)s"
CO_APPROVER_SQL = "SELECT count(*) AS count FROM run.hat_grant WHERE run_name = %(run)s AND hat = 'co_approver'"
LOCK_SQL = ("SELECT kit_proposal_digest, quorum, proposed_at, locked_at FROM run.quorum_lock WHERE proposal_id = "
            "%(proposal_id)s AND proposed_at > %(since)s ORDER BY proposed_at, kit_proposal_digest LIMIT 1")
APPROVALS_SQL = (f"SELECT {', '.join(APPROVAL_COLUMNS)} FROM run.approval WHERE kit_proposal_digest = %(digest)s "
                 "ORDER BY approved_at, approver_subject")
ISSUED_SQL = "SELECT count(*) AS count FROM run.approval WHERE envelope_digest = %(digest)s"
APPROVER_ISSUED_SQL = ("SELECT count(*) AS count FROM run.approval WHERE approver_subject = %(subject)s "
                       "AND approver_email = %(email)s")
AUDIT_SQL = _AUDIT_SELECT + " ORDER BY executed_at, segment_code"
AUDIT_BY_DIGEST_SQL = _AUDIT_SELECT + " WHERE proposal_digest = %(digest)s ORDER BY segment_code"
AUDIT_FOR_SQL = ("SELECT proposal_id, max(version_number) AS version_number, max(approver_email) AS approver_email, "
                 "max(executed_at) AS executed_at, max(approval_envelope_digest) AS approval_envelope_digest "
                 "FROM run.routing_change_audit WHERE proposal_id = ANY(%(ids)s) GROUP BY proposal_id")
RULE_VERSIONS_SQL = "SELECT rule_version_id FROM run.rule_version WHERE rule_version_id = ANY(%(ids)s)"
EXECUTIONS_BY_KEY_SQL = (f"SELECT {', '.join(EXECUTION_COLUMNS)}, co_approver_subjects FROM run.approval_executions "
                         "WHERE idempotency_key = %(key)s")
LOCK_INSERT_SQL = ("INSERT INTO run.quorum_lock (kit_proposal_digest, proposal_id, quorum, proposed_at, locked_at) VALUES "
                   "(%(kit_proposal_digest)s, %(proposal_id)s, %(quorum)s, %(proposed_at)s, %(locked_at)s) ON CONFLICT DO NOTHING")
APPROVAL_INSERT_SQL = (f"INSERT INTO run.approval ({', '.join(APPROVAL_COLUMNS)}) VALUES "
                       f"({', '.join(f'%({c})s' for c in APPROVAL_COLUMNS)}) ON CONFLICT DO NOTHING")
CLAIM_SQL = ("INSERT INTO run.approval_claims (claim_kind, claim_digest) VALUES ('proposal', %(proposal)s), "
             "('approval', %(approval)s), ('idempotency', %(idempotency)s) ON CONFLICT DO NOTHING")
COMPLETE_SQL = (f"INSERT INTO run.approval_executions ({', '.join(EXECUTION_COLUMNS)}, co_approver_subjects) VALUES "
                f"({', '.join(f'%({c})s' for c in EXECUTION_COLUMNS)}, %(co_approver_subjects)s)")
RULE_VERSION_INSERT_SQL = ("INSERT INTO run.rule_version (rule_version_id, fraud_rule_id, segment_code, version_number, "
                           "condition_logic, proposal_id, approver_email, executed_at) VALUES (%(rule_version_id)s, "
                           "%(fraud_rule_id)s, %(segment_code)s, %(version_number)s, %(condition_logic)s::jsonb, "
                           "%(proposal_id)s, %(approver_email)s, %(executed_at)s)")
AUDIT_INSERT_SQL = (f"INSERT INTO run.routing_change_audit ({', '.join(AUDIT_COLUMNS)}) VALUES "
                    f"({', '.join(f'%({c})s' for c in AUDIT_COLUMNS)})")


@dataclass(frozen=True)
class WindowLock:
    """A proposal's quorum lock and the time of its kit proposal (the second approver rebuilds the same proposal)."""
    proposal_id: str
    lock: QuorumLock
    proposed_at: datetime


def envelope_row(proposal_id: str, env: ApprovalEnvelope) -> dict[str, Any]:
    return {"envelope_digest": env.envelope_digest, "kit_proposal_digest": env.exact_proposal_digest,
            "proposal_id": proposal_id, "approver_subject": env.approver.subject, "approver_email": env.approver.email,
            "approved_at": env.approved_at, "case_id": env.case_id, "case_version": env.case_version,
            "tool_name": env.tool_name, "effect": env.effect.value, "required_capability": env.required_capability.value,
            "registry_digest": env.registry_digest, "scope_digest": env.scope_digest, "schema_version": env.schema_version}


def envelope_from_row(r: Mapping[str, Any]) -> ApprovalEnvelope:
    return ApprovalEnvelope(
        exact_proposal_digest=str(r["kit_proposal_digest"]),
        approver=ActingPrincipal(str(r["approver_subject"]), str(r["approver_email"])), approved_at=r["approved_at"],
        case_id=str(r["case_id"]), case_version=int(r["case_version"]), tool_name=str(r["tool_name"]),
        effect=ToolEffect(r["effect"]), required_capability=Capability(r["required_capability"]),
        registry_digest=str(r["registry_digest"]), scope_digest=str(r["scope_digest"]),
        envelope_digest=str(r["envelope_digest"]), schema_version=str(r["schema_version"]))


def _audit(r: Mapping[str, Any]) -> dict[str, Any]:
    return {**r, "executed_at": _z(r["executed_at"]), "co_approver_subjects": list(r["co_approver_subjects"] or []),
            "co_approver_emails": list(r["co_approver_emails"] or [])}
```
`RunBook`: the `__init__` defaults `connect` to `psycopg.connect` (imported lazily) and stores host, database, user and credential. `_rows(sql, params=None)` opens `self._connect(host=..., dbname=..., user=..., password=self._credential(), sslmode="require", prepare_threshold=0)` as a context manager, runs `conn.execute(sql, dict(params or {}))`, and zips `cur.description` names with `cur.fetchall()`. `_count(sql, params)` returns `int(next(iter(rows[0].values())))` if there are rows, else 0. The methods, each one statement:
- `hat_of` returns `Hat(rows[0]["hat"])` or None.
- `co_approver_held` returns `_count(CO_APPROVER_SQL, {"run": run_name}) > 0`.
- `lock(proposal_id, now)` reads `LOCK_SQL` with `{"proposal_id": proposal_id, "since": now - APPROVAL_TTL}` and builds `WindowLock(proposal_id, QuorumLock(str(digest), int(quorum), locked_at), proposed_at)`.
- `approvals` maps `envelope_from_row` over `APPROVALS_SQL` with `{"digest": ...}`.
- `issued` uses `_count(ISSUED_SQL)`; `approver_issued` uses `_count(APPROVER_ISSUED_SQL)`.
- `audit_rows` maps `_audit` over `AUDIT_BY_DIGEST_SQL`; `all_audit` maps `_audit` over `AUDIT_SQL`.
- `applied(d)` projects `audit_rows(d)` to `rule_version_id, segment_code, version_number, proposal_digest, approver_email`.
- `audit_for(ids)` returns `{}` for no ids, else `{str(r["proposal_id"]): {**r, "executed_at": _z(r["executed_at"])}}` from `AUDIT_FOR_SQL` with `{"ids": list(ids)}`.
- `rule_version_ids(ids)` returns `set()` for none, else ints from `RULE_VERSIONS_SQL`.
- `executions_by_key(key)` returns `ApprovalExecutionRecord(**{c: r[c] for c in EXECUTION_COLUMNS}, co_approver_subjects=tuple(r["co_approver_subjects"] or ()))`.

`RunBookWriter(connect)`: `_write(sql, params)` opens a connection, executes, commits, rolls back on any exception, and always closes. `save_lock` passes `{"kit_proposal_digest": lock.proposal_digest, "proposal_id": ..., "quorum": lock.quorum, "proposed_at": proposed_at, "locked_at": lock.locked_at}`. `record_approval` passes `envelope_row(proposal_id, env)`.

`RunApprovalState(LakebaseApprovalState)` overrides `claim_approval` with `CLAIM_SQL` (same parameters as the parent, returns `rowcount == 3`) and `complete_approval` with `COMPLETE_SQL` (`{**{c: getattr(record, c) for c in EXECUTION_COLUMNS}, "co_approver_subjects": list(record.co_approver_subjects)}`). It adds `record_change(change: RoutingChange)`, which first executes `RULE_VERSION_INSERT_SQL` for each row (`rule_version_id, fraud_rule_id, segment_code, version_number=change.version, condition_logic=condition_logic(r), proposal_id=change.proposal.proposal_id, approver_email=change.approver.email, executed_at=change.executed_at`). Then, for each row, it executes `AUDIT_INSERT_SQL` with every `AUDIT_COLUMNS` key: `approver_subject=change.approver.subject` (exact, not grouped, because a branch is not scanned by T7 and reconstruction ungroups both forms), `co_approver_subjects=[a.subject for a in change.co_approvers]` and `co_approver_emails=[a.email for a in change.co_approvers]`. `class RunApprovalExecutor(LakebaseApprovalExecutor): state_class = RunApprovalState`.

- [ ] **Step 4: Rewrite `live/runs.py`**

Update the docstring: the store writes the branch record inside the transaction, never fraud.rule_version, idm_ext.rule_version_run or fraud_ops.routing_change_audit. The transaction runs as the approving person's own role. Remove `json`, the `.uc` imports, `group_long_runs`, `Session`, `_RUN_VERSION_INSERT_SQL`, `_RUN_AUDIT_INSERT_SQL` and the local `condition_logic`. Add imports of `parse_run_name` (kit), `active_transaction` (approval_state), and `RunApprovalExecutor`, `RunBook`, `person_of` (run_record). Keep `RUN_SQL`, `Run`, `run_from_row` and `BranchRouting` unchanged. Add:
```python
def run_name_of(run: Run) -> str:
    """The run's public name (`run-` and 8 hex), from its branch."""
    return parse_run_name(run.branch)


class RunRuleVersionStore:
    """`RuleVersionStore` for one run, on its branch: reads through the run's book (app SP); the write inside the run's
    approval transaction (RunApprovalState.record_change), never Unity Catalog."""

    def __init__(self, book: RunBook):
        self._book = book

    def applied(self, proposal_digest: str) -> list[dict[str, Any]]:
        return self._book.applied(proposal_digest)

    def audit_rows(self, proposal_digest: str) -> list[dict[str, Any]]:
        return self._book.audit_rows(proposal_digest)

    def write(self, change, approver) -> None:
        record = getattr(active_transaction(), "record_change", None)
        if record is None:
            raise RuntimeError("a run's change is recorded only inside its branch's approval transaction")
        record(change)


def run_governance(base: Governance, run: Run, *, book: RunBook, database: str, app_user: str,
                   app_credential: Callable[[str], str]) -> Governance:
    def executor_for(segments, writer):
        role = person_of(writer.email if writer is not None else "")
        approver = ApproverLakebase(run.host, database, role, run.endpoint, base.user_client)
        return RunApprovalExecutor(lambda: approver.connect(writer), segments)

    return dataclasses.replace(base, store=RunRuleVersionStore(book),
                               routing=BranchRouting(run.host, database, app_user, lambda: app_credential(run.endpoint)),
                               executor_for=executor_for)
```
`active_transaction()` raises RuntimeError outside a transaction, which the test expects.

- [ ] **Step 5: Update `datasource.py` `LiveDataSource.from_env`**

Replace the `run_governance_for` block with:
```python
        from .live.run_record import RunBook
        from .live.runs import run_governance

        def app_credential(endpoint: str) -> str:
            return parts.service_client.postgres.generate_database_credential(endpoint=endpoint).token

        def run_book_for(run):
            return RunBook(run.host, cfg.lakebase_database, cfg.lakebase_user, lambda: app_credential(run.endpoint))

        def run_governance_for(run):
            return run_governance(governance, run, book=run_book_for(run), database=cfg.lakebase_database,
                                  app_user=cfg.lakebase_user, app_credential=app_credential)
```

- [ ] **Step 6: Run the tests and see them pass**

Run: `cd app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest tests/test_run_record.py tests/test_run_approval.py tests/test_api_schema_snapshot.py -q`, then the full app suite. Then from the root: `.venv/bin/python -m pytest tests/unit/test_run_record_grants.py -q`. Expected: all pass.

- [ ] **Step 7: Commit**
```bash
git add app/src/fraud_false_decline_demo/backend/live/run_record.py app/src/fraud_false_decline_demo/backend/live/runs.py app/src/fraud_false_decline_demo/backend/datasource.py app/tests/test_run_record.py app/tests/test_run_approval.py tests/unit/test_run_record_grants.py
git commit -m "runs: a run's approval writes its branch record (schema run) in the kit transaction; never UC rule_version_run or the UC audit

Co-authored-by: Isaac <no-reply@databricks.com>"
```

---

### Task 7: Run views read the branch record

**Files:**
- Modify: `app/src/fraud_false_decline_demo/backend/datasource.py`
- Test: `app/tests/test_run_approval.py`

**Interfaces:**
- Consumes: `RunBook` (Task 6).
- Produces: `LiveDataSource(..., run_book_for: Callable[[Run], RunBook] | None = None)`, carried through `bind`; `with_run_audit(rows, audit) -> list[dict]`; `run_record_facts(book, proposal_digest) -> tuple[list, list]`; `_approval_binding(row, *, audit_rows=None, read_executions=None)`. `_RUN_RECORD_VERSIONS_SQL` is deleted.

- [ ] **Step 1: Write the failing tests** in `app/tests/test_run_approval.py`

Add `from pathlib import Path` to the imports. In `test_presenter_view_reads_the_run_and_its_versions_and_is_off_without_the_flag`, delete the line that asserts on `D._RUN_RECORD_VERSIONS_SQL`. Append:
```python
def test_a_run_proposal_takes_its_approval_from_the_branch_record():
    pending = {"proposal_id": "prop-1-rabc", "applied_version": None, "approver_email": None, "executed_at": None,
               "approval_envelope_digest": None, "run_id": "r1"}
    other = {**pending, "proposal_id": "prop-2-rabc"}
    audit = {"prop-1-rabc": {"proposal_id": "prop-1-rabc", "version_number": "2", "approver_email": "marc@x",
                             "executed_at": "2026-11-05T18:00:00.000000Z", "approval_envelope_digest": "c" * 64}}
    got = D.with_run_audit([pending, other], audit)
    assert got[0]["applied_version"] == "2" and got[0]["approver_email"] == "marc@x" and got[0]["approval_envelope_digest"] == "c" * 64
    assert got[1] == other and pending["applied_version"] is None


def test_run_record_facts_come_from_the_branch():
    rows = [{"proposal_digest": "d" * 64, "segment_code": "A"}, {"proposal_digest": "e" * 64, "segment_code": "B"}]
    book = SimpleNamespace(all_audit=lambda: rows)
    mine, every = D.run_record_facts(book, "d" * 64)
    assert mine == [rows[0]] and every == rows


def test_the_run_views_read_no_unity_catalog_run_record():
    src = Path(D.__file__).read_text() + Path(R.__file__).read_text()
    assert "idm_ext.rule_version_run" not in src and not hasattr(D, "_RUN_RECORD_VERSIONS_SQL")
    assert "run_book_for=self._run_book_for" in src and "run_book_for=run_book_for" in src
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest tests/test_run_approval.py -q`. Expected: AttributeError `with_run_audit` and `run_record_facts`, and the source assertions fail.

- [ ] **Step 3: Implement in `datasource.py`**
1. Delete `_RUN_RECORD_VERSIONS_SQL` and its comment. Above `_ONE_PROPOSAL_SQL`, add:
```python
def with_run_audit(rows: list[dict[str, Any]], audit: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """A run's proposal rows (UC) with their approval from the run's branch (RunBook.audit_for): a run's audit is on its
    branch, never in fraud_ops.routing_change_audit (ADR 0023 item 3). The input rows are not changed."""
    out = []
    for r in rows:
        a = audit.get(str(r["proposal_id"]))
        out.append({**r, "applied_version": a["version_number"], "approver_email": a["approver_email"],
                    "executed_at": a["executed_at"], "approval_envelope_digest": a["approval_envelope_digest"]}
                   if a else dict(r))
    return out


def run_record_facts(book: Any, proposal_digest: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(this proposal's audit rows, every audit row of the run), from the run's branch record."""
    every = book.all_audit()
    return [a for a in every if a["proposal_digest"] == proposal_digest], every
```
2. `LiveDataSource.__init__`: add the keyword `run_book_for: Callable[[Any], Any] | None = None` after `run_governance_for`, and store `self._run_book_for = run_book_for` with the comment `# the run's branch record, read as the app SP (live/run_record.RunBook); None in tests/mock`. In `bind`, pass `run_book_for=self._run_book_for`. In `from_env`, pass `run_book_for=run_book_for` to `cls(...)`.
3. `proposals()`: after `rows, active, _audit = gather(...)`, insert:
```python
        book = self._run_book_for(run) if run is not None and self._run_book_for is not None else None
        if book is not None:
            rows = with_run_audit(rows, book.audit_for([str(r["proposal_id"]) for r in rows]))
```
Change the comprehension to `self._checked(_proposal_from_row(r), r, active, book)`.
4. `_checked(self, p, row, active, book=None)`. At the top, if `book is not None and row.get("run_id")`, compute `audit, all_audit = run_record_facts(book, str(row["proposal_digest"]))`, then `binding = self._approval_binding(row, audit_rows=book.audit_rows, read_executions=lambda identity, key: book.executions_by_key(key)) if audit else None`, then `ids = sorted({int(a["rule_version_id"]) for a in audit})`, then `uc = book.rule_version_ids(ids) if ids and binding is not None and binding.status != "unreadable" else set()`. Otherwise keep the existing code path, removing its `if run_id:` branch (live rows only read `_RECORD_RULE_VERSIONS_SQL`). The rest (content check, `RecordFacts`, trail) is shared.
5. `_approval_binding(self, row, *, audit_rows=None, read_executions=None)`. Use `read_executions = read_executions or self._executions_for`. In `load()`, replace `gov.store.audit_rows(digest)` with `(audit_rows or gov.store.audit_rows)(digest)`. Keep the `gov is None or read_executions is None or not token` guard.

- [ ] **Step 4: Run the tests and see them pass**

Run: `cd app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest tests/test_run_approval.py tests/test_record_checks.py tests/test_live_datasource.py tests/test_api_schema_snapshot.py -q`, then the full app suite. Expected: all pass.

- [ ] **Step 5: Commit**
```bash
git add app/src/fraud_false_decline_demo/backend/datasource.py app/tests/test_run_approval.py
git commit -m "runs: a run's proposals, record checks and approval binding read its branch record

Co-authored-by: Isaac <no-reply@databricks.com>"
```

---

### Task 8: Two-person approval in a run

**Files:**
- Create: `app/src/fraud_false_decline_demo/backend/live/run_quorum.py`, `app/tests/test_run_quorum.py`
- Modify: `app/src/fraud_false_decline_demo/backend/live/runs.py` (`run_governance` sets `authorizer_for`), `app/src/fraud_false_decline_demo/backend/datasource.py`, `app/src/fraud_false_decline_demo/backend/models.py`, `app/tests/snapshots/api_schema.json`, `app/src/fraud_false_decline_demo/ui/lib/api.ts`, `app/tests/test_run_approval.py`

**Interfaces:**
- Consumes: kit `lock_quorum`, `QuorumLock`, `execute_quorum`; `Governance.propose(proposed_at=)` and `authorizer_for` (Task 5); `RunBook` and `RunBookWriter` (Task 6).
- Produces:
  - `run_quorum.may_approve(email, *, owner, hat) -> bool`
  - `RunCapabilityAuthorizer(attestor, agent_sp, *, owner, run_name, book)`
  - `lock_for(book, run_name, kit_digest, now, existing=None) -> QuorumLock`
  - `RunApproval(lock, mine, approvers: tuple[str, ...], applied: Applied | None)`
  - `async approve_in_run(gov, record, identity, *, book, writer, run_name, now) -> RunApproval`
  - `models.QuorumOut(needed: int, approved_by: list[str], expires_at: str)` and `ProposalOut.quorum: QuorumOut | None = None`
  - `datasource.quorum_out(book, proposal_id, now) -> QuorumOut | None`
  - `LiveDataSource(..., run_writer_for: Callable[[Run, OBOIdentity | None], RunBookWriter] | None = None)`
  - A pending response is `ApproveOut` with `proposal.status == "pending_approval"` and `proposal.quorum` set. `ApproveOut` is unchanged.

- [ ] **Step 1: Write the failing test** `app/tests/test_run_quorum.py`

```python
"""ADR 0023 item 7 in the Fraud tile (live/run_quorum.py): a run with a co-approver holding the hat at a change's first
approval needs two people, in either order, on the same exact proposal; the first is kept as pending; a solo run needs one;
the quorum never drops once locked."""
import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fins_coworker import ApprovalDeniedError, ApprovalStaleStateError, OBOIdentity
from fins_coworker.runs import Hat, QuorumLock

from fraud_false_decline_demo.backend import datasource as D
from fraud_false_decline_demo.backend.live import run_quorum as Q
from fraud_false_decline_demo.backend.live.governance import APPROVAL_TTL
from fraud_false_decline_demo.backend.live.run_record import WindowLock

from .fakes import AGENT_SP, broker_plane, proposal_record

NOW = datetime(2026, 11, 5, 18, 0, tzinfo=UTC)
OWNER, CO, RUN = "spencer.cook@databricks.com", "marc.leprince@databricks.com", "run-1711f4ac"


class Book:
    """RunBook and RunBookWriter in memory."""

    def __init__(self, hats=None):
        self.hats, self.locks, self.envelopes = dict(hats or {}), [], {}

    def hat_of(self, run_name, person):
        return self.hats.get(person)

    def co_approver_held(self, run_name):
        return Hat.CO_APPROVER in self.hats.values()

    def lock(self, proposal_id, now):
        valid = [w for w in self.locks if w.proposal_id == proposal_id and now < w.proposed_at + APPROVAL_TTL]
        return min(valid, key=lambda w: w.proposed_at, default=None)

    def save_lock(self, proposal_id, lock, proposed_at):
        if not any(w.lock.proposal_digest == lock.proposal_digest for w in self.locks):
            self.locks.append(WindowLock(proposal_id, lock, proposed_at))

    def record_approval(self, proposal_id, env):
        self.envelopes.setdefault((env.exact_proposal_digest, env.approver.subject), env)

    def approvals(self, kit_digest):
        return sorted((e for (d, _), e in self.envelopes.items() if d == kit_digest), key=lambda e: e.approved_at)

    def issued(self, digest):
        return any(e.envelope_digest == digest for e in self.envelopes.values())

    def approver_issued(self, subject, email):
        return any(e.approver.subject == subject and e.approver.email == email for e in self.envelopes.values())


def plane(hats=None, book=None):
    p = broker_plane(now=lambda: NOW)
    rec = proposal_record()
    p.ledger.add(rec)
    p.me.user("owner-tok", "1001", OWNER, groups=())
    p.me.user("co-tok", "1002", CO, groups=())
    book = book or Book(hats)
    gov = replace(p.governance, authorizer_for=lambda a: Q.RunCapabilityAuthorizer(a, AGENT_SP, owner=OWNER, run_name=RUN, book=book))
    return p, gov, rec, book


def approve(gov, rec, book, who, at=NOW):
    token = {OWNER: "owner-tok", CO: "co-tok"}[who]
    return asyncio.run(Q.approve_in_run(gov, rec, OBOIdentity(who, token), book=book, writer=book, run_name=RUN, now=at))


def test_a_solo_run_needs_one_approval():
    p, gov, rec, book = plane()
    out = approve(gov, rec, book, OWNER)
    assert out.lock.quorum == 1 and out.applied is not None and out.approvers == (OWNER,)
    assert p.store.writes[0].co_approvers == ()


@pytest.mark.parametrize(("first", "second"), [(OWNER, CO), (CO, OWNER)])
def test_a_co_approver_at_the_first_approval_makes_it_two_people_in_either_order(first, second):
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    pending = approve(gov, rec, book, first)
    assert pending.applied is None and pending.lock.quorum == 2 and pending.approvers == (first,)
    assert p.lakebase.transactions == 0 and p.store.writes == []
    done = approve(gov, rec, book, second, NOW + timedelta(minutes=2))
    [change] = p.store.writes
    assert done.applied is not None and change.approver.email == second and [a.email for a in change.co_approvers] == [first]
    assert change.approval_envelope_digest == done.applied.record.approval_digest


def test_the_same_person_twice_stays_pending():
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, OWNER)
    again = approve(gov, rec, book, OWNER, NOW + timedelta(minutes=1))
    assert again.applied is None and p.lakebase.transactions == 0 and len(book.envelopes) == 1


def test_a_locked_quorum_of_two_never_drops_to_one():
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, OWNER)
    book.co_approver_held = lambda run_name: False  # the hat store now reads no co-approver
    assert approve(gov, rec, book, OWNER, NOW + timedelta(minutes=1)).applied is None and p.store.writes == []


def test_an_expired_window_starts_a_new_one_that_still_needs_two():
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, OWNER)
    late = approve(gov, rec, book, CO, NOW + APPROVAL_TTL + timedelta(minutes=1))
    assert late.applied is None and late.lock.quorum == 2 and len(book.locks) == 2 and p.store.writes == []


def test_a_viewer_cannot_approve_and_locks_nothing():
    p, gov, rec, book = plane({CO: Hat.VIEWER})
    with pytest.raises(ApprovalDeniedError):
        approve(gov, rec, book, CO)
    assert book.locks == [] and book.envelopes == {}


def test_a_window_for_another_proposal_digest_is_refused_as_changed():
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    book.locks.append(WindowLock(rec.proposal_id, QuorumLock("x" * 64, 1, NOW), NOW))
    with pytest.raises(ApprovalStaleStateError):
        approve(gov, rec, book, OWNER)
    assert book.envelopes == {}


def test_two_first_approvals_racing_leave_one_window():
    class Racing(Book):
        def save_lock(self, proposal_id, lock, proposed_at):
            self.locks.append(WindowLock(proposal_id, QuorumLock("y" * 64, 2, NOW), NOW - timedelta(seconds=1)))
            super().save_lock(proposal_id, lock, proposed_at)

    p, gov, rec, book = plane(book=Racing({CO: Hat.CO_APPROVER}))
    with pytest.raises(ApprovalStaleStateError):
        approve(gov, rec, book, OWNER)
    assert book.envelopes == {}


def test_who_may_approve_and_the_pending_state_shown():
    assert Q.may_approve(" Spencer.Cook@databricks.com ", owner=OWNER, hat=None)
    assert Q.may_approve(CO, owner=OWNER, hat=Hat.CO_APPROVER) and not Q.may_approve(CO, owner=OWNER, hat=Hat.AUDITOR)
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, OWNER)
    q = D.quorum_out(book, rec.proposal_id, NOW + timedelta(minutes=1))
    assert q == D.QuorumOut(needed=2, approved_by=[OWNER], expires_at="2026-11-05T18:05:00Z")
    assert D.quorum_out(Book(), rec.proposal_id, NOW) is None
```
Note: `D.QuorumOut` resolves because datasource imports `QuorumOut` from models in step 3.

In `app/tests/test_run_approval.py`: add `from fins_coworker.runs import Hat`. Change the `live()` helper to `def live(run_row, email="spencer.cook@databricks.com", hats=None):` and add `ds._run_book_for = lambda run: SimpleNamespace(hat_of=lambda run_name, person: (hats or {}).get(person))` and `ds._run_writer_for = lambda run, identity: pytest.fail("no write before the run checks pass")`. Replace the `not_your_run` assertion in `test_an_ended_run_and_another_presenters_run_are_refused` with:
```python
    marc = "marc.leprince@databricks.com"
    with pytest.raises(D.ApprovalDenied, match="not_your_run"):
        live(RUN_ROW, email=marc)._approve_in_run(RECORD, "d" * 64)
    with pytest.raises(D.ApprovalDenied, match="not_your_run"):
        live(RUN_ROW, email=marc, hats={marc: Hat.AUDITOR})._approve_in_run(RECORD, "d" * 64)
    with pytest.raises(pytest.fail.Exception, match="no governance"):  # a co-approver gets past the run checks
        live(RUN_ROW, email=marc, hats={marc: Hat.CO_APPROVER})._approve_in_run(RECORD, "d" * 64)
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest tests/test_run_quorum.py tests/test_run_approval.py -q`. Expected: ModuleNotFoundError `run_quorum` and AttributeError `quorum_out`.

- [ ] **Step 3: Implement**

`live/run_quorum.py`. Its docstring summarizes the test module docstring. It imports only the kit, governance and run_record.
```python
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from fins_coworker import ApprovalEnvelope, ApprovalStaleStateError, Capability
from fins_coworker.runs import Hat, QuorumLock, lock_quorum

from .governance import Applied, Governance, ProposalRecord
from .run_record import person_of

_TICK = timedelta(microseconds=1)


def may_approve(email: str, *, owner: str, hat: Hat | None) -> bool:
    """A run's owner, or a person wearing the co-approver hat in it, may approve there. Nobody else."""
    return person_of(email).casefold() == person_of(owner).casefold() or hat is Hat.CO_APPROVER


class RunCapabilityAuthorizer:
    """`CapabilityAuthorizer` for one run. The agent SP investigates. APPROVE goes to the owner or a co-approver who is
    attested on this request, or who made an approval this run's store issued (execute_quorum re-authorizes an absent
    co-approver at execute time). The approvers-group roster does not apply in a run: the hat does."""

    def __init__(self, attestor: Any, agent_sp: str, *, owner: str, run_name: str, book: Any):
        self._attestor, self._agent, self._owner, self._run, self._book = attestor, agent_sp, owner, run_name, book

    async def authorize(self, principal, capability) -> bool:
        if principal.subject == self._agent:
            return capability is Capability.INVESTIGATE
        if capability is not Capability.APPROVE:
            return False
        here = self._attestor.subject_of(principal.email) == principal.subject
        if not here and not self._book.approver_issued(principal.subject, principal.email):
            return False
        return may_approve(principal.email, owner=self._owner, hat=self._book.hat_of(self._run, person_of(principal.email)))


def lock_for(book: Any, run_name: str, kit_digest: str, now: datetime, existing: QuorumLock | None = None) -> QuorumLock:
    """The kit's quorum lock: 2 if anyone holds the co-approver hat in this run now, else 1. An existing lock never changes."""
    return lock_quorum(kit_digest, co_approver_held=book.co_approver_held(run_name), existing=existing, now=now)


@dataclass(frozen=True)
class RunApproval:
    lock: QuorumLock
    mine: ApprovalEnvelope
    approvers: tuple[str, ...]
    applied: Applied | None  # None while the change waits for its second approval


async def approve_in_run(gov: Governance, record: ProposalRecord, identity: Any, *, book: Any, writer: Any,
                         run_name: str, now: datetime) -> RunApproval:
    window = book.lock(record.proposal_id, now)
    proposed_at = window.proposed_at if window is not None else now
    broker, _, proposal = await gov.propose(record, now, writer=identity, proposed_at=proposed_at)
    if window is not None and window.lock.proposal_digest != proposal.digest:
        raise ApprovalStaleStateError("the proposal or its routing changed since its first approval")
    lock = window.lock if window is not None else lock_for(book, run_name, proposal.digest, now)
    mine = await broker.approve(proposal, identity=identity, approved_at=now + _TICK)
    if window is None:  # this is the first approval: lock the quorum now, and only one window may win
        writer.save_lock(record.proposal_id, lock, proposed_at)
        current = book.lock(record.proposal_id, now)
        if current is None or current.lock.proposal_digest != proposal.digest:
            raise ApprovalStaleStateError("another approval of this proposal started first; approve again")
        lock = current.lock
    writer.record_approval(record.proposal_id, mine)
    stored = book.approvals(proposal.digest)
    mine = next((e for e in stored if e.approver == mine.approver), mine)
    others = [e for e in stored if e.approver.subject != mine.approver.subject]
    if lock.quorum == 2 and not others:
        return RunApproval(lock, mine, (mine.approver.email,), None)
    counted = [mine] if lock.quorum == 1 else [others[0], mine]

    async def issued(digest: str) -> bool:
        return book.issued(digest)

    result, rec = await broker.execute_quorum(proposal, counted, quorum=lock.quorum, identity=identity, issued=issued,
                                              executed_at=now + 2 * _TICK, lock=lock)
    return RunApproval(lock, mine, tuple(e.approver.email for e in counted), Applied(result=result, record=rec, approval=mine))
```

`live/runs.py` `run_governance`: add `from .run_quorum import RunCapabilityAuthorizer` and, in the `dataclasses.replace(...)` call, `authorizer_for=lambda attestor: RunCapabilityAuthorizer(attestor, base.agent_sp, owner=run.presenter, run_name=run_name_of(run), book=book)`.

`models.py`: define this before `ProposalOut`:
```python
class QuorumOut(_Strict):
    """Two-person approval in a run (ADR 0023 item 7): how many approvals the change needs, who has approved, and until
    when the first approval counts (the approval window)."""

    needed: int = Field(ge=1, le=2)
    approved_by: list[str]
    expires_at: str
```
Add `quorum: QuorumOut | None = None` as the last field of `ProposalOut`, with the comment `# a run's pending change: its quorum and who approved so far (ADR 0023 item 7)`.

`api_schema.json`: inside `components.schemas.ProposalOut.properties`, add the following, nothing else. First confirm the generated value: `cd app && FRAUD_DEMO_DATA=mock PYTHONPATH=$PWD/src .venv/bin/python -c "import json; from fraud_false_decline_demo.backend.app import app; print(json.dumps(app.openapi()['components']['schemas']['ProposalOut']['properties']['quorum']))"`. Paste exactly what it prints. It is expected to be:
```json
          "quorum": {
            "anyOf": [
              {
                "$ref": "#/components/schemas/QuorumOut"
              },
              {
                "type": "null"
              }
            ]
          },
```
`ui/lib/api.ts`: add `quorum?: QuorumOut | null;` in `ProposalOut` after `proposed_rows`. After the `ProposalsOut` type, add `export type QuorumOut = {\n    approved_by: string[];\n    expires_at: string;\n    needed: number;\n} & {\n};`.

`datasource.py`:
1. Add `import asyncio` to the imports. Add `QuorumOut` to the `.models` import list. Add `from .live.governance import APPROVAL_TTL` (extend the existing governance import).
2. Next to `with_run_audit`, add:
```python
def quorum_out(book: Any, proposal_id: str, now: datetime) -> QuorumOut | None:
    """A run proposal's open approval window: its quorum, who approved, and when the first approval stops counting."""
    window = book.lock(proposal_id, now)
    if window is None:
        return None
    return QuorumOut(needed=window.lock.quorum, approved_by=[e.approver.email for e in book.approvals(window.lock.proposal_digest)],
                     expires_at=(window.proposed_at + APPROVAL_TTL).strftime("%Y-%m-%dT%H:%M:%SZ"))
```
3. `__init__`, `bind` and `from_env`: add `run_writer_for`, the same way as `run_book_for`. In `from_env`, also add `from .live.run_record import RunBookWriter, person_of` and:
```python
        def run_writer_for(run, identity):
            role = person_of(identity.email if identity is not None else "")
            approver = ApproverLakebase(run.host, cfg.lakebase_database, role, run.endpoint, parts.warehouse.user_client)
            return RunBookWriter(lambda: approver.connect(identity))
```
4. `proposals()`: after `out = [...]`, when `book is not None`, set `now = datetime.now(UTC)` and `out = [p.model_copy(update={"quorum": quorum_out(book, p.proposal_id, now)}) if p.status == "pending_approval" else p for p in out]`.
5. Replace `_approve_in_run` with the version below. Its docstring: the owner and co-approvers may approve; a run whose co-approver hat was held at the first approval needs both; the first is kept as pending; an ended run is 409; anyone else is refused here and by Postgres. Then add `_run_proposal`.
```python
        from .live.run_quorum import approve_in_run, may_approve
        from .live.run_record import person_of
        from .live.runs import RUN_SQL, run_from_row, run_name_of

        if (self._run_governance_for is None or self._run_book_for is None or self._run_writer_for is None
                or os.environ.get("PER_PRESENTER_RUNS", "").strip().lower() != "true"):
            raise NotReady("per-presenter runs are off in this deployment")
        rows = self._warehouse.as_app().query("run_for_approval", RUN_SQL, run_id=record.run_id)
        if not rows:
            raise NotFound(record.proposal_id)
        run = run_from_row(rows[0])
        if run.ended:
            raise Conflict("run_ended")
        me = person_of(self._identity.email if self._identity is not None else "")
        book = self._run_book_for(run)
        if not me or not may_approve(me, owner=run.presenter, hat=book.hat_of(run_name_of(run), me)):
            raise ApprovalDenied("not_your_run")
        gov = self._run_governance_for(run)
        if self._fully_applied(gov.store.applied(record.proposal_digest)):
            raise Conflict("already_approved")
        if proposal_hash_ != record.proposal_digest or not content_matches(record):
            raise Conflict("proposal_changed")
        try:
            out = asyncio.run(approve_in_run(gov, record, self._identity, book=book,
                                             writer=self._run_writer_for(run, self._identity),
                                             run_name=run_name_of(run), now=gov.clock()))
        # keep the three existing except clauses exactly as they are
        self._cache.invalidate("proposals", "authorization", "feed", "routing", "agent_run_proposal_status")
        env = out.mine
        approval = Approval(approval_id=env.envelope_digest, proposal_id=record.proposal_id, proposal_hash=record.proposal_digest,
                            approved_by=env.approver.email, approved_at=env.approved_at.strftime("%Y-%m-%dT%H:%M:%SZ"))
        version = (str(out.applied.result["routing_version"]) if out.applied is not None
                   else str(max(int(r["version_number"]) for r in gov.routing.rows())))
        return ApproveOut(proposal=self._run_proposal(record.proposal_id, book), approval=approval, routing_version=version)

    def _run_proposal(self, proposal_id: str, book: Any) -> ProposalOut:
        """One run proposal as the screens show it: its UC row, its approval from the branch, and an open quorum."""
        row = self._obo().query("run_proposal", _ONE_PROPOSAL_SQL, proposal_id=proposal_id)
        if not row:
            raise NotFound(proposal_id)
        p = _proposal_from_row(with_run_audit(row[:1], book.audit_for([proposal_id]))[0])
        if p.status != "pending_approval":
            return p
        return p.model_copy(update={"quorum": quorum_out(book, proposal_id, datetime.now(UTC))})
```
`ProposalOut` must be in the `.models` import list. Add it if it is missing.

- [ ] **Step 4: Run the tests and see them pass**

Run: `cd app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest tests/test_run_quorum.py tests/test_run_approval.py tests/test_run_record.py tests/test_api_schema_snapshot.py -q`, then the full app suite. Then `cd app && apx dev check`, then `git checkout -- package.json bun.lock`. Expected: all pass, and check reports no errors.

- [ ] **Step 5: Commit**
```bash
git add app/src/fraud_false_decline_demo/backend/live/run_quorum.py app/src/fraud_false_decline_demo/backend/live/runs.py app/src/fraud_false_decline_demo/backend/datasource.py app/src/fraud_false_decline_demo/backend/models.py app/tests/snapshots/api_schema.json app/src/fraud_false_decline_demo/ui/lib/api.ts app/tests/test_run_quorum.py app/tests/test_run_approval.py
git commit -m "runs: two-person approval through execute_quorum with the stored quorum lock; the first approval is pending

API snapshot: only ProposalOut.quorum added.

Co-authored-by: Isaac <no-reply@databricks.com>"
```

---

### Task 9: Join API and the joined view (app)

**Files:**
- Modify: `app/src/fraud_false_decline_demo/backend/models.py`, `router.py`, `datasource.py`, `app/src/fraud_false_decline_demo/ui/lib/api.ts` (`RunOut.run_name`)
- Test: `app/tests/test_runs.py`

**Interfaces:**
- Consumes: kit `join_run`, `parse_run_name`, `run_branch_id`, `RunError`, `RunInfo`, `Hat`, `HatPolicy`, `TableGrant`; the UC tables from Task 3; the grants from Task 4.
- Produces:
  - `models.RunJoinIn(run: str, hat: Literal["viewer","auditor","co_approver"])`
  - `RunJoinOut(state: Literal["none","queued","joined","refused","ended"], run_name, run_id, hat, code, message, requested_at, expires_at)`, every field after `state` optional
  - `RunOut.run_name: str | None = None`
  - routes `POST /api/runs/join` (operation_id `joinRun`) and `GET /api/runs/join` (`myJoin`)
  - `DataSource.join_run(person, run_name, hat) -> RunJoinOut` and `my_join(person) -> RunJoinOut`
  - `datasource.join_out(row)`, `_RUN_JOIN_INSERT_SQL`, `_MY_JOIN_SQL`
  - `_my_open_run` also returns a run the person joined.

- [ ] **Step 1: Write the failing tests** (append to `app/tests/test_runs.py`, and extend the off test)

At the top, add `import re` and `from types import SimpleNamespace`, plus `from fins_coworker import OBOIdentity` and `from fraud_false_decline_demo.backend.models import RunJoinOut`. In `test_runs_are_off_until_the_flag_is_on`, add `("post", "/api/runs/join"), ("get", "/api/runs/join")` to the tuple; send `json={"run": "run-1711f4ac", "hat": "viewer"}` for the POST (pass `json` when the method is post). In `test_start_my_run_is_approvers_only_and_reads_back`, replace `started["lakebase_branch"].endswith(started["run_id"])` with `re.fullmatch(r"run-[0-9a-f]{8}", started["run_name"]) and started["lakebase_branch"].endswith(started["run_name"])`. Then add:
```python
def test_a_reader_joins_an_open_run_by_its_link_in_one_hat(client, monkeypatch):
    c, app = client
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    app.state.datasource = D.MockDataSource()
    name = c.post("/api/runs/start", headers=APPROVER).json()["run_name"]
    assert c.get("/api/runs/join", headers=READER).json()["state"] == "none"
    r = c.post("/api/runs/join", headers=READER, json={"run": f"https://x/?run={name.upper()}", "hat": "auditor"})
    assert r.status_code == 200 and r.json()["state"] == "joined" and r.json()["run_name"] == name
    assert c.get("/api/runs/join", headers=READER).json()["hat"] == "auditor"
    again = c.post("/api/runs/join", headers=READER, json={"run": name, "hat": "viewer"}).json()
    assert again["state"] == "refused" and again["code"] == "already_joined"


def test_a_join_names_its_refusal(client, monkeypatch):
    c, app = client
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    app.state.datasource = D.MockDataSource()
    name = c.post("/api/runs/start", headers=APPROVER).json()["run_name"]
    bad = c.post("/api/runs/join", headers=READER, json={"run": "my run", "hat": "viewer"})
    assert bad.status_code == 400 and bad.json()["error"] == "bad_run_name"
    assert c.post("/api/runs/join", headers=READER, json={"run": "run-00000000", "hat": "viewer"}).json()["code"] == "run_not_found"
    own = c.post("/api/runs/join", headers=APPROVER, json={"run": name, "hat": "co_approver"}).json()
    assert own["code"] == "owner_cannot_co_approve"
    assert c.post("/api/runs/join", headers=READER, json={"run": name, "hat": "admin"}).status_code == 422


def test_live_join_queries_scope_to_the_callers_own_session():
    assert "current_user()" in D._RUN_JOIN_INSERT_SQL and "WHERE q.person = current_user()" in D._MY_JOIN_SQL


@pytest.mark.parametrize(("row", "state"), [
    ({"status": None}, "queued"), ({"status": "refused", "code": "not_eligible"}, "refused"),
    ({"status": "joined", "ended": "false"}, "joined"), ({"status": "joined", "ended": "true"}, "ended"),
])
def test_join_out_maps_the_request_result_and_expiry(row, state):
    out = D.join_out({"run_name": "run-1711f4ac", "hat": "auditor", "requested_at": "2026-11-05T18:00:00Z", **row})
    assert out.state == state and out.run_name == "run-1711f4ac"


class Session:
    def __init__(self, rows):
        self.rows = rows

    def query(self, tag, sql, **params):
        return self.rows.get(tag, [])


RUN_ROW = {"run_id": "r1", "presenter": "spencer.cook@databricks.com", "lakebase_branch": "projects/p/branches/run-1711f4ac",
           "lakebase_host": "h", "lakebase_endpoint": "e", "expires_at": "2026-11-05 20:00:00", "ended": "false"}


def _ds(monkeypatch):
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    ds = D.LiveDataSource.__new__(D.LiveDataSource)
    ds._run_governance_for = lambda run: None
    ds._identity = OBOIdentity("marc.leprince@databricks.com", "reader-tok")
    ds._cache, ds._ikey = D.ReadCache(D.WINDOWS), "k"
    ds._warehouse = SimpleNamespace(as_app=lambda: Session({"run_for_view": [RUN_ROW]}))
    return ds


def test_a_joined_person_sees_the_run_and_a_refused_own_run_read_is_no_error(monkeypatch):
    ds = _ds(monkeypatch)

    def refused(email):
        raise RuntimeError("[INSUFFICIENT_PERMISSIONS] User does not have SELECT on Table fraud_ops.run_request")

    ds.my_run = refused
    ds.my_join = lambda email: RunJoinOut(state="joined", run_id="r1", run_name="run-1711f4ac", hat="auditor")
    assert ds._my_open_run().run_id == "r1"


def test_any_other_failure_of_the_own_run_read_is_raised(monkeypatch):
    ds = _ds(monkeypatch)

    def broken(email):
        raise ConnectionError("warehouse down")

    ds.my_run = broken
    with pytest.raises(ConnectionError):
        ds._my_open_run()
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest tests/test_runs.py -q`. Expected: 404 or 405 on the new routes, a missing `run_name`, and missing `join_out` and SQL.

- [ ] **Step 3: Implement**

`models.py`: add `run_name: str | None = None` to `RunOut` with the comment `# the public name, run- and 8 hex (the join link's ?run=)`. Add:
```python
class RunJoinIn(_Strict):
    """Join a run (ADR 0023 item 5): the run's name or its join link, and the hat to wear."""

    run: str = Field(min_length=1, max_length=300)
    hat: Literal["viewer", "auditor", "co_approver"]


class RunJoinOut(_Strict):
    """The signed-in person's latest join. queued: join_run has not served it; joined: the hat holds until the run ends;
    refused: join_run said why (code is the kit's RunError code); ended: the run ended, and the hat with it; none: no join."""

    state: Literal["none", "queued", "joined", "refused", "ended"]
    run_name: str | None = None
    run_id: str | None = None
    hat: Literal["viewer", "auditor", "co_approver"] | None = None
    code: str | None = None
    message: str | None = None
    requested_at: str | None = None
    expires_at: str | None = None
```
`router.py`: import `RunJoinIn` and `RunJoinOut`, and `from fins_coworker.runs import RunError, parse_run_name`. After `open_runs`, add:
```python
@router.post("/runs/join", response_model=RunJoinOut, operation_id="joinRun",
             responses={400: {"model": ErrorOut}, 403: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut},
                        503: {"model": ErrorOut}})
def join_a_run(body: RunJoinIn, headers: Dependencies.Headers, ds: DataSourceDep):
    """Join a run in a hat: one request row on the caller's own session; join_run's trigger grants the hat on that run's
    branch. A bad run name is 400, a join already queued 409, a UC refusal 403. 404 while the flag is off."""
    if not _runs_on():
        return _error(404, "runs_off")
    try:
        name = parse_run_name(body.run)
    except RunError as e:
        return _error(400, e.code, str(e))
    try:
        return ds.join_run(headers.user_email or headers.user_name or MOCK_USER, name, body.hat)
    except Forbidden:
        return _error(403, "join_refused")
    except Conflict as e:
        return _error(409, str(e))
    except NotReady as e:
        return _error(503, "not_ready", str(e))


@router.get("/runs/join", response_model=RunJoinOut, operation_id="myJoin",
            responses={404: {"model": ErrorOut}, 503: {"model": ErrorOut}})
def my_join(headers: Dependencies.Headers, ds: DataSourceDep):
    """The signed-in person's latest join: none, queued, joined, refused (with why) or ended."""
    if not _runs_on():
        return _error(404, "runs_off")
    try:
        return ds.my_join(headers.user_email or headers.user_name or MOCK_USER)
    except NotReady as e:
        return _error(503, "not_ready", str(e))
```
`datasource.py`:
1. Imports: `from fins_coworker.runs import Hat, HatPolicy, RunError, RunInfo, TableGrant, join_run as kit_join_run, parse_run_name, run_branch_id`. Add `RunJoinOut` to the `.models` import list.
2. `DataSource` abstract class: after `open_runs`, add `join_run(self, person: str, run_name: str, hat: str) -> RunJoinOut` and `my_join(self, person: str) -> RunJoinOut`, both `@abstractmethod`, with a comment pointing to ADR 0023 item 5.
3. Module helpers next to `run_out`:
```python
def _run_name(branch: Any) -> str | None:
    try:
        return parse_run_name(str(branch)) if branch else None
    except RunError:
        return None


def _unless_refused(read: Callable[[], Any]) -> Any:
    """A read on the caller's own session, or None when Unity Catalog refuses it (a reader holds no grant on run_request)."""
    try:
        return read()
    except Exception as e:  # noqa: BLE001  a UC privilege refusal is no answer; anything else is raised
        if uc_write_refusal(getattr(e, "error_code", None), str(e))[0]:
            return None
        raise


_HATS = ("viewer", "auditor", "co_approver")
# The mock grants nothing real; the kit only needs a policy that offers every hat.
MOCK_HAT_POLICY = HatPolicy({h: (TableGrant(("SELECT",), "routing.segment_routing_active"),) for h in Hat})
_RUN_JOIN_INSERT_SQL = """
INSERT INTO fraud_ops.run_join_request (request_id, person, run_name, hat, requested_at)
VALUES (:request_id, current_user(), :run_name, :hat, current_timestamp())
"""
_MY_JOIN_SQL = """
SELECT q.request_id, CAST(q.requested_at AS STRING) AS requested_at, q.run_name, q.hat, x.status, x.run_id, x.code, x.message,
       CAST(d.expires_at AS STRING) AS expires_at, d.expires_at <= current_timestamp() AS ended
FROM fraud_ops.run_join_request q
LEFT JOIN fraud_ops.run_join_result x ON x.request_id = q.request_id
LEFT JOIN fraud_ops.demo_run d ON d.run_id = x.run_id
WHERE q.person = current_user()
ORDER BY q.requested_at DESC
LIMIT 1
"""


def join_out(row: Mapping[str, Any]) -> RunJoinOut:
    status = row.get("status")
    state = ("queued" if status is None else "refused" if status == "refused"
             else "ended" if str(row.get("ended")).lower() == "true" else "joined")
    stamp = lambda v: _utc(v).strftime("%Y-%m-%dT%H:%M:%SZ") if v else None  # noqa: E731
    return RunJoinOut(state=state, run_name=row.get("run_name"), run_id=row.get("run_id"),
                      hat=row.get("hat") if row.get("hat") in _HATS else None, code=row.get("code"),
                      message=row.get("message"), requested_at=stamp(row.get("requested_at")),
                      expires_at=stamp(row.get("expires_at")))
```
4. `run_out`: pass `run_name=_run_name(row.get("lakebase_branch"))`.
5. Mock `start_run`: `run_id = str(uuid.uuid4())`, `name = run_branch_id(run_id)`. Build `RunOut(state="started", run_id=run_id, run_name=name, presenter=presenter, lakebase_branch=f"projects/mock/branches/{name}", ...)`.
6. Mock `join_run` and `my_join`:
```python
    def join_run(self, person: str, run_name: str, hat: str) -> RunJoinOut:
        """Mock Join a run: served at once by the kit's own join_run (no branch; nothing is granted for real)."""
        with self._lock:
            runs = [r for r in getattr(self, "_runs", []) if r.run_name == run_name]
            hats: dict[tuple[str, str], Hat] = getattr(self, "_hats", {})
            who, stamp = person.strip(), self._now().strftime("%Y-%m-%dT%H:%M:%SZ")

            async def find_run(name):
                r = runs[-1] if runs else None
                return None if r is None else RunInfo(name, r.presenter or "", r.lakebase_branch or "", _utc(r.expires_at))

            async def anyone(_):
                return True

            async def current(name, p):
                return hats.get((name, p))

            async def grant(run, statements):
                hats[(run.name, who)] = Hat(hat)

            try:
                got = asyncio.run(kit_join_run(run_name, person=who, hat=Hat(hat), policy=MOCK_HAT_POLICY, find_run=find_run,
                                               is_eligible=anyone, current_hat=current, apply=grant, now=self._now()))
                out = RunJoinOut(state="joined", run_name=got.run, run_id=runs[-1].run_id, hat=got.hat.value,
                                 requested_at=stamp, expires_at=runs[-1].expires_at)
            except RunError as e:
                out = RunJoinOut(state="refused", run_name=run_name, hat=hat, code=e.code, message=str(e), requested_at=stamp)
            self._hats = hats
            self._joins = [*getattr(self, "_joins", []), (who, out)]
            return out

    def my_join(self, person: str) -> RunJoinOut:
        with self._lock:
            mine = [o for p, o in getattr(self, "_joins", []) if p == person.strip()]
            if not mine:
                return RunJoinOut(state="none")
            last = mine[-1]
            if last.state == "joined" and last.expires_at and _utc(last.expires_at) <= self._now():
                return last.model_copy(update={"state": "ended"})
            return last
```
7. Live `join_run` and `my_join` follow the `start_run` pattern:
```python
    def join_run(self, person: str, run_name: str, hat: str) -> RunJoinOut:
        """Join a run: one fraud_ops.run_join_request row on the caller's own session; join_run's trigger serves it."""
        if self.my_join(person).state == "queued":
            raise Conflict("join_open")
        try:
            self._obo().query("run_join_request", _RUN_JOIN_INSERT_SQL, request_id=str(uuid.uuid4()), run_name=run_name, hat=hat)
        except Exception as e:  # noqa: BLE001  a refusal is a UC privilege denial; anything else is not ours to map
            if uc_write_refusal(getattr(e, "error_code", None), str(e))[0]:
                raise Forbidden("Join a run needs the readers or approvers grant") from None
            raise
        self._cache.invalidate("my_run", "proposals", "routing")
        return RunJoinOut(state="queued", run_name=run_name, hat=hat, requested_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def my_join(self, person: str) -> RunJoinOut:
        rows = self._obo().query("my_join", _MY_JOIN_SQL)
        return join_out(rows[0]) if rows else RunJoinOut(state="none")
```
8. `_my_open_run`: update the docstring (a person's own open run, else a run they joined, else None). Replace `load()` with:
```python
        def load() -> Any:
            email = (self._identity.email or "") if self._identity is not None else ""
            mine = _unless_refused(lambda: self.my_run(email))
            run_id = mine.run_id if mine is not None and mine.state == "started" and mine.run_id else None
            if run_id is None:
                joined = _unless_refused(lambda: self.my_join(email))
                run_id = joined.run_id if joined is not None and joined.state == "joined" and joined.run_id else None
            if run_id is None:
                return None
            rows = self._warehouse.as_app().query("run_for_view", RUN_SQL, run_id=run_id)
            run = run_from_row(rows[0]) if rows else None
            return run if run is not None and not run.ended else None
```
9. `ui/lib/api.ts`: add `run_name?: string | null;` to `RunOut` after `run_id`.

- [ ] **Step 4: Run the tests and see them pass**

Run: `cd app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest tests/test_runs.py tests/test_api_schema_snapshot.py tests/test_routes.py -q`, then the full app suite and `apx dev check`. Restore `package.json` and `bun.lock` if they changed. Expected: all pass.

- [ ] **Step 5: Commit**
```bash
git add app/src/fraud_false_decline_demo/backend/models.py app/src/fraud_false_decline_demo/backend/router.py app/src/fraud_false_decline_demo/backend/datasource.py app/src/fraud_false_decline_demo/ui/lib/api.ts app/tests/test_runs.py
git commit -m "runs: POST/GET /api/runs/join behind the flag (mock serves it through the kit's join_run); a joined person sees the run

Co-authored-by: Isaac <no-reply@databricks.com>"
```

---

### Task 10: UI: join a run, the join link, the hat picker and the pending co-approval

**Files:**
- Modify: `app/src/fraud_false_decline_demo/ui/lib/shell-api.ts`, `components/fraud/runs.tsx`, `components/fraud/signout.tsx`, `routes/proposals.tsx`
- Test: `app/src/fraud_false_decline_demo/ui/test/runs.test.tsx` (extend), `app/src/fraud_false_decline_demo/ui/test/join.test.tsx` (create)

**Interfaces:**
- Consumes: `/api/runs/join` (Task 9), `RunOut.run_name`, `ProposalOut.quorum` and the `QuorumOut` type.
- Produces:
  - in shell-api: `RunHat`, `RunJoinOut`, `MyJoin`, `useMyJoin(enabled)`, `RunJoinError(status, code)`, `useJoinRun()`
  - in runs.tsx: `JOIN_LABEL`, `JOIN_NOTE`, `HAT_WORDS`, `JOIN_WORDS`, `joinFailure`, `runFromSearch`, `joinLink`, `joinLine`, `coApprovalLine`, `JoinRunPanel`, `CopyJoinLinkItem`, and `RunBanner` extended
  - The ADR's "Settings" is the account menu here. The app has no Settings screen, and the account menu already holds Start my run.

- [ ] **Step 1: Write the failing tests**

Append to `runs.test.tsx`. Extend the imports with `coApprovalLine, joinFailure, joinLine, joinLink, runFromSearch` from runs and `RunJoinError` from shell-api.
```tsx
const join = (state: string, extra: Record<string, unknown> = {}) =>
  ({ state, run_name: "run-1711f4ac", hat: "auditor", expires_at: "2026-11-05T20:00:00Z", message: null, ...extra }) as never;

describe("join a run", () => {
  it("reads a run name from a join link and nothing else", () => {
    expect(runFromSearch("?run=run-1711f4ac")).toBe("run-1711f4ac");
    expect(runFromSearch("?run=RUN-1711F4AC&x=1")).toBe("run-1711f4ac");
    expect(runFromSearch("?run=run-1711f4")).toBeNull();
    expect(runFromSearch("")).toBeNull();
  });
  it("builds the link the owner copies", () => {
    expect(joinLink("run-1711f4ac", "https://app.example")).toBe("https://app.example/?run=run-1711f4ac");
  });
  it("names the join's state in plain words", () => {
    expect(joinLine("off")).toBeNull();
    expect(joinLine(join("none"))).toBeNull();
    expect(joinLine(join("queued"))).toBe("Joining run-1711f4ac as auditor. This takes about a minute.");
    expect(joinLine(join("joined"))).toMatch(/^You are in run-1711f4ac as auditor until .+\. Your hat ends when the run ends\.$/);
    expect(joinLine(join("refused", { message: "no live run is named run-1711f4ac" }))).toBe(
      "You did not join run-1711f4ac: no live run is named run-1711f4ac");
    expect(joinLine(join("ended"))).toMatch(/^run-1711f4ac ended at .+\.$/);
  });
  it("words the backend's refusals", () => {
    expect(joinFailure(new RunJoinError(400, "bad_run_name"))).toBe(
      "That is not a run name. A run name is run- and 8 characters, for example run-1711f4ac.");
    expect(joinFailure(new RunJoinError(409, "join_open"))).toBe("You already asked to join a run. Wait for that one to finish.");
    expect(joinFailure(new Error("x"))).toBe("The join did not go through.");
  });
  it("says a change waits for its second approval, and only then", () => {
    expect(coApprovalLine(null)).toBeNull();
    expect(coApprovalLine({ needed: 1, approved_by: ["a@x"], expires_at: "2026-11-05T18:05:00Z" })).toBeNull();
    expect(coApprovalLine({ needed: 2, approved_by: ["a@x"], expires_at: "2026-11-05T18:05:00Z" })).toMatch(
      /^Approved by a@x\. This run has a co-approver, so a second person must approve before routing changes\. The first approval counts until .+\.$/);
  });
});
```
`join.test.tsx`:
```tsx
// Join a run in the account menu (ADR 0023 item 5): the run name, the hat, one request; the owner's join link.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { JOIN_LABEL } from "@/components/fraud/runs";
import { installApi, renderAt } from "./harness";

const none = { status: 200, body: { state: "none" } };
const started = { status: 200, body: { state: "started", run_id: "r1", run_name: "run-1711f4ac", presenter: "fraud.analyst@demo-issuer.example",
  lakebase_branch: "projects/p/branches/run-1711f4ac", started_at: "2026-11-05T18:00:00Z", expires_at: "2026-11-05T20:00:00Z", message: null } };

describe("Join a run (account menu, runs on)", () => {
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it("posts the run and the hat picked, once", async () => {
    const { calls } = installApi({ "GET /api/runs/mine": none, "GET /api/runs/join": none,
      "POST /api/runs/join": { status: 200, body: { state: "queued", run_name: "run-1711f4ac", hat: "co_approver", requested_at: "2026-11-05T18:00:00Z" } } });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: JOIN_LABEL }));
    const dialog = await screen.findByRole("dialog", { name: JOIN_LABEL });
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Run name or join link" }), "run-1711f4ac");
    await userEvent.click(within(dialog).getByLabelText(/Co-approver/));
    await userEvent.click(within(dialog).getByRole("button", { name: "Join" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "POST" && c.path === "/api/runs/join")).toHaveLength(1));
    expect(calls.find((c) => c.method === "POST" && c.path === "/api/runs/join")?.body).toEqual({ run: "run-1711f4ac", hat: "co_approver" });
    expect(await within(dialog).findByText("Joining run-1711f4ac as co-approver. This takes about a minute.")).toBeInTheDocument();
  });

  it("gives the owner the join link of their open run", async () => {
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    installApi({ "GET /api/runs/mine": started, "GET /api/runs/join": none });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Copy join link" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/?run=run-1711f4ac`));
  });

  it("offers nothing while runs are off", async () => {
    installApi();
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    expect(screen.queryByRole("menuitem", { name: JOIN_LABEL })).toBeNull();
  });
});
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd app && bun run test -- runs join`. Expected: missing exports, and no "Join a run" menu item.

- [ ] **Step 3: Implement**

`shell-api.ts`: after `useStartMyRun`, add the hand-written block. Its comment: "Join a run (ADR 0023 item 5), hand-written like useMyRun. 404 runs_off reads as off; the join_run job serves a join in about a minute, so the status polls while queued."
```ts
export type RunHat = "viewer" | "auditor" | "co_approver";

/** GET and POST /api/runs/join (backend models.RunJoinOut). */
export interface RunJoinOut {
  state: "none" | "queued" | "joined" | "refused" | "ended";
  run_name?: string | null;
  run_id?: string | null;
  hat?: RunHat | null;
  code?: string | null;
  message?: string | null;
  requested_at?: string | null;
  expires_at?: string | null;
}

export type MyJoin = RunJoinOut | "off";

export function useMyJoin(enabled = true) {
  return useQuery({
    queryKey: ["/api/runs/join"],
    queryFn: async (): Promise<MyJoin> => {
      const r = await fetch("/api/runs/join", { headers: { Accept: "application/json" } });
      if (r.status === 404) return "off";
      if (!r.ok) throw new Error(`runs/join ${r.status}`);
      return (await r.json()) as RunJoinOut;
    },
    enabled,
    refetchInterval: (q) => (q.state.data !== "off" && q.state.data?.state === "queued" ? 3000 : 60_000),
  });
}

/** A refused join: 400 bad_run_name, 403 join_refused, 409 join_open, 503 not_ready. */
export class RunJoinError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string) {
    super(`join ${status} ${code}`);
    this.name = "RunJoinError";
    this.status = status;
    this.code = code;
  }
}

export function useJoinRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (vars: { run: string; hat: RunHat }): Promise<RunJoinOut> => {
      const r = await fetch("/api/runs/join", { method: "POST", body: JSON.stringify(vars),
        headers: { Accept: "application/json", "Content-Type": "application/json" } });
      const body = await r.json().catch(() => null);
      if (!r.ok) throw new RunJoinError(r.status, (body as { error?: string } | null)?.error ?? "");
      return body as RunJoinOut;
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["/api/runs/join"] });
      void queryClient.invalidateQueries({ queryKey: ["/api/runs/mine"] });
    },
  });
}
```

`runs.tsx`. Update the header comment to mention joins. Add imports: `useEffect, useState` from react; `QuorumOut` type from `@/lib/api`; `MyJoin, RunHat` types and `RunJoinError, useJoinRun, useMyJoin` from `@/lib/shell-api`. Add:
```tsx
export const JOIN_LABEL = "Join a run";
export const JOIN_NOTE = "Watch, audit or co-approve someone's run, in their copy of the demo.";
export const HAT_WORDS: Record<RunHat, string> = {
  viewer: "Viewer: watch the run",
  auditor: "Auditor: read the run's record",
  co_approver: "Co-approver: a second approval on each change",
};
const HAT_NAMES: Record<RunHat, string> = { viewer: "viewer", auditor: "auditor", co_approver: "co-approver" };
export const JOIN_WORDS: Record<number, string> = {
  400: "That is not a run name. A run name is run- and 8 characters, for example run-1711f4ac.",
  403: "Your account cannot ask to join a run here.",
  409: "You already asked to join a run. Wait for that one to finish.",
  503: "Runs are not set up in this deployment, or the join did not go through. Try again in a minute.",
};

export function joinFailure(e: unknown): string {
  if (e instanceof RunJoinError && JOIN_WORDS[e.status]) return JOIN_WORDS[e.status];
  return "The join did not go through.";
}

/** The run named by a join link's ?run=, the way the backend reads it (kit parse_run_name); null if none. */
export function runFromSearch(search: string): string | null {
  const v = new URLSearchParams(search).get("run")?.trim().toLowerCase() ?? "";
  return /^run-[0-9a-f]{8}$/.test(v) ? v : null;
}

export function joinLink(runName: string, origin: string): string {
  return `${origin}/?run=${runName}`;
}

export function joinLine(j: MyJoin | undefined): string | null {
  if (j === undefined || j === "off") return null;
  const name = j.run_name ?? "the run";
  const hat = j.hat ? HAT_NAMES[j.hat] : "a hat";
  switch (j.state) {
    case "queued": return `Joining ${name} as ${hat}. This takes about a minute.`;
    case "joined": return `You are in ${name} as ${hat} until ${clock(j.expires_at)}. Your hat ends when the run ends.`;
    case "refused": return `You did not join ${name}: ${j.message ?? "no reason given"}`;
    case "ended": return `${name} ended at ${clock(j.expires_at)}.`;
    default: return null;
  }
}

/** A run's change that waits for its second approval (ADR 0023 item 7), or null. */
export function coApprovalLine(q: QuorumOut | null | undefined): string | null {
  if (!q || q.needed < 2 || q.approved_by.length === 0 || q.approved_by.length >= q.needed) return null;
  return `Approved by ${q.approved_by[0]}. This run has a co-approver, so a second person must approve before routing changes. ` +
    `The first approval counts until ${clock(q.expires_at)}.`;
}
```
`JoinRunPanel({ open, onClose, initial = "" })`: `useState` for `run` (initial) and `hat` (default `"viewer"`), `useJoinRun()`, `useMyJoin(open)`, and `useEffect(() => { if (open && initial) setRun(initial); }, [open, initial])`. Return null when not open. Otherwise render the same overlay and dialog markup as `BudgetAdminPanel` (`dc-overlay`, `dc-dialog`, `role="dialog"`, `aria-modal`, `aria-label={JOIN_LABEL}`, `data-testid="join-run"`) with:
- a Close button;
- `<label className="ffd-quiet">Run name or join link <input aria-label="Run name or join link" value={run} maxLength={300} placeholder="run-1711f4ac" onChange=.../></label>`;
- a `<fieldset className="ffd-quiet"><legend>Hat</legend>` with one `<label><input type="radio" name="hat" value={h} checked={hat === h} onChange={() => setHat(h)} /> {HAT_WORDS[h]}</label>` per hat;
- a `<button type="button" disabled={join.isPending || !run.trim()} onClick={() => join.mutate({ run: run.trim(), hat })}>Join</button>`;
- `<p className="ffd-sub" role="status">{join.isError ? joinFailure(join.error) : joinLine(join.data ?? data)}</p>` when that text is not null.

`CopyJoinLinkItem()`: `useMyRun()`, then `useState<string | null>(null)` for copied, then return null unless `data` is a RunOut with `state === "started"` and `run_name`. Render a menuitem button "Copy join link", which runs `navigator.clipboard.writeText(link).then(() => setCopied(link), () => setCopied(null))`, and a note span: `copied ? \`Copied: ${copied}\` : \`Others join ${data.run_name} with it.\``.

`RunBanner`: compute `own = runLine(data)` and `joined = useMyJoin(data !== undefined && data !== "off")`. Show `own ?? joinLine(joined.data)`. Its tone is `risk` when the shown item's state is refused or ended, else `info`.

`signout.tsx`: import `CopyJoinLinkItem, JOIN_LABEL, JOIN_NOTE, JoinRunPanel, runFromSearch` and `useEffect`. Add `const [joinOpen, setJoinOpen] = useState(false); const fromLink = runFromSearch(window.location.search) ?? "";` and `useEffect(() => { if (runsOn && fromLink) setJoinOpen(true); }, [runsOn, fromLink]);`. In the menu, after the StartRunItem line, add:
```tsx
            {runsOn ? (
              <>
                <button type="button" role="menuitem" className="ffd-idmenu-item"
                        onClick={() => { setOpen(false); setJoinOpen(true); }}>{JOIN_LABEL}</button>
                <span className="ffd-idmenu-note">{JOIN_NOTE}</span>
                <CopyJoinLinkItem />
              </>
            ) : null}
```
Render `<JoinRunPanel open={joinOpen} onClose={() => setJoinOpen(false)} initial={fromLink} />` beside `BudgetAdminPanel`.

`routes/proposals.tsx`: import `coApprovalLine` from `@/components/fraud/runs`. In the `approval-slot` footer, before the override-recorded block, add `{!approved && coApprovalLine(p.quorum) ? <p className="ffd-sub" data-testid="co-approval-pending">{coApprovalLine(p.quorum)}</p> : null}`.

- [ ] **Step 4: Run the tests and see them pass**

Run: `cd app && bun run test` (the whole vitest suite) and `apx dev check`, then `git checkout -- package.json bun.lock` if they changed. Expected: all pass, and check is clean.

- [ ] **Step 5: Commit**
```bash
git add app/src/fraud_false_decline_demo/ui/lib/shell-api.ts app/src/fraud_false_decline_demo/ui/components/fraud/runs.tsx app/src/fraud_false_decline_demo/ui/components/fraud/signout.tsx app/src/fraud_false_decline_demo/ui/routes/proposals.tsx app/src/fraud_false_decline_demo/ui/test/runs.test.tsx app/src/fraud_false_decline_demo/ui/test/join.test.tsx
git commit -m "ui: Join a run (run name or ?run= link, hat picker), Copy join link, the joined banner and the pending co-approval line

Co-authored-by: Isaac <no-reply@databricks.com>"
```

---

### Task 11: The RUNS gate on hats and quorum, the plants, certification, and docs

**Files:**
- Modify: `src/gates/runs_isolation.py`, `src/gates/t5_kit.py`, `src/gates/plants.py`, `resources/jobs_gates2.yml` (gate_runs parameters), `app/certification/publish_docs.py`, `app/tests/test_publish_docs.py`, `scripts/certify.sh`, `docs/coworker/field-enablement-brief.md`, `docs/coworker/maintainer-dossier.md` (re-rendered), `docs/PER-PRESENTER-RUNS-PLAN.md`, `README.md`
- Test: `tests/unit/test_runs_isolation.py`

**Interfaces:**
- Consumes: from Task 4, `join_run.serve_one(..., policy=)` and `branch_ops`. From Task 2, `hats.FRAUD_HAT_POLICY` and `ROUTING`. From Tasks 6 and 8 (loaded through t5_kit), `run_record.RunBook`, `run_quorum.RunCapabilityAuthorizer` and `run_quorum.lock_for`. From `t5_attempt`: `SparkSession_`, `Tripwire`, `_NoWrites`, `_ProposalRouting`, `bearer`.
- Produces: `t5_kit.load_live(root, *names) -> tuple[module, ...]`; `runs_isolation.verdict(branch_refused, production_allowed, quorum_refused, hats_joined) -> bool`; `policy_for(plant) -> HatPolicy`; `async quorum_attempt(broker, proposal, identity, lock, tripwire, now) -> tuple[bool, str]`. The RUNS plants are `("regrant_group", "auditor_writes", "quorum_one")`.

Probe identities: the gate runs as the deployer, who owns the tables, so the deployer cannot show a refused write. The auditor probe is the approvers group role, which is the one non-owner role the deployer can log in as (it is a member). start_run already took that role's routing write on the branch, so its hat alone decides the result. The co-approver probe is the app SP's role. It exists on every branch, and the gate never logs in as it; its hat only has to be held so that the quorum locks at 2. The probe applies only on the gate's own branch, which expires in 2 hours.

- [ ] **Step 1: Write the failing test.** Replace the first two tests in `tests/unit/test_runs_isolation.py` and keep `Refusing`, `test_attempt_...` and `test_t7_...`. Add imports `import asyncio, sys`, `from pathlib import Path`, `from types import SimpleNamespace`, `import yaml`, `from fins_coworker import ApprovalDeniedError, ApprovalUnavailableError`, `from fins_coworker.runs import Hat, hat_grant_statements`, `from src.demo.hats import FRAUD_HAT_POLICY` and `from src.gates import t5_kit`.
```python
ROOT = Path(__file__).resolve().parents[2]


def test_passes_only_when_every_refusal_holds_and_the_hats_were_joined():
    assert g.verdict(True, True, True, True)
    assert not g.verdict(False, True, True, True)  # regrant_group or auditor_writes: the group write got through
    assert not g.verdict(True, False, True, True)  # production refused too: not a per-branch refusal
    assert not g.verdict(True, True, False, True)  # quorum_one: a single approval executed
    assert not g.verdict(True, True, True, False)  # a probe hat was not joined: nothing was shown about it


def test_the_plants_are_declared():
    for p in ("regrant_group", "auditor_writes", "quorum_one"):
        plants.check("RUNS", p)


def test_auditor_writes_plants_the_write_on_the_auditor_hat_only():
    planted = g.policy_for("auditor_writes")
    assert g.policy_for("none") is FRAUD_HAT_POLICY
    assert 'GRANT INSERT, UPDATE ON routing.segment_routing_active TO "fraud-demo-approvers"' in hat_grant_statements(
        Hat.AUDITOR, "fraud-demo-approvers", planted)
    for hat in (Hat.VIEWER, Hat.CO_APPROVER):
        assert planted.grants[hat] == FRAUD_HAT_POLICY.grants[hat]


class Broker:
    def __init__(self, error=None, tripwire=None):
        self.error, self.tripwire = error, tripwire

    async def approve(self, proposal, *, identity, approved_at):
        return "envelope"

    async def execute_quorum(self, proposal, approvals, *, quorum, identity, issued, executed_at, lock):
        assert approvals == ["envelope"] and quorum == lock.quorum
        if self.tripwire is not None:
            self.tripwire.reached = True
        if self.error:
            raise self.error
        return {}, None


def test_only_the_quorums_own_refusal_before_the_transaction_counts():
    import datetime as dt
    now, lock = dt.datetime(2026, 11, 5, tzinfo=dt.timezone.utc), SimpleNamespace(quorum=2)

    def run(broker, tripwire):
        return asyncio.run(g.quorum_attempt(broker, "proposal", "me", lock, tripwire, now))

    t = SimpleNamespace(reached=False)
    assert run(Broker(ApprovalDeniedError("quorum of 2 needs 2 different approvers")), t)[0] is True
    assert run(Broker(), SimpleNamespace(reached=False)) == (False, "accepted")
    assert run(Broker(ApprovalDeniedError("approver lacks approve capability")), SimpleNamespace(reached=False))[0] is False
    t = SimpleNamespace(reached=False)
    assert run(Broker(ApprovalUnavailableError("halted"), tripwire=t), t)[0] is False


def test_the_gate_loads_the_apps_run_quorum_without_the_fastapi_app():
    run_record, run_quorum = t5_kit.load_live(ROOT, "run_record", "run_quorum")
    assert callable(run_quorum.lock_for) and callable(run_record.RunBook)


def test_the_gate_job_names_both_sps():
    job = yaml.safe_load((ROOT / "resources" / "jobs_gates2.yml").read_text())["resources"]["jobs"]["gate_runs"]
    params = job["tasks"][0]["spark_python_task"]["parameters"]
    assert params[params.index("--agent-sp") + 1] == "${var.agent_sp_application_id}"
    assert params[params.index("--app-sp") + 1] == "${var.app_sp_application_id}"
```

- [ ] **Step 2: Run it and see it fail**

Run: `.venv/bin/python -m pytest tests/unit/test_runs_isolation.py -q`. Expected: TypeError (verdict takes 2 arguments), unknown plants, missing `policy_for`, `quorum_attempt` and `load_live`, and missing parameters.

- [ ] **Step 3: Implement**
1. `src/gates/t5_kit.py`: add the function below and add a line to the module docstring saying the RUNS gate also loads run_record and run_quorum.
```python
def load_live(root, *names):
    """Modules of the app's live package beyond governance and uc (the RUNS gate: run_record, run_quorum), with the pinned
    kit. Each imports only the kit, the standard library and its live siblings, never the FastAPI app."""
    load(root)
    return tuple(importlib.import_module(f"{PACKAGE}.backend.live.{n}") for n in names)
```
2. `src/gates/plants.py`: `"RUNS": ("regrant_group", "auditor_writes", "quorum_one"),  # per-presenter runs: group write regranted; auditor hat given a write; one approval under a co-approver`.
3. `src/gates/runs_isolation.py`: replace the docstring with the five steps and three plants from this task's opening paragraphs. Keep `TRY` and `attempt` unchanged. Add the imports `asyncio` and `datetime as dt`, then `from fins_coworker import ApprovalDeniedError` and `from fins_coworker.runs import Hat, HatPolicy, TableGrant, lock_quorum, parse_run_name` (after the sys.path insert), and `from src.demo.hats import FRAUD_HAT_POLICY, ROUTING`. Change `LATEST_RUN` to select `d.run_id, d.presenter, d.lakebase_branch, d.lakebase_host, d.lakebase_endpoint, unix_timestamp(d.expires_at) AS expires_s` (same FROM, JOIN and WHERE). Add:
```python
RUN_PROPOSAL = ("SELECT proposal_id FROM `{catalog}`.`fraud_ops`.`routing_proposal` WHERE run_id = :run_id "
                "ORDER BY created_at DESC LIMIT 1")
QUORUM_REFUSAL = "needs 2 different approvers"
TICK = dt.timedelta(microseconds=1)


def verdict(branch_refused: bool, production_allowed: bool, quorum_refused: bool, hats_joined: bool) -> bool:
    return branch_refused and production_allowed and quorum_refused and hats_joined


def policy_for(plant: str) -> HatPolicy:
    """The real Fraud policy, or for plant auditor_writes the same policy with routing writes on the auditor hat."""
    if plant != "auditor_writes":
        return FRAUD_HAT_POLICY
    grants = dict(FRAUD_HAT_POLICY.grants)
    grants[Hat.AUDITOR] = (*grants[Hat.AUDITOR], TableGrant(("INSERT", "UPDATE"), ROUTING))
    return HatPolicy(grants)


async def quorum_attempt(broker, proposal, identity, lock, tripwire, now) -> tuple[bool, str]:
    """(refused, detail) for one approval executed under `lock`. Only the quorum's own refusal, before anything reached
    the approval transaction, counts as refused. Anything else fails the gate."""
    async def issued(_digest):
        return True  # the issued-approval store is not under test here; the quorum is

    try:
        one = await broker.approve(proposal, identity=identity, approved_at=now + TICK)
        await broker.execute_quorum(proposal, [one], quorum=lock.quorum, identity=identity, issued=issued,
                                    executed_at=now + 2 * TICK, lock=lock)
    except Exception as e:  # noqa: BLE001  the class and message are the evidence
        refused = isinstance(e, ApprovalDeniedError) and QUORUM_REFUSAL in str(e) and not tripwire.reached
        return refused, f"{type(e).__name__}: {str(e).splitlines()[0][:160]}"
    return False, "accepted"
```
`main()`: add the arguments `--agent-sp` and `--app-sp` (both required). After the start and `LATEST_RUN` read, set `row = rows[0].asDict()`, `run_id, branch, host = row["run_id"], row["lakebase_branch"], row["lakebase_host"]`, `run_name = parse_run_name(branch)` and `token = w.postgres.generate_database_credential(endpoint=row["lakebase_endpoint"]).token`. Keep the `regrant_group` plant block. Then add the steps below, followed by the existing production attempt and the gate record.
```python
    from fins_coworker import OBOIdentity
    from src.demo.join_run import branch_ops, serve_one
    from src.gates import t5_kit
    from src.gates.t5_attempt import SparkSession_, Tripwire, _NoWrites, _ProposalRouting, bearer

    now = dt.datetime.now(dt.timezone.utc)
    current_hat, apply = branch_ops(w, me, args.lakebase_database, psycopg.connect)

    async def anyone(_person):
        return True  # eligibility is the join job's; it is not under test here

    def join(person, hat, policy):
        return asyncio.run(serve_one(person, run_name, hat.value, find_row=lambda n: row if n == run_name else None,
                                     current_hat=current_hat, apply=apply, is_eligible=anyone, now=now, policy=policy))

    auditor = join(args.approvers_group, Hat.AUDITOR, policy_for(args.plant))
    co_approver = join(args.app_sp, Hat.CO_APPROVER, FRAUD_HAT_POLICY)
    branch_refused, branch_detail = attempt(psycopg.connect, host, args.approvers_group, token, args.lakebase_database)

    governance, uc = t5_kit.load(ROOT)
    run_record, run_quorum = t5_kit.load_live(ROOT, "run_record", "run_quorum")
    book = run_record.RunBook(host, args.lakebase_database, me, lambda: token)
    ledger = uc.UcProposalLedger(SparkSession_(spark))
    found = spark.sql(RUN_PROPOSAL.format(catalog=catalog), args={"run_id": run_id}).collect()
    quorum, quorum_refused, quorum_detail = None, False, "no proposal copy in the gate run"
    if found:
        record, tripwire = ledger.get(found[0][0]), Tripwire()
        gov = governance.Governance(
            user_client=lambda t: WorkspaceClient(host=w.config.host, token=t, auth_type="pat"), agent_sp=args.agent_sp,
            approvers_group=args.approvers_group, ledger=ledger, store=_NoWrites(), routing=_ProposalRouting(record),
            executor_for=lambda *_: tripwire, clock=lambda: now,
            authorizer_for=lambda a: run_quorum.RunCapabilityAuthorizer(a, args.agent_sp, owner=me, run_name=run_name, book=book))
        identity = OBOIdentity(email=me, token=bearer(w))

        async def probe():
            broker, _, proposal = await gov.propose(record, now, writer=identity)
            lock = (lock_quorum(proposal.digest, co_approver_held=False, existing=None, now=now) if args.plant == "quorum_one"
                    else run_quorum.lock_for(book, run_name, proposal.digest, now))
            refused, detail = await quorum_attempt(broker, proposal, identity, lock, tripwire, now)
            return lock.quorum, refused, detail

        try:
            quorum, quorum_refused, quorum_detail = asyncio.run(probe())
        except Exception as e:  # noqa: BLE001  any failure before the attempt fails the gate, with why
            quorum_detail = f"{type(e).__name__}: {str(e).splitlines()[0][:160]}"
```
Use `hats_joined = auditor["status"] == "joined" and co_approver["status"] == "joined"` and `passed = verdict(branch_refused, not prod_refused, quorum_refused, hats_joined)`. Add to `metrics`: `"auditor_hat": auditor["status"], "auditor_code": auditor["code"], "co_approver_hat": co_approver["status"], "co_approver_code": co_approver["code"], "quorum": quorum, "quorum_refused": quorum_refused, "quorum_detail": quorum_detail`. Extend the SystemExit message to name the quorum and hat results.
4. `resources/jobs_gates2.yml`, gate_runs parameters: add `--agent-sp, "${var.agent_sp_application_id}", --app-sp, "${var.app_sp_application_id}"`.
5. `app/certification/publish_docs.py`: set `GATES["RUNS"]` to `"Each presenter's run is its own: on a run's branch only its owner and a co-approver can write routing, a joined auditor's write is refused, a change needs two approvals while a co-approver holds the hat, and live routing is untouched."`. Add to `PLANTS`: `"auditor_writes": "the auditor hat is given the routing write on a run's branch"` and `"quorum_one": "one approval is executed while a co-approver holds the hat"`. After the `regrant-group` requirement, add `_requirement("gate.runs.plant.auditor-writes", "RUNS refuses a joined auditor's routing write")` and `_requirement("gate.runs.plant.quorum-one", "RUNS refuses a single approval under a co-approver")`. In the "Reviewed ..." comment, add "RUNS hats 2026-11-05".
6. `app/tests/test_publish_docs.py`: in `COMPLETE`, before the RUNS `none` row, add `row("RUNS", "auditor_writes", False, "2026-10-21T22:46:20.000Z", "job-777_777_777_777_778")` and `row("RUNS", "quorum_one", False, "2026-10-21T22:46:40.000Z", "job-777_777_777_777_779")`. Change `"Required checks passed: 6 of 16."` to `"6 of 18."`, `profile_counts = {"6", "16"}` to `{"6", "18"}`, and `"16 of 16"` to `"18 of 18"`.
7. `scripts/certify.sh`: change the gate line to `gate gate_runs regrant_group auditor_writes quorum_one  # run isolation, hats and quorum hold or not regardless of the flag`.
8. Re-render the committed docs with the Task 1 command (`cd app && PYTHONPATH=$PWD/src:$PWD .venv/bin/python -c "from certification import publish_docs as p; b = p.BRIEF.read_text(); brief, dossier = p.render(p.MANIFEST, p.assessed_at(b)); p.BRIEF.write_text(brief); p.DOSSIER.write_text(dossier)"`). The two new checks render as missing until certify.sh runs live.
9. `docs/PER-PRESENTER-RUNS-PLAN.md`: rewrite to the kit model. Keep the title, now dated "(plan of record, updated 2026-11-05 for the kit's runs and hats)", keep the "Spike (2026-11-03, done)" section as it is, and keep the dark-launch paragraph. The new opening paragraph says this branch (`kit-runs`) consumes the kit 1.3.0.dev7 primitives (ADR 0023) and that the 11/03 version with Fraud's own copies is in git history. Rewrite the Decisions table with these rows:
   - Presenters/Start: an approvers-group member starts a run; it lasts 2 hours (kit RUN_TTL); the kit cap refuses the 21st live run.
   - Isolation: a kit fork_branch from production; on that branch only, start_run creates schema `run`, revokes the group's routing write, and grants the owner the co-approver hat's tables, in one transaction.
   - Record: everything on the branch (rule versions, audit with both approvers, quorum lock, issued approvals, kit claims and executions, hats); UC keeps demo_run as the index; rule_version_run and the UC run audit are no longer written, and those tables stay.
   - Hats: join by name or by the `?run=run-xxxxxxxx` link in the account menu, as viewer, auditor or co-approver; join_run (deployer, table trigger) calls the kit's join_run with SCIM eligibility (coworker_eligibility_group, empty means any workspace user), ensure_role, then the hat and its row in one transaction; one hat per person (unique key); a hat ends with the branch.
   - Two-person approval: a co-approver holding the hat at the first approval means two different people, either order, same exact proposal, inside 5 minutes; the first is stored as pending; the second executes through execute_quorum with the stored lock; a solo run needs one.
   - Agent and Feed: unchanged.
   - Visibility: readers watch open runs; a person who joined sees that run.
   - Expiry: unchanged.
   - Gates: RUNS with plants regrant_group, auditor_writes and quorum_one, inside certify.sh.
   Replace the "Slices" section with a "Where it lives" list naming `src/demo/start_run.py`, `src/demo/join_run.py`, `src/demo/hats.py`, `src/schema/lakebase/run_record.sql`, `app/.../live/run_record.py`, `run_quorum.py`, `runs.py` and `src/gates/runs_isolation.py`. Add a "Not here" line saying the Gateway tier (fins target, bank_pmt) is a later plan.
10. `README.md`: in the gate table after T5, add `| RUNS | On a run's branch another presenter's and a joined auditor's routing writes are refused, one approval is refused while a co-approver holds the hat, and live routing is untouched |`. Under "Limits, stated plainly", add three bullets:
    - "Joining a run needs the readers or approvers group's grant on `fraud_ops.run_join_request`. The auditors group holds read only (CS-10), so an auditor-only account cannot join."
    - "A two-person change needs its second approval within 5 minutes of the first. After that, the first person approves again."
    - "On a run's branch the hats and the two-person rule are enforced by Postgres grants and the kit broker. The RUNS gate's co-approver probe is the app SP's role, on the gate's own branch only."

- [ ] **Step 4: Run the tests and see them pass**

Run: `.venv/bin/python -m pytest tests/unit -q` (all, including test_runs_isolation and test_kit_wheel_pins). Then run `cd app && PYTHONPATH=$PWD/src .venv/bin/python -m pytest tests/test_publish_docs.py tests/test_certification_manifest.py -q`, then the full app suite. Then `bash -n scripts/certify.sh`. Expected: all pass. A full `scripts/certify.sh` run is a live step for the controller and is not part of this task.

- [ ] **Step 5: Commit**
```bash
git add src/gates/runs_isolation.py src/gates/t5_kit.py src/gates/plants.py resources/jobs_gates2.yml app/certification/publish_docs.py app/tests/test_publish_docs.py scripts/certify.sh docs/coworker/field-enablement-brief.md docs/coworker/maintainer-dossier.md docs/PER-PRESENTER-RUNS-PLAN.md README.md tests/unit/test_runs_isolation.py
git commit -m "gates: RUNS proves a joined auditor's refused write and a refused single approval under a co-approver (plants auditor_writes, quorum_one); docs to the kit model

Co-authored-by: Isaac <no-reply@databricks.com>"
```

---

## Self-review

**Spec coverage (each decision to its task):**
- Decision 1 (dev7 wheel and lock, pins, uv.lock, job environments, start_run, join job, gate_t5_attempt, kit-lock consistency): Task 1, plus Task 4 for the join job. The gate_t5_attempt question is answered in Task 1: the job worked through `t5_kit`'s zip import, and the environment now says so explicitly.
- Decision 2 (start_run on the kit and a HatPolicy, owner path kept or replaced): Task 3. The REVOKE is kept, and the owner GRANTs come from the CO_APPROVER policy rows.
- Decision 3 (run record on the branch, `run` schema, UNIQUE (run, person), RunRuleVersionStore off UC, demo_run stays): Tasks 2, 6 and 7.
- Decision 4 (run_join_request plus a join job, SCIM eligibility with an empty group allowed, ensure_role, apply_on_branch, routes, 404 runs_off, identity normalization): Tasks 3, 4 and 9.
- Decision 5 (execute_quorum with lock_quorum and the issued store, pending first approval, both approvers recorded, solo stays one): Tasks 5 and 8.
- Decision 6 (UI: run name field, join link, hat picker, pending state; vitest and apx dev check): Task 10. Settings maps to the account menu.
- Decision 7 (RUNS gate: auditor refusal, quorum refusal, plants registered in plants.py, publish_docs and certify.sh): Task 11.
- Decision 8 (docs): Task 11.

**Placeholder scan:** no TBDs. Code is given in full for every new file. Edits to large existing files (datasource.py, governance.py, runs_isolation.py `main`) name the function, the surrounding code and the exact replacement. The `api_schema.json` patch gives both the expected JSON and the command that confirms it.

**Type consistency:** these names are used identically everywhere:
- `person_of` exists in both `src/demo/join_run.py` (it validates) and `live/run_record.py` (it strips). This is deliberate, because each side owns its own boundary.
- `WindowLock(proposal_id, lock, proposed_at)`
- `RunBook` methods: `hat_of`, `co_approver_held`, `lock`, `approvals`, `issued`, `approver_issued`, `audit_rows`, `all_audit`, `applied`, `audit_for`, `rule_version_ids`, `executions_by_key`
- `RunBookWriter` methods: `save_lock`, `record_approval`
- `RunCapabilityAuthorizer(attestor, agent_sp, *, owner, run_name, book)`
- `approve_in_run(gov, record, identity, *, book, writer, run_name, now)`
- `serve_one(..., policy=)`
- `branch_ops` returns `(current_hat(row, name, person), apply(row, run, person, statements))`

The DDL column names in Task 2 match the SQL constants in Task 6. `APP_SP_READS` and `APPROVAL_WRITES` match the regex cross-check in Task 6.

**Review Focus coverage:**
- Identity normalization: Task 4 (`OWNER.upper()` refused as co-approver; padded email granted under its stripped role) and Task 8 (`may_approve` with padding and case).
- Quorum downgrade: Task 8 (`test_a_locked_quorum_of_two_never_drops_to_one`, `test_an_expired_window_starts_a_new_one_that_still_needs_two`) and the Task 11 `quorum_one` plant.
- Issued-store writers: Task 2 (`only_the_co_approver_writes`, `app_sp_reads...never_the_claims`) and the Task 6 cross-check plus the writer test.
- Audit binding: Task 5 (`approval_envelope_digest == record.approval_digest`, `co_approver_subjects`) and Task 8 (the binding in both orders).
- Join atomicity and race: Task 4 (one `apply` call carries the record plus the GRANTs; `UniqueViolation` becomes `already_joined`; a connection error is raised and grants nothing).

### Critical Files for Implementation
- ~/ffd-kitruns/src/demo/start_run.py
- ~/ffd-kitruns/app/src/fraud_false_decline_demo/backend/live/runs.py
- ~/ffd-kitruns/app/src/fraud_false_decline_demo/backend/datasource.py
- ~/ffd-kitruns/app/src/fraud_false_decline_demo/backend/live/governance.py
- ~/ffd-kitruns/src/gates/runs_isolation.py
