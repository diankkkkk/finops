# Lakeflow — Data Ingestion + Processing

## Shared Context (referenced by all other spec files)

**Company**: A managed-services provider (MSP) running IT & service operations for **7 Financial-Services clients**.
**Persona**: Ian Murphy, Service Delivery Director (non-technical). Portfolio: 7 clients × 6 operational domains.

**The 7 clients** (deterministic — exact names, used across dashboard, Genie, app and the wireframe):

| client_id | client_name | tier | region | role in story |
|-----------|-------------|------|--------|---------------|
| CLT-01 | Meridian Trust | 1 | EU | **Affected** — worst hit; 3 P2 SLAs breach in 11 days, ~$180K credits |
| CLT-02 | Halstead Capital | 1 | EU | **Affected** — rising payments backlog |
| CLT-03 | Northwind Federal CU | 2 | US | **Affected** — settlement-window coverage gap |
| CLT-04 | Sterling Mutual | 1 | EU | **Benchmark** — two-stage triage, best-in-cohort 1.2 handoffs/incident |
| CLT-05 | Blue Harbor Bank | 2 | US | Cohort (healthy) — SLA headroom, source for shared pod |
| CLT-06 | Cavendish Wealth | 2 | EU | Cohort — secondary finding (CSAT drift, talking track) |
| CLT-07 | Ardent Payments | 1 | US | Cohort (healthy) — SLA headroom |

