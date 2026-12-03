# Fund Operations Hub — Demo Script

## Overview

**Demo:** Capital Markets Buy-Side Fund Operations (`cap-markets-buy-side-fund-ops`)  
**Sub-industry:** Wealth & Asset Management / Alternative Investments  
**Persona:** CFO or Head of Fund Operations at a multi-strategy alternative asset manager  
**Fictional firm:** A ~$85B AUM manager running 12 funds across global equity, long/short, private credit, distressed debt, real estate, infrastructure, buyout, growth equity, EM debt, investment grade, multi-strategy, and event-driven strategies  
**Core thesis:** Fund operations stops being a reconciliation function held together by custodian feeds and Excel — and becomes a governed, real-time integrity layer. One platform, one governance layer, no manual assembly.

**Estimated talk time:** ~5 minutes  
**Format:** Four scenes + a close, each tied to a tab in the application

---

## Pre-Demo Setup

Before the audience arrives:
- Open the application and let the welcome screen complete its load sequence (it warms Lakebase and the SQL Warehouse in parallel)
- Confirm the **Morning View** tab is active and showing NAV data
- Have the **Break Queue** tab ready to switch to
- Optionally pre-select a fund in the NAV grid so the lineage panel is already populated

---

## Scene 1 — Fund Operations Dashboard (~1 min 15 sec)

### What to show
Navigate to the **Morning View** tab (Fund Operations group in the left sidebar). Point to:
1. The six CFO integrity KPI cards across the top — Total NAV with daily change, Reconciliation Variance in basis points, AUM Reconciled %, Open Breaks with dollar-at-risk, Average Resolution time vs SLA, and Active Return vs benchmark
2. The **NAV by Fund** grid — each row shows internal NAV, daily change %, custodian diff in bps, open break count, and reconciliation status chip
3. Click any fund row — the **NAV Lineage** panel on the right updates to show every component (market positions, accruals, cash) traced to its source system, with the custodian comparison
4. Click the **Morning Brief** button — an overlay streams an AI-generated executive summary of the most material breaks and KPIs to action that morning

### What to say

> "This is the CFO's morning view. Every figure you see — total NAV, the custodian variance in basis points, the open break count — was computed before the ops team logged in. The platform ingested custodian files overnight, priced positions against the market-data feed, and reconciled against the custodian's independent NAV automatically.
>
> Notice the KPI cards are clickable — each one opens a detail overlay with a scoped AI assistant. And the Morning Brief button gives the CFO a streamed, action-oriented summary in under a minute: what's happening, what needs attention today.
>
> Click any fund row and you see the NAV lineage immediately — market positions valued at the pricing vendor's evaluated price, income accruals from the accounting system, cash from the custodian feed — every component tagged to its source. There's no 7am status email, no manual assembly."

### Value to emphasize
- **Lakeflow** ingests custodian and pricing feeds overnight — the NAV is ready before the team arrives
- **Delta Lake** is the single governed NAV store — one version of the truth, not a spreadsheet
- **Unity Catalog** lineage means every figure is traceable from raw feed to displayed number
- The "Live · Lakeflow" status pill in the header is a real signal — not a static label

---

## Scene 2 — AI-Powered Break Detection & Resolution (~1 min 15 sec)

### What to show
Navigate to the **Break Queue** tab (Fund Operations group). Point to:
1. The summary strip — Open Breaks, Machine Resolution %, Average AI Resolution time (vs the "2–3 days manual" benchmark), and Average Classification Confidence
2. The **State Street reference banner** — 97% machine-driven resolution, 2–3 days compressed to under 4 hours
3. The **Top Break card** — the highest-value open/escalated exception with AI classification and proposed resolution already populated
4. Click the Top Break card to open the detail drawer — show the AI classification with confidence score, root cause, proposed resolution, and the data lineage trail (internal record → source feed → custodian → reconciliation exception)
5. Click **Approve resolution** — the break moves to resolved, the audit trail updates, and the open break count drops across the dashboard KPI, the fund grid, and the break queue simultaneously

### What to say

