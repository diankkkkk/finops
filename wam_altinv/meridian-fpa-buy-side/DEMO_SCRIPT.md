# DEMO_SCRIPT.md — Meridian FP&A Command Center

> **Scenario:** "Board-prep, running on plan." The CFO of Meridian Capital has 48 hours before
> the board meets. The business is healthy and roughly on plan; they want to walk in able to
> explain the *why* behind every line, defend the strategy, commit to a credible reforecast,
> model the downside, prep Investor Day, and let the office of the CFO run itself — with a human
> in command of every decision.
>
> **Customer:** Meridian Capital, ~$190B AUM buy-side asset manager. Built to **PRD 3: FP&A —
> Expense Management, Unit Economics & Forecasting**. **Length:** ~10–12 min.
> **App:** the deployed Databricks App URL (from `databricks apps list` in your workspace)
>
> **Every number is real, governed, and traceable through Unity Catalog** — the trust story a
> SOX-audited finance org needs. Synthetic data, deterministic seed.

---

## Current structure (2026-08) — 6 tabs, ordered as the CFO's day

| Tab | What it is |
|-----|-----------|
| **Command Center** (Home) | The morning landing page: personalized greeting, Financial Health Score, KPI tiles, Executive Briefing, Morning Digest, Morning Brief |
| **Financials** | The three statements behind a segment control — **P&L · Balance Sheet · Cash Flow** |
| **Forecast & Scenarios** | Mode toggle: **Continuous reforecast** (living `ai_forecast()`) ↔ **Firm scenarios** (Base/Downside/Upside + board brief) |
| **Investor Day Studio** | Agent-orchestrated multi-year targets + a board-ready document + sign-off |
| **Ask Meridian** | Genie — natural-language Q&A over governed data, shows the SQL |
| **Autonomous Finance** | The FP&A agent's proposal queue + governed decision log |

Cross-cutting: **real login** (the app greets the signed-in Databricks user by name and
attributes their sign-offs/decisions), a **"Take a tour"** guided walkthrough that spotlights
each section, and **smart caching** (connection pool + TTL cache + prefetch) so navigation is
snappy and AI narratives are precomputed rather than generated live on stage.

---

## The one-line thesis (open with this)
> "Every FP&A tool shows you a variance. Only Databricks lets an agent **explain it, quantify the
> fix in basis points, simulate the alternative, draft the board note, and route it for a real
> human signature — on the one governed copy of your data your auditors already trust.** The CFO's
> job shifts from assembling data to making decisions."

**Framing:** most FP&A teams sit at Level 2 (Excel, fragmented, a three-week close). This is the
office of the CFO running on one governed lakehouse. Meridian is a **healthy, at-scale franchise**
— ~$190B AUM, ~39% operating margin, comp ratio ~34%, running about **on plan** with positive
organic growth. The story isn't a firm in crisis; it's a strong operator using AI to close the
last few bps to its efficiency target and defend margins as it scales.

---

## The walkthrough

### 1 — Command Center: "This is my morning." *(Home)*
Land here. The page greets the signed-in user by name (real Databricks identity). Walk the top row:
- **Financial Health Score** — a transparent composite (0–100) of four governed pillars. Click it →
  the modal shows the exact pillar math and lets you ask about it.
- **KPI tiles** (AUM, organic growth, revenue, operating income, margin, expense ratio) — click any
  tile → breakdown + fluctuation chart + a grounded AI action plan + "ask about this metric."
- **Executive Briefing** — a calm, grounded state-of-the-business (headline + 3 highlights + the one
  thing to watch). **Morning Brief** button → a fuller narrative that types out live.
- **Morning Digest** — the short list of what actually needs attention today, each row deep-linking
  to where you act on it.
> *"Before my first meeting I know the one number that moved and why — off governed data, not last
> month's spreadsheet."*

