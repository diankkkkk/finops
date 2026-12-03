# Claims Call Centre — Real-Time Voice Analytics Demo

Agentic next-best-action for a home-insurance claims call centre, built entirely on
Databricks. A live operator console surfaces Customer 360, real-time sentiment, and
cited next-best-action cards as a call plays; the same data feeds Genie and a Lakeview
dashboard. **All data is synthetic and the insurer ("Northbrook Insurance") is fictional.**

> **Reusing this repo?** It is fully parameterised — nothing is tied to the original
> workspace. Copy `.env.example` to `.env`, fill in your values, and follow
> **[DEPLOY.md](DEPLOY.md)**. To rebrand it for a customer (logo, company name, scenarios)
> see **[Rebranding](#rebranding-logos--company-name)** below.
>
> **Presenting it?** Read **[the story](docs/NARRATIVE.md)** for the end-to-end narrative,
> and **[BUSINESS_VALUE.md](BUSINESS_VALUE.md)** / **[SCRIPT.md](SCRIPT.md)** for the value
> framing and demo walkthrough.

---

## The story in one line

A customer calls. Before the handler speaks, the console shows who they are and what's
happened before. As the customer talks, specialist agents enrich each utterance; an NBA
orchestrator ranks candidate actions, applies guardrails, and surfaces a card with its
source clause and confidence. The same stream lands in Delta, so the supervisor can ask
Genie about it seconds later. **One platform, two latencies.**

## What gets deployed

| Layer | Resource |
|---|---|
| **Front end** | Databricks App `callcentre-console` |
| **Serving (OLTP)** | Lakebase `callcentre-lakebase`, schema `callcentre` (optional) |
| **Data + analytics** | `<your-catalog>.cc_{bronze,silver,gold,rag}` (prefix from `DB_SCHEMA_PREFIX`) |
| **Retrieval** | Vector Search endpoint `callcentre-vs`, 2 indexes (79 clauses, 8 products) |
| **Models** | `databricks-claude-haiku-4-5` (per-utterance), `databricks-claude-sonnet-5` (NBA + Q&A), `databricks-gte-large-en` (embeddings) |
| **Dashboard** | Lakeview dashboard built by `scripts/08` / `scripts/09` |
| **Genie** | Genie space over the Gold analytics views |

## Architecture

> **Two pipelines, deliberately.** `scripts/03_run_pipeline.py` is a **batch** loop —
> reliable, what the console reads from, and what the demo runs on.
> `streaming/utterance_stream.py` is a **genuine Structured Streaming** pipeline
> (`readStream` → `foreachBatch` → Delta) running the same agents and guardrails on a
> serverless job. **Real-Time Mode is not used** — it requires classic compute, which
> this workspace will not provision (see "Streaming" below).

```
scripted call (4 Home-insurance scenarios, 243 utterances)
        │
        ▼  utterance at a time (Python loop, not a stream)
┌───────────────────────────────────────────────┐
│ SPECIALIST AGENTS                              │
│  intent + question detection   (Haiku)         │
│  CSAT / escalation risk        (Haiku)         │
│  risk: fraud + vulnerability   (Haiku)         │
│  coverage & entitlement        (Sonnet + RAG)  │
│  propensity                    (rules + C360)  │
└───────────────────┬───────────────────────────┘
                    ▼  candidate actions + scores
┌───────────────────────────────────────────────┐
│ NBA DECISION ENGINE  (rules-based)             │
│  rank = confidence × type weight               │
│  6 guardrails: confidence · compliance ·       │
│    vulnerability(WARN) · context · fatigue ·   │
│    channel fit                                 │
│  emits reasoning trace                         │
└──────┬──────────────────────────┬─────────────┘
       ▼ live                     ▼ async
  LAKEBASE (Postgres)        DELTA bronze→silver→gold
       ▼ <1-2s                    ▼
  DATABRICKS APP             Genie + Lakeview
  (NBA cards, C360,          (supervisor,
   ask-the-assistant)         compliance, CX)
```

## The four scenarios and what each proves

| # | Call | Result | Proves |
|---|---|---|---|
| 1 | Rachel — escape of water, SLA breach | 5 resolution cards, **0 product** | Context guardrail: no pitching during a service failure |
| 2 | Alan — storm damage + cover enquiry | Home Emergency **0.95** | Propensity grounded in a 2024 boiler call the handler never saw |
| 3 | Karen — settlement chase + hardship | 1 **warned** product card | Vulnerability advisory; operator decides; decision logged |
| 4 | Vincent — suspicious high-value theft | 4 fraud signals → referral | Clustering to `FRD 3.1`; internal only, customer can't tell |

**Scenarios 3 and 4 are the discrimination test.** Karen discloses job loss → `vuln=3,
fraud=0`. Vincent pressures for money without disclosing anything → `vuln=0, fraud=4`.
Hardship and fraud pressure look similar in text and must not be confused.

## Quick start

**Full step-by-step (auth, resources, app, dashboards) is in [DEPLOY.md](DEPLOY.md).**
The short version:

```bash
# 0. authenticate the CLI and configure your workspace
databricks auth login --profile <your-profile>
cp .env.example .env      # then edit .env with your catalog / warehouse / host / user

# 1. regenerate synthetic data (optional -- outputs are committed)
python3 scripts/generate_synthetic_data.py

# 2. deploy in order (scripts read config from .env)
python3 scripts/01_deploy_data.py         # schemas, tables, data
python3 scripts/02_deploy_rag.py          # clause corpus + Vector Search
python3 scripts/03_run_pipeline.py --fast # agents + NBA over all 4 calls
python3 scripts/04_deploy_analytics.py    # Gold views + Genie
python3 scripts/07_ai_functions_demo.py   # ai_* SQL functions showcase
python3 scripts/10_ai_transcribe.py       # ai_transcribe: call audio -> transcript (SQL)
python3 scripts/09_persona_dashboard.py   # Lakeview dashboard (Overview/Compliance/Manager)
python3 scripts/05b_lakebase_direct.py    # Lakebase serving layer (optional)

# 3. deploy the app via the Databricks Asset Bundle (recommended)
databricks bundle deploy -t dev \
  --var="catalog=<catalog>,warehouse_id=<warehouse-id>,dash_id=<dashboard-id>"
# (or deploy manually: cp app/app.yaml.example app/app.yaml, then `databricks apps deploy` — see DEPLOY.md)
```

**Reproducibility:** this repo is a **Databricks Asset Bundle** (`databricks.yml`) — every
workspace-specific value is a bundle variable, dependencies are pinned, setup scripts are
idempotent, and nothing is hardcoded. See [SETUP.md](SETUP.md), [TECHNICAL_OVERVIEW.md](TECHNICAL_OVERVIEW.md),
and [BUSINESS_VALUE.md](BUSINESS_VALUE.md).

## Demo script (5 minutes)

1. **Scenario 3.** Press Start. C360 populates before a word is spoken — policies, the
   break-in claim, six prior interactions. *"It already knows her."*
2. Let it run. Karen mentions job loss → **vulnerability flag** appears in the transcript
   header. The risk card tells the handler what to do (`VUL 3.1`).
3. She asks about her renewal. A product card appears **with an amber advisory**. Click
   **Why?** → the reasoning trace: candidates, scores, guardrails fired.
4. Click **Dismiss**. *"AI advised, the human decided, and both are logged."*
5. **Supervisor view** → guardrail audit shows `vulnerability_warning` fired once, then
   dismissed. That row is the Consumer Duty evidence.
6. **Scenario 2** for contrast: no flags, Home Emergency at 0.95 because of a boiler
   failure two years ago. Same engine, opposite behaviour.
7. **Ask the assistant:** *"is trace and access covered and what is the limit?"* → cites
   `EOW 2.4`, £10,000 for Premier, in ~4s.

## Measured results

Full run over all 4 calls (after card tuning): **243 utterances, 18 cards, 1 warned.**

| Call | Utterances | Questions | Cards | Warned | vuln | fraud |
|---|---|---|---|---|---|---|
| CALL-001 Rachel | 55 | 9 | 5 | 0 | 0 | 0 |
| CALL-002 Alan | 53 | 6 | 4 | 0 | 0 | 0 |
| CALL-003 Karen | 59 | 7 | 5 | **1** | **3** | 0 |
| CALL-004 Vincent | 76 | 7 | 4 | 0 | 0 | **4** |
| **All** | **243** | **29** | **18** | **1** | 3 | 4 |

**Latency — the honest answer to PDR risk R7.** Read the two figures carefully, because
they measure different things:

| Measure | Value | Basis |
|---|---|---|
| Mean across **all** utterances | 573 ms | 243 turns — diluted by turns that do no agent work |
| Mean across turns that **actually decide** | **5163 ms** | 27 turns that produced candidates (max 7027) |

**The second number is the real one.** When the NBA engine does work — coverage agent
(Sonnet + retrieval) plus propensity plus ranking — it takes **~5.2s on average, up to 7.0s**, well
over the 2s aspiration. The cause is that agents run **sequentially**. Parallelising them
is the single highest-value optimisation and is **not implemented**. Quoting the 573 ms
average without this context would be misleading.

**Genie** (verified): *"How many product suggestions were shown with a vulnerability
warning?"* → *"**1** product suggestion was shown with a vulnerability warning"*, with
valid SQL over `v_suggestion_effectiveness`.

**Lakebase reads:** ~110 ms per query from this laptop to us-east-2, essentially all
network round-trip rather than query time. An in-region App sees materially less; treat
these as an upper bound.

**Guardrail firings:** dominated by `confidence_threshold` and `channel_fit` (the volume
controls doing their job), plus `context` suppressing pitches during scenario 1's service
failure, and `vulnerability_warning` once on scenario 3.

## Card volume tuning

The first build surfaced **40 cards across 4 calls** — too noisy to read. Reviewing what
the low-confidence cards actually said showed why: below ~0.65 the model was hedging
(*"that's not something I can answer here"*, *"that's a bigger question"*) or offering
sympathy with no citable fact. A handler doesn't need a card to be sympathetic — they need
one when there's a fact to convey. Cards at 0.75+ carried real clause content.

**Result: 40 → 18 cards** (4–5 per call), every one citing a clause.

| Knob | Was | Now | Why |
|---|---|---|---|
| `CONFIDENCE_FLOOR` (resolution) | 0.45 | **0.70** | Drops hedges and empathy filler |
| `PRODUCT_FLOOR` (product) | — | **0.55** | Products score on *propensity*, a different and lower-topping scale — see the trap below |
| `max_actions` per decision | 2 | **1** | One card per turn |
| `CARDS_PER_CALL_BUDGET` | — | **5** | Caps a long call; **risk prompts exempt** so vulnerability/fraud always reaches the handler |
| `COVERAGE_COOLDOWN_TURNS` | — | **3** | Consecutive turns on one topic were yielding near-duplicates |
| `VISIBLE_CARDS` (UI) | all | **4** | Older actioned cards leave the panel, stay in the audit trail |

Escalating sentiment alone no longer triggers the coverage agent — that was the source of
the sympathy cards. It still drives the risk agent and the sentiment meter.

### The trap this caused — read before tuning further

Setting a single floor of 0.70 for everything **silently killed the vulnerability warning.**
Karen's best product scores 0.65 propensity, so her product card was blocked; with no
product card, the advisory had nothing to attach to. The demo still ran, nothing errored,
and the card count looked *better* — the most important compliance moment had simply gone.

Resolution confidence and product propensity are different scales. Don't merge the two
floors back into one constant.

**After any tuning change, run the health check:**

```bash
python3 scripts/03_run_pipeline.py --fast && python3 scripts/check_demo_health.py
```

It asserts what each scenario must do — scenario 3 has a warned card, scenario 2 has a
product, scenario 1 has *none*, scenario 4 has fraud signals and no vulnerability false
positive, every card cites a source. Exit 0 = safe to demo.

## Repository

```
docs/
  PDR-realtime-voice-analytics.md          v0.5 -- phased spec, ~35 user stories
  call-scripts/                            4 scripts + fact blocks
  prompts/                                 script-generation prompt
  diagrams/                                agentic NBA + platform architecture (.drawio)
data/
  scenarios.json                           customers, policies, claims, history
  product_catalog.json                     8 add-ons with eligibility rules
  policy_wordings/                         RAG corpus -- escape of water, storm, theft
  claims_playbooks/                        RAG corpus -- vulnerability, fraud
  generated/                               transcripts, C360, eligibility, TTS manifest
  audio/                                   drop rendered call clips here for ai_transcribe
scripts/
  db.py                                    config hub (.env autoload) + CLI/SQL helpers
  agents.py                                5 specialist agents + NBA engine + guardrails
  generate_synthetic_data.py               data generator + validation
  01..05b_*.py                             deployment steps
  07_ai_functions_demo.py                  ai_* SQL functions showcase
  10_ai_transcribe.py                      ai_transcribe: call audio -> transcript (SQL)
  08 / 09_*_dashboard.py                   Lakeview dashboards
  lib/lakeview_builder.py                  vendored dashboard builder (self-contained)
app/
  app.yaml.example                         app config template — copy to app.yaml (git-ignored) and fill in
  main.py                                  FastAPI backend
  static/                                  console UI (index.html, app.js, style.css)
databricks.yml                             Databricks Asset Bundle (app resource + variables + targets)
.env.example                               copy to .env and fill in your workspace values
SETUP.md · DEPLOY.md                       setup (bundle + scripts) · full deployment walk-through
BUSINESS_VALUE.md · TECHNICAL_OVERVIEW.md  enablement docs (value story · architecture)
SCRIPT.md · DEMO-RUNBOOK.md                demo walkthrough · operator runbook
LICENSE                                    internal Databricks FE demo asset; synthetic data
```

## Rebranding (logos & company name)

Everything customer-facing is fictional ("Northbrook Insurance") and easy to swap:

| To change | Where |
|---|---|
| **Company name / logo** | `app/static/index.html` — the `.brand` block (`NB` logo tile, `brand-name`, `brand-sub`). Drop in an `<img>` for a real logo. |
| **Colours / theme** | `app/static/style.css` — CSS variables at the top (`--accent`, `--bg-*`, etc.) and the dashboard `PALETTE` in `scripts/08`/`09`. |
| **Scenarios & customers** | `data/scenarios.json` (customers, policies, claims, history) and `data/generated/*` — rerun `scripts/generate_synthetic_data.py` after editing. |
| **Products offered** | `data/product_catalog.json` (8 add-ons + eligibility rules). |
| **Policy wording / playbooks** | `data/policy_wordings/`, `data/claims_playbooks/` — the RAG corpus. Rerun `scripts/02_deploy_rag.py`. |
| **Call scripts** | `docs/call-scripts/` — narration for TTS/recording. |

After editing data, rerun the pipeline and health check:
`python3 scripts/03_run_pipeline.py --fast && python3 scripts/check_demo_health.py`.

## Streaming

### What was tested about Real-Time Mode

| Attempt | Result |
|---|---|
| Classic cluster (RTM prerequisite) | **Failed** — create API hangs, no cluster appears, with and without a policy |
| Serverless declarative pipeline | Created successfully |
| `CREATE STREAMING TABLE ... FROM STREAM` | Worked — streamed all 243 bronze rows |
| `foreachBatch` on serverless with `processingTime` trigger | **Failed** — `[INFINITE_STREAMING_TRIGGER_NOT_SUPPORTED]`: continuous triggers are not allowed on this cluster type. Only `availableNow` / `once`. |

Three Spark Connect / serverless constraints hit while building this, all real and all
worth knowing before promising a streaming demo elsewhere:

1. **`spark.conf.get("custom.key", default)` raises `CONFIG_NOT_AVAILABLE`** on serverless
   even when a default is given. Use environment variables.
2. **`foreachBatch` cannot close over the outer Spark session** —
   `STREAMING_CONNECT_SERIALIZATION_ERROR`. Use `batch_df.sparkSession`, and make any SDK
   client lazy so it isn't pickled into the closure either.
3. **Serverless jobs reject continuous triggers.** A perpetual streaming query needs
   classic compute — the *same* constraint that blocks RTM. On serverless the honest
   pattern is `availableNow`: real Structured Streaming with checkpointing and
   exactly-once semantics, draining what is queued and exiting, re-run on a schedule.

**RTM is not reachable in this workspace.** Its documented prerequisites are classic
compute (`spark.databricks.streaming.realTimeMode.enabled=true`, autoscaling off, Photon
off, no spot) and a Kafka/Kinesis source — Delta was not supported as an RTM source
initially. This workspace is serverless-only. DBR 18.2 *is* available, so the runtime is
not the blocker; the compute type is.

### What was built instead

`streaming/utterance_stream.py` — a real Structured Streaming pipeline:

```
utterance_queue (Delta, append-per-turn)
        │  readStream
        ▼
  foreachBatch(process_batch)
        │  rows within a batch enriched in PARALLEL (8 workers)
        ▼
  enriched_utterances_stream · recommendation_queue_stream · nba_decision_trace_stream
```

Run it with:

```bash
# start the streaming job (serverless)
databricks jobs run-now --job-id 933456165530431

# feed it at conversational pace, so rows genuinely arrive over time
python3 scripts/06_stream_producer.py 3 --pace=0.3
python3 scripts/06_stream_producer.py --reset     # clear queue + sinks
```

**Verified working** (job `933456165530431`, run 445318030124874):

| Metric | Value |
|---|---|
| Utterances processed through the stream | **63** |
| Customer turns enriched by real LLM calls | 31 |
| Perception per customer turn | **1479 ms** avg (918–3077) — 3 Haiku agents + retrieval, concurrent |
| Questions detected in-stream | 7 |
| Vulnerability signals detected in-stream | 6 |
| Cards produced by the stream | 3 (incl. the `VUL 3.1` risk prompt) |
| Decision traces | 5, avg 2679 ms |

The acceptance test is **timing, not row count**: perception must exceed 500 ms per customer
turn. An earlier run reported "63/63 enriched" at 8 ms each — swallowed exceptions had
written plausible defaults into a full-looking table with no inference behind it. Row
counts alone cannot distinguish that from success.

`availableNow` trigger, not RTM. Honest streaming at seconds latency — which is where the
agents already sit, so RTM would not change what you see.

**Five serverless / Spark Connect constraints hit while building this.** Anyone attempting
agentic streaming on Databricks serverless will meet all five:

1. **`spark.conf.get("custom.key", default)` raises `CONFIG_NOT_AVAILABLE`** even with a
   default supplied. Use environment variables.
2. **`foreachBatch` cannot reference *any* module-level name** — not just the Spark session.
   A lazy client accessor at module scope still fails serialization. Everything the closure
   needs must be defined inside it.
3. **The `foreachBatch` worker is a separate process with no credential context.**
   `WorkspaceClient()` raises "cannot configure default credentials" there. Resolve host and
   token on the driver and pass them in as plain strings, then call REST directly.
4. **`foreachBatch` executes server-side** — `print()` and driver-side dicts are not
   diagnostic channels. Write errors to a table.
5. **Serverless jobs reject continuous triggers** (`INFINITE_STREAMING_TRIGGER_NOT_SUPPORTED`).
   `availableNow` / `once` only. A perpetual query needs classic compute — the same
   constraint that blocks RTM.

Also worth knowing: **Claude Sonnet 5 rejects the `temperature` parameter.** Both pipelines
retry without it — but that retry inspects the API's error message, so don't use
`requests.raise_for_status()`, which discards the response body.

**Honest limitations of the streaming version:**

1. **Per-call guardrail state is a driver-side dict.** Correct for a single driver, but a
   restart or scale-out loses the card budget, cooldown and once-only prompts. Production
   needs `transformWithState` or Lakebase.
2. **Delta source, not Kafka.** Which also means this pipeline could not become RTM
   without swapping the source.
3. **The console reads the batch tables**, not the stream tables. Both exist; pointing the
   app at the `_stream` tables is a table-name change.

### Why RTM would not help this demo yet

Decision latency is ~3.9s and **essentially all of it is LLM calls** — measured:
perception 1.6s (parallel), retrieval 0.8s (overlapped), coverage agent 4.2s→~2.5s
(Sonnet, trimmed). RTM optimises Spark stage scheduling. If the work inside a batch takes
seconds, RTM changes nothing observable. Fix the model path first; RTM is then a trigger
change.

## Known limitations

0. **NOT STREAMING.** No Spark Real-Time Mode or Structured Streaming anywhere. Sequential
   Python loop + browser timer. The agentic logic is real; the transport is not.
1. **p95 latency is 5–7s, not <2s.** Agents run sequentially. Parallelising them is the
   fix and is not implemented.
2. **Lakebase is not a UC catalog.** `CREATE CATALOG` on the metastore is denied for this
   workspace user, so the managed synced-table path is unavailable. Tables are created
   directly over Postgres and populated from Gold — same serving hop, manual provisioning,
   no continuous CDC. Grant the permission to switch to `05_deploy_lakebase.py`.
3. **The app reads Delta, not Lakebase.** Both are populated and the Lakebase path is
   proven independently, but the App's queries currently target Unity Catalog because the
   SQL warehouse connection was already authenticated for the service principal. Pointing
   it at Lakebase is a connection-string change, not an architectural one.
4. **Replay, not live audio.** By design (PDR N2). Timestamped transcripts drive the
   pipeline; TTS audio is optional garnish (`elevenlabs_manifest.json`).
5. **No domain review.** Skipped at your instruction. Thresholds (£10k adjuster referral,
   £2k single article limit, 47-knot storm definition) are invented but plausible.
6. **CustomerLake is Phase 2.** Not available/unattempted here. The `c360_profile` /
   `interaction_history` contract is frozen so it can slot in without app changes.

## Phase 2

- CustomerLake golden C360 + Agentic Identity Resolution across messy sources
- Parallel agent execution to bring p95 under 2s
- LLM-judged orchestrator (currently rules-based, by decision Q6)
- True live-mic capture

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
