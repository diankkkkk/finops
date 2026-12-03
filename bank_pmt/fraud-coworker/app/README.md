# fraud-false-decline-demo (app shell)

The demo's Databricks App: authorization feed, transaction detail, comparison, and the routing
proposal with its approval. Built on [apx](https://github.com/databricks-solutions/apx) (FastAPI +
React, TanStack Router, generated client) and the `coworker-ds` design system.

## Data source

One backend interface, `DataSource` (`backend/datasource.py`), switched by env:

- `FRAUD_DEMO_DATA=mock` (default): deterministic fixtures in `backend/fixtures/`, shaped to the
  gate 1 Interface in `prd_gate1.md`. Regenerate with `uv run python -m fraud_false_decline_demo.backend.fixtures.generate`.
- `FRAUD_DEMO_DATA=live`: fails at startup until gate 1 wires the serving endpoint and tables. No
  fallback to mock.

The approval check lives behind `MockApprovalBroker` (marked `KIT_SEAM`). The kit wheel's approval
broker replaces it at gate 2.

## Run

```bash
apx dev start      # backend, frontend, OpenAPI watcher
apx dev logs -f
apx dev stop
```

## Test

From `app/`:

```bash
bun install --frozen-lockfile    # frontend deps from the lock
apx dev check                    # tsc + ty; also writes _metadata.py, which the Python tests import
bun run test                     # vitest, one test per screen's primary action
uv run pytest -m "not build"     # routes, contract, approval gate, live stub
uv run pytest tests/test_build.py  # AC-1: check, build and both suites end to end
```

`apx dev check` and `apx build` re-add apx's frontend packages at their latest versions, so `package.json` and
`bun.lock` change after either one. Don't commit that drift. The `overrides` entry keeps `vite` on 8.x, because
npm's `latest` tag for vite is a 6.x release that `@vitejs/plugin-react` 6 can't load.

From the worktree root, point uv at this project (the root project is gate 1's):
`uv run --project app pytest app`.

The vitest suite runs the real route tree against `ui/test/api-snapshot.json`, which is recorded
from the FastAPI routes in mock mode. After a backend or fixture change, refresh it:

```bash
uv run python scripts/dump_ui_snapshot.py
```

## Build

```bash
apx build && uv run python scripts/stage_vendor.py
```

`stage_vendor.py` checks `vendor/fins_coworker_kit-1.3.0-py3-none-any.whl` against the SHA-256 in
`vendor/fins-coworker-kit.lock.json`, copies it into `.build/` and lists it first in
`.build/requirements.txt`. The kit is not on PyPI, so a build that skips this step fails to install on
the Apps runtime. A tampered wheel stops the step before anything is staged.

To deploy, follow [Install in the repo README](../README.md#install). In short, from the repo root:

1. Create the catalog, the service principals and the groups by hand (`MANUAL_DEPLOY.md`), then set the target's variables. `governed` is the main target.
2. Run `deploy/setup.sh -t governed -p <profile>`. It deploys the bundle and runs the setup jobs. It stops at each manual step; resume with `--from STEP`.
3. Apply the grants and the Genie space, then check the result with `scripts/preflight.sh`.
