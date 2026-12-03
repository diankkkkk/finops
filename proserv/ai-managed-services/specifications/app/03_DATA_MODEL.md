# Data Model

## Two stores
- **Delta tables** — lakehouse source of truth, read-only from the app. SQL Warehouse queries + MAS/Genie read here.
- **Lakebase Postgres** — OLTP write surface. Chat state + the operational mirror Ian works against (findings, remediation tasks, escalations, decision log).

## Lakebase schema (`app.*`)

### Chat state (reusable — keep as-is)
| Table | Key fields |
|-------|-----------|
| `conversations` | id, userEmail, title, kind (`demo_dock`/`default`), timestamps |
| `messages` | conversationId, role, content, position, traceId (MLflow), thinking (JSONB — tool calls + reasoning, reload-safe), error |
| `feedback` | messageId, value (`up`/`down`), rationale, traceId, mlflowAssessmentId |

### Delta mirror + operational tables (this demo)
| Table | Source | Key fields |
|-------|--------|-----------|
| `clientScorecard` | `gold_client_scorecard` | clientId (PK), clientName, tier, region, isAffected, slaAttainmentPct, openBacklog, fcrPct, avgCsat, costToServeUsd, handoffsPerIncident, creditsExposedUsd, healthStatus (`healthy`/`watch`/`at_risk`/`benchmark`), breachWindowDays (null except Meridian=11) |
| `findings` (primary entity) | `gold_findings` | findingId (PK), title, severity (`HIGH`/`MEDIUM`/`pattern`), status (`open`/`in_remediation`/`concluded`), domain, clientsAffected (text[]/JSONB), summary, creditsExposedUsd, handoffsPerIncident, cohortNorm, fcrDelta, breachWindowDays, escalatingWeeks, expectedImpact, **decisionLog** (append-only JSONB array), createdAt, **findingKey** (unique, `detector|subject` from gold — the reconcile identity), **lastSeenAt** (scan clock of the last scan that emitted it) |
| `findingEvents` (`app.finding_events`) | **written by the reconcile** (`sync.ts`) | id (uuid), scanTs, findingKey, findingId, event (`new`/`changed`/`unchanged`/`absent`), reason, createdAt · unique (scanTs, findingKey) |
| `remediationPaths` | `gold_remediation_paths` | pathId (PK, `PATH-<finding#>-<play>[-<ref>]`), findingId (FK), title, recommendation (timeframe, "Next N weeks"), confidence (double = evidence_pct/100, legacy), expectedImpact, effort, addressesRootCause, msaConstraint |
| `remediationTasks` | **app-created** (empty until the agent writes) | id (PK), findingId (FK), pathId, title, owner, effort, status (`created`/`in_progress`/`done`), createdBy, createdAt |
| `escalations` | **app-created** (empty until the agent writes) | id (PK), findingId (FK), clientName, priority, slaCount, breachWindowDays, body, raisedBy, status (`raised`/`ack`/`closed`), createdAt |

**`findings.decisionLog`** (append-only JSONB) makes each finding a standalone timeline: `{at, by, action, notes?}`. The Activity/decision tab renders from one row read. The agent's `commit_remediation` appends a decision entry, inserts the selected `remediationTasks`, inserts one `escalations` row, flips `findings.status`, and marks the briefing ready — all in one atomic transaction re-asserting `findingId`.

The customer **briefing** and **escalation** bodies the agent drafts are stored on the `escalations` row (`body`) and a `briefingReady` flag/field on the finding (or a lightweight `briefings` note on the decision log) — no separate PDF service needed for the demo.

## Delta → Lakebase sync
**Identity (demo + live):** rows are matched on `finding_key`, not `finding_id`. A known key keeps its Lakebase id; a new key takes the gold id if free, else gold id + 6-char key hash; gold path ids are remapped onto it. Each sync writes one `finding_events` row per key (`absent` for keys gold no longer emits — never auto-resolved). In live mode (`APP_MODE=live`) the same `syncFromDelta` also runs on a poller and after an Admin-triggered job run (spec 13).

> **Talking track vs build:** production is **Lakebase Synced Tables** — managed continuous Delta→Lakebase replication under the same UC governance ("the Gold tables your pipeline produces are synced into Lakebase"). For the demo build: a manual one-shot sync at boot — code we can show, no extra resource.

1. If mirror tables empty → pull via Databricks SQL Statements API: `clientScorecard` (7 rows), `findings` (3 rows), `remediationPaths` (3 rows for FND-01). `remediationTasks` + `escalations` start empty.
2. Chunked idempotent inserts (skip on conflict).
3. **Reset demo** button → truncate + re-sync = the **zero state**: findings back to `open`, `remediationTasks` + `escalations` cleared, `decisionLog` emptied, briefing back to `draft`, saved reports and chats cleared; the Admin zero-state check (`GET /api/admin/state`) confirms it. This is the ONLY wipe — app restarts and pipeline refreshes reconcile and preserve state (spec 13).

Source Delta tables from `config/app.json` `data.tables` (logical name → `{catalog}.{schema}.<table>`), used by sync + analytics queries.

## Lakebase provisioning
1. Create Lakebase Postgres project + database in the workspace (name suffixed `_d849bb`).
2. Wire into `app.yaml` → Lakebase plugin resolves host + credentials at runtime.
3. Auth: SDK chain (CLI profile dev, OBO prod).
4. Schema: Drizzle ORM, migrations from `server/db/schema.ts`, auto-applied on boot.

> Computed-metric definitions, windows and consumer map: see `specifications/app/04_DATA_CONTRACT.md`. New gold tables: gold_sla_breach_window, gold_client_health_snapshot, gold_kpi_trend, gold_client_ops_profile, gold_practice_quarterly, gold_vp_kpis, gold_detection_rules, gold_signal_escalation, gold_signal_root_cause, gold_signal_coverage_gap, gold_finding_root_causes, gold_signal_specialist_donors, gold_vp_findings_facts.
