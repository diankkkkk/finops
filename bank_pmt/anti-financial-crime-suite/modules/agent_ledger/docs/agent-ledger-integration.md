---
status: built
decided: 2026-07-27
updated: 2026-07-27
author: Michael Uryukin
supersedes:
---

All feedback claims verified against both repos. Confirmed: the 6 promoted decision keys + marker-span names + override convention (extract:1380-1383, 1360-1365); `registered_use_cases` is Lakebase Postgres, `UNIQUE(name)`, writes granted only to the ledger app SP, no seed rows (setup:594-610); the ledger ships its own Large SQL warehouse (databricks.yml:47-50); README confirms MODIFY is the emitting identity's requirement and lists only `_otel_*` (not `_trace_metadata`); the stale `kyc_traces` docstring (mlflow_tracing.py:30); and `compliance_checks`/`override_records` readers are `[reporting, investigations]` with `writer: agent_ledger` (to flip).

Here is the complete revised plan.

---

# Agent Ledger — AFC Suite audit & governance layer: integration plan

Status: proposal, decision-quality. Ready to execute on approval.
Scope: wire the Agent Ledger over the KYC use case first, then make the same path repeatable for
screening / investigations / reporting as they come online.

---

# PART 1 — Review layer (plain language)

*Read this part to decide. No code, no unexplained jargon. A non-engineer can approve from this alone.
Part 2 is the build detail — you do not need it to say yes or no.*

## 1. What the Agent Ledger IS

Our AFC (Anti-Financial-Crime) suite has an **AI agent** that talks to a prospect, checks their
identity, runs sanctions/PEP screening, scores their risk, and decides **onboard / escalate / reject**.
That agent makes a chain of small choices to reach that verdict.

The **Agent Ledger** is a **flight recorder plus an explainer for every decision the AI makes.**

- The **flight recorder** part: as the agent works, it automatically writes down every step it took —
  which tool it called, what the tool answered, what the AI said, and every moment a human stepped in.
  Nothing is added to the agent's code to make this happen; it records itself.
- The **explainer** part: a second AI reads that raw recording afterwards and turns it into something a
  human can actually read — a plain-English story of *why* this customer was onboarded or escalated, step
  by step, with the evidence for each step.

On top of that it gives you three ways to look at the recordings: a **visual decision map** (a diagram of
the decision, box by box), a **question box** where an auditor can type "show me every case we escalated
for a sanctions match last month" in plain English and get an answer, and a **search** that finds past
decisions that resemble a new one.

Two important framing points:

- It is a **framework**, not a one-off. You "register a use case" (point it at where one agent writes its
  recordings) and it does the rest — extract, explain, store, visualise — with no code specific to that
  use case. Register KYC today; register screening the same way next quarter.
- It is a **separate Databricks application** that already exists and is built. We are not building it. We
  are **connecting** our suite to it.

## 2. Why we need it (the audit / governance reason)

Two sets of rules force this, and both are non-negotiable for a bank:

- **The EU anti-money-laundering rules (AMLR Article 77)** say the bank must **keep records** that let a
  supervisor review *why* each decision was made — and keep them so the record can't be quietly changed
  after the fact.
- **The EU AI Act** says a "high-risk" AI system (deciding who a bank onboards is exactly that) must be
  **traceable** (you can see what it did), **explainable** (you can understand why), have **human
  oversight** (a person can step in and override), and be **monitored** over time.

**What a regulator gets to see, concretely:** pick any onboarded or rejected customer, and pull up the
full decision — every check that ran, what each returned, the AI's reasoning at each step, the final
verdict with its confidence, and — if a human overruled the machine — who did it, when, and their written
justification. All of it frozen as it happened.

Without the Agent Ledger we have the raw recordings but no readable story, no decision map, no auditor
question-box, and no guarantee the four pillars below are actually satisfied end to end.

The spec (the written product requirements) names the four things the governance layer must do — I'll use
plain names throughout:

| Spec name | Plain meaning |
|---|---|
| **TRACE** | Record every step automatically (the flight recorder). |
| **EXPLAIN** | Turn the recording into a readable why-story (the explainer). |
| **CONTROL** | A compliance gate that can *block* a bad decision before it takes effect, and capture every human override. |
| **SURFACE** | Let people *see and query* it: the decision map, the plain-English question box, and search. |

## 3. What's already working vs what we must add (honest split)

Part of this is genuinely built. I checked both codebases.

**Already working (do not rebuild):**

- **TRACE is on.** The KYC intake app already records itself. Every conversation turn is written as
  structured steps into a governed table in our `audit` area. This was ported from a production
  accelerator and even carries the hard-won fixes that keep the recording from breaking — including a
  deliberate choice to make any recording failure **loud** (it shows up as an error) rather than silently
  lost. So pillar one is real, today, in the suite. *(One caveat with teeth — see hard part D.)*
- **The Agent Ledger app itself is built and deployed** (its own package, its own database, its own
  extract-and-explain job on a 15-minute schedule, its decision-map screen, its question-box, its search).
- **A place to plug in exists.** The ledger is built to read exactly the kind of recording we already
  produce. Its reader even has special handling written for "the customer-onboarding experiment" — i.e.
  our exact lineage. This is the single biggest de-risking fact: **the shape we emit is the shape it
  expects.**

**What we must add (the actual work):**

- **Turn the ledger loose on our KYC recordings** — register KYC as a use case *and do it reproducibly
  through our deployment process*, not by clicking in a screen once (that would not survive a fresh deploy
  at the bank).
- **Reconcile a naming clash in our data model** (hard part A) before we freeze it.
- **Add one small label to our recordings** so a case that gets split in two (when a human review pauses
  and resumes it) gets stitched back into a single case (hard part B).
