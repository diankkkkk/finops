# Architecture -- cap-markets-lp-reporting

## Data flow (source to signed report)

```
 Fund-ops foundation (PRD 1)          THIS DEMO (PRD 2)
 ┌───────────────────────┐
 │ nav_daily, funds,     │  Option B: faithful copy
 │ lp_investors,         │  (identical IDs/values)     ┌──────────────────────────┐
 │ lp_commitments        │ ──────────────────────────► │ Unity Catalog schema      │
 └───────────────────────┘                             │  cap_markets_lp_reporting │
                                                        └──────────────────────────┘
                                                                   │
   seeded, idempotent generator ─► Delta tables ─► governed views (vw_*) ─► UC functions (fn_*)
                                        │                    │                     │
                                        │                    │        fn_xirr/dpi/rvpi/tvpi/moic
                                        │                    │        (the single metric impl)
                                        ▼                    ▼
                            Vector Search index      ┌───────────────────────────┐
                            (side-letter clauses,    │ Four specialist agents +  │
                             scoped per LP)  ───────► │ supervisor (concurrent,   │
                                                      │ audited, escalating)      │
                                                      └───────────────────────────┘
                                                                   │
                                                                   ▼
                                    ┌──────────────────────────────────────────────┐
                                    │ FastAPI + React app (Lakebase-primary,        │
                                    │ SQL Warehouse fallback)                       │
                                    │  assemble ► review ► approve ► distribute      │
                                    │  + glass-box deep links + guided tour          │
                                    └──────────────────────────────────────────────┘
                                                                   │
                                              Genie (ad-hoc Q&A over the same governed layer)
```

## Key components

| Layer | Component | Role |
|---|---|---|
| Storage | Delta tables in Unity Catalog | source of truth; reconcile to fund-ops to the cent |
| Semantic | `vw_*` views + `fn_*` functions | one metric implementation everyone calls |
| Retrieval | Vector Search index (per-LP scoped) | side-letter clauses as searchable, cited chunks |
| Reasoning | supervisor + 4 specialist agents | concurrent assembly, provenance, honest escalation |
| Application | FastAPI + React (Databricks App) | the governed workflow + glass box |
| Q&A | Genie | ad-hoc questions between workflows |
| Serving | Lakebase (primary), SQL Warehouse (fallback) | low-latency app queries |

## Governance properties

- **Metric singularity** -- ratios/IRR come only from `fn_*`; enforced by `P3-AGENT-PARITY`.
- **Per-LP retrieval scope** -- an agent cannot read another LP's terms; enforced by `P3-VS-INDEX`.
- **Reconciliation invariants** -- Σ calls = contributed, Σ distributions = distributed, ownership = 100%/fund (I1-I12).
- **Portability** -- no hard-coded catalog/schema/resource; one config value re-points the whole build.
- **Auditability** -- versioned artifacts, two-role four-eyes approval, and a chain of custody from source to signed report.
