# Helix bundle + install scripts

Helix installs with a small [Databricks Asset Bundle](https://docs.databricks.com/dev-tools/bundles/)
plus four scripts. Start with [`fresh-workspace.md`](./fresh-workspace.md).

## Layout

```
helix-data-provider-demo/
├── databricks.yml                 # bundle: variables (catalog, schema, app_name), dev target, sync
├── resources/
│   ├── helix.schema.yml           # the demo schema
│   └── helix_seed.volume.yml      # seed / refresh staging volume
├── helix.config.example.env       # copy to helix.config.env (gitignored), one per workspace
├── app.yaml.template              # Apps manifest; rendered per workspace by deploy.sh
├── scripts/
│   ├── setup.sh                   # empty workspace -> everything (idempotent)
│   ├── deploy.sh / deploy-config.sh
│   ├── smoke.sh                   # 19 checks against the deployed app
│   ├── refresh-data.sh            # before every demo: real data up to yesterday
│   ├── teardown.sh                # remove everything setup created
│   ├── helix_env.py               # config + workspace facts (host, workspace id, app SP, Lakebase host)
│   └── setup_workspace.py         # app, UC grants, Lakebase, dashboard embedding, teardown helpers
├── bundle/seed/                   # data + Genie + Vector Search + dashboard installers, called by setup.sh
├── bundle/refresh/refresh_data.py # the data refresh (Yahoo + FRED top-up, synthetic date shift)
└── docs/bundle/
    ├── fresh-workspace.md         # first-time install + troubleshooting
    ├── post-deploy.md             # day-to-day operations
    ├── genie-knowledge.md         # Genie curation content (instructions, joins, trusted SQL)
    ├── metric-views.sql           # metric view DDL (__CATALOG__ / __SCHEMA__ placeholders)
    ├── HANDOFF.md, CONTEXT.md     # owner handoff + design decisions
    └── deploy-notes.md, setup-agents.md   # historical (old deploy path, optional MAS / Knowledge Assistant)
```

## What the bundle owns vs what setup.sh creates

| Owned by the bundle (`bundle deploy` / `bundle destroy`) | Created by `scripts/setup.sh` (removed by `teardown.sh`) |
|---|---|
| Schema `${var.catalog}.${var.schema}` | Databricks App + its warehouse / Lakebase resources, UC grants for its service principal |
| Volume `seed` | 17 tables (seeded from `bundle/seed/data/`), 6 metric views |
| | 4 Genie spaces, 4 dashboards (IDs recorded in `helix.config.env`) |
| | Vector Search endpoint + 2 indexes, Lakebase instance + `helix_chat` tables |
| | Dashboard-embedding approval for the app's domain |

Why the split: Genie spaces, Vector Search and Lakebase objects mint per-workspace IDs or aren't
bundle resources the way Helix uses them, and the app needs a custom build (`deploy.sh`) rather than a
plain source upload. Keeping the bundle to UC objects lets it adopt a schema that already exists
(`bundle deployment bind`, which setup does automatically) and keeps `bundle destroy` safe.

## Bundle commands (setup.sh / teardown.sh run these for you)

```bash
V=(--var catalog=<catalog> --var schema=<schema> --var app_name=<app>)
databricks bundle validate --strict -t dev -p <profile> "${V[@]}"
databricks bundle deploy  -t dev -p <profile> "${V[@]}"
databricks bundle destroy -t dev -p <profile> "${V[@]}" --auto-approve
```

The workspace host comes from the profile; the bundle state path is keyed by `app_name`, so two
installs in one workspace never share state.
