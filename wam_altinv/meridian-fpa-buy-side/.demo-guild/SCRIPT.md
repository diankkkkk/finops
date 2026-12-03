# Meridian FP&A Command Center — Demo Script

## The One-Line Thesis

> "Every FP&A tool shows you a variance. Only Databricks lets an agent **explain it, quantify the fix in basis points, simulate the alternative, draft the board note, and route it for a real human signature — on the one governed copy of your data your auditors already trust.** The CFO's job shifts from assembling data to making decisions."

---

## Scenario & Context

**Customer:** Meridian Capital — a fictional ~$190B AUM buy-side asset manager.
**Persona:** Dana Ruiz, VP of FP&A, reporting to the CFO. The board meets in 48 hours.
**The tension:** The expense ratio ticked up this quarter. Dana must explain *why*, defend it by fund and strategy, commit to a credible reforecast, model the downside, prep Investor Day, and hand the ongoing cycle to an AI agent — with a human in command of every decision.
**Data:** Fully synthetic, deterministic, and internally consistent. Every number ties out to the cent through Unity Catalog. This is the trust story a SOX-audited finance org needs.
**Maturity framing:** Most FP&A teams sit at Level 2 (Excel, fragmented, a three-week close). This demo shows Level 4 today — and previews Level 5, the art of the possible.

---

## App Overview

The app is a **Databricks App** — a React single-page application served by a FastAPI backend, querying a **Databricks SQL serverless warehouse** over governed **Unity Catalog** tables. It greets the signed-in Databricks user by name (real workspace identity via OAuth headers). Navigation is organized as six tabs, ordered as the CFO's day:

| Tab | Purpose |
|---|---|
| **Command Center** | Morning landing: health score, KPI tiles, executive briefing, morning digest |
| **Financials** | P&L · Balance Sheet · Cash Flow with click-through variance decomposition |
| **Forecast & Scenarios** | Living `ai_forecast()` reforecast + firm scenarios + board brief |
| **Investor Day Studio** | Agent-orchestrated multi-year targets + board document + sign-off |
| **Ask Meridian** | AI/BI Genie — natural-language Q&A over governed data, shows the SQL |
| **Autonomous Finance** | FP&A agent proposal queue + governed decision log |

A **"Take a tour"** button in the top-right spotlights each section as you narrate — use it as a safety net so you never lose your place on stage.

---

## Step 1 — Command Center: "This is my morning." *(~60 seconds)*

**What to show:** Land on the Command Center. The page greets the signed-in user by name — point this out explicitly. It is the real Databricks identity from the workspace OAuth session, not a hardcoded persona.

Walk the top row left to right:

- **Financial Health Score** — a transparent composite (0–100) built from four governed pillars. Click it. The modal shows the exact pillar math and lets you ask a follow-up question about it. *This is not a black box — every component is traceable.*
- **KPI tiles** — AUM, organic growth, revenue, operating income, margin, expense ratio. Click any tile to see a breakdown table, a fluctuation chart, a grounded AI action plan, and an "ask about this metric" prompt. *Every number is live from the warehouse.*
- **Executive Briefing** — a calm, grounded state-of-the-business: one headline sentence, three highlights with tone indicators, and the one thing to watch. Click **Morning Brief** for the longer narrative. *Both are precomputed via AI Functions at load time — they read instantly, no live model call on stage.*
- **Morning Digest** — the short list of what actually needs attention today, each row deep-linking to where you act on it.

**What to say:**
> "Before my first meeting I know the one number that moved and why — off governed data, not last month's spreadsheet. The health score is transparent: click it and you see the math. The briefing is grounded in the actual P&L numbers — the model can't invent a figure that isn't in the data."

**Value to emphasize:** Governed, real-time morning intelligence. The CFO arrives informed, not assembling.

---

## Step 2 — Financials: "Did the number move, and why?" *(~90 seconds)*

**What to show:** Navigate to the Financials tab. It opens on the **P&L** sub-tab by default.

The P&L is a full monthly statement — every line item across January through June, plus YTD, variance to plan in both dollars and percent, and a hero KPI row that includes the **compensation ratio** (the signature asset-manager metric). The firm reads as healthy and roughly on plan; performance fees are the one soft line (soft Q2 markets).

**The click-through — this is the money moment.** Expand the **Compensation** line. You get four things simultaneously:

1. **The "why"** — a grounded, plain-language explanation: the Q2 research-hiring cohort ran above plan, phasing in April through June.
2. **The sub-component breakdown** — actual spend by team, with Q1 vs. Q2 comparison, from real headcount and payroll data.
3. **Driver assumptions card** — the specific governed assumptions that move this line (compensation ratio, research headcount additions, total headcount), each with its current value, prior value, owner, lock status, and a link to open it in the Assumption Workspace.
4. **AI suggestions** — agent-proposed levers with estimated basis-point and dollar impact.