- **Add the small decision-fact labels** the ledger reads to light up its decision map (hard part C). We
  confirmed our agent does **not** stamp these today — this is genuinely new work on our side, small but
  real, not just a check.
- **Decide who owns the compute and where the ledger runs** (the decisions at the end).
- **Wire the compliance gate (CONTROL) and confirm the explainer/question-box (EXPLAIN/SURFACE) actually
  work over our data** — mostly configuration and verification, not new building.

## 4. What's HARD (the real integration challenges, plainly)

**A. Our data model and the ledger disagree on who writes what.**
This is the one that must be resolved before we freeze anything.

Our suite's data model was written *expecting the ledger to fill four of our own audit tables*. But the
ledger doesn't work that way: it writes its **own** tables, under its **own** names, into its **own**
storage area. Our own data-model file even carries a note at the top flagging this as an open question to
settle before we lock the model.

Why it matters: our #1 architecture rule is **"every table has exactly one writer; you integrate through
tables, never by calling another module."** If we keep declaring tables the ledger doesn't actually fill,
we either get **empty tables** (a silent lie to an auditor — forbidden) or **two systems fighting to write
the same rows** (double-writing — forbidden).

*How we'd solve it — in one sentence:* **stop declaring the ledger's output as ours.** Split the audit
area into two clean ownership zones:
  - **The ledger's recordings-and-explanations** — the ledger writes them, into the ledger's own area, and
    we **read** them. This is TRACE + EXPLAIN.
  - **The suite's own compliance records** — the gate's pass/block results and every human override. Our
    own code produces these when a gate blocks or a person overrides, so **the suite writes them** and the
    ledger (plus reporting) read them. This is CONTROL.

This is an edit to our data-model spec — allowed and required before we lock it — not a downstream
workaround. The exact table names and the model edit live in Part 2; you don't need them to approve the
split.

**B. A split case can look like two separate cases.**
When a human reviewer is asked to step in, our agent pauses and resumes — which produces **two** separate
recordings for **one** logical case. The ledger knows how to stitch these back together, but only if each
recording carries a shared **case label**, *and* only if the small side-table that carries that label
actually exists. I found no evidence we stamp that label today, and the ledger quietly falls back to
treating the two halves as two cases if the label (or its table) is missing. Without both, a reviewed case
shows up as two half-cases in the audit view.

*How we'd solve it:* stamp one shared case label on both halves, and **verify** (not assume) that the
side-table carrying it is present in a real deploy. Small, scoped addition on our side — the ledger reads
it if it's there.

**C. The decision map needs a few extra labels we don't emit yet.**
The ledger's readable why-story works from our recordings as-is. But its **decision map** — the box-by-box
diagram of the verdict, and the "who overrode whom" trail — only lights up if our agent stamps a handful
of specific decision-fact labels at the moment it decides (the outcome, the confidence, the case key, and
— on an override — who did it and which machine decision they replaced). We confirmed our agent stamps
**none** of these today. This is small but genuinely new suite work, not a check.

*How we'd solve it:* stamp those labels on the verdict step (and on the override step). Cheap, additive,
on our side.

**D. TRACE is on — but a fresh deploy is exactly the thing that has broken it before.**
Our recording code leans on internals of one specific older version of the tracing library. Our own notes
document that a **fresh deploy once drifted the library past that version, the recording table was never
created, and the recordings silently stopped.** A bank deployment *is* a fresh deploy. And the ledger has
**nothing to read** if our recordings stop — the recording table is its only input. So this is a
**precondition**, not a background risk: at the bank we pin the exact working library build, and we do not
let anyone register KYC into the ledger until we've confirmed recordings are actually landing (our
verification step catches this loudly — see the end). Naming it here so it isn't discovered the hard way.

**E. "Does our recording match what the ledger reads?" — mostly yes, one config check.**
The format matches. The one thing to verify is that our recordings land under the exact name the ledger is
pointed at — which our current configuration does produce. This is a **check**, not expected rework. If it
were ever wrong, the fix is a one-line configuration change **on the suite side**, never a patch inside
the ledger. Fix the source, not the reader.

**F. A known library-version pin — confirmed NOT a blocker.**
Same older tracing-library line as in hard part D. Natural worry: does the ledger need a newer version,
and would that collide? Answer: **no.** The ledger never runs our recording code and never imports our
tracing library — it just reads the finished tables with database queries and a built-in AI function. The
two never share a running process. So the pin stays as-is. (Worth stating so nobody "helpfully upgrades"
the library to make the ledger happy — that would break *our* recording, per hard part D, and buy nothing.)

## 5. What I need you to decide (the forks that block starting)

Everything above has a recommended answer. These three need your sign-off before I start, because they
change the shape of the work or bend a rule:

> **Decision 1 — Topology: separate app, or folded into the AFC suite? — DECIDED: FOLD IT IN (fork).**
> **Michael's call (overrides the panel's default):** the Agent Ledger becomes a **first-class base module of
> the AFC suite** — forked into this repo and shipped as part of the AFC bundle, a peer to the Risk Engine —
> **not** a separate deployable the bank installs alongside.
> Rationale for this choice: one installable artifact for the bank; the audit/governance layer is core to an
> AFC accelerator (not an optional add-on); and it lets us own + tune it against our data model rather than
> tracking an upstream app's cadence. We accept the trade the panel flagged — we now own the fork's upkeep,
> and its use-case-agnostic design lives *inside* the suite (fine: the suite IS the thing it sits over).
> **This cascades and SIMPLIFIES Decisions 2 & 3 below** — both were only awkward *because* the ledger was
> external; folded in, they largely dissolve.
> Structural placement (to settle at build time, not blocking): the ledger is a use-case-agnostic layer over
> ALL modules, so it belongs as a **top-level shared module** (e.g. `modules/agent_ledger/` — a base module
> like risk_engine), NOT nested under `modules/kyc/`. Its React UI + extraction notebooks + its Lakebase
> instance come along as that module's `app/`, `notebooks/`, and `resources/`.

