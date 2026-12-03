# Databricks Apps – Build and Deploy

This app is a **Python-only** entrypoint from Databricks’ perspective: `app.yaml` runs `python app.py`, and there is no root `package.json`. The React SPA is pre-built into `frontend/dist` and must be present in the app bundle when you deploy.

## 1. Verify app structure

- **app.yaml** – Root; `command: ["python", "app.py"]`, `PORT=8080`, env for sql-warehouse, genie-space, catalog/schema.
- **Entrypoint** – `app.py` (Flask); serves `/api/dashboard`, `/api/genie/ask`, and the React app from `frontend/dist` when that folder exists.
- **Static assets** – Served from `frontend/dist` (e.g. `index.html`, `assets/*`, `favicon.svg`). Do **not** add `frontend/dist` to `.gitignore` so it is included when you sync.

## 2. Build the frontend (required before deploy)

The backend does not run `npm run build`. Build the React app locally so `frontend/dist` exists and is synced:

```bash
cd /path/to/cfo-banking-treasury/frontend
npm ci
npm run build
cd ..
```

Confirm `frontend/dist` exists (e.g. `frontend/dist/index.html`, `frontend/dist/assets/*`).

## 3. Sync to workspace

Sync the project (including `frontend/dist`) to a workspace path. The CLI respects `.gitignore`; this repo ignores only root `/dist` and keeps `frontend/dist`:

```bash
cd /path/to/cfo-banking-treasury

# Replace with your workspace user path, e.g. /Workspace/Users/you@example.com/cfo-play-app
export APP_WORKSPACE_PATH="/Workspace/Users/<your-email>/cfo-play-app"

databricks sync . "$APP_WORKSPACE_PATH"
```

## 4. Create the app (first time only)

```bash
databricks apps create cfo-play-app --description "Treasury Data Hub - Executive Dashboard"
```

(Use the same app name in the deploy command below.)

## 5. Deploy the app

Deploy using the **workspace path** you synced to (not the local path):

```bash
# Deploy with auto-sync (source updates when you re-sync)
databricks apps deploy cfo-play-app --source-code-path "$APP_WORKSPACE_PATH" --mode AUTO_SYNC
```

Or a one-off snapshot:

```bash
databricks apps deploy cfo-play-app --source-code-path "$APP_WORKSPACE_PATH" --mode SNAPSHOT
```

## 6. Run locally (optional)

To test the same entrypoint and port locally:

```bash
cd /path/to/cfo-banking-treasury
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# Optional: USE_MOCK_BACKEND=true, or set DATABRICKS_* and GENIE_SPACE_ID
python app.py
```

Then open http://localhost:8080.

## 7. App resources (in Databricks UI)

In **Compute → Apps → cfo-play-app → Edit**, add:

- **SQL warehouse** (key `sql-warehouse`) – for `DATABRICKS_WAREHOUSE_ID`
- **Genie space** (key `genie-space`) – for `GENIE_SPACE_ID`

Catalog/schema are set via env in `app.yaml` (`DATABRICKS_CATALOG`, `DATABRICKS_SCHEMA_*`).

---

**Summary:** Build the frontend (`cd frontend && npm run build`), sync the repo (including `frontend/dist`) to the workspace, then run `databricks apps deploy cfo-play-app --source-code-path <workspace-path> --mode AUTO_SYNC`.