*(Note: the briefings are precomputed via `ai_query` at load time and read instantly — no live model
call on the landing page, so it's fast even on a cold login.)*

### 2 — Financials: "Did the number move, and why?" *(P&L → Balance Sheet → Cash Flow)*
Open on **P&L**: the full monthly statement — every line × Jan–Jun + YTD + variance to plan (**$ and
%**), Total revenue / Total operating expense subtotals, **Operating income** and **Operating margin**,
plus a hero KPI row that includes the **compensation ratio** (the signature asset-manager metric).
Reads as a healthy, on-plan franchise; **performance fees (soft Q2 markets)** are the one line to watch.

**The click-through — this is the money moment:** expand a P&L line (try **Compensation**). You get:
1. the **"why"** (comp ran above plan on the Q2 research-hiring cohort),
2. the real **sub-component breakdown** (by team / vendor / cost center),
3. a **"Driver assumptions"** card — the specific governed assumptions that move this line (comp ratio,
   research headcount adds, total headcount) with value, prior value, owner and lock status, and an
   **"Open in Assumption Workspace →"** jump, and
4. **"AI suggestions to improve this"** — agent-proposed levers with bps/$ impact.
> *"The P&L tells you *where* the variance is. One click tells you *why* — the exact governed drivers —
> and *what to do*. That's the operating-model shift: click → driver set → action, instead of hunting
> through forty assumptions."*

Flip the segment control to **Balance Sheet**: the capital-light story — the ~$190B AUM is managed
**off** the firm's own ~$3.8B balance sheet. The **"What we own vs. how it's funded"** chart shows the
accounting identity (A = L + E) balancing, and that over half the B/S is equity + seed capital in its
own funds. Then **Cash Flow**: operating CF → free cash flow → capital return (dividends + buybacks),
tying to the Investor Day payout framework.

### 3 — Forecast & Scenarios: "What's the reforecast, and the downside?"
**Continuous reforecast** mode: pick a topic chip (AUM, net flows, mgmt fees, perf fees, comp, operating
margin, expense ratio) — the chart *and* its levers swap. Flex the drivers; the forward line (a living
`ai_forecast()` with a CI band) moves. Click **Recommend actions** → grounded, board-ready talking points.
Toggle to **Firm scenarios**: Base / Downside / Upside modeled end-to-end (AUM → revenue → margin →
expense ratio) with a resilience verdict, plus a custom builder. Click **Draft board brief** → the
board narrative streams in.
> *"Three scenarios fully modeled — I walk into the board with the answer before they ask the question."*

### 4 — Investor Day Studio: the capstone.
Click **▶ Prep Investor Day**. Six governed tools light up in sequence (reconcile → build targets →
stress-test → draft narrative → assemble → route for sign-off) and the **board document assembles live
underneath** — a hero-KPI row, path-to-FY2029, revenue trajectory, net-flows-by-segment, the
Base/Downside/Upside table, and the **CFO narrative that streams in word-by-word** (buy-side voice,
every figure traceable). Click **Export PDF** (the browser prints the exact on-screen document), then
**Approve & publish** — the sign-off is attributed to the signed-in user with a timestamp.
> *"Reconciling segments, building the model, drafting the deck, aligning every number — the agent runs
> it on governed data in minutes; I review, I sign, it's auditable."*

*(The button runs a fast staged reveal reading precomputed governed outputs so it's snappy on stage. The
same tools are also wired into a real Mosaic AI Supervisor Agent — open Agent Bricks to prove the
autonomous run for a technical buyer.)*

### 5 — Ask Meridian: the off-script safety net. *(Genie)*
Type a live board question ("Which strategies are margin-dilutive?", "What's our organic growth vs the
FY2029 target?"). Genie answers over governed data **and shows the generated SQL** — trust and audit in
one surface.

### 6 — Autonomous Finance: "Can it run the ongoing cycle?" *(the close)*
Show the **agent map** (where the agent already worked across every tab you just saw). Then the
**proposal queue** — the proposals are levers a buy-side CFO actually owns: phase the research-hiring
cohort, hold the comp ratio via variable-pool discipline, consolidate market-data contracts, reinvest
into distribution (each with bps/$ impact and a "what exactly am I approving?" breakdown). **Approve one
with a rationale** → it writes back to a governed Unity Catalog table and lands in the **Decision Log**,
attributed to you with a timestamp.
> *"The agent proposes; I authorize. Every approval is a real, auditable governed record — segregation of
> duties. The agent can never approve its own recommendation."*

---

## One-liner close
> "From *the number moved* → *here's exactly why, and the governed drivers behind it* → *here's the
> reforecast and the board scenarios* → *here's Investor Day, prepped by the agent and signed by me* →
> *the agent runs the ongoing cycle, with me in command* — all on one governed copy of the data. That's
> not a dashboard. That's the office of the CFO, running itself."

---

## Practical tips for a clean run
- **"Take a tour"** (top-right) spotlights each section as you narrate — a good safety net so you never
  lose your place.
- The app is **live per user** — Ralph, Paul, Talia (and you) each get their own name in the greeting and
  on their sign-offs. Good to show if a colleague is following along.
- First cold load after an idle period is ~1–2s while the cache warms; every navigation after that is
  instant (the TTL cache is shared, so the first viewer warms it for everyone).

## Reset between runs
Data is deterministic (`src/generate_data.py`, fixed seed). To reset the write-back demos:
```sql
UPDATE fact_agent_action         SET status='proposed', reviewer=NULL, rationale=NULL, decided_at=NULL;
UPDATE fact_investor_day_signoff SET status='draft', approved_by=NULL, approved_at=NULL, note=NULL;
```
If you reload the P&L data, re-run `sql/13_home_ai.sql` to refresh the precomputed Command Center
briefings (and `sql/11`/`sql/12` for the reforecast/Investor Day narratives).
