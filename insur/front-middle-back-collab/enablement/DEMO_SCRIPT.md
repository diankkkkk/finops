# Demo script: Front-Middle-Back Office Collaboration

**Runtime:** about 12 minutes ([reference recording](https://drive.google.com/file/d/1_SekDXjCSJo8XpTVivCVGrkufpsZ1TxE/view)).
**Audience:** insurance CFO, Chief Actuary and investment-operations leaders, plus their architects.
**Story:** one asset/liability duration mismatch, followed from detection to an approved, reconciled portfolio change
by four personas on one governed platform.

Adapted from the [Google Doc version](https://docs.google.com/document/d/1nagkYusbwkYDUqwEn72q90VpUBbQcOZBKDNM3LqSUrU/edit?tab=t.0)
(by Anindita Mahapatra) to match the apps in this repo.

## Before you present

- Deploy with `setup/setup.sh <target> -p <profile>` (see the [README](../README.md#install-and-deploy)), and open all three app URLs once so they're warm.
- Open *Portfolio Requests* once before presenting. The page sends a warm-up ping (once per browser session) so the agent endpoint scales up from zero. Agent answers can still be slow, so have a previous chat ready as a fallback.
- Actuary step: keep a Databricks One chat that has already answered the duration question, since that answer also takes a while.
- Have the pitch deck open at the reference architecture slide ([Insurance Reference Architectures](https://docs.google.com/presentation/d/1nv5Rrrcpc-qoSl8vEk_6JvpXt9uaHkNx), slide 7).

## 0. Setup (1 min)

**Show:** the reference architecture slide.

> "Everyone you'll see today works off a single source of truth with consistent business definitions, but each
> persona has different data access and capabilities based on their role. Unity Catalog centralizes governance,
> permissions and auditing, so we can support self-service without creating copies of data. An actuary, a portfolio
> manager, operations and finance collaborate on the same problem, see only what they should, and use the same
> definitions of assets, liabilities, duration and breaks."

## 1. Actuary: spot the mismatch and trigger action (3 min)

1. Open the **Role Assignment** app and switch the business team to **Actuarial**.
2. Scroll to **Data access** and **Data and Business Ontology**.
   > "The data and analytical assets are scoped to my role automatically. I can see `positions`, but not private
   > holding details in `asset_holdings`, and only insurance portfolios in `portfolios`. I can also request access to
   > more data and refine shared ontology terms with other teams."
3. Open the **Asset Liabilities Management Q&A** link (Databricks One chat) and ask:
   *"Do the durations of insurance liabilities match the durations of assets?"*
   > "The actuary asks a domain question in plain language and gets an answer grounded in governed tables:
   > `liability_inforce` and `liability_cashflow` (11,429 policies with 360-month cash-flow projections) against
   > `asset_holdings` and `positions`. There's no export and no waiting on a custom analysis."
4. Point out the duration mismatch in the answer.
   > "Now the actuary can trigger a rebalance request, tied to the same definitions everyone downstream will use."
5. Optional: open **Liability Data Aggregation Pipeline** (Lakeflow Designer).
   > "When actuaries need to enrich centrally managed data, they do it visually with drag-and-drop, governed the same way."

## 2. Portfolio Manager: decide and act with AI (3 min)

1. In Role Assignment, switch to **Portfolio Relationship / Management** and open **Portfolio Requests Portal**.
2. **Step 1: Select Client.** Choose *Alpha Pension Fund* and load the client information. The panel shows PF001's
   mandate (Bonds and Equities, 6% expected return, max telecom 10%, max financials 20%), along with current positions
   and YTD return from `positions`.
   > "This is a Databricks App: a clean business UI, while the data access runs as *this* user against the SQL warehouse."
3. **Step 2: Select Pending Request.** Open the actuary's duration request.
4. Open the **AI companion** and ask:
   *"How should I adjust expected return if I were to increase target duration by 0.5 years?"*
   > "The agent is served on Databricks and calls an MCP server for live web search, so the answer cites current
   > market outlook from named sources, under centralized governance. That replaces hours of hunting across research
   > portals."
   *(Answers vary between runs and can be slow; see "Before you present".)*
5. Apply the recommended change (for example, expected return 6% → 6.5%) and **Submit**.
   > "The decision is captured and the change goes through a controlled, repeatable workflow, ready for operations."

## 3. Operations: reconcile IBOR vs ABOR (2.5 min)

1. Switch to **Operations / Valuation** and open **Daily Reconciliation** (operations view).
2. Set **Valuation Date** to the latest date, **2025-09-01**. The operations view lists that day's 294 `Open` breaks and
   37 waiting on approval, across 13 portfolios and 81 securities.
   > "Every day there are 400 IBOR/ABOR differences to triage, by quantity, price or daily P&L. Investigation state
   > lives in Lakebase, a managed Postgres layer, so the app writes updates with low latency while staying connected
   > to the lakehouse for analytics and AI."
3. Click **Investigate Break** on an `Open` row, then click **Ask Genie** and pick one of the space's sample
   questions.
   > "The analyst runs complex analysis in natural language without leaving the workflow."
4. Back in the dialog, choose a root cause (for example *Corporate action not reflected* or *Trade booked late*) and
   save. The break moves to `PendingApproval`.
   > "Fewer clicks across systems, no side spreadsheet, and an investigation record finance can use immediately."

## 4. Finance: approve and monitor (2 min)

1. Switch to **Investment Office / Finance** and open **Daily Reconciliation** (finance view, `?mode=finance`).
2. Find the break Operations just root-caused (`PendingApproval`) and click **Approve**. It becomes `Resolved`.
   > "Finance doesn't redo investigations. They review, confirm and approve, with separation of duties, and every
   > approval traced to the governed data. On Lakebase this scales to hundreds of operations and finance users during
   > time-sensitive reconciliation."
3. Open **Reconciliation Insights**: status counts over time and root-cause distribution by field.
   > "Transactional and analytical work share one platform. The same records drive both the workflow and the risk view."

> The Google Doc script also shows a **Financial Close** tab (journal entries generated from resolved breaks,
> drill-down, and a statement preview). That tab is **not** in this repo's Reconciliation app, so skip it or show it
> from the recording.

## 5. Close (30 s)

> "We followed one business problem through four personas on one platform. The actuary found the mismatch in
> natural language. The portfolio manager acted in a Databricks App with AI and live market context. Operations
> reconciled on Lakebase. Finance approved with clear controls. That means fewer hand-offs, faster time from insight
> to action, and stronger governance, because Databricks unifies governed data, AI and operational apps instead of
> stitching together tools and copies of data."

**Suggested next step:** a POC that measures cycle time from ALM finding to implemented mandate change, breaks
resolved per analyst per day, and the share of breaks closed with a categorized root cause.

## Reset between runs

Re-run the setup job (`databricks bundle run -t <target> -p <profile> setup`). It regenerates every table and reloads
Lakebase, so approvals and root causes from the last run are wiped.
