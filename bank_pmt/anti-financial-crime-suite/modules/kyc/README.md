# KYC Onboarding

The conversational Customer Due Diligence (CDD) / onboarding module (AMLR Arts. 19-25, AMLD6). It
onboards a customer across three segment lanes (retail_sme / wealth / corporate) — capturing and
verifying identity against uploaded documents, screening against the reference/list tables, reading
the Risk Engine's tier to calibrate CDD depth, and producing a lifecycle-agnostic `clear` / `review` /
`fail` verdict (the same verdict at onboarding OR at a later review; the onboard/reject vs retain/exit
action is derived from the trigger). Writes all ten KYC-owned `gold` tables and co-writes onboarding rows to
`screening_checks`; reads `customer_risk_profiles` (via the `afc-risk-engine` endpoint) — never computes risk
itself.

Two paths share one pure decision core:
- **Batch** — a set-based pipeline onboards the seeded population headlessly (the `afc_kyc_batch` job).
- **Live** — a LangGraph chat agent onboards a net-new walk-in conversationally over SSE, deployed as
  the `afc-kyc-intake` Databricks App, with state in a Lakebase instance.

A verdict the compliance gate will not let stand continues into the **human review path**, which is part of
the agent's own graph rather than a separate pipeline (`kyc/agent/review.py`, shared by both graphs): the
agent writes the reviewer's briefing, the graph SUSPENDS at a LangGraph `interrupt`, and the reviewer's
decision resumes it. A reviewer may concur, override, reroute, ask for **more evidence** — which hands the
case back to the agent for another pass, bounded at two rounds — or add a senior signature. Because the
resumed run traces under the same `thread_id`, the human's judgement and any re-review land in the same
MLflow session as the diligence, so the Agent Ledger shows one continuous journey rather than a story ending
at "escalated to a human". The reviewer's surface is `/review` plus `GET|POST /api/kyc/reviews`, with the
queue and case packs served from Lakebase.

Both assemble the *same* risk feature vector, so a customer scores identically live and in batch
(audit consistency). Per-requirement implementation status: the PRD status column
(`docs/prd/AFC_Application_Suite_PRD.md` §7); the gap plan (perpetual KYC, specialised EDD):
`modules/kyc/docs/kyc-prd-gaps.md`.