> **Decision 2 — Compute & cost ownership. — Mostly dissolved by Decision 1.**
> Folded in, the ledger runs in the **same workspace + same catalog** as the rest of AFC by construction —
> no data-sharing setup, no cross-workspace pin. Its two recurring costs (the every-15-min AI explanation
> job + its own always-on query engine) are now just **AFC-bundle resources owned by the suite**, like any
> other module's compute — no cross-deployable budget question. *Residual (non-blocking):* if a bank later
> demands the audit layer in a separate locked-down workspace (a real governance ask), that's a
> Delta-Sharing split we treat as a reversible later move — the fork doesn't preclude it.

> **Decision 3 — Where the "register KYC" job lives. — Dissolved by Decision 1.**
> Folded in, the ledger's Lakebase database is now part of the AFC bundle, so the register job lives in the
> AFC deploy like every other job — **no rule-bend, no cross-deployable step.** The one real mechanic
> survives (see §8.3): `registered_use_cases` is Lakebase **Postgres**, so the job registers via a psycopg
> upsert as the ledger app SP (the existing `lakebase_grant.py` pattern), not a `spark.sql` INSERT.

Only **Decision 1 needed your call, and it's made (fold in).** The rest is execution: bring the ledger in as
`modules/agent_ledger/`, register KYC via an in-bundle job, add the case label + decision-fact labels,
resolve the audit-model ownership (§8.6), deploy, and verify the four pillars over real KYC cases.

---

# PART 2 — Build spec (the detail)

*Build-detail; not needed to approve. Full rigor from here.*

## 6. Current state (precisely what exists)

**Suite emits (TRACE — built):**
- `libs/agent_framework/mlflow_tracing.py::setup_mlflow_tracing()` calls
  `mlflow.langchain.autolog(run_tracer_inline=True)` and
  `mlflow.set_experiment(experiment_name=$KYC_MLFLOW_EXPERIMENT, trace_location=UnityCatalog(catalog=$KYC_TRACE_CATALOG|$CATALOG, schema=$KYC_TRACE_SCHEMA, table_prefix=$KYC_TRACE_TABLE_PREFIX))`.
- `modules/kyc/resources/kyc_app.yml` sets, per target: `KYC_MLFLOW_EXPERIMENT=/Shared/afc-kyc-traces-${var.catalog}`,
  `KYC_TRACE_SCHEMA=audit`, `KYC_TRACE_TABLE_PREFIX=kyc`. `KYC_TRACE_CATALOG` unset → falls back to `CATALOG=${var.catalog}`.
- Net effect: MLflow 3 creates `${catalog}.audit.kyc_otel_spans` (+ `kyc_otel_annotations|logs|metrics`, and
  `kyc_trace_metadata` under the same prefix). The tracing helper carries the SDK BytesIO patch,
  GraphInterrupt suppression, the 3.11.1 `Span.to_otel_proto` str-coerce fix, and
  `_install_uc_export_trace_diagnostics()` (promotes UC-export failures to ERROR — fail-loud).
- Warehouse for the UC exporter comes from `agent_framework.warehouses.get_configured_warehouse_id()`
  (resolves `DATABRICKS_WAREHOUSE_NAME`), set on `MLFLOW_TRACING_SQL_WAREHOUSE_ID`.

**Suite declares (data model — partly wrong, to fix):**
- `data_model/contracts/05_audit.yaml` (schema `audit`, `writer: agent_ledger`): `agent_traces`,
  `decision_summaries`, `compliance_checks`, `override_records`. Header carries the explicit open
  question: *"align agent_traces shape with the existing Agent Ledger extraction tables (agent_summary,
  agent_steps, clean_spans) BEFORE DDL freeze."* Generated into `data_model/ddl/05_audit.py`, seeded empty
  by `internal/synthetic_data/domains/05_audit.py`. `compliance_checks` / `override_records` currently list
  `readers: [reporting, investigations]`.

**Suite consumes (SURFACE — NOT built in-suite):**
- Grep confirms **no** `routers/agent_decisions.py`, no `agentDecisions` UI, and no reader of
  `agent_summary/agent_steps/clean_spans` anywhere in `afc_suite`. Those exist only in the
  *customer_onboarding* accelerator (a different repo). **In the AFC suite, SURFACE is the Agent Ledger's
  own app** — we do not (and per the topology decision, should not) reimplement the decision-graph consumer.

**Ledger provides (built, separate repo `agent_ledger`):**
- Input: `notebooks/extract_agent_steps.py:153` `spark.table(uc["source_table"])` — **read-only** on the
  source; JSON-encodes the struct columns. Session stitching (`:170-208`):
  `session_id = COALESCE(trace_metadata['mlflow.trace.session'], trace_id)` by reading the sibling
  `<prefix>_trace_metadata` table, **guarded by `spark.catalog.tableExists`** (`:175`) with a **silent
  fallback to `session_id = trace_id`** if the table is absent (`:208`) — a fail-open in the ledger we
  cannot patch. VARIANT-vs-MAP branch at `:181-187` keys on `dict(meta_df.dtypes)['trace_metadata']`
  starting with `'variant'`.
- Output: writes only to its **own** schema `${catalog}.agent_ledger`: `clean_spans`, `combined_spans`,
  `agent_steps`, `agent_summary`, `agent_decisions`, plus Lakebase-synced copies, a Vector Search index on
  `agent_summary`, a `search_traces` UC function, and a Genie space. `agent_ledger` is a **6th schema in
  the shared catalog** that the suite's data-model contract system does **not** and **should not** declare
  (the ledger owns it).