**The 6 operational domains** (every incident/record carries one — these are the dashboard filter + the Genie's "6 domains correlated"):
`ITSM & case ops`, `Contact centre`, `Resource & staffing`, `SLA quality & CSAT`, `Margin proxy`, `CRM & account health`.

**The payments issue categories** (incident `category` enum): `settlement_file`, `iso_20022`, `card_dispute`, `onboarding`, `access_request`, `general`. The event lives in `settlement_file` + `iso_20022` (collectively "payments").

**Queues** (incident `queue` enum — the mis-triage path): `Tier 1 - General`, `Payments pod`, `Specialist - Settlements`, `Account team`. Mis-triaged payments incidents enter `Tier 1 - General`, bounce, then reach `Payments pod` / `Specialist - Settlements` after extra handoffs.

**Hero numbers** (must be reproducible in data):
- Payments incident **volume is flat** across the window (the insight: what changed is handoffs, not demand).
- **Handoffs per incident**: cohort norm **1.6**; the 3 affected clients climb to **3.1** at peak; Sterling Mutual **1.2** (benchmark).
- **71%** of the handoff growth traces to the `Tier 1 - General` mis-triage path on `settlement_file`/`iso_20022`.
- **SLA service credits exposed** across portfolio ≈ **$650K** (decaying); **Meridian ≈ $180K**, 3 P2 SLAs breach in **11 days**.
- **First-contact resolution** cohort median **68.4%**; affected clients ▼ **4.1 pts**.
- Annualized risk reduced on resolution: **$1.2M**.

**Time references**: `STORY_END = NOW`, `STORY_START = NOW − 16 weeks` (trailing weekly history), `WAVE_START = NOW − 6 weeks` (mis-triage begins — calibration/skill-tag gap after Meridian's ISO 20022 migration), `SPIKE_PEAK = NOW − 3 weeks`, `DECAY_START = NOW − 2 weeks`, `BREACH_DATE = NOW + 11 days` (Meridian P2 SLAs). **`NOW = datetime.now()`** (rolling, so the dashboard's right edge is always ~yesterday). **Causal chain**: ISO 20022 migration left tier-1 with no skill tag → payments incidents mis-route → handoffs climb from WAVE_START → peak 3.1 at SPIKE_PEAK → backlog + credits accumulate → remediation lands → decay back toward 1.6 over the last 2 weeks. **Peak is clearly in the past, never at the chart edge.**

> Numbers are demo targets, not invariants — match the narrative shape, ±10% is fine. The one rule that can't bend: **payments incident volume stays flat while handoffs/incident spikes** — that's the whole "it's not demand, it's process" story.

---

## A. Synthetic Data Generation

**Skill**: `databricks-synthetic-data-gen` (read `SKILLS/databricks-synthetic-data-gen/SKILL.md`). Use the pre-provisioned databricks-connect venv (Python 3.12 + faker + numpy + pandas + pyarrow) — do NOT create a new venv.

Write raw datasets as **parquet into the UC Volume** `/Volumes/{catalog}/{schema}/raw_data/<dataset>/` (one subdir per dataset, no `raw_` prefix). SDP silver reads them via `read_files()` — no bronze layer.

| Dataset | Rows | Notes |
|---------|------|-------|
| `clients` | 7 | The table above. Carries `tier`, `region`, `is_affected`, `msa_notice_days`, `sow_dedicated_resources` (bool), `baseline_handoffs`. |
| `analysts` | ~140 | ~20 per client. `analyst_id`, `client_id`, `name`, `skill` (`generalist`/`settlements`/`payments`), `shift_window` (`06:00-14:00`/`14:00-22:00`/`22:00-06:00` UTC), `utilization_pct`. Cavendish has 2 analysts at >94% utilization (secondary finding). Blue Harbor + Ardent carry settlement specialists with headroom (the "pull into a shared pod" story in path B). |
| `incidents` | ~34K | **The hub fact.** 7 clients × 6 domains × 16 weeks. See schema + event below. |
| `interactions` | ~48K | Contact-centre interactions tied to incidents (`incident_id`, `client_id`, `channel`, `csat_score` 1–5 nullable, `interaction_ts`). CSAT drift at Cavendish; stable elsewhere. |
| `sla_definitions` | ~28 | Per client × priority: `sla_target_hours`, `service_credit_usd_per_breach`. Meridian P2 credits sized so its exposed total ≈ $180K. |

### `incidents` — schema (gen output)

ID formats: `INC-NNNNNNN`. PK **bold**, FK marked.

- **`incident_id`** · `client_id` (FK) · `client_name` · `region` · `domain` (6 enum) · `category` (6 enum) · `priority` (`P1`/`P2`/`P3`/`P4`) · `queue` (4 enum) · `created_ts` (TIMESTAMP) · `resolved_ts` (TIMESTAMP, null if open) · `mttr_hours` (DOUBLE) · `handoff_count` (INT) · `fcr_flag` (BOOLEAN — resolved on first contact, i.e. handoff_count ≤ 1) · `reopened_flag` (BOOLEAN) · `sla_target_hours` (DOUBLE) · `sla_breached` (BOOLEAN) · `service_credit_usd` (DOUBLE — 0 unless breached) · `status` (`open`/`resolved`) · `is_payments` (BOOLEAN — category in settlement_file/iso_20022) · `is_mistriaged` (BOOLEAN — payments incident that entered `Tier 1 - General`).

### The Event (the load-bearing shape)

**Baseline (all clients, whole window):** payments incident volume **flat** at ~35–45 incidents/week/client (±15% gaussian noise). Handoffs/incident ~1.6 (cohort). MTTR normal (~6–10h for P2/P3). FCR ~68%. Few SLA breaches.

**Sterling Mutual (CLT-04):** handoffs/incident ~**1.2** the whole window (two-stage triage, direct-to-specialist). FCR ~**79%**. Never spikes — it's the portable counter-example.

**The 3 affected clients (Meridian, Halstead, Northwind), payments categories only:**
- Volume stays flat (do NOT raise incident count — that's the point).
- From `WAVE_START` (−6w): a growing share of `settlement_file`/`iso_20022` incidents are **mis-triaged** → enter `Tier 1 - General`, `is_mistriaged = TRUE`, `handoff_count` 3–5 instead of 1–2, `mttr_hours` 2.4× normal, more `fcr_flag = FALSE`.
- `handoff_count` weekly average per affected client ramps: ~1.7 (−6w) → ~2.3 → ~2.8 → **3.1 (peak, −3w)** → 2.7 → 2.2 → ~1.9 (now, after remediation starts). The cohort line stays flat at ~1.6 the entire time — **the divergence must be obvious to the eye**.
- **71% rule**: ~71% of the *extra* handoffs (above the 1.6 baseline) sit on `is_mistriaged = TRUE` rows. Validation checks this.
- Backlog (open incidents) rises weeks −6→−3, peaks ~−3w, decays.
- `sla_breached = TRUE` on a growing slice of affected P2/P3 payments incidents during the wave → `service_credit_usd` accumulates. Portfolio sum of credits over the wave ≈ **$650K**; Meridian's share ≈ **$180K**. Three Meridian **P2** payments incidents are `open` with `sla_target` expiring at `BREACH_DATE` (NOW+11d) — the 11-day clock.
- **Coverage-gap texture (root cause 2):** affected mis-triaged incidents created in the `14:00-22:00` UTC window take even longer (specialist pod shift ends) — set `mttr_hours` ×1.3 extra on those rows. Supports path B. The pipeline does NOT know the window: `gold_signal_coverage_gap` discovers it per shift from the roster + breaches (rules-governed); path B's title uses the discovered window.

**Northwind interaction gap:** leave ~6% of Northwind incidents with no matching `interactions` row (the "6% gap in Northwind interaction records" the Genie evidence panel cites — lowers confidence slightly, realistic).

### Comment / runbook texture
Each affected mis-triaged incident gets a short `resolution_note` free-text drawn from a small pool naming the real cause: *"no settlement skill tag at intake"*, *"ISO 20022 failure routed to generalist"*, *"bounced from Tier 1 to Payments pod"*, *"runbook predates ISO 20022 migration"*. These are exact substrings Genie/the dashboard surface. (Store `resolution_note` on the incident row.)

---

## B. SDP Pipeline

**Skill**: `databricks-pipelines` — read `SKILLS/databricks-pipelines/SKILL.md` before implementing.

Create pipeline **`Service Delivery Intelligence Pipeline_d849bb`** transforming raw parquet → silver → gold.

### Raw → Silver (joins + expectations)

- **`silver_incidents`** — denormalized per-incident fact. `incidents` LEFT JOIN `clients` (tier, is_affected, msa_notice_days, sow_dedicated_resources) LEFT JOIN a derived weekly bucket. Add `created_date` (DATE), `created_week` (DATE_TRUNC week), `is_affected` (from client), `is_sla_open_breach` (status='open' AND sla_target expired or expiring ≤ 14d). Cluster by `created_date`. Expectations: `handoff_count >= 0`, `priority IN (P1..P4)`, `domain` in the 6-enum.
- **`silver_interactions`** — per-interaction with `client_name`, `csat_score`, `interaction_date`. Cluster by `interaction_date`.
- **`silver_analysts`** — passthrough + `is_over_utilized` (utilization_pct > 94).

### Silver → Gold (aggregations — the consumer layer)

**Dashboard-filter contract**: every gold aggregate carries `client_name`, `domain`, `region` as filter dimensions.

- **`gold_incident_daily`** — dims: `date`, `client_name`, `domain`, `category`, `region`, `priority`. Metrics: `incident_count`, `handoff_sum`, `resolved_count`, `fcr_count` (SUM fcr_flag), `mttr_hours_sum`, `open_backlog` (COUNT status='open' as of date), `breach_count`, `credits_usd` (SUM service_credit_usd), `mistriaged_count`. The canonical daily grain; `mv_service` (in `02-uc-governance.md`) sits over it.
- **`gold_handoff_weekly`** — dims: `week`, `client_name`, `is_affected`. Metrics: `handoffs_per_incident` (handoff_sum / incident_count), `incident_count`, `cohort_median_handoffs` (window: median of non-affected clients that week). **This is the hero chart** — affected lines climb to 3.1 and peak then decay; cohort ~1.6 flat. Restrict to payments categories for the headline view (also keep an all-category variant via the `category` passthrough if cheap).
- **`gold_client_scorecard`** — one row per client (current snapshot, trailing 30d): `client_name`, `tier`, `region`, `is_affected`, `sla_attainment_pct`, `open_backlog`, `fcr_pct`, `avg_csat`, `avg_utilization_pct`, `cost_to_serve_usd` (margin proxy = credits + handoff-weighted labor estimate per case), `handoffs_per_incident`, `credits_exposed_usd`, `health_status` (`healthy`/`watch`/`at_risk` — affected = at_risk), `breach_window_days` (computed; null when no breach is projected), plus additive `cost_per_ticket_usd` (cost_to_serve_usd / incidents_30d) and `backlog_trend_now` / `backlog_trend_base` / `backlog_trend_weeks` (open backlog in the latest complete week vs `briefing_trend_weeks` earlier, from `gold_kpi_trend` + the rules registry). Powers the briefing KPI tiles + the app's client panel.
- **`gold_cohort_benchmark`** — per `week` × `metric`: cohort median for `handoffs_per_incident` (1.6), `fcr_pct` (68.4), `mttr_hours`. The "vs cohort" reference lines.
- **`gold_findings_facts`** — one row per finding with ALL metrics COMPUTED from the signal views (`gold_signal_handoff_divergence`, `_concentration`, `_benchmark`), plus an `evidence` text block (the plain-text computed facts) and a deterministic `fb_title`/`fb_summary` fallback. The numeric columns are exact and feed the card KPIs. Root-cause facts (`mistriage_pct`, `handoff_growth_from_mistriage_pct`, `top_categories`, `volume_change_pct`, `benchmark_client`/`_hpi`/`_intake_design`, `breach_client`, `comparable_clients`) pass through to `gold_findings`. `routing_not_demand` = `ABS(volume_change_pct) <= volume_flat_max_change_pct` (rule); the evidence/fallback wording "volume is flat — routing, not demand" is only emitted when that flag is true. The staffing finding applies the same rule to the concentration client's incident volume (last 28 days vs prior 28, `gold_signal_concentration.volume_change_pct`) before calling it "concentration risk, not demand".
- **`gold_findings`** — the **3 ranked briefing findings** (one row each). The **`title` + `summary` are AI-generated**: a final `ai_query('databricks-claude-sonnet-4-5', …)` narration step reads ONLY the `evidence` block from `gold_findings_facts` and writes the headline + summary (two calls, `failOnError => false`, `COALESCE` to the computed fallback so a model hiccup never yields null). The narrative is therefore *inferred from the data*, not hardcoded; every numeric column passes through unchanged. **Frozen + guarded (spec 13):** the text is read from `narrative_cache` when the evidence hash matches (no model call, `text_source='cache'`); only changed evidence is re-narrated, and new text passes a number guard (no digits in title/action; summary numbers must appear in the evidence) or falls back to `fb_*`. `gold_insights` uses the same cache. `created_at` / `generated_at` = scan clock `as_of_ts`. The story shape the evidence drives:
  1. `FND-01` severity `HIGH`, status `open`, domain `ITSM & case ops`, title *"Payments incident backlog is rising across three clients while first-contact resolution falls"*, `clients_affected` = Meridian/Halstead/Northwind, `credits_exposed_usd` ≈ 650000, `handoffs_per_incident` 3.1, `cohort_norm` 1.6, `fcr_delta` −4.1, `breach_window_days` 11, `escalating_weeks` 4.
  2. `FND-02` severity `MEDIUM`, status `open`, domain `Resource & staffing`, title *"Cavendish Wealth CSAT is drifting where two analysts hold 61% of tickets"* (secondary — talking track).
  3. `FND-03` severity `INFO`/`pattern`, domain `SLA quality & CSAT`, title *"Sterling Mutual's two-stage triage outperforms the cohort by 11 points — it looks portable"* (reusable pattern).
  Columns: `finding_id`, `title`, `severity`, `status`, `domain`, `clients_affected` (array/string), `summary`, `credits_exposed_usd`, `handoffs_per_incident`, `cohort_norm`, `fcr_delta`, `breach_window_days`, `expected_impact`, `created_at`.
- **`gold_remediation_paths`** — the **3 ranked paths** for FND-01 (feeds the agent's draft + the app):
  - Generated, not listed: one row per (root cause × matching play in `config/remediation_playbook.csv`). Current output: `PATH-01-TRIAGE` (69% evidence, Next 2 weeks), `PATH-01-POD-14002200` (45%, Next 4 weeks), `PATH-01-2STAGE` (16%, Next 10 weeks), `PATH-02-COVER-22000600` (100%, Next 4 weeks), `PATH-02-REBALANCE` (67%, Next 2 weeks). `recommendation` = timeframe; `confidence` = evidence_pct/100; `msa_constraint` derived from the play's lever.
  Columns: `path_id`, `finding_id`, `title`, `recommendation`, `confidence`, `expected_impact`, `effort`, `addresses_root_cause`, `msa_constraint`.

### Consumer routing
- `mv_service` (over `gold_incident_daily`) → dashboard KPIs + Genie headline answers.
- `gold_handoff_weekly` → the hero divergence line + Genie "why is backlog rising".
- `gold_client_scorecard` → briefing KPI tiles + app client panel + Lakebase mirror.
- `gold_findings` + `gold_remediation_paths` → app's finding queue + remediation flow (Lakebase mirror) + Genie "what should I change this week".
- `gold_cohort_benchmark` → cohort reference lines + "is this structural" answer.
- `silver_incidents` → dashboard investigation widgets (per-queue, per-category, mis-triage split) via widget GROUP BY.

### Reverse-ETL sync (nightly job, automatic)
The nightly job `Nightly Portfolio Scan_d849bb` runs three chained tasks (schedule paused in demo mode):
1. `portfolio_scan` — the SDP pipeline update (refreshes all gold tables, incl. the AI-narrated `gold_findings`).
2. `freeze_narratives` — `pipeline/freeze_narratives.sql` upserts the AI text into `narrative_cache`, so the next scan reuses it.
3. `sync_lakebase_mirror` — a Python notebook (`pipeline/sync_lakebase.py`) that reverse-ETLs the three consumer tables (`gold_findings`, `gold_remediation_paths`, `gold_client_scorecard`) into the Lakebase `app.*` mirror the app reads.

**Why a job task, not a Lakebase synced table:** `app.findings` is both the gold mirror AND the agent's write surface (`commit_remediation` mutates `status` / `decision_log` / `briefing_ready` on Approve). Synced tables are read-only in Postgres, so instead the task does an `INSERT … ON CONFLICT (finding_id) DO UPDATE` that refreshes only the **gold-owned** columns (title, summary, metrics) and **preserves the agent-owned** columns — a nightly refresh never clobbers in-flight approvals. `remediation_paths` + `client_scorecard` are full upserts (no agent-owned columns). Auth is a short-lived Lakebase OAuth token via the job SP (`w.postgres.generate_database_credential`), handed to libpq through a private temp credential file (0600) that is deleted right after connecting. The app's boot-time `syncFromDelta` + the "Reset demo" button remain as the empty-mirror / manual-reset paths.

---

## B2. Live instance (parallel, demo untouched)
The SQL is parameterized: `${raw_root}` (raw volume) and `${cache_table}` (narrative cache). The demo pipeline sets them to the demo volume and table. The live pipeline `vantage_service_ops_live_d849bb` (`pipeline/live/pipeline_live.json`) targets schema `vantage_live_d849bb`.
Live job `vantage_portfolio_scan_live_d849bb` (`pipeline/live/job_live.json`, paused schedule, run from the live app's Admin): `advance_day` (`data_generation/advance_day.py`, `--mode seed|advance --scenario`) → `portfolio_scan` → `freeze_narratives` (`pipeline/freeze_narratives_live.sql`). No Lakebase sync task: the live app reconciles itself. Silver hides any fact dated after `as_of_ts` and keeps the latest version per incident (append-only resolved rows). Gold emits `finding_key` per finding. The two `pipeline/live/*.json` files are templates: `${WORKSPACE_FOLDER}`, `${CATALOG}`, `${SCHEMA}`, `${LIVE_SCHEMA}`, `${LIVE_PIPELINE_ID}` and `${WAREHOUSE_ID}` are filled in with `envsubst` before `databricks pipelines create --json @…` / `databricks jobs create --json @…`.

---

## C. Validation

Run before building downstream resources. Each row = a one-line query; if it fails, fix the synth.

**Load-bearing (gate the story):**
- **Volume flat, handoffs spike** — weekly payments `incident_count` per affected client is ~flat (no >1.5× swing); `handoffs_per_incident` peaks ~3.1 at `NOW−3w` and the cohort stays ~1.6. Peak NOT in the current week.
- **Divergence visible** — in `gold_handoff_weekly`, the 3 affected clients sit clearly above the cohort median band at peak (≥ 1.5× the 1.6 norm); Sterling ~1.2 (below cohort).
- **71% rule** — in affected clients, ≥ ~65% of handoffs above the 1.6 baseline fall on `is_mistriaged = TRUE` rows.
- **Credits total** — SUM `service_credit_usd` over the wave ≈ $650K ±15%; Meridian's share ≈ $180K; exactly 3 Meridian open P2 payments incidents with SLA expiring ≤ 14 days.
- **FCR gap** — affected clients' `fcr_pct` ≈ 4 pts below cohort median 68.4%.
- **Scorecard populated** — all 7 clients present; affected 3 = `at_risk`; Meridian `breach_window_days` = 11.
- **Findings + paths present** — `gold_findings` has 3 rows (FND-01 HIGH), `gold_remediation_paths` has 3 rows for FND-01 with the exact titles/MSA constraints above.

**Smoke checks:** 6 distinct domains; `region` enum {US, EU}; no negative handoffs/MTTR; Northwind interaction gap ~6%.

Add `pipeline_id` to `resources.json`.

> Remediation paths are generated from root causes × the playbook catalog (`config/remediation_playbook.csv`, see `specifications/11-remediation-playbook.md`); the generator no longer writes a playbook.

> Computed-metric definitions, windows and consumer map: see `specifications/app/04_DATA_CONTRACT.md`. New gold tables: gold_sla_breach_window, gold_client_health_snapshot, gold_kpi_trend, gold_client_ops_profile, gold_practice_quarterly, gold_vp_kpis, gold_detection_rules, gold_signal_escalation, gold_signal_root_cause, gold_signal_coverage_gap, gold_finding_root_causes, gold_signal_specialist_donors, gold_vp_findings_facts.