**What to say:**
> "The P&L tells you *where* the variance is. One click tells you *why* — the exact governed drivers — and *what to do*. That's the operating-model shift: click → driver set → action, instead of hunting through forty assumptions in a spreadsheet."

Now flip the segment control to **Balance Sheet**. Point out the capital-light story: the ~$190B AUM is managed *off* the firm's own balance sheet. The "What we own vs. how it's funded" chart shows the accounting identity balancing, and that over half the balance sheet is equity and seed capital in its own funds.

Then **Cash Flow**: operating cash flow → free cash flow → capital return (dividends and buybacks), tying to the Investor Day payout framework you'll show next.

**Value to emphasize:** Glass-box variance decomposition. The three financial statements are live, governed, and click-through traceable — not a static PDF.

---

## Step 3 — Forecast & Scenarios: "What's the reforecast, and the downside?" *(~75 seconds)*

**What to show:** Navigate to the Forecast & Scenarios tab. It opens in **Continuous reforecast** mode.

Pick a topic chip — try **Expense ratio** or **Operating margin**. The chart and its levers swap to that metric. The forward line is a living `ai_forecast()` output with a confidence interval band — not a flat line, not a deterministic projection. Point out the CI band explicitly: *this is honest about uncertainty.*

Flex a driver assumption. The forward line moves. Click **Recommend actions** — grounded, board-ready talking points appear, each tied to the actual forecast numbers.

Toggle to **Firm scenarios** mode: Base / Downside / Upside, each modeled end-to-end from AUM through revenue through margin through expense ratio, with a resilience verdict. Show the custom scenario builder briefly.

Click **Draft board brief**. The board narrative streams in — opening paragraph, four first-person talking points, and the decisions being brought to the board. *This is precomputed from the governed reforecast numbers — the model cannot invent a figure.*

**What to say:**
> "Three scenarios fully modeled — I walk into the board with the answer before they ask the question. The forecast is honest: it shows a confidence band, not a false precision. And the board brief is grounded in the actual numbers — every figure in that narrative is traceable to a governed table."

**Value to emphasize:** `ai_forecast()` running live in Databricks SQL. Continuous reforecast, not a stale annual budget. AI-drafted board commentary grounded in governed data.

---

## Step 4 — Investor Day Studio: "The agent preps the board package." *(~90 seconds)*

**What to show:** Navigate to the Investor Day Studio tab.

Click **▶ Prep Investor Day**. Six governed tools light up in sequence — reconcile segments, build multi-year targets, stress-test scenarios, draft the CFO narrative, assemble the document, route for sign-off. As each step completes, the **board document assembles live underneath**:

- A hero KPI row (current AUM, organic growth rate, operating margin, expense ratio)
- Path to FY2029 targets table (Base / Downside / Upside)
- Revenue trajectory chart
- Net flows by segment
- The **CFO narrative streaming in word by word** — buy-side voice, measured and precise, every figure traceable to a governed target

Point out the **Export PDF** button — the browser prints the exact on-screen document. Then click **Approve & publish**. The sign-off is attributed to the signed-in user with a timestamp and written back to a governed Unity Catalog table.

**What to say:**
> "Reconciling segments, building the multi-year model, stress-testing scenarios, drafting the deck, aligning every number — the agent runs it on governed data in minutes. I review, I sign, it's auditable. Investor Day prep normally takes twelve weeks of manual work. This is the same output, on one governed copy of the data, with a named approver and a timestamp."

**Technical aside for a technical buyer:** The button runs a fast staged reveal reading precomputed governed outputs — it is snappy on stage. The same five tools are also wired into a real Mosaic AI Supervisor Agent. Open the Agent Bricks endpoint to prove the autonomous multi-agent run for a technical audience.

**Value to emphasize:** Agent-orchestrated multi-step workflow. Governed write-back with human sign-off. Auditable, attributed, reproducible.

---

## Step 5 — Ask Meridian: "The off-script safety net." *(~45 seconds)*

**What to show:** Navigate to the Ask Meridian tab. This is the embedded **AI/BI Genie** space over the governed Unity Catalog tables.

Type a live board question — something the prospect might actually ask. Good options:
- *"Which strategies are margin-dilutive this quarter?"*
- *"What's our organic growth rate vs. the FY2029 target?"*
- *"Why did the expense ratio move from Q1 to Q2?"*

Genie answers over governed data **and shows the generated SQL**. Point to the SQL panel explicitly.

