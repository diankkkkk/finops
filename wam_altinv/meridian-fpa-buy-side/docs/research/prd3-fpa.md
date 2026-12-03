# PRD 3: FP&A — the authoritative spec (Buyside Office of the CFO)

Source: PRD doc, Tab 5 (Background/Problem) + Tab 6 (Demo Vision). Status: NOT LIVE, H2 2026.

## Persona
CFO at asset manager / hedge fund / alternatives manager. Owns expense ratio, budget approval,
board/LP financial reporting. (At mid-size, CFO IS the FP&A function.)

## 4 Problems the demo must answer
1. **Forecast is assembled, not governed** — assumptions scattered across 5–8 business lines, no
   single source, no audit trail, no downstream notification when an input changes.
2. **Expense visibility is lagging** — GL closes monthly; full allocations 10–15 days after close.
   Tech TCO by platform/strategy rarely visible in one place.
3. **Unit economics are contested** — strategy profitability = revenue (mgmt + perf fees + net
   interest) − direct costs (comp, tech, data, ops, distribution). Done quarterly in Excel, contested.
4. **Scenario planning is manual/slow** — "what if AUM −15% and perf fees → 0" takes days; most
   firms keep ≤2 scenarios.

## THE 4 SCENES (build these)
### Scene 1 — Assumption Workspace (governed planning hub)  [NEW]
Assumptions by category — Revenue (mgmt fees, perf fees, net interest), Expenses (comp, tech&data,
fund ops, distribution), Headcount. Each: current value, last-updated, submitted-by, approval
status, comment thread. Inline edit → instant P&L forecast update (live right panel) + downstream
notification queue (who's affected) + approval routes to CFO. Audit trail answers "why did the
assumption change" in seconds.
USPs: Databricks Apps, Delta versioned storage, Unity Catalog access + audit, AI/BI live P&L.

### Scene 2 — Live P&L Tracker (Plan vs Reforecast vs Actuals)  [UPGRADE Variance]
Actuals-to-date vs annual **Plan** (fixed) and current **Reforecast** (monthly). Toggle full P&L
(mgmt fees, perf fees, total revenue, comp, tech&data, ops, total expenses, contribution margin by
strategy) vs Key Assumptions tracking. **AI Performance Brief** = top-3 variance drivers in plain
language. **Alert cards** (Critical/Watch) with recommended actions.
Narrative: mgmt fee 8% below plan from intl-equity redemptions, partly offset by private-credit inflows.
USPs: Lakeflow ingest, DLT real-time P&L, Genie NL, Mosaic AI narratives.
Reference: JPMC FP&A on Databricks — insight latency 2 days → 2 min; 72,000 hrs/yr saved.

### Scene 3 — Strategy Unit Economics  [UPGRADE existing]
Contribution margin by strategy: mgmt fee rev + perf fee rev + [net interest] − direct comp − tech/data
− fund ops − distribution = **net contribution margin (% of AUM)**. Drill to **cost allocation
methodology + lineage**. Narrative: private credit higher expense ratio than global equities (complex
fund structures → higher ops; credit data subs → higher data; lower AUM base spreads fixed cost).

### Scene 4 — Scenario Planner  [UPGRADE reforecast rail]
**3 scenarios side by side**: Base / AUM Stress (−15% AUM, perf fees 0) / Efficiency Target (−10% cost).
Each shows expense ratio, contribution margin by strategy, headcount implications. Slider editor
(AUM growth, perf-fee probability, comp ratio, tech spend) → real-time P&L cascade. **AI recommendation
card** = 3 highest-impact cost levers (tech vendor consolidation, fund-accounting ops headcount, data
subscription rationalization) with quantified expense-ratio improvement.

## DATA GAPS vs current build
- **Revenue side missing**: performance fees + net interest income (only mgmt fees today). HIGH.
- **Plan / Reforecast / Actuals** three-way (have plan+actual; need reforecast as 3rd).
- **Governed assumptions** table w/ owner/timestamp/approval/comments/version + notifications.
- **Scenarios** table (Base/Stress/Efficiency) parameterized.
- Headcount by business line (have by team — close).
- 10 data domains named (GL, fund accounting, comp, tech, budget, distribution, fund ops, AUM/flows,
  market/macro, perf attribution) — surface as "source systems" for credibility.

## Target app structure (8 views)
1. Expense Ratio Cockpit (landing)  2. Assumption Workspace (Scene 1, NEW)
3. Live P&L Tracker (Scene 2)  4. Strategy Unit Economics (Scene 3)
5. Scenario Planner (Scene 4)  6. Technology Value Lens (differentiator, keep)
7. Ask Meridian (Genie)  8. Autonomous Finance (agent)
