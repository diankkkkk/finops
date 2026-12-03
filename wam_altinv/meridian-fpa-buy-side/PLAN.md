# PLAN.md — Meridian FP&A Command Center

Phased build plan. Each phase is scoped to be completable in a single follow-up prompt.
Each phase opens with a **kickoff line** (paste to start it) and a checkbox subtask list
that doubles as the progress tracker. **Every phase begins with a restate + self-critique
("find 10 things wrong with this") and ends with a verification gate** tied to the demo
story and to data/AI benchmarks.

**Rhythm:** the build runs autonomously through the phases, pausing only at real decision
points or blockers. Restate before building in each phase.

**Legend:** `[ ]` todo · `[~]` in progress · `[x]` done

---

## Phase 0 — Design System Extraction (from FundOps)

**Kickoff:** *"Begin Phase 0: inspect the FundOps portal and produce DESIGN_SYSTEM.md."*

- [ ] Restate Phase 0 goal + self-critique (10 things that could go wrong)
- [ ] Load the FundOps portal (`the sibling Fund Ops demo`);
      handle OAuth if gated
- [ ] Detect framework (React/Node vs. Dash/Streamlit/Flask), routing, and nav-shell structure
- [ ] Extract color tokens, typography scale, spacing, card styling, chart styling, iconography
- [ ] Capture reference screenshots (landing, a detail view, a chart-heavy view)
- [ ] Write `DESIGN_SYSTEM.md` (tokens + component inventory + layout grid + do/don't notes)
- [ ] **Gate:** design tokens are concrete (hex/px), framework decision is made and justified

## Phase 1 — Synthetic Data Model + Generation + UC Tables

**Kickoff:** *"Begin Phase 1: build and load the meridian_fpa synthetic data model."*

- [ ] Restate Phase 1 goal + self-critique
- [ ] Finalize schema: `funds`, `strategies`, `gl_transactions`, `headcount`,
      `technology_cost`/`cloud_billing`, `allocations`, `plan_budget`
- [ ] Design the **realism spine**: research-team headcount bump → compute/cloud spike →
      expense-ratio move; allocations reconcile to GL; QoQ waterfall sums to the actual move
- [ ] Write the data generator (parameterized, seeded, reproducible)
- [ ] Create UC catalog/schema + Delta tables; load generated data
- [ ] Write `DATA_MODEL.md` (ER diagram, column dictionary, realism rules, reconciliation checks)
- [ ] **Gate:** reconciliation checks pass — allocations tie to GL to the cent; the compute
      spike traces to the headcount bump; expense-ratio move is real in the data

## Phase 2 — SQL Semantic Layer + KPIs + `ai_forecast()`

**Kickoff:** *"Begin Phase 2: build the semantic layer, KPI functions, and reforecast."*

- [ ] Restate Phase 2 goal + self-critique
- [ ] Define KPI logic once: **expense ratio (bps)**, **cost-to-serve**, **contribution margin**
- [ ] Build semantic views + UC functions (reusable, documented, glass-box-friendly)
- [ ] Build the **QoQ waterfall** query (decomposes the expense-ratio move by driver)
- [ ] Stand up a serverless SQL warehouse as the app query layer
- [ ] Implement the **continuous reforecast** with `ai_forecast()` (grouped, with CIs)
- [ ] **Gate:** KPIs match hand-computed values; `ai_forecast()` returns a forecast + CIs live

## Phase 3 — Genie Space + Context + Benchmarks

**Kickoff:** *"Begin Phase 3: create the Ask Meridian Genie space and benchmark it."*

- [ ] Restate Phase 3 goal + self-critique
- [ ] Create the AI/BI Genie space over the governed tables/views
- [ ] Write `GENIE_CONTEXT.md`: synonyms, explicit joins, sample SQL, KPI definitions
- [ ] Author a **≥20-question benchmark set** covering all four story beats
- [ ] Run the benchmark, grade each answer, record grades; iterate context to raise the score
- [ ] **Gate:** benchmark passes (target 20/20); generated SQL is visible and correct

## Phase 4 — App Shell + Core Views

**Kickoff:** *"Begin Phase 4: build the app shell and the six non-agent views."*

- [ ] Restate Phase 4 goal + self-critique
- [ ] Scaffold the Databricks App in the framework matched to FundOps, applying `DESIGN_SYSTEM.md`
- [ ] Build the nav shell + routing to match FundOps
- [ ] Build **Expense Ratio Cockpit** (headline, trend, QoQ waterfall, reforecast tile)
- [ ] Build **Unit Economics Explorer** (cost-to-serve + margin by fund/strategy/asset class)
- [ ] Build **Variance Intelligence** shell (budget vs. actual by category; narrative slots)
- [ ] Build **Technology & Cloud TCO Lens**
- [ ] Build **Continuous Reforecast + Budget Seeding** view (forecast vs. plan + CIs; seed action)
- [ ] Build **Ask Meridian** (embed the Genie space; show generated SQL)
- [ ] Wire views to the serverless warehouse (real queries, no mocks)
- [ ] **Gate:** each view renders live data and visibly advances its story beat (screenshots)

## Phase 5 — AI Variance Narratives (Glass Box)

**Kickoff:** *"Begin Phase 5: add AI variance narratives with glass-box drill-through."*

- [ ] Restate Phase 5 goal + self-critique
- [ ] Author the variance-narrative prompt; call via `ai_query`/`ai_gen` in SQL
- [ ] Ground every narrative in the driver query so it is **literally true of the data**
- [ ] Add **click-to-see** drill-through: driver query + numbers + stated assumptions + confidence
- [ ] Wire narratives into Variance Intelligence (and reuse in the Cockpit waterfall)
- [ ] **Gate:** spot-check narratives against the data — no hallucinated drivers; drill-through matches

## Phase 6 — Agentic Layer (Level 5 Art of the Possible)

**Kickoff:** *"Begin Phase 6: build the autonomous FP&A agent and its view."*

- [ ] Restate Phase 6 goal + self-critique
- [ ] Define the agent (Mosaic AI / Agent Bricks) + tools over the governed layer; track in MLflow
- [ ] **Agentic AI:** monitor numbers; propose concrete cost actions with bps impact; draft board commentary
- [ ] **Self-Learning Forecasts:** re-run reforecast on new actuals; auto-flag drift from plan
- [ ] **Autonomous Scenario Management:** detect a shift (AUM outflow / compute spike),
      auto-simulate downstream expense-ratio impact, recommend responses
- [ ] **Responsible AI:** explainability + traceability + explicit **review & approve** control
- [ ] Build the **Autonomous Finance** view surfacing all four capabilities
- [ ] **Gate:** agent proposals cite real data and tie out; the human approve/override step works

## Phase 7 — Polish + Demo Script + Deploy

**Kickoff:** *"Begin Phase 7: polish, deploy, and write the demo script."*

- [ ] Restate Phase 7 goal + self-critique
- [ ] Visual polish pass against `DESIGN_SYSTEM.md`; ensure basis-point framing throughout
- [ ] Author `databricks.yml` / bundle for one-command deploy
- [ ] Deploy the app to the target workspace with OAuth; verify reachable
- [ ] Screenshot every view; confirm the arc reads end to end
- [ ] Write `DEMO_SCRIPT.md`: the **5-question board-prep sign-off** + click-through + talk track
- [ ] Write `README.md`: setup, deploy, "how to run the demo"
- [ ] **Gate:** fresh-eyes click-through tells the full story in one sitting; all deliverables present

---

## Deliverables Checklist (cross-phase)

- [ ] Deployed Databricks App + `databricks.yml`/bundle
- [ ] `PROJECT.md` ✅ · `PLAN.md` ✅ · `DESIGN_SYSTEM.md` · `GENIE_CONTEXT.md` ·
      `DATA_MODEL.md` · `DEMO_SCRIPT.md` · `README.md`
- [ ] Data generator · SQL/semantic-layer definitions · Genie benchmark set + grades · agent definition