> "What used to take an analyst two to three hours per break is now a review-and-approve workflow. The AI classifies every break by type — pricing, position, cash, corporate action — with a confidence score, traces the root cause through the data lineage, and proposes the fix.
>
> The analyst's job is to review and approve, not to investigate from scratch. For straight-through auto-resolved breaks — the STP rows you see in the queue — the analyst doesn't even need to touch it.
>
> Every resolution is logged to the audit trail. When the auditor asks 'who approved this and on what basis,' the answer is in the governed data, not in someone's inbox.
>
> The reference here is State Street on Databricks — 97% machine-driven resolution rate, reconciliation compressed from two to three days to under four hours. That's the benchmark we're building toward."

### Value to emphasize
- **Mosaic AI** (Foundation Model API) classifies breaks and generates proposed resolutions — streamed in real time
- **Unity Catalog** provides the audit trail — every approval is a governed write
- **AI/BI** trend analytics show the break volume and resolution channel over the trailing 30 days
- The open break count is a single canonical definition — it ties out across the KPI card, the fund grid, the custodian breakdown, and the break queue

---

## Scene 3 — Performance Attribution with Full Lineage (~1 min)

### What to show
Navigate to the **Performance** tab (Fund Operations group). Point to:
1. The fund list on the left — active return in basis points vs benchmark for each fund
2. Click a fund — the detail panel shows portfolio return, benchmark return, and active return, then the sector decomposition (allocation / selection / interaction effects)
3. Click a sector row in the table — it expands to security-level selection effects, and the **Lineage panel** appears below showing the trade data, pricing source, and benchmark that produced that attribution line item
4. Click **AI narrative** — a streamed plain-language explanation of the period's performance, framed as if answering an LP
5. Point to the **Ask Genie** button — this opens the Genie natural-language interface in Databricks for ad-hoc attribution queries

### What to say

> "When an LP asks why the fund trailed the benchmark last quarter, the CFO needs to answer in the room — not come back in three days after reconciling the attribution system to the NAV system.
>
> Here, attribution runs on the same governed dataset as NAV. There is no reconciliation gap between the two. You can drill from the fund level to the sector level to the individual security — and at every level you can see the trade data, the pricing source, and the benchmark that produced the number.
>
> The AI narrative button generates a plain-language explanation of the period's performance — allocation effect, selection effect, the top sector drivers — framed as if you're answering an LP. And if you want to go deeper, Ask Genie opens a natural-language interface on the same governed data."

### Value to emphasize
- Attribution and NAV share the same **Delta** dataset — no reconciliation gap, no version mismatch
- **Genie** enables natural-language queries on governed data without writing SQL
- **Mosaic AI** generates the LP-ready narrative — grounded in the actual figures, not a template
- Security-level drill-down with lineage back to trade data is a differentiator vs point solutions

---

## Scene 4 — Audit-Ready NAV Pack (~45 sec)

### What to show
Navigate to the **Audit Pack** tab (Reporting group). Point to:
1. The pack list — one row per fund for the current month-end period, with final NAV, breaks resolved, lineage source count, and approval status
2. Click a pack row to open the detail drawer — show the lineage summary (components, source systems, versions, timestamps), the break resolution log, and the performance summary
3. Click **Generate pack narrative** — a streamed executive summary suitable for the board package
4. Point to the **Four-Eyes Approval** section — Controller approved, CFO pending
5. Click **Approve NAV pack (CFO sign-off)** — the status flips to Approved and the distribution targets appear: Fund Administrator, Auditor Data Room, Board Reporting

### What to say

> "Month-end used to be ten to fifteen days of manual assembly — pulling figures from the accounting system, reconciling to the custodian, chasing break resolutions, formatting the pack. Here, the pack is a byproduct of continuous governance.
>
> Every component is already in the governed data store with its source system, version, and timestamp. The break resolution log is already there. The performance summary is already there. The CFO's job is to review and approve — not to assemble.
>
> Four-eyes approval is built in. The Controller signs off first; the CFO signs off second. On approval, the pack is distributed to the fund administrator, the auditor data room, and the board — governed distribution, not an email attachment.
>
> This is the pattern that satisfies SEC Rule 17a-4 and FINRA recordkeeping — durable governed history, not file-system time travel."

### Value to emphasize
- **Unity Catalog** provides chain-of-custody — every figure has a source, version, and timestamp
- **Databricks Apps** delivers the approval UI — the CFO signs off in the same platform where the data lives
- **Delta Sharing** (conceptually) governs distribution — not email, not manual upload
- **Mosaic AI** generates the board-ready narrative automatically