## `core/` — the pure core (Spark-free, no I/O, unit-tested)
| File | What it holds |
|---|---|
| `core/schemas.py` | Frozen dataclass interface types (`CaseEvidence`, `IdentityResult`, `ScreenHit`, `SubjectConfirmation`, `OwnershipResult`, `RequiredEvidenceResult`, `GateResult`) — pure Python, serializable. (The *data-model* contracts are the YAML in `data_model/contracts/`; these are the module's in-process types.) |
| `core/policy.py` | Domain knowledge in code: the segment lanes + per-lane overlays, the compliance policy, required-evidence lists, PII patterns, topic boundaries. |
| `core/gate.py` | The deterministic gate: assembled evidence + Risk Engine tier → pass/block, why, who a blocked case goes to, plus the measured confidence and the required CDD depth (SDD/CDD/EDD). A gate blocks; it never decides — `resolve_verdict()` folds (what the review concluded, what the gate allowed) into the persisted clear/review/fail. No I/O and **no model**, which is what makes a straight-through decision one a rule authorised. Lifecycle-agnostic — the onboard/retain vs reject/exit action is derived downstream from the trigger. |
| `core/required_evidence.py` | Which of a segment's mandatory requirements the review established, read as predicates over its own tool results. No I/O, no model — the one qualitative requirement (source-of-wealth depth) is assessed by an agent tool and enters here as a fact. |
| `core/ubo_resolution.py` | Walks a legal entity's ownership graph to the natural persons behind it and applies the three AMLR beneficial-owner limbs (Arts. 22(2), 51-53). No I/O (behind the `resolve_ubo` agent tool). |
| `core/ownership_analysis.py` | Scores a resolved chain's structural opacity — depth, nominee/trust layers, UBO-identification status, high-risk jurisdictions. No I/O (behind the `ownership_analysis` agent tool). |
| `core/mrz_transliteration.py` | The ICAO 9303 Part 3 transliteration tables — how a passport's machine-readable zone renders a diacritic (`Kröger` → `KROEGER`), so a name compares equal to its own document. |

## Data access (the batch/headless path)
| File | What it does |
|---|---|
| `features/feature_sql.py` | Named SELECTs over the governed + list tables (LEFT JOIN — absent = absent). |
| `features/extract.py` | Runs the SQL, assembles the pure-core inputs. |
| `risk_engine_client.py` | The KYC↔Risk Engine seam — assembles the feature vector and calls the `afc-risk-engine` endpoint (live) / reads `v_customers_current` (batch). Reads the tier, never computes it. |
| `persist_batch.py` | Fail-closed Spark writes to the KYC gold tables the batch owns plus the gate's `audit.compliance_checks`. The nine a `full_refresh` may purge are listed in `batch_onboard._BATCH_OUTPUT_TABLES`, each scoped to the batch's own silver-backed population. |
| `persist_live.py` | Fail-closed writes for the live app path, via the SQL warehouse (the app has no Spark). |

## The UC function tools
| File | What it registers |
|---|---|
| `functions/screening.py` | sanctions / PEP / enhanced-PEP / fraud / adverse-media / sanctioned-country screening — read the effective-dated list/reference tables. |
| `functions/enrichment.py` | company filings, registry lookup, ownership lookup, UBO resolution — corporate enrichment. |

Registered into `{catalog}.{kyc_schema}` by `notebooks/setup.py`; the agent binds them via
`UCFunctionToolkit`. **KYC-owned** — other modules integrate through KYC's *tables*, not its functions.

## The agent — one design, two graphs
The same agent does the diligence whether a customer is on the line or not. Both graphs bind the same
tools natively (`bind_tools` + `ToolNode`), carry the same state, apply the same lane overlays, and pass
the same compliance gate. They differ in one node: where the chat graph waits for the customer, the
headless graph closes the file.

```
chat:     chat_agent → tools → chat_agent → wait_for_user ⟳
headless: analyst    → tools → analyst    → require_screening ⟳ → require_gate ⟳ → conclude → END
```

The two `require_*` nodes have no chat equivalent: with nobody to prompt, a mandatory stage the agent
skipped has to be demanded from the transcript. Both fire once, so a stalled review escalates rather than
looping to the step ceiling.

| File | What it does |
|---|---|
| `agent/chat_graph.py` | The conversational graph + its prompt (customer text wrapped in `<say>`, decision in `<decision>`). |
| `agent/headless_graph.py` | The headless graph + its prompt, and `assess_cohort` — the shared entry point all three headless paths drive it through, concurrently, failing closed per case. |
| `agent/tools.py` | The tool registry both graphs bind: the UC functions above + the non-UC tools (`score_risk` → the endpoint, `assess_wealth_narrative_depth` for the wealth lane's one qualitative ask, `resolve_ubo` and `ownership_analysis`, the document-parse tools). |
| `agent/state.py` | The state both graphs carry. |

A headless review performs the WHOLE journey itself — reads the identity document, runs the screening
battery, resolves ownership for an entity, reads the risk tier, passes the gate — because the trace of
that review is the audit record (AMLR Art. 77), and a review whose evidence was gathered elsewhere leaves
only a fragment of it. What the batch prepares first is exactly what the live path prepares first: the
parsed document (the upload endpoint's job) and the registry's stated ownership chain.

Both graphs' agents reach their own conclusion, and `core/gate.py` decides whether that conclusion may
stand: a fully verified, clean, low-risk retail case straight-throughs on the agent's own `onboard`
(KYC-011 zero manual touch), everything else blocks to a human, and the gate never makes an outcome less
conservative. Because the gate holds no model, a straight-through decision is one deterministic logic
authorised — which is what makes it lawful (GDPR Art. 22), and what lets an auditor re-derive it.

## Where a decision's "why" lives — and the deliberate overlap with the Agent Ledger

Two records explain the same review, at different depths and with different guarantees.

| | `gold.cdd_evidence_plans` | Agent Ledger (`agent_steps` / `agent_summary`) |
|---|---|---|
| Granularity | one row per review | one row per step, with span-level provenance and verbatim quotes |
| Keyed by | `cdd_id` — the verdict itself | `session_id` |
| Written by | the same run, immediately after the verdict it references | a separate extraction job, later |
| Exists when | whenever a review was attempted | only if that job ran and succeeded |

The ledger is the finer record of *what the agent did*, and where the two disagree on which checks ran,
the ledger wins. `cdd_evidence_plans` exists anyway because it is **decision-adjacent**:

* it is the only join from a governed verdict to its reasoning — the ledger keys on `session_id`, sits in
  another schema, and is populated by a job with its own failure modes. A `cdd_records` row that cannot
  explain itself without that job is worse than the duplication;
* it holds facts no trace contains, because they are *about* the review rather than *in* it — the measured
  confidence that lands on `cdd_records`, whether the compliance gate was evaluated, and whether the
  review ran at all. **A review that never ran leaves no trace to read**, which is exactly the case an
  auditor most needs recorded.

`mlflow_session_id` is the join from one to the other. Should the ledger ever become a hard dependency
rather than an optional reader, the narrative columns here (`plan_rationale`, `requested_tools`) are the
ones to drop.

## The intake app + orchestration
| Path | What it is |
|---|---|
| `app/main.py` | FastAPI: `POST /api/kyc/onboarding-step` (SSE), `POST /api/kyc/sweep-undecided`, and `/health` — whose `status` is `ok` only when every dependency the conversation needs is available, `degraded` otherwise. |
| `app/documents.py` | `POST /api/kyc/documents` — multipart upload → `ai_parse_document` → `gold.documents`. |
| `app/ui/` | A slim single-page dev chat UI. **Internal-testing surface — not the bank's customer channel.** |
| `orchestration/batch_onboard.py` | The batch onboarding pipeline: prepare (documents, registry, profile) → review every prospect → decide. Its `_review_cohort` + `persist_cohort_decisions` are shared with the event-driven refresh. |
| `orchestration/re_cdd.py` | The per-customer re-CDD spine (rescore → review → decide → append) — used by the periodic review for its small daily due-set. A cohort of one. |
| `orchestration/refresh_cohort.py` | The event-driven refresh core (KYC-040): re-CDDs a whole affected COHORT (guard → rescore? → review → decide → write). The trigger picks WHO; the CDD decides WHAT. |
| `orchestration/event_refresh.py` | The KYC-044 consumer seam — `refresh_on_alerts(customer_ids, reason)` a future monitoring module (Module 3) calls to refresh alerted customers. A push seam, not a scan; nothing drives it until Module 3 lands. |
| `notebooks/setup.py` | Provisioning (the `afc_kyc_setup` job): registers the UC functions, publishes the agent-framework wheel to `${catalog}.gold.artifacts`, grants the app SP its UC privileges. |
| `notebooks/batch_onboard.py` | The `afc_kyc_batch` inference task wrapper (accepts `full_refresh`); assumes `afc_kyc_setup` has registered the UC functions. |
| `notebooks/periodic_review.py` | Perpetual-KYC calendar (KYC-041): re-CDDs the DUE subset (`v_cdd_current` past `next_review_date`) via `re_cdd`; the `afc_kyc_periodic_review` task (daily, paused). |
| `notebooks/refresh_dispatch.py` | Perpetual-KYC events (KYC-040): ONE table-update-triggered dispatcher — reads which change table fired, builds the affected cohort (risk-tier move / attribute drift / new list match), runs `refresh_cohort`; the `afc_kyc_event_refresh` job. Design: `docs/kyc-040-event-driven-design.md`. |
| `notebooks/lakebase_grant.py` | Grants the app SP its Lakebase privileges (`afc_kyc_lakebase_grant`). |
| `notebooks/verify.py` | The fail-loud post-batch gate: every decision row valid, pins resolvable, screens written, perpetual-KYC invariants hold. |

## KYC domain glue for the live app
| File | What it does |
|---|---|
| `scrub_output.py` | Keeps internal reasoning off the customer's screen — `<say>` extraction + a scrub net keyed to KYC's tool vocabulary (sanctions/pep/compliance…). |
| `extract_screens.py` | Reconstructs one `screening_checks` row per list from the checkpointed conversation (the same shape the batch pipeline writes) — fail-closed on an errored screen. |
| `extract_ownership.py` | Reconstructs the `beneficial_owners` + `ownership_structures` rows from the ownership tools the corporate lane ran. |
| `agent_tags.py` | The one definition of the agent's tagged blocks (`<say>`, `<decision>`, `<ownership>`) — a tag body carries no further opening tag, so a tag the agent merely mentions while planning cannot swallow the block it later emits. |

These are KYC-specific, so they live here, not in the framework. `app/main.py` wires them (plus the
graph, the `<decision>` parser, and `persist_live`) into the generic `ChatService` via
`ChatServiceHooks`.

## Shared engine plumbing
Generic, domain-agnostic agent/SSE/Lakebase/MLflow plumbing lives in `libs/agent_framework/`
(the `ChatService` + `ChatServiceHooks`, Lakebase db + LangGraph checkpointer, `document_parsing`,
`mlflow_tracing`, warehouse resolver, parameterized-SQL helper). It imports nothing from `modules/`
— KYC injects its behaviour through the hooks — so a future agent module reuses it unchanged.

## Run it (dev)
```bash
databricks bundle run afc_kyc_setup -t dev            # provisioning: register UC fns, publish wheel, grant app SP
databricks bundle run afc_kyc_batch -t dev            # inference: batch onboard → fail-loud verify
databricks bundle run afc_kyc_batch -t dev -- --full_refresh true   # purge + rebuild the batch population
databricks bundle run afc_kyc_periodic_review -t dev  # perpetual KYC calendar: re-CDD the DUE subset (KYC-041)
databricks bundle run afc_kyc_event_refresh -t dev    # perpetual KYC events (KYC-040): normally table-triggered; a manual run processes all sources
databricks bundle run afc_kyc_lakebase_grant -t dev   # grant the intake app SP its Lakebase privileges
databricks bundle run afc_kyc_intake -t dev           # deploy + start the conversational intake app
python3 -m pytest modules/kyc/tests/ -q               # the offline unit tests (or `pytest` from root for all modules)
```
