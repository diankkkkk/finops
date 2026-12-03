# Manual deploy — components not owned by the Asset Bundle

`databricks.yml` covers the DAB-deployable pieces: the **UC schema**
(`resources.schemas`) and the **Databricks App** (`resources.apps`). The
components below either cannot be expressed as DAB resources today or need a
provisioning step DAB does not perform. Each is scripted and idempotent.

Set the build workspace's real resource names via a local `.env` first
(see `.demo-guild/SETUP.md`), then `set -a && . ./.env && set +a`.

## 1. The app's shared libraries (staging)

The app (`app/`) imports shared packages from the repo root — `config/`, `lib/`,
`agents/`. A Databricks App runs from a single flat tree, so the canonical deploy
is:

```bash
python scripts/deploy_app.py          # stages app + config + lib + agents into a
                                      # flat tree, injects .env resource names into
                                      # the staged app.yml, and deploys
```

The `resources.apps` entry in `databricks.yml` declares the app for bundle
coverage; `scripts/deploy_app.py` is what actually vendors the shared code and
deploys it. (A future refactor could make `app/` fully self-contained and remove
the staging step.)

## 2. UC schema + data

The schema is declared in `databricks.yml` (`resources.schemas`) and can be
created by `bundle deploy`; the equivalent script path, plus all data, is:

```bash
python scripts/setup.py               # create the UC schema (idempotent)
python scripts/load_upstream.py       # materialize the fund-ops foundation (Option B)
python scripts/generate_data.py       # generate the LP-reporting layer (seeded)
python scripts/apply_sql.py           # governed UC functions + semantic views
```

## 3. Vector Search index

The Vector Search **endpoint** is a shared prerequisite (not provisioned here).
The **index** is created from the side-letter source table; DAB does not manage
Vector Search indexes:

```bash
python scripts/build_vector_index.py  # DELTA_SYNC, HYBRID, databricks-gte-large-en
```

## 4. Genie space

Created manually in the workspace and pointed at the governed views/functions.
The space instructions, table list, and the 20 benchmark questions are in
`../../plans/GENIE_CONTEXT.md` (paste into the space's instructions).

## 5. AgentBricks / multi-agent supervisor

The supervisor + four specialists run as the Python pattern in `agents/`
(`model_version = "agent-bricks/mas-v1"` recorded in the audit trail). Serving
the supervisor as a Mosaic AI (`mas-*`) endpoint is a manual Agent Bricks step;
it is not a DAB resource.

## 6. Lakebase

The Lakebase **instance** is a shared prerequisite (not provisioned here). The app
falls back to the SQL warehouse when Lakebase is not configured; set
`LPR_LAKEBASE_INSTANCE` / `LPR_LAKEBASE_HOST` to enable the Lakebase path.
