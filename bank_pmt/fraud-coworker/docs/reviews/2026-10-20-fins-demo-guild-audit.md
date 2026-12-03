# FINS Demo Gateway: local audit (fins-demo-guild, Branch B), 2026-10-20

Repos audited: `fraud-false-decline-demo` (branch `gate-1`) and `fraud-false-decline-demo-app` (branch `gate-2-app`). This is a local best-effort audit. The FINS Demo Gateway is the source of truth. Items marked "my read" are judgment calls, not the Gateway's verdict.

## Precondition

The remote is `spencer-cook_data/fraud-false-decline-demo`, which is not the `databricks-field-eng` org. The Gateway can't read the repo, so submission is blocked until the repo is migrated (Freshservice catalog item: org migration).

## Findings, in remediation order

| Gate | Check | Sev | Evidence | Note |
|---|---|---|---|---|
| Security | No hardcoded secrets | pass | grep clean in both repos | Secrets are scope references only (R3). |
| Security | Demo branded as a specific customer | pass (my read) | README names no customer | Neutral source labels since Genie C12. |
| Reproducibility | Built on DABs, with a `dev` target | 🔴 | `databricks.yml` has the single target `demo` | Conflicts with **D14 (one target, `demo`)**. Spencer decides: rename `demo` to `dev`, or add a `dev` alias target. |
| Reproducibility | No hardcoded workspace paths or IDs | 🔴 | `databricks.yml:85` pins `host: https://fevm-fraud-false-decline-demo...` | Pinned because `${workspace.host}` resolved empty in serving env vars. Fix: host as a bundle variable set at deploy. The `/Users/{user}/...` MLflow paths come from the SDK user, so they are not hardcoded (my read). |
| Reproducibility | Idempotent setup and teardown | 🔴 (my read) | Setup DDL uses `IF NOT EXISTS` / `OR REPLACE` (29 statements). No teardown script exists. | Add `scripts/teardown/`: drop the endpoint, the app, jobs, Lakebase project (note: `prevent_destroy` on history schemas), catalog schemas. |
| Reproducibility | Pinned Python dependencies | 🟡 | `pyproject.toml:7-16` and `app/pyproject.toml:8-17` use `>=` | Pin with `==` from `uv.lock`. |
| Data and UC | Data in an approved UC location | pass (my read) | Only `tests/unit` reads a local CSV fixture | All demo data is UC tables and a UC Volume. A strict grep may still flag the test fixture. |
| Data and UC | Models routed through AI Gateway | pass | no direct OpenAI or Anthropic SDK calls | The gate 2 agent uses AI Gateway tiers (D6). |
| Data and UC | Data reproducible elsewhere | pass (my read) | `src/data/generator/` + `generate_history` job | Synthetic, seeded, no external API. |
| App | Live app responds | 🔵 | Not deployed yet (gate 2) | Advisory. |
| App | Showcases platform value | pass (my read) | Model Serving, Lakebase, UC, Ray, MLflow, Apps, Agent Framework | |
| App | Links to underlying assets | 🟡 (my read) | Reveal toggle shows object names, not links | Make UC tables, the endpoint, jobs and the MLflow run clickable in the reveal. |
| App | Access through the app SP | pass (my read, gate 2) | prd_gate2 FR-3, FR-12 | OBO reads plus SP writes, grants in IaC. |
| App | Enablement assets (deck, video, script) | 🟡 | Deck and script live in the pnl repo; not linked from README; no video yet | Link the deck, the script and (after 10/29) the recording from README. |
| Docs | Adequate README | 🔴 (my read) | `README.md`, 26 lines, says "Gate 0, not deployable yet"; layout is a target, not actual | Rewrite at gate 3: real status, prerequisites, deploy command, teardown. Also fix "approved live" (Genie S10). |
| Docs | Docs and narrative complete | 🟡 (my read) | Pain and outcome are there; prerequisites and install are not | Same rewrite. |
| Docs | Demo name clear | 🟡 (my read) | `fraud-false-decline-demo` carries the filler word "demo" | Option: `card-false-decline-issuer-layer`. Renaming touches the bundle name and the repo, so it's Spencer's call and best done with the org migration. |
| Hygiene | LICENSE | 🟡 | none in either repo | Add the FE standard license. |

## Next

Nothing has been edited. On Spencer's confirmation, dispatch the fixers in order: `fins-demo-fix-reproducibility` (host variable, teardown, pins), `fins-demo-fix-app-enablement` (asset links), `fins-demo-fix-docs` (README, LICENSE, name). The `dev` target and the rename wait for Spencer's decision on D14 and the name.