- `agent_decisions` promotion (`:1355-1442`, no LLM): filters raw spans on `decision.actor IS NOT NULL`
  (`:1401`), reads dedicated marker spans named `agent_decision` / `human_review_decision`, promotes six
  keys verbatim (`:1380-1383`): `decision.session, decision.actor, decision.event_seq, decision.outcome,
  decision.confidence, decision.supersedes`; every other `decision.*` key flows generically into an open
  `attributes` map (`:1387-1392`). Override convention (`:1360-1365`): `decision.actor=human, event_seq=2,
  supersedes=1`. Idempotent MERGE on `(session_id, event_seq)`.
- `registered_use_cases` (`setup.py:594-610`): **Lakebase Postgres** table, `SERIAL` PK, `name TEXT NOT
  NULL UNIQUE`, seeded with **no rows** ("register use cases in the app"); INSERT/UPDATE/DELETE + sequence
  granted **only to the ledger app SP** (`:608-609`); exposed as a UC foreign table that is **SELECT-only**
  on the read path (`extract:79-83`).
- Completion status is decided by `ai_classify` (`:1494-1569`); the notebook's own example (`:1511-1517`)
  classifies a mid-flow KYC onboarding awaiting jurisdiction/ownership as **IN_PROGRESS**.
- Deploys as its own DAB (`agent_ledger/databricks.yml`): `database_instances.agent_ledger_db`,
  `apps.agent-ledger-app`, `sql_warehouses.agent_ledger_warehouse` (**cluster_size Large**, `:47-50`),
  `jobs.setup`, `jobs.extract_agent_steps` (cron `0 */15`, PAUSED). `var.catalog` defaults to
  `michael_uryukin`.
- Extraction imports **no MLflow** (Spark SQL + `ai_query` only); `pyproject.toml` has no MLflow pin.

## 7. Target state (the four pillars over KYC)

