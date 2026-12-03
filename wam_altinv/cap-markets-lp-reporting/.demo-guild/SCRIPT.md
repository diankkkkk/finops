# LP / Investor Reporting — Demo Script

**Demo:** `cap-markets-lp-reporting`
**Sub-industry:** Wealth & Asset Management / Alternative Investments
**Audience:** Private-markets CFO, IR leadership, fund accounting/operations, compliance, and their data/platform teams
**Length:** ~5 minutes for the core arc; the built-in guided tour covers the same beats in ~2–3 minutes for self-service walkthroughs
**One-line premise:** *Bespoke LP reporting that scales — and proves every number.*

---

## Before You Present

- Open the app a few minutes ahead so the serverless SQL warehouse is warm (it auto-stops after ~10 minutes idle).
- Start on the **Portfolio Monitoring** screen with the persona switcher set to **IR Analyst**.
- The story follows a single LP — a large public pension fund (the "hero LP") — in a buyout fund through the full Q1 2026 reporting cycle.
- A second LP (a family office) is the escalation case; a third (a fund-of-funds) is the side-by-side comparison.
- Opening line: *"Meridian owes every one of its LPs a quarterly report. No two are the same. Today that is weeks of manual work per LP, with no defensible answer when an LP disputes a number. Let's watch the platform do it — and prove it."*

---

## Step 1 — The Problem Is Real and It's Already Happening (Portfolio Monitoring)

**What to show:** The KPI row at the top of the Portfolio Monitoring screen.

**What to say:**

> "This is the IR analyst's desk at quarter-end. Fifty-seven LP accounts across twelve funds, ten investors. Two of those accounts are flagged before a single report goes out. And notice — the LP names in the queue are masked. That's not a UI toggle; that's Unity Catalog column-level governance enforced at the platform layer. The analyst works the queue without seeing PII they don't need."

**Point to make:** The platform catches the problem *before* it reaches an LP. The KPI row shows the dollar amount at risk this quarter — approximately $1.56M (illustrative example from the seeded dataset). That number is live from the governed data layer, not hardcoded.

---

## Step 2 — The Fee Anomaly: Caught, Cited, Explainable (Portfolio Monitoring → Detail)

**What to show:** Click the top row in the exception queue (the hero LP, flagged as an exception).

**What to say:**

> "The fee actually charged doesn't match what this LP's side letter entitles them to. There's an MFN clause — most-favoured-nation — that should have re-rated this LP when another investor got a better deal. It wasn't applied. The platform surfaces the overcharge, cites the specific clause, and shows the model that made the call: the signal, the threshold, the breach magnitude, the version. This isn't a black box that says 'anomaly.' It cites the rule."

**If asked "is this AI or rules?":**

> "Deliberately rules for detection. A rule states its own reasoning. The subjective judgment — which findings to escalate, how to resolve ambiguity — is where the agents come in next. Every finding names the metric, its value, the threshold breached, the breach magnitude, and the source clause."

**Point to make:** The platform catches money before the report goes out, with a reason an analyst *and* an auditor can act on.

---

## Step 3 — Two Weeks of Work in Seconds (Agent Orchestration)

**What to show:** Navigate to **Agent Orchestration**. Confirm the hero LP is selected. Press **Assemble quarterly report**.

**What to say:**

> "Four agents run in parallel: side letter, capital account, format, regulatory. Watch the timeline lanes — the bars overlap because the work genuinely runs at once. That's real concurrency, not a spinner. The wall-time versus serial-time readout is measured from actual agent start and finish timestamps."

**Point to the before/after panels:**

> "On the left is the raw side-letter PDF a lawyer wrote — re-read by hand every quarter. On the right, the same terms as structured data the platform extracted and reads automatically. *That* is what makes bespoke scale. The terms become data, so honoring them isn't manual anymore."

**Point to make:** The capital-account agent computes IRR, DPI, TVPI by calling the same governed Unity Catalog functions the whole platform uses. There is no second spreadsheet to disagree with.

---

## Step 4 — An Agent That Knows When to Stop (Agent Orchestration)

**What to show:** Change the account dropdown to the family office LP (the escalation case). Press **Assemble quarterly report** again.

