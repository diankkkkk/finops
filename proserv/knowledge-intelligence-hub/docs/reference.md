# Reference

Stack, configuration and tests. Back to [README](../README.md).

## Architecture & stack

- **Client** — React + TypeScript (`app/client`).
- **Server** — Node / Express + TypeScript (`app/server`), including a pure
  scope-recommendation engine (`app/server/lib/scope`).
- **App state** — Lakebase (serverless Postgres): queue, taxonomy, AI tags,
  triage labels, feedback, audit trails.
- **Source data** — Delta / Unity Catalog tables built by a Lakeflow Spark
  Declarative Pipeline (bronze → silver → gold) from synthetic data; document
  text parsed from PDFs in a UC Volume with `ai_parse_document`.
- **AI** — AI Functions (`ai_parse_document`, `ai_summarize`, `ai_classify`,
  `ai_extract`, `ai_query`), Model Serving (foundation models + the triage
  classifier), Vector Search, Genie, MLflow (training, registry, tracing).
- **Governance** — Unity Catalog permissions, column masks, a governed view and
  classification tags; role-gated admin configuration in the app.

[`architecture.md`](../architecture.md) holds the end-to-end diagram definition.

---

## Workspace values

The demo ships configured for one workspace. Its catalog and schema are
`proserv.knowledge_intelligence_hub`, with
workspace-specific IDs (warehouse, Genie space, app service principal,
workspace id) in:

| File | Values |
|---|---|
| `databricks.yml` | `variables:` — catalog, schema, warehouse, app name, app service principal, Genie space, Vector Search endpoint, Lakebase project |
| `app/app.yaml` | workspace id, Vector Search index |
| `app/config/app.json` | catalog, schema, volume paths, Genie space |
| `data_generation/*.py`, `pipeline/*.sql`, `src/deploy/*.sql`, `app/server/agent/sanitizeops.ts` | catalog and schema |

To deploy to a different workspace, replace them together — e.g.
`git grep -l proserv` lists every file.

---

## Configuration & feature flags

`app/config/app.json` holds runtime configuration:

| Setting | Effect |
|---|---|
| `genieSpaceId` | Genie space used by the assistant and the Discover link |
| `discoverPeopleExperts` | Enables the Discover People & Experts views |
| `scope_logic_v2` | Enables the derived-scope engine and user customization |
| `scopeAdminEmails` | Admin allowlist for Configure Search Ontology. **Empty = every signed-in user is an admin** (demo default) |

Environment: `TRIAGE_ENDPOINT_NAME` (default `kih-triage-classifier`) and
`AUTO_CLEAR_THRESHOLD` (default `0.95`).

---

## Tests

```bash
cd app && npx vitest run    # 11 tests incl. the scope-engine and keyword-search suites
```