| Pillar | Ledger provides | Suite adds | Built? |
|---|---|---|---|
| **TRACE** | Reads `kyc_otel_spans`; incremental extraction. | Already emitting; add session tag (§9.B); hold deploy precondition (§8.7). | ✅ emit; ➕ session tag |
| **EXPLAIN** | `ai_query` → `agent_summary` (300+ word narrative), `agent_steps` (per-step reasoning). | Register + run. | ✅ ledger |
| **CONTROL** | — (not the ledger's job). | Suite writes `compliance_checks` + `override_records`; Prompt Registry for policy (GOV-007). | ➕ suite |
| **SURFACE** | Trace Inspector, Genie, Vector Search, `agent_decisions` graph. | Grant read + register; stamp `decision.*` marker attrs for the graph (§9.C — **net-new**). | ✅ ledger; ➕ marker attrs |

## 8. Integration design — every design question resolved

### 8.1 Deployment topology — **fold in as `modules/agent_ledger/`, one AFC bundle** (Decision 1 = fold-in)
- **The Agent Ledger is forked into this repo as a first-class base module** — `modules/agent_ledger/`, a
  peer to `modules/risk_engine/`, shipped as part of the AFC bundle. NOT a separate deployable, NOT nested
  under kyc (it's use-case-agnostic, a layer over all modules). Its pieces map to the module layout:
  React UI → `modules/agent_ledger/app/`, extraction notebooks → `notebooks/`, its jobs + Lakebase instance
  → `resources/`. The upstream repo (`~/projects/agent_ledger`) is the fork source; we own it after.
- **Same workspace, same catalog** (Decision 2 confirmed): everything runs under the suite's per-target
  `${var.catalog}` — the ledger reads `${catalog}.audit.kyc_otel_spans` directly. No Delta Sharing, no
  cross-bundle catalog pin (it was only needed when the ledger was a separate bundle with its own
  `var.catalog=michael_uryukin` default — folded in, there's one `catalog` var).
- **Merge concerns to handle at fork time** (the real fold-in work, scoped in §9): the ledger has its OWN
  `databricks.yml`, `pyproject.toml`, and DABs resources — these must be **merged into the AFC bundle**
  (its jobs/app/lakebase become AFC-bundle resources under the co-located `modules/*/resources/*.yml`
  include), not left as a second bundle. Its Python packaging joins the wheel scheme (`afc-agent-ledger`
  wheel, like `afc-risk-engine`) if its notebooks import shared code; its React UI is a second Databricks
  App in the bundle (alongside the KYC intake app + the ERD app).
- **Residual later move (non-blocking):** a bank wanting the audit layer in a separate locked-down
  workspace is a Delta-Sharing split — reversible, not day one; folding in doesn't preclude it.

### 8.2 Trace-contract alignment — **matches; one config assertion, no rework**
See §11. `audit.kyc_otel_spans` + `kyc_trace_metadata` are exactly the ledger's expected input, including
the VARIANT `trace_metadata` path it explicitly supports for our lineage. Minimal suite-side action: keep
`KYC_TRACE_TABLE_PREFIX=kyc`. If a mismatch ever arose, the fix is the env var / `trace_location` prefix in
`kyc_app.yml` + `mlflow_tracing.py` (root cause, suite side) — never a change inside the ledger.

### 8.3 Use-case registration — **via a DAB job writing Lakebase Postgres, not the UI** (no ad-hoc)
The ledger's default registration is UI-driven and writes a Lakebase `registered_use_cases` row — not
reproducible across a fresh bank deploy. Make it a job (home = `modules/agent_ledger/resources/` in the AFC
bundle, per Decision 1 fold-in — no cross-deployable concern):
- **Write mechanism (the load-bearing detail):** `registered_use_cases` is Lakebase **Postgres**, not a
  Delta table — its UC foreign-table face is SELECT-only. So the job must open a **psycopg connection with
  Databricks credential-generation as the ledger app SP** (the exact pattern already in
  `afc_suite/modules/kyc/notebooks/lakebase_grant.py`) and run
  `INSERT ... ON CONFLICT (name) DO UPDATE` — **not** a `spark.sql` INSERT against the UC foreign table.
  The `UNIQUE(name)` constraint makes the upsert clean and idempotent.
- Row: `name="AFC KYC Onboarding"`, `source_catalog=${var.catalog}`, `source_schema=audit`,
  `source_table=kyc_otel_spans`, verbosity + prompt guide (KYC terms: CDD, PEP, UBO, sanctions, segment
  lanes). Fail-loud if the ledger's Lakebase instance/table is unreachable.
- **Grant note:** INSERT/UPDATE on `registered_use_cases` is granted only to the ledger app SP today. The
  job therefore runs as (or is granted by) that SP; if a distinct registration principal is wanted, extend
  the ledger `setup.py` grants — now a `modules/agent_ledger/` change, tracked with the job.
- Then unpause / trigger `extract_agent_steps` (now an AFC-bundle job under `modules/agent_ledger/`).

### 8.4 The four §12 capabilities — map to owner
- **TRACE (GOV-001/002):** suite emits, incl. token/duration attributes on spans. Ledger's `agent_summary`
  aggregates `total_*_tokens`, `total_duration_ms` — but **no EUR cost column.** **Cost-per-case (GOV-002 /
  RPT-041) surviving home:** a **suite-owned reporting table** derives EUR = ledger token/duration totals ×
  the model's unit price, downstream. Naming this explicitly so dropping `agent_traces` (§9.A) doesn't
  orphan the metric — the ledger owns the raw totals, the suite's reporting layer owns the EUR figure.
- **EXPLAIN (GOV-003/004):** ledger `agent_summary.summary` + `agent_steps.reasoning`; verbosity tuned at
  registration. Ledger-owned.
- **CONTROL (GOV-005/006/007):** **suite-owned.** KYC has a `compliance_check` tool + the `audit`
  `compliance_checks` / `override_records` tables. Wire the gate to write a `compliance_checks` row
  (`check_result pass|block`, `policy_id` FK pinned, fail-closed) before account creation; write
  `override_records` on every human override with full attribution. GOV-007 (policy via MLflow Prompt
  Registry) is a suite change to the compliance node — follow-up, not blocking.
- **SURFACE (GOV-008/009/010/011):** ledger-owned. Suite adds nothing beyond granting read and stamping the
  `decision.*` marker attrs (§9.C) to populate the decision graph.

### 8.5 Multi-use-case future — **one central ledger, `use_case_name` filter**
Extraction unions all registered use cases and tags every row with `use_case_name`. To add screening /
investigations / SAR later:
1. Each module emits UC-backed OTEL traces the same way (reuse `mlflow_tracing.py` — generic in
   `libs/agent_framework`; each module sets its own `*_TRACE_TABLE_PREFIX`, e.g. `screening` →
   `audit.screening_otel_spans`).
2. Run the register job again with that module's name + source table.
3. No ledger code changes; UI/Genie/VS pick it up automatically.
Layout: **one shared `audit` schema, distinct per-module prefixes, one ledger schema `agent_ledger`** —
matches the CLAUDE.md "CENTRAL ledger shared across use cases" option (`use_case_name` filter).

### 8.6 Ownership boundary — who writes which table
| Table(s) | Writer | Readers | Kind |
|---|---|---|---|
| `audit.kyc_otel_spans` (+ metadata/annotations/logs/metrics) | MLflow exporter (the KYC app, TRACE) | Agent Ledger extraction | event, append-only |
| `agent_ledger.clean_spans / combined_spans / agent_steps / agent_summary / agent_decisions` | **Agent Ledger** (its own schema) | reporting, investigations, auditors (via ledger app / warehouse) | event/derived |
| `audit.compliance_checks`, `audit.override_records` | **suite** (KYC compliance node / review flow) | reporting, investigations | event, append-only |

No double-writing: the suite never writes the ledger's five tables; the ledger never writes — nor **reads**
— the suite's compliance tables (`agent_decisions` is promoted purely from `decision.*` span attrs on the
raw `_otel_spans`; the ledger has no dependency on `compliance_checks`/`override_records`). Handoff is
table-only. This resolves the `05_audit.yaml` open question.

### 8.7 Deploy precondition (trace-emission fragility) — **gate registration on it**
`docs/BACKLOG.md (MLflow item)` documents that a fresh deploy once drifted MLflow past the pinned 3.11.x line, the
UC trace table `audit.kyc_otel_spans` was never created, and spans **silently stopped** (`mlflow_tracing.py`
monkeypatches 3.11.x internals). A bank deploy *is* the fresh-deploy scenario, and `audit.kyc_otel_spans`
is the ledger's **only** input. **Precondition:** (a) pin the exact working MLflow build at the bank; (b)
do **not** run §9.C registration until §10 step 2 passes (`count(*) > 0` on `kyc_otel_spans` **and** no
UC-export ERROR in the app logs). §10's verification catches this fail-loud — which is why it's a
precondition to sequence around, not a blocker to the plan.

## 9. Concrete steps (suite side)

**A. Contract fix (`data_model/contracts/05_audit.yaml`) — do first, before DDL freeze.**
- Remove `agent_traces` and `decision_summaries` as suite-written tables (the ledger's `clean_spans` +
  `agent_summary` are these, under the ledger's names, in the ledger's schema — we read, not write).
- Keep `compliance_checks` and `override_records` as **suite-written** (`writer: agent_ledger` →
  `writer: kyc`). Their readers stay `[reporting, investigations]` (correct — the ledger is not a reader).
  In the same PR, **confirm no other contract or generated DDL still assumes `agent_ledger` writes these
  two**, and confirm `generate_ddl_erd_from_contracts.py`'s **rule-7 (machine-output vs human-disposition
  split) still passes** after the writer flip — it should: `override_records` carries
  `overridden_by`/`justification` (human disposition), `compliance_checks` carries `check_result pass|block`
  (machine result); they're already split.
- Do **not** add `agent_ledger` as a schema in the contract system — the ledger owns it (§6).
- Record rationale in `docs/decisions/2026-07-17-added-tables-vs-prd.md`.
- Regenerate: `python3 data_model/generate_ddl_erd_from_contracts.py`; review DDL/ERD; PR. **S.**

**B. Session tag for human-review continuity (`libs/agent_framework/mlflow_tracing.py` or the KYC graph).**
- Stamp `mlflow.trace.session = <session/customer key>` on both pre- and post-interrupt turns so the
  ledger's `COALESCE(session_tag, trace_id)` stitches a reviewed case into one `session_id`. Scoped
  tagging, not an autolog rewrite — compliant with "don't alter MLflow tracing." **S.**

**C. Decision-marker span attrs (KYC verdict + override nodes) — OPT-IN, NOT wired; no suite helper.**
> ⚙️ **STATUS: deferred by decision — the decision graph is off by default.** The ledger's readable
> output (TRACE / EXPLAIN summaries + steps / SURFACE inspector, Genie, search) needs NO marker — that
> is how the ledger runs over the customer_onboarding accelerator, which stamps none either. The marker
> only lights up ONE additional, optional table: `agent_decisions` (deterministic by-outcome / by-lane
> / override governance metrics + the decision *nodes* in the graph). Promoting these marker spans into
> `agent_decisions` is STANDARD Agent Ledger (the extract notebook reads `agent_decision` /
> `human_review_decision` span attrs verbatim — upstream, unchanged). What is NOT part of the suite: a
> bespoke stamping helper. An earlier `libs/agent_framework/decision_marker.py` was removed as a
> non-standard addition — the original ledger expects the *producing agent* to stamp the span itself,
> not a framework helper. To turn the decision graph ON, the producer stamps an `agent_decision` span
> at its finalize chokepoint directly (`ChatServiceHooks.finalize` in `modules/kyc/kyc/app/main.py`); no suite-side
> helper is shipped for it.

- KYC stamps **none** of these today (grep-confirmed; only `persist_batch.py` has a `decision_confidence`
  *column*, not a span attr). *If enabled:* on the finalize chokepoint, stamp an `agent_decision` span
  carrying **`decision.session`** (case key) and **`decision.actor`** (the filter key — spans without it
  are ignored), plus `decision.outcome`, `decision.confidence`, and `decision.event_seq`. On a human
  override, stamp a `human_review_decision` span with the override convention **`decision.actor=human,
  decision.event_seq=2, decision.supersedes=1`**. Any extra `decision.<dim>` (e.g. `decision.risk_rating`)
  flows generically into `agent_decisions.attributes` — no ledger change. Without `decision.actor` +
  `decision.session`, `agent_decisions` stays empty (EXPLAIN summary still works). **S (when enabled).**

**D. CONTROL wiring (suite) — GOV-005/006.** KYC compliance node writes `compliance_checks` (fail-closed,
`policy_id` pinned) pre-account-creation; review flow writes `override_records`. **M.** (GOV-007 Prompt
Registry: separate follow-up, **M**, not blocking.)

**E. Ledger module deploy + read grants.** The folded-in `modules/agent_ledger/` deploys with the AFC
bundle (one deploy, same workspace/catalog — no separate bundle, no catalog pin); run its `setup`; grant the
**ledger app SP** `USE CATALOG` + `USE SCHEMA` + **`SELECT` only** on the `audit` schema. **Do not grant
MODIFY** — the extractor is read-only on the source
(`extract:153`); MODIFY would make the ledger a second writer on the KYC exporter's single-writer
append-only trace tables (violates golden rules #2 single-writer and #5 append-only, and the AMLR Art 77
"cannot be quietly changed" requirement). The MODIFY-on-`kyc_otel_*` requirement in `setup.py:123/158` is
the **KYC exporter SP's** (it creates/writes the trace tables), not a downstream reader's — do not conflate
the two SPs. **Prefer a schema-level SELECT on `audit`** rather than per-table grants: trace tables are
created lazily on first export (`setup.py:112`), so a deploy-time per-table grant can fail before the table
exists. **S.**

**F. Fix stale docstring (`libs/agent_framework/mlflow_tracing.py:30`).** It reads
`"KYC_TRACE_TABLE_PREFIX — table prefix (e.g. kyc → audit.kyc_traces …)"`. The actual MLflow 3 UC output is
`kyc_otel_spans`, **not** `kyc_traces`. If someone registers `source_table=kyc_traces` off this docstring,
the ledger's metadata derivation (`:173`) and span read (`:153`) both break (silent fallback to `trace_id`,
no session stitching). Correct it to `kyc_otel_spans` in the §9 PR so the wrong name never propagates into a
registration row. **XS.**