---

## Bonus: LP Reports, Analytics, and Governance (~30 sec, if time permits)

### What to show (briefly)
- **LP Reports** tab (Reporting group): capital accounts per fund, then click **Generate investor letter** — a streamed quarterly letter on company letterhead, editable in-app, downloadable as a PDF
- **Analytics** tab (Reporting group): native Recharts visualizations of NAV by fund, break trend over 30 days, break type mix, and active return — with **Open in Databricks** and **Ask Genie** link-outs to the governed AI/BI dashboard and Genie space
- **Unity Catalog** tab (Governance group): the governed data estate browsed natively in-app — tables, views, row counts, column schemas, and data previews
- **Data Lineage** tab (Governance group): an interactive DAG showing the full source → Lakeflow → Delta table → governed view → displayed NAV flow, with a worked example tracing real values for a selected fund

### What to say

> "The LP Reports tab generates a quarterly investor letter grounded in the fund's actual NAV and capital activity — editable in-app, downloadable as a PDF on company letterhead. The Analytics tab renders the governed AI/BI dashboard natively, with link-outs to the full Databricks experience. And the Governance tabs let you browse the Unity Catalog estate and trace the full data lineage — from the raw custodian feed to the number on the screen — without leaving the application."

---

## Close (~15 sec)

### What to say

> "The pattern here is simple: NAV is governed, reconciliation is automated, attribution is traceable, and the audit pack writes itself. Governance is continuous — not a month-end scramble. And because everything runs on one platform with one governance layer, there's no reconciliation gap between the NAV system, the attribution system, and the reporting system. They're the same system.
>
> That's what Databricks looks like for fund operations."

---

## Key Databricks Products Referenced

| Scene | Product | Role |
|---|---|---|
| Scene 1 | **Lakeflow** | Overnight custodian and pricing feed ingestion |
| Scene 1 | **Delta Lake** | Single governed NAV store |
| Scene 1 | **Unity Catalog** | Lineage from source feed to displayed NAV |
| Scene 1 | **Databricks Apps** | CFO-facing application runtime |
| Scene 2 | **Mosaic AI / Foundation Model API** | Break classification, root-cause analysis, proposed resolution |
| Scene 2 | **Unity Catalog** | Audit trail for every resolution |
| Scene 2 | **AI/BI** | Break trend analytics |
| Scene 3 | **Delta Lake** | Unified trade, pricing, and benchmark dataset |
| Scene 3 | **Genie** | Natural-language attribution queries |
| Scene 3 | **Mosaic AI / Foundation Model API** | LP-ready performance narrative |
| Scene 4 | **Unity Catalog** | Chain-of-custody for NAV pack components |
| Scene 4 | **Databricks Apps** | Four-eyes approval workflow |
| Scene 4 | **Mosaic AI / Foundation Model API** | Board-ready pack narrative |
| All | **Lakebase** | Low-latency PostgreSQL-compatible read layer for the application |

---

## Objection Handling

**"We already have a reconciliation system."**  
> "Most firms do — and it's usually a point solution that doesn't share a data model with the NAV system or the attribution system. The reconciliation gap between those systems is where the manual work lives. Here, they're all the same governed dataset."

**"How does this handle our custodian's specific file format?"**  
> "Lakeflow handles the ingestion layer — it's designed for exactly this kind of structured feed ingestion. The demo uses synthetic data modeled on real custodian feed structures from State Street, BNY Mellon, Northern Trust, and Citco."

**"Is the AI classification accurate enough to trust?"**  
> "The confidence score is surfaced on every classification — the analyst sees it before approving. The State Street reference is real: 97% machine-driven resolution at production scale. The pattern is human-in-the-loop for material breaks, straight-through for high-confidence routine exceptions."

**"What about SEC 17a-4 / FINRA recordkeeping?"**  
> "The NAV Calculation tab supports point-in-time reconstruction — pick any reporting date and the build-up reflects the NAV as it stood on that date. Because history is stored as governed data in Delta, not relied on via file-system time travel that gets pruned, the reconstruction is durable. That's the pattern that satisfies the recordkeeping requirement."