**What to say:**
> "Any question a board member asks, I can answer live — and I can show them the SQL that produced the answer. That's trust and audit in one surface. The data never left the governed estate."

**Value to emphasize:** Natural-language analytics over governed data. Visible SQL = glass box. No data export, no reconciliation gap.

---

## Step 6 — Autonomous Finance: "Can it run the ongoing cycle?" *(~75 seconds)*

**What to show:** Navigate to the Autonomous Finance tab.

First, show the **agent map** — a visual of where the agent already worked across every tab you just walked through. This connects the demo arc: the agent was present throughout, not just in this final tab.

Then show the **proposal queue**. These are levers a buy-side CFO actually owns:
- Phase the research-hiring cohort to H2 milestones (estimated impact in basis points and dollars)
- Hold the compensation ratio via variable-pool discipline
- Consolidate overlapping market-data contracts at renewal
- Reinvest efficiency savings into distribution

Each proposal shows the estimated basis-point and dollar impact, and a "what exactly am I approving?" breakdown.

**Approve one proposal** — add a brief rationale. Watch it write back to the governed Unity Catalog table and land in the **Decision Log**, attributed to the signed-in user with a timestamp.

**Reject a second proposal** with a reason. Point out that the rejection is also a governed, auditable record.

**What to say:**
> "The agent proposes; I authorize. Every approval is a real, auditable governed record — segregation of duties. The agent can never approve its own recommendation. And the rejection matters just as much: it's also a governed record, with my name and my reasoning, that an auditor can inspect. That's not a dashboard. That's the office of the CFO, running itself, with a human in command."

**Value to emphasize:** Human-in-the-loop is load-bearing, not decorative. Governed write-back. Segregation of duties. Mosaic AI agent with MLflow tracing on every step.

---

## The Close

> "From *the number moved* → *here's exactly why, and the governed drivers behind it* → *here's the reforecast and the board scenarios* → *here's Investor Day, prepped by the agent and signed by me* → *the agent runs the ongoing cycle, with me in command* — all on one governed copy of the data. That's not a dashboard. That's the office of the CFO, running itself."

---

## Databricks Products on Stage

| Product | Where it appears |
|---|---|
| **Databricks Apps** | The entire application — serverless hosting, workspace OAuth, real user identity |
| **Unity Catalog** | Every table, view, and UC function; lineage; governed write-back; audit trail |
| **Databricks SQL (serverless warehouse)** | All query execution; semantic layer views; UC functions |
| **`ai_forecast()`** | Continuous reforecast (Forecast & Scenarios tab); multi-metric forward lines with CI bands |
| **AI Functions (`ai_query`, `ai_gen`)** | Variance narratives; executive briefing; board brief; Investor Day CFO narrative — all grounded in governed data |
| **AI/BI Genie** | Ask Meridian tab — natural-language Q&A with visible generated SQL |
| **Mosaic AI / Agent Bricks** | Investor Day Supervisor Agent; Autonomous Finance proposal engine; MLflow tracing |
| **Lakeflow** | Ingestion framing for GL, fund admin, HR, and cloud-billing source systems |

---

## Practical Tips for a Clean Run

- **"Take a tour"** (top-right button) spotlights each section as you narrate — a reliable safety net so you never lose your place.
- The app is **live per user** — the greeting and all sign-offs are attributed to whoever is logged in. Good to demonstrate if a colleague is following along on a second screen.
- **First cold load** after an idle period is approximately 1–2 seconds while the connection pool warms; every navigation after that is instant (the TTL result cache is shared across users, so the first viewer warms it for everyone).
- **AI narratives and briefings are precomputed** at setup time via AI Functions — they read instantly on stage. No live model call on the landing page or the board brief.
- The **Investor Day "Prep" button** runs a fast staged reveal of precomputed governed outputs — it is designed to be snappy on stage. For a technical buyer who wants to see the real Mosaic AI Supervisor Agent run end-to-end, open the Agent Bricks endpoint directly and show the multi-agent trace in MLflow.

## Reset Between Runs

Data is deterministic (fixed seed). To reset the write-back demos between presentations, run the following against the governed schema:

```sql
UPDATE {catalog}.{schema}.fact_agent_action
  SET status = 'proposed', reviewer = NULL, rationale = NULL, decided_at = NULL;

UPDATE {catalog}.{schema}.fact_investor_day_signoff
  SET status = 'draft', approved_by = NULL, approved_at = NULL, note = NULL;
```

If you reload the underlying P&L data, re-run the AI precomputation SQL files (the home briefing, reforecast narratives, and Investor Day narrative SQL) to refresh the precomputed Command Center and board-brief content.