## 10. Verification (fail-loud, end-to-end — not exit-code-0)
1. Drive a KYC walk-in (onboard) + one that hits human review (escalate) on dev.
2. **(Precondition gate, §8.7)** `SELECT count(*) FROM ${catalog}.audit.kyc_otel_spans WHERE date(...)=today`
   > 0; read `databricks apps logs afc-kyc-intake` for MLflow UC-export ERRORs (diagnostics promote them).
   **Do not proceed to step 3 until both pass.**
2b. Confirm the sibling metadata table **exists** and is VARIANT: `spark.catalog.tableExists(
    ${catalog}.audit.kyc_trace_metadata)` is true, and `dict(spark.table(...).dtypes)['trace_metadata']`
    starts with `'variant'` on a real dev export. If the table is absent, session-stitching silently falls
    back to `trace_id` (fail-open in the ledger, §6) and reviewed cases split — surface this loud now, not
    when a reviewer's case shows as two.
3. Trigger `extract_agent_steps` for "AFC KYC Onboarding"; confirm rows in
   `${catalog}.agent_ledger.agent_summary` / `agent_steps` / `agent_decisions`, each
   `use_case_name="AFC KYC Onboarding"`. **Status expectation:** a straight onboard should reach
   `COMPLETED`; an **escalated** case is expected to sit `IN_PROGRESS` until the human-review **resume**
   trace lands and stitches via `session_id`, then flip to `COMPLETED` on a later run — so verify
   `IN_PROGRESS → COMPLETED across the interrupt`, not `COMPLETED` on first extraction.