**What to say:**

> "When the side-letter terms are genuinely ambiguous — here, a fee basis defined only by reference to the partnership agreement 'as the General Partner may reasonably determine' — the agent doesn't guess. It stops, routes to human review, and names the clause it couldn't resolve. For a regulated business, an agent that escalates honestly is worth more than one that always has an answer."

**Point to make:** The refusal is discriminating — the hero LP assembled clean; this one escalates. One honest "I can't verify this" is the trust a regulated buyer is actually paying for.

---

## Step 5 — Signed, Provable, and Delivered (Approval & Delivery)

**What to show:** Switch the **VIEWING AS** persona from IR Analyst to CFO. Navigate to **Approval & Delivery**.

**What to say:**

> "The CFO reviews; they don't assemble. Switch the seat and their approval row lights up. Four-eyes isn't one person clicking approve twice — it's two named roles, both on the record: Fund Controller and CFO. The same report, the same numbers, the same audit trail. What changes is accountability."

**Scroll to version history and the two-LP comparison:**

> "This report was restated. The full diff is here: management fee down by $1.56M, with the reason — the MFN rate finally applied per the side letter clause. And here are two LPs in the same fund, same quarter, near-identical performance — but completely different reports: different template, fee basis, MFN state, catch-up, co-invest rights, regulatory obligations. Every one of those differences used to be a manual customization someone made by hand, every quarter."

**Point to make:** Governed, auditable, and delivered. The chain of custody answers "where did this number come from, and has it been restated?" from the platform alone — not from an email search.

---

## Step 6 — One Governance Layer, Source to Signed Report (Platform / Glass Box)

**What to show:** Navigate to **Platform**. Point at the lineage diagram.

**What to say:**

> "Every number you just saw traces back through here to the NAV — owned and governed by Fund Operations, the upstream system this app consumes. One platform, one audit trail, source to signed report. The deep links open the actual schema, the audit table, the governed functions in Unity Catalog. The backend is real and navigable."

**Close with:**

> "The CFO's job shifts from managing pipelines and reconciling spreadsheets to making decisions on numbers they can defend. That's the Office of the CFO on Databricks."

---

## Optional: Genie Beat (~2 minutes)

If the room wants ad-hoc exploration, open the Genie space and ask a few questions live:

- *"Which LPs' fees diverge from their side letters?"*
- *"What is the hero LP's net IRR?"*
- *"Has any report been restated this quarter?"*

Genie answers against the same governed views and Unity Catalog functions the app uses — the numbers match to the penny. The app owns the *workflow*; Genie owns *questions between workflows*.

---

## Likely Q&A

| Question | Answer |
|---|---|
| **"Is the data real?"** | Fully synthetic and seeded, but reconciled like real data: cash flows tie to fund-accounting totals to the cent, and the performance metrics pass an independent spreadsheet XIRR check. |
| **"How is IRR computed?"** | One governed Unity Catalog function — ACT/365 bisection — called by Genie, the agents, and the app. IRR and the multiples are since-inception by design; a "QTD DPI" isn't a real measure, so the platform shows period cash flows instead. |
| **"What runs the agents?"** | A supervisor fans four specialists out concurrently using the AgentBricks multi-agent pattern. Provenance is recorded per tool call. The supervisor can be served as a Model Serving endpoint. |
| **"Do the two personas see different data?"** | No, by design. Both see the same governed report. The persona reflects who is accountable at each step. In production, data access is enforced by Unity Catalog grants; in the demo the switch shows the two-role four-eyes sign-off. |
| **"Can an agent see another LP's side-letter terms?"** | No. Vector Search retrieval is scoped per LP by `account_id` filter. A validation check fails the build if retrieval leaks across LP boundaries. |
| **"How does this relate to the fund-ops demo?"** | The fund-ops demo produces the fund-accounting foundation — NAV, positions, commitments — and includes a single LP-letter feature. This is the depth build on LP reporting: side letters, governed multi-metric performance, multi-agent assembly, four-eyes approval, restatement, and chain of custody. |
| **"How hard is this to stand up?"** | One config value re-points catalog and schema. The build is fully scripted and idempotent. Teardown is one command and preserves shared infrastructure. |