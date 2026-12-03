# AI/BI — Dashboard + Genie

Tables/columns from `01-lakeflow.md`; `mv_service` from `02-uc-governance.md`. Build a Genie space and an AI/BI dashboard for this story.

> Talking-track-only (do NOT build): **Databricks One** (surface — appears once resources exist), **Genie Code** (authoring assist inside the editor), **Genie One** (business-user front door), **Unity Catalog** (governance already in place).

## A. Genie Space

**Skill**: `databricks-genie` — read `SKILLS/databricks-genie/SKILL.md` before implementing.

Create **`Service Ops (Delivery Manager)_d849bb`** Genie Space. This is the Delivery Manager data brain (the Ask Genie agent's `query_data` space `delivery`). A second space, **`Portfolio Commercial (Delivery VP)_d849bb`** (`build_genie_vp.py`, `query_data` space `portfolio`), holds the VP tables — split so 'at risk' / 'margin' / 'findings' have one meaning per space.

### Tables
`mv_service` (canonical KPIs), `gold_handoff_weekly` (the divergence story), `gold_client_scorecard` (per-client health), `gold_cohort_benchmark` (vs-cohort reference), `gold_findings` + `gold_remediation_paths` (the ranked findings/paths), `silver_incidents` (per-incident drill: queue, category, is_mistriaged, resolution_note).

### Self-sufficient room
- **Space `description`**: lift from README — MSP, 7 FS clients, payments backlog escalating 4th week, $650K credits exposed, Meridian 11-day breach, root cause = intake mis-triage; point to the sample questions in order.
- **Story-context `text_instruction`** at the TOP of `instructions.text_instructions[]`: WHAT HAPPENED (payments backlog rising at 3 clients, volume flat but handoffs tripled 1.6→3.1 from intake mis-triage) · WHAT TO HELP IAN DO (isolate accounts/regions/pattern, compare vs cohort, rank remediations) · TONE (busy director — lead with the answer).

### Instructions
```
You analyze the managed-services provider's service-delivery data for Ian Murphy (Service Delivery Director, non-technical), across 7 Financial-Services clients and 6 operational domains.

BASELINES: cohort handoffs/incident ~1.6, FCR cohort median 68.4%. Anomaly = affected clients at 3.1 handoffs.

HEADLINE NUMBERS — always from mv_service: FCR rate, handoffs_per_incident, open_backlog, sla_breaches, credits_usd, mistriage_rate (same definitions the dashboard tiles use).

INVESTIGATION FLOW for "Why is payments backlog rising?":
1. gold_handoff_weekly → handoffs_per_incident by week for affected vs cohort → volume FLAT, handoffs climb 1.6→3.1, peak ~3 weeks ago.
2. silver_incidents WHERE is_payments → GROUP BY queue → payments incidents pile into 'Tier 1 - General' (mis-triage), is_mistriaged=TRUE carries ~71% of the extra handoffs.
3. silver_incidents → resolution_note on mis-triaged rows → "no settlement skill tag at intake", "ISO 20022 routed to generalist".
4. gold_cohort_benchmark → confirm structural: all 3 affected clients outside the cohort band on handoffs AND FCR at once; Sterling Mutual moved the OTHER way (1.2 handoffs — portable counter-example).
5. gold_client_scorecard → Meridian/Halstead/Northwind = at_risk; Meridian 3 P2 SLAs breach in 11 days, ~$180K credits; portfolio ~$650K exposed.

REMEDIATION ("what should I change this week?"): read gold_remediation_paths for FND-01 → return the 3 paths ranked (A do-now, B parallel, C Q4) with confidence, expected impact, effort, and the MSA/SOW constraint on each.

TENANT GOVERNANCE: cross-client comparison uses normalized benchmark views only — never expose one client's row-level data when answering a cohort question.
```

### Sample Questions — story arc (ship as chips + curated `example_question_sqls`, same order)
1. **Headline** — "What's our FCR and open backlog this week vs the cohort?" → `mv_service` + `gold_cohort_benchmark`.
2. **Why** — "Why is payments backlog rising at Meridian, Halstead and Northwind?" → `gold_handoff_weekly` weekly handoffs_per_incident, affected vs cohort (volume flat, handoffs 1.6→3.1).
3. **Root cause** — "Where are payments incidents losing time? Break it down by queue." → `silver_incidents WHERE is_payments GROUP BY queue` → `Tier 1 - General` dominates; quote a `resolution_note`.
4. **Structural?** — "Is this structural or normal variation across the cohort?" → `gold_cohort_benchmark` — 3 of 7 outside the band; Sterling the exception.
5. **Benchmark** — "What does Sterling Mutual do differently?" → Sterling's 1.2 handoffs / two-stage triage.
6. **Exposure** — "Which clients are at risk and how much credit is exposed?" → `gold_client_scorecard` → Meridian 11-day breach, ~$180K; portfolio ~$650K.
7. **Act** — "What should I change this week, and what does each option cost?" → `gold_remediation_paths` → 3 ranked paths with constraints.

### Validation
Q2 shows flat volume + 1.6→3.1 handoff climb peaking ~3w ago. Q3 surfaces `Tier 1 - General` + a mis-triage `resolution_note`. Q6 returns Meridian 11-day / $180K and ~$650K portfolio. Q7 returns the 3 paths with MSA/SOW constraints. Add `genie_space_id` to `resources.json`.

## B. Dashboard — NOT PART OF THE DEMO

> **Out of scope.** The dashboard below was built early on (`01f1c1aa3da915ae99836ae6fc93d08a`) but is not part of the demo story, the app, the architecture or the DAB. Kept for reference only; do not demo it or rebuild it.

**Skill**: `databricks-aibi-dashboards` — read `SKILLS/databricks-aibi-dashboards/SKILL.md` before implementing (it owns JSON shape, encoding, grid math, color pinning). Save locally as `PROJECT/dashboard.json`. Link the Genie space from A. Set `--dataset-catalog` and `--dataset-schema` on `lakeview create`/`update`.

Create **`Service Delivery Intelligence_d849bb`** dashboard.

### Design principles
- **Two pages, one story**: page 1 **Portfolio** (the glance — SLA/backlog/FCR/cost tiles + the handoff divergence line = "something's wrong at 3 clients, and it's handoffs not volume"); page 2 **Investigation** (the deep-dive — queue mis-triage, category split, per-client scorecard, cohort benchmark).
- **The hero chart** is the handoffs-per-incident divergence line: affected clients climb to 3.1 and peak 3 weeks ago while the cohort stays flat at 1.6. Visible to the eye at a glance.
- **Self-sufficient pages**: row 1 of each page is a markdown `text` widget naming the event (what/when/cause/exposure) and what to look at. Lift from README.

### Theme
Databricks warm palette to match the existing app wireframe:
```
canvasBackgroundColor: #F9F7F4 (oat-light) / #0B2026 (dark)
widgetBackgroundColor: #FFFFFF / #161B22
widgetBorderColor:     same as widgetBackgroundColor (no visible border)
fontColor:             #1B3139 (navy) / #E8ECF0
selectionColor:        #FF3621 (lava)
visualizationColors:   ["#1B3139","#1B5162","#618794","#FFAB00","#FF3621"]
widgetHeaderAlignment: LEFT
```
Palette: navy → teal-navy → slate → amber → lava. **Semantic pins (literal-hex everywhere, never `themeColorType: position N`):** Affected clients → `#FF3621` lava; Cohort / baseline → `#618794` slate; Benchmark (Sterling) → `#00A972` green.

### Datasets (3)
| Name | Source | Powers |
|---|---|---|
| `ds_metrics` | `SELECT date, client_name, domain, region, MEASURE(\`fcr_rate\`) AS fcr_rate, MEASURE(\`handoffs_per_incident\`) AS hpi, MEASURE(\`open_backlog\`) AS open_backlog, MEASURE(\`credits_usd\`) AS credits_usd, MEASURE(\`sla_breaches\`) AS sla_breaches, MEASURE(\`incident_count\`) AS incident_count FROM mv_service GROUP BY ALL` | 4 KPI counters + domain/region rollups |
| `ds_handoff` | `SELECT week, client_name, is_affected, handoffs_per_incident, incident_count, cohort_median_handoffs, CASE WHEN is_affected THEN 'Affected' ELSE 'Cohort' END AS cohort_label FROM gold_handoff_weekly` | The hero divergence line + flat-volume bars |
| `ds_scorecard` | `SELECT client_name, tier, region, is_affected, sla_attainment_pct, open_backlog, fcr_pct, avg_csat, cost_to_serve_usd, handoffs_per_incident, credits_exposed_usd, health_status, breach_window_days FROM gold_client_scorecard` | Per-client scorecard table + exposure bars |

### Global filters (`PAGE_TYPE_GLOBAL_FILTERS`)
| Filter | Column | Datasets | Default |
|---|---|---|---|
| Date Range | `date` (ds_metrics) / `week` (ds_handoff) | ds_metrics, ds_handoff | All |
| Client | `client_name` | ds_metrics, ds_handoff, ds_scorecard | All |
| Domain | `domain` | ds_metrics | All |
| Region | `region` | ds_metrics, ds_scorecard | All |

Explicit `filterTargets[]` per filter (don't let Lakehouse auto-bind). Client filter binds all three.

### Page 1 — Portfolio (the glance)
**Row 1** — title markdown: *"Service Delivery Intelligence — Portfolio. Ian Murphy, Service Delivery Director. 7 Financial-Services clients, 6 domains. Payments backlog escalating into its 4th week at Meridian, Halstead & Northwind — volume is flat, handoffs tripled. ~$650K credits exposed; Meridian breaches in 11 days."*

**Row 2 — 4 × `counter`** (source `ds_metrics`, no `period`, value color `#1B3139`):
- **SLA breaches** · `SUM(sla_breaches)` · number compact · *rising with the wave.*
- **Open backlog** · `SUM(open_backlog)` · number compact.
- **FCR rate** · `MEASURE`-backed `fcr_rate` shown as % (format percent, 1 dp) · *▼ vs 68.4% cohort median.*
- **Credits exposed** · `SUM(credits_usd)` · number-currency USD compact · *the $650K headline.*

**Row 3 — `line` · "Handoffs per incident — affected clients vs cohort (payments)"** (full width). Source `ds_handoff`. x = `week` (temporal), y = `handoffs_per_incident`, color = `cohort_label` (Affected → `#FF3621` lava, Cohort → `#618794` slate; also show Sterling as its own green series if cheap). **Vertical-line annotation** at `WAVE_START` labeled *"ISO 20022 intake gap begins"*. *Cohort ticks flat at ~1.6; affected lines climb to ~3.1, peak 3 weeks ago, then decay as remediation lands. The whole story in one chart.*

**Row 4 — two side-by-side**
- **`bar` grouped · "Payments incident volume by week"** · `ds_handoff` · x = `week`, y = `SUM(incident_count)`, color = `cohort_label` · *bars stay flat — proves it's not a demand surge.*
- **`bar` horizontal · "Credits exposed by client"** · `ds_scorecard` · y = `client_name`, x = `credits_exposed_usd`, color by `is_affected` (affected lava, else slate) · *Meridian towers, then Halstead / Northwind.*

### Page 2 — Investigation (the deep-dive)
**Row 1** — title markdown: *"Investigation — why is this happening? Same data, split by the dimensions that matter: which queue, which category, which clients — and how they compare to the cohort."*

**Row 2 — root cause**
- **`bar` horizontal · "Payments incidents by queue"** · `silver_incidents WHERE is_payments` GROUP BY `queue` · x = `COUNT`, color by `is_mistriaged` (TRUE → lava) · *`Tier 1 - General` towers — the mis-triage path.*
- **`bar` horizontal · "Handoffs: mis-triaged vs correctly routed"** · split by `is_mistriaged` · *mis-triaged rows carry the extra handoffs (the 71% story).*

**Row 3 — cohort comparison**
- **`bar` grouped · "Handoffs per incident by client"** · `ds_scorecard` · x = `client_name`, y = `handoffs_per_incident`, color by `is_affected` · *3 affected bars (lava) tower; Sterling (green) sits lowest at 1.2.*
- **`bar` grouped · "FCR % by client vs cohort median (68.4)"** · `ds_scorecard` · x = `client_name`, y = `fcr_pct` · *affected clients dip below the line.*

**Row 4 — `table` · "Client scorecard"** (full width) · `ds_scorecard` · columns `client_name`, `tier`, `region`, `health_status`, `sla_attainment_pct`, `fcr_pct`, `open_backlog`, `handoffs_per_incident`, `credits_exposed_usd`, `breach_window_days`, sort `credits_exposed_usd` DESC · *at_risk clients up top; Meridian's 11-day breach window visible; Sterling healthy at the bottom.*

### Validation
Published dashboard reads at a glance: handoff divergence line obvious (affected to 3.1, cohort flat 1.6, peak in past), volume bars flat, Meridian leads credits, queue chart shows `Tier 1 - General` mis-triage, scorecard flags the 3 at_risk clients. Genie's "FCR vs cohort" matches `MEASURE(fcr_rate)`. Add `dashboard_id` to `resources.json`.