4. Confirm the reviewed case is **one** `session_id` (not two) — proves §9.B + step 2b.
5. Open the ledger Trace Inspector for that session (SURFACE); ask the Genie space one NL audit question;
   run `search_traces`. Confirm `agent_decisions` has the promoted `decision.outcome`/`confidence` and the
   override event (`actor=human, event_seq=2, supersedes=1`) — proves §9.C.
6. Confirm `audit.compliance_checks` has a pass/block row with a pinned `policy_id` for the onboard case
   (CONTROL). No `SELECT *` on any read path.

## 11. Trace-contract alignment check (the exact comparison)

| Ledger expects (input) | Suite produces | Verdict |
|---|---|---|
| Table `<prefix>_otel_spans` | `audit.kyc_otel_spans` (prefix=`kyc`, schema=`audit`) | ✅ match — set `source_table=kyc_otel_spans` at registration |
| Columns `trace_id, span_id, parent_span_id, name, kind, start/end_time_unix_nano, attributes, events, links, status, resource, instrumentation_scope` | Standard MLflow 3 UC OTEL span schema (this exporter) | ✅ match (ledger `to_json`s the struct cols) |
| Sibling `<prefix>_trace_metadata` with `mlflow.trace.session` (VARIANT) | `audit.kyc_trace_metadata` | ⚠️ **verify existence + VARIANT.** The ledger README lists only `_otel_spans/_otel_annotations/_otel_logs/_otel_metrics` as created tables — **not** `_trace_metadata`. Extraction guards with `tableExists` (`:175`) and **silently falls back** to `session_id = trace_id` (`:208`) if absent. §9.B session-stitching depends on this table (a) being created by MLflow 3 UC tracing **and** (b) carrying the session tag. Confirm both (§10 step 2b). Session **tag** must be stamped — §9.B. |
| Marker spans `agent_decision` / `human_review_decision` with `decision.*` attrs (for `agent_decisions`) | KYC stamps **none** today (grep-confirmed) | ➕ **net-new** — §9.C. Required attrs to light up `agent_decisions`: **`decision.actor`** (the filter, `:1401`) + **`decision.session`** (the case key). Promoted to typed columns: `decision.outcome`, `decision.confidence`, `decision.event_seq`, `decision.supersedes`; all other `decision.*` → open `attributes` map. Override convention: `decision.actor=human, event_seq=2, supersedes=1`. |

**Suite-side actions that fall out:** stamp the session tag (§9.B), stamp the `decision.*` marker attrs
(§9.C — new suite work, not a check), fix the stale docstring (§9.F). All additive / root-cause, suite
side, no ledger patch.

## 12. MLflow version coupling (the pin) — assessed

- Suite pins `mlflow[databricks]>=3.11.0,<3.12` (`libs/pyproject.toml` and `modules/kyc/requirements.txt`)
  because `mlflow_tracing.py` patches 3.11.x internals (`Span.to_otel_proto`, `MlflowLangchainTracer`,
  `_BaseClient._perform`).
- **Ledger side: no coupling.** Extraction imports no MLflow — Spark SQL + `ai_query` in its own process;
  its `pyproject.toml` has no MLflow pin. No collision.
- **Suite side: the pin is a live fragility, not a background fact.** Per §8.7 / `ideas.md:19`, a fresh
  deploy that drifts past 3.11.x silently stops trace emission — and the ledger then has nothing to
  extract. The pin stays; do **not** upgrade MLflow "for the ledger" (zero ledger benefit, breaks the
  suite's tracing). Pin the exact working build at the bank and gate registration on §10 step 2. State this
  in the PR so nobody regresses it.

## 13. Effort, dependencies, sequencing

| Step | Effort | Depends on |
|---|---|---|
| §9.A contract fix + regen | S | — (do first, before DDL freeze) |
| §9.B session tag | S | KYC graph |
| §9.C `decision.*` marker attrs (net-new, for `agent_decisions`) | S | KYC verdict/override nodes |
| §9.F docstring fix | XS | — (fold into §9.A/§9.B PR) |
| §9.C registration job | S–M | ledger deployed (§9.E) |
| §9.E ledger deploy + SELECT grants | S | Decisions 1, 2, 3 |
| §9.D CONTROL wiring | M | contract fix |
| GOV-007 Prompt Registry | M | follow-up, non-blocking |

**Sequence:** Decisions 1/2/3 → §9.A (+ §9.F) contract, before freeze → §9.E (deploy ledger, SELECT
grants) → **§8.7 precondition gate (§10 steps 2 & 2b)** → §9.B/§9.C (tags) → register (§9.C job) → §10
(verify) → §9.D (CONTROL) → GOV-007.
**Critical path to a working KYC ledger:** Decisions → 9.A → 9.E → §8.7 gate → register → verify. All
others parallelisable.

## 14. Uncertainties / design forks (options + pick)

1. **Registration job home** — **RESOLVED by Decision 1 (fold-in):** the job lives in
   `modules/agent_ledger/resources/` in the AFC bundle, parameterised by `source_catalog/schema/table`. No
   rule-bend, no cross-deployable step — it's an AFC job like any other. (The only surviving mechanic: it
   upserts Lakebase Postgres via psycopg as the ledger app SP, §8.3.)
