# Manual Deployment Components

Not every resource this demo depends on can be created by the Databricks Asset
Bundle (`databricks.yml`). The DAB deploys the **application** and the
**ingestion job**; everything else is provisioned by the setup scripts or
created manually in the workspace UI.

This document lists those components, why they are outside the bundle, and how
they are created and removed.

## Deployed by the DAB (`databricks bundle deploy`)

| Component | Name | Defined in |
|-----------|------|------------|
| Databricks App | `loan-doc-assistant` | `databricks.yml` → `resources.apps` |
| Ingestion Job | `loan-doc-ingestion` | `databricks.yml` → `resources.jobs` |

## Created outside the DAB

These are created by `setup.py` (or manually), not by the bundle, because they
are Unity Catalog objects, Vector Search infrastructure, or an Agent Bricks
endpoint that the bundle format does not manage.

| Component | Name | Created by | Why not in the DAB |
|-----------|------|-----------|--------------------|
| UC Schema | `<catalog>.<schema>` | `setup.py` | UC objects are managed via SQL DDL, not bundle resources |
| Delta Table | `<catalog>.<schema>.loan_chunks` | `setup.py` | UC table (CDF enabled for Vector Search sync) |
| UC Volume | `<catalog>.<schema>.loan_documents` | `setup.py` | UC volume for uploaded PDFs |
| Vector Search Endpoint | `loan-doc-vs-endpoint` | `setup.py` (reuses an existing endpoint if present) | Vector Search is not a bundle-managed resource |
| Vector Search Index | `<catalog>.<schema>.loan_chunks_index` | `setup.py` | Delta Sync index over the chunks table |
| SQL Warehouse | reuses an existing warehouse, or creates `loan-doc-assistant-warehouse` | `setup.py` | Prefers reusing shared serverless compute |
| Knowledge Assistant | `ka-xxxxxxxx-endpoint` | **Manual (workspace UI)** | Agent Bricks agents are created through the Agents UI |

## How they are created

1. **`python setup.py ...`** — creates the schema, Delta table, UC volume,
   Vector Search endpoint (or reuses one), and Vector Search index, and applies
   the Demo Guild tags. Idempotent: existing resources are reused, not
   recreated. See Step 4 of `docs/Installation_README.md`.
2. **Knowledge Assistant (manual)** — created in the workspace UI under
   **Agents → Create Agent → Knowledge Assistant**, pointed at the
   `loan_chunks_index` Vector Search index. Full instructions, including the
   system prompt, are in Step 5 of `docs/Installation_README.md`. Copy the
   resulting endpoint URL for `configure_app.py`.
3. **`python configure_app.py ...`** — writes `app.yaml` with the resolved
   workspace host, catalog/schema, warehouse ID, job ID, and KA endpoint.
4. **`python grant_permissions.py ...`** — grants the app service principal the
   required Unity Catalog, job, Vector Search endpoint, and serving endpoint
   permissions, and applies tags to the KA endpoint.

## How they are removed

`python teardown.py ...` removes the setup-created resources in reverse
dependency order (Vector Search index → Vector Search endpoint → table →
volume → schema → warehouse), leaving no orphans. Schema and warehouse drops
are opt-in (`--drop-schema`, `--drop-warehouse`), the catalog is never dropped,
and a warehouse is only removed if `setup.py` created it (matched by name).

**The Knowledge Assistant endpoint is not removed by `teardown.py`** — because
it is created manually in the UI, it must also be deleted there if no longer
needed.
