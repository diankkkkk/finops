# Meridian FP&A Command Center — Pitch Deck

> Buy-side (WAM / Alt Inv) CFO demo · sub-industry `wam_altinv`.
> This is the slide-by-slide pitch narrative. It doubles as the source for a `.pptx`/Google
> Slides deck — one `##` heading per slide. A rendered deck link can be added below and in the
> submission when available.
>
> **Rendered deck:** _add the Google Slides / PowerPoint URL here once uploaded._

---

## Slide 1 — Title
**Meridian FP&A Command Center**
The office of the CFO, running itself — on one governed copy of the data.

- Fictional customer: **Meridian Capital**, ~$190B AUM buy-side asset manager
- Persona: **CFO / VP of FP&A**
- Built on the Databricks Data Intelligence Platform

## Slide 2 — The problem
Buy-side FP&A is caught in a structural squeeze:

- **Revenue compresses** — fee compression, secular active→passive flows
- **Cost to run data/AI/tech rises**
- The board's lever is the **expense ratio** (operating expense ÷ AUM, in bps)
- Today: GL feeds → Excel/Anaplan; **variance analysis is a 2–3 week manual close**, and
  forecasts are stale the moment they're published

## Slide 3 — The thesis
> "Every FP&A tool shows you a variance. Only Databricks lets an agent **explain it, quantify the
> fix in basis points, simulate the alternative, draft the board note, and route it for a real
> human signature — on the one governed copy of your data your auditors already trust.**"

The CFO's job shifts from **assembling data** to **making decisions**.

## Slide 4 — What we built
A single **Databricks App** (React + FastAPI) over governed Unity Catalog data, in six tabs:

1. **Command Center** — morning view: health score, KPIs, executive briefing
2. **Financials** — P&L · Balance Sheet · Cash Flow, with click-through variance decomposition
3. **Forecast & Scenarios** — living `ai_forecast()` reforecast + firm scenarios + board brief
4. **Investor Day Studio** — agent-orchestrated multi-year targets + board document
5. **Ask Meridian** — Genie natural-language Q&A over governed data
6. **Autonomous Finance** — the FP&A agent's proposal queue + governed decision log

## Slide 5 — The differentiator: explain → quantify → decide
- Click any P&L line → **why it moved**, the sub-component breakdown, the **governed driver
  assumptions** behind it, and **AI levers** to improve it (with bps/$ impact)
- Every number is **glass-box**: traceable to a governed Unity Catalog table
- The agent **proposes**; a named human **approves** — every decision is an auditable write-back

## Slide 6 — Databricks under the hood
- **Unity Catalog** — governed system of record; lineage & audit
- **Databricks SQL (serverless)** — the app's query engine; semantic views + UC functions
- **`ai_forecast()`** — the continuous reforecast
- **AI Functions / Mosaic AI** — variance narratives, board briefs, the Investor Day supervisor agent
- **AI/BI Genie** — natural-language analytics ("Ask Meridian")
- **Databricks Apps** — serverless hosting behind workspace SSO

## Slide 7 — Business value
- Variance-to-action collapses from **weeks → minutes**
- Investor Day prep — normally ~12 weeks — assembled on governed data, ready for sign-off
- Governance is **continuous, not periodic**: every assumption owned, versioned, auditable;
  every AI-assisted decision logged with a named approver (segregation of duties)

## Slide 8 — Maturity framing
Most FP&A teams sit at **Level 2** (Excel, fragmented). This shows **Level 4 today** on
Databricks — with a **Level 5** agent preview (Autonomous Finance). One platform: data,
forecasts, AI, and the app all live together — no exports, no reconciliation gaps.

## Slide 9 — Call to action
Run the demo (see [`../DEMO_SCRIPT.md`](../DEMO_SCRIPT.md)); stand it up in your workspace with
[`../setup/setup.py`](../setup/README.md). Positioned for buy-side asset managers evaluating a
modern, governed, AI-augmented FP&A operating model.