2. **`agent_decisions` population** — do we want the deterministic decision-event table for KYC now?
   *Pick: yes, cheap* — §9.C is a committed **S** (net-new, not a verification). If deferred, EXPLAIN still
   works; only the by-outcome/override metrics table is empty.
3. **Audit-workspace segregation** — **RESOLVED by Decision 2 (same workspace):** the ledger module runs in
   the AFC workspace/catalog. A separate locked-down governance workspace stays a reversible later move
   (Delta Sharing) if a bank's audit function requires physical separation — not day one.
4. **Fork upkeep (new, from Decision 1)** — owning the fork means we inherit divergence from upstream
   `~/projects/agent_ledger`. *Pick: accept it* — one installable AFC artifact is worth it; snapshot the
   fork point + track notable upstream changes if the projects stay related.
4. **`compliance_checks` writer generality** — `writer: kyc` now vs a shared audit writer. *Pick: kyc now*;
   generalise to per-module (or a `source_module` column) when the second module writes compliance rows — a
   contract edit at that time.
5. **Ledger model endpoint** — dev config points at `databricks-claude-opus-4-6`; the bank target should
   pin an available, cost-appropriate endpoint. *Pick:* set per bank target at deploy. Note the recurring
   ledger spend is **two** items owned by the platform budget (Decision 2): the 15-min `ai_query` job **and**
   the dedicated Large SQL warehouse it ships with.

## 15. PRD compliance status — what remains for GOV-001..011 alignment

Where the folded-in ledger stands against the PRD §12 governance requirements (KYC use case). "Built" =
works today over KYC once the ledger is deployed + registered; "Remaining" = still to build.

| Req | What it demands | Status | What's left |
|---|---|---|---|
| GOV-001 | TRACE: auto-capture every tool/LLM/human action as OTEL spans, zero instrumentation | **Built** | KYC app already emits `audit.kyc_otel_spans` via MLflow; ledger reads it. Nothing. |
| GOV-002 | TRACE: token + compute cost per span → cost-per-case | **Partial** | Ledger `agent_summary` has token/duration totals; **no EUR column.** Remaining: a suite reporting table deriving EUR = totals × model unit price (§8.4). |
| GOV-003 | EXPLAIN: 300+ word decision narrative per case | **Built** | Ledger `agent_summary.summary`; verbosity tuned at registration. Nothing (needs registration job run). |
| GOV-004 | EXPLAIN: per-step reasoning, role-accessible | **Built** | Ledger `agent_steps.reasoning`. Nothing. |
| GOV-005 | CONTROL: compliance-checker guardrail before account creation / case approval / SAR / output | **NOT built** | `audit.compliance_checks` table is contracted but **no code writes it.** Remaining: wire the KYC `compliance_check` tool to persist a pass/block row with pinned `policy_id`, fail-closed, at the finalize gate (§9.D, M). |
| GOV-006 | CONTROL: override capture with full attribution | **NOT built** | `audit.override_records` contracted, **no writer.** Remaining: capture a row on every human override in the review flow (who/when/why, FK to the check) (§9.D). |
| GOV-007 | CONTROL: policy via MLflow Prompt Registry, instant propagation, no code change | **NOT built** | Remaining: move the compliance policy/prompt into MLflow Prompt Registry + pin the version on each `compliance_checks` row (M, follow-up, non-blocking). |
| GOV-008 | SURFACE: Trace Inspector React app, decision DAG, node inspection | **Built** | Ledger's React UI (`modules/agent_ledger/app/`). Nothing beyond deploy. |
| GOV-009 | SURFACE: Genie Space over the decision tables | **Built (ledger)** | Ledger ships it; needs deploy + the Genie space pointed at `agent_ledger.*`. |
| GOV-010 | SURFACE: Vector Search over historical traces (P1) | **Built (ledger)** | Ledger feature; enable at deploy. |
| GOV-011 | Decision tables synced to Lakebase for sub-second query | **Built (ledger)** | Ledger's Lakebase sync; comes with the module deploy. |
| — | `agent_decisions` deterministic by-outcome/by-lane/override metrics | **NOT built (optional)** | Needs the producer to stamp `agent_decision` / `human_review_decision` marker spans at finalize (§9.C). Not required for TRACE/EXPLAIN/SURFACE. |

**Summary of remaining work for full PRD alignment:** the four TRACE/EXPLAIN/SURFACE pillars are essentially
**deploy-and-register** (the ledger already implements them; the suite just emits traces + runs the register
job). The genuine unbuilt suite-side work is the **CONTROL pillar** — GOV-005 (`compliance_checks` writer),
GOV-006 (`override_records` writer), GOV-007 (Prompt Registry policy) — plus GOV-002's **EUR cost-per-case**
derivation and the optional `agent_decisions` decision-graph markers. None block the ledger from being useful
over KYC; they are what takes it from "audit trail live" to "CONTROL-pillar complete."